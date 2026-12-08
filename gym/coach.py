"""Coach IA: recomienda al socio clases de la próxima semana.

Si hay ANTHROPIC_API_KEY, Claude elige las clases y explica por qué a partir del
historial del socio, su objetivo y las plazas libres. Si no hay clave o la llamada
falla, un recomendador por reglas da una respuesta equivalente, así que la función
nunca deja al socio sin sugerencias.
"""
import hashlib
import json
import logging
import unicodedata
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from pydantic import BaseModel, Field

from .models import Booking, Session

log = logging.getLogger(__name__)

MAX_PICKS = 3
MAX_GOAL_CHARS = 300

# Palabras clave del objetivo → tipos de clase afines (para el modo por reglas).
GOAL_KEYWORDS = {
    "Yoga": ["flexib", "estir", "relaj", "estres", "ansiedad", "respir", "equilibr", "mental", "dormir"],
    "Pilates": ["espalda", "postur", "core", "abdomen", "abdominal", "lesion", "suelo pelvico", "tonific"],
    "Spinning": ["cardio", "quemar", "adelgaz", "perder peso", "resistencia", "bici", "calorias", "fondo"],
    "Cross Training": ["fuerza", "muscul", "potencia", "funcional", "intens", "ganar masa", "tonific"],
}
TIME_KEYWORDS = {
    "morning": ["manana", "temprano", "antes de trabajar"],
    "evening": ["tarde", "noche", "despues de trabajar", "salir del trabajo"],
}


class Pick(BaseModel):
    session_id: int = Field(description="id de una de las sesiones candidatas")
    reason: str = Field(description="Por qué encaja con este socio, en una frase en español, tuteando")


class CoachAdvice(BaseModel):
    summary: str = Field(description="Mensaje breve y motivador para el socio (máx. 2 frases)")
    picks: list[Pick] = Field(description="Entre 1 y 3 sesiones recomendadas, de más a menos recomendable")


SYSTEM_PROMPT = """Eres el coach de ReservaFit, un gimnasio de barrio. Recomiendas al socio \
entre 1 y 3 clases de la lista de sesiones candidatas para la próxima semana.

Criterios, por orden:
1. Su objetivo, si lo ha escrito.
2. Lo que ya le gusta (historial) y las horas a las que suele venir.
3. Variedad: no repitas el mismo tipo de clase si hay alternativas razonables y reparte los días.
4. Prefiere sesiones con plazas libres; una completa solo si encaja mucho (irá a lista de espera, dilo).

Usa solo session_id de la lista de candidatas. Escribe en español de España, tuteando, \
con frases cortas y concretas (menciona día y hora). No des consejos médicos."""


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _local(dt):
    return timezone.localtime(dt)


def _when(dt) -> str:
    days = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    d = _local(dt)
    return f"el {days[d.weekday()]} a las {d:%H:%M}"


def member_profile(member) -> dict:
    history = (
        Booking.objects.filter(member=member, session__starts_at__lt=timezone.now())
        .exclude(status=Booking.Status.CANCELLED)
        .select_related("session__class_type")
    )
    classes = Counter(b.session.class_type.name for b in history)
    hours = Counter(_local(b.session.starts_at).hour for b in history)
    attended = sum(1 for b in history if b.attended)
    return {
        "name": member.first_name or member.username,
        "past_bookings": sum(classes.values()),
        "attended": attended,
        "favourite_classes": [c for c, _ in classes.most_common(3)],
        "usual_hours": [h for h, _ in hours.most_common(2)],
    }


def candidate_sessions(member, days: int = 7):
    now = timezone.now()
    taken = Booking.objects.filter(member=member).exclude(status=Booking.Status.CANCELLED).values("session_id")
    return list(
        Session.objects.filter(starts_at__gt=now, starts_at__lt=now + timedelta(days=days))
        .exclude(id__in=taken)
        .select_related("class_type", "trainer")
        .prefetch_related("bookings")[:40]
    )


def _candidate_dict(s: Session) -> dict:
    return {
        "session_id": s.id,
        "class": s.class_type.name,
        "description": s.class_type.description,
        "when": _when(s.starts_at),
        "trainer": s.trainer.get_full_name() or s.trainer.username,
        "free_spots": s.free_spots,
        "capacity": s.capacity,
    }


# --- Modo por reglas ---------------------------------------------------------

def rules_advice(profile: dict, candidates: list[Session], goal: str) -> CoachAdvice:
    g = _norm(goal)
    goal_classes = {name for name, kws in GOAL_KEYWORDS.items() if any(k in g for k in kws)}
    wants_morning = any(k in g for k in TIME_KEYWORDS["morning"])
    wants_evening = any(k in g for k in TIME_KEYWORDS["evening"])
    favourites = profile["favourite_classes"]

    def score(s: Session) -> float:
        name, hour = s.class_type.name, _local(s.starts_at).hour
        pts = 0.0
        if name in goal_classes:
            pts += 4
        if name in favourites:
            pts += 2 - 0.5 * favourites.index(name)
        if hour in profile["usual_hours"]:
            pts += 1.5
        if wants_morning:
            pts += 2 if hour < 13 else -4  # la disponibilidad pesa más que la preferencia
        if wants_evening:
            pts += 2 if hour >= 17 else -4
        pts += 1 if s.free_spots > 0 else -3
        pts -= (s.starts_at - timezone.now()).days * 0.05  # a igualdad, antes mejor
        return pts

    picks, used_types, used_days = [], set(), set()
    for s in sorted(candidates, key=score, reverse=True):
        day = _local(s.starts_at).date()
        if s.class_type.name in used_types or day in used_days:
            continue
        picks.append(s)
        used_types.add(s.class_type.name)
        used_days.add(day)
        if len(picks) == MAX_PICKS:
            break

    def reason(s: Session) -> str:
        name = s.class_type.name
        if name in goal_classes:
            why = f"encaja con tu objetivo ({s.class_type.description.rstrip('.').lower()})"
        elif name in favourites:
            why = "es de tus clases habituales"
        else:
            why = "te da variedad respecto a lo que sueles hacer"
        spots = f"quedan {s.free_spots} plazas" if s.free_spots else "está completa, entrarías en lista de espera"
        return f"{name} {_when(s.starts_at)}: {why}; {spots}."

    first = profile["name"]
    if not picks:
        return CoachAdvice(summary=f"{first}, esta semana no quedan clases nuevas para ti. ¡Ya lo tienes todo reservado!", picks=[])
    summary = (
        f"{first}, te propongo {len(picks)} clase{'s' if len(picks) > 1 else ''} para esta semana"
        + (" pensando en tu objetivo." if goal_classes else " según lo que sueles reservar.")
    )
    return CoachAdvice(summary=summary, picks=[Pick(session_id=s.id, reason=reason(s)) for s in picks])


# --- Modo IA (Claude) --------------------------------------------------------

def _client():
    import anthropic  # import perezoso: la app funciona aunque el paquete no esté

    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=30, max_retries=2)


def claude_advice(profile: dict, candidates: list[Session], goal: str) -> CoachAdvice | None:
    payload = {
        "socio": profile,
        "objetivo": goal or "(no lo ha indicado)",
        "hoy": _when(timezone.now()),
        "candidatas": [_candidate_dict(s) for s in candidates],
    }
    response = _client().beta.messages.parse(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=2000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        output_format=CoachAdvice,
        output_config={"effort": "low"},  # tarea sencilla: prima la rapidez
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # si el modelo declina, la API reintenta con el modelo recomendado
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        log.warning("Coach IA sin respuesta utilizable (stop_reason=%s)", response.stop_reason)
        return None
    advice: CoachAdvice = response.parsed_output
    # Nunca nos fiamos de ids que no estén entre las candidatas.
    valid = {s.id for s in candidates}
    seen, picks = set(), []
    for p in advice.picks:
        if p.session_id in valid and p.session_id not in seen:
            picks.append(p)
            seen.add(p.session_id)
    if not picks and candidates:
        return None
    return CoachAdvice(summary=advice.summary.strip(), picks=picks[:MAX_PICKS])


def recommend(member, goal: str = "") -> dict:
    goal = (goal or "").strip()[:MAX_GOAL_CHARS]
    key = "coach:%s:%s:%s" % (
        member.id,
        hashlib.sha1(goal.encode()).hexdigest()[:12],
        Booking.objects.filter(member=member).order_by("-created_at").values_list("created_at", flat=True).first(),
    )
    if (cached := cache.get(key)) is not None:
        return cached

    profile = member_profile(member)
    candidates = candidate_sessions(member)
    advice, source = None, "rules"
    if settings.ANTHROPIC_API_KEY and candidates:
        try:
            advice = claude_advice(profile, candidates, goal)
            source = "ai" if advice else "rules"
        except Exception:  # red, cuota, clave inválida… → modo por reglas
            log.exception("Fallo al llamar a Claude; se usa el recomendador por reglas")
    if advice is None:
        advice = rules_advice(profile, candidates, goal)

    result = {
        "source": source,
        "summary": advice.summary,
        "picks": [{"session_id": p.session_id, "reason": p.reason} for p in advice.picks],
    }
    cache.set(key, result, 60 * 15)
    return result

"""Métricas del negocio para el panel del gerente.

Todo se calcula con agregaciones en la base de datos (una consulta por bloque),
así el panel sigue siendo rápido aunque haya miles de reservas.
"""
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import Booking, Profile, Session

CONFIRMED = Q(bookings__status=Booking.Status.CONFIRMED)


def _pct(part, total):
    return round(100 * part / total, 1) if total else 0.0


def _annotated(qs):
    return qs.annotate(
        confirmed=Count("bookings", filter=CONFIRMED),
        attended=Count("bookings", filter=CONFIRMED & Q(bookings__attended=True)),
    )


def dashboard(days_back: int = 30, days_ahead: int = 7) -> dict:
    now = timezone.now()
    window_start = now - timedelta(days=days_back)
    window_end = now + timedelta(days=days_ahead)

    sessions = _annotated(Session.objects.filter(starts_at__gte=window_start, starts_at__lt=window_end))
    past = sessions.filter(starts_at__lt=now)
    upcoming = sessions.filter(starts_at__gte=now)

    totals = sessions.aggregate(cap=Sum("capacity"), conf=Sum("confirmed"))
    past_totals = past.aggregate(conf=Sum("confirmed"), att=Sum("attended"))
    bookings_window = Booking.objects.filter(session__starts_at__gte=window_start, session__starts_at__lt=window_end)
    status_counts = dict(bookings_window.values_list("status").annotate(n=Count("id")))
    all_bookings = sum(status_counts.values())

    kpis = {
        "occupancy": _pct(totals["conf"] or 0, totals["cap"] or 0),
        "attendance": _pct(past_totals["att"] or 0, past_totals["conf"] or 0),
        "upcoming_bookings": upcoming.aggregate(n=Sum("confirmed"))["n"] or 0,
        "waitlist": status_counts.get(Booking.Status.WAITLIST, 0),
        "cancellation_rate": _pct(status_counts.get(Booking.Status.CANCELLED, 0), all_bookings),
        "active_members": bookings_window.exclude(status=Booking.Status.CANCELLED).values("member").distinct().count(),
        "total_members": Profile.objects.filter(role=Profile.Role.MEMBER).count(),
        "sessions": sessions.count(),
    }

    by_class = [
        {
            "name": row["class_type__name"],
            "sessions": row["n"],
            "occupancy": _pct(row["conf"], row["cap"]),
            "attendance": _pct(row["att"], row["past_conf"]),
        }
        for row in _by_class(window_start, window_end, now)
    ]
    by_class.sort(key=lambda r: r["occupancy"], reverse=True)

    by_hour = _by_slot(window_start, window_end)

    daily = [
        {"date": row["d"].isoformat(), "confirmed": row["conf"], "capacity": row["cap"]}
        for row in _group(window_start, window_end, TruncDate("starts_at", tzinfo=timezone.get_current_timezone()))
    ]

    trainers = [
        {"name": f"{row['trainer__first_name']} {row['trainer__last_name']}".strip() or row["trainer__username"],
         "sessions": row["n"], "occupancy": _pct(row["conf"], row["cap"])}
        for row in _group(window_start, window_end, None, extra=("trainer__username", "trainer__first_name", "trainer__last_name"))
    ]

    hot = [
        {
            "id": s.id,
            "class_name": s.class_type.name,
            "starts_at": s.starts_at.isoformat(),
            "capacity": s.capacity,
            "waitlist": s.waitlist,
        }
        for s in Session.objects.filter(starts_at__gte=now, starts_at__lt=window_end)
        .annotate(waitlist=Count("bookings", filter=Q(bookings__status=Booking.Status.WAITLIST)))
        .filter(waitlist__gt=0)
        .select_related("class_type")
        .order_by("-waitlist", "starts_at")[:5]
    ]

    return {
        "generated_at": now.isoformat(),
        "window": {"from": window_start.date().isoformat(), "to": window_end.date().isoformat()},
        "kpis": kpis,
        "by_class": by_class,
        "by_hour": by_hour,
        "daily": daily,
        "trainers": trainers,
        "hot_sessions": hot,
        "insights": _insights(kpis, by_class, by_hour, hot),
    }


def _group(start, end, key_expr, extra=()):
    """Agrupa sesiones por una clave (hora, día…) sumando aforo y reservas confirmadas.

    Se suman las reservas por sesión en una subconsulta para no multiplicar el aforo
    al hacer JOIN con las reservas.
    """
    base = Session.objects.filter(starts_at__gte=start, starts_at__lt=end)
    confirmed_per_session = dict(
        base.annotate(c=Count("bookings", filter=CONFIRMED)).values_list("id", "c")
    )
    fields = list(extra)
    if key_expr is not None:
        base = base.annotate(k=key_expr)
        fields = ["k", *fields]
    groups = {}
    for row in base.values("id", "capacity", *fields):
        gk = tuple(row[f] for f in fields)
        g = groups.setdefault(gk, {"n": 0, "cap": 0, "conf": 0, **{f: row[f] for f in fields}})
        g["n"] += 1
        g["cap"] += row["capacity"]
        g["conf"] += confirmed_per_session.get(row["id"], 0)
    out = []
    for g in sorted(groups.values(), key=lambda g: (g.get("k") is None, g.get("k"))):
        if "k" in g:
            g["h"] = g["d"] = g["k"]
        out.append(g)
    return out


def _by_slot(start, end):
    """Ocupación por franja horaria (hora local de inicio, p. ej. "19:30")."""
    per_session = Session.objects.filter(starts_at__gte=start, starts_at__lt=end).annotate(
        c=Count("bookings", filter=CONFIRMED)
    ).values("starts_at", "capacity", "c")
    groups = {}
    for s in per_session:
        key = timezone.localtime(s["starts_at"]).strftime("%H:%M")
        g = groups.setdefault(key, {"hour": key, "sessions": 0, "cap": 0, "conf": 0})
        g["sessions"] += 1
        g["cap"] += s["capacity"]
        g["conf"] += s["c"]
    return [
        {"hour": g["hour"], "sessions": g["sessions"], "occupancy": _pct(g["conf"], g["cap"])}
        for g in sorted(groups.values(), key=lambda g: g["hour"])
    ]


def _by_class(start, end, now):
    base = Session.objects.filter(starts_at__gte=start, starts_at__lt=end)
    per_session = base.annotate(
        c=Count("bookings", filter=CONFIRMED),
        a=Count("bookings", filter=CONFIRMED & Q(bookings__attended=True)),
    ).values("class_type__name", "capacity", "c", "a", "starts_at")
    groups = {}
    for s in per_session:
        g = groups.setdefault(s["class_type__name"], {"class_type__name": s["class_type__name"], "n": 0, "cap": 0, "conf": 0, "att": 0, "past_conf": 0})
        g["n"] += 1
        g["cap"] += s["capacity"]
        g["conf"] += s["c"]
        if s["starts_at"] < now:
            g["att"] += s["a"]
            g["past_conf"] += s["c"]
    return list(groups.values())


def _insights(kpis, by_class, by_hour, hot):
    """Conclusiones en lenguaje natural a partir de los datos (sin IA, reglas simples)."""
    tips = []
    if by_class:
        best, worst = by_class[0], by_class[-1]
        tips.append(f"{best['name']} es la clase más demandada ({best['occupancy']}% de ocupación).")
        if len(by_class) > 1 and worst["occupancy"] < 50:
            tips.append(f"{worst['name']} se queda en el {worst['occupancy']}%: plantea moverla de horario o reducir sesiones.")
    if by_hour:
        peak = max(by_hour, key=lambda r: r["occupancy"])
        tips.append(f"La franja de las {peak['hour']} es la que más se llena ({peak['occupancy']}%).")
    if hot:
        h = hot[0]
        gente = "1 persona" if h["waitlist"] == 1 else f"{h['waitlist']} personas"
        tips.append(f"Hay {gente} en lista de espera para {h['class_name']}: abre una sesión extra o sube el aforo.")
    if kpis["attendance"] and kpis["attendance"] < 80:
        tips.append(f"La asistencia real es del {kpis['attendance']}%: un recordatorio el día antes reduciría las ausencias.")
    return tips

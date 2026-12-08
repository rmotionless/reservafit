"""Carga datos de ejemplo realistas y usuarios de prueba para cada rol.

Uso: python manage.py seed_demo [--reset | --reset-if-stale]

- Los usuarios de prueba (admin, entrenador1-2, socio1-3) usan la contraseña de
  DEMO_PASSWORD (por defecto "ReservaFit2026!").
- Se crean además 21 socios sin contraseña utilizable para que las estadísticas
  tengan volumen: 4 semanas de historial y 2 semanas de horario futuro.
- --reset-if-stale regenera solo si los datos se han quedado cortos o antiguos
  (lo usa el build del despliegue para que la demo nunca se vea vacía).
"""
import os
import random
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from gym.models import Booking, ClassType, Profile, Session, book_session

DEMO_USERS = [
    ("admin", "Ana", "Gerente", Profile.Role.ADMIN),
    ("entrenador1", "Carlos", "Ruiz", Profile.Role.TRAINER),
    ("entrenador2", "Lucía", "Martín", Profile.Role.TRAINER),
    ("socio1", "Marta", "López", Profile.Role.MEMBER),
    ("socio2", "Javier", "Gómez", Profile.Role.MEMBER),
    ("socio3", "Sara", "Pérez", Profile.Role.MEMBER),
]
EXTRA_MEMBERS = [
    "Pablo Navarro", "Elena Torres", "David Romero", "Laura Díaz", "Sergio Molina", "Paula Ortega", "Álvaro Delgado",
    "Irene Castro", "Hugo Rubio", "Nerea Marín", "Raúl Sanz", "Claudia Iglesias", "Adrián Núñez", "Alba Medina",
    "Marcos Garrido", "Lorena Cortés", "Iván Santos", "Cristina Vega", "Rubén Prieto", "Beatriz León", "Óscar Herrera",
]

# (nombre, descripción, duración, popularidad 0-1)
CLASSES = [
    ("Spinning", "Ciclismo indoor de alta intensidad.", 45, 0.85),
    ("Cross Training", "Fuerza y acondicionamiento funcional.", 60, 0.75),
    ("Pilates", "Control postural, core y espalda.", 50, 0.65),
    ("Yoga", "Flexibilidad, respiración y equilibrio.", 60, 0.55),
]
# (hora, demanda relativa de la franja)
SLOTS = [(time(8, 0), 0.55), (time(10, 0), 0.35), (time(18, 0), 1.0), (time(19, 30), 0.9)]
SATURDAY_SLOTS = SLOTS[:2]

# Preferencias de los socios de prueba, para que el coach tenga historial con sentido.
PREFERENCES = {"socio1": ["Yoga", "Pilates"], "socio2": ["Spinning", "Cross Training"], "socio3": ["Pilates", "Spinning"]}


class Command(BaseCommand):
    help = "Crea usuarios de prueba, tipos de clase, sesiones y reservas de ejemplo."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra sesiones y reservas antes de cargar.")
        parser.add_argument("--reset-if-stale", action="store_true", help="Regenera solo si los datos son escasos o antiguos.")

    @transaction.atomic
    def handle(self, *args, reset=False, reset_if_stale=False, **opts):
        password = os.environ.get("DEMO_PASSWORD", "ReservaFit2026!")
        rng = random.Random(42)
        now = timezone.now()

        if reset_if_stale and Session.objects.exists():
            members = Profile.objects.filter(role=Profile.Role.MEMBER).count()
            horizon_ok = Session.objects.filter(starts_at__gte=now + timedelta(days=5)).exists()
            reset = members < 10 or not horizon_ok
            if not reset:
                self.stdout.write("Datos de demo al día; no se regeneran.")
        if reset:
            Booking.objects.all().delete()
            Session.objects.all().delete()

        users = {}
        for username, first, last, role in DEMO_USERS:
            user, _ = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": last})
            user.set_password(password)
            user.is_staff = user.is_superuser = role == Profile.Role.ADMIN
            user.save()
            Profile.objects.update_or_create(user=user, defaults={"role": role})
            users[username] = user
        for i, full in enumerate(EXTRA_MEMBERS, start=4):
            first, last = full.split(" ", 1)
            user, created = User.objects.get_or_create(username=f"socio{i}", defaults={"first_name": first, "last_name": last})
            if created:
                user.set_unusable_password()  # solo para estadísticas: no se puede entrar con ellos
                user.save()
            Profile.objects.update_or_create(user=user, defaults={"role": Profile.Role.MEMBER})

        types = {}
        for name, desc, minutes, _ in CLASSES:
            ct, _ = ClassType.objects.update_or_create(name=name, defaults={"description": desc, "duration_minutes": minutes})
            types[name] = ct
        popularity = {name: pop for name, _, _, pop in CLASSES}

        if Session.objects.exists():
            self.stdout.write("Ya hay sesiones; usa --reset para regenerarlas.")
            return

        members = list(User.objects.filter(profile__role=Profile.Role.MEMBER).order_by("id"))
        prefs = {m.id: PREFERENCES.get(m.username) or rng.sample(list(types), 2) for m in members}
        trainers = [users["entrenador1"], users["entrenador2"]]
        tz = timezone.get_current_timezone()
        today = timezone.localdate()
        names = list(types)
        sessions = 0
        weekly_load = {}  # (socio, semana) -> nº de reservas, para que nadie reserve 15 clases

        for offset in range(-28, 14):
            day = today + timedelta(days=offset)
            if day.weekday() == 6:  # domingo cerrado
                continue
            slots = SATURDAY_SLOTS if day.weekday() == 5 else SLOTS
            for i, (slot, slot_demand) in enumerate(slots):
                name = names[(offset + i) % len(names)]
                session = Session.objects.create(
                    class_type=types[name],
                    trainer=trainers[(offset + i) % 2],
                    starts_at=timezone.make_aware(datetime.combine(day, slot), tz),
                    capacity=rng.choice([6, 8, 10, 12, 12, 14]),
                )
                sessions += 1
                demand = popularity[name] * slot_demand * rng.uniform(0.85, 1.45)
                if offset > 0:  # el futuro aún se está llenando
                    demand *= max(0.3, 1 - offset / 12)
                wanted = round(session.capacity * demand)
                if 0 < offset <= 4 and slot_demand == 1.0 and popularity[name] >= 0.75:
                    # Clases punta muy demandadas: se llenan y generan lista de espera.
                    session.capacity = 6
                    session.save(update_fields=["capacity"])
                    wanted = session.capacity + rng.randint(1, 3)
                week = day.isocalendar()[1]
                pool = sorted(members, key=lambda m: (name not in prefs[m.id], rng.random()))
                picked = []
                for m in pool:
                    if len(picked) >= wanted:
                        break
                    if weekly_load.get((m.id, week), 0) >= 6 or (m.username == "socio1" and offset >= 0):
                        continue  # socio1 deja la semana libre para probar el coach
                    picked.append(m)
                    weekly_load[(m.id, week)] = weekly_load.get((m.id, week), 0) + 1
                for m in picked:
                    if session.is_past:
                        roll = rng.random()
                        Booking.objects.create(
                            session=session, member=m,
                            status=Booking.Status.CANCELLED if roll < 0.07 else Booking.Status.CONFIRMED,
                            attended=roll >= 0.07 and rng.random() < 0.86,
                        )
                    else:
                        book_session(session, m)

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {User.objects.count()} usuarios, {sessions} sesiones, {Booking.objects.count()} reservas."
        ))

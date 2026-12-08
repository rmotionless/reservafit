"""Carga datos de ejemplo y usuarios de prueba para cada rol.

Uso: python manage.py seed_demo [--reset]
La contraseña de los usuarios de prueba se toma de DEMO_PASSWORD (por defecto "ReservaFit2026!").
"""
import os
import random
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from gym.models import Booking, ClassType, Profile, Session, book_session

USERS = [
    ("admin", "Ana", "Gerente", Profile.Role.ADMIN),
    ("entrenador1", "Carlos", "Ruiz", Profile.Role.TRAINER),
    ("entrenador2", "Lucía", "Martín", Profile.Role.TRAINER),
    ("socio1", "Marta", "López", Profile.Role.MEMBER),
    ("socio2", "Javier", "Gómez", Profile.Role.MEMBER),
    ("socio3", "Sara", "Pérez", Profile.Role.MEMBER),
]

CLASSES = [
    ("Yoga", "Flexibilidad, respiración y equilibrio.", 60),
    ("Spinning", "Ciclismo indoor de alta intensidad.", 45),
    ("Cross Training", "Fuerza y acondicionamiento funcional.", 60),
    ("Pilates", "Control postural y core.", 50),
]

SLOTS = [time(8, 0), time(10, 0), time(18, 0), time(19, 30)]


class Command(BaseCommand):
    help = "Crea usuarios de prueba, tipos de clase, sesiones y reservas de ejemplo."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra sesiones y reservas antes de cargar.")

    @transaction.atomic
    def handle(self, *args, reset=False, **opts):
        password = os.environ.get("DEMO_PASSWORD", "ReservaFit2026!")
        random.seed(42)
        if reset:
            Booking.objects.all().delete()
            Session.objects.all().delete()

        users = {}
        for username, first, last, role in USERS:
            user, _ = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": last})
            user.set_password(password)
            user.is_staff = user.is_superuser = role == Profile.Role.ADMIN
            user.save()
            Profile.objects.update_or_create(user=user, defaults={"role": role})
            users[username] = user

        types = [
            ClassType.objects.get_or_create(name=n, defaults={"description": d, "duration_minutes": m})[0]
            for n, d, m in CLASSES
        ]
        trainers = [users["entrenador1"], users["entrenador2"]]
        members = [users["socio1"], users["socio2"], users["socio3"]]

        if Session.objects.exists():
            self.stdout.write("Ya hay sesiones; usa --reset para regenerarlas.")
            return

        tz = timezone.get_current_timezone()
        today = timezone.localdate()
        created = 0
        for offset in range(-3, 14):
            day = today + timedelta(days=offset)
            if day.weekday() == 6:  # domingo cerrado
                continue
            for i, slot in enumerate(SLOTS):
                session = Session.objects.create(
                    class_type=types[(offset + i) % len(types)],
                    trainer=trainers[(offset + i) % 2],
                    starts_at=timezone.make_aware(datetime.combine(day, slot), tz),
                    capacity=random.choice([2, 8, 10, 12]),
                )
                created += 1
                for m in random.sample(members, k=random.randint(0, 3)):
                    if session.is_past:
                        Booking.objects.create(session=session, member=m, attended=random.random() > 0.2)
                    else:
                        book_session(session, m)

        self.stdout.write(self.style.SUCCESS(f"Listo: {len(users)} usuarios, {created} sesiones, {Booking.objects.count()} reservas."))

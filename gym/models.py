from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone


class Profile(models.Model):
    class Role(models.TextChoices):
        ADMIN = "admin", "Administrador"
        TRAINER = "trainer", "Entrenador"
        MEMBER = "member", "Socio"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"


class ClassType(models.Model):
    name = models.CharField("nombre", max_length=80, unique=True)
    description = models.TextField("descripción", blank=True)
    duration_minutes = models.PositiveIntegerField("duración (min)", default=60)

    class Meta:
        ordering = ["name"]
        verbose_name = "tipo de clase"
        verbose_name_plural = "tipos de clase"

    def __str__(self):
        return self.name


class Session(models.Model):
    class_type = models.ForeignKey(ClassType, on_delete=models.CASCADE, related_name="sessions", verbose_name="tipo")
    trainer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sessions_taught",
        limit_choices_to={"profile__role": Profile.Role.TRAINER},
        verbose_name="entrenador",
    )
    starts_at = models.DateTimeField("inicio")
    capacity = models.PositiveIntegerField("aforo", default=12)

    class Meta:
        ordering = ["starts_at"]
        verbose_name = "sesión"
        verbose_name_plural = "sesiones"

    def __str__(self):
        return f"{self.class_type} · {timezone.localtime(self.starts_at):%d/%m %H:%M}"

    @property
    def confirmed_count(self):
        return self.bookings.filter(status=Booking.Status.CONFIRMED).count()

    @property
    def free_spots(self):
        return max(self.capacity - self.confirmed_count, 0)

    @property
    def is_past(self):
        return self.starts_at <= timezone.now()


class Booking(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmada"
        WAITLIST = "waitlist", "Lista de espera"
        CANCELLED = "cancelled", "Cancelada"

    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="bookings", verbose_name="sesión")
    member = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings", verbose_name="socio")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED)
    attended = models.BooleanField("asistió", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["session", "member"], name="unique_booking_per_session"),
        ]
        verbose_name = "reserva"
        verbose_name_plural = "reservas"

    def __str__(self):
        return f"{self.member} → {self.session} ({self.get_status_display()})"


# --- Lógica de negocio -----------------------------------------------------

def book_session(session: Session, member) -> Booking:
    """Reserva plaza: confirmada si hay hueco, si no a lista de espera.

    Se bloquea la fila de la sesión para evitar sobreventa con peticiones simultáneas.
    """
    with transaction.atomic():
        session = Session.objects.select_for_update().get(pk=session.pk)
        if session.is_past:
            raise ValidationError("No se puede reservar una sesión que ya ha empezado.")
        existing = Booking.objects.filter(session=session, member=member).first()
        if existing and existing.status != Booking.Status.CANCELLED:
            raise ValidationError("Ya tienes una reserva para esta sesión.")
        # Se calcula el hueco ANTES de guardar para no contarse a uno mismo.
        status = Booking.Status.CONFIRMED if session.free_spots > 0 else Booking.Status.WAITLIST
        if existing:  # volver a reservar tras cancelar: pasa al final de la cola
            existing.status = status
            existing.created_at = timezone.now()
            existing.save(update_fields=["status", "created_at"])
            return existing
        return Booking.objects.create(session=session, member=member, status=status)


def cancel_booking(booking: Booking) -> Booking:
    """Cancela y, si liberaba plaza confirmada, promociona al primero de la lista de espera."""
    with transaction.atomic():
        session = Session.objects.select_for_update().get(pk=booking.session_id)
        was_confirmed = booking.status == Booking.Status.CONFIRMED
        booking.status = Booking.Status.CANCELLED
        booking.save(update_fields=["status"])
        if was_confirmed:
            nxt = session.bookings.filter(status=Booking.Status.WAITLIST).order_by("created_at").first()
            if nxt:
                nxt.status = Booking.Status.CONFIRMED
                nxt.save(update_fields=["status"])
        return booking

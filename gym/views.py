from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import SessionForm
from .models import Booking, Profile, Session
from .permissions import role_of


def role_required(*roles):
    def decorator(view):
        @login_required
        def wrapped(request, *args, **kwargs):
            if role_of(request.user) not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapped
    return decorator


@login_required
def home(request):
    role = role_of(request.user)
    if role == Profile.Role.TRAINER:
        return redirect("trainer_sessions")
    if role == Profile.Role.ADMIN:
        return redirect("manager_dashboard")
    return redirect("schedule")


@role_required(Profile.Role.MEMBER)
def schedule(request):
    """Punto de montaje de la SPA de React (horario semanal)."""
    return render(request, "gym/schedule.html")


@role_required(Profile.Role.MEMBER)
def my_bookings(request):
    bookings = request.user.bookings.select_related("session__class_type", "session__trainer").order_by("-session__starts_at")
    return render(request, "gym/my_bookings.html", {"bookings": bookings})


@role_required(Profile.Role.TRAINER)
def trainer_sessions(request):
    sessions = (
        Session.objects.filter(trainer=request.user, starts_at__gte=timezone.now() - timezone.timedelta(days=7))
        .select_related("class_type")
        .prefetch_related("bookings")
    )
    return render(request, "gym/trainer_sessions.html", {"sessions": sessions})


@role_required(Profile.Role.TRAINER)
def trainer_session_detail(request, pk):
    session = get_object_or_404(Session.objects.select_related("class_type"), pk=pk, trainer=request.user)
    bookings = session.bookings.exclude(status=Booking.Status.CANCELLED).select_related("member")
    return render(request, "gym/trainer_session_detail.html", {"session": session, "bookings": bookings})


@require_POST
@role_required(Profile.Role.TRAINER)
def toggle_attendance(request, pk):
    booking = get_object_or_404(Booking, pk=pk, session__trainer=request.user, status=Booking.Status.CONFIRMED)
    booking.attended = not booking.attended
    booking.save(update_fields=["attended"])
    messages.success(request, f"Asistencia de {booking.member.get_full_name() or booking.member.username} actualizada.")
    return redirect("trainer_session_detail", pk=booking.session_id)


@role_required(Profile.Role.ADMIN)
def manager_dashboard(request):
    """Punto de montaje del panel de gerencia en React."""
    return render(request, "gym/dashboard.html")


@role_required(Profile.Role.ADMIN)
def manager_sessions(request):
    """Próximas sesiones del centro, para la gerencia."""
    sessions = (
        Session.objects.filter(starts_at__gte=timezone.now())
        .select_related("class_type", "trainer")
        .prefetch_related("bookings")[:60]
    )
    return render(request, "gym/manager_sessions.html", {"sessions": sessions})


@role_required(Profile.Role.ADMIN)
def manager_session_create(request):
    """Formulario validado para crear una sesión (y, si se pide, repetirla varias semanas)."""
    form = SessionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        created = form.save_all()
        n = len(created)
        messages.success(request, f"{'Sesión creada' if n == 1 else f'{n} sesiones creadas'}: {created[0]}.")
        return redirect("manager_sessions")
    return render(request, "gym/manager_session_form.html", {"form": form})

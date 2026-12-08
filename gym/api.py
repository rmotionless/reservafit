from datetime import timedelta

from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle

from .coach import recommend
from .models import Booking, Session, book_session, cancel_booking
from .permissions import IsManager, IsMember
from .serializers import BookingSerializer, SessionSerializer
from .stats import dashboard


class CoachThrottle(UserRateThrottle):
    """Cada consulta al coach puede costar una llamada a la API de IA: se limita por socio."""
    rate = "20/hour"



@api_view(["GET"])
@permission_classes([IsAuthenticated])
def session_list(request):
    """Sesiones de los próximos 7 días (o desde ?from=YYYY-MM-DD)."""
    start = timezone.now()
    if request.query_params.get("from"):
        try:
            start = timezone.make_aware(timezone.datetime.fromisoformat(request.query_params["from"]))
        except ValueError:
            return Response({"detail": "Fecha no válida."}, status=status.HTTP_400_BAD_REQUEST)
    qs = (
        Session.objects.filter(starts_at__gte=start, starts_at__lt=start + timedelta(days=7))
        .select_related("class_type", "trainer")
        .prefetch_related("bookings")
    )
    return Response(SessionSerializer(qs, many=True, context={"request": request}).data)


@api_view(["GET", "POST"])
@permission_classes([IsMember])
def booking_list(request):
    if request.method == "GET":
        qs = request.user.bookings.select_related("session__class_type", "session__trainer").prefetch_related("session__bookings")
        return Response(BookingSerializer(qs, many=True, context={"request": request}).data)
    serializer = BookingSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    try:
        booking = book_session(serializer.validated_data["session"], request.user)
    except ValidationError as e:
        return Response({"detail": e.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
    return Response(BookingSerializer(booking, context={"request": request}).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsMember])
def booking_cancel(request, pk):
    booking = get_object_or_404(Booking, pk=pk, member=request.user)
    if booking.status == Booking.Status.CANCELLED:
        return Response({"detail": "La reserva ya estaba cancelada."}, status=status.HTTP_400_BAD_REQUEST)
    if booking.session.is_past:
        return Response({"detail": "No se puede cancelar una sesión pasada."}, status=status.HTTP_400_BAD_REQUEST)
    cancel_booking(booking)
    return Response(BookingSerializer(booking, context={"request": request}).data)


@api_view(["GET"])
@permission_classes([IsManager])
def stats(request):
    """Métricas para el panel de gerencia (últimos 30 días y próximos 7)."""
    return Response(dashboard())


@api_view(["POST"])
@permission_classes([IsMember])
@throttle_classes([CoachThrottle])
def coach(request):
    """Coach IA: devuelve hasta 3 sesiones recomendadas con el motivo de cada una."""
    goal = str(request.data.get("goal", ""))
    result = recommend(request.user, goal)
    ids = [p["session_id"] for p in result["picks"]]
    sessions = {
        s.id: s
        for s in Session.objects.filter(id__in=ids).select_related("class_type", "trainer").prefetch_related("bookings")
    }
    picks = [
        {"reason": p["reason"], "session": SessionSerializer(sessions[p["session_id"]], context={"request": request}).data}
        for p in result["picks"]
        if p["session_id"] in sessions
    ]
    return Response({"source": result["source"], "summary": result["summary"], "picks": picks})

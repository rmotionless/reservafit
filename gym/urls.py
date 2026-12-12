from django.urls import path

from . import api, views

urlpatterns = [
    path("", views.home, name="home"),
    path("horario/", views.schedule, name="schedule"),
    path("mis-reservas/", views.my_bookings, name="my_bookings"),
    path("entrenador/", views.trainer_sessions, name="trainer_sessions"),
    path("entrenador/sesion/<int:pk>/", views.trainer_session_detail, name="trainer_session_detail"),
    path("entrenador/asistencia/<int:pk>/", views.toggle_attendance, name="toggle_attendance"),
    path("gerencia/", views.manager_dashboard, name="manager_dashboard"),
    path("gerencia/sesiones/", views.manager_sessions, name="manager_sessions"),
    path("gerencia/sesiones/nueva/", views.manager_session_create, name="manager_session_create"),
    path("api/stats/", api.stats, name="api_stats"),
    path("api/coach/", api.coach, name="api_coach"),
    path("api/sessions/", api.session_list, name="api_sessions"),
    path("api/bookings/", api.booking_list, name="api_bookings"),
    path("api/bookings/<int:pk>/cancel/", api.booking_cancel, name="api_booking_cancel"),
]

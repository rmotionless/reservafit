from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import Booking, ClassType, Profile, Session, book_session, cancel_booking


def make_user(username, role):
    u = User.objects.create_user(username, password="x-Pass-1234")
    u.profile.role = role
    u.profile.save()
    return u


class BookingLogicTests(TestCase):
    def setUp(self):
        self.trainer = make_user("t", Profile.Role.TRAINER)
        self.a = make_user("a", Profile.Role.MEMBER)
        self.b = make_user("b", Profile.Role.MEMBER)
        ct = ClassType.objects.create(name="Yoga")
        self.session = Session.objects.create(class_type=ct, trainer=self.trainer, starts_at=timezone.now() + timedelta(days=1), capacity=1)

    def test_profile_created_automatically(self):
        self.assertEqual(User.objects.create_user("new").profile.role, Profile.Role.MEMBER)

    def test_second_booking_goes_to_waitlist_when_full(self):
        self.assertEqual(book_session(self.session, self.a).status, Booking.Status.CONFIRMED)
        self.assertEqual(book_session(self.session, self.b).status, Booking.Status.WAITLIST)

    def test_cancel_promotes_waitlist(self):
        first = book_session(self.session, self.a)
        second = book_session(self.session, self.b)
        cancel_booking(first)
        second.refresh_from_db()
        self.assertEqual(second.status, Booking.Status.CONFIRMED)

    def test_cannot_book_twice(self):
        book_session(self.session, self.a)
        with self.assertRaises(ValidationError):
            book_session(self.session, self.a)

    def test_cannot_book_past_session(self):
        self.session.starts_at = timezone.now() - timedelta(hours=1)
        self.session.save()
        with self.assertRaises(ValidationError):
            book_session(self.session, self.a)

    def test_rebook_after_cancel(self):
        cancel_booking(book_session(self.session, self.a))
        self.assertEqual(book_session(self.session, self.a).status, Booking.Status.CONFIRMED)


@override_settings(SECURE_SSL_REDIRECT=False)
class ApiTests(TestCase):
    def setUp(self):
        self.trainer = make_user("t", Profile.Role.TRAINER)
        self.member = make_user("m", Profile.Role.MEMBER)
        ct = ClassType.objects.create(name="Spinning")
        self.session = Session.objects.create(class_type=ct, trainer=self.trainer, starts_at=timezone.now() + timedelta(hours=5), capacity=5)
        self.client = APIClient()

    def test_sessions_require_login(self):
        self.assertEqual(self.client.get("/api/sessions/").status_code, 403)

    def test_member_lists_and_books(self):
        self.client.force_authenticate(self.member)
        data = self.client.get("/api/sessions/").json()
        self.assertEqual(data[0]["free_spots"], 5)
        r = self.client.post("/api/bookings/", {"session_id": self.session.id}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(self.client.get("/api/sessions/").json()[0]["my_booking"]["status"], "confirmed")
        r = self.client.post(f"/api/bookings/{r.json()['id']}/cancel/")
        self.assertEqual(r.json()["status"], "cancelled")

    def test_trainer_cannot_book(self):
        self.client.force_authenticate(self.trainer)
        r = self.client.post("/api/bookings/", {"session_id": self.session.id}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_member_cannot_cancel_others_booking(self):
        other = make_user("o", Profile.Role.MEMBER)
        b = book_session(self.session, other)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(f"/api/bookings/{b.id}/cancel/").status_code, 404)


@override_settings(SECURE_SSL_REDIRECT=False)
class TrainerViewTests(TestCase):
    def setUp(self):
        self.trainer = make_user("t", Profile.Role.TRAINER)
        self.other_trainer = make_user("t2", Profile.Role.TRAINER)
        self.member = make_user("m", Profile.Role.MEMBER)
        ct = ClassType.objects.create(name="Pilates")
        self.session = Session.objects.create(class_type=ct, trainer=self.trainer, starts_at=timezone.now() + timedelta(hours=2))
        self.booking = book_session(self.session, self.member)

    def test_trainer_marks_attendance(self):
        self.client.force_login(self.trainer)
        self.client.post(reverse("toggle_attendance", args=[self.booking.pk]))
        self.booking.refresh_from_db()
        self.assertTrue(self.booking.attended)

    def test_other_trainer_cannot_see_session(self):
        self.client.force_login(self.other_trainer)
        self.assertEqual(self.client.get(reverse("trainer_session_detail", args=[self.session.pk])).status_code, 404)

    def test_member_cannot_open_trainer_panel(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("trainer_sessions")).status_code, 403)


# --- Panel de gerencia y coach IA ----------------------------------------------

import json
from types import SimpleNamespace
from unittest import mock

import httpx2 as httpx  # el SDK de Anthropic 2.x usa httpx2

from . import coach as coach_mod
from .stats import dashboard


class DemoDataMixin:
    def setUp(self):
        self.admin = make_user("gerente", Profile.Role.ADMIN)
        self.trainer = make_user("coach", Profile.Role.TRAINER)
        self.member = make_user("marta", Profile.Role.MEMBER)
        self.other = make_user("otro", Profile.Role.MEMBER)
        self.yoga = ClassType.objects.create(name="Yoga", description="Flexibilidad y respiración.")
        self.spin = ClassType.objects.create(name="Spinning", description="Cardio en bici.")
        now = timezone.now()
        # Historial: a Marta le gusta el Yoga
        past = Session.objects.create(class_type=self.yoga, trainer=self.trainer, starts_at=now - timedelta(days=2), capacity=4)
        Booking.objects.create(session=past, member=self.member, attended=True)
        Booking.objects.create(session=past, member=self.other, attended=False)
        self.next_yoga = Session.objects.create(class_type=self.yoga, trainer=self.trainer, starts_at=now + timedelta(days=1), capacity=2)
        self.next_spin = Session.objects.create(class_type=self.spin, trainer=self.trainer, starts_at=now + timedelta(days=2), capacity=1)
        book_session(self.next_spin, self.other)  # llena el spinning
        self.full_member = make_user("tercero", Profile.Role.MEMBER)
        book_session(self.next_spin, self.full_member)  # → lista de espera


@override_settings(SECURE_SSL_REDIRECT=False)
class StatsTests(DemoDataMixin, TestCase):
    def test_kpis_and_breakdowns(self):
        data = dashboard()
        k = data["kpis"]
        # aforo 4+2+1=7, confirmadas 2+0+1=3
        self.assertEqual(k["occupancy"], round(100 * 3 / 7, 1))
        self.assertEqual(k["attendance"], 50.0)  # 1 de 2 asistió
        self.assertEqual(k["waitlist"], 1)
        self.assertEqual(k["upcoming_bookings"], 1)
        self.assertEqual({c["name"] for c in data["by_class"]}, {"Yoga", "Spinning"})
        self.assertEqual(data["hot_sessions"][0]["id"], self.next_spin.id)
        self.assertTrue(any("lista de espera" in t for t in data["insights"]))

    def test_stats_api_only_for_manager(self):
        client = APIClient()
        client.force_authenticate(self.member)
        self.assertEqual(client.get(reverse("api_stats")).status_code, 403)
        client.force_authenticate(self.admin)
        res = client.get(reverse("api_stats"))
        self.assertEqual(res.status_code, 200)
        self.assertIn("by_hour", res.json())

    def test_manager_lands_on_dashboard(self):
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get(reverse("home")), reverse("manager_dashboard"))


@override_settings(SECURE_SSL_REDIRECT=False, ANTHROPIC_API_KEY="")
class CoachRulesTests(DemoDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        coach_mod.cache.clear()

    def test_rules_follow_goal_and_skip_booked(self):
        res = coach_mod.recommend(self.member, "Quiero ganar flexibilidad")
        self.assertEqual(res["source"], "rules")
        self.assertEqual(res["picks"][0]["session_id"], self.next_yoga.id)
        self.assertIn("objetivo", res["picks"][0]["reason"])

        book_session(self.next_yoga, self.member)
        coach_mod.cache.clear()
        ids = [p["session_id"] for p in coach_mod.recommend(self.member, "flexibilidad")["picks"]]
        self.assertNotIn(self.next_yoga.id, ids)

    def test_api_returns_serialized_sessions(self):
        client = APIClient()
        client.force_authenticate(self.member)
        res = client.post(reverse("api_coach"), {"goal": "cardio"}, format="json")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["source"], "rules")
        self.assertIn("class_name", body["picks"][0]["session"])

    def test_trainer_cannot_use_coach(self):
        client = APIClient()
        client.force_authenticate(self.trainer)
        self.assertEqual(client.post(reverse("api_coach"), {}, format="json").status_code, 403)


@override_settings(SECURE_SSL_REDIRECT=False, ANTHROPIC_API_KEY="test-key", ANTHROPIC_MODEL="claude-opus-5-5")
class CoachAITests(DemoDataMixin, TestCase):
    def setUp(self):
        super().setUp()
        coach_mod.cache.clear()

    def fake_client(self, advice=None, stop_reason="end_turn", error=None):
        parse = mock.Mock()
        if error:
            parse.side_effect = error
        else:
            parse.return_value = SimpleNamespace(stop_reason=stop_reason, parsed_output=advice)
        return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse))), parse

    def test_uses_claude_and_drops_unknown_ids(self):
        advice = coach_mod.CoachAdvice(summary="¡Vamos, Marta!", picks=[
            coach_mod.Pick(session_id=999999, reason="inventada"),
            coach_mod.Pick(session_id=self.next_yoga.id, reason="Te encanta el yoga."),
        ])
        client, parse = self.fake_client(advice)
        with mock.patch.object(coach_mod, "_client", return_value=client):
            res = coach_mod.recommend(self.member, "relajarme")
        self.assertEqual(res["source"], "ai")
        self.assertEqual([p["session_id"] for p in res["picks"]], [self.next_yoga.id])
        kwargs = parse.call_args.kwargs
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertEqual(kwargs["fallbacks"], "default")
        self.assertIs(kwargs["output_format"], coach_mod.CoachAdvice)
        payload = json.loads(kwargs["messages"][0]["content"])
        self.assertEqual(payload["objetivo"], "relajarme")

    def test_falls_back_to_rules_on_error_or_refusal(self):
        client, _ = self.fake_client(error=RuntimeError("sin red"))
        with mock.patch.object(coach_mod, "_client", return_value=client):
            self.assertEqual(coach_mod.recommend(self.member, "a")["source"], "rules")
        coach_mod.cache.clear()
        client, _ = self.fake_client(advice=None, stop_reason="refusal")
        with mock.patch.object(coach_mod, "_client", return_value=client):
            self.assertEqual(coach_mod.recommend(self.member, "b")["source"], "rules")

    def test_real_sdk_builds_valid_request(self):
        """Usa el SDK real con un transporte simulado para comprobar la petición HTTP."""
        import anthropic

        seen = {}

        def handler(request: httpx.Request):
            seen["headers"] = request.headers
            seen["body"] = json.loads(request.content)
            text = json.dumps({"summary": "Hola", "picks": [{"session_id": self.next_yoga.id, "reason": "Yoga."}]})
            return httpx.Response(200, json={
                "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
                "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
                "usage": {"input_tokens": 10, "output_tokens": 10},
            })

        real = anthropic.Anthropic(api_key="test-key", http_client=httpx.Client(transport=httpx.MockTransport(handler)))
        with mock.patch.object(coach_mod, "_client", return_value=real):
            res = coach_mod.recommend(self.member, "yoga")
        self.assertEqual(res["source"], "ai")
        self.assertIn("server-side-fallback-2026-07-01", seen["headers"]["anthropic-beta"])
        body = seen["body"]
        self.assertEqual(body["fallbacks"], "default")
        self.assertEqual(body["output_config"]["effort"], "low")
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")


# --- Formulario de alta de sesiones (gerencia) ---------------------------------

from .forms import SessionForm


@override_settings(SECURE_SSL_REDIRECT=False)
class SessionFormTests(TestCase):
    def setUp(self):
        self.manager = make_user("g", Profile.Role.ADMIN)
        self.trainer = make_user("t", Profile.Role.TRAINER)
        self.member = make_user("m", Profile.Role.MEMBER)
        self.ct = ClassType.objects.create(name="Yoga", duration_minutes=60)
        self.start = (timezone.now() + timedelta(days=2)).replace(hour=18, minute=0, second=0, microsecond=0)

    def data(self, **kw):
        d = {
            "class_type": self.ct.pk,
            "trainer": self.trainer.pk,
            "starts_at": timezone.localtime(self.start).strftime("%Y-%m-%dT%H:%M"),
            "capacity": 12,
            "repeat_weeks": 0,
        }
        d.update(kw)
        return d

    def test_creates_session_and_weekly_repeats(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("manager_session_create"), self.data(repeat_weeks=2))
        self.assertRedirects(r, reverse("manager_sessions"))
        starts = list(Session.objects.order_by("starts_at").values_list("starts_at", flat=True))
        self.assertEqual(len(starts), 3)
        self.assertEqual(starts[2] - starts[0], timedelta(weeks=2))

    def test_rejects_past_date_and_bad_capacity(self):
        past = timezone.localtime(timezone.now() - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        form = SessionForm(self.data(starts_at=past, capacity=0))
        self.assertFalse(form.is_valid())
        self.assertIn("starts_at", form.errors)
        self.assertIn("capacity", form.errors)

    def test_rejects_trainer_overlap(self):
        Session.objects.create(class_type=self.ct, trainer=self.trainer, starts_at=self.start + timedelta(minutes=30))
        form = SessionForm(self.data())
        self.assertFalse(form.is_valid())
        self.assertIn("se solapa", str(form.non_field_errors()))
        # Una hora después ya no se solapa (la clase dura 60 minutos).
        later = timezone.localtime(self.start + timedelta(minutes=90)).strftime("%Y-%m-%dT%H:%M")
        self.assertTrue(SessionForm(self.data(starts_at=later)).is_valid())

    def test_only_trainers_can_be_assigned(self):
        form = SessionForm(self.data(trainer=self.member.pk))
        self.assertFalse(form.is_valid())
        self.assertIn("trainer", form.errors)

    def test_only_manager_can_open_form(self):
        self.client.force_login(self.trainer)
        self.assertEqual(self.client.get(reverse("manager_session_create")).status_code, 403)

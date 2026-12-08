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

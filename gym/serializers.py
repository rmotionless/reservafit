from rest_framework import serializers

from .models import Booking, Session


class SessionSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="class_type.name", read_only=True)
    duration_minutes = serializers.IntegerField(source="class_type.duration_minutes", read_only=True)
    trainer_name = serializers.SerializerMethodField()
    free_spots = serializers.IntegerField(read_only=True)
    my_booking = serializers.SerializerMethodField()

    class Meta:
        model = Session
        fields = ["id", "class_name", "duration_minutes", "trainer_name", "starts_at", "capacity", "free_spots", "my_booking"]

    def get_trainer_name(self, obj):
        return obj.trainer.get_full_name() or obj.trainer.username

    def get_my_booking(self, obj):
        user = self.context["request"].user
        b = next((b for b in obj.bookings.all() if b.member_id == user.id and b.status != Booking.Status.CANCELLED), None)
        return {"id": b.id, "status": b.status} if b else None


class BookingSerializer(serializers.ModelSerializer):
    session = SessionSerializer(read_only=True)
    session_id = serializers.PrimaryKeyRelatedField(queryset=Session.objects.all(), source="session", write_only=True)

    class Meta:
        model = Booking
        fields = ["id", "session", "session_id", "status", "attended", "created_at"]
        read_only_fields = ["status", "attended", "created_at"]

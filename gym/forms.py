from datetime import timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import ClassType, Profile, Session

MAX_CAPACITY = 60
MAX_REPEAT_WEEKS = 8


class SessionForm(forms.ModelForm):
    """Alta de sesiones por la gerencia, con validación de negocio en el servidor."""

    repeat_weeks = forms.IntegerField(
        label="Repetir las semanas siguientes",
        min_value=0,
        max_value=MAX_REPEAT_WEEKS,
        initial=0,
        required=False,
        help_text=f"0 crea solo esta sesión. Hasta {MAX_REPEAT_WEEKS} semanas más, mismo día y hora.",
    )

    class Meta:
        model = Session
        fields = ["class_type", "trainer", "starts_at", "capacity"]
        widgets = {
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }
        help_texts = {"capacity": f"Entre 1 y {MAX_CAPACITY} plazas."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["class_type"].queryset = ClassType.objects.order_by("name")
        self.fields["trainer"].queryset = (
            get_user_model().objects.filter(profile__role=Profile.Role.TRAINER).order_by("first_name", "username")
        )
        self.fields["trainer"].label_from_instance = lambda u: u.get_full_name() or u.username
        self.fields["starts_at"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["capacity"].widget.attrs.update(min=1, max=MAX_CAPACITY)

    def clean_starts_at(self):
        starts_at = self.cleaned_data["starts_at"]
        if starts_at <= timezone.now():
            raise forms.ValidationError("La sesión tiene que empezar en el futuro.")
        return starts_at

    def clean_capacity(self):
        capacity = self.cleaned_data["capacity"]
        if not 1 <= capacity <= MAX_CAPACITY:
            raise forms.ValidationError(f"El aforo tiene que estar entre 1 y {MAX_CAPACITY} plazas.")
        return capacity

    def clean(self):
        cleaned = super().clean()
        class_type = cleaned.get("class_type")
        trainer = cleaned.get("trainer")
        starts_at = cleaned.get("starts_at")
        if not (class_type and trainer and starts_at):
            return cleaned
        cleaned["repeat_weeks"] = cleaned.get("repeat_weeks") or 0
        duration = timedelta(minutes=class_type.duration_minutes)
        for start in self.start_times():
            clash = self._trainer_clash(trainer, start, start + duration)
            if clash:
                when = timezone.localtime(start).strftime("%d/%m a las %H:%M")
                raise forms.ValidationError(
                    f"{trainer.get_full_name() or trainer.username} ya tiene «{clash.class_type}» "
                    f"que se solapa con la sesión del {when}."
                )
        return cleaned

    def start_times(self):
        start = self.cleaned_data["starts_at"]
        return [start + timedelta(weeks=i) for i in range(self.cleaned_data.get("repeat_weeks", 0) + 1)]

    @staticmethod
    def _trainer_clash(trainer, start, end):
        """Devuelve una sesión del entrenador que se solape con [start, end), si existe."""
        nearby = Session.objects.filter(
            trainer=trainer, starts_at__lt=end, starts_at__gt=start - timedelta(hours=4)
        ).select_related("class_type")
        for other in nearby:
            if other.starts_at + timedelta(minutes=other.class_type.duration_minutes) > start:
                return other
        return None

    def save_all(self):
        """Crea la sesión y sus repeticiones semanales."""
        base = self.cleaned_data
        return [
            Session.objects.create(
                class_type=base["class_type"], trainer=base["trainer"], starts_at=start, capacity=base["capacity"]
            )
            for start in self.start_times()
        ]

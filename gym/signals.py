from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_profile(sender, instance, created, **kwargs):
    """Todo usuario nuevo tiene perfil; los superusuarios son administradores."""
    if created:
        role = Profile.Role.ADMIN if instance.is_superuser else Profile.Role.MEMBER
        Profile.objects.get_or_create(user=instance, defaults={"role": role})

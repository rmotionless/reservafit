from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User

from .models import Booking, ClassType, Profile, Session


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False


class UserAdmin(BaseUserAdmin):
    inlines = [ProfileInline]
    list_display = ["username", "first_name", "last_name", "email", "role"]

    @admin.display(description="Rol")
    def role(self, obj):
        return obj.profile.get_role_display() if hasattr(obj, "profile") else "-"


admin.site.unregister(User)
admin.site.register(User, UserAdmin)


@admin.register(ClassType)
class ClassTypeAdmin(admin.ModelAdmin):
    list_display = ["name", "duration_minutes"]
    search_fields = ["name"]


class BookingInline(admin.TabularInline):
    model = Booking
    extra = 0


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ["class_type", "trainer", "starts_at", "capacity", "free_spots"]
    list_filter = ["class_type", "trainer"]
    date_hierarchy = "starts_at"
    inlines = [BookingInline]


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["member", "session", "status", "attended", "created_at"]
    list_filter = ["status", "attended"]


admin.site.site_header = "ReservaFit · Administración"
admin.site.site_title = "ReservaFit"

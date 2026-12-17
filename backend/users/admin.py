from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class BoondockUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("BoondockBase", {"fields": ("display_name", "default_vehicle_clearance")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Account", {"fields": ("email", "display_name", "default_vehicle_clearance")}),
    )
    list_display = ("username", "email", "display_name", "default_vehicle_clearance", "is_staff")

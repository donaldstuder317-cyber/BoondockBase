from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class BoondockUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Vehicle", {"fields": ("default_vehicle_clearance",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Account", {"fields": ("email", "default_vehicle_clearance")}),
    )
    list_display = ("username", "email", "default_vehicle_clearance", "is_staff")
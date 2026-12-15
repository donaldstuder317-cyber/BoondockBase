from django.contrib import admin

from .models import Basecamp


@admin.register(Basecamp)
class BasecampAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "land_status", "vehicle_clearance", "cell_signal", "created_at")
    list_filter = ("land_status", "vehicle_clearance")
    search_fields = ("name", "user__username", "location_query")
    readonly_fields = ("created_at", "updated_at")

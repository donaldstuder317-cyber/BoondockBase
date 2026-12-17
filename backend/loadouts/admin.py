from django.contrib import admin

from .models import LoadoutItem


@admin.register(LoadoutItem)
class LoadoutItemAdmin(admin.ModelAdmin):
    list_display = ("item_name", "quantity", "category", "is_packed", "basecamp", "created_at")
    list_filter = ("category", "is_packed")
    search_fields = ("item_name", "basecamp__name", "basecamp__user__username")
    readonly_fields = ("created_at", "updated_at")

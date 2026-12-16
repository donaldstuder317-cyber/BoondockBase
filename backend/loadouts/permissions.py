from rest_framework.permissions import BasePermission


class IsItemOwner(BasePermission):
    """An item belongs to whoever owns its basecamp. Defense in depth: the queryset is already filtered."""

    def has_object_permission(self, request, view, obj):
        return obj.basecamp.user_id == request.user.id

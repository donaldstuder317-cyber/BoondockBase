from rest_framework.permissions import BasePermission


class IsOwner(BasePermission):
    """Object-level guard. The queryset is already filtered, so this is defense in depth."""

    def has_object_permission(self, request, view, obj):
        return obj.user_id == request.user.id

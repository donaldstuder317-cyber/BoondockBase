from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle

from basecamps.permissions import IsOwner

from .models import Pin
from .serializers import PinSerializer

MAX_PINS_PER_USER = 200


class PinViewSet(viewsets.ModelViewSet):
    """Full CRUD on the signed-in user's own pins. Other users' pins simply don't exist (404)."""

    serializer_class = PinSerializer
    permission_classes = [IsAuthenticated, IsOwner]
    throttle_scope = "pin_write"

    def get_throttles(self):
        if self.request.method in SAFE_METHODS:
            return []  # drawing the map is free; only writes are limited
        return [ScopedRateThrottle()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no real user
            return Pin.objects.none()
        return Pin.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        with transaction.atomic():
            # Lock the user's row so two simultaneous drops take turns and cannot both pass the count.
            get_user_model().objects.select_for_update().get(pk=self.request.user.pk)
            if Pin.objects.filter(user=self.request.user).count() >= MAX_PINS_PER_USER:
                raise ValidationError(
                    {"non_field_errors": [f"You can keep up to {MAX_PINS_PER_USER} pins: delete one to add another"]}
                )
            serializer.save(user=self.request.user)  # the owner comes from the session, never from the body

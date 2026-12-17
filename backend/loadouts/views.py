from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle

from basecamps.models import Basecamp

from .models import LoadoutItem
from .permissions import IsItemOwner
from .serializers import ItemFilterSerializer, LoadoutItemSerializer

MAX_ITEMS_PER_BASECAMP = 100


class WriteThrottleMixin:
    """Rate-limit writes only; reading a checklist is always free."""

    throttle_scope = "loadout_write"

    def get_throttles(self):
        if self.request.method in SAFE_METHODS:
            return []
        return [ScopedRateThrottle()]


@extend_schema_view(
    get=extend_schema(parameters=[OpenApiParameter("category", str, enum=["water_food", "power", "recovery", "shelter"])]),
)
class BasecampItemListCreateView(WriteThrottleMixin, generics.ListCreateAPIView):
    """GET/POST /api/basecamps/<basecamp_id>/items/"""

    serializer_class = LoadoutItemSerializer
    permission_classes = [IsAuthenticated]

    def get_basecamp(self):
        # Someone else's basecamp is indistinguishable from one that doesn't exist: 404.
        return get_object_or_404(
            Basecamp.objects.filter(user=self.request.user), pk=self.kwargs["basecamp_id"]
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no real user
            return LoadoutItem.objects.none()

        queryset = self.get_basecamp().items.all()
        filters = ItemFilterSerializer(data=self.request.query_params)
        filters.is_valid(raise_exception=True)
        if "category" in filters.validated_data:
            queryset = queryset.filter(category=filters.validated_data["category"])
        return queryset

    def perform_create(self, serializer):
        with transaction.atomic():
            # Lock the basecamp row so two simultaneous adds take turns and cannot both pass the count.
            # Ownership is re-checked under the lock; a basecamp deleted mid-request is a 404, not a 500.
            basecamp = get_object_or_404(
                Basecamp.objects.select_for_update().filter(user=self.request.user),
                pk=self.kwargs["basecamp_id"],
            )
            if basecamp.items.count() >= MAX_ITEMS_PER_BASECAMP:
                raise ValidationError(
                    {"non_field_errors": [f"A loadout can hold up to {MAX_ITEMS_PER_BASECAMP} items"]}
                )
            serializer.save(basecamp=basecamp)  # the owner comes from the URL, never from the body


class LoadoutItemDetailView(WriteThrottleMixin, generics.RetrieveUpdateDestroyAPIView):
    """GET/PUT/PATCH/DELETE /api/items/<id>/"""

    serializer_class = LoadoutItemSerializer
    permission_classes = [IsAuthenticated, IsItemOwner]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no real user
            return LoadoutItem.objects.none()
        return LoadoutItem.objects.filter(basecamp__user=self.request.user).select_related("basecamp")

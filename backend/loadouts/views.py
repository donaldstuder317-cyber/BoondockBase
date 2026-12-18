from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from basecamps.models import Basecamp

from .models import LoadoutItem
from .permissions import IsItemOwner
from .presets import PRESETS, PRESETS_BY_KEY
from .serializers import ApplyPresetSerializer, ItemFilterSerializer, LoadoutItemSerializer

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


@extend_schema_view(get=extend_schema(summary="The five preset loadouts", responses={200: OpenApiTypes.OBJECT}))
class PresetListView(APIView):
    """GET /api/loadout-presets/: fixed data, the same for everyone, but only for signed-in users."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            [
                {
                    "key": preset["key"],
                    "name": preset["name"],
                    "tagline": preset["tagline"],
                    "description": preset["description"],
                    "item_count": len(preset["items"]),
                    "items": preset["items"],
                }
                for preset in PRESETS
            ]
        )


@extend_schema_view(
    post=extend_schema(
        summary="Add a preset to a basecamp's loadout, or replace the loadout with it",
        request=ApplyPresetSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
)
class ApplyPresetView(WriteThrottleMixin, APIView):
    """POST /api/basecamps/<id>/items/apply-preset/ {"preset": "survivalist", "mode": "add" | "replace"}"""

    permission_classes = [IsAuthenticated]

    def post(self, request, basecamp_id):
        serializer = ApplyPresetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        preset = PRESETS_BY_KEY[serializer.validated_data["preset"]]
        mode = serializer.validated_data["mode"]

        with transaction.atomic():
            # The same row lock as a single "add item": two requests take turns, and the cap holds.
            basecamp = get_object_or_404(
                Basecamp.objects.select_for_update().filter(user=request.user), pk=basecamp_id
            )
            removed = 0
            if mode == "replace":
                removed, _ = basecamp.items.all().delete()
                have = set()
            else:
                have = {name.lower() for name in basecamp.items.values_list("item_name", flat=True)}
            new_items = [item for item in preset["items"] if item["item_name"].lower() not in have]
            current = basecamp.items.count()
            if current + len(new_items) > MAX_ITEMS_PER_BASECAMP:
                # Raised inside the transaction, so a failed "replace" rolls its delete back too.
                raise ValidationError(
                    {
                        "non_field_errors": [
                            f"A loadout can hold up to {MAX_ITEMS_PER_BASECAMP} items: "
                            f"this preset adds {len(new_items)} to your {current}"
                        ]
                    }
                )
            LoadoutItem.objects.bulk_create([LoadoutItem(basecamp=basecamp, **item) for item in new_items])

        return Response(
            {
                "added": len(new_items),
                "skipped": len(preset["items"]) - len(new_items),
                "removed": removed,
                "items": LoadoutItemSerializer(basecamp.items.all(), many=True).data,
            }
        )

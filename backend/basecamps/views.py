from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from pins.services import CLEANUP_RADIUS_MI, delete_pins_for, pins_to_delete

from .models import Basecamp
from .permissions import IsOwner
from .serializers import BasecampSerializer
from .filters import filter_basecamps


@extend_schema_view(
    list=extend_schema(parameters=[
        OpenApiParameter("vehicle_clearance", str, description="tent, awd, 4x4 or camper_van"),
        OpenApiParameter("land_status", str, description="public (BLM or USFS), or an exact status"),
        OpenApiParameter("min_signal", int, description="Minimum cell signal, 0 to 4"),
    ]),
)
class BasecampViewSet(viewsets.ModelViewSet):
    """Full CRUD on the logged-in user's own basecamps. Other users' rows simply don't exist (404)."""

    serializer_class = BasecampSerializer
    permission_classes = [IsAuthenticated, IsOwner]
    throttle_scope = "basecamp_write"

    def get_throttles(self):
        # Writes (and re-verify) can call Nominatim, Open-Meteo and PAD-US, so they are rate limited.
        if self.request.method in SAFE_METHODS:
            return []
        return [ScopedRateThrottle()]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation has no real user
            return Basecamp.objects.none()

        queryset = Basecamp.objects.filter(user=self.request.user).annotate(
            # Counted by the database in the same query, so listing 50 basecamps is still one query.
            gear_total=Count("items"),
            gear_packed=Count("items", filter=Q(items__is_packed=True)),
        )
        if self.action == "list":  # filters apply to the list only, never to one basecamp's detail
            queryset = filter_basecamps(queryset, self.request.query_params)
        return queryset

    def perform_destroy(self, instance):
        with transaction.atomic():
            # Take turns with any other delete by this user, so each one sees the basecamps that really remain.
            get_user_model().objects.select_for_update().get(pk=instance.user_id)
            instance.refresh_from_db()  # coordinates may have changed while waiting for the lock
            delete_pins_for(instance)  # only this user's pins, see pins/services.py for the rule
            instance.delete()

    @extend_schema(
        summary="How many of my map pins would be deleted along with this basecamp",
        responses={200: OpenApiTypes.OBJECT},
    )
    @action(detail=True, methods=["get"], url_path="pin-cleanup")
    def pin_cleanup(self, request, pk=None):
        basecamp = self.get_object()
        return Response({"count": len(pins_to_delete(basecamp)), "radius_miles": CLEANUP_RADIUS_MI})

    @extend_schema(summary="Re-run the elevation and land-status lookups", request=None)
    @action(detail=True, methods=["post"])
    def reverify(self, request, pk=None):
        """Re-run the elevation and land-status lookups, e.g. after a stored "unavailable"."""
        basecamp = self.get_object()
        serializer = self.get_serializer(basecamp)
        serializer.reverify(basecamp)
        return Response(self.get_serializer(basecamp).data)

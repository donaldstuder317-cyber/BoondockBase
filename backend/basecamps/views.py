from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from django.db.models import Count, Q
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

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

    @extend_schema(summary="Re-run the elevation and land-status lookups", request=None)
    @action(detail=True, methods=["post"])
    def reverify(self, request, pk=None):
        """Re-run the elevation and land-status lookups, e.g. after a stored "unavailable"."""
        basecamp = self.get_object()
        serializer = self.get_serializer(basecamp)
        serializer.reverify(basecamp)
        return Response(self.get_serializer(basecamp).data)

from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .serializers import CoordinateSerializer, LocateQuerySerializer
from .services import (
    LOCATION_NOT_FOUND_MESSAGE,
    ExternalServiceError,
    LocationNotFound,
    check_land_status,
    get_conditions,
    resolve_location,
)



class LandCheckView(APIView):
    """GET /api/scout/land-check/?lat=&lon=  ->  {"status": ..., "unit_name": ...}"""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout"

    def get(self, request):
        serializer = CoordinateSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        lat, lon = serializer.validated_data["lat"], serializer.validated_data["lon"]
        return Response(check_land_status(lat, lon))


class LocateView(APIView):
    """GET /api/scout/locate/?q=86001  ->  coordinates, elevation and land status in one call."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout_locate"  # costlier (up to 3 upstream calls), so a tighter limit

    def get(self, request):
        serializer = LocateQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            return Response(resolve_location(serializer.validated_data["q"]))
        except LocationNotFound:
            return Response({"detail": LOCATION_NOT_FOUND_MESSAGE}, status=404)
        except ExternalServiceError:
            return Response(
                {"detail": "Location lookup is unavailable right now — try again"}, status=503
            )

class ConditionsView(APIView):
    """GET /api/scout/conditions/?lat=&lon=  ->  current conditions, 7-day forecast, advisory."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout_conditions"

    def get(self, request):
        serializer = CoordinateSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        lat, lon = serializer.validated_data["lat"], serializer.validated_data["lon"]
        try:
            return Response(get_conditions(lat, lon))
        except ExternalServiceError:
            return Response(
                {"detail": "Weather temporarily unavailable — refresh to retry"}, status=503
            )

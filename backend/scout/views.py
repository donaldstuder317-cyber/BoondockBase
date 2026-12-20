from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .serializers import CoordinateSerializer, LocateQuerySerializer
from .services import (
    LOCATION_NOT_FOUND_MESSAGE,
    ExternalServiceError,
    LocationNotFound,
    check_land_status,
    discover,
    get_conditions,
    inspect_point,
    resolve_location,
    suggest_places,
)

LAT = OpenApiParameter("lat", OpenApiTypes.FLOAT, OpenApiParameter.QUERY, description="Latitude, -90 to 90")
LON = OpenApiParameter("lon", OpenApiTypes.FLOAT, OpenApiParameter.QUERY, description="Longitude, -180 to 180")
Q = OpenApiParameter("q", OpenApiTypes.STR, OpenApiParameter.QUERY, description="Town, ZIP, place or 'lat, lon' (max 200 characters)")


@extend_schema_view(get=extend_schema(summary="Land status of a point (USGS PAD-US)", parameters=[LAT, LON], responses={200: OpenApiTypes.OBJECT}))
class LandCheckView(APIView):
    """GET /api/scout/land-check/?lat=&lon=  ->  {"status": ..., "unit_name": ...}"""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout"

    def get(self, request):
        serializer = CoordinateSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        lat, lon = serializer.validated_data["lat"], serializer.validated_data["lon"]
        return Response(check_land_status(lat, lon))


@extend_schema_view(get=extend_schema(summary="Geocode a place and verify it (coordinates, elevation, land status)", parameters=[Q], responses={200: OpenApiTypes.OBJECT}))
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


@extend_schema_view(get=extend_schema(summary="Place suggestions while typing (Photon, OpenStreetMap data)", parameters=[Q], responses={200: OpenApiTypes.OBJECT}))
class SuggestView(APIView):
    """GET /api/scout/suggest/?q=flag  ->  {"results": [{"label", "latitude", "longitude"}, ...]}"""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout_suggest"

    def get(self, request):
        serializer = LocateQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            return Response({"results": suggest_places(serializer.validated_data["q"])})
        except ExternalServiceError:
            return Response({"detail": "Place suggestions are unavailable right now — press Enter to search"}, status=503)


@extend_schema_view(get=extend_schema(summary="Current weather, 7-day forecast and advisory (Open-Meteo)", parameters=[LAT, LON], responses={200: OpenApiTypes.OBJECT}))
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


@extend_schema_view(get=extend_schema(summary="Nearby dispersed campsites with land status (OpenStreetMap Overpass)", parameters=[Q], responses={200: OpenApiTypes.OBJECT}))
class DiscoverView(APIView):
    """GET /api/scout/discover/?q=Flagstaff, AZ  ->  nearby dispersed campsites with land status."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout_discover"

    def get(self, request):
        serializer = LocateQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        q = serializer.validated_data["q"]
        try:
            return Response(discover(q))
        except LocationNotFound:
            return Response(
                {"detail": f"No location found for '{q[:60]}' — try a nearby town or ZIP"}, status=404
            )
        except ExternalServiceError:
            return Response({"detail": "Map service busy — try again in a moment"}, status=503)


@extend_schema_view(get=extend_schema(summary="Land status and elevation of a tapped point", parameters=[LAT, LON], responses={200: OpenApiTypes.OBJECT}))
class InspectView(APIView):
    """GET /api/scout/inspect/?lat=&lon=  ->  land status and elevation of one tapped point."""

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "scout"

    def get(self, request):
        serializer = CoordinateSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        lat, lon = serializer.validated_data["lat"], serializer.validated_data["lon"]
        return Response(inspect_point(lat, lon))

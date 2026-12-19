from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from decimal import Decimal

from django.db import IntegrityError, transaction

from rest_framework import serializers
from rest_framework.exceptions import APIException

from scout.services import (
    LOCATION_NOT_FOUND_MESSAGE,
    ExternalServiceError,
    LocationNotFound,
    coordinates_for,
    describe_point,
)

from .models import Basecamp

MAX_BASECAMPS_PER_USER = 50
NOTES_MAX_LENGTH = 2000

REQUIRED = {"required": "Required field", "blank": "Required field"}


class LocationServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Location lookup is unavailable right now — try again"
    default_code = "location_service_unavailable"


def _to_decimal(value):
    return Decimal(f"{float(value):.6f}")


class AlreadySaved(APIException):
    status_code = 409
    default_code = "already_saved"

    def __init__(self, existing_id):
        super().__init__({"detail": "You've already saved this site", "existing_id": str(existing_id)})


class BasecampSerializer(serializers.ModelSerializer):
    # Optional: if the client omits them, the server geocodes location_query itself.
    gear_packed_count = serializers.SerializerMethodField()
    gear_total_count = serializers.SerializerMethodField()

    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90,
        coerce_to_string=False, required=False,
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180,
        coerce_to_string=False, required=False,
    )
    # Where a basecamp came from ("node/123" = an OpenStreetMap site saved from Scout). It only
    # prevents duplicates; it never decides anything about the site itself.
    # [0-9], not \d: \d also matches other scripts' digits, which would slip past the unique check.
    osm_id = serializers.RegexField(
        r"^(node|way)/[0-9]{1,15}\Z", required=False, allow_blank=True, max_length=40
    )

    class Meta:
        model = Basecamp
        fields = (
            "id",
            "name",
            "location_query",
            "latitude",
            "longitude",
            "elevation_ft",
            "land_status",
            "vehicle_clearance",
            "cell_signal",
            "notes",
            "osm_id",
            "gear_packed_count",
            "gear_total_count",
            "created_at",
            "updated_at",
        )
        # The server decides these. Anything the client sends for them is ignored.
        read_only_fields = ("id", "elevation_ft", "land_status", "created_at", "updated_at")
        extra_kwargs = {
            "name": {"error_messages": REQUIRED},
            "location_query": {"error_messages": REQUIRED},
            "vehicle_clearance": {"required": False},  # defaults to the user's profile value
            "notes": {"max_length": NOTES_MAX_LENGTH},
        }

    @extend_schema_field(OpenApiTypes.INT)
    def get_gear_packed_count(self, obj):
        packed = getattr(obj, "gear_packed", None)  # present when loaded through the annotated queryset
        return packed if packed is not None else obj.items.filter(is_packed=True).count()

    @extend_schema_field(OpenApiTypes.INT)
    def get_gear_total_count(self, obj):
        total = getattr(obj, "gear_total", None)
        return total if total is not None else obj.items.count()

    @staticmethod
    def _existing_site(user, osm_id):
        """The user's basecamp for this OpenStreetMap site, or None."""
        if not osm_id:
            return None
        return Basecamp.objects.filter(user=user, osm_id=osm_id).only("pk").first()

    def validate(self, attrs):
        both_or_neither = (attrs.get("latitude") is None) == (attrs.get("longitude") is None)
        if self.instance is None and not both_or_neither:
            raise serializers.ValidationError({"latitude": "Provide both latitude and longitude"})
        if self.instance is None:
            # Cheap early answer, before any slow upstream lookups. The locked check in create()
            # and the database constraint remain the authority.
            user = self.context["request"].user
            existing = self._existing_site(user, attrs.get("osm_id"))
            if existing:
                raise AlreadySaved(existing.pk)
            owned = Basecamp.objects.filter(user=self.context["request"].user).count()
            if owned >= MAX_BASECAMPS_PER_USER:
                raise serializers.ValidationError(
                    f"You can save up to {MAX_BASECAMPS_PER_USER} basecamps"
                )
        return attrs

    def _verified_fields(self, query, latitude, longitude):
        """Work out coordinates (geocoding if needed), then look up elevation and land status."""
        if latitude is None or longitude is None:
            try:
                latitude, longitude, _label = coordinates_for(query)
            except LocationNotFound:
                raise serializers.ValidationError({"location_query": [LOCATION_NOT_FOUND_MESSAGE]})
            except ExternalServiceError:
                raise LocationServiceUnavailable()
        latitude, longitude = float(latitude), float(longitude)
        return {
            "latitude": _to_decimal(latitude),
            "longitude": _to_decimal(longitude),
            **describe_point(latitude, longitude),  # elevation_ft and land_status
        }

    def create(self, validated_data):
        user = self.context["request"].user
        validated_data.setdefault("vehicle_clearance", user.default_vehicle_clearance)
        latitude = validated_data.pop("latitude", None)
        longitude = validated_data.pop("longitude", None)
        validated_data.update(
            self._verified_fields(validated_data["location_query"], latitude, longitude)
        )

        # The slow lookups above widen the window for a race, so re-check under a row lock on the
        # user: parallel creates for one user take turns and cannot all pass the checks below.
        osm_id = validated_data.get("osm_id")
        try:
            with transaction.atomic():
                type(user).objects.select_for_update().get(pk=user.pk)
                existing = self._existing_site(user, osm_id)
                if existing:
                    raise AlreadySaved(existing.pk)
                if Basecamp.objects.filter(user=user).count() >= MAX_BASECAMPS_PER_USER:
                    raise serializers.ValidationError(
                        f"You can save up to {MAX_BASECAMPS_PER_USER} basecamps"
                    )
                return Basecamp.objects.create(user=user, **validated_data)
        except IntegrityError:
            # Backstop: the partial unique constraint won a race the lock didn't cover (the lock is
            # a no-op on SQLite). Answer exactly as the normal duplicate path does.
            existing = self._existing_site(user, osm_id)
            if existing:
                raise AlreadySaved(existing.pk)
            raise

    def reverify(self, instance):
        verified = describe_point(float(instance.latitude), float(instance.longitude))
        for field, value in verified.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*verified, "updated_at"])

    def update(self, instance, validated_data):
        validated_data.pop("osm_id", None)  # where a basecamp came from never changes

        query = validated_data.get("location_query", instance.location_query)
        coordinates_changed = "latitude" in validated_data or "longitude" in validated_data
        if coordinates_changed:
            latitude = validated_data.pop("latitude", instance.latitude)
            longitude = validated_data.pop("longitude", instance.longitude)
            validated_data.update(self._verified_fields(query, latitude, longitude))
        elif query != instance.location_query:
            validated_data.update(self._verified_fields(query, None, None))
        with transaction.atomic():
            # Same user-row lock as a basecamp delete: a delete's pin cleanup never reads half-moved coordinates.
            type(instance.user).objects.select_for_update().get(pk=instance.user_id)
            return super().update(instance, validated_data)

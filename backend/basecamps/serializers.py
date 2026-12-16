from decimal import Decimal

from django.db import transaction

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


class BasecampSerializer(serializers.ModelSerializer):
    # Optional: if the client omits them, the server geocodes location_query itself.
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90,
        coerce_to_string=False, required=False,
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180,
        coerce_to_string=False, required=False,
    )
    gear_packed_count = serializers.SerializerMethodField()
    gear_total_count = serializers.SerializerMethodField()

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

    def get_gear_packed_count(self, obj):
        packed = getattr(obj, "gear_packed", None)  # present when loaded through the annotated queryset
        return packed if packed is not None else obj.items.filter(is_packed=True).count()

    def get_gear_total_count(self, obj):
        total = getattr(obj, "gear_total", None)
        return total if total is not None else obj.items.count()

    
    def validate(self, attrs):
        both_or_neither = (attrs.get("latitude") is None) == (attrs.get("longitude") is None)
        if self.instance is None and not both_or_neither:
            raise serializers.ValidationError({"latitude": "Provide both latitude and longitude"})
        if self.instance is None:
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
        # The slow lookups above widen the window for a race, so re-check the cap under a row lock
        # on the user: parallel creates for one user take turns and cannot all pass the count.
        with transaction.atomic():
            type(user).objects.select_for_update().get(pk=user.pk)
            if Basecamp.objects.filter(user=user).count() >= MAX_BASECAMPS_PER_USER:
                raise serializers.ValidationError(
                    f"You can save up to {MAX_BASECAMPS_PER_USER} basecamps"
                )
            return Basecamp.objects.create(user=user, **validated_data)

    def reverify(self, instance):
        verified = describe_point(float(instance.latitude), float(instance.longitude))
        for field, value in verified.items():
            setattr(instance, field, value)
        instance.save(update_fields=[*verified, "updated_at"])

    def update(self, instance, validated_data):
        query = validated_data.get("location_query", instance.location_query)
        coordinates_changed = "latitude" in validated_data or "longitude" in validated_data
        if coordinates_changed:
            latitude = validated_data.pop("latitude", instance.latitude)
            longitude = validated_data.pop("longitude", instance.longitude)
            validated_data.update(self._verified_fields(query, latitude, longitude))
        elif query != instance.location_query:
            validated_data.update(self._verified_fields(query, None, None))
        return super().update(instance, validated_data)

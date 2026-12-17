from rest_framework import serializers

from users.models import User

from .models import Basecamp

PUBLIC_STATUSES = ("public_blm", "public_usfs")


class BasecampFilterSerializer(serializers.Serializer):
    """Validates the query string, so ?vehicle_clearance=bicycle is a 400, not a silent empty list."""

    vehicle_clearance = serializers.ChoiceField(
        choices=User.VehicleClearance.choices, required=False
    )
    # "public" is shorthand for BLM or USFS (the dashboard's "BLM / USFS" chip).
    land_status = serializers.ChoiceField(
        choices=[("public", "Public land (BLM or USFS)"), *Basecamp.LandStatus.choices],
        required=False,
    )
    min_signal = serializers.IntegerField(min_value=0, max_value=4, required=False)


def filter_basecamps(queryset, params):
    serializer = BasecampFilterSerializer(data=params)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    if "vehicle_clearance" in data:
        queryset = queryset.filter(vehicle_clearance=data["vehicle_clearance"])
    if data.get("land_status") == "public":
        queryset = queryset.filter(land_status__in=PUBLIC_STATUSES)
    elif "land_status" in data:
        queryset = queryset.filter(land_status=data["land_status"])
    if "min_signal" in data:
        queryset = queryset.filter(cell_signal__gte=data["min_signal"])
    return queryset

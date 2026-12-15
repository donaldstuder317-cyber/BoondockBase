import math

from rest_framework import serializers


class CoordinateSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        # float("nan") sneaks past min/max checks, so reject non-finite values explicitly.
        if not all(math.isfinite(value) for value in attrs.values()):
            raise serializers.ValidationError("Coordinates must be finite numbers")
        return attrs


class LocateQuerySerializer(serializers.Serializer):
    q = serializers.CharField(max_length=200)

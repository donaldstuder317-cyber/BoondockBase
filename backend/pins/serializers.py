from rest_framework import serializers

from .models import Pin

MESSAGE_REQUIRED = "Enter a message for this pin"


class PinSerializer(serializers.ModelSerializer):
    message = serializers.CharField(
        max_length=80,
        error_messages={
            "required": MESSAGE_REQUIRED,
            "blank": MESSAGE_REQUIRED,
            "max_length": "A pin message can be up to 80 characters",
        },
    )
    color = serializers.ChoiceField(
        choices=Pin.Color.choices,
        default=Pin.Color.BLUE,
        error_messages={"invalid_choice": "Choose one of the pin colors"},
    )
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, coerce_to_string=False
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, coerce_to_string=False
    )

    class Meta:
        model = Pin
        fields = ("id", "latitude", "longitude", "message", "color", "created_at", "updated_at")
        read_only_fields = ("id", "created_at", "updated_at")

    def get_fields(self):
        fields = super().get_fields()
        if self.instance is not None:
            # An existing pin keeps its place: only its message and color can change.
            fields["latitude"].read_only = True
            fields["longitude"].read_only = True
        return fields

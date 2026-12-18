from rest_framework import serializers

from .models import LoadoutItem

NAME_REQUIRED = "Enter a gear item name"


class LoadoutItemSerializer(serializers.ModelSerializer):
    # Declared explicitly so the error messages read exactly as the stories specify.
    item_name = serializers.CharField(
        max_length=100,
        error_messages={"required": NAME_REQUIRED, "blank": NAME_REQUIRED},
    )
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=99,
        default=1,
        error_messages={
            "min_value": "Quantity must be at least 1",
            "max_value": "Quantity can be at most 99",
            "invalid": "Enter a whole number",
        },
    )

    class Meta:
        model = LoadoutItem
        fields = (
            "id",
            "basecamp",
            "item_name",
            "quantity",
            "category",
            "is_packed",
            "created_at",
            "updated_at",
        )
        # An item can never be moved to a different basecamp through the API.
        read_only_fields = ("id", "basecamp", "created_at", "updated_at")


class ItemFilterSerializer(serializers.Serializer):
    """Validates ?category=, so a typo is a 400 instead of a silently empty list."""

    category = serializers.ChoiceField(choices=LoadoutItem.Category.choices, required=False)


class ApplyPresetSerializer(serializers.Serializer):
    """Applying a preset takes only WHICH preset and HOW. The items themselves never come from the client."""

    preset = serializers.ChoiceField(choices=[], error_messages={"invalid_choice": "Choose one of the preset loadouts"})
    mode = serializers.ChoiceField(choices=["add", "replace"], default="add")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .presets import PRESETS_BY_KEY  # imported here: presets.py imports the model

        self.fields["preset"].choices = list(PRESETS_BY_KEY)

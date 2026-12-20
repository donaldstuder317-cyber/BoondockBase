from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.validators import RegexValidator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from rest_framework import serializers

from .avatars import AvatarError, process_avatar

User = get_user_model()

DUPLICATE_MESSAGE = "An account with that email/username already exists"
IN_USE_MESSAGE = "Already in use"
# Django's character rules for usernames (letters, digits and . @ + - _), plus single spaces between
# words, so "Trail Blazer" is allowed. No leading, trailing or doubled spaces. The unique check is
# replaced (case-insensitive).
username_characters = RegexValidator(
    regex=r"^[\w.@+-]+(?: [\w.@+-]+)*$",
    message="Enter a valid username: letters, numbers, single spaces between words, and . + - _ only",
)


def no_at_sign(value):
    """Usernames can't look like emails, or login's email-then-username lookup becomes ambiguous."""
    if "@" in value:
        raise serializers.ValidationError("Usernames can't contain @")


USERNAME_VALIDATORS = [username_characters, no_at_sign]


class UserSerializer(serializers.ModelSerializer):
    # Placeholders until the Basecamp (Phase 3) and LoadoutItem (Phase 5) models exist.
    basecamp_count = serializers.SerializerMethodField()
    gear_item_count = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    pin_count = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "display_name",
            "default_vehicle_clearance",
            "basecamp_count",
            "gear_item_count",
            "avatar_url",
            "pin_count",
        )
        read_only_fields = fields

    @extend_schema_field(OpenApiTypes.INT)
    def get_basecamp_count(self, obj):
        return obj.basecamps.count()

    @extend_schema_field(OpenApiTypes.INT)
    def get_gear_item_count(self, obj):
        # Imported here: loadouts imports basecamps, which imports users, so a top-level import would loop.
        from loadouts.models import LoadoutItem

        return LoadoutItem.objects.filter(basecamp__user=obj).count()

    @extend_schema_field({"type": "string", "nullable": True})
    def get_avatar_url(self, obj):
        return obj.avatar.url if obj.avatar else None  # e.g. /media/avatars/<random>.jpg

    @extend_schema_field(OpenApiTypes.INT)
    def get_pin_count(self, obj):
        return obj.pins.count()



class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True, style={"input_type": "password"}, max_length=1024
    )
    password_confirm = serializers.CharField(
        write_only=True, style={"input_type": "password"}, max_length=1024
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "display_name",  # optional
            "password",
            "password_confirm",
            "default_vehicle_clearance",
        )
        read_only_fields = ("id",)
        extra_kwargs = {
            "username": {"validators": USERNAME_VALIDATORS},
            "email": {"validators": []},  # EmailField still validates the format itself
        }

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError(DUPLICATE_MESSAGE)
        return value

    def validate_email(self, value):
        value = value.lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(DUPLICATE_MESSAGE)
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match"})
        candidate = User(username=attrs["username"], email=attrs["email"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)  # hashes the password
        except IntegrityError:  # lost a race with a concurrent signup (DB constraint is case-insensitive)
            raise serializers.ValidationError({"username": DUPLICATE_MESSAGE})


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)  # email or username
    password = serializers.CharField(
        style={"input_type": "password"}, trim_whitespace=False, max_length=1024
    )


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Only these fields are writable. Anything else in the payload is silently ignored.

    Changing username or email (both are login identifiers) requires the current password, so a
    stolen session cookie alone can't be turned into a permanent identity change.
    """

    current_password = serializers.CharField(
        write_only=True,
        required=False,
        trim_whitespace=False,
        max_length=1024,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = (
            "display_name",
            "username",
            "email",
            "default_vehicle_clearance",
            "current_password",
        )
        extra_kwargs = {
            "username": {"validators": USERNAME_VALIDATORS},
            "email": {
                "validators": [],
                "error_messages": {"invalid": "Enter a valid email address"},
            },
        }

    def validate_username(self, value):
        taken = User.objects.filter(username__iexact=value).exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError(IN_USE_MESSAGE)
        return value

    def validate_email(self, value):
        value = value.lower()
        taken = User.objects.filter(email__iexact=value).exclude(pk=self.instance.pk)
        if taken.exists():
            raise serializers.ValidationError(IN_USE_MESSAGE)
        return value

    def validate(self, attrs):
        current_password = attrs.pop("current_password", None)
        changing_identity = any(
            field in attrs and attrs[field].lower() != getattr(self.instance, field).lower()
            for field in ("username", "email")
        )
        if changing_identity:
            if not current_password:
                raise serializers.ValidationError(
                    {"current_password": "Enter your current password to change your username or email"}
                )
            if not self.instance.check_password(current_password):
                raise serializers.ValidationError({"current_password": "Incorrect password"})
        return attrs

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:  # concurrent change claimed the same username/email
            raise serializers.ValidationError({"username": IN_USE_MESSAGE})


class AvatarUploadSerializer(serializers.Serializer):
    """The photo upload form. validate_avatar returns the processed JPEG, not the file that was sent."""

    avatar = serializers.FileField(
        allow_empty_file=False,
        error_messages={
            "required": "Choose an image to upload",
            "invalid": "Choose an image to upload",
            "empty": "That file is empty",
        },
    )

    def validate_avatar(self, upload):
        try:
            return ContentFile(process_avatar(upload))
        except AvatarError as exc:
            raise serializers.ValidationError(str(exc))

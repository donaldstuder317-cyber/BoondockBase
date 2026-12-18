from django.conf import settings
from django.db import models


class Pin(models.Model):
    """A private note on the map: a flag with a color and a short message, owned by one user."""

    class Color(models.TextChoices):
        BLUE = "blue", "Blue"
        PURPLE = "purple", "Purple"
        TEAL = "teal", "Teal"
        PINK = "pink", "Pink"
        ORANGE = "orange", "Orange"
        WHITE = "white", "White"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pins")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    message = models.CharField(max_length=80)
    color = models.CharField(max_length=10, choices=Color.choices, default=Color.BLUE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["user", "latitude", "longitude"], name="pin_user_location_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(latitude__gte=-90, latitude__lte=90, longitude__gte=-180, longitude__lte=180),
                name="pin_valid_coordinates",
            ),
        ]

    def __str__(self):
        return f"{self.message} ({self.user})"

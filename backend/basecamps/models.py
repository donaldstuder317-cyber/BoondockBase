from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from users.models import User


class Basecamp(models.Model):
    class LandStatus(models.TextChoices):
        PUBLIC_BLM = "public_blm", "Public land · BLM"
        PUBLIC_USFS = "public_usfs", "Public land · USFS"
        RESTRICTED = "restricted", "Restricted · Permit"
        UNVERIFIED = "unverified", "Unverified / likely private"
        UNAVAILABLE = "unavailable", "Land status unavailable"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="basecamps"
    )
    name = models.CharField(max_length=100)
    location_query = models.CharField(max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    elevation_ft = models.IntegerField(null=True, blank=True)
    land_status = models.CharField(
        max_length=20, choices=LandStatus.choices, default=LandStatus.UNAVAILABLE
    )
    vehicle_clearance = models.CharField(max_length=20, choices=User.VehicleClearance.choices)
    cell_signal = models.PositiveSmallIntegerField(default=0, validators=[MaxValueValidator(4)])
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    osm_id = models.CharField(max_length=40, blank=True, default="")  # e.g. "node/12345", set when saved from Scout


    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(cell_signal__lte=4), name="basecamp_cell_signal_0_to_4"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    latitude__gte=-90, latitude__lte=90, longitude__gte=-180, longitude__lte=180
                ),
                name="basecamp_valid_coordinates",
            ),
            models.UniqueConstraint(
                fields=["user", "osm_id"],
                condition=~models.Q(osm_id=""),
                name="unique_basecamp_per_osm_site",
            ),

        ]

    def __str__(self):
        return f"{self.name} ({self.user})"

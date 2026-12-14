from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class User(AbstractUser):
    class VehicleClearance(models.TextChoices):
        TENT = "tent", "Tent"
        AWD = "awd", "AWD"
        FOUR_BY_FOUR = "4x4", "4x4"
        CAMPER_VAN = "camper_van", "Camper Van"

    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=60, blank=True)
    default_vehicle_clearance = models.CharField(
        max_length=20,
        choices=VehicleClearance.choices,
        default=VehicleClearance.TENT,
    )

    class Meta(AbstractUser.Meta):
        constraints = [
            # Case-insensitive uniqueness enforced by the database, not just by serializer pre-checks.
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
            models.UniqueConstraint(Lower("email"), name="user_email_ci_unique"),
        ]

    def __str__(self):
        return self.username

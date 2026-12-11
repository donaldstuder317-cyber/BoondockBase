from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class VehicleClearance(models.TextChoices):
        TENT = "tent", "Tent"
        AWD = "awd", "AWD"
        FOUR_BY_FOUR = "4x4", "4x4"
        CAMPER_VAN = "camper_van", "Camper Van"

    email = models.EmailField(unique=True)
    default_vehicle_clearance = models.CharField(
        max_length=20,
        choices=VehicleClearance.choices,
        default=VehicleClearance.TENT,
    )

    def __str__(self):
        return self.username

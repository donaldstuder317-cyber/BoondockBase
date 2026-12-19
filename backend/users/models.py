from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower
from django.db.models.signals import post_delete
from django.dispatch import receiver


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

    # Always a file produced by users.avatars (a clean 256x256 JPEG), never the bytes the user sent.
    avatar = models.ImageField(upload_to="avatars/", blank=True)

    class Meta(AbstractUser.Meta):
        constraints = [
            # Case-insensitive uniqueness enforced by the database, not just by serializer pre-checks.
            models.UniqueConstraint(Lower("username"), name="user_username_ci_unique"),
            models.UniqueConstraint(Lower("email"), name="user_email_ci_unique"),
        ]

    def __str__(self):
        return self.username


@receiver(post_delete, sender=User)
def delete_avatar_file(sender, instance, **kwargs):
    """Deleting an account (or cascading from it) must not leave the photo file behind."""
    if instance.avatar:
        try:
            instance.avatar.storage.delete(instance.avatar.name)
        except OSError:
            pass

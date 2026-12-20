from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from basecamps.models import Basecamp


class LoadoutItem(models.Model):
    class Category(models.TextChoices):
        WATER_FOOD = "water_food", "Water & Food"
        POWER = "power", "Power"
        RECOVERY = "recovery", "Recovery"
        SHELTER = "shelter", "Shelter"
        PROTECTION = "protection", "Protection"
        UTILITIES = "utilities", "Utilities"
        OTHER = "other", "Other"

    basecamp = models.ForeignKey(Basecamp, on_delete=models.CASCADE, related_name="items")
    item_name = models.CharField(max_length=100)
    quantity = models.PositiveSmallIntegerField(
        default=1, validators=[MinValueValidator(1), MaxValueValidator(99)]
    )
    category = models.CharField(max_length=20, choices=Category.choices)
    is_packed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]  # new items appear at the bottom, like a real checklist
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1, quantity__lte=99),
                name="loadoutitem_quantity_1_to_99",
            ),
        ]

    def __str__(self):
        return f"{self.item_name} x{self.quantity}"

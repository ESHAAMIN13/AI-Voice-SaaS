from django.conf import settings
from django.db import models

from config.models import BaseModel


class UsageRecord(BaseModel):
    """How much a user consumed. Plans and credits will build on this later."""

    class UnitType(models.TextChoices):
        CHARS = "CHARS", "Characters"
        SECONDS = "SECONDS", "Seconds of audio"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="usage_records"
    )
    generation = models.ForeignKey(
        "generations.Generation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="usage_records",
    )
    unit_type = models.CharField(max_length=10, choices=UnitType.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "-created_at"])]

    def __str__(self):
        return f"{self.user_id}: {self.amount} {self.unit_type}"

class Plan(BaseModel):
    """A weekly credit plan. Admins can edit the numbers; the code does not hard-code them."""

    slug = models.SlugField(max_length=30, unique=True)
    name = models.CharField(max_length=60)
    weekly_credits = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.name} ({self.weekly_credits}/week)"


class Subscription(BaseModel):
    """The plan of one user. Payment fields will be added when payments exist."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscription"
    )
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    note = models.CharField(max_length=255, blank=True)

    def __str__(self):
        return f"{self.user_id}: {self.plan.slug}"


class CreditTransaction(BaseModel):
    """One line of the credit ledger. Lines are only added, never edited or deleted.

    amount is signed: GRANT and RELEASE add credits, RESERVE and CHARGE take credits away,
    ADJUST is an admin change in either direction. The balance of a week is the sum of its lines.
    """

    class Kind(models.TextChoices):
        GRANT = "GRANT", "Weekly grant"
        RESERVE = "RESERVE", "Reserved for a job"
        RELEASE = "RELEASE", "Reservation released"
        CHARGE = "CHARGE", "Charged for audio"
        ADJUST = "ADJUST", "Admin adjustment"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="credit_transactions"
    )
    period_start = models.DateField()  # the Monday of the week this line belongs to
    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.IntegerField()
    # SET_NULL: deleting a generation from History must not change what a user has used
    generation = models.ForeignKey(
        "generations.Generation",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="credit_transactions",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "period_start"])]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "period_start"],
                condition=models.Q(kind="GRANT"),
                name="one_grant_per_user_per_week",
            ),
            models.UniqueConstraint(
                fields=["generation", "kind"],
                condition=models.Q(kind__in=["RESERVE", "RELEASE", "CHARGE"]),
                name="one_entry_per_generation_and_kind",
            ),
        ]

    def __str__(self):
        return f"{self.kind} {self.amount} ({self.user_id}, {self.period_start})"

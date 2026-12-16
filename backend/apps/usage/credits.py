"""Weekly credits (Phase 35): the rules for plans, the ledger, and reserve / charge / release.

Credits are whole numbers. The balance of a week is the sum of its ledger lines, so nothing is
ever edited in place. All the rules live in this one file.
"""

import math
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.accounts.models import User

from .models import CreditTransaction as Tx
from .models import Plan, Subscription


def is_unlimited(user):
    """Admins have no credit limit."""
    return user.role == User.Role.ADMIN


def current_period(now=None):
    """The Monday (a date) that starts the week we are in, using Pakistan time."""
    local = (now or timezone.now()) + timedelta(hours=settings.CREDIT_WEEK_UTC_OFFSET_HOURS)
    day = local.date()
    return day - timedelta(days=day.weekday())


def next_reset(period):
    return period + timedelta(days=7)


def credits_for_seconds(seconds):
    """Credits for a length of audio: proportional, rounded up, at least 1."""
    if not seconds or seconds <= 0:
        return 0
    exact = (
        Decimal(str(round(seconds, 2)))
        * settings.CREDITS_PER_BLOCK
        / settings.CREDIT_BLOCK_SECONDS
    )
    return max(1, math.ceil(exact))


def estimate_credits(char_count):
    """What a job is expected to cost before it runs (used for the reservation)."""
    return credits_for_seconds(char_count * settings.ESTIMATED_SECONDS_PER_CHAR)


def ensure_default_plans():
    plans = {}
    for slug, (name, weekly) in settings.DEFAULT_PLANS.items():
        plans[slug], _ = Plan.objects.get_or_create(
            slug=slug, defaults={"name": name, "weekly_credits": weekly}
        )
    return plans


def get_subscription(user):
    """The user's plan. Anyone without one gets the Free plan."""
    subscription = Subscription.objects.select_related("plan").filter(user=user).first()
    if subscription is None:
        free = ensure_default_plans()["free"]
        subscription, _ = Subscription.objects.get_or_create(user=user, defaults={"plan": free})
    return subscription


def summary(user, now=None):
    """The credit picture of this week. Also adds this week's GRANT the first time."""
    if is_unlimited(user):
        return {"unlimited": True}
    period = current_period(now)
    plan = get_subscription(user).plan
    Tx.objects.get_or_create(
        user=user,
        period_start=period,
        kind=Tx.Kind.GRANT,
        defaults={"amount": plan.weekly_credits, "note": f"Weekly credits ({plan.slug})"},
    )
    rows = (
        Tx.objects.filter(user=user, period_start=period)
        .order_by()
        .values("kind")
        .annotate(total=Sum("amount"))
    )
    totals = {row["kind"]: row["total"] for row in rows}
    limit = totals.get(Tx.Kind.GRANT, 0) + totals.get(Tx.Kind.ADJUST, 0)
    used = -totals.get(Tx.Kind.CHARGE, 0)
    reserved = -(totals.get(Tx.Kind.RESERVE, 0) + totals.get(Tx.Kind.RELEASE, 0))
    return {
        "unlimited": False,
        "plan": {"slug": plan.slug, "name": plan.name},
        "limit": limit,
        "weekly": totals.get(Tx.Kind.GRANT, 0),
        "used": used,
        "reserved": reserved,
        "available": limit - used - reserved,
        "resets_on": next_reset(period).isoformat(),
    }


def try_reserve(generation, now=None):
    """Reserve the expected credits of a job. Returns (ok, needed).

    The user's row is locked first, so two requests of the same user can never spend the
    same credits. Admins reserve nothing.
    """
    user = generation.user
    if is_unlimited(user):
        return True, 0
    need = estimate_credits(generation.char_count)
    with transaction.atomic():
        User.objects.select_for_update().get(pk=user.pk)
        info = summary(user, now)
        if info["available"] < need:
            return False, need
        Tx.objects.get_or_create(
            generation=generation,
            kind=Tx.Kind.RESERVE,
            defaults={
                "user": user,
                "period_start": current_period(now),
                "amount": -need,
                "note": "Reserved for a generation",
            },
        )
    return True, need


def release_reservation(generation_id):
    """Give the reserved credits of a job back. Safe to call twice. Returns what came back."""
    reserve = Tx.objects.filter(generation_id=generation_id, kind=Tx.Kind.RESERVE).first()
    if reserve is None:
        return 0
    _, created = Tx.objects.get_or_create(
        generation_id=generation_id,
        kind=Tx.Kind.RELEASE,
        defaults={
            "user_id": reserve.user_id,
            "period_start": reserve.period_start,
            "amount": -reserve.amount,
            "note": "Reservation released",
        },
    )
    return -reserve.amount if created else 0


def charge_for_generation(generation, seconds):
    """Charge the real length of the audio and release the reservation. Safe to call twice.

    Returns the credits charged now (0 when nothing was reserved or it was charged before).
    The charge is booked in the week of the reservation, even if the job ends later.
    """
    reserve = Tx.objects.filter(generation=generation, kind=Tx.Kind.RESERVE).first()
    if reserve is None:
        return 0
    amount = credits_for_seconds(seconds)
    _, created = Tx.objects.get_or_create(
        generation=generation,
        kind=Tx.Kind.CHARGE,
        defaults={
            "user_id": reserve.user_id,
            "period_start": reserve.period_start,
            "amount": -amount,
            "note": "Charged for generated audio",
        },
    )
    release_reservation(generation.id)
    return amount if created else 0

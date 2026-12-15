from datetime import date, datetime
from datetime import timezone as dt_timezone

from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase

from apps.accounts.models import User
from apps.generations.models import Generation

from . import credits
from .models import CreditTransaction as Tx
from .models import Plan, Subscription

PASSWORD = "StrongPass#2026x"
UTC = dt_timezone.utc
WEEK_A = datetime(2026, 12, 14, 6, 0, tzinfo=UTC)  # a Monday, 11:00 Pakistan time
WEEK_B = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # the next Monday
PERIOD_A = date(2026, 12, 14)


def make_user(email="user@example.com"):
    return User.objects.create_user(email=email, password=PASSWORD)


def make_generation(user, chars=22):
    return Generation.objects.create(
        user=user,
        voice_profile=None,
        voice_name_snapshot="v",
        language="en",
        input_text="x" * chars,
        char_count=chars,
    )


class CreditMathTests(SimpleTestCase):
    def test_credits_for_seconds(self):
        cases = [(0, 0), (0.6, 1), (3, 5), (2.76, 5), (30, 50), (31, 52), (60, 100), (120, 200)]
        for seconds, expected in cases:
            self.assertEqual(credits.credits_for_seconds(seconds), expected, seconds)

    def test_estimate_credits(self):
        self.assertEqual(credits.estimate_credits(22), 6)
        self.assertEqual(credits.estimate_credits(200), 50)
        self.assertEqual(credits.estimate_credits(1), 1)

    def test_the_week_starts_on_monday_in_pakistan_time(self):
        at = lambda y, m, d, h, mi: datetime(y, m, d, h, mi, tzinfo=UTC)  # noqa: E731
        self.assertEqual(credits.current_period(at(2026, 12, 14, 0, 0)), date(2026, 12, 14))
        self.assertEqual(credits.current_period(at(2026, 12, 13, 18, 59)), date(2026, 12, 7))
        self.assertEqual(credits.current_period(at(2026, 12, 13, 19, 0)), date(2026, 12, 14))
        self.assertEqual(credits.current_period(at(2026, 12, 20, 18, 59)), date(2026, 12, 14))

    def test_next_reset_is_seven_days_later(self):
        self.assertEqual(credits.next_reset(date(2026, 12, 14)), date(2026, 12, 21))


class CreditLedgerTests(TestCase):
    def test_new_user_gets_the_free_plan_with_200_weekly_credits(self):
        user = make_user()
        info = credits.summary(user, WEEK_A)
        self.assertEqual(
            (info["limit"], info["available"], info["used"], info["reserved"]), (200, 200, 0, 0)
        )
        self.assertEqual(info["plan"]["slug"], "free")
        self.assertEqual(info["resets_on"], "2026-12-21")
        self.assertEqual(Subscription.objects.get(user=user).plan.slug, "free")

    def test_default_plans_are_200_and_500(self):
        credits.summary(make_user(), WEEK_A)
        self.assertEqual(Plan.objects.get(slug="free").weekly_credits, 200)
        self.assertEqual(Plan.objects.get(slug="pro").weekly_credits, 500)

    def test_the_grant_is_created_once_per_week(self):
        user = make_user()
        credits.summary(user, WEEK_A)
        credits.summary(user, WEEK_A)
        self.assertEqual(Tx.objects.filter(kind=Tx.Kind.GRANT).count(), 1)

    def test_a_new_week_gives_fresh_credits_and_old_ones_expire(self):
        user = make_user()
        generation = make_generation(user)
        self.assertEqual(credits.try_reserve(generation, now=WEEK_A), (True, 6))
        self.assertEqual(credits.charge_for_generation(generation, 3.0), 5)
        week_a = credits.summary(user, WEEK_A)
        week_b = credits.summary(user, WEEK_B)
        self.assertEqual((week_a["available"], week_a["used"]), (195, 5))
        self.assertEqual((week_b["available"], week_b["used"], week_b["limit"]), (200, 0, 200))

    def test_a_reservation_holds_credits_until_it_is_released(self):
        user = make_user()
        generation = make_generation(user)
        credits.try_reserve(generation, now=WEEK_A)
        info = credits.summary(user, WEEK_A)
        self.assertEqual((info["available"], info["reserved"]), (194, 6))
        self.assertEqual(credits.release_reservation(generation.id), 6)
        self.assertEqual(credits.summary(user, WEEK_A)["available"], 200)
        self.assertEqual(credits.release_reservation(generation.id), 0)

    def test_charge_uses_the_real_seconds_and_returns_the_rest(self):
        user = make_user()
        generation = make_generation(user)
        credits.try_reserve(generation, now=WEEK_A)
        credits.charge_for_generation(generation, 3.0)
        info = credits.summary(user, WEEK_A)
        self.assertEqual((info["available"], info["used"], info["reserved"]), (195, 5, 0))

    def test_charging_twice_charges_once(self):
        user = make_user()
        generation = make_generation(user)
        credits.try_reserve(generation, now=WEEK_A)
        self.assertEqual(credits.charge_for_generation(generation, 3.0), 5)
        self.assertEqual(credits.charge_for_generation(generation, 3.0), 0)
        self.assertEqual(Tx.objects.filter(kind=Tx.Kind.CHARGE).count(), 1)
        self.assertEqual(credits.summary(user, WEEK_A)["available"], 195)

    def test_releasing_twice_releases_once(self):
        user = make_user()
        generation = make_generation(user)
        credits.try_reserve(generation, now=WEEK_A)
        credits.release_reservation(generation.id)
        credits.release_reservation(generation.id)
        self.assertEqual(Tx.objects.filter(kind=Tx.Kind.RELEASE).count(), 1)
        self.assertEqual(credits.summary(user, WEEK_A)["available"], 200)

    def test_not_enough_credits_makes_no_reservation(self):
        user = make_user()
        generation = make_generation(user)
        Tx.objects.create(
            user=user, period_start=PERIOD_A, kind=Tx.Kind.ADJUST, amount=-197, note="test"
        )
        self.assertEqual(credits.try_reserve(generation, now=WEEK_A), (False, 6))
        self.assertFalse(Tx.objects.filter(kind=Tx.Kind.RESERVE).exists())
        Tx.objects.filter(kind=Tx.Kind.ADJUST).update(amount=-194)  # leaves exactly 6
        self.assertEqual(credits.try_reserve(generation, now=WEEK_A), (True, 6))

    def test_admin_is_unlimited_and_leaves_no_trace(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        generation = make_generation(admin)
        self.assertEqual(credits.try_reserve(generation, now=WEEK_A), (True, 0))
        self.assertEqual(credits.summary(admin, WEEK_A), {"unlimited": True})
        self.assertEqual(credits.charge_for_generation(generation, 3.0), 0)
        self.assertFalse(Tx.objects.exists())
        self.assertFalse(Subscription.objects.exists())

    def test_the_pro_plan_gives_500(self):
        user = make_user()
        plans = credits.ensure_default_plans()
        Subscription.objects.create(user=user, plan=plans["pro"])
        info = credits.summary(user, WEEK_A)
        self.assertEqual((info["limit"], info["available"], info["plan"]["slug"]), (500, 500, "pro"))

    def test_an_admin_adjustment_changes_the_limit(self):
        user = make_user()
        credits.summary(user, WEEK_A)
        Tx.objects.create(
            user=user, period_start=PERIOD_A, kind=Tx.Kind.ADJUST, amount=50, note="bonus"
        )
        info = credits.summary(user, WEEK_A)
        self.assertEqual((info["limit"], info["available"]), (250, 250))

    def test_a_charge_is_booked_in_the_week_of_the_reservation(self):
        user = make_user()
        generation = make_generation(user)
        credits.try_reserve(generation, now=WEEK_A)
        credits.charge_for_generation(generation, 3.0)  # the job ends "later"
        self.assertEqual(Tx.objects.get(kind=Tx.Kind.CHARGE).period_start, PERIOD_A)
        self.assertEqual(credits.summary(user, WEEK_B)["available"], 200)

    def test_a_second_grant_in_the_same_week_is_rejected_by_the_database(self):
        user = make_user()
        credits.summary(user, WEEK_A)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Tx.objects.create(
                    user=user, period_start=PERIOD_A, kind=Tx.Kind.GRANT, amount=999
                )

    def test_charging_without_a_reservation_charges_nothing(self):
        user = make_user()
        generation = make_generation(user)
        self.assertEqual(credits.charge_for_generation(generation, 3.0), 0)
        self.assertFalse(Tx.objects.filter(kind=Tx.Kind.CHARGE).exists())

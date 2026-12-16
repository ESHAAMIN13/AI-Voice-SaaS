from datetime import timedelta

from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.generations.models import Generation
from apps.generations.test_history import HistoryTestBase
from apps.voices.models import VoiceProfile

from . import credits
from .models import CreditTransaction as Tx
from .models import UsageRecord


class DashboardTests(HistoryTestBase):
    def get(self):
        return self.client.get(reverse("dashboard"))

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.get().status_code, 401)

    def test_empty_account_shows_zeros_and_the_free_plan_credits(self):
        self.client.force_authenticate(user=self.bob)
        data = self.get().json()["data"]
        self.assertEqual(data["voices"], {"total": 0, "approved": 0})
        self.assertEqual(
            data["generations"],
            {"total": 0, "completed": 0, "failed": 0, "active": 0, "waiting": 0},
        )
        self.assertEqual(data["usage"], {"characters": 0, "seconds": 0.0})
        self.assertEqual(data["recent"], [])
        info = data["credits"]
        self.assertEqual((info["limit"], info["used"], info["reserved"], info["available"]), (200, 0, 0, 200))
        self.assertEqual(info["plan"]["slug"], "free")
        self.assertFalse(info["unlimited"])

    def test_counts(self):
        self.make_voice(self.alice, name="Pending voice", status=VoiceProfile.Status.PENDING)
        for status in ("COMPLETED", "COMPLETED", "FAILED", "PENDING", "PROCESSING"):
            self.make_generation(status=status)
        data = self.get().json()["data"]
        self.assertEqual(data["voices"], {"total": 2, "approved": 1})
        self.assertEqual(
            data["generations"],
            {"total": 5, "completed": 2, "failed": 1, "active": 2, "waiting": 0},
        )

    def test_a_job_waiting_for_credits_is_counted_when_there_are_no_credits(self):
        Tx.objects.create(
            user=self.alice, period_start=credits.current_period(), kind="ADJUST", amount=-200
        )
        self.make_generation(status="WAITING_CREDITS")
        data = self.get().json()["data"]
        self.assertEqual(data["generations"]["waiting"], 1)
        self.assertEqual(data["credits"]["available"], 0)

    def test_only_own_data_is_counted(self):
        self.make_generation(user=self.bob, status="COMPLETED")
        self.make_voice(self.bob, name="Bob voice")
        UsageRecord.objects.create(user=self.bob, unit_type="CHARS", amount=500)
        data = self.get().json()["data"]
        self.assertEqual(data["voices"]["total"], 1)  # only alice's voice from setUp
        self.assertEqual(data["generations"]["total"], 0)
        self.assertEqual(data["usage"]["characters"], 0)
        self.assertEqual(data["recent"], [])

    def test_usage_totals(self):
        UsageRecord.objects.create(user=self.alice, unit_type="CHARS", amount=11)
        UsageRecord.objects.create(user=self.alice, unit_type="CHARS", amount=20)
        UsageRecord.objects.create(user=self.alice, unit_type="SECONDS", amount="2.50")
        UsageRecord.objects.create(user=self.alice, unit_type="SECONDS", amount="1.25")
        usage = self.get().json()["data"]["usage"]
        self.assertEqual(usage["characters"], 31)
        self.assertEqual(usage["seconds"], 3.75)

    def test_usage_survives_deleting_the_generation(self):
        generation = self.make_generation(status="COMPLETED")
        UsageRecord.objects.create(
            user=self.alice, generation=generation, unit_type="CHARS", amount=11
        )
        generation.delete()
        data = self.get().json()["data"]
        self.assertEqual(data["generations"]["total"], 0)
        self.assertEqual(data["usage"]["characters"], 11)

    def test_recent_is_five_newest_first(self):
        now = timezone.now()
        for index in range(7):
            generation = self.make_generation(text=f"text {index}")
            Generation.objects.filter(pk=generation.pk).update(
                created_at=now - timedelta(minutes=10 - index)
            )
        previews = [item["text_preview"] for item in self.get().json()["data"]["recent"]]
        self.assertEqual(previews, ["text 6", "text 5", "text 4", "text 3", "text 2"])

    def test_recent_items_have_a_preview_and_no_full_text(self):
        self.make_generation(status="COMPLETED", audio=True, text="a" * 150)
        item = self.get().json()["data"]["recent"][0]
        self.assertEqual(len(item["text_preview"]), 100)
        self.assertNotIn("input_text", item)
        self.assertEqual((item["has_audio"], item["duration_sec"]), (True, 2.5))

    def test_admin_sees_unlimited_credits(self):
        admin = User.objects.create_superuser(email="admin@example.com", password="StrongPass#2026x")
        self.client.force_authenticate(user=admin)
        self.assertEqual(self.get().json()["data"]["credits"], {"unlimited": True})

    def test_the_number_of_queries_does_not_grow_with_the_number_of_generations(self):
        self.get()  # first call creates the plan, subscription and weekly grant
        self.make_generation(audio=True)
        with CaptureQueriesContext(connection) as one:
            self.assertEqual(self.get().status_code, 200)
        for _ in range(5):
            self.make_generation(audio=True)
        with CaptureQueriesContext(connection) as six:
            self.assertEqual(self.get().status_code, 200)
        self.assertEqual(len(one), len(six))
        self.assertLessEqual(len(six), 16)

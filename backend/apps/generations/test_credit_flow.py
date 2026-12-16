from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.usage import credits
from apps.usage.models import CreditTransaction as Tx
from apps.usage.models import Plan, Subscription
from services.ai import FakeTTSEngine, TTSBusyError, TTSError

from . import runner
from .models import Generation
from .resume import resume_waiting
from .test_history import HistoryTestBase
from .tests import PASSWORD

DOWNLOAD = "apps.generations.runner.storage.download_bytes"
UPLOAD = "apps.generations.runner.storage.upload_bytes"


class BrokenEngine:
    def __init__(self, exc):
        self.exc = exc

    def generate(self, text, language, reference_wav):
        raise self.exc


class CreditFlowTests(HistoryTestBase):
    # "Hello world" is 11 characters, so the expected cost is 3 credits (1.65 s estimated)

    def spend(self, amount):
        """Use up credits of this week (an admin style adjustment)."""
        Tx.objects.create(
            user=self.alice,
            period_start=credits.current_period(),
            kind=Tx.Kind.ADJUST,
            amount=-amount,
            note="test",
        )

    def info(self):
        return credits.summary(self.alice)

    def new_job(self, text="Hello world"):
        res = self.create(text=text)
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()["data"]["id"]

    def test_creating_reserves_the_expected_credits(self):
        gid = self.new_job()
        self.assertEqual(Generation.objects.get(pk=gid).status, "PENDING")
        info = self.info()
        self.assertEqual((info["reserved"], info["available"]), (3, 197))

    def test_a_finished_job_charges_the_real_length_and_gives_back_the_rest(self):
        gid = self.new_job()
        with patch(DOWNLOAD, return_value=b"ref"), patch(UPLOAD):
            self.assertEqual(runner.run_generation(gid, engine=FakeTTSEngine()), "completed")
        info = self.info()
        self.assertEqual((info["used"], info["reserved"], info["available"]), (2, 0, 198))

    def test_a_failed_job_gives_all_credits_back(self):
        gid = self.new_job()
        with patch(DOWNLOAD, return_value=b"ref"), patch(UPLOAD):
            result = runner.run_generation(gid, engine=BrokenEngine(TTSError("x")))
        self.assertEqual(result, "failed")
        info = self.info()
        self.assertEqual((info["used"], info["reserved"], info["available"]), (0, 0, 200))

    def test_a_busy_service_keeps_the_reservation_for_the_retry(self):
        gid = self.new_job()
        with patch(DOWNLOAD, return_value=b"ref"), patch(UPLOAD):
            with self.assertRaises(TTSBusyError):
                runner.run_generation(gid, engine=BrokenEngine(TTSBusyError("busy")))
        self.assertEqual(Generation.objects.get(pk=gid).status, "PENDING")
        self.assertEqual(self.info()["reserved"], 3)

    def test_when_the_queue_is_down_the_credits_come_back(self):
        self.delay.side_effect = Exception("redis is down")
        self.assertEqual(self.create(text="Hello world").status_code, 503)
        info = self.info()
        self.assertEqual((info["reserved"], info["available"]), (0, 200))

    def test_without_enough_credits_the_job_waits_and_is_not_queued(self):
        self.spend(199)  # 1 credit is left, the job needs 3
        res = self.create(text="Hello world")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["data"]["status"], "WAITING_CREDITS")
        self.delay.assert_not_called()
        self.assertFalse(Tx.objects.filter(kind=Tx.Kind.RESERVE).exists())

    def test_at_most_5_jobs_can_wait(self):
        self.spend(200)
        for _ in range(5):
            self.assertEqual(self.create().status_code, 201)
        res = self.create()
        self.assertEqual(res.status_code, 429)
        self.assertEqual(Generation.objects.count(), 5)

    def test_a_plan_too_small_for_one_request_is_rejected(self):
        credits.ensure_default_plans()
        Plan.objects.filter(slug="free").update(weekly_credits=2)
        res = self.create(text="Hello world")  # needs 3
        self.assertEqual(res.status_code, 403)
        self.assertIn("plan", res.content.decode().lower())
        self.assertEqual(Generation.objects.count(), 0)

    def test_waiting_jobs_start_when_credits_are_available(self):
        self.spend(200)
        gid = self.new_job()
        self.assertEqual(Generation.objects.get(pk=gid).status, "WAITING_CREDITS")
        Tx.objects.filter(kind=Tx.Kind.ADJUST).delete()  # as if a new week gave new credits
        self.assertEqual(resume_waiting(self.alice), 1)
        self.assertEqual(Generation.objects.get(pk=gid).status, "PENDING")
        self.delay.assert_called_once_with(gid)
        self.assertEqual(self.info()["reserved"], 3)

    def test_resume_keeps_the_order_and_stops_at_the_first_job_that_does_not_fit(self):
        self.spend(199)
        first = self.new_job()
        second = self.new_job()
        now = timezone.now()
        Generation.objects.filter(pk=first).update(created_at=now - timedelta(minutes=2))
        Generation.objects.filter(pk=second).update(created_at=now - timedelta(minutes=1))
        Tx.objects.filter(kind=Tx.Kind.ADJUST).update(amount=-196)  # 4 credits free
        self.assertEqual(resume_waiting(self.alice), 1)
        self.assertEqual(Generation.objects.get(pk=first).status, "PENDING")
        self.assertEqual(Generation.objects.get(pk=second).status, "WAITING_CREDITS")

    def test_resume_without_waiting_jobs_does_nothing(self):
        self.assertEqual(resume_waiting(self.alice), 0)
        self.delay.assert_not_called()

    def test_if_a_resumed_job_cannot_be_queued_it_fails_and_credits_come_back(self):
        self.spend(200)
        gid = self.new_job()
        Tx.objects.filter(kind=Tx.Kind.ADJUST).delete()
        self.delay.side_effect = Exception("redis is down")
        self.assertEqual(resume_waiting(self.alice), 0)
        self.assertEqual(Generation.objects.get(pk=gid).status, "FAILED")
        info = self.info()
        self.assertEqual((info["reserved"], info["available"]), (0, 200))

    def test_another_users_waiting_job_is_not_touched(self):
        bobs = self.make_generation(user=self.bob, status="WAITING_CREDITS")
        resume_waiting(self.alice)
        bobs.refresh_from_db()
        self.assertEqual(bobs.status, "WAITING_CREDITS")
        self.delay.assert_not_called()

    def test_admin_is_never_made_to_wait_and_nothing_is_booked(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        voice = self.make_voice(admin, name="Admin Voice")
        self.client.force_authenticate(user=admin)
        res = self.create(voice=voice)
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()["data"]["status"], "PENDING")
        self.assertFalse(Tx.objects.exists())
        self.assertEqual(
            self.client.get(reverse("credits")).json()["data"], {"unlimited": True, "waiting": 0}
        )

    def test_a_waiting_job_can_be_cancelled_by_deleting_it(self):
        self.spend(200)
        gid = self.new_job()
        res = self.client.delete(reverse("generation-detail", args=[gid]))
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Generation.objects.filter(pk=gid).exists())

    def test_a_stuck_job_gives_its_credits_back(self):
        gid = self.new_job()
        Generation.objects.filter(pk=gid).update(
            status="PROCESSING", started_at=timezone.now() - timedelta(minutes=20)
        )
        call_command("fail_stuck_generations", stdout=StringIO())
        self.assertEqual(Generation.objects.get(pk=gid).status, "FAILED")
        info = self.info()
        self.assertEqual((info["reserved"], info["available"]), (0, 200))

    def test_credits_endpoint_shape(self):
        data = self.client.get(reverse("credits")).json()["data"]
        self.assertEqual((data["limit"], data["available"], data["waiting"]), (200, 200, 0))
        self.assertEqual(data["plan"]["slug"], "free")
        self.assertIn("resets_on", data)

    def test_opening_credits_starts_waiting_jobs(self):
        self.spend(200)
        gid = self.new_job()
        Tx.objects.filter(kind=Tx.Kind.ADJUST).delete()
        data = self.client.get(reverse("credits")).json()["data"]
        self.assertEqual(data["waiting"], 0)
        self.assertEqual(Generation.objects.get(pk=gid).status, "PENDING")

    def test_credits_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(reverse("credits")).status_code, 401)

    def test_a_new_user_gets_the_free_plan_at_signup(self):
        client = APIClient()
        res = client.post(
            reverse("auth-register"),
            {"email": "new@example.com", "password": PASSWORD},
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        plan = Subscription.objects.get(user__email="new@example.com").plan
        self.assertEqual((plan.slug, plan.weekly_credits), ("free", 200))

    def test_assign_free_plan_command(self):
        admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)
        plans = credits.ensure_default_plans()
        Subscription.objects.create(user=self.bob, plan=plans["pro"])
        out = StringIO()
        call_command("assign_free_plan", stdout=out)
        self.assertIn("1 user", out.getvalue())
        self.assertEqual(Subscription.objects.get(user=self.alice).plan.slug, "free")
        self.assertEqual(Subscription.objects.get(user=self.bob).plan.slug, "pro")  # unchanged
        self.assertFalse(Subscription.objects.filter(user=admin).exists())

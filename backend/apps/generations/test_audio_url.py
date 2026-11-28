from unittest.mock import patch

from django.conf import settings
from django.urls import reverse

from apps.voices.storage import StorageError

from .test_history import HistoryTestBase

SIGN = "apps.generations.audio_views.storage.signed_url"


class AudioUrlTests(HistoryTestBase):
    def url(self, generation):
        return reverse("generation-audio-url", args=[generation.id])

    def test_requires_login(self):
        generation = self.make_generation(audio=True)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url(generation)).status_code, 401)

    def test_owner_gets_a_link_with_the_configured_lifetime(self):
        generation = self.make_generation(audio=True)
        with patch(SIGN, return_value="https://example.test/signed") as sign:
            res = self.client.get(self.url(generation))
        self.assertEqual(res.status_code, 200)
        data = res.json()["data"]
        self.assertEqual(data["url"], "https://example.test/signed")
        self.assertEqual(data["expires_in"], settings.GENERATION_AUDIO_URL_SECONDS)
        self.assertEqual(sign.call_args[0][0], "generated-audio")
        self.assertEqual(sign.call_args[1]["expires_in"], settings.GENERATION_AUDIO_URL_SECONDS)

    def test_other_user_gets_404_and_no_link_is_made(self):
        generation = self.make_generation(audio=True)
        self.client.force_authenticate(user=self.bob)
        with patch(SIGN) as sign:
            res = self.client.get(self.url(generation))
        self.assertEqual(res.status_code, 404)
        sign.assert_not_called()

    def test_unknown_id_is_404(self):
        res = self.client.get(
            reverse("generation-audio-url", args=["00000000-0000-0000-0000-000000000000"])
        )
        self.assertEqual(res.status_code, 404)

    def test_failed_generation_has_no_audio_url(self):
        generation = self.make_generation(status="FAILED")
        with patch(SIGN) as sign:
            self.assertEqual(self.client.get(self.url(generation)).status_code, 404)
        sign.assert_not_called()

    def test_completed_without_an_audio_record_is_404(self):
        generation = self.make_generation(status="COMPLETED", audio=False)
        self.assertEqual(self.client.get(self.url(generation)).status_code, 404)

    def test_storage_failure_is_502_without_internal_details(self):
        generation = self.make_generation(audio=True)
        with patch(SIGN, side_effect=StorageError("secret-token-123 at supabase")):
            res = self.client.get(self.url(generation))
        self.assertEqual(res.status_code, 502)
        self.assertNotIn("secret", res.content.decode())

    def test_the_real_rate_limit_is_configured(self):
        rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
        self.assertEqual(rates["audio_url"], "120/hour")

    def test_rate_limit_applies(self):
        generation = self.make_generation(audio=True)
        with patch.dict(
            "rest_framework.throttling.ScopedRateThrottle.THROTTLE_RATES", {"audio_url": "2/hour"}
        ), patch(SIGN, return_value="https://example.test/signed"):
            codes = [self.client.get(self.url(generation)).status_code for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])

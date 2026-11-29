from unittest.mock import patch

from django.test import SimpleTestCase

from . import storage


class DownloadUrlHelperTests(SimpleTestCase):
    def test_adds_download_name_to_a_link_that_has_a_token(self):
        with patch("apps.voices.storage.signed_url", return_value="https://x/y?token=abc") as sign:
            url = storage.download_url("bucket", "path.wav", "My Voice.wav")
        self.assertEqual(url, "https://x/y?token=abc&download=My%20Voice.wav")
        self.assertEqual(sign.call_args[1]["expires_in"], 300)

    def test_special_characters_cannot_break_the_link(self):
        with patch("apps.voices.storage.signed_url", return_value="https://x/y"):
            url = storage.download_url("bucket", "path.wav", "a&b?.wav")
        self.assertEqual(url, "https://x/y?download=a%26b%3F.wav")

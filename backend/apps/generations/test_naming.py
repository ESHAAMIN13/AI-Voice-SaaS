from datetime import date

from django.test import SimpleTestCase

from .naming import MAX_NAME_CHARS, download_filename

DAY = date(2026, 11, 29)


class DownloadFilenameTests(SimpleTestCase):
    def test_normal_name(self):
        self.assertEqual(download_filename("My Voice", DAY), "My-Voice_2026-11-29.wav")

    def test_path_tricks_are_removed(self):
        name = download_filename("../../etc/passwd", DAY)
        self.assertEqual(name, "etc-passwd_2026-11-29.wav")
        self.assertNotIn("..", name)
        self.assertNotIn("/", name)

    def test_non_latin_name_falls_back_to_audio(self):
        self.assertEqual(download_filename("\u0645\u06cc\u0631\u06cc \u0622\u0648\u0627\u0632", DAY), "audio_2026-11-29.wav")

    def test_empty_or_none_name(self):
        self.assertEqual(download_filename("", DAY), "audio_2026-11-29.wav")
        self.assertEqual(download_filename(None, DAY), "audio_2026-11-29.wav")

    def test_long_name_is_cut(self):
        name = download_filename("a" * 200, DAY)
        self.assertEqual(name, "a" * MAX_NAME_CHARS + "_2026-11-29.wav")

    def test_quotes_and_newlines_are_removed(self):
        name = download_filename('a"b\nc;d', DAY)
        self.assertEqual(name, "a-b-c-d_2026-11-29.wav")

    def test_extension_and_date_are_always_present(self):
        for raw in ("x", "!!!", "  ", "My Voice"):
            name = download_filename(raw, DAY)
            self.assertTrue(name.endswith("_2026-11-29.wav"), name)

import re
import unicodedata

MAX_NAME_CHARS = 60


def download_filename(voice_name, when):
    """A safe download name like My-Voice_2026-11-29.wav. Only A-Z, a-z, 0-9, - and _ are kept.

    The name is built on the server from the stored voice name. The client never sends it.
    A name with no Latin letters (for example Urdu) falls back to "audio".
    """
    text = unicodedata.normalize("NFKD", voice_name or "")
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9_-]+", "-", text)
    text = re.sub(r"-{2,}", "-", text).strip("-_")
    text = text[:MAX_NAME_CHARS].strip("-_") or "audio"
    return f"{text}_{when.isoformat()}.wav"

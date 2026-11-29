import httpx

from apps.generations.models import GeneratedAudio
from apps.voices.storage import StorageError, signed_url

a = GeneratedAudio.objects.order_by("-created_at").first()
if a is None:
    raise SystemExit("No generated audio.")
try:
    url = signed_url(a.storage_bucket, a.file_path, 60)
except StorageError as e:
    raise SystemExit("SIGN FAILED: " + str(e))
sep = "&" if "?" in url else "?"
r = httpx.get(url + sep + "download=test-name.wav", headers={"Range": "bytes=0-9"}, timeout=30)
print("status:", r.status_code)
print("content-disposition:", r.headers.get("content-disposition"))
print("content-type:", r.headers.get("content-type"))

import httpx

from apps.generations.models import GeneratedAudio
from apps.voices.storage import StorageError, signed_url

a = GeneratedAudio.objects.filter(duration_sec__isnull=False).order_by("-created_at").first()
if a is None:
    print("No generated audio with a measured duration.")
else:
    try:
        url = signed_url(a.storage_bucket, a.file_path, 60)
    except StorageError as e:
        raise SystemExit("SIGN FAILED: " + str(e))
    r = httpx.get(url, headers={"Range": "bytes=0-99"}, timeout=30)
    print("range request status:", r.status_code, "(206 means seeking works)")
    for h in ("content-type", "accept-ranges", "content-range", "content-length"):
        print(h + ":", r.headers.get(h))
    print("body starts with:", r.content[:4], "| bytes received:", len(r.content))

import logging

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView

from apps.voices import storage
from config.responses import error_response, success_response

from .models import Generation
from .naming import download_filename

logger = logging.getLogger(__name__)


def _completed_audio(request, pk):
    """The generation and its audio, or (None, None) when there is nothing to hand out."""
    generation = get_object_or_404(
        Generation.objects.select_related("audio"), pk=pk, user=request.user
    )  # another user's id gives 404
    audio = getattr(generation, "audio", None)
    if generation.status != Generation.Status.COMPLETED or audio is None:
        return None, None
    return generation, audio


class GenerationAudioUrlView(APIView):
    """PL-1: a short-lived link to listen to one completed generation. Owner only.

    The link is created only when the user presses Play (PL-2) and is never stored or logged (PL-4).
    """

    throttle_scope = "audio_url"  # PL-5

    def get(self, request, pk):
        generation, audio = _completed_audio(request, pk)
        if audio is None:
            return error_response("No audio for this generation.", status=status.HTTP_404_NOT_FOUND)
        seconds = settings.GENERATION_AUDIO_URL_SECONDS
        try:
            url = storage.signed_url(audio.storage_bucket, audio.file_path, expires_in=seconds)
        except storage.StorageError:
            logger.exception("Could not sign audio URL for generation %s", generation.id)
            return error_response(
                "Could not load the audio. Please try again.",
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return success_response({"url": url, "expires_in": seconds})


class GenerationDownloadUrlView(APIView):
    """DL-1: a short-lived link that makes the browser save the file. Owner only.

    The file name is built on the server (DL-2). The link is never stored or logged.
    """

    throttle_scope = "download_url"  # DL-3

    def get(self, request, pk):
        generation, audio = _completed_audio(request, pk)
        if audio is None:
            return error_response("No audio for this generation.", status=status.HTTP_404_NOT_FOUND)
        filename = download_filename(generation.voice_name_snapshot, generation.created_at.date())
        seconds = settings.GENERATION_AUDIO_URL_SECONDS
        try:
            url = storage.download_url(
                audio.storage_bucket, audio.file_path, filename, expires_in=seconds
            )
        except storage.StorageError:
            logger.exception("Could not sign download URL for generation %s", generation.id)
            return error_response(
                "Could not prepare the download. Please try again.",
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return success_response({"url": url, "filename": filename, "expires_in": seconds})

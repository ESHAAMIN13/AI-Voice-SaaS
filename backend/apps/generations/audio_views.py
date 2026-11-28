import logging

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView

from apps.voices import storage
from config.responses import error_response, success_response

from .models import Generation

logger = logging.getLogger(__name__)


class GenerationAudioUrlView(APIView):
    """PL-1: a short-lived link to listen to one completed generation. Owner only.

    The link is created only when the user presses Play (PL-2) and is never stored or logged (PL-4).
    """

    throttle_scope = "audio_url"  # PL-5

    def get(self, request, pk):
        generation = get_object_or_404(
            Generation.objects.select_related("audio"), pk=pk, user=request.user
        )  # another user's id gives 404
        audio = getattr(generation, "audio", None)
        if generation.status != Generation.Status.COMPLETED or audio is None:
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

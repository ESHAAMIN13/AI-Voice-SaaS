import logging

from django.utils import timezone

from apps.usage import credits

from . import runner
from .models import Generation
from .tasks import generate_audio

logger = logging.getLogger(__name__)


def resume_waiting(user):
    """Lazy resume (E-12): start the jobs that were waiting for credits, oldest first.

    Called when the user opens the dashboard or credits, or creates a new generation. A job
    starts only when its credits can be reserved. The first job that does not fit stops the
    loop, so the order is never skipped. Returns how many jobs were started.
    """
    waiting = list(
        Generation.objects.select_related("user")
        .filter(user=user, status=Generation.Status.WAITING_CREDITS)
        .order_by("created_at", "id")[: 10]
    )
    resumed = 0
    for generation in waiting:
        reserved, _ = credits.try_reserve(generation)
        if not reserved:
            break
        moved = Generation.objects.filter(
            pk=generation.pk, status=Generation.Status.WAITING_CREDITS
        ).update(status=Generation.Status.PENDING, updated_at=timezone.now())
        if moved != 1:
            credits.release_reservation(generation.id)  # someone else already moved it
            continue
        try:
            generate_audio.delay(str(generation.id))
        except Exception:
            logger.exception("Could not queue resumed generation %s", generation.id)
            runner.mark_failed(
                generation.id,
                runner.QUEUE_FAILURE,
                from_statuses=(Generation.Status.PENDING,),
            )
            break
        resumed += 1
    return resumed

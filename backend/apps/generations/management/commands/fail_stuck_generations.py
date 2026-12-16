from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.generations import runner
from apps.generations.models import Generation


class Command(BaseCommand):
    help = "Mark generations that stayed PROCESSING for too long as FAILED (credits come back)."

    def handle(self, *args, **options):
        limit = timezone.now() - timedelta(minutes=settings.GENERATION_STUCK_MINUTES)
        ids = list(
            Generation.objects.filter(
                status=Generation.Status.PROCESSING, started_at__lt=limit
            ).values_list("id", flat=True)
        )
        count = 0
        for generation_id in ids:
            count += runner.mark_failed(generation_id, runner.STUCK_FAILURE)
        self.stdout.write(f"{count} stuck generation(s) marked as FAILED.")

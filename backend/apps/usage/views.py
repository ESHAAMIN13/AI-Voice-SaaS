from django.db.models import Count, Q, Sum
from rest_framework.views import APIView

from apps.generations.history import HistoryItemSerializer
from apps.generations.models import Generation
from apps.generations.resume import resume_waiting
from apps.voices.models import VoiceProfile
from config.responses import success_response

from . import credits
from .models import UsageRecord

RECENT_COUNT = 5


class DashboardView(APIView):
    """DB-1: one small summary for the user's own dashboard. Read only, own data only.

    DB-3: "generations" counts what is still in History. "usage" comes from UsageRecord, which is
    kept when a generation is deleted, so the two numbers can differ on purpose.
    Phase 35: "credits" is the weekly credit picture. Opening the dashboard also starts jobs
    that were waiting for credits (lazy resume).
    """

    def get(self, request):
        user = request.user
        Status = Generation.Status

        resume_waiting(user)

        voices = VoiceProfile.objects.filter(user=user).aggregate(
            total=Count("id"),
            approved=Count("id", filter=Q(status=VoiceProfile.Status.APPROVED)),
        )
        generations = Generation.objects.filter(user=user).aggregate(
            total=Count("id"),
            completed=Count("id", filter=Q(status=Status.COMPLETED)),
            failed=Count("id", filter=Q(status=Status.FAILED)),
            active=Count("id", filter=Q(status__in=[Status.PENDING, Status.PROCESSING])),
            waiting=Count("id", filter=Q(status=Status.WAITING_CREDITS)),
        )
        usage = UsageRecord.objects.filter(user=user).aggregate(
            characters=Sum("amount", filter=Q(unit_type=UsageRecord.UnitType.CHARS)),
            seconds=Sum("amount", filter=Q(unit_type=UsageRecord.UnitType.SECONDS)),
        )
        recent = list(
            Generation.objects.filter(user=user)
            .select_related("audio")
            .order_by("-created_at", "-id")[:RECENT_COUNT]
        )

        return success_response(
            {
                "voices": voices,
                "generations": generations,
                "usage": {
                    "characters": int(usage["characters"] or 0),
                    "seconds": round(float(usage["seconds"] or 0), 2),
                },
                "recent": HistoryItemSerializer(recent, many=True).data,
                "credits": credits.summary(user),
            }
        )


class CreditsView(APIView):
    """The weekly credits of the user, for the Generate page. Also starts waiting jobs."""

    def get(self, request):
        resume_waiting(request.user)
        data = credits.summary(request.user)
        data["waiting"] = Generation.objects.filter(
            user=request.user, status=Generation.Status.WAITING_CREDITS
        ).count()
        return success_response(data)

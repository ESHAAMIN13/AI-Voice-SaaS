from django.core.management.base import BaseCommand

from apps.accounts.models import User
from apps.usage import credits
from apps.usage.models import Subscription


class Command(BaseCommand):
    help = "Give the Free plan to every non-admin user who has no plan yet. Safe to run again."

    def handle(self, *args, **options):
        free = credits.ensure_default_plans()["free"]
        users = User.objects.filter(subscription__isnull=True).exclude(role=User.Role.ADMIN)
        count = 0
        for user in users:
            Subscription.objects.get_or_create(
                user=user, defaults={"plan": free, "note": "Assigned by assign_free_plan"}
            )
            count += 1
        self.stdout.write(f"{count} user(s) moved to the Free plan.")

from django.db.models import Count, Sum

from apps.accounts.models import User
from apps.usage import credits
from apps.usage.models import CreditTransaction as Tx

period = credits.current_period()
print("week starts (Monday):", period)
for user in User.objects.order_by("created_at"):
    info = credits.summary(user)
    if info.get("unlimited"):
        print(user.email, "| admin, unlimited")
        continue
    kinds = {
        row["kind"]: (row["n"], row["total"])
        for row in Tx.objects.filter(user=user, period_start=period)
        .order_by()
        .values("kind")
        .annotate(n=Count("id"), total=Sum("amount"))
    }
    print(
        user.email, "|", info["plan"]["slug"],
        "| limit", info["limit"], "used", info["used"],
        "reserved", info["reserved"], "available", info["available"],
    )
    print("   ledger this week:", kinds)

from django.urls import path

from .views import CreditsView, DashboardView

urlpatterns = [
    path("dashboard/", DashboardView.as_view(), name="dashboard"),
    path("credits/", CreditsView.as_view(), name="credits"),
]

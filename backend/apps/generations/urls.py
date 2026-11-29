from django.urls import path

from .audio_views import GenerationAudioUrlView, GenerationDownloadUrlView
from .views import (
    GenerationDetailView,
    GenerationHistoryView,
    GenerationListCreateView,
    GenerationStatusView,
)

urlpatterns = [
    path("generations/", GenerationListCreateView.as_view(), name="generation-list"),
    path("generations/history/", GenerationHistoryView.as_view(), name="generation-history"),
    path("generations/<uuid:pk>/", GenerationDetailView.as_view(), name="generation-detail"),
    path(
        "generations/<uuid:pk>/status/", GenerationStatusView.as_view(), name="generation-status"
    ),
    path(
        "generations/<uuid:pk>/audio-url/",
        GenerationAudioUrlView.as_view(),
        name="generation-audio-url",
    ),
    path(
        "generations/<uuid:pk>/download-url/",
        GenerationDownloadUrlView.as_view(),
        name="generation-download-url",
    ),
]

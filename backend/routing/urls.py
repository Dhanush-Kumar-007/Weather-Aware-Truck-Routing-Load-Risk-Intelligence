from django.urls import path

from .views import AnalyzeRoutesView, HealthCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health-check"),
    path("routes/analyze/", AnalyzeRoutesView.as_view(), name="analyze-routes"),
]

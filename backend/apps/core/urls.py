from django.urls import path

from apps.core.views import health_live, health_live_slash, health_ready, health_ready_slash

urlpatterns = [
    path("health/live", health_live, name="health-live"),
    path("health/live/", health_live_slash, name="health-live-slash"),
    path("health/ready", health_ready, name="health-ready"),
    path("health/ready/", health_ready_slash, name="health-ready-slash"),
]

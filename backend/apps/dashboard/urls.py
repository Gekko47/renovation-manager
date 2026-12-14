from django.urls import path

from apps.dashboard.views import DashboardViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/dashboard/",
        DashboardViewSet.as_view({"get": "list"}),
        name="project-dashboard",
    ),
]

from django.urls import path

from apps.imports.views import ImportJobViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/imports/",
        ImportJobViewSet.as_view({"post": "create"}),
        name="project-import-jobs",
    ),
    path(
        "projects/<uuid:project_id>/imports/<uuid:pk>/",
        ImportJobViewSet.as_view({"get": "retrieve"}),
        name="project-import-job-detail",
    ),
]

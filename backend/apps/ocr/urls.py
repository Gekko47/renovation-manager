from django.urls import path

from apps.ocr.views import OcrJobViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/ocr-jobs/",
        OcrJobViewSet.as_view({"post": "create"}),
        name="project-ocr-jobs",
    ),
    path(
        "projects/<uuid:project_id>/ocr-jobs/<uuid:pk>/",
        OcrJobViewSet.as_view({"get": "retrieve"}),
        name="project-ocr-job-detail",
    ),
]

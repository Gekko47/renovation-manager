from django.urls import path

from apps.exports.views import ProjectExportViewSet, ReportViewSet, ScheduleRevisionViewSet

urlpatterns = [
    path(
        "projects/<uuid:project_id>/exports/",
        ProjectExportViewSet.as_view({"get": "list", "post": "create"}),
        name="project-exports",
    ),
    path(
        "projects/<uuid:project_id>/exports/<uuid:pk>/download/",
        ProjectExportViewSet.as_view({"get": "download"}),
        name="project-export-download",
    ),
    path(
        "projects/<uuid:project_id>/schedule-revisions/",
        ScheduleRevisionViewSet.as_view({"get": "list", "post": "create"}),
        name="project-schedule-revisions",
    ),
    path(
        "projects/<uuid:project_id>/schedule-revisions/<uuid:pk>/",
        ScheduleRevisionViewSet.as_view({"get": "retrieve"}),
        name="project-schedule-revision-detail",
    ),
    path(
        "projects/<uuid:project_id>/schedule-revisions/<uuid:pk>/pdf/",
        ScheduleRevisionViewSet.as_view({"get": "pdf"}),
        name="project-schedule-revision-pdf",
    ),
    path(
        "projects/<uuid:project_id>/schedule-revisions/<uuid:pk>/csv/",
        ScheduleRevisionViewSet.as_view({"get": "csv"}),
        name="project-schedule-revision-csv",
    ),
    path(
        "projects/<uuid:project_id>/reports/budget-summary.csv",
        ReportViewSet.as_view({"get": "budget_summary"}),
        name="project-report-budget-summary",
    ),
    path(
        "projects/<uuid:project_id>/reports/requirements.csv",
        ReportViewSet.as_view({"get": "requirements"}),
        name="project-report-requirements",
    ),
    path(
        "projects/<uuid:project_id>/reports/comparison.csv",
        ReportViewSet.as_view({"get": "comparison"}),
        name="project-report-comparison",
    ),
]

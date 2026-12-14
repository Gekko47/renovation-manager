from django.urls import path

from apps.decisions.views import (
    DecisionActionViewSet,
    DecisionViewSet,
    RequirementTimelineViewSet,
)

urlpatterns = [
    path(
        "projects/<uuid:project_id>/requirements/<uuid:requirement_id>/decisions/",
        DecisionViewSet.as_view({"get": "list", "post": "create"}),
        name="project-requirement-decisions",
    ),
    path(
        "projects/<uuid:project_id>/decisions/<uuid:pk>/approve/",
        DecisionActionViewSet.as_view({"post": "approve"}),
        name="project-decision-approve",
    ),
    path(
        "projects/<uuid:project_id>/decisions/<uuid:pk>/decline/",
        DecisionActionViewSet.as_view({"post": "decline"}),
        name="project-decision-decline",
    ),
    path(
        "projects/<uuid:project_id>/decisions/<uuid:pk>/revoke/",
        DecisionActionViewSet.as_view({"post": "revoke"}),
        name="project-decision-revoke",
    ),
    path(
        "projects/<uuid:project_id>/requirements/<uuid:pk>/history/",
        RequirementTimelineViewSet.as_view({"get": "history"}),
        name="project-requirement-history",
    ),
]

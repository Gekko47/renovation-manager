from django.urls import path
from rest_framework.routers import SimpleRouter

from apps.projects.views import (
    AuditEventViewSet,
    InvitationViewSet,
    MembershipViewSet,
    ProjectViewSet,
    invitation_accept_view,
    invitation_preview_view,
)

router = SimpleRouter(trailing_slash=True)
router.register("projects", ProjectViewSet, basename="project")

urlpatterns = [
    *router.urls,
    path(
        "projects/<uuid:project_id>/members/",
        MembershipViewSet.as_view({"get": "list"}),
        name="project-members",
    ),
    path(
        "projects/<uuid:project_id>/members/<uuid:pk>/",
        MembershipViewSet.as_view({"get": "retrieve", "patch": "partial_update"}),
        name="project-member-detail",
    ),
    path(
        "projects/<uuid:project_id>/members/<uuid:pk>/revoke/",
        MembershipViewSet.as_view({"post": "revoke"}),
        name="project-member-revoke",
    ),
    path(
        "projects/<uuid:project_id>/invitations/",
        InvitationViewSet.as_view({"get": "list", "post": "create"}),
        name="project-invitations",
    ),
    path(
        "projects/<uuid:project_id>/invitations/<uuid:pk>/",
        InvitationViewSet.as_view({"get": "retrieve"}),
        name="project-invitation-detail",
    ),
    path(
        "projects/<uuid:project_id>/invitations/<uuid:pk>/revoke/",
        InvitationViewSet.as_view({"post": "revoke"}),
        name="project-invitation-revoke",
    ),
    path(
        "projects/<uuid:project_id>/audit-events/",
        AuditEventViewSet.as_view({"get": "list"}),
        name="project-audit-events",
    ),
    path(
        "projects/<uuid:project_id>/audit-events/<uuid:pk>/",
        AuditEventViewSet.as_view({"get": "retrieve"}),
        name="project-audit-event-detail",
    ),
    path("invitations/<str:token>/", invitation_preview_view, name="invitation-preview"),
    path("invitations/<str:token>/accept/", invitation_accept_view, name="invitation-accept"),
]

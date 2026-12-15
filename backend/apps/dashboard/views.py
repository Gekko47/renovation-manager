"""Dashboard view: read-only aggregate (plan Phase 3)."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from apps.audit import selectors as audit_selectors
from apps.audit.serializers import AuditEventSerializer
from apps.dashboard import selectors
from apps.dashboard.serializers import DashboardSerializer
from apps.projects import capabilities as caps_module
from apps.projects.scoping import ProjectScopedViewSet
from apps.requirements.models import Requirement


class DashboardViewSet(ProjectScopedViewSet):
    serializer_class = DashboardSerializer
    capability_map = {"list": "project.view"}
    http_method_names = ["get", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Requirement.objects.none()
        return Requirement.objects.filter(project_id=self.member.project_id)

    @extend_schema(responses={200: DashboardSerializer})
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        by_status, by_room = selectors.dashboard_counts(self.member)
        data: dict[str, Any] = {"by_status": by_status, "by_room": by_room}
        if caps_module.has_capability(self.member, "orders.view"):
            from apps.purchasing import selectors as purchasing_selectors
            from apps.purchasing.serializers import DeliverySerializer

            upcoming = purchasing_selectors.upcoming_deliveries(self.member)
            data["upcoming_deliveries"] = DeliverySerializer(
                upcoming, many=True, context=self.get_serializer_context()
            ).data
        # No budget block here (MAJOR-3 option b): the dashboard budget block
        # in the frontend fetches the budget summary endpoint directly, so
        # budget_summary is computed exactly once per dashboard render.
        if caps_module.has_capability(self.member, "audit.view"):
            events = audit_selectors.visible_to(self.member)[:5]
            data["recent_audit_events"] = AuditEventSerializer(events, many=True).data
        return Response(DashboardSerializer(data).data)

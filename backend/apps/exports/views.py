"""Exports views: thin wrappers over services/selectors (ADR 0024)."""

import io
from typing import Any, cast

from django.http import FileResponse
from django.utils.http import content_disposition_header
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import User
from apps.core.idempotency import execute_idempotent
from apps.exports import reports as report_rows
from apps.exports import selectors, services
from apps.exports.csv_writer import render_csv
from apps.exports.models import ScheduleRevision
from apps.exports.serializers import (
    ScheduleRevisionCreateSerializer,
    ScheduleRevisionSerializer,
)
from apps.exports.workflow import RevisionStatus
from apps.media.storage import get_media_storage
from apps.projects.scoping import ProjectScopedViewSet
from apps.projects.services import Conflict
from apps.requirements.models import Requirement


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _csv_response(
    data: bytes, filename: str, *, view: Any, request: Request, report: str = ""
) -> FileResponse:
    response = FileResponse(io.BytesIO(data), content_type="text/csv", as_attachment=True)
    response["Content-Disposition"] = content_disposition_header(True, filename)
    response["Cache-Control"] = "private, no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


class _NoUnmappedMethodMixin:
    """Unmapped verbs (PATCH/DELETE) -> 405, not a capability-map 500."""

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        if getattr(self, "action", None) is None and not getattr(self, "swagger_fake_view", False):
            raise MethodNotAllowed(str(request.method))
        super().initial(request, *args, **kwargs)  # type: ignore[misc]


class ScheduleRevisionViewSet(_NoUnmappedMethodMixin, ProjectScopedViewSet):
    serializer_class = ScheduleRevisionSerializer
    capability_map = {
        "list": "schedules.view",
        "retrieve": "schedules.view",
        "create": "schedules.issue",
        "pdf": "schedules.view",
        "csv": "schedules.view",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["number", "created_at"]
    ordering = ["-number"]

    def get_throttles(self) -> list[Any]:
        if getattr(self, "action", None) in ("create", "pdf", "csv"):
            self.throttle_scope = "exports"
            return [ScopedRateThrottle()]
        return []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ScheduleRevision.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(
        request=ScheduleRevisionCreateSerializer,
        responses={201: ScheduleRevisionSerializer},
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = ScheduleRevisionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        def _do() -> Response:
            obj = services.issue(_user(request), self.project, data, _request_id(request))
            return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

        return execute_idempotent(request, _do)

    def _download(self, request: Request, fmt: str) -> Any:
        revision = self.get_object()
        if revision.status != RevisionStatus.READY:
            raise Conflict("Schedule revision files are not ready yet.")
        asset = revision.pdf_asset if fmt == "pdf" else revision.csv_asset
        if asset is None or not asset.storage_key:
            raise NotFound("Schedule revision file is not available.")
        storage = get_media_storage()
        if not storage.exists(asset.storage_key):
            raise NotFound("Schedule revision file is not available.")
        services.record_export(
            _user(request),
            self.project,
            fmt=fmt,
            revision=revision,
            request_id=_request_id(request),
        )
        content_type = "application/pdf" if fmt == "pdf" else "text/csv"
        filename = services.download_filename(self.project, revision, fmt)
        response = FileResponse(
            storage.open(asset.storage_key, "rb"),
            content_type=content_type,
            as_attachment=True,
        )
        response["Content-Disposition"] = content_disposition_header(True, filename)
        response["Cache-Control"] = "private, no-cache"
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "sandbox; default-src 'none'"
        if asset.sha256:
            response["ETag"] = f'"{asset.sha256}"'
        return response

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def pdf(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        return self._download(request, "pdf")

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def csv(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        return self._download(request, "csv")


class ReportViewSet(_NoUnmappedMethodMixin, ProjectScopedViewSet):
    """Synchronous live-data CSV reports (internal only, reports.export)."""

    serializer_class = ScheduleRevisionSerializer
    capability_map = {
        "budget_summary": "reports.export",
        "requirements": "reports.export",
        "comparison": "reports.export",
    }
    http_method_names = ["get", "head", "options"]
    pagination_class = None

    def get_throttles(self) -> list[Any]:
        self.throttle_scope = "exports"
        return [ScopedRateThrottle()]

    def get_queryset(self) -> Any:
        return ScheduleRevision.objects.none()

    def _report(self, request: Request, report: str, header: list[str], rows: list[Any]) -> Any:
        services.record_export(
            _user(request), self.project, fmt="csv", report=report, request_id=_request_id(request)
        )
        data = render_csv(header, rows)
        filename = f"{services._slugify(str(self.project.name))}-{report}.csv"
        return _csv_response(data, filename, view=self, request=request, report=report)

    @extend_schema(exclude=True)
    @action(detail=False, methods=["get"], url_path="budget-summary")
    def budget_summary(self, request: Request, **kwargs: Any) -> Any:
        rows = report_rows.budget_summary_rows(self.member, self.project)
        return self._report(request, "budget-summary", report_rows.BUDGET_SUMMARY_HEADER, rows)

    @extend_schema(exclude=True)
    @action(detail=False, methods=["get"], url_path="requirements")
    def requirements(self, request: Request, **kwargs: Any) -> Any:
        rows = report_rows.requirements_rows(self.project)
        return self._report(request, "requirements", report_rows.REQUIREMENTS_HEADER, rows)

    @extend_schema(exclude=True)
    @action(detail=False, methods=["get"], url_path="comparison")
    def comparison(self, request: Request, **kwargs: Any) -> Any:
        requirement_id = request.query_params.get("requirement")
        if not requirement_id:
            raise ValidationError({"requirement": ["A requirement id is required."]})
        requirement = Requirement.objects.filter(
            id=requirement_id, project_id=self.project.id, archived_at__isnull=True
        ).first()
        if requirement is None:
            raise NotFound("Requirement not found.")
        rows = report_rows.comparison_rows(self.member, self.project, requirement)
        return self._report(request, "comparison", report_rows.COMPARISON_HEADER, rows)

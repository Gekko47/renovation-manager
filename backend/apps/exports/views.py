"""Exports views: thin wrappers over services/selectors (ADR 0024, ADR 0042)."""

import io
from typing import Any, cast

from django.http import FileResponse, HttpResponseNotModified
from django.utils.http import content_disposition_header
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.idempotency import execute_idempotent
from apps.core.throttling import TrustedScopedRateThrottle
from apps.exports import project_export, selectors, services
from apps.exports import reports as report_rows
from apps.exports.csv_writer import render_csv
from apps.exports.models import ProjectExport, ScheduleRevision
from apps.exports.serializers import (
    ProjectExportSerializer,
    ScheduleRevisionCreateSerializer,
    ScheduleRevisionSerializer,
)
from apps.exports.workflow import ExportStatus, RevisionStatus
from apps.media.storage import get_media_storage
from apps.projects.scoping import ProjectScopedViewSet
from apps.projects.services import Conflict
from apps.requirements.models import Requirement


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _apply_download_headers(response: Any, filename: str, etag: str | None = None) -> None:
    response["Content-Disposition"] = content_disposition_header(True, filename)
    response["Cache-Control"] = "private, no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    response["Cross-Origin-Resource-Policy"] = "same-origin"
    if etag:
        response["ETag"] = etag


def _not_modified(request: Request, filename: str, etag: str | None) -> Any | None:
    if etag and request.headers.get("If-None-Match") == etag:
        response = HttpResponseNotModified()
        _apply_download_headers(response, filename, etag)
        return response
    return None


def _csv_response(
    data: bytes,
    filename: str,
    request: Request | None = None,
    etag: str | None = None,
) -> Any:
    if request is not None:
        cached = _not_modified(request, filename, etag)
        if cached is not None:
            return cached
    response = FileResponse(io.BytesIO(data), content_type="text/csv", as_attachment=True)
    _apply_download_headers(response, filename, etag)
    return response


def _file_download(
    request: Request,
    handle: Any,
    content_type: str,
    filename: str,
    etag: str | None = None,
) -> Any:
    cached = _not_modified(request, filename, etag)
    if cached is not None:
        handle.close()
        return cached
    response = FileResponse(handle, content_type=content_type, as_attachment=True)
    _apply_download_headers(response, filename, etag)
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
        # Legacy read-only attachment download (ADR 0042); no new PDFs.
        "pdf": "schedules.view",
        "csv": "schedules.view",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["number", "created_at"]
    ordering = ["-number"]

    def get_throttles(self) -> list[Any]:
        if getattr(self, "action", None) in ("create", "pdf", "csv"):
            self.throttle_scope = "exports"
            return [TrustedScopedRateThrottle()]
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

    def _csv_download(self, request: Request) -> Any:
        revision = self.get_object()
        if revision.status != RevisionStatus.READY:
            raise Conflict("Schedule revision files are not ready yet.")
        asset = revision.csv_asset
        if asset is None or not asset.storage_key:
            raise NotFound("Schedule revision file is not available.")
        storage = get_media_storage()
        if not storage.exists(asset.storage_key):
            raise NotFound("Schedule revision file is not available.")
        services.record_export(
            _user(request),
            self.project,
            fmt="csv",
            revision=revision,
            request_id=_request_id(request),
        )
        filename = services.download_filename(self.project, revision, "csv")
        etag = f'"{asset.sha256}"' if asset.sha256 else None
        return _file_download(
            request, storage.open(asset.storage_key, "rb"), "text/csv", filename, etag
        )

    def _legacy_pdf_download(self, request: Request) -> Any:
        """Read-only legacy PDF attachment (Phase 1A ADR 0042; no generation)."""
        revision = self.get_object()
        if revision.status != RevisionStatus.READY:
            raise Conflict("Schedule revision files are not ready yet.")
        asset = revision.pdf_asset
        if asset is None or not asset.storage_key:
            raise NotFound("Schedule revision PDF is not available.")
        storage = get_media_storage()
        if not storage.exists(asset.storage_key):
            raise NotFound("Schedule revision PDF is not available.")
        services.record_export(
            _user(request),
            self.project,
            fmt="pdf",
            revision=revision,
            request_id=_request_id(request),
        )
        filename = services.download_filename(self.project, revision, "pdf")
        etag = f'"{asset.sha256}"' if asset.sha256 else None
        return _file_download(
            request,
            storage.open(asset.storage_key, "rb"),
            "application/pdf",
            filename,
            etag,
        )

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def pdf(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        return self._legacy_pdf_download(request)

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def csv(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        return self._csv_download(request)


class ReportViewSet(_NoUnmappedMethodMixin, ProjectScopedViewSet):
    """Synchronous live-data CSV reports (internal only, reports.export)."""

    # Reports return CSV downloads; there is no model serialisation here.
    serializer_class = serializers.Serializer
    capability_map = {
        "budget_summary": "reports.export",
        "requirements": "reports.export",
        "comparison": "reports.export",
    }
    http_method_names = ["get", "head", "options"]
    pagination_class = None

    def get_throttles(self) -> list[Any]:
        self.throttle_scope = "exports"
        return [TrustedScopedRateThrottle()]

    def get_queryset(self) -> Any:
        return ScheduleRevision.objects.none()

    def _report(self, request: Request, report: str, header: list[str], rows: list[Any]) -> Any:
        services.record_export(
            _user(request), self.project, fmt="csv", report=report, request_id=_request_id(request)
        )
        data = render_csv(header, rows)
        filename = f"{services.slugify_name(str(self.project.name))}-{report}.csv"
        return _csv_response(data, filename)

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


class ProjectExportViewSet(_NoUnmappedMethodMixin, ProjectScopedViewSet):
    """Everything in a project as one zip file, for owners only (ADR 0067)."""

    serializer_class = ProjectExportSerializer
    capability_map = {
        "list": "project.manage",
        "create": "project.manage",
        "download": "project.manage",
    }
    allowed_when_archived = frozenset({"create"})
    http_method_names = ["get", "post", "head", "options"]

    def get_throttles(self) -> list[Any]:
        if getattr(self, "action", None) in ("create", "download"):
            self.throttle_scope = "exports"
            return [TrustedScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ProjectExport.objects.none()
        return selectors.project_exports(self.member)

    @extend_schema(request=None, responses={202: ProjectExportSerializer})
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        export = project_export.request_export(_user(request), self.project, _request_id(request))
        return Response(self.get_serializer(export).data, status=status.HTTP_202_ACCEPTED)

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def download(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        export = self.get_object()
        if export.status == ExportStatus.GENERATING:
            raise Conflict("The export is not ready yet.")
        storage = get_media_storage()
        if export.status != ExportStatus.READY or not storage.exists(export.storage_key):
            raise NotFound("This export is no longer available. Make a new one.")
        services.record_export(
            _user(request),
            self.project,
            fmt="zip",
            report="project",
            request_id=_request_id(request),
        )
        filename = (
            f"{services.slugify_name(str(self.project.name))}-{export.created_at:%Y-%m-%d}.zip"
        )
        return _file_download(
            request, storage.open(export.storage_key, "rb"), "application/zip", filename
        )

"""Media views: thin wrappers over services/selectors (plan 3.3/7)."""

from typing import Any, cast

import django_filters  # type: ignore[import-untyped]
from django.http import FileResponse, HttpResponseNotModified
from django.utils.http import content_disposition_header
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.idempotency import OPTIONAL_KEY_PARAMETER, execute_with_optional_key
from apps.core.throttling import TrustedScopedRateThrottle
from apps.media import selectors, services
from apps.media.models import AssetLink, MediaAsset
from apps.media.serializers import (
    AssetLinkCreateSerializer,
    AssetLinkSerializer,
    AssetUploadSerializer,
    MediaAssetSerializer,
)
from apps.media.storage import get_media_storage
from apps.projects import capabilities as caps_module
from apps.projects.scoping import ProjectScopedViewSet


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _require_catalog_write(member: Any) -> None:
    if not caps_module.has_capability(member, "catalog.write"):
        raise PermissionDenied("You do not have permission to perform this action.")


class MediaAssetFilterSet(django_filters.FilterSet):  # type: ignore[misc]
    """Declared filters for the files library (ADR 0026 MAJOR-3).

    ``unassigned=true`` keeps assets with zero AssetLink rows among the
    caller's visible_to queryset. The incoming queryset is already
    selectors.visible_to(member, MediaAsset), so composing with it preserves
    external asset visibility, schedule_export exclusion and deleted exclusion
    without importing any higher layer.
    """

    unassigned = django_filters.BooleanFilter(method="filter_unassigned")

    class Meta:
        model = MediaAsset
        fields = ["kind", "status", "visibility", "unassigned"]

    def filter_unassigned(self, qs: Any, name: str, value: bool) -> Any:
        if not value:
            return qs
        linked_asset_ids = AssetLink.objects.filter(asset_id__in=qs.values("id")).values("asset_id")
        return qs.exclude(id__in=linked_asset_ids)


class MediaAssetViewSet(ProjectScopedViewSet):
    serializer_class = MediaAssetSerializer
    filterset_class = MediaAssetFilterSet
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "content": "project.view",
        "create": "media.upload",
        "partial_update": "media.upload",
        "share": "media.upload",
        "unshare": "media.upload",
        "create_link": "media.upload",
        "unlink": "media.upload",
        "destroy": "media.upload",
    }
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    search_fields = ["label", "caption"]
    ordering_fields = ["created_at", "label"]
    ordering = ["-created_at"]

    def get_throttles(self) -> list[Any]:
        if getattr(self, "action", None) == "create":
            self.throttle_scope = "uploads"
            return [TrustedScopedRateThrottle()]
        return []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return MediaAsset.objects.none()
        return selectors.visible_to(self.member, MediaAsset)

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            serializer = AssetUploadSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = dict(serializer.validated_data)
            if data.get("link_type"):
                _require_catalog_write(self.member)
            file_obj = data.pop("file")
            asset = services.upload_asset(
                _user(request), self.project, file_obj, data, _request_id(request)
            )
            return Response(self.get_serializer(asset).data, status=status.HTTP_202_ACCEPTED)

        return execute_with_optional_key(request, _do)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_asset_metadata(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        services.soft_delete_asset(_user(request), self.project, target, _request_id(request))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={200: MediaAssetSerializer})
    @action(detail=True, methods=["post"])
    def share(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.share_asset(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: MediaAssetSerializer})
    @action(detail=True, methods=["post"])
    def unshare(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.unshare_asset(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=AssetLinkCreateSerializer, responses={201: AssetLinkSerializer})
    @action(detail=True, methods=["post"], url_path="links")
    def create_link(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        _require_catalog_write(self.member)
        target = self.get_object()
        serializer = AssetLinkCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        link = services.create_asset_link(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(AssetLinkSerializer(link).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"links/(?P<link_id>[^/.]+)")
    def unlink(
        self, request: Request, pk: Any = None, link_id: Any = None, **kwargs: Any
    ) -> Response:
        _require_catalog_write(self.member)
        target = self.get_object()
        link = target.links.filter(id=link_id).first()
        if link is None:
            raise NotFound("Link not found.")
        services.delete_asset_link(_user(request), self.project, target, link, _request_id(request))
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(exclude=True)
    @action(detail=True, methods=["get"])
    def content(self, request: Request, pk: Any = None, **kwargs: Any) -> Any:
        asset = self.get_object()
        if asset.status != "ready":
            raise NotFound("Asset content is not available.")
        variant = str(request.query_params.get("variant") or "original")
        if variant not in ("original", "display", "thumb"):
            raise ValidationError({"variant": ["Invalid variant."]})
        if variant == "original":
            key = asset.storage_key
            content_type = asset.content_type or "application/octet-stream"
        elif variant == "display":
            key = asset.display_key
            content_type = "image/jpeg"
        else:
            key = asset.thumb_key
            content_type = "image/jpeg"
        # Never serve active/browser-executable types from media (S30).
        if content_type.lower() in ("text/html", "image/svg+xml"):
            raise NotFound("Asset content is not available.")
        if not key:
            raise NotFound("Asset content is not available.")
        storage = get_media_storage()
        if not storage.exists(key):
            raise NotFound("Asset content is not available.")
        etag = f'"{asset.sha256}-{variant}"'
        download = str(request.query_params.get("download") or "") in ("1", "true")
        inline_types = ("image/jpeg", "image/png", "image/webp")
        as_attachment = download or content_type.lower() not in inline_types
        ext_map = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
            "application/pdf": "pdf",
        }
        filename = (
            f"{services.slugify_label(asset.label, asset.id)}.{ext_map.get(content_type, 'bin')}"
        )
        headers: dict[str, str] = {
            "Content-Disposition": content_disposition_header(as_attachment, filename) or "",
            "Cache-Control": "private, no-cache",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cross-Origin-Resource-Policy": "same-origin",
            "ETag": etag,
        }
        if request.headers.get("If-None-Match") == etag:
            response = HttpResponseNotModified()
            for header, value in headers.items():
                response[header] = value
            return response
        file_handle = storage.open(key, "rb")
        file_response = FileResponse(
            file_handle, content_type=content_type, as_attachment=as_attachment
        )
        for header, value in headers.items():
            file_response[header] = value
        return file_response

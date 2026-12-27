"""Media serializers: explicit fields, never storage keys/sha256/filename."""

from typing import Any

from rest_framework import serializers

from apps.media.models import AssetKind, AssetLink, AssetTargetType, AssetVisibility, MediaAsset
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField


class AssetLinkSerializer(serializers.ModelSerializer[Any]):
    asset = ProjectScopedPrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = AssetLink
        fields = [
            "id",
            "project",
            "asset",
            "target_type",
            "target_id",
            "sort_order",
            "is_cover",
            "needs_place",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class MediaAssetSerializer(serializers.ModelSerializer[Any]):
    links = AssetLinkSerializer(many=True, read_only=True)

    class Meta:
        model = MediaAsset
        fields = [
            "id",
            "project",
            "kind",
            "label",
            "caption",
            "content_type",
            "scan_backend",
            "size_bytes",
            "width",
            "height",
            "status",
            "reject_reason",
            "visibility",
            "uploaded_by",
            "deleted_at",
            "purge_after",
            "links",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "kind",
            "content_type",
            "scan_backend",
            "size_bytes",
            "width",
            "height",
            "status",
            "reject_reason",
            "visibility",
            "uploaded_by",
            "deleted_at",
            "purge_after",
            "links",
            "created_at",
            "updated_at",
        ]


class AssetUploadSerializer(serializers.Serializer[Any]):
    file = serializers.FileField()
    kind = serializers.ChoiceField(choices=AssetKind.choices, required=False, default="other")
    label = serializers.CharField(  # type: ignore[assignment]
        required=False, allow_blank=True, default="", max_length=200
    )
    caption = serializers.CharField(required=False, allow_blank=True, default="")
    visibility = serializers.ChoiceField(
        choices=AssetVisibility.choices, required=False, default="internal"
    )
    link_type = serializers.ChoiceField(
        choices=AssetTargetType.choices, required=False, allow_blank=True, default=""
    )
    link_id = serializers.UUIDField(required=False, allow_null=True)
    needs_place = serializers.BooleanField(required=False, default=False)


class AssetLinkCreateSerializer(serializers.Serializer[Any]):
    target_type = serializers.ChoiceField(choices=AssetTargetType.choices)
    target_id = serializers.UUIDField()
    sort_order = serializers.IntegerField(required=False, default=0)
    is_cover = serializers.BooleanField(required=False, default=False)
    needs_place = serializers.BooleanField(required=False, default=False)

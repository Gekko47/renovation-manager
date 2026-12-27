"""Exports serializers: explicit fields, snapshot never serialised (ADR 0024)."""

from typing import Any

from rest_framework import serializers

from apps.exports.models import ProjectExport, ScheduleRevision
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.projects.visibility import INTERNAL_ONLY_FIELDS


class ScheduleRevisionRedactingMixin:
    context: dict[str, Any]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)  # type: ignore[misc]
        member = self.context.get("member")
        if member is not None and getattr(member, "is_external", False):
            for field in INTERNAL_ONLY_FIELDS:
                data.pop(field, None)
        return data


class ScheduleRevisionSerializer(ScheduleRevisionRedactingMixin, serializers.ModelSerializer[Any]):
    issued_by_name = serializers.CharField(source="issued_by.display_name", read_only=True)
    # Phase 1A (ADR 0042): legacy pdf_asset column stays for one release but is
    # no longer exposed; schedule exports are CSV only.
    csv_asset = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)

    class Meta:
        model = ScheduleRevision
        fields = [
            "id",
            "project",
            "number",
            "title",
            "notes",
            "scope_filter",
            "include_prices",
            "shared_with_external",
            "status",
            "generation_error",
            "issued_by",
            "issued_by_name",
            "issued_at",
            "csv_asset",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ScheduleRevisionCreateSerializer(serializers.Serializer[Any]):
    title = serializers.CharField(max_length=200)
    notes = serializers.CharField(required=False, allow_blank=True, default="", max_length=2000)
    scope_filter = serializers.JSONField(required=False)
    include_prices = serializers.BooleanField(required=False, default=False)
    shared_with_external = serializers.BooleanField(required=False, default=False)


class ProjectExportSerializer(serializers.ModelSerializer[Any]):
    requested_by_name = serializers.CharField(source="requested_by.display_name", read_only=True)

    class Meta:
        model = ProjectExport
        fields = [
            "id",
            "status",
            "error_code",
            "size_bytes",
            "requested_by_name",
            "created_at",
            "ready_at",
            "expires_at",
        ]
        read_only_fields = fields

"""Imports serializers: explicit fields, suggestions redacted for external."""

from typing import Any

from rest_framework import serializers

from apps.imports.models import ImportJob


class ImportJobRedactingMixin:
    context: dict[str, Any]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)  # type: ignore[misc]
        member = self.context.get("member")
        if member is None or getattr(member, "is_external", True):
            # Nested JSON-LD price suggestions are internal-only (defence in
            # depth; the endpoint itself requires catalog.write).
            data.pop("result", None)
        return data


class ImportJobSerializer(ImportJobRedactingMixin, serializers.ModelSerializer[Any]):
    project = serializers.UUIDField(source="project_id", read_only=True)
    requested_by = serializers.UUIDField(source="requested_by_id", read_only=True)

    class Meta:
        model = ImportJob
        fields = [
            "id",
            "project",
            "requested_by",
            "url",
            "status",
            "result",
            "error_code",
            "completed_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ImportJobCreateSerializer(serializers.Serializer[Any]):
    url = serializers.CharField(max_length=2048, allow_blank=False, trim_whitespace=False)

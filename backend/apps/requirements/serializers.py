"""Requirements serializers: explicit fields, external redaction (5.2)."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.requirements import workflow
from apps.requirements.models import (
    Category,
    Requirement,
    RequirementStatus,
    RequirementStatusEvent,
    Room,
)


class _ExternalRedactionMixin:
    context: dict[str, Any]

    def _is_external(self) -> bool:
        member = self.context.get("member")
        if member is None:
            return True  # safe default: unresolved member is treated external
        return bool(getattr(member, "is_external", False))


class CategorySerializer(serializers.ModelSerializer[Any]):
    class Meta:
        model = Category
        fields = [
            "id",
            "project",
            "name",
            "sort_order",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]


class RoomSerializer(_ExternalRedactionMixin, serializers.ModelSerializer[Any]):
    class Meta:
        model = Room
        fields = [
            "id",
            "project",
            "name",
            "room_type",
            "level",
            "description",
            "internal_notes",
            "sort_order",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)
        if self._is_external():
            data.pop("internal_notes", None)
        return data


class RequirementSerializer(_ExternalRedactionMixin, serializers.ModelSerializer[Any]):
    room = ProjectScopedPrimaryKeyRelatedField(
        queryset=Room.objects.all(), required=False, allow_null=True
    )
    category = ProjectScopedPrimaryKeyRelatedField(queryset=Category.objects.all())
    allowed_transitions = serializers.SerializerMethodField()
    option_counts = serializers.SerializerMethodField()

    class Meta:
        model = Requirement
        fields = [
            "id",
            "project",
            "room",
            "category",
            "name",
            "description",
            "quantity",
            "unit",
            "priority",
            "status",
            "status_before_pause",
            "estimated_unit_cost",
            "needed_by",
            "allow_multiple_selections",
            "installation_notes",
            "technical_notes",
            "internal_notes",
            "archived_at",
            "archived_by",
            "allowed_transitions",
            "option_counts",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "status",
            "status_before_pause",
            "archived_at",
            "archived_by",
            "allowed_transitions",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(serializers.DictField(child=serializers.IntegerField()))
    def get_option_counts(self, obj: Any) -> dict[str, int]:
        return {
            "candidate": int(getattr(obj, "option_counts_candidate", 0) or 0),
            "shortlisted": int(getattr(obj, "option_counts_shortlisted", 0) or 0),
            "rejected": int(getattr(obj, "option_counts_rejected", 0) or 0),
            "approved": int(getattr(obj, "option_counts_approved", 0) or 0),
        }

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_allowed_transitions(self, obj: Any) -> list[str]:
        if not isinstance(obj, Requirement):
            return []
        return workflow.allowed_manual_targets(obj)

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)
        if self._is_external():
            data.pop("internal_notes", None)
            data.pop("estimated_unit_cost", None)
        return data


class RequirementStatusEventSerializer(serializers.ModelSerializer[Any]):
    requirement = ProjectScopedPrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = RequirementStatusEvent
        fields = [
            "id",
            "project",
            "requirement",
            "from_status",
            "to_status",
            "actor",
            "reason",
            "created_at",
        ]
        read_only_fields = fields


class TransitionSerializer(serializers.Serializer[Any]):
    to = serializers.ChoiceField(choices=RequirementStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)

"""Decisions serializers: explicit fields, project-scoped FKs (ADR 0021)."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.decisions.models import Decision
from apps.products.models import ProductOption
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField


class DecisionSerializer(serializers.ModelSerializer[Any]):
    requirement = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    option = ProjectScopedPrimaryKeyRelatedField(queryset=ProductOption.objects.all())
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, required=False)
    proposed_by: Any = serializers.PrimaryKeyRelatedField(read_only=True)
    decided_by: Any = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)
    supersedes = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)

    class Meta:
        model = Decision
        fields = [
            "id",
            "project",
            "requirement",
            "option",
            "quantity",
            "state",
            "is_exclusive",
            "proposed_by",
            "proposed_at",
            "decided_by",
            "decided_at",
            "note",
            "reason",
            "supersedes",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "requirement",
            "state",
            "is_exclusive",
            "proposed_by",
            "proposed_at",
            "decided_by",
            "decided_at",
            "reason",
            "supersedes",
            "created_at",
            "updated_at",
        ]

    def validate_quantity(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value


class DecisionReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)


class TimelineItemSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(
        choices=["requirement_status", "option_status", "decision", "comment"]
    )
    id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    actor = serializers.UUIDField(allow_null=True, required=False)
    from_status = serializers.CharField(allow_null=True, required=False)
    to_status = serializers.CharField(allow_null=True, required=False)
    state = serializers.CharField(allow_null=True, required=False)
    requirement = serializers.UUIDField(allow_null=True, required=False)
    option = serializers.UUIDField(allow_null=True, required=False)
    visibility = serializers.CharField(allow_null=True, required=False)
    body = serializers.CharField(allow_null=True, required=False)
    reason = serializers.CharField(allow_null=True, required=False)
    decided_by = serializers.UUIDField(allow_null=True, required=False)
    decided_at = serializers.DateTimeField(allow_null=True, required=False)

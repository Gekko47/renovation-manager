"""Budgets serializers: explicit fields, project-scoped FKs, redaction."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.budgets.models import BudgetAllocation, BudgetScope
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.projects.visibility import INTERNAL_ONLY_FIELDS
from apps.requirements.models import Category, Room


class BudgetRedactingMixin:
    context: dict[str, Any]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)  # type: ignore[misc]
        member = self.context.get("member")
        if member is not None and getattr(member, "is_external", False):
            for field in INTERNAL_ONLY_FIELDS:
                data.pop(field, None)
        return data


class BudgetAllocationSerializer(BudgetRedactingMixin, serializers.ModelSerializer[Any]):
    category = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)
    room = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)
    updated_by: Any = serializers.PrimaryKeyRelatedField(read_only=True, allow_null=True)

    class Meta:
        model = BudgetAllocation
        fields = [
            "id",
            "project",
            "scope",
            "category",
            "room",
            "amount",
            "contingency_amount",
            "notes",
            "updated_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class BudgetAllocationCreateSerializer(serializers.Serializer[Any]):
    scope = serializers.ChoiceField(choices=BudgetScope.choices)
    category = ProjectScopedPrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )
    room = ProjectScopedPrimaryKeyRelatedField(
        queryset=Room.objects.all(), required=False, allow_null=True
    )
    amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    contingency_amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        default=Decimal("0"),
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        scope = attrs.get("scope")
        category = attrs.get("category")
        room = attrs.get("room")
        contingency = attrs.get("contingency_amount") or Decimal("0")
        errors: dict[str, list[str]] = {}
        if scope == BudgetScope.PROJECT:
            if category is not None:
                errors["category"] = ["Project-scope allocations have no category."]
            if room is not None:
                errors["room"] = ["Project-scope allocations have no room."]
        elif scope == BudgetScope.CATEGORY:
            if category is None:
                errors["category"] = ["Category is required for category-scope allocations."]
            if room is not None:
                errors["room"] = ["Category-scope allocations have no room."]
            if contingency != 0:
                errors["contingency_amount"] = [
                    "Contingency is only allowed on project-scope allocations."
                ]
        elif scope == BudgetScope.ROOM:
            if room is None:
                errors["room"] = ["Room is required for room-scope allocations."]
            if category is not None:
                errors["category"] = ["Room-scope allocations have no category."]
            if contingency != 0:
                errors["contingency_amount"] = [
                    "Contingency is only allowed on project-scope allocations."
                ]
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class BudgetAllocationPatchSerializer(serializers.Serializer[Any]):
    # scope/category/room are immutable after creation, but accepted here so a
    # differing value reaches the service guard and returns 400 (MAJOR-1);
    # a same-value PATCH is a no-op for those fields and succeeds.
    scope = serializers.ChoiceField(choices=BudgetScope.choices, required=False)
    category = ProjectScopedPrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )
    room = ProjectScopedPrimaryKeyRelatedField(
        queryset=Room.objects.all(), required=False, allow_null=True
    )
    amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )
    contingency_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), required=False
    )
    notes = serializers.CharField(required=False, allow_blank=True)


class BudgetSummaryRowSerializer(serializers.Serializer[Any]):
    scope = serializers.CharField()
    category_id = serializers.UUIDField(allow_null=True)
    category_name = serializers.CharField(allow_null=True)
    room_id = serializers.UUIDField(allow_null=True)
    room_name = serializers.CharField(allow_null=True)
    allocation_id = serializers.UUIDField(allow_null=True)
    planned = serializers.DecimalField(max_digits=14, decimal_places=2)
    estimated = serializers.DecimalField(max_digits=14, decimal_places=2)
    approved = serializers.DecimalField(max_digits=14, decimal_places=2)
    committed = serializers.DecimalField(max_digits=14, decimal_places=2)
    actual = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)
    forecast = serializers.DecimalField(max_digits=14, decimal_places=2)
    remaining = serializers.DecimalField(max_digits=14, decimal_places=2)
    remaining_after_contingency = serializers.DecimalField(
        max_digits=14, decimal_places=2, allow_null=True
    )
    contingency_amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    unallocated = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)


class BudgetSummarySerializer(serializers.Serializer[Any]):
    currency = serializers.CharField()
    price_basis = serializers.CharField()
    unpriced_requirements = serializers.IntegerField()
    foreign_currency_prices = serializers.IntegerField()
    project = BudgetSummaryRowSerializer()
    categories = BudgetSummaryRowSerializer(many=True)
    rooms = BudgetSummaryRowSerializer(many=True)

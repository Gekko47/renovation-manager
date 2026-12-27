"""Visits serializers: explicit fields, project-scoped FKs (ADR 0020)."""

import uuid
from typing import Any

from rest_framework import serializers

from apps.products.models import OptionStatus, ProductOption
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.requirements.models import Requirement
from apps.suppliers.models import Supplier, SupplierBranch
from apps.visits.models import SupplierVisit, VisitAction


class SupplierVisitSerializer(serializers.ModelSerializer[Any]):
    supplier = ProjectScopedPrimaryKeyRelatedField(queryset=Supplier.objects.all())
    branch = ProjectScopedPrimaryKeyRelatedField(
        queryset=SupplierBranch.objects.all(), required=False, allow_null=True, default=None
    )
    requirements = ProjectScopedPrimaryKeyRelatedField(
        many=True, queryset=Requirement.objects.all(), required=False
    )
    options = ProjectScopedPrimaryKeyRelatedField(
        many=True, queryset=ProductOption.objects.all(), required=False
    )
    visited_by: Any = serializers.PrimaryKeyRelatedField(read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    branch_name = serializers.SerializerMethodField()

    def get_branch_name(self, obj: SupplierVisit) -> str | None:
        branch = obj.branch
        return branch.name if branch is not None else None

    class Meta:
        model = SupplierVisit
        fields = [
            "id",
            "project",
            "supplier",
            "supplier_name",
            "branch",
            "branch_name",
            "visited_on",
            "visited_by",
            "internal_notes",
            "requirements",
            "options",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "visited_by",
            "supplier_name",
            "branch_name",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]


class VisitActionSerializer(serializers.ModelSerializer[Any]):
    visit = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    completed_by: Any = serializers.PrimaryKeyRelatedField(read_only=True)
    description = serializers.CharField(max_length=2000)

    class Meta:
        model = VisitAction
        fields = [
            "id",
            "project",
            "visit",
            "description",
            "due_on",
            "completed_at",
            "completed_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "visit",
            "completed_at",
            "completed_by",
            "created_at",
            "updated_at",
        ]


class SupplierOverviewSerializer(serializers.ModelSerializer[Any]):
    visit_count = serializers.IntegerField(read_only=True)
    last_visited_on = serializers.DateField(read_only=True, allow_null=True)
    product_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Supplier
        fields = [
            "id",
            "name",
            "supplier_type",
            "archived_at",
            "visit_count",
            "last_visited_on",
            "product_count",
        ]
        read_only_fields = fields


class SupplierProductSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True, source="option.id")
    name = serializers.CharField(read_only=True, source="option.name")
    status = serializers.ChoiceField(
        choices=OptionStatus.choices, read_only=True, source="option.status"
    )
    requirement = serializers.UUIDField(
        read_only=True, allow_null=True, source="option.requirement_id"
    )
    requirement_name = serializers.SerializerMethodField()
    room = serializers.SerializerMethodField()
    room_name = serializers.SerializerMethodField()
    converted_unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True, allow_null=True
    )
    last_seen_on = serializers.DateField(read_only=True, allow_null=True)
    cover_asset_id = serializers.UUIDField(read_only=True, allow_null=True)

    def get_requirement_name(self, row: dict[str, Any]) -> str | None:
        item = row["option"].requirement
        return item.name if item else None

    def get_room(self, row: dict[str, Any]) -> uuid.UUID | None:
        item = row["option"].requirement
        return item.room_id if item else None

    def get_room_name(self, row: dict[str, Any]) -> str | None:
        item = row["option"].requirement
        return item.room.name if item and item.room else None

"""Visits serializers: explicit fields, project-scoped FKs (ADR 0020)."""

from typing import Any

from rest_framework import serializers

from apps.products.models import ProductOption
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

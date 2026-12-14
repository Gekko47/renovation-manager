"""Suppliers serializers: explicit fields, http(s)-only website (ADR 0018)."""

from typing import Any
from urllib.parse import urlparse

from rest_framework import serializers

from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.suppliers.models import Supplier, SupplierBranch


def _validate_http_url(value: str) -> str:
    if not value:
        return value
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise serializers.ValidationError("Enter a valid http(s) URL.")
    return value


class SupplierSerializer(serializers.ModelSerializer[Any]):
    website = serializers.URLField(required=False, allow_blank=True, max_length=500, default="")

    class Meta:
        model = Supplier
        fields = [
            "id",
            "project",
            "name",
            "supplier_type",
            "website",
            "phone",
            "email",
            "internal_notes",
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

    def validate_website(self, value: str) -> str:
        return _validate_http_url(value.strip() if value else value)


class SupplierBranchSerializer(serializers.ModelSerializer[Any]):
    # Supplier comes from the nested URL (read-only here); the scoped field
    # keeps the FK project-scoped if it is ever made writable.
    supplier = ProjectScopedPrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = SupplierBranch
        fields = [
            "id",
            "project",
            "supplier",
            "name",
            "address",
            "phone",
            "email",
            "internal_notes",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "supplier",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]

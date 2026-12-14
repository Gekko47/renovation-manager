"""Comments serializers: explicit fields, project-scoped FKs (ADR 0021 M8)."""

from typing import Any

from rest_framework import serializers

from apps.comments.models import Comment, CommentVisibility
from apps.products.models import ProductOption
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.requirements.models import Requirement


class CommentSerializer(serializers.ModelSerializer[Any]):
    requirement = ProjectScopedPrimaryKeyRelatedField(
        queryset=Requirement.objects.all(), required=False, allow_null=True, default=None
    )
    option = ProjectScopedPrimaryKeyRelatedField(
        queryset=ProductOption.objects.all(), required=False, allow_null=True, default=None
    )
    author: Any = serializers.PrimaryKeyRelatedField(read_only=True)
    body = serializers.CharField(max_length=4000)
    visibility = serializers.ChoiceField(
        choices=CommentVisibility.choices, default=CommentVisibility.INTERNAL
    )

    class Meta:
        model = Comment
        fields = [
            "id",
            "project",
            "requirement",
            "option",
            "author",
            "body",
            "visibility",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project", "author", "created_at", "updated_at"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        has_requirement = attrs.get("requirement") is not None
        has_option = attrs.get("option") is not None
        if has_requirement == has_option:
            raise serializers.ValidationError(
                {"requirement": ["Exactly one of requirement or option must be set."]}
            )
        return attrs

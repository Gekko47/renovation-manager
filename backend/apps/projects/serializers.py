"""Projects serializers: explicit fields, redaction for external members (5.2/5.3)."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.projects import capabilities as caps_module
from apps.projects.models import Invitation, Membership, Project, Role
from apps.projects.visibility import FLAG_FIELDS, INTERNAL_ONLY_FIELDS, PRICE_FIELDS


def _own_membership(context: dict[str, Any], project_id: Any) -> Any:
    """The caller's membership of `project_id`: detail member, else the list map."""
    member = context.get("member")
    if member is not None and getattr(member, "project_id", None) == project_id:
        return member
    return (context.get("membership_map") or {}).get(project_id)


class RedactingMixin:
    """Pop internal-only / price fields for external members lacking rights."""

    context: dict[str, Any]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)  # type: ignore[misc]
        member = _own_membership(self.context, getattr(instance, "id", None))
        if member is None:
            # Safe default (list path): never assume internal when unresolved.
            data.pop("default_tax_rate", None)
            data.pop("created_by", None)
            return data
        if getattr(member, "is_external", False):
            member_caps = set(caps_module.capabilities_for(member))
            for field in INTERNAL_ONLY_FIELDS:
                data.pop(field, None)
            data.pop("created_by", None)
            if "prices.view" not in member_caps:
                # price_basis is classified but is shareable project metadata (5.2).
                for field in PRICE_FIELDS - FLAG_FIELDS - {"price_basis"}:
                    data.pop(field, None)
        return data


class MyMembershipSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True)
    role = serializers.CharField(read_only=True)
    can_approve = serializers.BooleanField(read_only=True)
    can_view_prices = serializers.BooleanField(read_only=True)
    can_view_budget = serializers.BooleanField(read_only=True)
    can_view_orders = serializers.BooleanField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)
    capabilities = serializers.SerializerMethodField()

    def get_capabilities(self, obj: Any) -> list[str]:
        return caps_module.capabilities_for(obj)


class ProjectSerializer(RedactingMixin, serializers.ModelSerializer[Any]):
    # Display only (role badge); access is decided by capabilities, never by this.
    my_role = serializers.SerializerMethodField()

    @extend_schema_field(serializers.ChoiceField(choices=Role.choices, allow_null=True))
    def get_my_role(self, obj: Any) -> str | None:
        member = _own_membership(self.context, obj.id)
        return None if member is None else str(member.role)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "address",
            "currency",
            "price_basis",
            "default_tax_rate",
            "timezone",
            "status",
            "my_role",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "status", "created_by", "created_at", "updated_at"]


class ProjectDetailSerializer(ProjectSerializer):
    my_membership = serializers.SerializerMethodField()

    class Meta(ProjectSerializer.Meta):
        fields = [*ProjectSerializer.Meta.fields, "my_membership"]

    @extend_schema_field(MyMembershipSerializer)
    def get_my_membership(self, obj: Any) -> dict[str, Any] | None:
        member = self.context.get("member")
        if member is None or member.project_id != obj.id:
            return None
        return MyMembershipSerializer(member).data


class MembershipSerializer(serializers.ModelSerializer[Any]):
    user_email = serializers.EmailField(source="user.email", read_only=True)
    display_name = serializers.CharField(source="user.display_name", read_only=True)

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)
        # ADR 0025: external members never see members' identity fields.
        # Fail closed: an unresolved or mismatched member context is treated
        # as external, so no caller can accidentally expose identities.
        member = self.context.get("member")
        resolved = member is not None and getattr(member, "project_id", None) == getattr(
            instance, "project_id", None
        )
        if not resolved or getattr(member, "is_external", False):
            for field in ("user", "user_email", "display_name", "require_mfa"):
                data.pop(field, None)
        return data

    class Meta:
        model = Membership
        fields = [
            "id",
            "project",
            "user",
            "user_email",
            "display_name",
            "role",
            "can_approve",
            "can_view_prices",
            "can_view_budget",
            "can_view_orders",
            "require_mfa",
            "expires_at",
            "revoked_at",
            "created_at",
        ]
        read_only_fields = ["id", "project", "user", "revoked_at", "created_at"]


class InvitationSerializer(serializers.ModelSerializer[Any]):
    class Meta:
        model = Invitation
        fields = [
            "id",
            "project",
            "email",
            "role",
            "can_approve",
            "can_view_prices",
            "can_view_budget",
            "can_view_orders",
            "require_mfa",
            "membership_expires_at",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "invited_by",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "expires_at",
            "accepted_at",
            "revoked_at",
            "invited_by",
            "created_at",
        ]


class InvitationCreateSerializer(InvitationSerializer):
    invitation_token = serializers.SerializerMethodField()

    class Meta(InvitationSerializer.Meta):
        fields = [*InvitationSerializer.Meta.fields, "invitation_token"]

    def get_invitation_token(self, obj: Any) -> str | None:
        token = self.context.get("invitation_token")
        invitation_id = self.context.get("invitation_token_id")
        if token and invitation_id and str(obj.id) == str(invitation_id):
            return str(token)
        return None


class InvitationPreviewSerializer(serializers.Serializer[Any]):
    project_name = serializers.CharField(read_only=True)
    role = serializers.CharField(read_only=True)
    require_mfa = serializers.BooleanField(read_only=True)
    masked_email = serializers.CharField(read_only=True)
    expires_at = serializers.DateTimeField(read_only=True)


class AcceptInvitationSerializer(serializers.Serializer[Any]):
    display_name = serializers.CharField(required=False, allow_blank=True, default="")
    password = serializers.CharField(
        required=False, allow_blank=True, write_only=True, trim_whitespace=False, default=""
    )

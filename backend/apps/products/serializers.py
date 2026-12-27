"""Products serializers: explicit fields, external redaction (5.2, ADR 0019)."""

from decimal import Decimal
from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.media.models import AssetStatus
from apps.products import selectors, services, workflow
from apps.products.models import (
    Availability,
    DimensionUnit,
    Offer,
    OfferPrice,
    OptionStatus,
    PriceSource,
    ProductOption,
)
from apps.projects.models import PriceBasis
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.requirements.models import CategoryKind, Requirement, RequirementStatus, Unit
from apps.requirements.workflow import STATUS_GROUPS
from apps.suppliers.models import Supplier, SupplierBranch


class _ExternalRedactionMixin:
    context: dict[str, Any]

    def _is_external(self) -> bool:
        member = self.context.get("member")
        if member is None:
            return True
        return bool(getattr(member, "is_external", False))

    def _has_prices_view(self) -> bool:
        member = self.context.get("member")
        if member is None:
            return False
        from apps.projects.capabilities import capabilities_for

        return "prices.view" in capabilities_for(member)


class ProductOptionSerializer(_ExternalRedactionMixin, serializers.ModelSerializer[Any]):
    requirement = ProjectScopedPrimaryKeyRelatedField(
        queryset=Requirement.objects.all(), required=False, allow_null=True
    )
    preferred_offer = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)
    # Left out when adding: the name of the item and a number (ADR 0071).
    name = serializers.CharField(max_length=200, required=False)
    allowed_transitions = serializers.SerializerMethodField()
    specifications = serializers.JSONField(required=False, default=list)

    class Meta:
        model = ProductOption
        fields = [
            "id",
            "project",
            "requirement",
            "is_draft",
            "name",
            "description",
            "manufacturer",
            "model_number",
            "sku",
            "barcode",
            "range_name",
            "variant",
            "style",
            "colour",
            "colour_code",
            "finish",
            "material",
            "width",
            "height",
            "depth",
            "dimension_unit",
            "specifications",
            "warranty_info",
            "certifications",
            "product_url",
            "installation_notes",
            "technical_notes",
            "internal_notes",
            "status",
            "rejection_reason",
            "preferred_offer",
            "archived_at",
            "archived_by",
            "allowed_transitions",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "status",
            "rejection_reason",
            "preferred_offer",
            "archived_at",
            "archived_by",
            "allowed_transitions",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(serializers.ListField(child=serializers.CharField()))
    def get_allowed_transitions(self, obj: Any) -> list[str]:
        if not isinstance(obj, ProductOption):
            return []
        return workflow.allowed_manual_targets(obj)

    def validate_barcode(self, value: str) -> str:
        return services.validate_barcode(value)

    def validate_product_url(self, value: str) -> str:
        return services.validate_product_url(value)

    def validate_specifications(self, value: Any) -> Any:
        return services.validate_specifications(value)

    def validate_dimension_unit(self, value: str) -> str:
        return services.validate_dimension_unit(value)

    def validate_width(self, value: Any) -> Any:
        return services.validate_dimension(value, "width")

    def validate_height(self, value: Any) -> Any:
        return services.validate_dimension(value, "height")

    def validate_depth(self, value: Any) -> Any:
        return services.validate_dimension(value, "depth")

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)
        if self._is_external():
            data.pop("internal_notes", None)
        return data


class OptionStatusTransitionSerializer(serializers.Serializer[Any]):
    to = serializers.ChoiceField(choices=OptionStatus.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)


class CompleteOptionSerializer(serializers.Serializer[Any]):
    """Requirement-only completion payload (ADR 0026 BLOCKER-1)."""

    requirement = ProjectScopedPrimaryKeyRelatedField(queryset=Requirement.objects.all())


class PreferredOfferSerializer(serializers.Serializer[Any]):
    offer = ProjectScopedPrimaryKeyRelatedField(queryset=Offer.objects.all())


class SupplierSummarySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    website = serializers.CharField(read_only=True)
    phone = serializers.CharField(read_only=True)
    email = serializers.CharField(read_only=True)


class BranchSummarySerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    address = serializers.CharField(read_only=True)


class OfferSerializer(_ExternalRedactionMixin, serializers.ModelSerializer[Any]):
    supplier = ProjectScopedPrimaryKeyRelatedField(queryset=Supplier.objects.all())
    branch = ProjectScopedPrimaryKeyRelatedField(
        queryset=SupplierBranch.objects.all(), required=False, allow_null=True
    )
    option = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    supplier_summary = serializers.SerializerMethodField()
    branch_summary = serializers.SerializerMethodField()

    class Meta:
        model = Offer
        fields = [
            "id",
            "project",
            "option",
            "supplier",
            "branch",
            "supplier_sku",
            "availability",
            "lead_time_days",
            "internal_notes",
            "supplier_summary",
            "branch_summary",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "project",
            "option",
            "supplier_summary",
            "branch_summary",
            "archived_at",
            "archived_by",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(SupplierSummarySerializer(allow_null=True))
    def get_supplier_summary(self, obj: Any) -> dict[str, Any] | None:
        supplier = getattr(obj, "supplier", None)
        if supplier is None:
            return None
        return {
            "id": supplier.id,
            "name": supplier.name,
            "website": supplier.website,
            "phone": supplier.phone,
            "email": supplier.email,
        }

    @extend_schema_field(BranchSummarySerializer(allow_null=True))
    def get_branch_summary(self, obj: Any) -> dict[str, Any] | None:
        branch = getattr(obj, "branch", None)
        if branch is None:
            return None
        return {"id": branch.id, "name": branch.name, "address": branch.address}

    def validate_availability(self, value: str) -> str:
        return services.validate_availability(value)

    def validate_lead_time_days(self, value: Any) -> Any:
        return services.validate_lead_time(value)

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)
        if self._is_external():
            data.pop("internal_notes", None)
        return data


class OfferPriceSerializer(serializers.ModelSerializer[Any]):
    offer = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=4)
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True, default=None
    )

    class Meta:
        model = OfferPrice
        fields = [
            "id",
            "project",
            "offer",
            "amount",
            "currency",
            "tax_basis",
            "tax_rate",
            "captured_on",
            "valid_until",
            "source",
            "source_reference",
            "created_by",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "project", "offer", "created_by", "created_at", "updated_at"]

    def validate_currency(self, value: str) -> str:
        return services.validate_currency(value)

    def validate_amount(self, value: Decimal) -> Decimal:
        return services.validate_amount(value)

    def validate_tax_rate(self, value: Any) -> Any:
        return services.validate_tax_rate(value)

    def validate_tax_basis(self, value: str) -> str:
        return services.validate_tax_basis(value)

    def validate_source(self, value: str) -> str:
        return services.validate_source(value)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        captured = attrs.get("captured_on")
        valid_until = attrs.get("valid_until")
        if captured is not None and valid_until is not None and valid_until < captured:
            raise serializers.ValidationError({"valid_until": ["Must be on or after captured_on."]})
        source_reference = attrs.get("source_reference") or ""
        if len(str(source_reference).strip()) > 200:
            raise serializers.ValidationError(
                {"source_reference": ["Ensure this field has no more than 200 characters."]}
            )
        return attrs


# --- Comparison (ADR 0019 B5) ---


class ComparisonPriceSerializer(serializers.Serializer[Any]):
    amount = serializers.DecimalField(max_digits=12, decimal_places=4, read_only=True)
    currency = serializers.CharField(read_only=True)
    tax_basis = serializers.ChoiceField(choices=PriceBasis.choices, read_only=True)
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    captured_on = serializers.DateField(read_only=True)
    valid_until = serializers.DateField(read_only=True, allow_null=True)
    source = serializers.ChoiceField(choices=PriceSource.choices, read_only=True)  # type: ignore[assignment]


class ComparisonOptionSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True, source="option.id")
    name = serializers.CharField(read_only=True, source="option.name")
    manufacturer = serializers.CharField(read_only=True, source="option.manufacturer")
    model_number = serializers.CharField(read_only=True, source="option.model_number")
    sku = serializers.CharField(read_only=True, source="option.sku")
    barcode = serializers.CharField(read_only=True, source="option.barcode")
    status = serializers.ChoiceField(
        choices=OptionStatus.choices, read_only=True, source="option.status"
    )
    product_url = serializers.CharField(read_only=True, source="option.product_url")
    specifications = serializers.JSONField(read_only=True, source="option.specifications")
    width = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True, source="option.width", allow_null=True
    )
    height = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True, source="option.height", allow_null=True
    )
    depth = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True, source="option.depth", allow_null=True
    )
    dimension_unit = serializers.ChoiceField(
        choices=DimensionUnit.choices, read_only=True, source="option.dimension_unit"
    )
    cover_asset_id = serializers.UUIDField(read_only=True, allow_null=True)
    preferred_offer_id = serializers.UUIDField(read_only=True, allow_null=True)
    supplier = SupplierSummarySerializer(read_only=True, allow_null=True)
    branch = BranchSummarySerializer(read_only=True, allow_null=True)
    price = ComparisonPriceSerializer(read_only=True, allow_null=True)
    converted_unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True, allow_null=True
    )
    line_total = serializers.DecimalField(
        max_digits=14, decimal_places=2, read_only=True, allow_null=True
    )
    unpriced = serializers.BooleanField(read_only=True)


class StoreOfferSerializer(serializers.Serializer[Any]):
    offer_id = serializers.UUIDField(read_only=True)
    option_id = serializers.UUIDField(read_only=True)
    option_name = serializers.CharField(read_only=True)
    option_status = serializers.ChoiceField(choices=OptionStatus.choices, read_only=True)
    is_preferred = serializers.BooleanField(read_only=True)
    availability = serializers.ChoiceField(choices=Availability.choices, read_only=True)
    lead_time_days = serializers.IntegerField(read_only=True, allow_null=True)
    converted_unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True, allow_null=True
    )
    captured_on = serializers.DateField(read_only=True, allow_null=True)
    unpriced = serializers.BooleanField(read_only=True)


class StoreOffersSerializer(serializers.Serializer[Any]):
    supplier = SupplierSummarySerializer(read_only=True)
    branch = BranchSummarySerializer(read_only=True, allow_null=True)
    offers = StoreOfferSerializer(many=True, read_only=True)


class ComparisonSerializer(serializers.Serializer[Any]):
    requirement_id = serializers.UUIDField(read_only=True, source="requirement.id")
    requirement_name = serializers.CharField(read_only=True, source="requirement.name")
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True, source="requirement.quantity"
    )
    unit = serializers.CharField(read_only=True, source="requirement.unit")
    project_currency = serializers.CharField(read_only=True)
    price_basis = serializers.ChoiceField(choices=PriceBasis.choices, read_only=True)
    foreign_currency_prices = serializers.IntegerField(read_only=True)
    options = ComparisonOptionSerializer(many=True, read_only=True)
    where_to_buy = StoreOffersSerializer(many=True, read_only=True)


class RoomItemProductSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True)
    name = serializers.CharField(read_only=True)
    supplier_id = serializers.UUIDField(read_only=True, allow_null=True)
    supplier_name = serializers.CharField(read_only=True, allow_null=True)
    converted_unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, read_only=True, allow_null=True
    )
    unpriced = serializers.BooleanField(read_only=True)


class RoomItemSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(read_only=True, source="requirement.id")
    name = serializers.CharField(read_only=True, source="requirement.name")
    room = serializers.UUIDField(read_only=True, allow_null=True, source="requirement.room_id")
    room_name = serializers.CharField(
        read_only=True, allow_null=True, source="requirement.room.name", default=None
    )
    category = serializers.UUIDField(read_only=True, source="requirement.category_id")
    category_name = serializers.CharField(read_only=True, source="requirement.category.name")
    category_kind = serializers.ChoiceField(
        choices=CategoryKind.choices, read_only=True, source="requirement.category.kind"
    )
    quantity = serializers.DecimalField(
        max_digits=12, decimal_places=3, read_only=True, source="requirement.quantity"
    )
    unit = serializers.ChoiceField(choices=Unit.choices, read_only=True, source="requirement.unit")
    status = serializers.ChoiceField(
        choices=RequirementStatus.choices, read_only=True, source="requirement.status"
    )
    group = serializers.ChoiceField(choices=[*STATUS_GROUPS, "other"], read_only=True)
    alternatives = serializers.IntegerField(read_only=True)
    chosen = RoomItemProductSerializer(many=True, read_only=True)
    cover_asset_id = serializers.UUIDField(read_only=True, allow_null=True)


class PhotoPlaceSerializer(serializers.Serializer[Any]):
    link = serializers.UUIDField(read_only=True)
    room = serializers.UUIDField(read_only=True, allow_null=True)
    room_name = serializers.CharField(read_only=True)
    item = serializers.UUIDField(read_only=True, allow_null=True)
    item_name = serializers.CharField(read_only=True)
    category_kind = serializers.ChoiceField(
        choices=CategoryKind.choices, read_only=True, allow_null=True
    )
    option = serializers.UUIDField(read_only=True, allow_null=True)
    option_name = serializers.CharField(read_only=True)


class PhotoSerializer(serializers.Serializer[Any]):
    asset = serializers.UUIDField(read_only=True)
    label = serializers.CharField(read_only=True)  # type: ignore[assignment]
    status = serializers.ChoiceField(choices=AssetStatus.choices, read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    state = serializers.ChoiceField(choices=selectors.PHOTO_STATES, read_only=True)
    # Chosen while adding, with the type left for later.
    taken_for = serializers.UUIDField(read_only=True, allow_null=True)
    # A product that was saved without an item.
    draft = serializers.UUIDField(read_only=True, allow_null=True)
    draft_name = serializers.CharField(read_only=True)
    places = PhotoPlaceSerializer(many=True, read_only=True)


class RoomPhotoCountSerializer(serializers.Serializer[Any]):
    room = serializers.UUIDField(read_only=True, allow_null=True)
    placed = serializers.IntegerField(read_only=True)
    unplaced = serializers.IntegerField(read_only=True)


class PhotoSummarySerializer(serializers.Serializer[Any]):
    unplaced = serializers.IntegerField(read_only=True)
    several_rooms = serializers.IntegerField(read_only=True)
    rooms = RoomPhotoCountSerializer(many=True, read_only=True)


# Re-exported for schema generation convenience.
__all__ = [
    "Availability",
    "ComparisonOptionSerializer",
    "ComparisonPriceSerializer",
    "ComparisonSerializer",
    "OfferPriceSerializer",
    "OfferSerializer",
    "OptionStatusTransitionSerializer",
    "PreferredOfferSerializer",
    "ProductOptionSerializer",
]

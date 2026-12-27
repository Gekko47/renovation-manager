"""Purchasing serializers: explicit fields, project-scoped FKs, redaction."""

from decimal import Decimal
from typing import Any

from rest_framework import serializers

from apps.core.money import order_totals
from apps.decisions.models import Decision
from apps.products.models import Offer
from apps.projects import capabilities as caps_module
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.projects.visibility import INTERNAL_ONLY_FIELDS, PRICE_FIELDS
from apps.purchasing.models import Delivery, DeliveryLine, PurchaseOrder, PurchaseOrderLine
from apps.suppliers.models import Supplier


class PurchasingRedactingMixin:
    context: dict[str, Any]

    def to_representation(self, instance: Any) -> dict[str, Any]:
        data: dict[str, Any] = super().to_representation(instance)  # type: ignore[misc]
        member = self.context.get("member")
        if member is not None and getattr(member, "is_external", False):
            for field in INTERNAL_ONLY_FIELDS:
                data.pop(field, None)
            # Stores are internal records; external members only get the order.
            data.pop("supplier_name", None)
            if "prices.view" not in set(caps_module.capabilities_for(member)):
                for field in PRICE_FIELDS:
                    data.pop(field, None)
                # Nested lines/deliveries carry their own price fields.
                for key in ("lines", "deliveries"):
                    nested = data.get(key)
                    if isinstance(nested, list):
                        for item in nested:
                            if isinstance(item, dict):
                                for field in PRICE_FIELDS:
                                    item.pop(field, None)
                                for sub in item.get("lines") or []:
                                    if isinstance(sub, dict):
                                        for field in PRICE_FIELDS:
                                            sub.pop(field, None)
        return data


def _totals_for(order: PurchaseOrder) -> dict[str, Any]:
    project = order.project
    lines = list(order.lines.all())
    return order_totals(
        lines,
        project_currency=str(project.currency),
        project_basis=str(project.price_basis),
        delivery_charge=Decimal(order.delivery_charge or 0),
        actual_total=order.actual_total,
        default_tax_rate=Decimal(project.default_tax_rate),
    )


class PurchaseOrderLineSerializer(PurchasingRedactingMixin, serializers.ModelSerializer[Any]):
    decision = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    requirement = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    offer = ProjectScopedPrimaryKeyRelatedField(read_only=True, allow_null=True)
    order = ProjectScopedPrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = PurchaseOrderLine
        fields = [
            "id",
            "project",
            "order",
            "decision",
            "requirement",
            "offer",
            "description",
            "quantity",
            "unit",
            "unit_price",
            "currency",
            "tax_basis",
            "tax_rate",
            "product_snapshot",
            "position",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DeliveryLineSerializer(PurchasingRedactingMixin, serializers.ModelSerializer[Any]):
    order_line = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    delivery = ProjectScopedPrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = DeliveryLine
        fields = [
            "id",
            "project",
            "delivery",
            "order_line",
            "quantity_expected",
            "quantity_received",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DeliverySerializer(PurchasingRedactingMixin, serializers.ModelSerializer[Any]):
    order = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    order_reference = serializers.CharField(source="order.reference", read_only=True)
    lines = DeliveryLineSerializer(many=True, read_only=True)

    class Meta:
        model = Delivery
        fields = [
            "id",
            "project",
            "order",
            "order_reference",
            "expected_on",
            "received_on",
            "status",
            "notes",
            "lines",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class PurchaseOrderSerializer(PurchasingRedactingMixin, serializers.ModelSerializer[Any]):
    supplier = ProjectScopedPrimaryKeyRelatedField(read_only=True)
    supplier_name = serializers.CharField(source="supplier.name", read_only=True)
    created_by: Any = serializers.PrimaryKeyRelatedField(read_only=True)
    lines = PurchaseOrderLineSerializer(many=True, read_only=True)
    deliveries = DeliverySerializer(many=True, read_only=True)
    subtotal = serializers.SerializerMethodField()
    computed_total = serializers.SerializerMethodField()
    effective_total = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()
    foreign_currency_prices = serializers.SerializerMethodField()

    class Meta:
        model = PurchaseOrder
        fields = [
            "id",
            "project",
            "supplier",
            "supplier_name",
            "reference",
            "status",
            "ordered_on",
            "expected_on",
            "delivery_charge",
            "actual_total",
            "internal_notes",
            "created_by",
            "subtotal",
            "computed_total",
            "effective_total",
            "total",
            "foreign_currency_prices",
            "lines",
            "deliveries",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def _totals(self, obj: PurchaseOrder) -> dict[str, Any]:
        # Cache per serializer instance (keyed by order identity) so the
        # five SerializerMethodFields share one _totals_for() computation.
        cache: dict[int, dict[str, Any]] = self.__dict__.setdefault("_totals_cache", {})
        key = id(obj)
        if key not in cache:
            cache[key] = _totals_for(obj)
        return cache[key]

    def get_subtotal(self, obj: PurchaseOrder) -> str:
        return str(self._totals(obj)["subtotal"])

    def get_computed_total(self, obj: PurchaseOrder) -> str:
        return str(self._totals(obj)["computed_total"])

    def get_effective_total(self, obj: PurchaseOrder) -> str:
        return str(self._totals(obj)["effective_total"])

    def get_total(self, obj: PurchaseOrder) -> str:
        return str(self._totals(obj)["total"])

    def get_foreign_currency_prices(self, obj: PurchaseOrder) -> int:
        return int(self._totals(obj)["foreign_currency_prices"])


class LineInputSerializer(serializers.Serializer[Any]):
    decision = ProjectScopedPrimaryKeyRelatedField(queryset=Decision.objects.all())
    offer = ProjectScopedPrimaryKeyRelatedField(
        queryset=Offer.objects.all(), required=False, allow_null=True
    )
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, required=False, allow_null=True
    )
    tax_basis = serializers.ChoiceField(
        choices=["inclusive", "exclusive"], required=False, allow_null=True
    )
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    description = serializers.CharField(required=False, allow_blank=True, default="")
    unit = serializers.CharField(required=False, default="each")

    def validate_quantity(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Quantity must be greater than zero.")
        return value


class LinePatchSerializer(serializers.Serializer[Any]):
    offer = ProjectScopedPrimaryKeyRelatedField(
        queryset=Offer.objects.all(), required=False, allow_null=True
    )
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, required=False)
    unit_price = serializers.DecimalField(
        max_digits=12, decimal_places=4, required=False, allow_null=True
    )
    tax_basis = serializers.ChoiceField(
        choices=["inclusive", "exclusive"], required=False, allow_null=True
    )
    tax_rate = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, allow_null=True
    )
    description = serializers.CharField(required=False, allow_blank=True)
    unit = serializers.CharField(required=False)
    position = serializers.IntegerField(required=False)


class PurchaseOrderCreateSerializer(serializers.Serializer[Any]):
    supplier = ProjectScopedPrimaryKeyRelatedField(queryset=Supplier.objects.all())
    expected_on = serializers.DateField(required=False, allow_null=True)
    delivery_charge = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, default=Decimal("0")
    )
    internal_notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = LineInputSerializer(many=True, required=False)


class PurchaseOrderPatchSerializer(serializers.Serializer[Any]):
    delivery_charge = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    actual_total = serializers.DecimalField(
        max_digits=14, decimal_places=2, required=False, allow_null=True
    )
    expected_on = serializers.DateField(required=False, allow_null=True)
    internal_notes = serializers.CharField(required=False, allow_blank=True)


class DeliveryLineInputSerializer(serializers.Serializer[Any]):
    order_line = ProjectScopedPrimaryKeyRelatedField(queryset=PurchaseOrderLine.objects.all())
    quantity_expected = serializers.DecimalField(max_digits=12, decimal_places=3)

    def validate_quantity_expected(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Quantity expected must be greater than zero.")
        return value


class DeliveryCreateSerializer(serializers.Serializer[Any]):
    order = ProjectScopedPrimaryKeyRelatedField(queryset=PurchaseOrder.objects.all())
    expected_on = serializers.DateField()
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = DeliveryLineInputSerializer(many=True)


class ReceiveLineInputSerializer(serializers.Serializer[Any]):
    delivery_line = ProjectScopedPrimaryKeyRelatedField(queryset=DeliveryLine.objects.all())
    quantity_received = serializers.DecimalField(max_digits=12, decimal_places=3)


class ReceiveSerializer(serializers.Serializer[Any]):
    received_on = serializers.DateField(required=False, allow_null=True)
    # ListSerializer accepts min_length at runtime; DRF stubs type it as
    # BaseSerializer, hence the targeted ignore.
    lines = ReceiveLineInputSerializer(many=True, min_length=1)  # type: ignore[call-arg]


class ApprovedItemSerializer(PurchasingRedactingMixin, serializers.Serializer[Any]):
    decision = serializers.UUIDField()
    requirement = serializers.UUIDField()
    requirement_name = serializers.CharField()
    option = serializers.UUIDField()
    option_name = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    remaining_quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit = serializers.CharField()
    offer = serializers.UUIDField(allow_null=True)
    supplier = serializers.UUIDField(allow_null=True)
    supplier_name = serializers.CharField(allow_null=True)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=4, allow_null=True)
    currency = serializers.CharField(allow_null=True)
    tax_basis = serializers.CharField(allow_null=True)
    tax_rate = serializers.DecimalField(max_digits=5, decimal_places=2, allow_null=True)
    unpriced = serializers.BooleanField()

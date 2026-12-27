from typing import Any

from drf_spectacular.utils import extend_schema_serializer
from rest_framework import serializers

from apps.products.models import DimensionUnit, ProductOption
from apps.projects.scoping import ProjectScopedPrimaryKeyRelatedField
from apps.requirements.models import Category, CategoryKind, Requirement, Room
from apps.sorting.models import SortPhoto
from apps.suppliers.models import Supplier

MAX_PLACEMENTS = 50


class SortPhotoSerializer(serializers.ModelSerializer[Any]):
    asset = serializers.UUIDField()
    supplier = ProjectScopedPrimaryKeyRelatedField(
        queryset=Supplier.objects.all(), required=False, allow_null=True
    )
    requirement = ProjectScopedPrimaryKeyRelatedField(
        queryset=Requirement.objects.all(), required=False, allow_null=True
    )
    room = ProjectScopedPrimaryKeyRelatedField(
        queryset=Room.objects.all(), required=False, allow_null=True
    )
    taken_at = serializers.DateTimeField(required=False)

    class Meta:
        model = SortPhoto
        fields = ["id", "asset", "room", "supplier", "requirement", "taken_at", "status"]
        read_only_fields = ["id", "status"]

    def to_representation(self, instance: SortPhoto) -> dict[str, Any]:
        return {
            "id": str(instance.id),
            "asset": str(instance.asset_id),
            "room": str(instance.room_id) if instance.room_id else None,
            "supplier": str(instance.supplier_id) if instance.supplier_id else None,
            "requirement": str(instance.requirement_id) if instance.requirement_id else None,
            "taken_at": instance.taken_at.isoformat(),
            "status": instance.status,
        }


class SortPlaceSerializer(serializers.Serializer[Any]):
    requirement = serializers.UUIDField()
    item_name = serializers.CharField()
    room_name = serializers.CharField(allow_blank=True)
    # Empty for a new alternative.
    option = serializers.UUIDField(allow_null=True)
    option_name = serializers.CharField(allow_blank=True)
    reason = serializers.CharField()


class SortGroupPhotoSerializer(serializers.Serializer[Any]):
    photo = serializers.UUIDField()
    index = serializers.IntegerField()
    asset = serializers.UUIDField()
    products_on_photo = serializers.IntegerField()


class SortGroupSerializer(serializers.Serializer[Any]):
    id = serializers.CharField()
    photos = SortGroupPhotoSerializer(many=True)
    # Why a person has to look first; empty when everything fits together.
    question = serializers.ChoiceField(
        choices=["several_products", "same_product", "place", "name"], allow_blank=True
    )
    # Form field to value, as for a single photo.
    values = serializers.DictField(child=serializers.CharField())
    names = serializers.ListField(child=serializers.CharField())
    prices = serializers.ListField(child=serializers.CharField())
    kind = serializers.CharField(allow_blank=True)
    # What a new item for this product would be; empty when the label does not say.
    category_kind = serializers.ChoiceField(choices=CategoryKind.choices, allow_blank=True)
    # Chosen while adding; places are then only in this room.
    room = serializers.UUIDField(allow_null=True)
    supplier = serializers.UUIDField(allow_null=True)
    places = SortPlaceSerializer(many=True)


@extend_schema_serializer(many=False)  # one arrangement, not a page of rows
class SortListSerializer(serializers.Serializer[Any]):
    waiting = serializers.IntegerField()
    groups = SortGroupSerializer(many=True)


class PlacedPhotoSerializer(serializers.Serializer[Any]):
    photo = serializers.UUIDField()
    index = serializers.IntegerField(min_value=0)


class PlacementSerializer(serializers.Serializer[Any]):
    """An existing alternative, a new one of an item, or a new one of a new item."""

    photos = PlacedPhotoSerializer(many=True, allow_empty=False, max_length=MAX_PLACEMENTS)  # type: ignore[call-arg]
    option = ProjectScopedPrimaryKeyRelatedField(
        queryset=ProductOption.objects.all(), required=False, allow_null=True
    )
    requirement = ProjectScopedPrimaryKeyRelatedField(
        queryset=Requirement.objects.all(), required=False, allow_null=True
    )
    # Together: a new item of this type in this room.
    room = ProjectScopedPrimaryKeyRelatedField(
        queryset=Room.objects.all(), required=False, allow_null=True
    )
    category = ProjectScopedPrimaryKeyRelatedField(
        queryset=Category.objects.all(), required=False, allow_null=True
    )
    supplier = ProjectScopedPrimaryKeyRelatedField(
        queryset=Supplier.objects.all(), required=False, allow_null=True
    )
    name = serializers.CharField(required=False, allow_blank=True, max_length=200)
    sku = serializers.CharField(required=False, allow_blank=True, max_length=200)
    model_number = serializers.CharField(required=False, allow_blank=True, max_length=200)
    barcode = serializers.CharField(required=False, allow_blank=True, max_length=64)
    width = serializers.DecimalField(
        required=False, allow_null=True, min_value=0, max_digits=12, decimal_places=3
    )
    height = serializers.DecimalField(
        required=False, allow_null=True, min_value=0, max_digits=12, decimal_places=3
    )
    depth = serializers.DecimalField(
        required=False, allow_null=True, min_value=0, max_digits=12, decimal_places=3
    )
    dimension_unit = serializers.ChoiceField(choices=DimensionUnit.choices, required=False)
    amount = serializers.DecimalField(
        required=False, allow_null=True, min_value=0, max_digits=12, decimal_places=4
    )
    currency = serializers.RegexField(r"^[A-Za-z]{3}$", required=False)


class SortPlaceRequestSerializer(serializers.Serializer[Any]):
    placements = PlacementSerializer(many=True, allow_empty=False, max_length=MAX_PLACEMENTS)  # type: ignore[call-arg]


class SortPlacedSerializer(serializers.Serializer[Any]):
    options = serializers.ListField(child=serializers.UUIDField())


class SortDismissSerializer(serializers.Serializer[Any]):
    photos = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=MAX_PLACEMENTS
    )

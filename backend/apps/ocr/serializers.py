from typing import Any

from rest_framework import serializers

from apps.ocr.models import OcrResult, OcrTarget


class OcrSuggestionSerializer(serializers.Serializer[Any]):
    kind = serializers.ChoiceField(
        choices=[
            "name",
            "price",
            "model_number",
            "sku",
            "barcode",
            "size",
            "phone",
            "email",
            "website",
        ]
    )
    # Form field to value, for example {"amount": "24.95", "currency": "EUR"}.
    values = serializers.DictField(child=serializers.CharField())
    source_text = serializers.CharField()
    confidence = serializers.IntegerField()


class OcrJobSerializer(serializers.ModelSerializer[Any]):
    asset = serializers.UUIDField(source="asset_id", read_only=True)
    suggestions = OcrSuggestionSerializer(many=True, read_only=True)

    class Meta:
        model = OcrResult
        fields = ["id", "asset", "target", "status", "suggestions", "error_code", "created_at"]
        read_only_fields = fields


class OcrJobCreateSerializer(serializers.Serializer[Any]):
    asset = serializers.UUIDField()
    target = serializers.ChoiceField(choices=OcrTarget.choices)

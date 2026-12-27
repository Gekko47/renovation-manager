"""OCR read queries (S49): internal members only."""

from typing import Any

from django.db.models import QuerySet

from apps.ocr.models import OcrResult


def visible_to(member: Any) -> QuerySet[OcrResult]:
    if getattr(member, "is_external", True):
        return OcrResult.objects.none()
    return OcrResult.objects.filter(project_id=member.project_id, redacted_at__isnull=True)

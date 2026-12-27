from django.apps import AppConfig


class OcrConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.ocr"
    label = "ocr"

    def ready(self) -> None:
        from apps.media.services import on_asset_deleted
        from apps.ocr.services import redact_for_asset

        on_asset_deleted(redact_for_asset)

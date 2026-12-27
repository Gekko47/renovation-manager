from django.apps import AppConfig


class SortingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.sorting"
    label = "sorting"

    def ready(self) -> None:
        from apps.media.services import on_asset_deleted
        from apps.sorting.services import forget_asset

        on_asset_deleted(forget_asset)

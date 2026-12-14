from django.apps import AppConfig


class SuppliersConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.suppliers"
    label = "suppliers"

    def ready(self) -> None:
        from apps.media.targets import register_target

        # Phase 5 (ADR 0018 ADR-7): register the supplier asset target.
        # Hook = internal member AND not archived; external always False
        # (fail closed) so supplier-linked assets never reach external
        # members through this target.
        register_target(
            "supplier",
            "suppliers",
            "Supplier",
            visible_hook=lambda member, obj: (
                not bool(getattr(member, "is_external", False))
                and getattr(obj, "archived_at", None) is None
            ),
        )

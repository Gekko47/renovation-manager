from django.apps import AppConfig


class VisitsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.visits"
    label = "visits"

    def ready(self) -> None:
        from apps.media.targets import register_target

        # Phase 7 (ADR 0020): register the supplier_visit asset target.
        # Hook = internal member AND not archived; external always False
        # (fail closed) so visit-linked assets never reach external members
        # through this target (suppliers precedent).
        register_target(
            "supplier_visit",
            "visits",
            "SupplierVisit",
            visible_hook=lambda member, obj: (
                not bool(getattr(member, "is_external", False))
                and getattr(obj, "archived_at", None) is None
            ),
        )

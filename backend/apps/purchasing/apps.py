from django.apps import AppConfig


class PurchasingConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.purchasing"
    label = "purchasing"

    def ready(self) -> None:
        from apps.decisions.guards import register_decision_in_use_guard
        from apps.media.targets import register_target
        from apps.purchasing import guards
        from apps.requirements.workflow import (
            register_archive_guard,
            register_requirement_transition_guard,
        )
        from apps.suppliers.workflow import (
            register_archive_guard as register_supplier_archive_guard,
        )

        register_decision_in_use_guard(guards.decision_in_use_guard)
        register_archive_guard(guards.requirement_archive_guard)
        register_supplier_archive_guard(guards.supplier_archive_guard)
        register_requirement_transition_guard(guards.requirement_transition_guard)
        register_target(
            "purchase_order", "purchasing", "PurchaseOrder", guards.purchase_order_visible
        )

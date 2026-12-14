from django.apps import AppConfig


class DecisionsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.decisions"
    label = "decisions"

    def ready(self) -> None:
        from apps.decisions import guards
        from apps.products.workflow import (
            register_option_archive_guard,
            register_option_reject_hook,
        )
        from apps.requirements.workflow import (
            register_archive_guard,
            register_requirement_update_guard,
        )

        # Phase 8 (ADR 0021 B3/B4/M6/M7): decisions registers its hooks/guards
        # in the owning apps' registries. Phase 9 registers the real
        # decision_in_use guard via register_decision_in_use_guard.
        register_option_reject_hook(guards.decline_proposed_decisions_for_option)
        register_option_archive_guard(guards.option_archive_guard)
        register_archive_guard(guards.requirement_archive_guard)
        register_requirement_update_guard(guards.allow_multiple_guard)

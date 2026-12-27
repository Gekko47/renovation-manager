from django.apps import AppConfig


class RequirementsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.requirements"
    label = "requirements"

    def ready(self) -> None:
        from apps.media.targets import register_target
        from apps.projects.hooks import register_project_created_hook
        from apps.requirements import workflow
        from apps.requirements.services import seed_default_categories

        register_project_created_hook(seed_default_categories)
        # Phase 4 (ADR 0017 ADR-2): register room + requirement asset targets.
        # Hooks encode requirements-layer external visibility without media
        # importing upward.
        register_target(
            "room",
            "requirements",
            "Room",
            visible_hook=lambda member, obj: getattr(obj, "archived_at", None) is None,
            room_hook=lambda room: room.id,
        )
        register_target(
            "requirement",
            "requirements",
            "Requirement",
            visible_hook=lambda member, obj: (
                getattr(obj, "archived_at", None) is None
                and (
                    str(obj.status) in workflow.EXTERNAL_VISIBLE
                    or (
                        str(obj.status) == "on_hold"
                        and str(getattr(obj, "status_before_pause", "") or "")
                        in workflow.EXTERNAL_VISIBLE
                    )
                )
            ),
            room_hook=lambda item: item.room_id,
        )

from django.apps import AppConfig


class RequirementsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.requirements"
    label = "requirements"

    def ready(self) -> None:
        from apps.projects.hooks import register_project_created_hook
        from apps.requirements.services import seed_default_categories

        register_project_created_hook(seed_default_categories)

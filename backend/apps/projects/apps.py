from django.apps import AppConfig


class ProjectsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.projects"
    label = "projects"

    def ready(self) -> None:
        from apps.accounts.session_policy import register_external_only
        from apps.projects import checks  # noqa: F401
        from apps.projects.selectors import has_no_internal_membership

        register_external_only(has_no_internal_membership)

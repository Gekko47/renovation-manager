from typing import Any

from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, csrf_token, force_login_with_markers
from apps.projects import services
from apps.projects.models import Membership, Project, Role


def make_user(email: str, *, can_create: bool = True, password: str = PASSWORD) -> User:
    user = User.objects.create_user(
        email=email, display_name=email.split("@")[0], password=password
    )
    user.can_create_projects = can_create
    user.save(update_fields=["can_create_projects"])
    return user


def make_project(owner: User, name: str = "House") -> Project:
    return services.create_project(owner, {"name": name})


def add_member(project: Project, user: User, role: str, **flags: Any) -> Membership:
    return Membership.objects.create(
        project=project, user=user, role=role, created_by=project.created_by, **flags
    )


def client_for(user: User) -> Any:
    client = csrf_client()
    return force_login_with_markers(client, user)


def anon_client() -> Any:
    return csrf_client()


def owner_client(project: Project) -> Any:
    return client_for(project.created_by)


def set_expired(membership: Membership) -> None:
    from datetime import timedelta

    Membership.objects.filter(id=membership.id).update(
        expires_at=timezone.now() - timedelta(days=1)
    )


def set_revoked(membership: Membership, by: User) -> None:
    Membership.objects.filter(id=membership.id).update(revoked_at=timezone.now(), revoked_by=by)


__all__ = [
    "PASSWORD",
    "Role",
    "add_member",
    "anon_client",
    "client_for",
    "make_project",
    "make_user",
    "owner_client",
    "set_expired",
    "set_revoked",
]


def patch(client: Any, path: str, data: dict[str, Any], **_kwargs: Any) -> Any:
    return client.patch(path, data, HTTP_X_CSRFTOKEN=csrf_token(client), format="json")

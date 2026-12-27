"""Two people editing the same record (decision E5, ADR 0067)."""

import threading
from typing import Any

import pytest
from django.core.cache import cache
from django.db import close_old_connections

from apps.accounts.tests.helpers import csrf_token
from apps.products.models import ProductOption
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.models import Requirement
from apps.requirements.tests.helpers import make_requirement

KINDS = ["requirements", "options"]


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _setup(kind: str) -> tuple[Any, Any, str, Any]:
    owner = make_user("owner@example.com")
    editor = make_user("editor@example.com", can_create=False)
    project = make_project(owner)
    add_member(project, editor, Role.EDITOR)
    record: Any = make_requirement(project, name="Start")
    if kind == "options":
        record = ProductOption.objects.create(project=project, requirement=record, name="Start")
    url = f"/api/v1/projects/{project.id}/{kind}/{record.id}/"
    return client_for(owner), client_for(editor), url, record


def _save(client: Any, url: str, name: str, version: str | None) -> Any:
    extra = {} if version is None else {"HTTP_IF_MATCH": version}
    return client.patch(
        url, {"name": name}, format="json", HTTP_X_CSRFTOKEN=csrf_token(client), **extra
    )


@pytest.mark.django_db
@pytest.mark.parametrize("kind", KINDS)
def test_second_save_is_refused_and_changes_nothing(kind: str) -> None:
    first, second, url, record = _setup(kind)
    loaded = second.get(url)
    # Clients may build the version from the body.
    assert loaded.headers["ETag"] == f'"{loaded.json()["updated_at"]}"'
    version = loaded.headers["ETag"]

    saved = _save(first, url, "First", version)
    assert saved.status_code == 200
    assert saved.headers["ETag"] not in ("", version)
    refused = _save(second, url, "Second", version)
    assert refused.status_code == 412
    assert refused.json()["error"]["code"] == "edit_conflict"
    record.refresh_from_db()
    assert record.name == "First"

    assert _save(second, url, "Second", saved.headers["ETag"]).status_code == 200
    # Without the header, or with *, the last save wins.
    assert _save(first, url, "Third", None).status_code == 200
    assert _save(second, url, "Fourth", "*").status_code == 200


@pytest.mark.django_db
@pytest.mark.parametrize(
    "bad", ['"nonsense"', '""', '"2026-13-99T00:00:00Z"', '"2026-12-27T10:00"']
)
def test_an_unreadable_version_never_matches(bad: str) -> None:
    client, _other, url, _record = _setup("requirements")
    assert _save(client, url, "New", bad).status_code == 412


@pytest.mark.django_db
def test_a_weak_version_from_a_compressing_proxy_matches() -> None:
    client, _other, url, _record = _setup("requirements")
    version = client.get(url).headers["ETag"]
    assert _save(client, url, "New", f"W/{version}").status_code == 200


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", KINDS)
def test_of_two_saves_at_the_same_moment_one_wins(kind: str) -> None:
    first, second, url, _record = _setup(kind)
    version = first.get(url).headers["ETag"]
    barrier = threading.Barrier(2)
    results: list[int] = []

    def save(client: Any, name: str) -> None:
        try:
            barrier.wait()
            results.append(_save(client, url, name, version).status_code)
        finally:
            close_old_connections()

    threads = [
        threading.Thread(target=save, args=(first, "First")),
        threading.Thread(target=save, args=(second, "Second")),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [200, 412]
    assert Requirement.objects.count() == 1

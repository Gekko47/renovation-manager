"""Phase 8 comments: visibility capabilities, S02/S03/S05/S15, query-count."""

from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.comments import selectors
from apps.comments.models import Comment
from apps.products.models import ProductOption
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.models import Category, Requirement


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _requirement(project: Any, name: str = "Kitchen units", **kw: Any) -> Requirement:
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    assert category is not None
    return Requirement.objects.create(
        project=project,
        category=category,
        name=name,
        quantity="1",
        status=kw.pop("status", "researching"),
        **kw,
    )


def _option(project: Any, requirement: Any, name: str = "Option A", **kw: Any) -> ProductOption:
    return ProductOption.objects.create(
        project=project,
        requirement=requirement,
        name=name,
        status=kw.pop("status", "candidate"),
        **kw,
    )


def _comments_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/comments/"


@pytest.mark.django_db
def test_comment_create_internal_and_shared_audit_ids_only() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    resp = post(
        client,
        _comments_url(project),
        {
            "requirement": str(requirement.id),
            "body": "secret internal body",
            "visibility": "internal",
        },
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["author"] == str(owner.id)
    assert resp.json()["visibility"] == "internal"
    event = AuditEvent.objects.get(project_id=project.id, event_type="comment.created")
    assert event.metadata["visibility"] == "internal"
    assert event.metadata["requirement_id"] == str(requirement.id)
    assert "secret" not in str(event.metadata)


@pytest.mark.django_db
def test_s05_shared_comments_only_for_external() -> None:
    owner, project, client = _setup()
    builder = make_user("builder@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER)
    builder_client = client_for(builder)
    # Approved requirement + approved option are visible to external members.
    requirement = _requirement(project, status="approved")
    option = _option(project, requirement, status="approved")
    Comment.objects.create(
        project=project,
        requirement=requirement,
        author=owner,
        body="internal note",
        visibility="internal",
    )
    Comment.objects.create(
        project=project,
        requirement=requirement,
        author=owner,
        body="shared note",
        visibility="shared",
    )
    Comment.objects.create(
        project=project, option=option, author=owner, body="option shared", visibility="shared"
    )
    resp = builder_client.get(f"{_comments_url(project)}?requirement={requirement.id}")
    assert resp.status_code == 200, resp.content
    bodies = {row["body"] for row in resp.json()["results"]}
    assert bodies == {"shared note"}
    resp = builder_client.get(f"{_comments_url(project)}?option={option.id}")
    assert {row["body"] for row in resp.json()["results"]} == {"option shared"}
    # Internal member sees all.
    resp = client.get(f"{_comments_url(project)}?requirement={requirement.id}")
    assert {row["body"] for row in resp.json()["results"]} == {"internal note", "shared note"}


@pytest.mark.django_db
def test_comment_visibility_capabilities() -> None:
    _owner, project, client = _setup()
    builder = make_user("builder@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER)
    viewer = make_user("viewer@example.com", can_create=False)
    add_member(project, viewer, Role.VIEWER)
    builder_client = client_for(builder)
    viewer_client = client_for(viewer)
    requirement = _requirement(project, status="approved")
    # Builder: internal -> 403, shared -> 201.
    assert (
        post(
            builder_client,
            _comments_url(project),
            {"requirement": str(requirement.id), "body": "x", "visibility": "internal"},
        ).status_code
        == 403
    )
    assert (
        post(
            builder_client,
            _comments_url(project),
            {"requirement": str(requirement.id), "body": "shared ok", "visibility": "shared"},
        ).status_code
        == 201
    )
    # Viewer: neither capability -> 403 for both.
    for visibility in ("internal", "shared"):
        assert (
            post(
                viewer_client,
                _comments_url(project),
                {"requirement": str(requirement.id), "body": "x", "visibility": visibility},
            ).status_code
            == 403
        )
    # Owner internal -> 201.
    assert (
        post(
            client,
            _comments_url(project),
            {"requirement": str(requirement.id), "body": "internal ok", "visibility": "internal"},
        ).status_code
        == 201
    )


@pytest.mark.django_db
def test_comment_exactly_one_target_and_filters() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    both = post(
        client,
        _comments_url(project),
        {
            "requirement": str(requirement.id),
            "option": str(option.id),
            "body": "x",
            "visibility": "internal",
        },
    )
    assert both.status_code == 400, both.content
    neither = post(client, _comments_url(project), {"body": "x", "visibility": "internal"})
    assert neither.status_code == 400, neither.content
    assert (
        client.get(
            f"{_comments_url(project)}?requirement={requirement.id}&option={option.id}"
        ).status_code
        == 400
    )
    # DB CHECK mirrors the API rule.
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Comment.objects.create(
                project=project,
                requirement=requirement,
                option=option,
                author=_owner,
                body="bad",
                visibility="internal",
            )


@pytest.mark.django_db
def test_comment_body_validation_and_no_patch_delete() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    assert (
        post(
            client,
            _comments_url(project),
            {"requirement": str(requirement.id), "body": "   ", "visibility": "internal"},
        ).status_code
        == 400
    )
    assert (
        post(
            client,
            _comments_url(project),
            {"requirement": str(requirement.id), "body": "x" * 4001, "visibility": "internal"},
        ).status_code
        == 400
    )
    created = post(
        client,
        _comments_url(project),
        {"requirement": str(requirement.id), "body": "keep", "visibility": "internal"},
    ).json()
    assert client.patch(
        f"{_comments_url(project)}{created['id']}/", {}, format="json"
    ).status_code in (404, 405)
    assert client.delete(f"{_comments_url(project)}{created['id']}/").status_code in (404, 405)


@pytest.mark.django_db
def test_s02_s03_cross_project_comment_targets() -> None:
    _owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign_req = _requirement(other_project, "Foreign")
    foreign_opt = _option(other_project, foreign_req, "ForeignOpt")
    # Foreign targets in body -> 400 (scoped field), never linked.
    assert (
        post(
            client,
            _comments_url(project),
            {"requirement": str(foreign_req.id), "body": "x", "visibility": "internal"},
        ).status_code
        == 400
    )
    assert (
        post(
            client,
            _comments_url(project),
            {"option": str(foreign_opt.id), "body": "x", "visibility": "internal"},
        ).status_code
        == 400
    )
    # Foreign target in filter -> 404.
    assert client.get(f"{_comments_url(project)}?requirement={foreign_req.id}").status_code == 404
    assert not Comment.objects.filter(project_id=project.id).exists()


@pytest.mark.django_db
def test_external_hidden_target_is_404() -> None:
    owner, project, _client = _setup()
    builder = make_user("builder@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER)
    builder_client = client_for(builder)
    hidden_req = _requirement(project, "Hidden", status="researching")
    assert (
        builder_client.get(f"{_comments_url(project)}?requirement={hidden_req.id}").status_code
        == 404
    )
    assert (
        post(
            builder_client,
            _comments_url(project),
            {"requirement": str(hidden_req.id), "body": "x", "visibility": "shared"},
        ).status_code
        == 404
    )
    assert owner is not None


@pytest.mark.django_db
def test_s15_comment_body_inert() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    payload = "<script>alert(1)</script>"
    resp = post(
        client,
        _comments_url(project),
        {"requirement": str(requirement.id), "body": payload, "visibility": "internal"},
    )
    assert resp.status_code == 201
    assert resp.json()["body"] == payload  # inert text; UI renders as text
    event = AuditEvent.objects.get(project_id=project.id, event_type="comment.created")
    assert "alert" not in str(event.metadata)


@pytest.mark.django_db
def test_comment_query_count() -> None:
    owner, project, _client = _setup()
    requirement = _requirement(project)
    for index in range(3):
        Comment.objects.create(
            project=project,
            requirement=requirement,
            author=owner,
            body=f"comment {index}",
            visibility="internal",
        )
    member = project.memberships.get(user_id=owner.id)
    with CaptureQueriesContext(connection) as ctx:
        list(selectors.visible_to(member, requirement_id=requirement.id))
    assert len(ctx.captured_queries) <= 2

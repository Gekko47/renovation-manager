"""Phase 7 visits: CRUD, completion, archive, S02/S03/S05/S15, query-count."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.products.models import ProductOption
from apps.projects.models import Project, Role
from apps.projects.services import Conflict
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements.models import Category, Requirement
from apps.suppliers.models import Supplier, SupplierBranch
from apps.suppliers.tests.helpers import make_branch, make_supplier
from apps.visits import services
from apps.visits.models import SupplierVisit, VisitAction
from apps.visits.tests.helpers import make_action, make_visit


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _visits_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/visits/"


def _actions_url(project: Any, visit_id: Any) -> str:
    return f"{_visits_url(project)}{visit_id}/actions/"


def _requirement(project: Any, name: str = "Kitchen units") -> Requirement:
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    assert category is not None
    return Requirement.objects.create(
        project=project, category=category, name=name, quantity="1", status="researching"
    )


def _option(project: Any, requirement: Any, name: str = "Option A") -> ProductOption:
    return ProductOption.objects.create(
        project=project, requirement=requirement, name=name, status="candidate"
    )


@pytest.mark.django_db
def test_visit_and_action_crud_service_and_audit_ids_only() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    branch = make_branch(project, supplier, name="Central")
    requirement = _requirement(project)
    option = _option(project, requirement)
    payload: dict[str, Any] = {
        "supplier": str(supplier.id),
        "branch": str(branch.id),
        "visited_on": "2026-01-15",
        "internal_notes": "secret visit note",
        "requirements": [str(requirement.id)],
        "options": [str(option.id)],
    }
    resp = post(client, _visits_url(project), payload)
    assert resp.status_code == 201, resp.content
    body = resp.json()
    visit_id = body["id"]
    assert body["supplier"] == str(supplier.id)
    assert body["supplier_name"] == "Acme"
    assert body["branch_name"] == "Central"
    assert body["visited_by"] == str(owner.id)
    assert body["requirements"] == [str(requirement.id)]
    assert body["options"] == [str(option.id)]

    resp = patch(
        client,
        f"{_visits_url(project)}{visit_id}/",
        {"internal_notes": "updated note"},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["internal_notes"] == "updated note"

    resp = post(
        client,
        _actions_url(project, visit_id),
        {"description": "Send quote", "due_on": "2026-02-01"},
    )
    assert resp.status_code == 201, resp.content
    action_id = resp.json()["id"]
    assert resp.json()["visit"] == visit_id
    assert resp.json()["completed_at"] is None

    resp = patch(
        client,
        f"{_actions_url(project, visit_id)}{action_id}/",
        {"description": "Send revised quote"},
        format="json",
    )
    assert resp.status_code == 200, resp.content

    resp = post(client, f"{_actions_url(project, visit_id)}{action_id}/complete/", {})
    assert resp.status_code == 200, resp.content
    assert resp.json()["completed_at"] is not None
    assert resp.json()["completed_by"] == str(owner.id)

    events = {
        e.event_type: e
        for e in AuditEvent.objects.filter(project_id=project.id).order_by("created_at")
        if e.event_type.startswith(("visit.", "visit_action."))
    }
    assert set(events) == {
        "visit.created",
        "visit.updated",
        "visit_action.created",
        "visit_action.updated",
        "visit_action.completed",
    }
    for event in events.values():
        assert event.metadata == {}
        blob = str(event.metadata)
        assert "secret" not in blob
        assert "quote" not in blob
    assert str(events["visit.created"].target_id) == visit_id
    assert str(events["visit_action.completed"].target_id) == action_id


@pytest.mark.django_db
def test_visit_filters_supplier_date_requirement_option_archived() -> None:
    owner, project, client = _setup()
    supplier_a = make_supplier(project, name="A")
    supplier_b = make_supplier(project, name="B")
    requirement = _requirement(project)
    option = _option(project, requirement)
    v1 = make_visit(project, supplier_a, owner, visited_on=date(2026, 1, 10))
    v1.requirements.add(requirement)
    v1.options.add(option)
    make_visit(project, supplier_b, owner, visited_on=date(2026, 3, 10))
    base = _visits_url(project)

    def ids(resp: Any) -> set[str]:
        return {str(r["id"]) for r in resp.json()["results"]}

    assert ids(client.get(f"{base}?supplier={supplier_a.id}")) == {str(v1.id)}
    assert ids(client.get(f"{base}?visited_from=2026-02-01")) != {str(v1.id)}
    assert ids(client.get(f"{base}?visited_to=2026-02-01")) == {str(v1.id)}
    assert ids(client.get(f"{base}?requirement={requirement.id}")) == {str(v1.id)}
    assert ids(client.get(f"{base}?option={option.id}")) == {str(v1.id)}
    SupplierVisit.objects.filter(id=v1.id).update(archived_at=v1.created_at)
    # Default list excludes archived rows (the supplier_b visit remains).
    assert str(v1.id) not in ids(client.get(base))
    assert ids(client.get(f"{base}?archived=true")) == {str(v1.id)}


@pytest.mark.django_db
def test_s02_cross_project_read_write_archive_denied() -> None:
    _owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign_supplier = make_supplier(other_project, name="Foreign")
    foreign = make_visit(other_project, foreign_supplier, other_owner)
    foreign_action = make_action(other_project, foreign)
    assert client.get(f"{_visits_url(project)}{foreign.id}/").status_code == 404
    assert (
        patch(
            client, f"{_visits_url(project)}{foreign.id}/", {"internal_notes": "x"}, format="json"
        ).status_code
        == 404
    )
    assert post(client, f"{_visits_url(project)}{foreign.id}/archive/", {}).status_code == 404
    assert client.get(_actions_url(project, foreign.id)).status_code == 404
    assert client.get(f"{_actions_url(project, foreign.id)}{foreign_action.id}/").status_code == 404
    listed = client.get(_visits_url(project)).json()["results"]
    assert all(row["id"] != str(foreign.id) for row in listed)


@pytest.mark.django_db
def test_s03_cross_project_fk_and_m2m_rejected() -> None:
    owner, project, client = _setup()
    other_owner = make_user("other2@example.com")
    other_project = make_project(other_owner, name="Other2")
    foreign_supplier = make_supplier(other_project, name="ForeignSupplier")
    foreign_branch = make_branch(other_project, foreign_supplier, name="ForeignBranch")
    foreign_req = _requirement(other_project, name="ForeignReq")
    foreign_option = _option(other_project, foreign_req, name="ForeignOption")
    own_supplier = make_supplier(project, name="Own")

    # Service-level: foreign supplier / branch / requirement / option.
    with pytest.raises(ValidationError):
        services.create_visit(
            owner, project, {"supplier": foreign_supplier, "visited_on": date(2026, 1, 1)}
        )
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {
                "supplier": own_supplier,
                "branch": foreign_branch,
                "visited_on": date(2026, 1, 1),
            },
        )
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {
                "supplier": own_supplier,
                "visited_on": date(2026, 1, 1),
                "requirements": [foreign_req],
            },
        )
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {"supplier": own_supplier, "visited_on": date(2026, 1, 1), "options": [foreign_option]},
        )
    assert not SupplierVisit.objects.filter(project=project).exists()

    # API-level: foreign ids in bodies are 400 (scoped field), never linked.
    bad_payload: dict[str, Any] = {
        "supplier": str(own_supplier.id),
        "visited_on": "2026-01-01",
        "requirements": [str(foreign_req.id)],
    }
    resp = post(client, _visits_url(project), bad_payload)
    assert resp.status_code == 400, resp.content
    resp = post(
        client,
        _visits_url(project),
        {"supplier": str(foreign_supplier.id), "visited_on": "2026-01-01"},
    )
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_s03_branch_supplier_mismatch_and_archived_parents_rejected() -> None:
    owner, project, _client = _setup()
    supplier_a = make_supplier(project, name="A")
    supplier_b = make_supplier(project, name="B")
    branch_a = make_branch(project, supplier_a, name="BranchA")
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {"supplier": supplier_b, "branch": branch_a, "visited_on": date(2026, 1, 1)},
        )
    # Archived supplier / branch / requirement / option excluded from new links.
    Supplier.objects.filter(id=supplier_a.id).update(archived_at=supplier_a.created_at)
    with pytest.raises(ValidationError):
        services.create_visit(
            owner, project, {"supplier": supplier_a, "visited_on": date(2026, 1, 1)}
        )
    SupplierBranch.objects.filter(id=branch_a.id).update(archived_at=branch_a.created_at)
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {"supplier": supplier_b, "branch": branch_a, "visited_on": date(2026, 1, 1)},
        )
    requirement = _requirement(project)
    Requirement.objects.filter(id=requirement.id).update(archived_at=requirement.created_at)
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {"supplier": supplier_b, "visited_on": date(2026, 1, 1), "requirements": [requirement]},
        )
    option = _option(project, _requirement(project, name="R2"))
    ProductOption.objects.filter(id=option.id).update(archived_at=option.created_at)
    with pytest.raises(ValidationError):
        services.create_visit(
            owner,
            project,
            {"supplier": supplier_b, "visited_on": date(2026, 1, 1), "options": [option]},
        )
    assert not SupplierVisit.objects.filter(project=project).exists()


@pytest.mark.django_db
def test_s05_external_members_receive_403_and_no_visit_data() -> None:
    owner, project, _client = _setup()
    supplier = make_supplier(project, name="SecretSupplier")
    visit = make_visit(project, supplier, owner, internal_notes="internal-only-note")
    action = make_action(project, visit, description="secret action text")
    for role in (Role.BUILDER, Role.VIEWER):
        user = make_user(f"{role}@example.com", can_create=False)
        add_member(project, user, role)
        ext = client_for(user)
        for url in (
            _visits_url(project),
            f"{_visits_url(project)}{visit.id}/",
            _actions_url(project, visit.id),
            f"{_actions_url(project, visit.id)}{action.id}/",
        ):
            resp = ext.get(url)
            assert resp.status_code == 403, (role, url, resp.content)
            body = resp.content.decode()
            assert "internal-only-note" not in body
            assert "secret action text" not in body
            assert "SecretSupplier" not in body
        assert (
            post(
                ext,
                _visits_url(project),
                {"supplier": str(supplier.id), "visited_on": "2026-01-01"},
            ).status_code
            == 403
        )
        assert (
            post(ext, f"{_actions_url(project, visit.id)}{action.id}/complete/", {}).status_code
            == 403
        )


@pytest.mark.django_db
def test_s15_xss_payloads_stored_inert() -> None:
    _owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    payload = "<script>alert(1)</script>"
    resp = post(
        client,
        _visits_url(project),
        {
            "supplier": str(supplier.id),
            "visited_on": "2026-01-15",
            "internal_notes": payload + "'; DROP TABLE visits_suppliervisit; --",
        },
    )
    assert resp.status_code == 201, resp.content
    visit_id = resp.json()["id"]
    got = client.get(f"{_visits_url(project)}{visit_id}/")
    assert got.status_code == 200
    assert got["Content-Type"].startswith("application/json")
    assert got.json()["internal_notes"].startswith(payload)
    resp = post(
        client,
        _actions_url(project, visit_id),
        {"description": payload, "due_on": "2026-02-01"},
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["description"] == payload


@pytest.mark.django_db
def test_completion_rules_double_complete_and_archived_visit_immutable() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    visit = make_visit(project, supplier, owner)
    action = make_action(project, visit)
    base = f"{_actions_url(project, visit.id)}{action.id}"
    assert post(client, f"{base}/complete/", {}).status_code == 200
    # Double-complete -> 409.
    assert post(client, f"{base}/complete/", {}).status_code == 409
    with pytest.raises(Conflict):
        services.complete_action(owner, project, visit, action)
    # Completed action cannot be edited.
    assert patch(client, f"{base}/", {"description": "late edit"}, format="json").status_code == 409

    # Archive the visit: actions become immutable.
    assert post(client, f"{_visits_url(project)}{visit.id}/archive/", {}).status_code == 200
    action2 = make_action(project, visit, description="second")
    assert (
        post(
            client, _actions_url(project, visit.id), {"description": "x", "due_on": "2026-02-01"}
        ).status_code
        == 409
    )
    assert patch(client, f"{base}/", {"description": "y"}, format="json").status_code == 409
    assert (
        post(client, f"{_actions_url(project, visit.id)}{action2.id}/complete/", {}).status_code
        == 409
    )
    with pytest.raises(Conflict):
        services.create_action(
            owner, project, visit, {"description": "x", "due_on": date(2026, 2, 1)}
        )


@pytest.mark.django_db
def test_visit_double_archive_and_restore_of_active_409() -> None:
    _owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    visit = make_visit(project, supplier, _owner)
    base = f"{_visits_url(project)}{visit.id}"
    assert post(client, f"{base}/restore/", {}).status_code == 409
    assert post(client, f"{base}/archive/", {}).status_code == 200
    assert post(client, f"{base}/archive/", {}).status_code == 409
    # Archived detail stays reachable internally (restore path).
    assert client.get(f"{base}/").status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 409
    # Archived visit cannot be patched: the list-path queryset excludes
    # archived rows for writes (suppliers precedent -> 404 over HTTP), and
    # the service itself raises Conflict (409) when called directly.
    assert post(client, f"{base}/archive/", {}).status_code == 200
    assert patch(client, f"{base}/", {"internal_notes": "no"}, format="json").status_code == 404
    with pytest.raises(Conflict):
        services.update_visit(_owner, project, visit, {"internal_notes": "no"})


@pytest.mark.django_db
def test_service_validation_visited_on_due_on_description() -> None:
    owner, project, _client = _setup()
    supplier = make_supplier(project, name="Acme")
    with pytest.raises(ValidationError):
        services.create_visit(owner, project, {"supplier": supplier})
    with pytest.raises(ValidationError):
        services.create_visit(owner, project, {"supplier": supplier, "visited_on": "not-a-date"})
    # Future visited_on is allowed (ADR 0020 §5).
    visit = services.create_visit(
        owner, project, {"supplier": supplier, "visited_on": date(2099, 1, 1)}
    )
    assert visit.visited_on == date(2099, 1, 1)
    assert visit.visited_by_id == owner.id
    with pytest.raises(ValidationError):
        services.create_action(owner, project, visit, {"description": "x"})
    with pytest.raises(ValidationError):
        services.create_action(
            owner, project, visit, {"description": "  ", "due_on": date(2026, 2, 1)}
        )
    with pytest.raises(ValidationError):
        services.create_action(
            owner, project, visit, {"description": "x" * 2001, "due_on": date(2026, 2, 1)}
        )
    assert not VisitAction.objects.filter(project=project).exists()


@pytest.mark.django_db
def test_archived_project_writes_rejected_409() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    visit = make_visit(project, supplier, owner)
    Project.objects.filter(id=project.id).update(status="archived")
    project.refresh_from_db()
    assert (
        post(
            client,
            _visits_url(project),
            {"supplier": str(supplier.id), "visited_on": "2026-01-01"},
        ).status_code
        == 409
    )
    with pytest.raises(Conflict):
        services.create_visit(
            owner, project, {"supplier": supplier, "visited_on": date(2026, 1, 1)}
        )
    assert visit is not None


@pytest.mark.django_db
def test_media_hook_visibility_fail_closed() -> None:
    """supplier_visit target hook: internal + non-archived only (ADR 0020).

    External members never see visit-linked assets through this target, and
    an archived visit fails closed even for the hook itself (products
    test_media_hooks_visibility precedent).
    """
    from apps.media.targets import is_target_visible_to

    owner, project, _client = _setup()
    supplier = make_supplier(project, name="Acme")
    visit = make_visit(project, supplier, owner)
    builder = make_user("builder-visit-media@example.com", can_create=False)
    member = add_member(project, builder, Role.BUILDER)
    owner_member = project.memberships.filter(user=owner).first()
    assert owner_member is not None
    assert is_target_visible_to(member, "supplier_visit", visit) is False
    assert is_target_visible_to(owner_member, "supplier_visit", visit) is True
    SupplierVisit.objects.filter(id=visit.id).update(archived_at=visit.created_at)
    visit.refresh_from_db()
    assert is_target_visible_to(owner_member, "supplier_visit", visit) is False
    assert is_target_visible_to(member, "supplier_visit", visit) is False


@pytest.mark.django_db
def test_visit_list_query_count_bounded() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="Acme")
    branch = make_branch(project, supplier, name="Central")
    requirement = _requirement(project)
    option = _option(project, requirement)
    for i in range(10):
        visit = make_visit(project, supplier, owner, branch=branch, visited_on=date(2026, 1, i + 1))
        visit.requirements.add(requirement)
        visit.options.add(option)
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_visits_url(project))
    assert resp.status_code == 200, resp.content
    assert resp.json()["count"] == 10
    # select_related supplier/branch + prefetch requirements/options: a
    # per-row N+1 over 10 rows would breach this bound.
    assert len(ctx.captured_queries) <= 12, len(ctx.captured_queries)


@pytest.mark.django_db
def test_products_and_items_can_be_added_to_and_removed_from_an_existing_visit() -> None:
    """The phone flow attaches what was captured after the visit was created (ADR 0066)."""
    owner, project, client = _setup()
    supplier = make_supplier(project)
    first = _requirement(project, "Tiles")
    visit = services.create_visit(
        owner,
        project,
        {"supplier": supplier, "visited_on": "2026-01-15", "requirements": [first]},
    )
    url = f"{_visits_url(project)}{visit.id}/"
    second = _requirement(project, "Taps")
    draft = ProductOption.objects.create(project=project, name="Captured", is_draft=True)
    added = patch(
        client,
        url,
        {"requirements": [str(first.id), str(second.id)], "options": [str(draft.id)]},
    )
    assert added.status_code == 200, added.content
    assert set(added.json()["requirements"]) == {str(first.id), str(second.id)}
    assert added.json()["options"] == [str(draft.id)]
    removed = patch(client, url, {"options": []})
    assert removed.json()["options"] == []
    assert len(removed.json()["requirements"]) == 2

"""Phase 8 decisions: workflow, services, hooks/guards, S02/S03/S05/S15/S16."""

import threading
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.decisions import guards, selectors, services, workflow
from apps.decisions.models import Decision
from apps.products.models import ProductOption
from apps.products.services import change_option_status, set_option_status_system
from apps.products.workflow import InvalidTransition as OptionInvalidTransition
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements.models import Category, Requirement
from apps.requirements.services import set_requirement_status_system
from apps.requirements.workflow import InvalidTransition as ReqInvalidTransition


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()
    # Never leak a fake decision_in_use guard into other tests.
    for fn in guards.registered_decision_in_use_guards():
        guards.unregister_decision_in_use_guard(fn)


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
        quantity="2",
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


def _decisions_url(project: Any, requirement: Any) -> str:
    return f"/api/v1/projects/{project.id}/requirements/{requirement.id}/decisions/"


def _action_url(project: Any, decision: Any, verb: str) -> str:
    decision_id = decision["id"] if isinstance(decision, dict) else decision.id
    return f"/api/v1/projects/{project.id}/decisions/{decision_id}/{verb}/"


def _propose(client: Any, project: Any, requirement: Any, option: Any, **extra: Any) -> Any:
    return post(
        client,
        _decisions_url(project, requirement),
        {"option": str(option.id), "quantity": "2", **extra},
    )


# --- Workflow all-pairs (independent oracle) ---
def test_decision_workflow_all_pairs() -> None:
    oracle = {
        "proposed": {"approved", "declined"},
        "approved": {"superseded", "revoked"},
        "declined": set(),
        "superseded": set(),
        "revoked": set(),
    }
    for from_state, allowed in oracle.items():
        decision = Decision(state=from_state)
        for to_state in workflow.ALL_STATES:
            assert workflow.is_transition_allowed(decision, to_state) == (to_state in allowed), (
                from_state,
                to_state,
            )


# --- System transitions (B2) ---
@pytest.mark.django_db
@pytest.mark.parametrize(
    ("from_status", "to_status", "allowed"),
    [
        ("candidate", "approved", True),
        ("shortlisted", "approved", True),
        ("approved", "shortlisted", True),
        ("candidate", "shortlisted", False),
        ("candidate", "candidate", False),
        ("shortlisted", "candidate", False),
        ("rejected", "approved", False),
        ("rejected", "candidate", False),
        ("approved", "candidate", False),
        ("approved", "rejected", False),
        ("approved", "approved", False),
    ],
)
def test_s_option_system_transitions_table(from_status: str, to_status: str, allowed: bool) -> None:
    owner, project, _client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement, status=from_status)
    if allowed:
        result = set_option_status_system(owner, project, option, to_status)
        assert str(result.status) == to_status
        assert OptionStatusEventCount(option) == 1
    else:
        with pytest.raises(OptionInvalidTransition):
            set_option_status_system(owner, project, option, to_status)
        option.refresh_from_db()
        assert str(option.status) == from_status


def OptionStatusEventCount(option: Any) -> int:
    from apps.products.models import OptionStatusEvent

    return OptionStatusEvent.objects.filter(option_id=option.id).count()


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("from_status", "to_status", "allowed"),
    [
        ("researching", "awaiting_decision", True),
        ("awaiting_decision", "awaiting_decision", False),
        ("awaiting_decision", "approved", True),
        ("ready_to_purchase", "approved", True),
        ("approved", "awaiting_decision", True),
        ("ready_to_purchase", "awaiting_decision", True),
        ("researching", "approved", True),
        # ADR 0022 A1: purchasing cancel returns ordered -> approved/ready.
        ("ordered", "approved", True),
        ("ordered", "ready_to_purchase", True),
        ("approved", "ordered", True),
        ("ready_to_purchase", "ordered", True),
        ("ordered", "partially_delivered", True),
        ("ordered", "delivered", True),
        ("partially_delivered", "delivered", True),
        ("partially_delivered", "ordered", True),
        ("delivered", "partially_delivered", True),
        ("on_hold", "approved", False),
        ("cancelled", "awaiting_decision", False),
        ("approved", "approved", False),
        ("delivered", "awaiting_decision", False),
    ],
)
def test_s_requirement_system_transitions_table(
    from_status: str, to_status: str, allowed: bool
) -> None:
    owner, project, _client = _setup()
    requirement = _requirement(project, status=from_status)
    if allowed:
        result = set_requirement_status_system(owner, project, requirement, to_status)
        assert str(result.status) == to_status
    else:
        with pytest.raises(ReqInvalidTransition):
            set_requirement_status_system(owner, project, requirement, to_status)


# --- Propose ---
@pytest.mark.django_db
def test_propose_success_defaults_and_awaiting_decision() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    resp = post(
        client,
        _decisions_url(project, requirement),
        {"option": str(option.id), "note": "preferred"},
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["state"] == "proposed"
    assert body["quantity"] == "2.000"  # defaults to requirement quantity
    assert body["is_exclusive"] is True
    assert body["proposed_by"] == str(owner.id)
    requirement.refresh_from_db()
    assert str(requirement.status) == "awaiting_decision"
    events = AuditEvent.objects.filter(project_id=project.id, event_type="decision.proposed")
    assert events.count() == 1
    first_event = events.first()
    assert first_event is not None
    assert first_event.metadata == {
        "requirement_id": str(requirement.id),
        "option_id": str(option.id),
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status", ["ordered", "partially_delivered", "delivered", "installed", "cancelled"]
)
def test_propose_blocked_statuses_409(status: str) -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project, status=status)
    option = _option(project, requirement)
    assert _propose(client, project, requirement, option).status_code == 409


@pytest.mark.django_db
def test_propose_archived_requirement_409_and_superseder_while_approved_allowed() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project, status="approved")
    option_a = _option(project, requirement, "A")
    option_b = _option(project, requirement, "B")
    first = _propose(client, project, requirement, option_a)
    assert first.status_code == 201
    assert (
        post(client, _action_url(project, {"id": first.json()["id"]}, "approve"), {}).status_code
        == 200
    )
    # Proposing a superseder while approved is allowed (M5).
    second = _propose(client, project, requirement, option_b)
    assert second.status_code == 201, second.content
    # Archived requirement -> 409.
    archived_req = _requirement(project, "ArchivedReq")
    archived_req.archived_at = archived_req.created_at
    archived_req.save(update_fields=["archived_at", "updated_at"])
    opt = _option(project, archived_req, "ArchivedOpt")
    assert _propose(client, project, archived_req, opt).status_code == 409


@pytest.mark.django_db
def test_propose_validation_duplicate_and_quantity() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    assert _propose(client, project, requirement, option).status_code == 201
    # Duplicate active (requirement, option) -> 409 conflict, never 500.
    dup = _propose(client, project, requirement, option)
    assert dup.status_code == 409, dup.content
    other = _option(project, requirement, "Other")
    assert _propose(client, project, requirement, other, quantity="0").status_code == 400
    assert _propose(client, project, requirement, other, quantity="-1").status_code == 400


@pytest.mark.django_db
def test_propose_option_validation() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    other_req = _requirement(project, "OtherReq")
    cases = [
        _option(project, other_req, "WrongReq"),
        _option(project, requirement, "Draft", is_draft=True),
        _option(project, requirement, "Rejected", status="rejected"),
    ]
    archived_opt = _option(project, requirement, "Archived")
    archived_opt.archived_at = archived_opt.created_at
    archived_opt.save(update_fields=["archived_at", "updated_at"])
    cases.append(archived_opt)
    for option in cases:
        resp = _propose(client, project, requirement, option)
        assert resp.status_code == 400, (option.name, resp.content)
    assert not Decision.objects.filter(project_id=project.id).exists()


# --- Approve / supersede ---
@pytest.mark.django_db
def test_approve_success_events_exactly_once() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    resp = post(client, _action_url(project, {"id": decision_id}, "approve"), {})
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["state"] == "approved"
    assert body["decided_by"] == str(owner.id)
    assert body["decided_at"] is not None
    option.refresh_from_db()
    requirement.refresh_from_db()
    assert str(option.status) == "approved"
    assert str(requirement.status) == "approved"
    assert (
        AuditEvent.objects.filter(project_id=project.id, event_type="decision.approved").count()
        == 1
    )
    assert (
        AuditEvent.objects.filter(
            project_id=project.id, event_type="option.status_changed", target_id=option.id
        ).count()
        == 1
    )
    # Propose wrote researching->awaiting_decision; approve wrote exactly one
    # awaiting_decision->approved requirement event.
    req_events = AuditEvent.objects.filter(
        project_id=project.id, event_type="requirement.status_changed", target_id=requirement.id
    )
    assert [e.metadata.get("to_status") for e in req_events].count("approved") == 1
    # Double approve -> 409.
    assert post(client, _action_url(project, {"id": decision_id}, "approve"), {}).status_code == 409


@pytest.mark.django_db
def test_approve_supersedes_exclusive_and_preserves_original_approver() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option_a = _option(project, requirement, "A")
    option_b = _option(project, requirement, "B")
    first_id = _propose(client, project, requirement, option_a).json()["id"]
    post(client, _action_url(project, {"id": first_id}, "approve"), {})
    second_id = _propose(client, project, requirement, option_b).json()["id"]
    resp = post(client, _action_url(project, {"id": second_id}, "approve"), {})
    assert resp.status_code == 200, resp.content
    assert resp.json()["supersedes"] == first_id
    first = Decision.objects.get(id=first_id)
    assert str(first.state) == "superseded"
    option_a.refresh_from_db()
    option_b.refresh_from_db()
    assert str(option_a.status) == "shortlisted"
    assert str(option_b.status) == "approved"
    superseded_events = AuditEvent.objects.filter(
        project_id=project.id, event_type="decision.superseded", target_id=first_id
    )
    assert superseded_events.count() == 1
    superseded_event = superseded_events.first()
    assert superseded_event is not None
    assert superseded_event.metadata["original_decided_by"] == str(owner.id)
    assert superseded_event.metadata["superseded_by"] == second_id


@pytest.mark.django_db
def test_approve_from_ready_to_purchase_and_blocked_statuses() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project, status="ready_to_purchase")
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    assert post(client, _action_url(project, {"id": decision_id}, "approve"), {}).status_code == 200
    requirement.refresh_from_db()
    assert str(requirement.status) == "approved"

    for status in ("on_hold", "cancelled", "ordered"):
        req = _requirement(project, f"Req-{status}", status="researching")
        opt = _option(project, req, f"Opt-{status}")
        did = _propose(client, project, req, opt).json()["id"]
        Requirement.objects.filter(id=req.id).update(status=status)
        resp = post(client, _action_url(project, {"id": did}, "approve"), {})
        assert resp.status_code == 409, (status, resp.content)
        assert str(Decision.objects.get(id=did).state) == "proposed"


@pytest.mark.django_db
def test_approve_rejected_option_rejected() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    ProductOption.objects.filter(id=option.id).update(status="rejected")
    resp = post(client, _action_url(project, {"id": decision_id}, "approve"), {})
    assert resp.status_code == 400, resp.content


# --- Decline / revoke ---
@pytest.mark.django_db
def test_decline_stores_reason_on_row_never_audit() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    resp = post(
        client,
        _action_url(project, {"id": decision_id}, "decline"),
        {"reason": "too expensive secret reason"},
    )
    assert resp.status_code == 200, resp.content
    decision = Decision.objects.get(id=decision_id)
    assert str(decision.state) == "declined"
    assert decision.reason == "too expensive secret reason"
    assert decision.decided_by_id == owner.id
    assert decision.decided_at is not None
    event = AuditEvent.objects.get(project_id=project.id, event_type="decision.declined")
    assert "too expensive" not in str(event.metadata)
    # Decline again -> 409.
    assert (
        post(
            client, _action_url(project, {"id": decision_id}, "decline"), {"reason": "x"}
        ).status_code
        == 409
    )


@pytest.mark.django_db
def test_revoke_returns_to_awaiting_and_shortlists_option() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    post(client, _action_url(project, {"id": decision_id}, "approve"), {})
    resp = post(
        client, _action_url(project, {"id": decision_id}, "revoke"), {"reason": "changed mind"}
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["state"] == "revoked"
    assert resp.json()["reason"] == "changed mind"
    option.refresh_from_db()
    requirement.refresh_from_db()
    assert str(option.status) == "shortlisted"
    assert str(requirement.status) == "awaiting_decision"
    assert (
        AuditEvent.objects.filter(project_id=project.id, event_type="decision.revoked").count() == 1
    )


@pytest.mark.django_db
def test_multi_selection_approve_and_revoke_keeps_approved() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project, allow_multiple_selections=True)
    option_a = _option(project, requirement, "A")
    option_b = _option(project, requirement, "B")
    first_id = _propose(client, project, requirement, option_a).json()["id"]
    second_id = _propose(client, project, requirement, option_b).json()["id"]
    assert Decision.objects.get(id=first_id).is_exclusive is False
    post(client, _action_url(project, {"id": first_id}, "approve"), {})
    post(client, _action_url(project, {"id": second_id}, "approve"), {})
    # Both approved coexist in multi-selection mode; no supersede.
    assert Decision.objects.filter(requirement_id=requirement.id, state="approved").count() == 2
    post(client, _action_url(project, {"id": first_id}, "revoke"), {"reason": "drop A"})
    requirement.refresh_from_db()
    assert str(requirement.status) == "approved"  # other approved remains (M4)


# --- Capability pin (M2) ---
@pytest.mark.django_db
def test_s_editor_without_can_approve_propose_decline_only() -> None:
    owner, project, _client = _setup()
    editor = make_user("editor@example.com", can_create=False)
    add_member(project, editor, Role.EDITOR, can_approve=False)
    editor_client = client_for(editor)
    requirement = _requirement(project)
    option = _option(project, requirement)
    proposed = _propose(editor_client, project, requirement, option)
    assert proposed.status_code == 201, proposed.content
    decision_id = proposed.json()["id"]
    assert (
        post(editor_client, _action_url(project, {"id": decision_id}, "approve"), {}).status_code
        == 403
    )
    assert (
        post(
            editor_client, _action_url(project, {"id": decision_id}, "decline"), {"reason": "no"}
        ).status_code
        == 200
    )
    # Revoke needs an approved decision: approve as owner, revoke as editor -> 403.
    option2 = _option(project, requirement, "B")
    second_id = _propose(editor_client, project, requirement, option2).json()["id"]
    owner_client = client_for(owner)
    assert (
        post(owner_client, _action_url(project, {"id": second_id}, "approve"), {}).status_code
        == 200
    )
    assert (
        post(
            editor_client, _action_url(project, {"id": second_id}, "revoke"), {"reason": "x"}
        ).status_code
        == 403
    )


# --- Hooks/guards (B3/B4/M6/M7) ---
@pytest.mark.django_db
def test_reject_option_auto_declines_proposed_decision() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/options/{option.id}/status/",
        {"to": "rejected", "reason": "unsuitable"},
    )
    assert resp.status_code == 200, resp.content
    decision = Decision.objects.get(id=decision_id)
    assert str(decision.state) == "declined"
    assert decision.decided_by_id == owner.id
    assert (
        AuditEvent.objects.filter(
            project_id=project.id, event_type="decision.declined", target_id=decision_id
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_option_archive_blocked_while_decision_active() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    archive_url = f"/api/v1/projects/{project.id}/options/{option.id}/archive/"
    assert post(client, archive_url, {}).status_code == 409
    post(client, _action_url(project, {"id": decision_id}, "decline"), {"reason": "no"})
    assert post(client, archive_url, {}).status_code == 200


@pytest.mark.django_db
def test_requirement_archive_blocked_while_decision_active() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    archive_url = f"/api/v1/projects/{project.id}/requirements/{requirement.id}/archive/"
    assert post(client, archive_url, {}).status_code == 409
    post(client, _action_url(project, {"id": decision_id}, "decline"), {"reason": "no"})
    assert post(client, archive_url, {}).status_code == 200


@pytest.mark.django_db
def test_allow_multiple_immutable_once_decision_exists() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    # Before any decision: change allowed.
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/",
        {"allow_multiple_selections": True},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    patch(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/",
        {"allow_multiple_selections": False},
        format="json",
    )
    option = _option(project, requirement)
    assert _propose(client, project, requirement, option).status_code == 201
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/",
        {"allow_multiple_selections": True},
        format="json",
    )
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_decision_in_use_fake_guard_blocks_supersede_and_revoke() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option_a = _option(project, requirement, "A")
    option_b = _option(project, requirement, "B")
    first_id = _propose(client, project, requirement, option_a).json()["id"]
    post(client, _action_url(project, {"id": first_id}, "approve"), {})
    second_id = _propose(client, project, requirement, option_b).json()["id"]

    guards.register_decision_in_use_guard(lambda decision: True)
    try:
        resp = post(client, _action_url(project, {"id": second_id}, "approve"), {})
        assert resp.status_code == 409, resp.content
        assert b"decision_in_use" in resp.content
        # No state change.
        assert str(Decision.objects.get(id=first_id).state) == "approved"
        assert str(Decision.objects.get(id=second_id).state) == "proposed"
        resp = post(client, _action_url(project, {"id": first_id}, "revoke"), {"reason": "x"})
        assert resp.status_code == 409
        assert b"decision_in_use" in resp.content
        assert str(Decision.objects.get(id=first_id).state) == "approved"
    finally:
        for fn in guards.registered_decision_in_use_guards():
            guards.unregister_decision_in_use_guard(fn)
    # Default (no guard): supersede succeeds.
    assert post(client, _action_url(project, {"id": second_id}, "approve"), {}).status_code == 200
    assert str(Decision.objects.get(id=first_id).state) == "superseded"


# --- S05 / S02 / S03 / S15 ---
@pytest.mark.django_db
def test_s05_decisions_never_visible_to_external() -> None:
    _owner, project, client = _setup()
    builder = make_user("builder@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER)
    builder_client = client_for(builder)
    requirement = _requirement(project, status="approved")
    option = _option(project, requirement, status="approved")
    decision_id = _propose(client, project, requirement, option).json()["id"]
    assert builder_client.get(_decisions_url(project, requirement)).status_code == 403
    assert (
        builder_client.get(
            f"/api/v1/projects/{project.id}/requirements/{requirement.id}/history/"
        ).status_code
        == 403
    )
    assert (
        post(builder_client, _action_url(project, {"id": decision_id}, "approve"), {}).status_code
        == 403
    )


@pytest.mark.django_db
def test_s02_cross_project_decision_access_denied() -> None:
    _owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign_req = _requirement(other_project, "Foreign")
    foreign_opt = _option(other_project, foreign_req, "ForeignOpt")
    foreign_decision = Decision.objects.create(
        project=other_project,
        requirement=foreign_req,
        option=foreign_opt,
        quantity="1",
        state="proposed",
        is_exclusive=True,
        proposed_by=other_owner,
    )
    assert client.get(_decisions_url(project, foreign_req)).status_code == 404
    assert post(client, _action_url(project, foreign_decision, "approve"), {}).status_code == 404
    assert (
        client.get(
            f"/api/v1/projects/{project.id}/requirements/{foreign_req.id}/history/"
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_s03_cross_project_option_fk_rejected() -> None:
    _owner, project, client = _setup()
    other_owner = make_user("other2@example.com")
    other_project = make_project(other_owner, name="Other2")
    foreign_req = _requirement(other_project, "Foreign")
    foreign_opt = _option(other_project, foreign_req, "ForeignOpt")
    requirement = _requirement(project)
    resp = _propose(client, project, requirement, foreign_opt)
    assert resp.status_code == 400, resp.content
    assert not Decision.objects.filter(project_id=project.id).exists()


@pytest.mark.django_db
def test_s15_decision_note_reason_inert_and_absent_from_audit() -> None:
    _owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    payload = "<script>alert(1)</script>"
    decision_id = _propose(client, project, requirement, option, note=payload).json()["id"]
    post(client, _action_url(project, {"id": decision_id}, "decline"), {"reason": payload})
    decision = Decision.objects.get(id=decision_id)
    assert decision.note == payload  # stored as inert text, rendered as text by UI
    assert decision.reason == payload
    for event in AuditEvent.objects.filter(
        project_id=project.id, event_type__startswith="decision."
    ):
        assert payload not in str(event.metadata)
        assert "alert" not in str(event.metadata)


# --- Timeline + query counts ---
@pytest.mark.django_db
def test_timeline_merged_kinds_and_query_count() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    post(client, _action_url(project, {"id": decision_id}, "approve"), {})
    post(
        client,
        f"/api/v1/projects/{project.id}/comments/",
        {"requirement": str(requirement.id), "body": "timeline comment", "visibility": "internal"},
    )
    resp = client.get(f"/api/v1/projects/{project.id}/requirements/{requirement.id}/history/")
    assert resp.status_code == 200, resp.content
    items = resp.json()
    kinds = [item["kind"] for item in items]
    assert "requirement_status" in kinds
    assert "option_status" in kinds
    assert "decision" in kinds
    assert "comment" in kinds
    created = [item["created_at"] for item in items]
    assert created == sorted(created)

    member = project.memberships.get(user_id=owner.id)
    with CaptureQueriesContext(connection) as ctx:
        selectors.timeline(member, requirement)
    assert len(ctx.captured_queries) <= 4, len(ctx.captured_queries)


@pytest.mark.django_db
def test_query_counts_decisions_list() -> None:
    owner, project, client = _setup()
    requirement = _requirement(project)
    for index in range(3):
        opt = _option(project, requirement, f"Opt{index}")
        _propose(client, project, requirement, opt)
    member = project.memberships.get(user_id=owner.id)
    with CaptureQueriesContext(connection) as ctx:
        list(selectors.visible_to(member, requirement_id=requirement.id))
    assert len(ctx.captured_queries) <= 2


def _sqlite_audit_flush_cleanup() -> None:
    """SQLite-only: empty the audit table so Django's teardown flush (DELETE)
    does not fire the append-only trigger. PostgreSQL flush uses TRUNCATE,
    which does not fire DELETE triggers, so CI/PG needs no cleanup. The
    triggers are recreated immediately; no other test sees them dropped.
    """
    if connection.vendor != "sqlite":
        return
    with connection.cursor() as cursor:
        cursor.execute("DROP TRIGGER IF EXISTS audit_event_no_delete")
        cursor.execute("DROP TRIGGER IF EXISTS audit_event_no_update")
        cursor.execute("DELETE FROM audit_auditevent")
        cursor.execute(
            "CREATE TRIGGER audit_event_no_update BEFORE UPDATE ON audit_auditevent "
            "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END;"
        )
        cursor.execute(
            "CREATE TRIGGER audit_event_no_delete BEFORE DELETE ON audit_auditevent "
            "BEGIN SELECT RAISE(ABORT, 'audit_event is append-only'); END;"
        )


# --- S16 concurrency ---
def _approve_in_thread(
    owner: Any,
    project: Any,
    decision_id: Any,
    results: list[int],
    barrier: threading.Barrier,
) -> None:
    """Approve once, released simultaneously with the racing thread.

    No retry loop (review M-2): any OperationalError/deadlock is recorded
    as 500 and fails the strict assertions in the caller.
    """
    from django.db import connection as thread_connection

    try:
        barrier.wait(timeout=10)
        services.approve_decision(owner, project, Decision.objects.get(id=decision_id))
        results.append(200)
    except Exception as exc:  # noqa: BLE001 - recorded as its HTTP-ish code
        results.append(getattr(exc, "status_code", 500))
    finally:
        # Closing thread connections is required on PostgreSQL; on the
        # shared-memory SQLite test DB it breaks Django's teardown flush.
        if thread_connection.vendor != "sqlite":
            thread_connection.close()


def _reject_option_in_thread(
    owner: Any,
    project: Any,
    option_id: Any,
    results: list[int],
    barrier: threading.Barrier,
) -> None:
    """Reject an option once, released simultaneously with the racer."""
    from django.db import connection as thread_connection

    try:
        barrier.wait(timeout=10)
        change_option_status(
            owner, project, ProductOption.objects.get(id=option_id), "rejected", "race"
        )
        results.append(200)
    except Exception as exc:  # noqa: BLE001 - recorded as its HTTP-ish code
        results.append(getattr(exc, "status_code", 500))
    finally:
        if thread_connection.vendor != "sqlite":
            thread_connection.close()


@pytest.mark.django_db(transaction=True)
def test_s16_concurrent_approvals_leave_one_approved() -> None:
    """Two different proposed decisions raced: exactly one approved remains.

    Both threads are released by one barrier and neither retries (M-2).
    On PostgreSQL the requirement row lock serializes the approvals: the
    second either supersedes the first ([200, 200]) or 409s ([200, 409]);
    a 500 (e.g. deadlock) fails. Skipped on SQLite: it has no
    select_for_update row locks, so concurrent writers surface
    database-is-locked OperationalErrors (recorded 500) instead of the
    serialized 200/409 outcomes asserted here — same honest skip as the
    same-decision and reject-vs-approve races below; all run on
    PostgreSQL in CI.
    """
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner, project, client = _setup()
    requirement = _requirement(project)
    option_a = _option(project, requirement, "A")
    option_b = _option(project, requirement, "B")
    first_id = _propose(client, project, requirement, option_a).json()["id"]
    second_id = _propose(client, project, requirement, option_b).json()["id"]

    results: list[int] = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_approve_in_thread, args=(owner, project, first_id, results, barrier)
        ),
        threading.Thread(
            target=_approve_in_thread, args=(owner, project, second_id, results, barrier)
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), results
    assert sorted(results) in ([200, 200], [200, 409]), results
    assert 500 not in results, results
    approved = Decision.objects.filter(requirement_id=requirement.id, state="approved")
    assert approved.count() == 1, (results, list(Decision.objects.values_list("state", flat=True)))
    _sqlite_audit_flush_cleanup()


@pytest.mark.django_db(transaction=True)
def test_s16_same_decision_twice_one_wins() -> None:
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]
    results: list[int] = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_approve_in_thread, args=(owner, project, decision_id, results, barrier)
        ),
        threading.Thread(
            target=_approve_in_thread, args=(owner, project, decision_id, results, barrier)
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), results
    assert sorted(results) == [200, 409], results
    assert Decision.objects.filter(id=decision_id, state="approved").exists()
    _sqlite_audit_flush_cleanup()


@pytest.mark.django_db(transaction=True)
def test_s16_reject_vs_approve_race_no_deadlock() -> None:
    """Reject-vs-approve race on one option/decision (review M-1).

    Both paths must take locks in requirement -> decision -> option order,
    so on PostgreSQL they serialize instead of deadlocking: exactly one
    wins (200) and the other 409s, with consistent final states. Skipped
    on SQLite, which has no select_for_update row locks (same reason as
    the same-decision race above); it runs on PostgreSQL in CI.
    """
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner, project, client = _setup()
    requirement = _requirement(project)
    option = _option(project, requirement)
    decision_id = _propose(client, project, requirement, option).json()["id"]

    approve_results: list[int] = []
    reject_results: list[int] = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_approve_in_thread,
            args=(owner, project, decision_id, approve_results, barrier),
        ),
        threading.Thread(
            target=_reject_option_in_thread,
            args=(owner, project, option.id, reject_results, barrier),
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), (approve_results, reject_results)
    combined = sorted([*approve_results, *reject_results])
    assert combined == [200, 409], (approve_results, reject_results)
    decision = Decision.objects.get(id=decision_id)
    option.refresh_from_db()
    if approve_results == [200]:
        assert str(decision.state) == "approved"
        assert str(option.status) == "approved"
    else:
        assert reject_results == [200]
        assert str(decision.state) == "declined"
        assert str(option.status) == "rejected"
    _sqlite_audit_flush_cleanup()

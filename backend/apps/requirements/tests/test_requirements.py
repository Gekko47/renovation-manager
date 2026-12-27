"""Phase 3 requirements: transitions (169 pairs), CRUD, seeding, guards."""

from collections.abc import Iterator
from typing import Any

import pytest
from django.apps import apps
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.accounts.tests.helpers import csrf_token, post
from apps.audit.models import AuditEvent
from apps.projects.services import Conflict
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements import services, workflow
from apps.requirements.models import (
    Category,
    CategoryKind,
    Requirement,
    RequirementStatusEvent,
    Room,
)
from apps.requirements.tests.helpers import first_category, make_requirement, make_room


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


# --- Seeding ---
@pytest.mark.django_db
def test_new_project_gets_one_type_of_every_kind_in_order() -> None:
    _owner, project, _client = _setup()
    names = list(
        Category.objects.filter(project=project)
        .order_by("sort_order")
        .values_list("name", flat=True)
    )
    assert names == services.DEFAULT_CATEGORIES
    kinds = Category.objects.filter(project=project).order_by("sort_order")
    assert [category.kind for category in kinds] == CategoryKind.values


@pytest.mark.django_db
def test_seed_hook_idempotent() -> None:
    _owner, project, _client = _setup()
    services.seed_default_categories(project, _owner)
    services.seed_default_categories(project, _owner)
    assert Category.objects.filter(project=project).count() == len(CategoryKind)


# --- Transitions: every ordered pair of 13 statuses (169) ---
# F2 (review fix): INDEPENDENT literal oracle transcribed from the plan
# section 4.3 transition table (docs/IMPLEMENTATION_PLAN.md lines 399-409).
# This table deliberately does NOT import or derive from
# workflow.MANUAL_TRANSITIONS / workflow.is_manual_transition_allowed(), so
# the test fails if workflow.py drifts from the plan. Manual pairs only;
# system-only targets (e.g. -> approved from the pre-decision group,
# -> ordered, -> partially_delivered/delivered) are expected-rejected.
# on_hold/cancelled are dynamic: they may only restore to
# status_before_pause, which this test sets to "researching" explicitly.
EXPECTED_ALL_STATUSES = (
    "to_research",
    "researching",
    "options_available",
    "shortlisted",
    "awaiting_decision",
    "approved",
    "ready_to_purchase",
    "ordered",
    "partially_delivered",
    "delivered",
    "installed",
    "on_hold",
    "cancelled",
)
EXPECTED_MANUAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "to_research": (
        "researching",
        "options_available",
        "shortlisted",
        "awaiting_decision",
        "on_hold",
        "cancelled",
    ),
    "researching": (
        "to_research",
        "options_available",
        "shortlisted",
        "awaiting_decision",
        "on_hold",
        "cancelled",
    ),
    "options_available": (
        "to_research",
        "researching",
        "shortlisted",
        "awaiting_decision",
        "on_hold",
        "cancelled",
    ),
    "shortlisted": (
        "to_research",
        "researching",
        "options_available",
        "awaiting_decision",
        "on_hold",
        "cancelled",
    ),
    "awaiting_decision": (
        "to_research",
        "researching",
        "options_available",
        "shortlisted",
        "on_hold",
        "cancelled",
    ),
    "approved": ("ready_to_purchase", "on_hold", "cancelled"),
    "ready_to_purchase": ("approved", "on_hold", "cancelled"),
    # Plan conditions this on "no active order lines"; Phase 3 has no
    # purchasing app and the speculative lookup was removed (F7), so the
    # table alone governs: on_hold/cancelled allowed.
    "ordered": ("on_hold", "cancelled"),
    "partially_delivered": (),
    "delivered": ("installed",),
    "installed": ("delivered",),
    # Dynamic restore handled explicitly below (status_before_pause).
    "on_hold": ("researching",),
    "cancelled": ("researching",),
}
EXPECTED_PAUSE_STATUSES = {"on_hold", "cancelled"}


@pytest.mark.django_db
def test_all_169_ordered_pairs() -> None:
    owner, project, _client = _setup()
    req = make_requirement(project)
    # The literal status list must cover exactly the plan's 13 statuses.
    assert set(EXPECTED_MANUAL_TRANSITIONS) == set(EXPECTED_ALL_STATUSES)
    assert len(EXPECTED_ALL_STATUSES) == 13
    allowed_count = 0
    for from_status in EXPECTED_ALL_STATUSES:
        for to_status in EXPECTED_ALL_STATUSES:
            before = "researching" if from_status in EXPECTED_PAUSE_STATUSES else None
            Requirement.objects.filter(id=req.id).update(
                status=from_status, status_before_pause=before, archived_at=None
            )
            req.refresh_from_db()
            expected_allowed = to_status in EXPECTED_MANUAL_TRANSITIONS[from_status]
            events_before = RequirementStatusEvent.objects.filter(requirement=req).count()
            try:
                services.transition_requirement(owner, project, req, to_status, reason="why not")
            except workflow.InvalidTransition:
                assert not expected_allowed, f"{from_status}->{to_status} should be allowed"
                req.refresh_from_db()
                assert req.status == from_status
            else:
                assert expected_allowed, f"{from_status}->{to_status} should be rejected"
                allowed_count += 1
                req.refresh_from_db()
                assert req.status == to_status
                assert (
                    RequirementStatusEvent.objects.filter(requirement=req).count()
                    == events_before + 1
                )
                if to_status in EXPECTED_PAUSE_STATUSES:
                    assert req.status_before_pause == from_status
                if from_status in EXPECTED_PAUSE_STATUSES:
                    assert req.status_before_pause is None
    # 5 pre-decision x 6 + approved 3 + ready_to_purchase 3 + ordered 2
    # + delivered 1 + installed 1 + on_hold 1 + cancelled 1 = 42.
    assert allowed_count == 42


@pytest.mark.django_db
def test_pause_restore_null_before_pause_rejected_and_archived_rejected() -> None:
    owner, project, _client = _setup()
    req = make_requirement(project)
    Requirement.objects.filter(id=req.id).update(status="on_hold", status_before_pause=None)
    req.refresh_from_db()
    with pytest.raises(workflow.InvalidTransition):
        services.transition_requirement(owner, project, req, "researching")
    Requirement.objects.filter(id=req.id).update(status="researching", archived_at=req.created_at)
    req.refresh_from_db()
    with pytest.raises(workflow.InvalidTransition):
        services.transition_requirement(owner, project, req, "shortlisted")


@pytest.mark.django_db
def test_transition_api_reason_on_event_not_in_audit() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/transition/",
        {"to": "researching", "reason": "secret reason text"},
    )
    assert resp.status_code == 200, resp.content
    event = RequirementStatusEvent.objects.get(requirement=req)
    assert event.reason == "secret reason text"
    audit = AuditEvent.objects.filter(
        project_id=project.id, event_type="requirement.status_changed"
    ).latest("created_at")
    assert audit.metadata == {"from_status": "to_research", "to_status": "researching"}
    assert "secret reason" not in str(audit.metadata)


@pytest.mark.django_db
def test_transition_api_invalid_is_409_invalid_transition() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/transition/",
        {"to": "approved"},
    )
    assert resp.status_code == 409, resp.content
    assert resp.json()["error"]["code"] == "invalid_transition"


# --- CRUD / validation ---
@pytest.mark.django_db
def test_category_duplicate_case_insensitive_400_and_restore_collision_409() -> None:
    _owner, project, client = _setup()
    resp = post(client, f"/api/v1/projects/{project.id}/categories/", {"name": "flooring"})
    assert resp.status_code == 400, resp.content
    cat = Category.objects.create(project=project, name="TempCat")
    post(client, f"/api/v1/projects/{project.id}/categories/{cat.id}/archive/", {})
    Category.objects.create(project=project, name="tempcat")
    resp = post(client, f"/api/v1/projects/{project.id}/categories/{cat.id}/restore/", {})
    assert resp.status_code == 409, resp.content


@pytest.mark.django_db
def test_room_level_max_40_and_requirement_validation() -> None:
    _owner, project, client = _setup()
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/rooms/",
        {"name": "R", "room_type": "kitchen", "level": "x" * 41},
    )
    assert resp.status_code == 400, resp.content
    cat = first_category(project)
    base = f"/api/v1/projects/{project.id}/requirements/"
    assert (
        post(client, base, {"category": str(cat.id), "name": "X", "quantity": "0"}).status_code
        == 400
    )
    assert (
        post(
            client,
            base,
            {"category": str(cat.id), "name": "X", "quantity": "1", "estimated_unit_cost": "-1"},
        ).status_code
        == 400
    )
    assert post(client, base, {"name": "X", "quantity": "1"}).status_code == 400
    assert (
        post(
            client, base, {"category": str(cat.id), "name": "X", "quantity": "1", "unit": "bogus"}
        ).status_code
        == 400
    )
    ok = post(
        client,
        base,
        {"category": str(cat.id), "name": "X", "quantity": "2.5", "estimated_unit_cost": "10.5000"},
    )
    assert ok.status_code == 201, ok.content
    assert ok.json()["quantity"] == "2.500"


@pytest.mark.django_db
def test_archive_restore_and_archived_fk_rejected() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    resp = post(client, f"/api/v1/projects/{project.id}/rooms/{room.id}/archive/", {})
    assert resp.status_code == 200 and resp.json()["archived_at"]
    cat = first_category(project)
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/",
        {"room": str(room.id), "category": str(cat.id), "name": "X", "quantity": "1"},
    )
    assert resp.status_code == 400, resp.content
    resp = post(client, f"/api/v1/projects/{project.id}/rooms/{room.id}/restore/", {})
    assert resp.status_code == 200 and resp.json()["archived_at"] is None


@pytest.mark.django_db
def test_requirement_patch_and_history() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/",
        {"name": "New name", "quantity": "3"},
        format="json",
    )
    assert resp.status_code == 200 and resp.json()["name"] == "New name"
    post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/transition/",
        {"to": "researching"},
    )
    hist = client.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/history/")
    assert hist.status_code == 200
    assert len(hist.json()) == 1 and hist.json()[0]["to_status"] == "researching"
    assert hist.json()[0]["kind"] == "requirement_status"  # ADR 0021 B1 unified timeline


@pytest.mark.django_db
def test_search_never_matches_internal_notes_and_filters() -> None:
    _owner, project, client = _setup()
    make_requirement(
        project, name="Alpha", description="visible words", internal_notes="hiddenneedle"
    )
    base = f"/api/v1/projects/{project.id}/requirements/"
    assert client.get(base + "?search=hiddenneedle").json()["count"] == 0
    assert client.get(base + "?search=visible").json()["count"] == 1
    assert client.get(base + "?search=Alpha").json()["count"] == 1


@pytest.mark.django_db
def test_archive_guard_registry_blocks_then_unregister_allows() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)

    def guard(requirement: Any) -> str:
        return "blocked by guard"

    workflow.register_archive_guard(guard)
    try:
        resp = post(client, f"/api/v1/projects/{project.id}/requirements/{req.id}/archive/", {})
        assert resp.status_code == 409, resp.content
    finally:
        workflow.unregister_archive_guard(guard)
    resp = post(client, f"/api/v1/projects/{project.id}/requirements/{req.id}/archive/", {})
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_requirements_list_query_count_bounded() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    for i in range(5):
        make_requirement(project, name=f"R{i}", room=room)
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(f"/api/v1/projects/{project.id}/requirements/")
    assert resp.status_code == 200
    assert resp.json()["count"] == 5
    assert len(ctx.captured_queries) <= 12, len(ctx.captured_queries)


@pytest.mark.django_db
def test_dashboard_counts_zero_statuses_and_no_room_bucket() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    make_requirement(project, name="A", room=room)
    make_requirement(project, name="B")
    Requirement.objects.filter(name="B").update(status="approved")
    resp = client.get(f"/api/v1/projects/{project.id}/dashboard/")
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert set(data["by_status"]) == set(workflow.ALL_STATUSES)
    assert data["by_status"]["to_research"] == 1
    assert data["by_status"]["approved"] == 1
    assert data["by_status"]["installed"] == 0
    buckets = {b["room_name"]: b["count"] for b in data["by_room"]}
    assert buckets["Kitchen"] == 1 and buckets["No room"] == 1
    no_room = next(b for b in data["by_room"] if b["room_id"] is None)
    assert (no_room["total"], no_room["decided"], no_room["needs_decision"]) == (1, 1, 0)
    assert "recent_audit_events" in data  # owner has audit.view


@pytest.mark.django_db
def test_dashboard_room_progress_ignores_cancelled_and_covers_every_status() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    for status in workflow.ALL_STATUSES:
        make_requirement(project, name=status, room=room, status=status)
    data = client.get(f"/api/v1/projects/{project.id}/dashboard/").json()
    assert data["by_room"] == [
        {
            "room_id": str(room.id),
            "room_name": "Kitchen",
            "count": 13,
            "total": 12,
            "decided": 6,
            "needs_decision": 3,
        }
    ]


@pytest.mark.django_db
def test_dashboard_counts_an_item_once_however_many_alternatives_it_has() -> None:
    _owner, project, client = _setup()
    product_option = apps.get_model("products", "ProductOption")
    second = make_room(project, name="Attic", sort_order=2)
    first = make_room(project, name="Kitchen", sort_order=1)
    item = make_requirement(project, name="Tiles", room=first, status="options_available")
    make_requirement(project, name="Lamp", room=second, status="to_research")
    for name in ("White", "Green", "Grey"):
        product_option.objects.create(project=project, requirement=item, name=name)
    data = client.get(f"/api/v1/projects/{project.id}/dashboard/").json()
    assert data["by_status"]["options_available"] == 1
    # Rooms come in the order the household gave them.
    assert [row["room_name"] for row in data["by_room"]] == ["Kitchen", "Attic"]
    kitchen = data["by_room"][0]
    assert (kitchen["count"], kitchen["total"], kitchen["needs_decision"]) == (1, 1, 1)


@pytest.mark.django_db
def test_requirements_unassigned_filter() -> None:
    _owner, project, client = _setup()
    make_requirement(project, name="Placed", room=make_room(project))
    make_requirement(project, name="Loose")
    url = f"/api/v1/projects/{project.id}/requirements/"
    names = {
        value: [r["name"] for r in client.get(url, {"unassigned": value}).json()["results"]]
        for value in ("true", "false")
    }
    assert names == {"true": ["Loose"], "false": ["Placed"]}


# --- F1: archived retrieve/restore reachable (review fix) ---
@pytest.mark.django_db
def test_f1_archived_requirement_retrieve_and_restore_flow() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    assert (
        post(
            client, f"/api/v1/projects/{project.id}/requirements/{req.id}/archive/", {}
        ).status_code
        == 200
    )
    # List still excludes archived by default.
    assert client.get(f"/api/v1/projects/{project.id}/requirements/").json()["count"] == 0
    # Detail retrieve of the archived requirement succeeds (no ?archived flag).
    detail = client.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/")
    assert detail.status_code == 200, detail.content
    assert detail.json()["archived_at"]
    restored = post(client, f"/api/v1/projects/{project.id}/requirements/{req.id}/restore/", {})
    assert restored.status_code == 200, restored.content
    assert restored.json()["archived_at"] is None
    assert client.get(f"/api/v1/projects/{project.id}/requirements/").json()["count"] == 1


@pytest.mark.django_db
def test_f1_archived_room_and_category_retrieve_and_restore_flow() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    assert (
        post(client, f"/api/v1/projects/{project.id}/rooms/{room.id}/archive/", {}).status_code
        == 200
    )
    detail = client.get(f"/api/v1/projects/{project.id}/rooms/{room.id}/")
    assert detail.status_code == 200, detail.content
    assert detail.json()["archived_at"]
    restored = post(client, f"/api/v1/projects/{project.id}/rooms/{room.id}/restore/", {})
    assert restored.status_code == 200 and restored.json()["archived_at"] is None
    cat = Category.objects.create(project=project, name="ArchCat")
    assert (
        post(client, f"/api/v1/projects/{project.id}/categories/{cat.id}/archive/", {}).status_code
        == 200
    )
    detail = client.get(f"/api/v1/projects/{project.id}/categories/{cat.id}/")
    assert detail.status_code == 200, detail.content
    assert detail.json()["archived_at"]
    restored = post(client, f"/api/v1/projects/{project.id}/categories/{cat.id}/restore/", {})
    assert restored.status_code == 200 and restored.json()["archived_at"] is None


@pytest.mark.django_db
def test_f1_archived_items_invisible_to_external_members() -> None:
    _owner, project, _client = _setup()
    builder = make_user("builder-f1@example.com")
    add_member(project, builder, "builder")
    bclient = client_for(builder)
    room = make_room(project)
    req = make_requirement(project, room=room, status="approved")
    # Control: non-archived approved requirement + room visible to builder.
    assert bclient.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/").status_code == 200
    assert bclient.get(f"/api/v1/projects/{project.id}/rooms/{room.id}/").status_code == 200
    Requirement.objects.filter(id=req.id).update(archived_at=project.created_at)
    Room.objects.filter(id=room.id).update(archived_at=project.created_at)
    # Archived detail is hidden (404) for external members, per selectors.
    assert bclient.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/").status_code == 404
    assert bclient.get(f"/api/v1/projects/{project.id}/rooms/{room.id}/").status_code == 404


# --- F3: dashboard query count bounded (two grouped aggregates) ---
@pytest.mark.django_db
def test_f3_dashboard_query_count_bounded() -> None:
    _owner, project, client = _setup()
    room = make_room(project)
    for i in range(5):
        make_requirement(project, name=f"D{i}", room=room)
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(f"/api/v1/projects/{project.id}/dashboard/")
    assert resp.status_code == 200, resp.content
    # dashboard_counts() runs exactly two grouped aggregate queries
    # (by status, by room); plus membership/project/audit reads. The
    # dashboard endpoint carries no budget block (Phase 10 MAJOR-3 option b:
    # the frontend budget block fetches the summary endpoint separately),
    # so no budget queries run here. Bounded well below any per-row N+1.
    assert len(ctx.captured_queries) <= 20, len(ctx.captured_queries)


# --- F5: restore services honour archived-project guard ---
@pytest.mark.django_db
def test_f5_restore_blocked_when_project_archived() -> None:
    owner, project, client = _setup()
    room = make_room(project)
    req = make_requirement(project)
    cat = Category.objects.create(project=project, name="GuardCat")
    for obj, kind in ((room, "rooms"), (req, "requirements"), (cat, "categories")):
        assert (
            post(client, f"/api/v1/projects/{project.id}/{kind}/{obj.id}/archive/", {}).status_code
            == 200
        )
    from apps.projects.models import Project as ProjectModel

    ProjectModel.objects.filter(id=project.id).update(status="archived")
    project.refresh_from_db()
    assert project.is_archived
    for obj, kind in ((room, "rooms"), (req, "requirements"), (cat, "categories")):
        resp = post(client, f"/api/v1/projects/{project.id}/{kind}/{obj.id}/restore/", {})
        assert resp.status_code == 409, (kind, resp.content)


# --- F6: category rename/restore race maps IntegrityError to 409 ---
@pytest.mark.django_db
def test_f6_category_update_race_conflict_not_500() -> None:
    owner, project, _client = _setup()
    target = Category.objects.create(project=project, name="RaceTarget")
    Category.objects.create(project=project, name="TakenName")
    original = services._category_name_taken  # noqa: SLF001 - race simulation
    services._category_name_taken = lambda *a, **k: False
    try:
        with pytest.raises(Conflict):
            services.update_category(owner, project, target, {"name": "takenname"})
    finally:
        services._category_name_taken = original
    target.refresh_from_db()
    assert target.name == "RaceTarget"


@pytest.mark.django_db
def test_f6_category_restore_race_conflict_not_500() -> None:
    owner, project, _client = _setup()
    archived = Category.objects.create(project=project, name="RaceRestore")
    Category.objects.filter(id=archived.id).update(archived_at=project.created_at)
    Category.objects.create(project=project, name="racerestore")
    archived.refresh_from_db()
    original = services._category_name_taken  # noqa: SLF001 - race simulation
    services._category_name_taken = lambda *a, **k: False
    try:
        with pytest.raises(Conflict):
            services.restore_category(owner, project, archived)
    finally:
        services._category_name_taken = original
    archived.refresh_from_db()
    assert archived.archived_at is not None


# --- F4: backfill migration (forward, idempotent, safe reverse) ---
EXPECTED_DEFAULT_CATEGORIES = [
    "Flooring",
    "Lighting",
    "Electrical",
    "Plumbing",
    "Heating and ventilation",
    "Kitchen",
    "Bathroom",
    "Tiling",
    "Doors and ironmongery",
    "Windows",
    "Paint and finishes",
    "Joinery and storage",
    "Appliances",
    "Fixtures and fittings",
    "External and landscaping",
    "Other",
]


@pytest.mark.django_db(transaction=True)
def test_f4_backfill_migration_seeds_pre_phase3_project_idempotently() -> None:
    from django.db.migrations.executor import MigrationExecutor

    owner = make_user("migrator@example.com")
    executor = MigrationExecutor(connection)
    try:
        executor.migrate([("requirements", "0001_initial")])
        executor.loader.build_graph()
        old_apps = executor.loader.project_state([("requirements", "0001_initial")]).apps
        OldProject = old_apps.get_model("projects", "Project")
        OldCategory = old_apps.get_model("requirements", "Category")
        legacy = OldProject.objects.create(name="Legacy", created_by_id=owner.id)
        # A user-created category sharing a default name must survive and
        # must not be duplicated by the backfill.
        OldCategory.objects.create(project_id=legacy.id, name="MyCustom", sort_order=99)
        executor.loader.build_graph()
        executor.migrate([("requirements", "0002_backfill_default_categories")])
        executor.loader.build_graph()
        new_apps = executor.loader.project_state(
            [("requirements", "0002_backfill_default_categories")]
        ).apps
        NewCategory = new_apps.get_model("requirements", "Category")
        names = list(
            NewCategory.objects.filter(project_id=legacy.id, archived_at__isnull=True)
            .exclude(name="MyCustom")
            .order_by("sort_order")
            .values_list("name", flat=True)
        )
        assert names == EXPECTED_DEFAULT_CATEGORIES
        assert NewCategory.objects.filter(project_id=legacy.id).count() == 17
        # Reverse is a no-op (F4): nothing is deleted across projects.
        executor.loader.build_graph()
        executor.migrate([("requirements", "0001_initial")])
        executor.loader.build_graph()
        assert NewCategory.objects.filter(project_id=legacy.id).count() == 17
        assert NewCategory.objects.filter(project_id=legacy.id, name="MyCustom").exists()
        # Forward again: idempotent, still exactly the 16 defaults + custom.
        executor.migrate([("requirements", "0002_backfill_default_categories")])
        executor.loader.build_graph()
        assert NewCategory.objects.filter(project_id=legacy.id).count() == 17
        names = list(
            NewCategory.objects.filter(project_id=legacy.id, archived_at__isnull=True)
            .exclude(name="MyCustom")
            .order_by("sort_order")
            .values_list("name", flat=True)
        )
        assert names == EXPECTED_DEFAULT_CATEGORIES
    finally:
        MigrationExecutor(connection).migrate([("requirements", "0004_category_kinds")])


# --- ADR 0071: kinds for existing types ---
@pytest.mark.django_db(transaction=True)
def test_existing_types_get_a_kind_and_nothing_is_renamed() -> None:
    from django.db.migrations.executor import MigrationExecutor

    owner = make_user("kinds@example.com")
    before = [("requirements", "0003_room_first")]
    after = [("requirements", "0004_category_kinds")]
    executor = MigrationExecutor(connection)
    try:
        executor.migrate(before)
        executor.loader.build_graph()
        old = executor.loader.project_state(before).apps
        project = old.get_model("projects", "Project").objects.create(
            name="Legacy", created_by_id=owner.id
        )
        OldCategory = old.get_model("requirements", "Category")
        for index, name in enumerate([*EXPECTED_DEFAULT_CATEGORIES, "Garden shed"]):
            OldCategory.objects.create(project_id=project.id, name=name, sort_order=index)
        OldCategory.objects.create(
            project_id=project.id, name="Bed", archived_at="2026-01-01T00:00:00Z"
        )
        executor.migrate(after)
        found = {c.name: c for c in Category.objects.filter(project_id=project.id)}
        assert {*EXPECTED_DEFAULT_CATEGORIES, "Garden shed"} <= set(found)
        assert {
            name: found[name].kind for name in ("Tiling", "Electrical", "Kitchen", "Garden shed")
        } == {
            "Tiling": "tiles",
            "Electrical": "sockets",
            "Kitchen": "other",
            "Garden shed": "other",
        }
        assert found["Kitchen units"].kind == "units" and found["Toilet"].kind == "toilet"
        # One of each kind is enough, and a type that was archived stays away.
        assert "Tiles" not in found
        assert Category.objects.filter(project_id=project.id, name="Bed").count() == 1
        count = Category.objects.filter(project_id=project.id).count()
        MigrationExecutor(connection).migrate(before)
        MigrationExecutor(connection).migrate(after)
        assert Category.objects.filter(project_id=project.id).count() == count
    finally:
        MigrationExecutor(connection).migrate(after)


@pytest.mark.django_db
def test_an_item_sent_twice_with_the_same_key_is_made_once() -> None:
    owner = make_user("twice@example.com")
    project = make_project(owner)
    room = make_room(project)
    category = Category.objects.filter(project=project, kind="flooring").get()
    body = {"room": str(room.id), "category": str(category.id), "quantity": "1"}
    client = client_for(owner)
    url = f"/api/v1/projects/{project.id}/requirements/"
    first, again = (
        client.post(
            url,
            body,
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="c:item",
        )
        for _ in range(2)
    )
    assert (first.status_code, again.status_code) == (201, 201), first.content
    assert first.json()["id"] == again.json()["id"]
    assert Requirement.objects.filter(project=project).count() == 1

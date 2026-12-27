"""S05 full sweep (Phase 12, ADR 0025): builder/viewer x every flag combination.

One rich project fixture; for each of the 16 external actors (2 roles x
can_view_prices/can_view_budget/can_view_orders) assert per-flag status codes
and response-body sentinel absence across every GET route family (projects
list, member detail, invitations list/detail, audit events, supplier/category
detail, asset detail/content, priced revision CSV, budget-summary/requirements/
comparison reports), plus a verb sweep proving viewer is strictly read-only
and builder cannot approve/reject or write catalog/orders/budget/members.
Complements (does not replace) the S04 status matrix in test_permission_matrix.py.
"""

from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.budgets.models import BudgetAllocation
from apps.comments.models import Comment
from apps.decisions.models import Decision
from apps.exports.models import ScheduleRevision
from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import make_png_bytes
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects import services as project_services
from apps.projects.models import Invitation, Membership, Role
from apps.projects.serializers import MembershipSerializer
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier, SupplierBranch
from apps.visits.models import SupplierVisit

INT_NOTES = "SENTINEL-INTERNAL-NOTES-7f3a"
CAND_REQ = "SENTINEL-CANDIDATE-REQ"
REJ_OPT = "SENTINEL-REJECTED-OPTION"
CAND_OPT = "SENTINEL-CANDIDATE-OPTION"
DRAFT_OPT = "SENTINEL-DRAFT-OPTION"
INT_ASSET = "SENTINEL-INTERNAL-ASSET"
SHARED_ASSET = "SENTINEL-SHARED-ASSET"
INT_COMMENT = "SENTINEL-INTERNAL-COMMENT"
SHARED_COMMENT = "SENTINEL-SHARED-COMMENT"
INVITE_EMAIL = "sentinel-invite@example.com"
PRICE = "9876.54"
EST_COST = "7777.77"
BUDGET_AMT = "55555.55"
OWNER_EMAIL = "sweep-owner@example.com"
OWNER_NAME = "SweepOwnerName"

ALWAYS_ABSENT = [
    INT_NOTES,
    CAND_REQ,
    REJ_OPT,
    CAND_OPT,
    DRAFT_OPT,
    INT_ASSET,
    INT_COMMENT,
    EST_COST,
    OWNER_EMAIL,
    INVITE_EMAIL,
]


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _rich_project() -> dict[str, Any]:
    owner = make_user(OWNER_EMAIL)
    project = make_project(owner)
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    room = Room.objects.create(
        project=project, name="SweepRoom", room_type="kitchen", internal_notes=INT_NOTES
    )
    req = Requirement.objects.create(
        project=project,
        category=category,
        room=room,
        name="SweepApprovedReq",
        quantity="2",
        status="approved",
        estimated_unit_cost=EST_COST,
        internal_notes=INT_NOTES,
    )
    cand_req = Requirement.objects.create(
        project=project,
        category=category,
        room=room,
        name=CAND_REQ,
        quantity="1",
        status="candidate",
    )
    supplier = Supplier.objects.create(
        project=project, name="SweepSupplier", supplier_type="retailer", internal_notes=INT_NOTES
    )
    branch = SupplierBranch.objects.create(
        project=project, supplier=supplier, name="SweepBranch", internal_notes=INT_NOTES
    )
    approved = ProductOption.objects.create(
        project=project,
        requirement=req,
        name="SweepApprovedOption",
        status="approved",
        internal_notes=INT_NOTES,
    )
    rejected = ProductOption.objects.create(
        project=project, requirement=req, name=REJ_OPT, status="rejected"
    )
    candidate = ProductOption.objects.create(
        project=project, requirement=req, name=CAND_OPT, status="candidate"
    )
    draft = ProductOption.objects.create(
        project=project, requirement=None, is_draft=True, name=DRAFT_OPT
    )
    offer = Offer.objects.create(project=project, option=approved, supplier=supplier, branch=branch)
    approved.preferred_offer = offer
    approved.save(update_fields=["preferred_offer", "updated_at"])
    OfferPrice.objects.create(
        project=project,
        offer=offer,
        amount="9876.5400",
        currency="GBP",
        tax_basis="inclusive",
        captured_on="2026-01-01",
        created_by=owner,
    )
    visit = SupplierVisit.objects.create(
        project=project,
        supplier=supplier,
        branch=branch,
        visited_on="2026-01-15",
        visited_by=owner,
        internal_notes=INT_NOTES,
    )
    proposed = Decision.objects.create(
        project=project,
        requirement=req,
        option=candidate,
        quantity="1",
        state="proposed",
        is_exclusive=True,
        proposed_by=owner,
    )
    approved_decision = Decision.objects.create(
        project=project,
        requirement=req,
        option=approved,
        quantity="2",
        state="approved",
        is_exclusive=False,
        proposed_by=owner,
        decided_by=owner,
    )
    Comment.objects.create(
        project=project, requirement=req, author=owner, body=INT_COMMENT, visibility="internal"
    )
    Comment.objects.create(
        project=project, requirement=req, author=owner, body=SHARED_COMMENT, visibility="shared"
    )
    storage = get_media_storage()
    storage.save("assets/sweep/original.png", ContentFile(make_png_bytes()))
    shared_asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        label=SHARED_ASSET,
        content_type="image/png",
        size_bytes=10,
        sha256="e" * 64,
        status="ready",
        visibility="shared",
        storage_key="assets/sweep/original.png",
        uploaded_by=owner,
    )
    internal_asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        label=INT_ASSET,
        content_type="image/png",
        size_bytes=10,
        sha256="f" * 64,
        status="ready",
        visibility="internal",
        storage_key="assets/sweep/original.png",
        uploaded_by=owner,
    )
    owner.display_name = OWNER_NAME
    owner.save(update_fields=["display_name"])
    owner_membership = Membership.objects.get(project=project, user=owner)
    invitation, _plain = project_services.create_invitation(
        owner,
        project,
        {"email": INVITE_EMAIL, "role": Role.BUILDER},
        "",
    )
    audit_event = AuditEvent.objects.filter(project_id=project.id).order_by("created_at").first()
    assert audit_event is not None
    order = PurchaseOrder.objects.create(
        project=project,
        supplier=supplier,
        reference="PO-SWEEP-1",
        status="ordered",
        created_by=owner,
    )
    PurchaseOrderLine.objects.create(
        project=project,
        order=order,
        decision=approved_decision,
        requirement=req,
        offer=offer,
        quantity="2",
        unit_price="9876.5400",
        currency="GBP",
        tax_basis="inclusive",
        tax_rate="20.00",
        product_snapshot={"schema_version": 1},
    )
    BudgetAllocation.objects.create(
        project=project, scope="project", amount=BUDGET_AMT, updated_by=owner
    )

    def _revision(number: int, *, shared: bool, priced: bool) -> ScheduleRevision:
        pdf = MediaAsset.objects.create(
            project=project,
            kind="schedule_export",
            label=f"Sweep PDF {number}",
            content_type="application/pdf",
            size_bytes=10,
            sha256=f"{number}" * 64,
            status="ready",
            storage_key="assets/sweep/original.png",
            uploaded_by=owner,
        )
        csv_asset = MediaAsset.objects.create(
            project=project,
            kind="schedule_export",
            label=f"Sweep CSV {number}",
            content_type="text/csv",
            size_bytes=10,
            sha256=f"{number + 3}" * 64,
            status="ready",
            storage_key="assets/sweep/original.png",
            uploaded_by=owner,
        )
        return ScheduleRevision.objects.create(
            project=project,
            number=number,
            title=f"SweepRev{number}",
            shared_with_external=shared,
            include_prices=priced,
            status="ready",
            snapshot={"schema_version": 1, "rows": []},
            snapshot_sha256=f"{number}" * 64,
            pdf_asset=pdf,
            csv_asset=csv_asset,
            issued_by=owner,
            issued_at=timezone.now(),
        )

    return {
        "owner": owner,
        "owner_membership": owner_membership,
        "project": project,
        "room": room,
        "category": category,
        "req": req,
        "cand_req": cand_req,
        "approved": approved,
        "rejected": rejected,
        "candidate": candidate,
        "draft": draft,
        "offer": offer,
        "supplier": supplier,
        "visit": visit,
        "proposed": proposed,
        "approved_decision": approved_decision,
        "shared_asset": shared_asset,
        "internal_asset": internal_asset,
        "invitation": invitation,
        "audit_event": audit_event,
        "order": order,
        "rev_unpriced_shared": _revision(1, shared=True, priced=False),
        "rev_priced_shared": _revision(2, shared=True, priced=True),
        "rev_unshared": _revision(3, shared=False, priced=False),
    }


def _actor(ctx: dict[str, Any], role: str, flags: dict[str, bool]) -> Any:
    user = make_user(
        f"sweep-{role}-{int(flags['p'])}{int(flags['b'])}{int(flags['o'])}@example.com",
        can_create=False,
    )
    add_member(
        ctx["project"],
        user,
        role,
        can_view_prices=flags["p"],
        can_view_budget=flags["b"],
        can_view_orders=flags["o"],
    )
    return client_for(user)


FLAG_COMBOS = [
    {"p": p, "b": b, "o": o} for p in (False, True) for b in (False, True) for o in (False, True)
]


def _get_routes(ctx: dict[str, Any]) -> dict[str, str]:
    pid = ctx["project"].id
    base = f"/api/v1/projects/{pid}"
    return {
        "projects_list": "/api/v1/projects/",
        "project": f"{base}/",
        "members": f"{base}/members/",
        "member": f"{base}/members/{ctx['owner_membership'].id}/",
        "invitations": f"{base}/invitations/",
        "invitation": f"{base}/invitations/{ctx['invitation'].id}/",
        "audit_events": f"{base}/audit-events/",
        "audit_event": f"{base}/audit-events/{ctx['audit_event'].id}/",
        "rooms": f"{base}/rooms/",
        "room": f"{base}/rooms/{ctx['room'].id}/",
        "categories": f"{base}/categories/",
        "category": f"{base}/categories/{ctx['category'].id}/",
        "requirements": f"{base}/requirements/",
        "requirement": f"{base}/requirements/{ctx['req'].id}/",
        "candidate_requirement": f"{base}/requirements/{ctx['cand_req'].id}/",
        "history": f"{base}/requirements/{ctx['req'].id}/history/",
        "options": f"{base}/options/?requirement={ctx['req'].id}",
        "options_drafts": f"{base}/options/?is_draft=true",
        "option_approved": f"{base}/options/{ctx['approved'].id}/",
        "option_rejected": f"{base}/options/{ctx['rejected'].id}/",
        "option_candidate": f"{base}/options/{ctx['candidate'].id}/",
        "option_draft": f"{base}/options/{ctx['draft'].id}/",
        "offers": f"{base}/options/{ctx['approved'].id}/offers/",
        "prices": f"{base}/options/{ctx['approved'].id}/offers/{ctx['offer'].id}/prices/",
        "comparison": f"{base}/requirements/{ctx['req'].id}/comparison/",
        "room_items": f"{base}/room-items/?room={ctx['room'].id}",
        "room_items_unassigned": f"{base}/room-items/?unassigned=true",
        "room_items_all": f"{base}/room-items/",
        "photos": f"{base}/photos/",
        "photos_unplaced": f"{base}/photos/?state=unplaced",
        "photo_summary": f"{base}/photos/summary/",
        "suppliers": f"{base}/suppliers/",
        "supplier": f"{base}/suppliers/{ctx['supplier'].id}/",
        "supplier_overviews": f"{base}/supplier-overviews/",
        "supplier_products": f"{base}/suppliers/{ctx['supplier'].id}/products/",
        "visits": f"{base}/visits/",
        "decisions": f"{base}/requirements/{ctx['req'].id}/decisions/",
        "comments": f"{base}/comments/?requirement={ctx['req'].id}",
        "assets": f"{base}/assets/",
        "asset": f"{base}/assets/{ctx['shared_asset'].id}/",
        "asset_internal": f"{base}/assets/{ctx['internal_asset'].id}/",
        "asset_content": f"{base}/assets/{ctx['shared_asset'].id}/content/",
        "asset_content_internal": f"{base}/assets/{ctx['internal_asset'].id}/content/",
        "dashboard": f"{base}/dashboard/",
        "budget": f"{base}/budget/",
        "allocations": f"{base}/budget/allocations/",
        "orders": f"{base}/purchase-orders/",
        "order": f"{base}/purchase-orders/{ctx['order'].id}/",
        "approved_items": f"{base}/purchase-orders/approved-items/",
        "deliveries": f"{base}/deliveries/",
        "revisions": f"{base}/schedule-revisions/",
        "rev_unpriced": f"{base}/schedule-revisions/{ctx['rev_unpriced_shared'].id}/",
        "rev_priced": f"{base}/schedule-revisions/{ctx['rev_priced_shared'].id}/",
        "rev_unshared": f"{base}/schedule-revisions/{ctx['rev_unshared'].id}/",
        "rev_priced_pdf": f"{base}/schedule-revisions/{ctx['rev_priced_shared'].id}/pdf/",
        "rev_priced_csv": f"{base}/schedule-revisions/{ctx['rev_priced_shared'].id}/csv/",
        "ocr_job": f"{base}/ocr-jobs/{ctx['internal_asset'].id}/",
        "sort_photos": f"{base}/sort-photos/",
        "exports": f"{base}/exports/",
        "report_budget_summary": f"{base}/reports/budget-summary.csv",
        "report_requirements": f"{base}/reports/requirements.csv",
        "report_comparison": f"{base}/reports/comparison.csv?requirement={ctx['req'].id}",
    }


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.BUILDER, Role.VIEWER])
@pytest.mark.parametrize("flags", FLAG_COMBOS)
def test_s05_get_sweep_all_flag_combinations(role: str, flags: dict[str, bool]) -> None:
    ctx = _rich_project()
    client = _actor(ctx, role, flags)
    routes = _get_routes(ctx)
    expected: dict[str, int] = {
        "projects_list": 200,
        "project": 200,
        "members": 200,
        "member": 200,
        "invitations": 403,
        "invitation": 403,
        "audit_events": 403,
        "audit_event": 403,
        "rooms": 200,
        "room": 200,
        "categories": 200,
        "category": 200,
        "requirements": 200,
        "requirement": 200,
        "candidate_requirement": 404,
        "history": 403,
        "options": 200,
        "options_drafts": 200,
        "option_approved": 200,
        "option_rejected": 404,
        "option_candidate": 404,
        "option_draft": 404,
        "offers": 200,
        "prices": 200 if flags["p"] else 403,
        "comparison": 200,
        "room_items": 200,
        "room_items_unassigned": 200,
        "room_items_all": 200,
        "photos": 200,
        "photos_unplaced": 200,
        "photo_summary": 200,
        "suppliers": 403,
        "supplier": 403,
        "supplier_overviews": 403,
        "supplier_products": 403,
        "visits": 403,
        "decisions": 403,
        "comments": 200,
        "assets": 200,
        "asset": 200,
        "asset_internal": 404,
        "asset_content": 200,
        "asset_content_internal": 404,
        "dashboard": 200,
        "budget": 200 if flags["b"] else 403,
        "allocations": 200 if flags["b"] else 403,
        "orders": 200 if flags["o"] else 403,
        "order": 200 if flags["o"] else 403,
        "approved_items": 200 if flags["o"] else 403,
        "deliveries": 200 if flags["o"] else 403,
        "revisions": 200,
        "rev_unpriced": 200,
        "rev_priced": 200 if flags["p"] else 404,
        "rev_unshared": 404,
        "rev_priced_pdf": 200 if flags["p"] else 404,
        "rev_priced_csv": 200 if flags["p"] else 404,
        "ocr_job": 403,
        "sort_photos": 403,
        "exports": 403,
        "report_budget_summary": 403,
        "report_requirements": 403,
        "report_comparison": 403,
    }
    bodies: dict[str, str] = {}
    for name, path in routes.items():
        resp = client.get(path)
        if getattr(resp, "streaming", False):
            bodies[name] = b"".join(resp.streaming_content).decode("utf-8", "replace")
        else:
            bodies[name] = resp.content.decode("utf-8", "replace")
        assert resp.status_code == expected[name], (
            f"{name} {path}: {resp.status_code} != {expected[name]}"
        )
        for sentinel in ALWAYS_ABSENT:
            assert sentinel not in bodies[name], f"{sentinel} leaked in {name} ({path})"
    # Shared content IS visible (positive controls).
    assert SHARED_ASSET in bodies["assets"]
    assert SHARED_ASSET in bodies["asset"]
    assert SHARED_COMMENT in bodies["comments"]
    assert "SweepApprovedReq" in bodies["requirements"]
    assert "SweepRev1" in bodies["revisions"]
    # issued_by_name is shareable document attribution (ADR 0025 addendum).
    assert OWNER_NAME in bodies["rev_unpriced"]
    # Member list/detail status is 200 but identities are redacted (sentinels).
    assert OWNER_NAME not in bodies["member"]
    assert "user_email" not in bodies["member"]
    assert "display_name" not in bodies["member"]
    # Money signals.
    if not flags["p"]:
        for name, body in bodies.items():
            assert PRICE not in body, f"price leaked in {name}"
    else:
        assert PRICE in bodies["prices"]
    if not flags["b"]:
        for name, body in bodies.items():
            assert BUDGET_AMT not in body, f"budget amount leaked in {name}"
    if not flags["o"]:
        assert "upcoming_deliveries" not in bodies["dashboard"]
    # Orders visible but prices not: totals stripped (MAJOR-8).
    if flags["o"] and not flags["p"]:
        for name in ("orders", "order", "approved_items"):
            assert PRICE not in bodies[name], f"order price leaked in {name}"
            assert "unit_price" not in bodies[name], f"unit_price key leaked in {name}"


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.BUILDER, Role.VIEWER])
def test_s05_verb_sweep_viewer_readonly_builder_cannot_write(role: str) -> None:
    ctx = _rich_project()
    client = _actor(ctx, role, {"p": True, "b": True, "o": True})
    pid = ctx["project"].id
    base = f"/api/v1/projects/{pid}"
    req_id = ctx["req"].id
    writes: list[tuple[str, str, dict[str, Any]]] = [
        ("PATCH", f"{base}/", {"name": "Hacked"}),
        ("POST", f"{base}/archive/", {}),
        ("POST", f"{base}/rooms/", {"name": "HackedRoom", "room_type": "kitchen"}),
        ("PATCH", f"{base}/rooms/{ctx['room'].id}/", {"name": "Hacked"}),
        ("POST", f"{base}/categories/", {"name": "HackedCat"}),
        (
            "POST",
            f"{base}/requirements/",
            {"name": "HackedReq", "category": str(ctx["category"].id), "quantity": "1"},
        ),
        ("PATCH", f"{base}/requirements/{req_id}/", {"name": "Hacked"}),
        ("POST", f"{base}/requirements/{req_id}/transition/", {"to_status": "installed"}),
        ("POST", f"{base}/suppliers/", {"name": "HackedSupplier", "supplier_type": "retailer"}),
        ("POST", f"{base}/visits/", {"supplier": "x"}),
        ("POST", f"{base}/options/", {"name": "HackedOpt", "requirement": str(req_id)}),
        (
            "POST",
            f"{base}/options/{ctx['draft'].id}/complete/",
            {"requirement": str(req_id)},
        ),
        ("POST", f"{base}/options/{ctx['approved'].id}/status/", {"status": "rejected"}),
        ("POST", f"{base}/options/{ctx['approved'].id}/offers/", {"supplier": "x"}),
        (
            "POST",
            f"{base}/options/{ctx['approved'].id}/offers/{ctx['offer'].id}/prices/",
            {
                "amount": "1.0000",
                "currency": "GBP",
                "tax_basis": "inclusive",
                "captured_on": "2026-01-01",
            },
        ),
        (
            "POST",
            f"{base}/requirements/{req_id}/decisions/",
            {"option": str(ctx["candidate"].id), "quantity": "1"},
        ),
        ("POST", f"{base}/decisions/{ctx['proposed'].id}/approve/", {}),
        ("POST", f"{base}/decisions/{ctx['proposed'].id}/decline/", {}),
        ("POST", f"{base}/purchase-orders/", {"supplier": "x", "reference": "HACK"}),
        ("POST", f"{base}/purchase-orders/{ctx['order'].id}/place/", {}),
        (
            "POST",
            f"{base}/deliveries/",
            {"order": str(ctx["order"].id), "expected_on": "2026-03-01"},
        ),
        ("POST", f"{base}/budget/allocations/", {"scope": "project", "amount": "1.00"}),
        ("POST", f"{base}/schedule-revisions/", {"title": "HackedRev"}),
        ("PATCH", f"{base}/members/{ctx['owner_membership'].id}/", {"role": "viewer"}),
        ("POST", f"{base}/members/{ctx['owner_membership'].id}/revoke/", {}),
        ("POST", f"{base}/invitations/", {"email": "hack@example.com", "role": "owner"}),
        ("POST", f"{base}/invitations/{ctx['invitation'].id}/revoke/", {}),
        ("POST", f"{base}/suppliers/{ctx['supplier'].id}/archive/", {}),
        ("POST", f"{base}/assets/{ctx['shared_asset'].id}/share/", {}),
        ("POST", f"{base}/assets/{ctx['shared_asset'].id}/unshare/", {}),
    ]

    def _counts() -> tuple[int, ...]:
        return (
            Room.objects.count(),
            Requirement.objects.count(),
            Decision.objects.count(),
            PurchaseOrder.objects.count(),
            BudgetAllocation.objects.count(),
            Membership.objects.count(),
            Invitation.objects.count(),
            ProductOption.objects.count(),
            Offer.objects.count(),
            Supplier.objects.count(),
            Comment.objects.count(),
            MediaAsset.objects.count(),
            ScheduleRevision.objects.count(),
            AuditEvent.objects.count(),
        )

    counts_before = _counts()
    for method, path, payload in writes:
        if method == "PATCH":
            resp = patch(client, path, payload)
        else:
            resp = post(client, path, payload)
        assert resp.status_code in (403, 404), (
            f"{method} {path} -> {resp.status_code} (role={role})"
        )
    counts_after = _counts()
    assert counts_before == counts_after
    ctx["proposed"].refresh_from_db()
    assert ctx["proposed"].state == "proposed"
    ctx["approved"].refresh_from_db()
    assert ctx["approved"].status == "approved"
    # Shared comment: builder may (comments.write_shared), viewer may not.
    resp = post(
        client,
        f"{base}/comments/",
        {"requirement": str(req_id), "body": "Sweep shared write", "visibility": "shared"},
    )
    if role == Role.BUILDER:
        assert resp.status_code == 201, resp.content
    else:
        assert resp.status_code in (403, 404), resp.content
    # Internal comment: neither external role may create one.
    resp = post(
        client,
        f"{base}/comments/",
        {"requirement": str(req_id), "body": "Sweep internal write", "visibility": "internal"},
    )
    assert resp.status_code in (403, 404), resp.content


@pytest.mark.django_db
def test_s05_owner_positive_control_sees_internal_and_prices() -> None:
    ctx = _rich_project()
    client = client_for(ctx["owner"])
    pid = ctx["project"].id
    resp = client.get(f"/api/v1/projects/{pid}/requirements/{ctx['req'].id}/")
    assert resp.status_code == 200
    assert INT_NOTES in resp.content.decode()
    resp = client.get(f"/api/v1/projects/{pid}/members/")
    assert OWNER_EMAIL in resp.content.decode()
    # Owner positive control: canonical is_draft=true lists the draft.
    resp = client.get(f"/api/v1/projects/{pid}/options/?is_draft=true")
    assert resp.status_code == 200
    assert DRAFT_OPT in resp.content.decode()


@pytest.mark.django_db
def test_s05_issued_by_name_is_shareable_document_attribution() -> None:
    """ADR 0025 addendum: shared revision attribution stays visible externally."""
    ctx = _rich_project()
    client = _actor(ctx, Role.BUILDER, {"p": True, "b": False, "o": False})
    pid = ctx["project"].id
    resp = client.get(f"/api/v1/projects/{pid}/schedule-revisions/{ctx['rev_unpriced_shared'].id}/")
    assert resp.status_code == 200, resp.content
    assert resp.json()["issued_by_name"] == OWNER_NAME
    # Bulk member identity remains redacted for the same external actor.
    resp = client.get(f"/api/v1/projects/{pid}/members/")
    assert resp.status_code == 200
    assert OWNER_EMAIL not in resp.content.decode()
    assert OWNER_NAME not in resp.content.decode()


@pytest.mark.django_db
def test_membership_serializer_fails_closed_without_member_context() -> None:
    ctx = _rich_project()
    data = MembershipSerializer(ctx["owner_membership"]).data
    assert "user" not in data
    assert "user_email" not in data
    assert "display_name" not in data
    # Explicit owner context restores the identity fields for internal actors.
    data = MembershipSerializer(
        ctx["owner_membership"], context={"member": ctx["owner_membership"]}
    ).data
    assert data["user_email"] == OWNER_EMAIL
    assert data["display_name"] == OWNER_NAME

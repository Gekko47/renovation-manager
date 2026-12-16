"""Coverage edge cases for products, purchasing, requirements, suppliers and visits."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.test import override_settings
from django.utils import timezone
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.decisions.models import Decision
from apps.imports import safe_http
from apps.imports import services as import_services
from apps.imports.models import ImportJob
from apps.products import services as product_services
from apps.products.models import Offer, ProductOption
from apps.products.tests.helpers import make_offer, make_option, make_price
from apps.projects.models import Project, ProjectStatus
from apps.projects.services import Conflict
from apps.projects.tests.helpers import make_project, make_user
from apps.purchasing import services as purchasing_services
from apps.purchasing.models import (
    Delivery,
    DeliveryLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from apps.requirements import services as requirement_services
from apps.requirements.models import Category, Requirement, Room
from apps.requirements.tests.helpers import first_category, make_requirement
from apps.suppliers import services as supplier_services
from apps.suppliers.models import Supplier, SupplierBranch
from apps.suppliers.tests.helpers import make_branch, make_supplier
from apps.visits import services as visit_services
from apps.visits.tests.helpers import make_action, make_visit

pytestmark = pytest.mark.django_db


def _owner_project(email: str = "owner@example.com", name: str = "House") -> tuple[Any, Any]:
    owner = make_user(email)
    project = make_project(owner, name)
    return owner, project


def _archive(project: Any) -> Any:
    Project.objects.filter(id=project.id).update(status=ProjectStatus.ARCHIVED)
    return Project.objects.get(id=project.id)


def _make_archived_option(option: ProductOption) -> ProductOption:
    ProductOption.objects.filter(id=option.id).update(archived_at=timezone.now())
    option.refresh_from_db()
    return option


def _purchasing_bundle(
    project: Any, owner: Any, *, supplier: Any = None, qty: str = "2"
) -> tuple[Requirement, ProductOption, Offer, Supplier, Decision]:
    req = make_requirement(
        project, name="Kitchen units", quantity=Decimal(qty), status="to_research"
    )
    option = make_option(
        project,
        requirement=req,
        name="Option A",
        status="approved",
        manufacturer="Maker",
        model_number="M1",
    )
    if supplier is None:
        supplier = make_supplier(project)
    offer = make_offer(project, option, supplier=supplier)
    make_price(
        project,
        offer,
        owner,
        amount=Decimal("10.0000"),
        currency="GBP",
        tax_basis="inclusive",
        tax_rate=Decimal("20.00"),
    )
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    decision = Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity=Decimal(qty),
        state="approved",
        proposed_by=owner,
        decided_by=owner,
    )
    return req, option, offer, supplier, decision


# --- products services ---


def test_product_option_and_offer_cross_project_archived_guards() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    req = make_requirement(project)
    option = make_option(project, requirement=req)
    other_option = make_option(project, requirement=req, name="Other option")
    archived_option = _make_archived_option(make_option(project, requirement=req, name="Archived"))

    with pytest.raises(DRFValidationError):
        product_services.update_option(other_owner, other_project, option, {})
    with pytest.raises(Conflict):
        product_services.update_option(owner, project, archived_option, {})

    draft = make_option(project, requirement=None, name="Draft", is_draft=True)
    with pytest.raises(DRFValidationError):
        product_services.complete_option(other_owner, other_project, draft, {})
    with pytest.raises(DRFValidationError):
        product_services.complete_option(owner, project, draft, {})
    with pytest.raises(DRFValidationError):
        product_services.complete_option(owner, project, draft, {"requirement": uuid.uuid4()})

    with pytest.raises(DRFValidationError):
        product_services.archive_option(other_owner, other_project, option)
    with pytest.raises(DRFValidationError):
        product_services.restore_option(other_owner, other_project, option)

    with pytest.raises(DRFValidationError):
        product_services.change_option_status(other_owner, other_project, option, "shortlisted")
    with pytest.raises(DRFValidationError):
        product_services.change_option_status(owner, project, option, "not-a-status")
    with pytest.raises(Exception) as archived_status:
        product_services.change_option_status(owner, project, archived_option, "shortlisted")
    assert archived_status.value.status_code == 409  # type: ignore[attr-defined]

    with pytest.raises(DRFValidationError):
        product_services.set_option_status_system(other_owner, other_project, option, "approved")
    with pytest.raises(DRFValidationError):
        product_services.set_option_status_system(owner, project, option, "not-a-status")

    with pytest.raises(DRFValidationError):
        product_services.set_preferred_offer(other_owner, other_project, option, None)
    with pytest.raises(Conflict):
        product_services.set_preferred_offer(owner, project, archived_option, None)
    with pytest.raises(DRFValidationError):
        product_services.set_preferred_offer(owner, project, option, None)
    supplier = make_supplier(project)
    offer = make_offer(project, option, supplier=supplier)
    Offer.objects.filter(id=offer.id).update(archived_at=timezone.now())
    archived_offer = Offer.objects.get(id=offer.id)
    with pytest.raises(DRFValidationError):
        product_services.set_preferred_offer(owner, project, option, archived_offer)

    with pytest.raises(DRFValidationError):
        product_services.create_offer(owner, other_project, option, {})
    with pytest.raises(DRFValidationError):
        product_services.create_offer(owner, project, archived_option, {})

    active_option = make_option(project, requirement=req, name="Active option")
    active_offer = make_offer(project, active_option, supplier=supplier)
    with pytest.raises(DRFValidationError):
        product_services.update_offer(other_owner, other_project, active_option, active_offer, {})
    with pytest.raises(DRFValidationError):
        product_services.update_offer(owner, project, other_option, active_offer, {})
    Offer.objects.filter(id=active_offer.id).update(archived_at=timezone.now())
    active_offer.refresh_from_db()
    with pytest.raises(Conflict):
        product_services.update_offer(owner, project, active_option, active_offer, {})
    Offer.objects.filter(id=active_offer.id).update(archived_at=None)
    active_offer.refresh_from_db()
    supplier2 = make_supplier(project, name="Supplier Two")
    branch2 = make_branch(project, supplier2)
    updated_offer = product_services.update_offer(
        owner,
        project,
        active_option,
        active_offer,
        {
            "supplier": supplier2,
            "branch": branch2,
            "availability": "in_stock",
            "lead_time_days": 4,
            "internal_notes": "note",
            "supplier_sku": "SKU2",
        },
    )
    assert updated_offer.supplier_id == supplier2.id

    with pytest.raises(DRFValidationError):
        product_services.archive_offer(owner, other_project, active_option, active_offer)
    with pytest.raises(DRFValidationError):
        product_services.archive_offer(owner, project, other_option, active_offer)
    with pytest.raises(DRFValidationError):
        product_services.restore_offer(owner, other_project, active_option, active_offer)
    with pytest.raises(DRFValidationError):
        product_services.restore_offer(owner, project, other_option, active_offer)

    price_offer = make_offer(project, active_option, supplier=supplier)
    with pytest.raises(DRFValidationError):
        product_services.add_offer_price(other_owner, other_project, price_offer, {})
    archived_price_offer = make_offer(project, active_option, supplier=supplier)
    Offer.objects.filter(id=archived_price_offer.id).update(archived_at=timezone.now())
    archived_price_offer.refresh_from_db()
    with pytest.raises(Conflict):
        product_services.add_offer_price(owner, project, archived_price_offer, {})
    with pytest.raises(DRFValidationError):
        product_services.add_offer_price(owner, project, price_offer, {})
    with pytest.raises(DRFValidationError):
        product_services.add_offer_price(
            owner,
            project,
            price_offer,
            {
                "amount": "10",
                "currency": "GBP",
                "tax_basis": "inclusive",
                "captured_on": "2026-02-01",
                "valid_until": "2026-01-01",
            },
        )
    with pytest.raises(DRFValidationError):
        product_services.add_offer_price(
            owner,
            project,
            price_offer,
            {
                "amount": "10",
                "currency": "GBP",
                "tax_basis": "inclusive",
                "captured_on": "2026-01-01",
                "source_reference": "x" * 201,
            },
        )


# --- purchasing services ---


def test_purchasing_order_and_line_error_paths() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    archived_project = _archive(make_project(owner, "Archived"))
    supplier = make_supplier(project)
    with pytest.raises(Conflict):
        purchasing_services.create_order(owner, archived_project, supplier, {"lines": []})

    other_supplier = make_supplier(other_project)
    with pytest.raises(DRFValidationError):
        purchasing_services.create_order(owner, project, other_supplier, {"lines": []})
    archived_supplier = make_supplier(project, name="Archived Supplier")
    Supplier.objects.filter(id=archived_supplier.id).update(archived_at=timezone.now())
    archived_supplier.refresh_from_db()
    with pytest.raises(DRFValidationError):
        purchasing_services.create_order(owner, project, archived_supplier, {"lines": []})

    first = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    PurchaseOrder.objects.filter(id=first.id).update(reference="PO-0002")
    second = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    assert second.reference == "PO-0003"

    draft = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    with pytest.raises(DRFValidationError):
        purchasing_services.add_line(
            owner, other_project, draft, {"decision": SimpleNamespace(id=uuid.uuid4())}
        )
    PurchaseOrder.objects.filter(id=draft.id).update(status="ordered")
    with pytest.raises(Exception) as add_line_draft:
        purchasing_services.add_line(
            owner, project, draft, {"decision": SimpleNamespace(id=uuid.uuid4())}
        )
    assert add_line_draft.value.status_code == 409  # type: ignore[attr-defined]
    with pytest.raises(Exception) as edit_line_draft:
        purchasing_services.update_line(owner, project, draft, SimpleNamespace(id=uuid.uuid4()), {})
    assert edit_line_draft.value.status_code == 409  # type: ignore[attr-defined]
    with pytest.raises(Exception) as remove_line_draft:
        purchasing_services.remove_line(owner, project, draft, SimpleNamespace(id=uuid.uuid4()))
    assert remove_line_draft.value.status_code == 409  # type: ignore[attr-defined]

    with pytest.raises(DRFValidationError):
        purchasing_services.update_order(other_owner, other_project, draft, {})
    cancelled = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    PurchaseOrder.objects.filter(id=cancelled.id).update(status="cancelled")
    with pytest.raises(Exception) as cancelled_update:
        purchasing_services.update_order(owner, project, cancelled, {})
    assert cancelled_update.value.status_code == 409  # type: ignore[attr-defined]
    updated_expect = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    result = purchasing_services.update_order(
        owner, project, updated_expect, {"expected_on": None, "internal_notes": "note"}
    )
    assert result.internal_notes == "note"

    with pytest.raises(DRFValidationError):
        purchasing_services.place_order(owner, other_project, updated_expect)
    with pytest.raises(Exception) as cancelled_place:
        purchasing_services.place_order(owner, project, cancelled)
    assert cancelled_place.value.status_code == 409  # type: ignore[attr-defined]

    with pytest.raises(DRFValidationError):
        purchasing_services.cancel_order(owner, other_project, updated_expect)
    with_received = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    PurchaseOrder.objects.filter(id=with_received.id).update(status="ordered")
    Delivery.objects.create(
        project=project,
        order=with_received,
        expected_on=date(2026, 2, 1),
        status="received",
    )
    with pytest.raises(Conflict):
        purchasing_services.cancel_order(owner, project, with_received)
    with_scheduled = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    PurchaseOrder.objects.filter(id=with_scheduled.id).update(status="ordered")
    scheduled = Delivery.objects.create(
        project=project,
        order=with_scheduled,
        expected_on=date(2026, 2, 1),
        status="scheduled",
    )
    cancelled_order = purchasing_services.cancel_order(owner, project, with_scheduled)
    scheduled.refresh_from_db()
    assert cancelled_order.status == "cancelled"
    assert scheduled.status == "cancelled"


def test_purchasing_update_line_offer_and_position() -> None:
    owner, project = _owner_project()
    req, option, offer, supplier, decision = _purchasing_bundle(project, owner)
    draft = purchasing_services.create_order(
        owner,
        project,
        supplier,
        {"lines": [{"decision": decision, "offer": offer, "quantity": "1"}]},
    )
    line = PurchaseOrderLine.objects.get(order=draft)
    updated = purchasing_services.update_line(
        owner, project, draft, line, {"offer": offer, "position": 7}
    )
    assert updated.position == 7
    assert updated.offer_id == offer.id


def test_purchasing_delivery_and_recompute_edges() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    req, option, offer, supplier, decision = _purchasing_bundle(project, owner)
    order = purchasing_services.create_order(
        owner,
        project,
        supplier,
        {"lines": [{"decision": decision, "offer": offer, "quantity": "2"}]},
    )
    line = PurchaseOrderLine.objects.get(order=order)
    purchasing_services.place_order(owner, project, order)
    order.refresh_from_db()

    draft = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    with pytest.raises(DRFValidationError):
        purchasing_services.schedule_delivery(owner, other_project, draft, {})
    with pytest.raises(Exception) as not_placed:
        purchasing_services.schedule_delivery(owner, project, draft, {"expected_on": "2026-02-01"})
    assert not_placed.value.status_code == 409  # type: ignore[attr-defined]
    with pytest.raises(DRFValidationError):
        purchasing_services.schedule_delivery(owner, project, order, {})
    with pytest.raises(DRFValidationError):
        purchasing_services.schedule_delivery(owner, project, order, {"expected_on": "2026-02-01"})
    with pytest.raises(DRFValidationError):
        purchasing_services.schedule_delivery(
            owner,
            project,
            order,
            {
                "expected_on": "2026-02-01",
                "lines": [{"order_line": SimpleNamespace(id=line.id), "quantity_expected": "0"}],
            },
        )

    delivery = Delivery.objects.create(
        project=project,
        order=order,
        expected_on=date(2026, 2, 1),
        status="scheduled",
    )
    delivery_line = DeliveryLine.objects.create(
        project=project,
        delivery=delivery,
        order_line=line,
        quantity_expected=Decimal("2"),
    )
    with pytest.raises(DRFValidationError):
        purchasing_services.receive_delivery(other_owner, other_project, delivery, {})
    with pytest.raises(DRFValidationError):
        purchasing_services.receive_delivery(owner, project, delivery, {})
    with pytest.raises(DRFValidationError):
        purchasing_services.receive_delivery(
            owner,
            project,
            delivery,
            {"lines": [{"delivery_line": delivery_line, "quantity_received": "0"}]},
        )

    received_delivery = Delivery.objects.create(
        project=project,
        order=order,
        expected_on=date(2026, 2, 1),
        status="received",
    )
    DeliveryLine.objects.create(
        project=project,
        delivery=received_delivery,
        order_line=line,
        quantity_expected=Decimal("2"),
        quantity_received=Decimal("2"),
    )
    second_delivery = Delivery.objects.create(
        project=project,
        order=order,
        expected_on=date(2026, 2, 2),
        status="scheduled",
    )
    second_line = DeliveryLine.objects.create(
        project=project,
        delivery=second_delivery,
        order_line=line,
        quantity_expected=Decimal("2"),
    )
    with pytest.raises(Exception) as over_received:
        purchasing_services.receive_delivery(
            owner,
            project,
            second_delivery,
            {"lines": [{"delivery_line": second_line, "quantity_received": "1"}]},
        )
    assert over_received.value.status_code == 409  # type: ignore[attr-defined]

    with pytest.raises(DRFValidationError):
        purchasing_services.cancel_delivery(other_owner, other_project, second_delivery)

    no_lines = purchasing_services.create_order(owner, project, supplier, {"lines": []})
    assert purchasing_services._recompute_order_status(no_lines) is None
    assert purchasing_services._recompute_order_status(order) is None
    archived_req = make_requirement(project, name="Archived Req")
    Requirement.objects.filter(id=archived_req.id).update(archived_at=timezone.now())
    assert purchasing_services._recompute_requirement(owner, project, archived_req.id, "") is None
    no_decision_req = make_requirement(project, name="No Decision Req")
    assert (
        purchasing_services._recompute_requirement(owner, project, no_decision_req.id, "") is None
    )
    assert purchasing_services._recompute_requirement(owner, project, req.id, "") is None
    assert purchasing_services._cancel_return_status(req) == "approved"


# --- requirements services ---


def test_requirement_category_and_room_error_paths() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    cat1 = first_category(project)
    cat2 = Category.objects.create(project=project, name="Custom category")
    with pytest.raises(DRFValidationError):
        requirement_services.update_category(other_owner, other_project, cat2, {})
    with pytest.raises(DRFValidationError):
        requirement_services.update_category(owner, project, cat2, {"name": cat1.name})
    updated_cat = requirement_services.update_category(
        owner, project, cat2, {"name": "Custom category 2", "sort_order": 9}
    )
    assert updated_cat.sort_order == 9
    requirement_services.archive_category(owner, project, updated_cat)
    with pytest.raises(Conflict):
        requirement_services.update_category(owner, project, updated_cat, {})
    with pytest.raises(DRFValidationError):
        requirement_services.archive_category(owner, other_project, updated_cat)
    with pytest.raises(Conflict):
        requirement_services.archive_category(owner, project, updated_cat)
    with pytest.raises(DRFValidationError):
        requirement_services.restore_category(owner, other_project, updated_cat)
    with pytest.raises(Conflict):
        requirement_services.restore_category(owner, project, cat1)

    room = requirement_services.create_room(owner, project, {"name": "Kitchen"})
    with pytest.raises(DRFValidationError):
        requirement_services.update_room(other_owner, other_project, room, {})
    updated_room = requirement_services.update_room(
        owner, project, room, {"name": "Kitchen 2", "level": "x" * 50, "sort_order": 4}
    )
    assert updated_room.level == "x" * 40
    assert updated_room.sort_order == 4
    requirement_services.archive_room(owner, project, updated_room)
    with pytest.raises(Conflict):
        requirement_services.update_room(owner, project, updated_room, {})
    with pytest.raises(DRFValidationError):
        requirement_services.archive_room(owner, other_project, updated_room)
    with pytest.raises(Conflict):
        requirement_services.archive_room(owner, project, updated_room)
    with pytest.raises(DRFValidationError):
        requirement_services.restore_room(owner, other_project, updated_room)
    active_room = requirement_services.create_room(owner, project, {"name": "Bathroom"})
    with pytest.raises(Conflict):
        requirement_services.restore_room(owner, project, active_room)


def test_requirement_service_error_paths_and_system_transition() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    req = make_requirement(project)
    other_req = make_requirement(other_project, name="Other req")
    with pytest.raises(DRFValidationError):
        requirement_services.update_requirement(owner, project, other_req, {})
    requirement_services.archive_requirement(owner, project, req)
    with pytest.raises(Conflict):
        requirement_services.update_requirement(owner, project, req, {})
    with pytest.raises(DRFValidationError):
        requirement_services.archive_requirement(owner, project, other_req)
    with pytest.raises(Conflict):
        requirement_services.archive_requirement(owner, project, req)
    with pytest.raises(DRFValidationError):
        requirement_services.restore_requirement(owner, project, other_req)
    active_req = make_requirement(project, name="Active req")
    with pytest.raises(Conflict):
        requirement_services.restore_requirement(owner, project, active_req)

    with pytest.raises(DRFValidationError):
        requirement_services.transition_requirement(owner, other_project, active_req, "researching")
    req_for_system = make_requirement(project, name="System req")
    with pytest.raises(DRFValidationError):
        requirement_services.set_requirement_status_system(
            owner, other_project, req_for_system, "awaiting_decision"
        )
    assert Requirement.objects.filter(id=req_for_system.id).exists()
    assert Room.objects.filter(id=active_req.id).exists() is False


# --- suppliers services ---


def test_supplier_and_branch_update_error_paths() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    supplier = make_supplier(project)
    with pytest.raises(DRFValidationError):
        supplier_services.update_supplier(other_owner, other_project, supplier, {})
    supplier_services.archive_supplier(owner, project, supplier)
    with pytest.raises(Conflict):
        supplier_services.update_supplier(owner, project, supplier, {})
    with pytest.raises(DRFValidationError):
        supplier_services.archive_supplier(owner, other_project, supplier)
    with pytest.raises(DRFValidationError):
        supplier_services.restore_supplier(owner, other_project, supplier)

    active_supplier = make_supplier(project, name="Active Supplier")
    updated = supplier_services.update_supplier(
        owner, project, active_supplier, {"internal_notes": "note", "name": "Renamed"}
    )
    assert updated.internal_notes == "note"
    branch = make_branch(project, active_supplier)
    archived_branch = make_branch(project, active_supplier, name="Archived branch")
    SupplierBranch.objects.filter(id=archived_branch.id).update(archived_at=timezone.now())
    archived_branch.refresh_from_db()
    with pytest.raises(Conflict):
        supplier_services.update_branch(owner, project, active_supplier, archived_branch, {})
    updated_branch = supplier_services.update_branch(
        owner,
        project,
        active_supplier,
        branch,
        {"address": "1 Fictional Street", "internal_notes": "note"},
    )
    assert updated_branch.address == "1 Fictional Street"


# --- visits services ---


def test_visit_service_update_and_action_error_paths() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    supplier1 = make_supplier(project, name="Supplier One")
    branch1 = make_branch(project, supplier1)
    supplier2 = make_supplier(project, name="Supplier Two")
    branch2 = make_branch(project, supplier2, name="Branch Two")
    req = make_requirement(project)
    option = make_option(project, requirement=req)
    visit = make_visit(project, supplier1, owner, branch=branch1)
    with pytest.raises(DRFValidationError):
        visit_services.update_visit(owner, other_project, visit, {})
    updated = visit_services.update_visit(
        owner,
        project,
        visit,
        {
            "supplier": supplier2.id,
            "branch": branch2.id,
            "visited_on": "2026-03-04",
            "requirements": [req.id],
            "options": [option.id],
        },
    )
    assert updated.supplier_id == supplier2.id
    assert updated.branch_id == branch2.id
    assert updated.requirements.filter(id=req.id).exists()
    assert updated.options.filter(id=option.id).exists()

    visit1 = make_visit(project, supplier1, owner, branch=branch1)
    visit2 = make_visit(project, supplier1, owner, branch=branch1)
    action1 = make_action(project, visit1)
    action2 = make_action(project, visit2, description="Other action")
    with pytest.raises(DRFValidationError):
        visit_services.update_action(owner, project, visit1, action2, {})
    due_updated = visit_services.update_action(
        owner, project, visit1, action1, {"due_on": "2026-04-01"}
    )
    assert due_updated.due_on == date(2026, 4, 1)
    with pytest.raises(DRFValidationError):
        visit_services.complete_action(owner, project, visit1, action2)


# --- imports services ---


def test_import_service_validation_and_stale_worker_return(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, project = _owner_project()
    with override_settings(FEATURE_URL_IMPORT=True):
        with pytest.raises(DRFValidationError):
            import_services.create_import_job(owner, project, {"url": 123})
        job = import_services.create_import_job(owner, project, {"url": "https://example.invalid/"})
        assert isinstance(job, ImportJob)

        def _fetch_and_delete(*_args: object, **_kwargs: object) -> Any:
            ImportJob.objects.filter(id=job.id).delete()
            return SimpleNamespace(body=b"", url="https://example.invalid/")

        monkeypatch.setattr(safe_http, "fetch", _fetch_and_delete)
        monkeypatch.setattr(
            import_services.extraction,
            "extract_suggestions",
            lambda *_args, **_kwargs: {},
        )
        assert import_services.process_import_job(str(job.id)) is None

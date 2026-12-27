"""Purchasing services: all writes/business rules (plan 3.3/4.4, ADR 0022).

Lock ordering: order row -> requirement rows sorted by id -> decision rows
sorted by id. Never invert the decisions lock order (requirement ->
decision -> option).
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.decisions.models import Decision
from apps.products import selectors as product_selectors
from apps.products.models import ProductOption
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.purchasing import workflow
from apps.purchasing.models import Delivery, DeliveryLine, PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Requirement, RequirementStatusEvent
from apps.requirements.services import set_requirement_status_system
from apps.suppliers.models import Supplier


class OverReceived(APIException):
    status_code = 409
    default_code = "over_received"

    def __init__(self, message: str = "Received quantity exceeds the ordered quantity.") -> None:
        super().__init__(detail={"code": "over_received", "message": message, "details": {}})


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _dec(value: Any, field: str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError({field: ["Enter a number."]}) from None
    return dec


def _snapshot(option: ProductOption, supplier: Supplier, branch: Any) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "name": option.name,
        "manufacturer": option.manufacturer,
        "model_number": option.model_number,
        "sku": option.sku,
        "barcode": option.barcode,
        "variant": option.variant,
        "colour": option.colour,
        "finish": option.finish,
        "dimensions": {
            "width": str(option.width) if option.width is not None else None,
            "height": str(option.height) if option.height is not None else None,
            "depth": str(option.depth) if option.depth is not None else None,
            "unit": str(option.dimension_unit),
        },
        "supplier_name": supplier.name,
        "supplier_branch": branch.name if branch is not None else None,
    }


def _ordered_qty_for_decision(decision_id: Any, exclude_line_id: Any = None) -> Decimal:
    qs = PurchaseOrderLine.objects.filter(
        decision_id=decision_id,
        order__status__in=["draft", "ordered", "partially_delivered", "delivered"],
    )
    if exclude_line_id is not None:
        qs = qs.exclude(id=exclude_line_id)
    total = Decimal("0")
    for qty in qs.values_list("quantity", flat=True):
        total += Decimal(qty)
    return total


def _check_qty_cap(decision: Decision, quantity: Decimal, exclude_line_id: Any = None) -> None:
    if quantity <= 0:
        raise ValidationError({"quantity": ["Quantity must be greater than zero."]})
    existing = _ordered_qty_for_decision(decision.id, exclude_line_id)
    if existing + quantity > Decimal(decision.quantity):
        raise ValidationError({"quantity": ["Quantity exceeds the approved decision quantity."]})


def _resolve_pricing(
    project: Project, supplier: Supplier, decision: Decision, offer: Any, data: dict[str, Any]
) -> dict[str, Any]:
    """A5: validate offer; derive or require manual pricing; freeze tax rate."""
    unit_price = data.get("unit_price")
    tax_basis = data.get("tax_basis")
    tax_rate = data.get("tax_rate")
    currency = str(project.currency)
    branch = None
    if offer is not None:
        if offer.project_id != project.id:
            raise ValidationError({"offer": ["Offer belongs to another project."]})
        if offer.option_id != decision.option_id:
            raise ValidationError({"offer": ["Offer does not belong to the decision option."]})
        if offer.archived_at is not None:
            raise ValidationError({"offer": ["Offer must not be archived."]})
        if offer.supplier_id != supplier.id:
            raise ValidationError({"offer": ["Offer supplier must match the order supplier."]})
        branch = offer.branch
        price = product_selectors.current_price(offer)
        if price is not None:
            if unit_price is None:
                unit_price = price.amount
            if tax_basis is None:
                tax_basis = price.tax_basis
            if tax_rate is None:
                tax_rate = price.tax_rate
            currency = str(price.currency)
    if unit_price is None or tax_basis is None or tax_basis == "":
        raise ValidationError(
            {"unit_price": ["unit_price and tax_basis are required without a priced offer."]}
        )
    unit_price_dec = _dec(unit_price, "unit_price")
    if unit_price_dec < 0:
        raise ValidationError({"unit_price": ["Unit price must not be negative."]})
    if tax_rate is None or tax_rate == "":
        tax_rate_dec = Decimal(project.default_tax_rate)
    else:
        tax_rate_dec = _dec(tax_rate, "tax_rate")
    return {
        "unit_price": unit_price_dec,
        "currency": currency,
        "tax_basis": str(tax_basis),
        "tax_rate": tax_rate_dec,
        "branch": branch,
    }


def _lock_decision(decision_id: Any) -> Decision:
    return Decision.objects.select_for_update().get(id=decision_id)


def _validate_decision(project: Project, decision: Decision) -> None:
    if decision.project_id != project.id:
        raise ValidationError({"decision": ["Decision belongs to another project."]})
    if str(decision.state) != "approved":
        raise ValidationError({"decision": ["Decision must be approved."]})


def _make_line(
    project: Project,
    order: PurchaseOrder,
    decision: Decision,
    data: dict[str, Any],
    position: int,
    exclude_line_id: Any = None,
) -> PurchaseOrderLine:
    quantity = _dec(data.get("quantity"), "quantity")
    _check_qty_cap(decision, quantity, exclude_line_id)
    offer = data.get("offer")
    pricing = _resolve_pricing(project, order.supplier, decision, offer, data)
    option = ProductOption.objects.get(id=decision.option_id)
    branch = pricing["branch"]
    if offer is not None and branch is None:
        branch = offer.branch
    return PurchaseOrderLine.objects.create(
        project=project,
        order=order,
        decision=decision,
        requirement_id=decision.requirement_id,
        offer=offer,
        description=str(data.get("description") or option.name),
        quantity=quantity,
        unit=str(data.get("unit") or "each"),
        unit_price=pricing["unit_price"],
        currency=pricing["currency"],
        tax_basis=pricing["tax_basis"],
        tax_rate=pricing["tax_rate"],
        product_snapshot=_snapshot(option, order.supplier, branch),
        position=position,
    )


@transaction.atomic
def create_order(
    actor: User, project: Project, supplier: Supplier, data: dict[str, Any], request_id: str = ""
) -> PurchaseOrder:
    _ensure_project_not_archived(project)
    # Project-row lock for reference generation (A7).
    locked_project = Project.objects.select_for_update().get(id=project.id)
    if supplier.project_id != project.id:
        raise ValidationError({"supplier": ["Supplier belongs to another project."]})
    if supplier.archived_at is not None:
        raise ValidationError({"supplier": ["Supplier must not be archived."]})
    lines_data: list[dict[str, Any]] = list(data.get("lines") or [])
    # Lock decisions sorted by id.
    decision_ids = sorted(
        {str(d["decision"].id) for d in lines_data if d.get("decision") is not None}
    )
    locked_decisions: dict[str, Decision] = {}
    for did in decision_ids:
        locked = _lock_decision(did)
        locked_decisions[str(locked.id)] = locked
    # Reference under project lock.
    count = PurchaseOrder.objects.filter(project_id=project.id).count()
    reference = f"PO-{count + 1:04d}"
    while PurchaseOrder.objects.filter(project_id=project.id, reference=reference).exists():
        count += 1
        reference = f"PO-{count + 1:04d}"
    order = PurchaseOrder.objects.create(
        project=locked_project,
        supplier=supplier,
        reference=reference,
        status="draft",
        expected_on=data.get("expected_on") or None,
        delivery_charge=_dec(data.get("delivery_charge", "0"), "delivery_charge"),
        internal_notes=str(data.get("internal_notes") or ""),
        created_by=actor,
    )
    for idx, line_data in enumerate(lines_data):
        decision = locked_decisions.get(str(line_data["decision"].id))
        assert decision is not None
        _validate_decision(project, decision)
        _make_line(project, order, decision, line_data, idx)
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_CREATED,
        "purchase_order",
        order.id,
        {"supplier_id": str(supplier.id), "reference": reference, "status": "draft"},
        request_id,
    )
    return order


def _lock_order(order_id: Any) -> PurchaseOrder:
    return PurchaseOrder.objects.select_for_update().get(id=order_id)


@transaction.atomic
def add_line(
    actor: User, project: Project, order: PurchaseOrder, data: dict[str, Any], request_id: str = ""
) -> PurchaseOrderLine:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Order belongs to another project."]})
    if str(locked.status) != "draft":
        raise workflow.InvalidTransition("Lines can only be added to a draft order.")
    decision = _lock_decision(data["decision"].id)
    _validate_decision(project, decision)
    position = (PurchaseOrderLine.objects.filter(order_id=locked.id).count()) + 1
    line = _make_line(project, locked, decision, data, position)
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_LINE_CHANGED,
        "purchase_order",
        locked.id,
        {"line_id": str(line.id), "decision_id": str(decision.id), "action": "add"},
        request_id,
    )
    return line


@transaction.atomic
def update_line(
    actor: User,
    project: Project,
    order: PurchaseOrder,
    line: PurchaseOrderLine,
    data: dict[str, Any],
    request_id: str = "",
) -> PurchaseOrderLine:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if str(locked.status) != "draft":
        raise workflow.InvalidTransition("Lines can only be edited while the order is draft.")
    locked_line = PurchaseOrderLine.objects.select_for_update().get(id=line.id, order_id=locked.id)
    decision = _lock_decision(locked_line.decision_id)
    merged: dict[str, Any] = {
        "quantity": data.get("quantity", locked_line.quantity),
        "unit_price": data.get("unit_price", locked_line.unit_price),
        "tax_basis": data.get("tax_basis", locked_line.tax_basis),
        "tax_rate": data.get("tax_rate", locked_line.tax_rate),
        "description": data.get("description", locked_line.description),
        "unit": data.get("unit", locked_line.unit),
        "offer": data.get("offer", locked_line.offer),
    }
    # If offer changed without explicit price fields, re-derive from offer.
    if "offer" in data and "unit_price" not in data and "tax_basis" not in data:
        merged["unit_price"] = None
        merged["tax_basis"] = None
        merged["tax_rate"] = None
    quantity = _dec(merged["quantity"], "quantity")
    _check_qty_cap(decision, quantity, exclude_line_id=locked_line.id)
    pricing = _resolve_pricing(project, locked.supplier, decision, merged.get("offer"), merged)
    locked_line.quantity = quantity
    locked_line.offer = merged.get("offer")
    locked_line.unit_price = pricing["unit_price"]
    locked_line.currency = pricing["currency"]
    locked_line.tax_basis = pricing["tax_basis"]
    locked_line.tax_rate = pricing["tax_rate"]
    locked_line.description = str(merged["description"])
    locked_line.unit = str(merged["unit"])
    if "position" in data:
        locked_line.position = int(data["position"])
    locked_line.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_LINE_CHANGED,
        "purchase_order",
        locked.id,
        {"line_id": str(locked_line.id), "decision_id": str(decision.id), "action": "update"},
        request_id,
    )
    return locked_line


@transaction.atomic
def remove_line(
    actor: User,
    project: Project,
    order: PurchaseOrder,
    line: PurchaseOrderLine,
    request_id: str = "",
) -> None:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if str(locked.status) != "draft":
        raise workflow.InvalidTransition("Lines can only be removed while the order is draft.")
    locked_line = PurchaseOrderLine.objects.select_for_update().get(id=line.id, order_id=locked.id)
    line_id = str(locked_line.id)
    decision_id = str(locked_line.decision_id)
    locked_line.delete()
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_LINE_CHANGED,
        "purchase_order",
        locked.id,
        {"line_id": line_id, "decision_id": decision_id, "action": "remove"},
        request_id,
    )


@transaction.atomic
def update_order(
    actor: User, project: Project, order: PurchaseOrder, data: dict[str, Any], request_id: str = ""
) -> PurchaseOrder:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Order belongs to another project."]})
    if str(locked.status) == "cancelled":
        raise workflow.InvalidTransition("Cancelled orders cannot be updated.")
    changed: list[str] = []
    if "actual_total" in data:
        if str(locked.status) not in ("ordered", "partially_delivered", "delivered"):
            raise ValidationError(
                {"actual_total": ["actual_total can only be set once the order is placed."]}
            )
        locked.actual_total = (
            _dec(data["actual_total"], "actual_total") if data["actual_total"] is not None else None
        )
        changed.append("actual_total")
    if "delivery_charge" in data:
        locked.delivery_charge = _dec(data["delivery_charge"], "delivery_charge")
        changed.append("delivery_charge")
    if "expected_on" in data:
        locked.expected_on = data["expected_on"] or None
        changed.append("expected_on")
    if "internal_notes" in data:
        locked.internal_notes = str(data["internal_notes"] or "")
        changed.append("internal_notes")
    locked.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_UPDATED,
        "purchase_order",
        locked.id,
        {"status": str(locked.status), "fields": changed},
        request_id,
    )
    return locked


@transaction.atomic
def place_order(
    actor: User, project: Project, order: PurchaseOrder, request_id: str = ""
) -> PurchaseOrder:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Order belongs to another project."]})
    if not workflow.is_po_manual_allowed(locked, "ordered"):
        raise workflow.InvalidTransition(f"Cannot transition from {locked.status} to ordered.")
    lines = list(
        PurchaseOrderLine.objects.filter(order_id=locked.id).order_by("position", "created_at")
    )
    if not lines:
        raise ValidationError({"lines": ["An order needs at least one line to be placed."]})
    locked.status = "ordered"
    locked.ordered_on = timezone.localdate()
    locked.save(update_fields=["status", "ordered_on", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_PLACED,
        "purchase_order",
        locked.id,
        {"status": "ordered", "ordered_on": str(locked.ordered_on)},
        request_id,
    )
    req_ids = sorted({str(line.requirement_id) for line in lines})
    for rid in req_ids:
        req = Requirement.objects.select_for_update().get(id=rid)
        if str(req.status) in ("approved", "ready_to_purchase"):
            set_requirement_status_system(actor, project, req, "ordered", "", request_id)
    return locked


def _cancel_return_status(requirement: Requirement) -> str:
    event = (
        RequirementStatusEvent.objects.filter(requirement_id=requirement.id, to_status="ordered")
        .order_by("-created_at")
        .first()
    )
    if event is not None and str(event.from_status) in ("approved", "ready_to_purchase"):
        return str(event.from_status)
    return "approved"


@transaction.atomic
def cancel_order(
    actor: User, project: Project, order: PurchaseOrder, request_id: str = ""
) -> PurchaseOrder:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Order belongs to another project."]})
    if not workflow.is_po_manual_allowed(locked, "cancelled"):
        raise workflow.InvalidTransition(f"Cannot transition from {locked.status} to cancelled.")
    if (
        str(locked.status) == "ordered"
        and Delivery.objects.filter(order_id=locked.id, status="received").exists()
    ):
        raise Conflict("An order with received deliveries cannot be cancelled.")
    lines = list(PurchaseOrderLine.objects.filter(order_id=locked.id))
    locked.status = "cancelled"
    locked.save(update_fields=["status", "updated_at"])
    for delivery in Delivery.objects.select_for_update().filter(
        order_id=locked.id, status="scheduled"
    ):
        delivery.status = "cancelled"
        delivery.save(update_fields=["status", "updated_at"])
        audit_services.record(
            project.id,
            actor,
            audit_events.DELIVERY_CANCELLED,
            "delivery",
            delivery.id,
            {"order_id": str(locked.id), "status": "cancelled"},
            request_id,
        )
    audit_services.record(
        project.id,
        actor,
        audit_events.ORDER_CANCELLED,
        "purchase_order",
        locked.id,
        {"status": "cancelled"},
        request_id,
    )
    req_ids = sorted({str(line.requirement_id) for line in lines})
    for rid in req_ids:
        req = Requirement.objects.select_for_update().get(id=rid)
        if str(req.status) != "ordered":
            continue
        other_active = (
            PurchaseOrderLine.objects.filter(
                requirement_id=req.id,
                order__status__in=["draft", "ordered", "partially_delivered", "delivered"],
            )
            .exclude(order_id=locked.id)
            .exists()
        )
        if not other_active:
            target = _cancel_return_status(req)
            set_requirement_status_system(actor, project, req, target, "", request_id)
    return locked


@transaction.atomic
def schedule_delivery(
    actor: User, project: Project, order: PurchaseOrder, data: dict[str, Any], request_id: str = ""
) -> Delivery:
    _ensure_project_not_archived(project)
    locked = _lock_order(order.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Order belongs to another project."]})
    if str(locked.status) not in ("ordered", "partially_delivered"):
        raise workflow.InvalidTransition("Deliveries can only be scheduled for placed orders.")
    expected_on = data.get("expected_on")
    if not expected_on:
        raise ValidationError({"expected_on": ["This field is required."]})
    lines_data: list[dict[str, Any]] = list(data.get("lines") or [])
    if not lines_data:
        raise ValidationError({"lines": ["At least one delivery line is required."]})
    delivery = Delivery.objects.create(
        project=project,
        order=locked,
        expected_on=expected_on,
        status="scheduled",
        notes=str(data.get("notes") or ""),
    )
    for entry in lines_data:
        order_line = PurchaseOrderLine.objects.select_for_update().get(
            id=entry["order_line"].id, order_id=locked.id
        )
        qty_expected = _dec(entry.get("quantity_expected"), "quantity_expected")
        if qty_expected <= 0:
            raise ValidationError(
                {"quantity_expected": ["Quantity expected must be greater than zero."]}
            )
        # A6 cap: scheduled expected + received quantities must not exceed
        # the ordered quantity (a partially received delivery frees its
        # unreceived remainder for a later delivery).
        already = Decimal("0")
        for dl in DeliveryLine.objects.filter(
            order_line_id=order_line.id, delivery__status__in=["scheduled", "received"]
        ):
            if str(dl.delivery.status) == "received":
                # A line missing from the received delivery can come later.
                already += Decimal(dl.quantity_received or 0)
            else:
                already += Decimal(dl.quantity_expected)
        if already + qty_expected > Decimal(order_line.quantity):
            raise ValidationError(
                {"quantity_expected": ["Expected quantity exceeds the ordered quantity."]}
            )
        DeliveryLine.objects.create(
            project=project,
            delivery=delivery,
            order_line=order_line,
            quantity_expected=qty_expected,
        )
    audit_services.record(
        project.id,
        actor,
        audit_events.DELIVERY_SCHEDULED,
        "delivery",
        delivery.id,
        {"order_id": str(locked.id), "status": "scheduled", "expected_on": str(expected_on)},
        request_id,
    )
    return delivery


def _received_total_for_line(order_line_id: Any) -> Decimal:
    total = Decimal("0")
    for dl in DeliveryLine.objects.filter(order_line_id=order_line_id, delivery__status="received"):
        if dl.quantity_received is not None:
            total += Decimal(dl.quantity_received)
    return total


def _recompute_order_status(order: PurchaseOrder) -> None:
    lines = list(PurchaseOrderLine.objects.filter(order_id=order.id))
    if not lines:
        return
    any_received = False
    all_received = True
    for line in lines:
        received = _received_total_for_line(line.id)
        if received > 0:
            any_received = True
        if received < Decimal(line.quantity):
            all_received = False
    if all_received and any_received:
        target = "delivered"
    elif any_received:
        target = "partially_delivered"
    else:
        target = "ordered"
    if target != str(order.status) and workflow.is_po_system_allowed(order, target):
        order.status = target
        order.save(update_fields=["status", "updated_at"])


def _recompute_requirement(
    actor: User, project: Project, requirement_id: Any, request_id: str
) -> None:
    req = Requirement.objects.select_for_update().get(id=requirement_id)
    if req.archived_at is not None:
        return
    approved_qty = Decimal("0")
    for d in Decision.objects.filter(requirement_id=req.id, state="approved"):
        approved_qty += Decimal(d.quantity)
    received = Decimal("0")
    for line in PurchaseOrderLine.objects.filter(
        requirement_id=req.id, order__status__in=["ordered", "partially_delivered", "delivered"]
    ):
        received += _received_total_for_line(line.id)
    if approved_qty <= 0:
        return
    if received <= 0:
        target = "ordered"
    elif received >= approved_qty:
        target = "delivered"
    else:
        target = "partially_delivered"
    if target != str(req.status):
        # Use system service only when the table allows it.
        from apps.requirements import workflow as req_workflow

        if req_workflow.is_system_transition_allowed(req, target):
            set_requirement_status_system(actor, project, req, target, "", request_id)


@transaction.atomic
def receive_delivery(
    actor: User, project: Project, delivery: Delivery, data: dict[str, Any], request_id: str = ""
) -> Delivery:
    _ensure_project_not_archived(project)
    locked = Delivery.objects.select_for_update().get(id=delivery.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Delivery belongs to another project."]})
    if not workflow.is_delivery_manual_allowed(locked, "received"):
        raise workflow.InvalidTransition(f"Cannot transition from {locked.status} to received.")
    order = _lock_order(locked.order_id)
    entries: list[dict[str, Any]] = list(data.get("lines") or [])
    if not entries:
        raise ValidationError({"lines": ["At least one delivery line is required."]})
    affected_req_ids: set[str] = set()
    for entry in entries:
        dl = DeliveryLine.objects.select_for_update().get(
            id=entry["delivery_line"].id, delivery_id=locked.id
        )
        qty_received = _dec(entry.get("quantity_received"), "quantity_received")
        if qty_received <= 0:
            raise ValidationError(
                {"quantity_received": ["Quantity received must be greater than zero."]}
            )
        if qty_received > Decimal(dl.quantity_expected):
            raise OverReceived()
        cumulative = _received_total_for_line(dl.order_line_id) + qty_received
        if cumulative > Decimal(dl.order_line.quantity):
            raise OverReceived()
        dl.quantity_received = qty_received
        dl.save(update_fields=["quantity_received", "updated_at"])
        affected_req_ids.add(str(dl.order_line.requirement_id))
    locked.status = "received"
    locked.received_on = data.get("received_on") or timezone.localdate()
    locked.save(update_fields=["status", "received_on", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.DELIVERY_RECEIVED,
        "delivery",
        locked.id,
        {"order_id": str(order.id), "status": "received", "received_on": str(locked.received_on)},
        request_id,
    )
    _recompute_order_status(order)
    for rid in sorted(affected_req_ids):
        _recompute_requirement(actor, project, rid, request_id)
    return locked


@transaction.atomic
def cancel_delivery(
    actor: User, project: Project, delivery: Delivery, request_id: str = ""
) -> Delivery:
    _ensure_project_not_archived(project)
    locked = Delivery.objects.select_for_update().get(id=delivery.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Delivery belongs to another project."]})
    if not workflow.is_delivery_manual_allowed(locked, "cancelled"):
        raise workflow.InvalidTransition(f"Cannot transition from {locked.status} to cancelled.")
    locked.status = "cancelled"
    locked.save(update_fields=["status", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.DELIVERY_CANCELLED,
        "delivery",
        locked.id,
        {"order_id": str(locked.order_id), "status": "cancelled"},
        request_id,
    )
    return locked

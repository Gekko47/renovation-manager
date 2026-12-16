"""Seed clearly fictional demo data (development/test only; ADR 0035)."""

import io
import os
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import override_settings
from PIL import Image

from apps.accounts.models import User
from apps.budgets import services as budget_services
from apps.comments import services as comment_services
from apps.decisions import services as decision_services
from apps.decisions.models import Decision
from apps.exports import services as export_services
from apps.exports.models import ScheduleRevision
from apps.exports.workflow import RevisionStatus
from apps.media import services as media_services
from apps.media.models import AssetLink, MediaAsset
from apps.media.scan import ScannerUnavailable
from apps.products import services as product_services
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects import services as project_services
from apps.projects.models import Membership, Project, Role
from apps.purchasing import services as purchasing_services
from apps.purchasing.models import (
    Delivery,
    DeliveryLine,
    PurchaseOrder,
    PurchaseOrderLine,
)
from apps.requirements import services as requirement_services
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers import services as supplier_services
from apps.suppliers.models import Supplier, SupplierBranch
from apps.visits import services as visit_services
from apps.visits.models import SupplierVisit, VisitAction

DEMO_PROJECT_NAME = "DEMO: Fictional Renovation"
DEMO_SUPPLIER_NAME = "DEMO Fictional Supplies"
DEMO_BRANCH_NAME = "DEMO Fictional Showroom"
DEMO_OPTION_NAME = "DEMO Chrome Mixer Tap"
DEMO_ASSET_LABEL = "DEMO: Fictional kitchen photo"
DEMO_COMMENT_BODY = "DEMO comment: fictional note for the demo project."
DEMO_ORDER_NOTE = "DEMO fictional purchase order"
DEMO_DELIVERY_NOTE = "DEMO fictional delivery"
DEMO_REVISION_TITLE = "DEMO Schedule Revision 1"
DEMO_PRICE_DATE = date(2026, 1, 15)
DEMO_VISIT_DATE = date(2026, 1, 16)
DEMO_DELIVERY_DATE = date(2026, 2, 10)

DEMO_USERS: tuple[tuple[str, str, str, bool], ...] = (
    ("demo-owner@example.invalid", "Demo Owner", Role.OWNER, True),
    ("demo-editor@example.invalid", "Demo Editor", Role.EDITOR, False),
    ("demo-builder@example.invalid", "Demo Builder", Role.BUILDER, False),
    ("demo-viewer@example.invalid", "Demo Viewer", Role.VIEWER, False),
)


def _seed_allowed() -> bool:
    """Only explicit development/test environments may seed (ADR 0035 decision 1)."""
    env_value = os.environ.get("APP_ENV")
    if env_value is None or env_value.strip().lower() not in {"development", "test"}:
        return False
    app_env = str(getattr(settings, "APP_ENV", "") or "").strip().lower()
    module = str(
        getattr(settings, "SETTINGS_MODULE", "") or os.environ.get("DJANGO_SETTINGS_MODULE", "")
    )
    if module.endswith(".production"):
        return False
    return app_env in {"development", "test"}


def _ensure_user(email: str, display_name: str, can_create_projects: bool) -> User:
    existing = User.objects.filter(email=email).first()
    if existing is not None:
        return existing
    # Unusable password: no demo secret is ever created or printed.
    return User.objects.create_user(
        email=email,
        display_name=display_name,
        password=None,
        can_create_projects=can_create_projects,
    )


def _ensure_membership(owner: User, project: Project, user: User, role: str) -> Membership:
    existing = Membership.objects.filter(
        project=project, user=user, revoked_at__isnull=True
    ).first()
    if existing is not None:
        return existing
    flags: dict[str, Any] = {}
    if role == Role.EDITOR:
        flags["can_approve"] = True
    elif role == Role.BUILDER:
        flags["can_view_prices"] = True
        flags["can_view_orders"] = True
    _invitation, plain = project_services.create_invitation(
        owner,
        project,
        {"email": user.email, "role": role, **flags},
        request_id="seed_demo",
    )
    request = SimpleNamespace(user=user, META={})
    return project_services.accept_invitation(
        request,
        plain,
        request_id="seed_demo",
    )


def _ensure_category(owner: User, project: Project, name: str) -> Category:
    category = Category.objects.filter(
        project=project, name__iexact=name, archived_at__isnull=True
    ).first()
    if category is not None:
        return category
    return requirement_services.create_category(owner, project, {"name": name}, "seed_demo")


def _ensure_room(
    owner: User,
    project: Project,
    name: str,
    room_type: str,
    level: str,
    sort_order: int,
) -> Room:
    room = Room.objects.filter(project=project, name=name, archived_at__isnull=True).first()
    if room is not None:
        return room
    return requirement_services.create_room(
        owner,
        project,
        {
            "name": name,
            "room_type": room_type,
            "level": level,
            "description": "Fictional demo room.",
            "sort_order": sort_order,
        },
        "seed_demo",
    )


def _ensure_requirement(
    owner: User,
    project: Project,
    room: Room,
    category: Category,
    name: str,
    *,
    quantity: str,
    unit: str,
    priority: str,
    estimated_unit_cost: str,
) -> Requirement:
    requirement = Requirement.objects.filter(
        project=project, name=name, archived_at__isnull=True
    ).first()
    if requirement is not None:
        return requirement
    return requirement_services.create_requirement(
        owner,
        project,
        {
            "room": room,
            "category": category,
            "name": name,
            "description": "Fictional demo requirement.",
            "quantity": Decimal(quantity),
            "unit": unit,
            "priority": priority,
            "estimated_unit_cost": Decimal(estimated_unit_cost),
            "needed_by": date(2026, 6, 1),
            "installation_notes": "Demo installation note.",
            "technical_notes": "Demo technical note.",
            "internal_notes": "Demo internal note (fictional).",
        },
        "seed_demo",
    )


def _ensure_supplier(owner: User, project: Project) -> Supplier:
    supplier = Supplier.objects.filter(
        project=project, name=DEMO_SUPPLIER_NAME, archived_at__isnull=True
    ).first()
    if supplier is not None:
        return supplier
    return supplier_services.create_supplier(
        owner,
        project,
        {
            "name": DEMO_SUPPLIER_NAME,
            "supplier_type": "showroom",
            "website": "https://demo-supplier.example.invalid",
            "phone": "+44 0000 000000",
            "email": "demo-supplier@example.invalid",
            "internal_notes": "Fictional demo supplier record.",
        },
        "seed_demo",
    )


def _ensure_branch(owner: User, project: Project, supplier: Supplier) -> SupplierBranch:
    branch = SupplierBranch.objects.filter(
        project=project,
        supplier=supplier,
        name=DEMO_BRANCH_NAME,
        archived_at__isnull=True,
    ).first()
    if branch is not None:
        return branch
    return supplier_services.create_branch(
        owner,
        project,
        supplier,
        {
            "name": DEMO_BRANCH_NAME,
            "address": "1 Example Street, Fictional Town",
            "phone": "+44 0000 000001",
            "email": "showroom@example.invalid",
            "internal_notes": "Fictional demo showroom branch.",
        },
        "seed_demo",
    )


def _ensure_option(owner: User, project: Project, requirement: Requirement) -> ProductOption:
    option = ProductOption.objects.filter(
        project=project,
        requirement=requirement,
        name=DEMO_OPTION_NAME,
        archived_at__isnull=True,
    ).first()
    if option is not None:
        return option
    return product_services.create_option(
        owner,
        project,
        {
            "requirement": requirement,
            "name": DEMO_OPTION_NAME,
            "description": "Fictional demo mixer tap.",
            "manufacturer": "Demo Fixtures Ltd (fictional)",
            "model_number": "DEMO-TAP-01",
            "sku": "DEMO-SKU-001",
            "barcode": "DEMO-BARCODE-1",
            "range_name": "Demo Range",
            "variant": "Chrome",
            "style": "Modern",
            "colour": "Chrome",
            "colour_code": "DEMO-CHROME",
            "finish": "Polished",
            "material": "Brass",
            "width": Decimal("45.000"),
            "height": Decimal("150.000"),
            "depth": Decimal("160.000"),
            "dimension_unit": "mm",
            "specifications": [{"name": "Flow rate", "value": "8", "unit": "l/min"}],
            "warranty_info": "Fictional demo warranty.",
            "certifications": "Fictional demo certification.",
            "product_url": "https://demo-product.example.invalid/tap",
            "installation_notes": "Demo installation note.",
            "technical_notes": "Demo technical note.",
            "internal_notes": "Demo internal note (fictional).",
        },
        "seed_demo",
    )


def _ensure_offer(
    owner: User,
    project: Project,
    option: ProductOption,
    supplier: Supplier,
    branch: SupplierBranch,
) -> Offer:
    offer = Offer.objects.filter(
        project=project,
        option=option,
        supplier=supplier,
        archived_at__isnull=True,
    ).first()
    if offer is None:
        offer = product_services.create_offer(
            owner,
            project,
            option,
            {
                "supplier": supplier,
                "branch": branch,
                "supplier_sku": "DEMO-SUP-SKU-01",
                "availability": "in_stock",
                "lead_time_days": 5,
                "internal_notes": "Fictional demo offer.",
            },
            "seed_demo",
        )
    if not OfferPrice.objects.filter(offer=offer, captured_on=DEMO_PRICE_DATE).exists():
        product_services.add_offer_price(
            owner,
            project,
            offer,
            {
                "amount": Decimal("180.0000"),
                "currency": str(project.currency),
                "tax_basis": str(project.price_basis),
                "tax_rate": str(project.default_tax_rate),
                "captured_on": DEMO_PRICE_DATE,
                "valid_until": date(2026, 3, 15),
                "source": "quote",
                "source_reference": "DEMO-QUOTE-0001",
            },
            "seed_demo",
        )
    return offer


def _ensure_visit(
    owner: User,
    project: Project,
    supplier: Supplier,
    branch: SupplierBranch,
    requirement: Requirement,
    option: ProductOption,
) -> SupplierVisit:
    visit = SupplierVisit.objects.filter(
        project=project, supplier=supplier, visited_on=DEMO_VISIT_DATE
    ).first()
    if visit is None:
        visit = visit_services.create_visit(
            owner,
            project,
            {
                "supplier": supplier,
                "branch": branch,
                "visited_on": DEMO_VISIT_DATE,
                "requirements": [requirement],
                "options": [option],
                "internal_notes": "Fictional demo showroom visit.",
            },
            "seed_demo",
        )
    if not VisitAction.objects.filter(visit=visit, description="DEMO: confirm lead time").exists():
        visit_services.create_action(
            owner,
            project,
            visit,
            {"description": "DEMO: confirm lead time", "due_on": date(2026, 2, 1)},
            "seed_demo",
        )
    return visit


def _ensure_decision(
    owner: User,
    project: Project,
    requirement: Requirement,
    option: ProductOption,
) -> Decision:
    decision = (
        Decision.objects.filter(project=project, requirement=requirement, option=option)
        .order_by("-created_at")
        .first()
    )
    if decision is None or str(decision.state) not in ("proposed", "approved"):
        decision = decision_services.propose_decision(
            owner,
            project,
            requirement,
            option,
            {"quantity": Decimal(requirement.quantity), "note": "DEMO fictional decision."},
            "seed_demo",
        )
    if str(decision.state) == "proposed":
        decision = decision_services.approve_decision(owner, project, decision, "seed_demo")
    return decision


def _ensure_budget(owner: User, project: Project) -> None:
    from apps.budgets.models import BudgetAllocation

    if BudgetAllocation.objects.filter(project=project, scope="project").exists():
        return
    budget_services.create_allocation(
        owner,
        project,
        {
            "scope": "project",
            "amount": Decimal("25000.00"),
            "contingency_amount": Decimal("2500.00"),
            "notes": "Fictional demo budget allocation.",
        },
        "seed_demo",
    )


def _demo_png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), (210, 190, 170)).save(buffer, format="PNG")
    return buffer.getvalue()


def _ensure_asset(owner: User, project: Project) -> MediaAsset:
    asset = (
        MediaAsset.objects.filter(project=project, label=DEMO_ASSET_LABEL)
        .order_by("created_at")
        .first()
    )
    if asset is None:
        asset = media_services.upload_asset(
            owner,
            project,
            SimpleUploadedFile("demo-kitchen.png", _demo_png_bytes(), content_type="image/png"),
            {
                "kind": "photo",
                "label": DEMO_ASSET_LABEL,
                "caption": "Fictional demo media fixture generated locally.",
                "visibility": "internal",
            },
            "seed_demo",
        )
    if str(asset.status) == "pending_scan":
        try:
            media_services.process_asset(asset.id)
        except ScannerUnavailable:
            pass
        asset.refresh_from_db()
    return asset


def _ensure_comment(owner: User, project: Project, requirement: Requirement) -> None:
    from apps.comments.models import Comment

    if Comment.objects.filter(
        project=project, requirement=requirement, author=owner, body=DEMO_COMMENT_BODY
    ).exists():
        return
    member = Membership.objects.filter(project=project, user=owner, revoked_at__isnull=True).first()
    if member is None:
        return
    comment_services.create_comment(
        owner,
        project,
        member,
        {
            "requirement": requirement,
            "body": DEMO_COMMENT_BODY,
            "visibility": "internal",
        },
        "seed_demo",
    )


def _ensure_order(
    owner: User,
    project: Project,
    supplier: Supplier,
    decision: Decision,
    offer: Offer,
    order_line_for_existing: str = "DEMO: Kitchen mixer tap",
) -> tuple[PurchaseOrder, Delivery | None]:
    order = PurchaseOrder.objects.filter(
        project=project, supplier=supplier, internal_notes=DEMO_ORDER_NOTE
    ).first()
    if order is None:
        order = purchasing_services.create_order(
            owner,
            project,
            supplier,
            {
                "expected_on": DEMO_DELIVERY_DATE,
                "delivery_charge": "0.00",
                "internal_notes": DEMO_ORDER_NOTE,
                "lines": [
                    {
                        "decision": decision,
                        "offer": offer,
                        "quantity": Decimal("1"),
                        "description": order_line_for_existing,
                    }
                ],
            },
            "seed_demo",
        )
    if str(order.status) == "draft":
        order = purchasing_services.place_order(owner, project, order, "seed_demo")
    order_line = (
        PurchaseOrderLine.objects.filter(order=order).order_by("position", "created_at").first()
    )
    if order_line is None:
        return order, None
    delivery = Delivery.objects.filter(order=order).order_by("created_at").first()
    if delivery is None:
        delivery = purchasing_services.schedule_delivery(
            owner,
            project,
            order,
            {
                "expected_on": DEMO_DELIVERY_DATE,
                "notes": DEMO_DELIVERY_NOTE,
                "lines": [
                    {
                        "order_line": order_line,
                        "quantity_expected": Decimal(order_line.quantity),
                    }
                ],
            },
            "seed_demo",
        )
    if str(delivery.status) == "scheduled":
        delivery_lines = list(DeliveryLine.objects.filter(delivery=delivery))
        if delivery_lines:
            purchasing_services.receive_delivery(
                owner,
                project,
                delivery,
                {
                    "received_on": DEMO_DELIVERY_DATE,
                    "lines": [
                        {
                            "delivery_line": line,
                            "quantity_received": Decimal(line.quantity_expected),
                        }
                        for line in delivery_lines
                    ],
                },
                "seed_demo",
            )
            delivery.refresh_from_db()
    return order, delivery


def _ensure_revision(owner: User, project: Project) -> ScheduleRevision:
    revision = ScheduleRevision.objects.filter(project=project, title=DEMO_REVISION_TITLE).first()
    if revision is None:
        revision = export_services.issue(
            owner,
            project,
            {
                "title": DEMO_REVISION_TITLE,
                "notes": "Fictional demo schedule revision.",
                "include_prices": True,
                "shared_with_external": False,
            },
            "seed_demo",
        )
    if str(revision.status) == RevisionStatus.GENERATING:
        export_services.generate_revision_files(str(revision.id))
        revision.refresh_from_db()
    return revision


class Command(BaseCommand):
    help = "Seed obviously fictional demo data (development/test only)."

    def handle(self, *args: Any, **options: Any) -> None:
        if not _seed_allowed():
            current = str(getattr(settings, "APP_ENV", "") or "unset")
            raise CommandError(
                "seed_demo is allowed only when APP_ENV is development or test "
                f"(current: {current}); refusing to seed."
            )

        # Seeding is self-contained: no broker/worker or email side effects.
        with (
            override_settings(
                CELERY_TASK_ALWAYS_EAGER=True,
                CELERY_TASK_EAGER_PROPAGATES=True,
                EMAIL_CONFIGURED=False,
            ),
            transaction.atomic(),
        ):
            owner = _ensure_user(DEMO_USERS[0][0], DEMO_USERS[0][1], DEMO_USERS[0][3])
            project = Project.objects.filter(name=DEMO_PROJECT_NAME, created_by=owner).first()
            if project is None:
                project = project_services.create_project(
                    owner,
                    {
                        "name": DEMO_PROJECT_NAME,
                        "description": (
                            "Clearly fictional demo project. All names, addresses and "
                            "contacts use example.invalid domains."
                        ),
                        "address": "1 Example Street, Fictional Town",
                        "currency": str(settings.DEFAULT_CURRENCY),
                        "price_basis": "inclusive",
                        "default_tax_rate": Decimal("20.00"),
                        "timezone": str(settings.TIME_ZONE),
                    },
                )
            requirement_services.seed_default_categories(project, owner)

            for email, display_name, role, can_create in DEMO_USERS[1:]:
                user = _ensure_user(email, display_name, can_create)
                _ensure_membership(owner, project, user, role)

            kitchen = _ensure_room(owner, project, "Kitchen", "kitchen", "Ground floor", 0)
            living_room = _ensure_room(
                owner, project, "Living Room", "living_room", "Ground floor", 1
            )
            kitchen_category = _ensure_category(owner, project, "Kitchen")
            paint_category = _ensure_category(owner, project, "Paint and finishes")

            tap_requirement = _ensure_requirement(
                owner,
                project,
                kitchen,
                kitchen_category,
                "Kitchen mixer tap",
                quantity="1.000",
                unit="each",
                priority="high",
                estimated_unit_cost="180.0000",
            )
            _ensure_requirement(
                owner,
                project,
                living_room,
                paint_category,
                "Living room feature wall paint",
                quantity="12.000",
                unit="litre",
                priority="normal",
                estimated_unit_cost="28.0000",
            )

            supplier = _ensure_supplier(owner, project)
            branch = _ensure_branch(owner, project, supplier)
            option = _ensure_option(owner, project, tap_requirement)
            offer = _ensure_offer(owner, project, option, supplier, branch)
            _ensure_visit(owner, project, supplier, branch, tap_requirement, option)
            decision = _ensure_decision(owner, project, tap_requirement, option)
            _ensure_budget(owner, project)
            asset = _ensure_asset(owner, project)
            if not AssetLink.objects.filter(
                asset=asset, target_type="requirement", target_id=tap_requirement.id
            ).exists():
                media_services.create_asset_link(
                    owner,
                    project,
                    asset,
                    {
                        "target_type": "requirement",
                        "target_id": tap_requirement.id,
                        "is_cover": True,
                    },
                    "seed_demo",
                )
            _ensure_comment(owner, project, tap_requirement)
            order, delivery = _ensure_order(owner, project, supplier, decision, offer)
            revision = _ensure_revision(owner, project)

        delivery_status = (
            "received" if delivery is not None and delivery.status == "received" else "scheduled"
        )
        self.stdout.write(
            self.style.SUCCESS(
                "seed_demo: fictional demo data ready "
                f"(project={DEMO_PROJECT_NAME!r}, order={order.reference}, "
                f"delivery={delivery_status}, revision={revision.number}); "
                "re-running reuses existing demo rows."
            )
        )

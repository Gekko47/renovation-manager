"""S04 permission-matrix harness (plan 5.3): every Phase 2 route x every actor.

Discovery test fails if a project route has no declared expectation.
Extend EXPECTED_TEMPLATES + CASES every phase.
"""

import re
import time
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.urls import get_resolver
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.helpers import NEW_PASSWORD, PASSWORD, csrf_token, post
from apps.audit.models import AuditEvent
from apps.budgets.models import BudgetAllocation
from apps.budgets.views import BudgetAllocationViewSet, BudgetViewSet
from apps.comments.models import Comment
from apps.comments.views import CommentViewSet
from apps.dashboard.views import DashboardViewSet
from apps.decisions.models import Decision
from apps.decisions.views import (
    DecisionActionViewSet,
    DecisionViewSet,
    RequirementTimelineViewSet,
)
from apps.exports import project_export
from apps.exports.models import ScheduleRevision
from apps.exports.views import ProjectExportViewSet, ReportViewSet, ScheduleRevisionViewSet
from apps.imports.models import ImportJob
from apps.imports.views import ImportJobViewSet
from apps.media.models import AssetLink, MediaAsset
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import make_png_bytes
from apps.media.views import MediaAssetViewSet
from apps.ocr.models import OcrResult
from apps.ocr.views import OcrJobViewSet
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.products.views import (
    OfferPriceViewSet,
    OfferViewSet,
    PhotoViewSet,
    ProductOptionViewSet,
    RequirementComparisonViewSet,
    RoomItemViewSet,
)
from apps.projects import capabilities as caps_module
from apps.projects.models import Invitation, Membership, Project, Role
from apps.projects.tests.helpers import (
    add_member,
    anon_client,
    client_for,
    make_project,
    make_user,
    patch,
    set_expired,
    set_revoked,
)
from apps.projects.views import (
    AuditEventViewSet,
    InvitationViewSet,
    MembershipViewSet,
    ProjectViewSet,
)
from apps.purchasing.models import Delivery, DeliveryLine, PurchaseOrder, PurchaseOrderLine
from apps.purchasing.views import DeliveryViewSet, PurchaseOrderViewSet
from apps.requirements.models import Category, Requirement, Room
from apps.requirements.views import CategoryViewSet, RequirementViewSet, RoomViewSet
from apps.sorting.models import SortPhoto
from apps.sorting.views import SortPhotoViewSet
from apps.suppliers.models import Supplier, SupplierBranch
from apps.suppliers.views import SupplierBranchViewSet, SupplierViewSet
from apps.visits.models import SupplierVisit, VisitAction
from apps.visits.views import (
    SupplierOverviewViewSet,
    SupplierProductViewSet,
    SupplierVisitViewSet,
    VisitActionViewSet,
)

EXPECTED_TEMPLATES = {
    "/api/v1/projects/",
    "/api/v1/projects/{id}/",
    "/api/v1/projects/{id}/archive/",
    "/api/v1/projects/{id}/restore/",
    "/api/v1/projects/{id}/members/",
    "/api/v1/projects/{id}/members/{id}/",
    "/api/v1/projects/{id}/members/{id}/revoke/",
    "/api/v1/projects/{id}/invitations/",
    "/api/v1/projects/{id}/invitations/{id}/",
    "/api/v1/projects/{id}/invitations/{id}/revoke/",
    "/api/v1/projects/{id}/audit-events/",
    "/api/v1/projects/{id}/audit-events/{id}/",
    "/api/v1/invitations/{token}/",
    "/api/v1/invitations/{token}/accept/",
    "/api/v1/projects/{id}/categories/",
    "/api/v1/projects/{id}/categories/{id}/",
    "/api/v1/projects/{id}/categories/{id}/archive/",
    "/api/v1/projects/{id}/categories/{id}/restore/",
    "/api/v1/projects/{id}/rooms/",
    "/api/v1/projects/{id}/rooms/{id}/",
    "/api/v1/projects/{id}/rooms/{id}/archive/",
    "/api/v1/projects/{id}/rooms/{id}/restore/",
    "/api/v1/projects/{id}/requirements/",
    "/api/v1/projects/{id}/requirements/{id}/",
    "/api/v1/projects/{id}/requirements/{id}/archive/",
    "/api/v1/projects/{id}/requirements/{id}/restore/",
    "/api/v1/projects/{id}/requirements/{id}/transition/",
    "/api/v1/projects/{id}/requirements/{id}/history/",
    "/api/v1/projects/{id}/dashboard/",
    "/api/v1/projects/{id}/assets/",
    "/api/v1/projects/{id}/assets/{id}/",
    "/api/v1/projects/{id}/assets/{id}/share/",
    "/api/v1/projects/{id}/assets/{id}/unshare/",
    "/api/v1/projects/{id}/assets/{id}/links/",
    "/api/v1/projects/{id}/assets/{id}/links/{link_id}/",
    "/api/v1/projects/{id}/assets/{id}/content/",
    "/api/v1/projects/{id}/suppliers/",
    "/api/v1/projects/{id}/suppliers/{id}/",
    "/api/v1/projects/{id}/suppliers/{id}/archive/",
    "/api/v1/projects/{id}/suppliers/{id}/restore/",
    "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/",
    "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/",
    "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/archive/",
    "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/restore/",
    "/api/v1/projects/{id}/options/",
    "/api/v1/projects/{id}/options/{id}/",
    "/api/v1/projects/{id}/options/{id}/complete/",
    "/api/v1/projects/{id}/options/{id}/status/",
    "/api/v1/projects/{id}/options/{id}/archive/",
    "/api/v1/projects/{id}/options/{id}/restore/",
    "/api/v1/projects/{id}/options/{id}/preferred-offer/",
    "/api/v1/projects/{id}/options/{option_id}/offers/",
    "/api/v1/projects/{id}/options/{option_id}/offers/{id}/",
    "/api/v1/projects/{id}/options/{option_id}/offers/{id}/archive/",
    "/api/v1/projects/{id}/options/{option_id}/offers/{id}/restore/",
    "/api/v1/projects/{id}/options/{option_id}/offers/{offer_id}/prices/",
    "/api/v1/projects/{id}/requirements/{id}/comparison/",
    "/api/v1/projects/{id}/room-items/",
    "/api/v1/projects/{id}/photos/",
    "/api/v1/projects/{id}/photos/summary/",
    "/api/v1/projects/{id}/supplier-overviews/",
    "/api/v1/projects/{id}/suppliers/{supplier_id}/products/",
    "/api/v1/projects/{id}/visits/",
    "/api/v1/projects/{id}/visits/{id}/",
    "/api/v1/projects/{id}/visits/{id}/archive/",
    "/api/v1/projects/{id}/visits/{id}/restore/",
    "/api/v1/projects/{id}/visits/{visit_id}/actions/",
    "/api/v1/projects/{id}/visits/{visit_id}/actions/{id}/",
    "/api/v1/projects/{id}/visits/{visit_id}/actions/{id}/complete/",
    "/api/v1/projects/{id}/requirements/{requirement_id}/decisions/",
    "/api/v1/projects/{id}/decisions/{id}/approve/",
    "/api/v1/projects/{id}/decisions/{id}/decline/",
    "/api/v1/projects/{id}/decisions/{id}/revoke/",
    "/api/v1/projects/{id}/comments/",
    "/api/v1/projects/{id}/purchase-orders/",
    "/api/v1/projects/{id}/purchase-orders/{id}/",
    "/api/v1/projects/{id}/purchase-orders/{id}/lines/",
    "/api/v1/projects/{id}/purchase-orders/{id}/lines/{line_id}/",
    "/api/v1/projects/{id}/purchase-orders/{id}/place/",
    "/api/v1/projects/{id}/purchase-orders/{id}/cancel/",
    "/api/v1/projects/{id}/purchase-orders/approved-items/",
    "/api/v1/projects/{id}/deliveries/",
    "/api/v1/projects/{id}/deliveries/{id}/receive/",
    "/api/v1/projects/{id}/deliveries/{id}/cancel/",
    "/api/v1/projects/{id}/budget/",
    "/api/v1/projects/{id}/budget/allocations/",
    "/api/v1/projects/{id}/budget/allocations/{id}/",
    "/api/v1/projects/{id}/schedule-revisions/",
    "/api/v1/projects/{id}/schedule-revisions/{id}/",
    "/api/v1/projects/{id}/schedule-revisions/{id}/pdf/",
    "/api/v1/projects/{id}/schedule-revisions/{id}/csv/",
    "/api/v1/projects/{id}/exports/",
    "/api/v1/projects/{id}/exports/{id}/download/",
    "/api/v1/projects/{id}/reports/budget-summary.csv/",
    "/api/v1/projects/{id}/reports/requirements.csv/",
    "/api/v1/projects/{id}/reports/comparison.csv/",
    "/api/v1/projects/{id}/imports/",
    "/api/v1/projects/{id}/imports/{id}/",
    "/api/v1/projects/{id}/ocr-jobs/",
    "/api/v1/projects/{id}/ocr-jobs/{id}/",
    "/api/v1/projects/{id}/sort-photos/",
    "/api/v1/projects/{id}/sort-photos/place/",
    "/api/v1/projects/{id}/sort-photos/dismiss/",
}

PUBLIC_TEMPLATES = {
    "/api/v1/invitations/{token}/",
    "/api/v1/invitations/{token}/accept/",
}

# route_key -> URL template (values must cover every non-public template)
ROUTE_TEMPLATES: dict[str, str] = {
    "project_list": "/api/v1/projects/",
    "project_create": "/api/v1/projects/",
    "project_detail": "/api/v1/projects/{id}/",
    "project_patch": "/api/v1/projects/{id}/",
    "project_archive": "/api/v1/projects/{id}/archive/",
    "project_restore": "/api/v1/projects/{id}/restore/",
    "members_list": "/api/v1/projects/{id}/members/",
    "member_patch": "/api/v1/projects/{id}/members/{id}/",
    "member_revoke": "/api/v1/projects/{id}/members/{id}/revoke/",
    "invitations_list": "/api/v1/projects/{id}/invitations/",
    "invitation_create": "/api/v1/projects/{id}/invitations/",
    "invitation_detail": "/api/v1/projects/{id}/invitations/{id}/",
    "invitation_revoke": "/api/v1/projects/{id}/invitations/{id}/revoke/",
    "audit_list": "/api/v1/projects/{id}/audit-events/",
    "audit_detail": "/api/v1/projects/{id}/audit-events/{id}/",
    "categories_list": "/api/v1/projects/{id}/categories/",
    "category_create": "/api/v1/projects/{id}/categories/",
    "category_detail": "/api/v1/projects/{id}/categories/{id}/",
    "category_patch": "/api/v1/projects/{id}/categories/{id}/",
    "category_archive": "/api/v1/projects/{id}/categories/{id}/archive/",
    "category_restore": "/api/v1/projects/{id}/categories/{id}/restore/",
    "rooms_list": "/api/v1/projects/{id}/rooms/",
    "room_create": "/api/v1/projects/{id}/rooms/",
    "room_detail": "/api/v1/projects/{id}/rooms/{id}/",
    "room_patch": "/api/v1/projects/{id}/rooms/{id}/",
    "room_archive": "/api/v1/projects/{id}/rooms/{id}/archive/",
    "room_restore": "/api/v1/projects/{id}/rooms/{id}/restore/",
    "requirements_list": "/api/v1/projects/{id}/requirements/",
    "requirement_create": "/api/v1/projects/{id}/requirements/",
    "requirement_detail": "/api/v1/projects/{id}/requirements/{id}/",
    "requirement_patch": "/api/v1/projects/{id}/requirements/{id}/",
    "requirement_archive": "/api/v1/projects/{id}/requirements/{id}/archive/",
    "requirement_restore": "/api/v1/projects/{id}/requirements/{id}/restore/",
    "requirement_transition": "/api/v1/projects/{id}/requirements/{id}/transition/",
    "requirement_history": "/api/v1/projects/{id}/requirements/{id}/history/",
    "dashboard": "/api/v1/projects/{id}/dashboard/",
    "assets_list": "/api/v1/projects/{id}/assets/",
    "asset_create": "/api/v1/projects/{id}/assets/",
    "asset_detail": "/api/v1/projects/{id}/assets/{id}/",
    "asset_patch": "/api/v1/projects/{id}/assets/{id}/",
    "asset_delete": "/api/v1/projects/{id}/assets/{id}/",
    "asset_share": "/api/v1/projects/{id}/assets/{id}/share/",
    "asset_unshare": "/api/v1/projects/{id}/assets/{id}/unshare/",
    "asset_link_create": "/api/v1/projects/{id}/assets/{id}/links/",
    "asset_link_delete": "/api/v1/projects/{id}/assets/{id}/links/{link_id}/",
    "asset_content": "/api/v1/projects/{id}/assets/{id}/content/",
    "suppliers_list": "/api/v1/projects/{id}/suppliers/",
    "supplier_create": "/api/v1/projects/{id}/suppliers/",
    "supplier_detail": "/api/v1/projects/{id}/suppliers/{id}/",
    "supplier_patch": "/api/v1/projects/{id}/suppliers/{id}/",
    "supplier_archive": "/api/v1/projects/{id}/suppliers/{id}/archive/",
    "supplier_restore": "/api/v1/projects/{id}/suppliers/{id}/restore/",
    "branches_list": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/",
    "branch_create": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/",
    "branch_detail": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/",
    "branch_patch": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/",
    "branch_archive": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/archive/",
    "branch_restore": "/api/v1/projects/{id}/suppliers/{supplier_id}/branches/{id}/restore/",
    "options_list": "/api/v1/projects/{id}/options/",
    "option_create": "/api/v1/projects/{id}/options/",
    "option_detail": "/api/v1/projects/{id}/options/{id}/",
    "option_patch": "/api/v1/projects/{id}/options/{id}/",
    "option_complete": "/api/v1/projects/{id}/options/{id}/complete/",
    "option_status": "/api/v1/projects/{id}/options/{id}/status/",
    "option_archive": "/api/v1/projects/{id}/options/{id}/archive/",
    "option_restore": "/api/v1/projects/{id}/options/{id}/restore/",
    "option_preferred": "/api/v1/projects/{id}/options/{id}/preferred-offer/",
    "offers_list": "/api/v1/projects/{id}/options/{option_id}/offers/",
    "offer_create": "/api/v1/projects/{id}/options/{option_id}/offers/",
    "offer_detail": "/api/v1/projects/{id}/options/{option_id}/offers/{id}/",
    "offer_patch": "/api/v1/projects/{id}/options/{option_id}/offers/{id}/",
    "offer_archive": "/api/v1/projects/{id}/options/{option_id}/offers/{id}/archive/",
    "offer_restore": "/api/v1/projects/{id}/options/{option_id}/offers/{id}/restore/",
    "prices_list": "/api/v1/projects/{id}/options/{option_id}/offers/{offer_id}/prices/",
    "price_create": "/api/v1/projects/{id}/options/{option_id}/offers/{offer_id}/prices/",
    "comparison": "/api/v1/projects/{id}/requirements/{id}/comparison/",
    "room_items": "/api/v1/projects/{id}/room-items/",
    "photos": "/api/v1/projects/{id}/photos/",
    "photo_summary": "/api/v1/projects/{id}/photos/summary/",
    "supplier_overviews": "/api/v1/projects/{id}/supplier-overviews/",
    "supplier_products": "/api/v1/projects/{id}/suppliers/{supplier_id}/products/",
    "visits_list": "/api/v1/projects/{id}/visits/",
    "visit_create": "/api/v1/projects/{id}/visits/",
    "visit_detail": "/api/v1/projects/{id}/visits/{id}/",
    "visit_patch": "/api/v1/projects/{id}/visits/{id}/",
    "visit_archive": "/api/v1/projects/{id}/visits/{id}/archive/",
    "visit_restore": "/api/v1/projects/{id}/visits/{id}/restore/",
    "visit_actions_list": "/api/v1/projects/{id}/visits/{visit_id}/actions/",
    "visit_action_create": "/api/v1/projects/{id}/visits/{visit_id}/actions/",
    "visit_action_detail": "/api/v1/projects/{id}/visits/{visit_id}/actions/{id}/",
    "visit_action_patch": "/api/v1/projects/{id}/visits/{visit_id}/actions/{id}/",
    "visit_action_complete": "/api/v1/projects/{id}/visits/{visit_id}/actions/{id}/complete/",
    "decisions_list": "/api/v1/projects/{id}/requirements/{requirement_id}/decisions/",
    "decision_create": "/api/v1/projects/{id}/requirements/{requirement_id}/decisions/",
    "decision_approve": "/api/v1/projects/{id}/decisions/{id}/approve/",
    "decision_decline": "/api/v1/projects/{id}/decisions/{id}/decline/",
    "decision_revoke": "/api/v1/projects/{id}/decisions/{id}/revoke/",
    "comments_list": "/api/v1/projects/{id}/comments/",
    "comment_create": "/api/v1/projects/{id}/comments/",
    "orders_list": "/api/v1/projects/{id}/purchase-orders/",
    "order_create": "/api/v1/projects/{id}/purchase-orders/",
    "order_detail": "/api/v1/projects/{id}/purchase-orders/{id}/",
    "order_patch": "/api/v1/projects/{id}/purchase-orders/{id}/",
    "order_add_line": "/api/v1/projects/{id}/purchase-orders/{id}/lines/",
    "order_update_line": "/api/v1/projects/{id}/purchase-orders/{id}/lines/{line_id}/",
    "order_remove_line": "/api/v1/projects/{id}/purchase-orders/{id}/lines/{line_id}/",
    "order_place": "/api/v1/projects/{id}/purchase-orders/{id}/place/",
    "order_cancel": "/api/v1/projects/{id}/purchase-orders/{id}/cancel/",
    "approved_items": "/api/v1/projects/{id}/purchase-orders/approved-items/",
    "deliveries_list": "/api/v1/projects/{id}/deliveries/",
    "delivery_create": "/api/v1/projects/{id}/deliveries/",
    "delivery_receive": "/api/v1/projects/{id}/deliveries/{id}/receive/",
    "delivery_cancel": "/api/v1/projects/{id}/deliveries/{id}/cancel/",
    "budget_summary": "/api/v1/projects/{id}/budget/",
    "budget_allocations_list": "/api/v1/projects/{id}/budget/allocations/",
    "budget_allocation_create": "/api/v1/projects/{id}/budget/allocations/",
    "budget_allocation_patch": "/api/v1/projects/{id}/budget/allocations/{id}/",
    "revisions_list": "/api/v1/projects/{id}/schedule-revisions/",
    "revision_create": "/api/v1/projects/{id}/schedule-revisions/",
    "revision_detail": "/api/v1/projects/{id}/schedule-revisions/{id}/",
    "revision_pdf": "/api/v1/projects/{id}/schedule-revisions/{id}/pdf/",
    "revision_csv": "/api/v1/projects/{id}/schedule-revisions/{id}/csv/",
    "exports_list": "/api/v1/projects/{id}/exports/",
    "export_create": "/api/v1/projects/{id}/exports/",
    "export_download": "/api/v1/projects/{id}/exports/{id}/download/",
    "report_budget_summary": "/api/v1/projects/{id}/reports/budget-summary.csv/",
    "report_requirements": "/api/v1/projects/{id}/reports/requirements.csv/",
    "report_comparison": "/api/v1/projects/{id}/reports/comparison.csv/",
    "import_create": "/api/v1/projects/{id}/imports/",
    "import_detail": "/api/v1/projects/{id}/imports/{id}/",
    "ocr_create": "/api/v1/projects/{id}/ocr-jobs/",
    "ocr_detail": "/api/v1/projects/{id}/ocr-jobs/{id}/",
    "sort_list": "/api/v1/projects/{id}/sort-photos/",
    "sort_create": "/api/v1/projects/{id}/sort-photos/",
    "sort_place": "/api/v1/projects/{id}/sort-photos/place/",
    "sort_dismiss": "/api/v1/projects/{id}/sort-photos/dismiss/",
}

# route_key -> (viewset class, action, success status) for capability linkage.
# project_create is excluded from derivation: it is gated by
# user.can_create_projects in the service, not only by capability_map.
ROUTE_CAPABILITY: dict[str, tuple[Any, str, int]] = {
    "project_list": (ProjectViewSet, "list", 200),
    "project_detail": (ProjectViewSet, "retrieve", 200),
    "project_patch": (ProjectViewSet, "partial_update", 200),
    "project_archive": (ProjectViewSet, "archive", 200),
    "project_restore": (ProjectViewSet, "restore", 200),
    "members_list": (MembershipViewSet, "list", 200),
    "member_patch": (MembershipViewSet, "partial_update", 200),
    "member_revoke": (MembershipViewSet, "revoke", 200),
    "invitations_list": (InvitationViewSet, "list", 200),
    "invitation_create": (InvitationViewSet, "create", 201),
    "invitation_detail": (InvitationViewSet, "retrieve", 200),
    "invitation_revoke": (InvitationViewSet, "revoke", 200),
    "audit_list": (AuditEventViewSet, "list", 200),
    "audit_detail": (AuditEventViewSet, "retrieve", 200),
    "categories_list": (CategoryViewSet, "list", 200),
    "category_create": (CategoryViewSet, "create", 201),
    "category_detail": (CategoryViewSet, "retrieve", 200),
    "category_patch": (CategoryViewSet, "partial_update", 200),
    "category_archive": (CategoryViewSet, "archive", 200),
    "category_restore": (CategoryViewSet, "restore", 200),
    "rooms_list": (RoomViewSet, "list", 200),
    "room_create": (RoomViewSet, "create", 201),
    "room_detail": (RoomViewSet, "retrieve", 200),
    "room_patch": (RoomViewSet, "partial_update", 200),
    "room_archive": (RoomViewSet, "archive", 200),
    "room_restore": (RoomViewSet, "restore", 200),
    "requirements_list": (RequirementViewSet, "list", 200),
    "requirement_create": (RequirementViewSet, "create", 201),
    "requirement_detail": (RequirementViewSet, "retrieve", 200),
    "requirement_patch": (RequirementViewSet, "partial_update", 200),
    "requirement_archive": (RequirementViewSet, "archive", 200),
    "requirement_restore": (RequirementViewSet, "restore", 200),
    "requirement_transition": (RequirementViewSet, "transition", 200),
    "requirement_history": (RequirementTimelineViewSet, "history", 200),
    "dashboard": (DashboardViewSet, "list", 200),
    "assets_list": (MediaAssetViewSet, "list", 200),
    "asset_create": (MediaAssetViewSet, "create", 202),
    "asset_detail": (MediaAssetViewSet, "retrieve", 200),
    "asset_patch": (MediaAssetViewSet, "partial_update", 200),
    "asset_delete": (MediaAssetViewSet, "destroy", 204),
    "asset_share": (MediaAssetViewSet, "share", 200),
    "asset_unshare": (MediaAssetViewSet, "unshare", 200),
    "asset_link_create": (MediaAssetViewSet, "create_link", 201),
    "asset_link_delete": (MediaAssetViewSet, "unlink", 204),
    "asset_content": (MediaAssetViewSet, "content", 200),
    "suppliers_list": (SupplierViewSet, "list", 200),
    "supplier_create": (SupplierViewSet, "create", 201),
    "supplier_detail": (SupplierViewSet, "retrieve", 200),
    "supplier_patch": (SupplierViewSet, "partial_update", 200),
    "supplier_archive": (SupplierViewSet, "archive", 200),
    "supplier_restore": (SupplierViewSet, "restore", 200),
    "branches_list": (SupplierBranchViewSet, "list", 200),
    "branch_create": (SupplierBranchViewSet, "create", 201),
    "branch_detail": (SupplierBranchViewSet, "retrieve", 200),
    "branch_patch": (SupplierBranchViewSet, "partial_update", 200),
    "branch_archive": (SupplierBranchViewSet, "archive", 200),
    "branch_restore": (SupplierBranchViewSet, "restore", 200),
    "options_list": (ProductOptionViewSet, "list", 200),
    "option_create": (ProductOptionViewSet, "create", 201),
    "option_detail": (ProductOptionViewSet, "retrieve", 200),
    "option_patch": (ProductOptionViewSet, "partial_update", 200),
    "option_complete": (ProductOptionViewSet, "complete", 200),
    "option_status": (ProductOptionViewSet, "status", 200),
    "option_archive": (ProductOptionViewSet, "archive", 200),
    "option_restore": (ProductOptionViewSet, "restore", 200),
    "option_preferred": (ProductOptionViewSet, "preferred_offer", 200),
    "offers_list": (OfferViewSet, "list", 200),
    "offer_create": (OfferViewSet, "create", 201),
    "offer_detail": (OfferViewSet, "retrieve", 200),
    "offer_patch": (OfferViewSet, "partial_update", 200),
    "offer_archive": (OfferViewSet, "archive", 200),
    "offer_restore": (OfferViewSet, "restore", 200),
    "prices_list": (OfferPriceViewSet, "list", 200),
    "price_create": (OfferPriceViewSet, "create", 201),
    "comparison": (RequirementComparisonViewSet, "retrieve", 200),
    "room_items": (RoomItemViewSet, "list", 200),
    "photos": (PhotoViewSet, "list", 200),
    "photo_summary": (PhotoViewSet, "summary", 200),
    "supplier_overviews": (SupplierOverviewViewSet, "list", 200),
    "supplier_products": (SupplierProductViewSet, "list", 200),
    "visits_list": (SupplierVisitViewSet, "list", 200),
    "visit_create": (SupplierVisitViewSet, "create", 201),
    "visit_detail": (SupplierVisitViewSet, "retrieve", 200),
    "visit_patch": (SupplierVisitViewSet, "partial_update", 200),
    "visit_archive": (SupplierVisitViewSet, "archive", 200),
    "visit_restore": (SupplierVisitViewSet, "restore", 200),
    "visit_actions_list": (VisitActionViewSet, "list", 200),
    "visit_action_create": (VisitActionViewSet, "create", 201),
    "visit_action_detail": (VisitActionViewSet, "retrieve", 200),
    "visit_action_patch": (VisitActionViewSet, "partial_update", 200),
    "visit_action_complete": (VisitActionViewSet, "complete", 200),
    "decisions_list": (DecisionViewSet, "list", 200),
    "decision_create": (DecisionViewSet, "create", 201),
    "decision_approve": (DecisionActionViewSet, "approve", 200),
    "decision_decline": (DecisionActionViewSet, "decline", 200),
    "decision_revoke": (DecisionActionViewSet, "revoke", 200),
    "comments_list": (CommentViewSet, "list", 200),
    "comment_create": (CommentViewSet, "create", 201),
    "orders_list": (PurchaseOrderViewSet, "list", 200),
    "order_create": (PurchaseOrderViewSet, "create", 201),
    "order_detail": (PurchaseOrderViewSet, "retrieve", 200),
    "order_patch": (PurchaseOrderViewSet, "partial_update", 200),
    "order_add_line": (PurchaseOrderViewSet, "add_line", 201),
    "order_update_line": (PurchaseOrderViewSet, "update_line", 200),
    "order_remove_line": (PurchaseOrderViewSet, "remove_line", 204),
    "order_place": (PurchaseOrderViewSet, "place", 200),
    "order_cancel": (PurchaseOrderViewSet, "cancel", 200),
    "approved_items": (PurchaseOrderViewSet, "approved_items", 200),
    "deliveries_list": (DeliveryViewSet, "list", 200),
    "delivery_create": (DeliveryViewSet, "create", 201),
    "delivery_receive": (DeliveryViewSet, "receive", 200),
    "delivery_cancel": (DeliveryViewSet, "cancel", 200),
    "budget_summary": (BudgetViewSet, "summary", 200),
    "budget_allocations_list": (BudgetAllocationViewSet, "list", 200),
    "budget_allocation_create": (BudgetAllocationViewSet, "create", 201),
    "budget_allocation_patch": (BudgetAllocationViewSet, "partial_update", 200),
    "revisions_list": (ScheduleRevisionViewSet, "list", 200),
    "revision_create": (ScheduleRevisionViewSet, "create", 201),
    "revision_detail": (ScheduleRevisionViewSet, "retrieve", 200),
    "revision_pdf": (ScheduleRevisionViewSet, "pdf", 200),
    "revision_csv": (ScheduleRevisionViewSet, "csv", 200),
    "exports_list": (ProjectExportViewSet, "list", 200),
    "export_create": (ProjectExportViewSet, "create", 202),
    "export_download": (ProjectExportViewSet, "download", 200),
    "report_budget_summary": (ReportViewSet, "budget_summary", 200),
    "report_requirements": (ReportViewSet, "requirements", 200),
    "report_comparison": (ReportViewSet, "comparison", 200),
    "import_create": (ImportJobViewSet, "create", 202),
    "import_detail": (ImportJobViewSet, "retrieve", 200),
    "ocr_create": (OcrJobViewSet, "create", 202),
    "ocr_detail": (OcrJobViewSet, "retrieve", 200),
    "sort_list": (SortPhotoViewSet, "list", 200),
    "sort_create": (SortPhotoViewSet, "create", 201),
    "sort_place": (SortPhotoViewSet, "place", 200),
    "sort_dismiss": (SortPhotoViewSet, "dismiss", 204),
}


def _normalize(route: str) -> str:
    # Router regex patterns: ^projects/(?P<pk>[^/.]+)/archive/$
    route = route.strip()
    route = re.sub(r"\(\?P<(\w+)>[^)]+\)", r"{\1}", route)
    route = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", route)
    route = route.strip("^$")
    route = route.replace("{pk}", "{id}").replace("{project_id}", "{id}")
    return route


def _templates() -> set[str]:
    found: set[str] = set()

    def walk(patterns: Any, prefix: str = "") -> None:
        for pattern in patterns:
            route = _normalize(str(getattr(pattern, "pattern", "")))
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns, prefix + route)
                continue
            full = prefix + route
            if "projects/" not in full and "invitations/" not in full:
                continue
            found.add("/" + full.lstrip("/").rstrip("/") + "/")

    walk(get_resolver().url_patterns)
    return found


def test_s04_all_project_routes_have_declared_expectations() -> None:
    found = _templates()
    missing = EXPECTED_TEMPLATES - found
    extra = found - EXPECTED_TEMPLATES
    assert not missing, f"missing routes: {missing}"
    assert not extra, f"undeclared routes (add matrix expectations): {extra}"


def _scenario(actor_kind: str) -> dict[str, Any]:
    """Fresh project per case so mutating routes stay isolated."""
    cache.clear()
    owner = make_user(f"owner-{actor_kind}@example.com")
    project = make_project(owner)
    dummy = make_user(f"dummy-{actor_kind}@example.com")
    dummy_membership = add_member(project, dummy, Role.EDITOR)
    invitation = Invitation.objects.create(
        project=project,
        email=f"inv-{actor_kind}@example.com",
        role=Role.VIEWER,
        token_hash="x" * 64,
        expires_at=project.created_at,
        invited_by=owner,
    )
    actors: dict[str, Any] = {"owner": owner}
    memberships: dict[str, Any] = {}
    for role in ("editor", "builder", "viewer"):
        user = make_user(f"{role}-{actor_kind}@example.com", can_create=False)
        memberships[role] = add_member(project, user, role)
        actors[role] = user
    revoked_user = make_user(f"revoked-{actor_kind}@example.com", can_create=False)
    revoked_m = add_member(project, revoked_user, Role.EDITOR)
    set_revoked(revoked_m, owner)
    actors["revoked"] = revoked_user
    expired_user = make_user(f"expired-{actor_kind}@example.com", can_create=False)
    expired_m = add_member(project, expired_user, Role.EDITOR)
    set_expired(expired_m)
    actors["expired"] = expired_user
    actors["nonmember"] = make_user(f"nonmember-{actor_kind}@example.com", can_create=False)
    audit_event = AuditEvent.objects.filter(project_id=project.id).first()
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    room = Room.objects.create(project=project, name="MatrixRoom", room_type="kitchen")
    requirement = Requirement.objects.create(
        project=project,
        category=category,
        room=room,
        name="MatrixReq",
        quantity="1",
        status="approved",
    )
    storage = get_media_storage()
    storage.save(
        "assets/matrix/original.png",
        ContentFile(make_png_bytes()),
    )
    asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        label="MatrixAsset",
        content_type="image/png",
        size_bytes=10,
        sha256="a" * 64,
        status="ready",
        visibility="shared",
        storage_key="assets/matrix/original.png",
        uploaded_by=owner,
    )
    asset_link = AssetLink.objects.create(
        project=project, asset=asset, target_type="room", target_id=room.id
    )
    supplier = Supplier.objects.create(
        project=project, name="MatrixSupplier", supplier_type="retailer"
    )
    branch = SupplierBranch.objects.create(project=project, supplier=supplier, name="MatrixBranch")
    option = ProductOption.objects.create(
        project=project, requirement=requirement, name="MatrixOption", status="approved"
    )
    draft_option = ProductOption.objects.create(
        project=project, requirement=None, is_draft=True, name="MatrixDraft"
    )
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
    offer2 = Offer.objects.create(project=project, option=option, supplier=supplier)
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    price = OfferPrice.objects.create(
        project=project,
        offer=offer,
        amount="10.0000",
        currency="GBP",
        tax_basis="inclusive",
        captured_on="2026-01-01",
        created_by=owner,
    )
    visit = SupplierVisit.objects.create(
        project=project, supplier=supplier, branch=branch, visited_on="2026-01-15", visited_by=owner
    )
    visit_action = VisitAction.objects.create(
        project=project, visit=visit, description="Matrix follow-up", due_on="2026-02-01"
    )
    option2 = ProductOption.objects.create(
        project=project, requirement=requirement, name="MatrixOption2", status="candidate"
    )
    decision = Decision.objects.create(
        project=project,
        requirement=requirement,
        option=option2,
        quantity="1",
        state="proposed",
        is_exclusive=True,
        proposed_by=owner,
    )
    purchase_decision = Decision.objects.create(
        project=project,
        requirement=requirement,
        option=option,
        quantity="5",
        state="approved",
        is_exclusive=False,
        proposed_by=owner,
        decided_by=owner,
    )
    order = PurchaseOrder.objects.create(
        project=project, supplier=supplier, reference="PO-9001", status="draft", created_by=owner
    )
    order_line = PurchaseOrderLine.objects.create(
        project=project,
        order=order,
        decision=purchase_decision,
        requirement=requirement,
        offer=offer,
        quantity="1",
        unit_price="10.0000",
        currency="GBP",
        tax_basis="inclusive",
        tax_rate="20.00",
        product_snapshot={"schema_version": 1},
    )
    placed_order = PurchaseOrder.objects.create(
        project=project, supplier=supplier, reference="PO-9002", status="ordered", created_by=owner
    )
    placed_line = PurchaseOrderLine.objects.create(
        project=project,
        order=placed_order,
        decision=purchase_decision,
        requirement=requirement,
        offer=offer,
        quantity="2",
        unit_price="10.0000",
        currency="GBP",
        tax_basis="inclusive",
        tax_rate="20.00",
        product_snapshot={"schema_version": 1},
    )
    delivery = Delivery.objects.create(
        project=project, order=placed_order, expected_on="2026-02-01", status="scheduled"
    )
    delivery_line = DeliveryLine.objects.create(
        project=project, delivery=delivery, order_line=placed_line, quantity_expected="1"
    )
    comment = Comment.objects.create(
        project=project,
        requirement=requirement,
        author=owner,
        body="Matrix comment",
        visibility="shared",
    )
    budget_allocation = BudgetAllocation.objects.create(
        project=project, scope="project", amount="100.00", updated_by=owner
    )
    revision_pdf_asset = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Matrix PDF",
        content_type="application/pdf",
        size_bytes=10,
        sha256="b" * 64,
        status="ready",
        storage_key="assets/matrix/original.png",
        uploaded_by=owner,
    )
    revision_csv_asset = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Matrix CSV",
        content_type="text/csv",
        size_bytes=10,
        sha256="c" * 64,
        status="ready",
        storage_key="assets/matrix/original.png",
        uploaded_by=owner,
    )
    schedule_revision = ScheduleRevision.objects.create(
        project=project,
        number=1,
        title="Matrix revision",
        shared_with_external=True,
        include_prices=False,
        status="ready",
        snapshot={"schema_version": 1, "rows": []},
        snapshot_sha256="d" * 64,
        pdf_asset=revision_pdf_asset,
        csv_asset=revision_csv_asset,
        issued_by=owner,
        issued_at=timezone.now(),
    )
    ocr_job = OcrResult.objects.create(
        project=project, asset=asset, requested_by=owner, target="product", status="succeeded"
    )
    sort_photo = SortPhoto.objects.create(
        project=project, asset=asset, added_by=owner, taken_at=timezone.now(), status="read"
    )
    unsorted_asset = MediaAsset.objects.create(
        project=project, kind="photo", status="ready", uploaded_by=owner
    )
    import_job = ImportJob.objects.create(
        project=project,
        requested_by=owner,
        url="https://shop.example.com/matrix-item",
        status="succeeded",
        result={
            "schema_version": 1,
            "title": "Matrix import",
            "og": {"title": "", "description": "", "image_url": ""},
            "product": {
                "name": "Matrix Kettle",
                "brand": "",
                "sku": "",
                "gtin": "",
                "price": "42.00",
                "price_currency": "GBP",
            },
        },
        error_code="",
        completed_at=timezone.now(),
    )
    return {
        "visit": visit,
        "visit_action": visit_action,
        "draft_option": draft_option,
        "option2": option2,
        "decision": decision,
        "comment": comment,
        "supplier": supplier,
        "branch": branch,
        "option": option,
        "offer": offer,
        "offer2": offer2,
        "price": price,
        "asset": asset,
        "asset_link": asset_link,
        "project": project,
        "owner": owner,
        "actors": actors,
        "dummy_membership": dummy_membership,
        "invitation": invitation,
        "audit_event": audit_event,
        "category": category,
        "room": room,
        "requirement": requirement,
        "purchase_decision": purchase_decision,
        "order": order,
        "order_line": order_line,
        "placed_order": placed_order,
        "placed_line": placed_line,
        "delivery": delivery,
        "delivery_line": delivery_line,
        "budget_allocation": budget_allocation,
        "schedule_revision": schedule_revision,
        "import_job": import_job,
        "ocr_job": ocr_job,
        "sort_photo": sort_photo,
        "unsorted_asset": unsorted_asset,
    }


def _client_for(scenario: dict[str, Any], actor: str) -> Any:
    if actor == "anonymous":
        return anon_client()
    return client_for(scenario["actors"][actor])


# (route_key, method, expected by actor)
# actors: owner/editor/builder/viewer/anon/nonmember/revoked/expired
CASES: list[tuple[str, str, dict[str, int]]] = [
    (
        "project_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "project_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "project_archive",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "members_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "member_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "member_revoke",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "invitations_list",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "invitation_create",
        "POST",
        {
            "owner": 201,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "invitation_revoke",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "audit_list",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "project_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 200,
            "revoked": 200,
            "expired": 200,
        },
    ),
    (
        "project_create",
        "POST",
        {
            "owner": 201,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 403,
            "revoked": 403,
            "expired": 403,
        },
    ),
    (
        "project_restore",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            # An archived project does not exist for guests (ADR 0067).
            "builder": 404,
            "viewer": 404,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "invitation_detail",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "audit_detail",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    # Phase 3 (ADR-2): capability checked before visibility, so writes by
    # builder/viewer on visible objects are 403; reads of invisible are 404
    # (covered in test_phase3_requirements_security.py).
    (
        "categories_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "category_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "category_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "category_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "category_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "category_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "rooms_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirements_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_transition",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "requirement_history",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "dashboard",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "assets_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_create",
        "POST",
        {
            "owner": 202,
            "editor": 202,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_delete",
        "DELETE",
        {
            "owner": 204,
            "editor": 204,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_share",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_unshare",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_link_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_link_delete",
        "DELETE",
        {
            "owner": 204,
            "editor": 204,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "asset_content",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    # Phase 5 suppliers (ADR 0018): internal.view reads, catalog.write writes;
    # external builder/viewer -> 403 capability-first on every route.
    (
        "suppliers_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branches_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branch_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branch_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branch_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branch_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "branch_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "options_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_complete",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_status",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "option_preferred",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offers_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offer_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offer_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offer_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offer_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "offer_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "prices_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "price_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "room_items",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "photos",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "photo_summary",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "comparison",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),  # Phase 7 visits (ADR 0020): internal.view reads, catalog.write writes;
    # external builder/viewer -> 403 capability-first on every route.
    (
        "supplier_overviews",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "supplier_products",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visits_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_archive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_restore",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_actions_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_action_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_action_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_action_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "visit_action_complete",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "decisions_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "decision_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "decision_approve",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "decision_decline",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "decision_revoke",
        "POST",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "comments_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "comment_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 201,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "orders_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_add_line",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_update_line",
        "PATCH",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_remove_line",
        "DELETE",
        {
            "owner": 204,
            "editor": 204,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_place",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "order_cancel",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "approved_items",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "deliveries_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "delivery_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "delivery_receive",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "delivery_cancel",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "budget_summary",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "budget_allocations_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "budget_allocation_create",
        "POST",
        {
            "owner": 201,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "budget_allocation_patch",
        "PATCH",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "revisions_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "revision_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "revision_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "revision_pdf",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "revision_csv",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 200,
            "viewer": 200,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "exports_list",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "export_create",
        "POST",
        {
            "owner": 202,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "export_download",
        "GET",
        {
            "owner": 200,
            "editor": 403,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "report_budget_summary",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "report_requirements",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "report_comparison",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "import_create",
        "POST",
        {
            "owner": 202,
            "editor": 202,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "import_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "ocr_create",
        "POST",
        {
            "owner": 202,
            "editor": 202,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "ocr_detail",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "sort_list",
        "GET",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "sort_create",
        "POST",
        {
            "owner": 201,
            "editor": 201,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "sort_place",
        "POST",
        {
            "owner": 200,
            "editor": 200,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
    (
        "sort_dismiss",
        "POST",
        {
            "owner": 204,
            "editor": 204,
            "builder": 403,
            "viewer": 403,
            "anonymous": 401,
            "nonmember": 404,
            "revoked": 404,
            "expired": 404,
        },
    ),
]

ACTORS = ["owner", "editor", "builder", "viewer", "anonymous", "nonmember", "revoked", "expired"]


def _call(scenario: dict[str, Any], route_key: str, method: str, client: Any) -> Any:
    pid = scenario["project"].id
    dummy_id = scenario["dummy_membership"].id
    inv_id = scenario["invitation"].id
    if route_key == "project_detail":
        return client.get(f"/api/v1/projects/{pid}/")
    if route_key == "project_patch":
        return patch(client, f"/api/v1/projects/{pid}/", {"name": "Renamed"}, format="json")
    if route_key == "project_archive":
        return post(client, f"/api/v1/projects/{pid}/archive/", {})
    if route_key == "members_list":
        return client.get(f"/api/v1/projects/{pid}/members/")
    if route_key == "member_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/members/{dummy_id}/",
            {"can_approve": True},
            format="json",
        )
    if route_key == "member_revoke":
        return post(client, f"/api/v1/projects/{pid}/members/{dummy_id}/revoke/", {})
    if route_key == "invitations_list":
        return client.get(f"/api/v1/projects/{pid}/invitations/")
    if route_key == "invitation_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/invitations/",
            {"email": "new@example.com", "role": "viewer"},
        )
    if route_key == "invitation_revoke":
        return post(client, f"/api/v1/projects/{pid}/invitations/{inv_id}/revoke/", {})
    if route_key == "audit_list":
        return client.get(f"/api/v1/projects/{pid}/audit-events/")
    if route_key == "project_list":
        return client.get("/api/v1/projects/")
    if route_key == "project_create":
        return post(client, "/api/v1/projects/", {"name": "MatrixNew"})
    if route_key == "project_restore":
        Project.objects.filter(id=pid).update(status="archived")
        return post(client, f"/api/v1/projects/{pid}/restore/", {})
    if route_key == "invitation_detail":
        return client.get(f"/api/v1/projects/{pid}/invitations/{inv_id}/")
    if route_key == "audit_detail":
        event_id = scenario["audit_event"].id
        return client.get(f"/api/v1/projects/{pid}/audit-events/{event_id}/")
    if route_key == "categories_list":
        return client.get(f"/api/v1/projects/{pid}/categories/")
    if route_key == "category_create":
        return post(client, f"/api/v1/projects/{pid}/categories/", {"name": "MatrixCat"})
    if route_key == "category_detail":
        return client.get(f"/api/v1/projects/{pid}/categories/{scenario['category'].id}/")
    if route_key == "category_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/categories/{scenario['category'].id}/",
            {"name": "RenamedCat"},
            format="json",
        )
    if route_key == "category_archive":
        return post(
            client, f"/api/v1/projects/{pid}/categories/{scenario['category'].id}/archive/", {}
        )
    if route_key == "category_restore":
        Category.objects.filter(id=scenario["category"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(
            client, f"/api/v1/projects/{pid}/categories/{scenario['category'].id}/restore/", {}
        )
    if route_key == "rooms_list":
        return client.get(f"/api/v1/projects/{pid}/rooms/")
    if route_key == "room_create":
        return post(
            client, f"/api/v1/projects/{pid}/rooms/", {"name": "NewRoom", "room_type": "office"}
        )
    if route_key == "room_detail":
        return client.get(f"/api/v1/projects/{pid}/rooms/{scenario['room'].id}/")
    if route_key == "room_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/rooms/{scenario['room'].id}/",
            {"name": "RenamedRoom"},
            format="json",
        )
    if route_key == "room_archive":
        return post(client, f"/api/v1/projects/{pid}/rooms/{scenario['room'].id}/archive/", {})
    if route_key == "room_restore":
        Room.objects.filter(id=scenario["room"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(client, f"/api/v1/projects/{pid}/rooms/{scenario['room'].id}/restore/", {})
    if route_key == "requirements_list":
        return client.get(f"/api/v1/projects/{pid}/requirements/")
    if route_key == "requirement_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/requirements/",
            {"category": str(scenario["category"].id), "name": "NewReq", "quantity": "1"},
        )
    if route_key == "requirement_detail":
        return client.get(f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/")
    if route_key == "requirement_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/",
            {"name": "RenamedReq"},
            format="json",
        )
    if route_key == "requirement_archive":
        # ADR 0021 M7: archive is vetoed while a proposed/approved decision
        # exists; decline the scenario decision so the success path is tested.
        Decision.objects.filter(id=scenario["decision"].id).update(state="declined")
        # Phase 9: purchasing fixtures must also clear the archive guards.
        Decision.objects.filter(id=scenario["purchase_decision"].id).update(state="declined")
        PurchaseOrder.objects.filter(project_id=pid).update(status="cancelled")
        return post(
            client, f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/archive/", {}
        )
    if route_key == "requirement_restore":
        Requirement.objects.filter(id=scenario["requirement"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(
            client, f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/restore/", {}
        )
    if route_key == "requirement_transition":
        return post(
            client,
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/transition/",
            {"to": "ready_to_purchase"},
        )
    if route_key == "requirement_history":
        return client.get(
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/history/"
        )
    if route_key == "assets_list":
        return client.get(f"/api/v1/projects/{pid}/assets/")
    if route_key == "asset_create":
        from django.core.files.uploadedfile import SimpleUploadedFile

        return client.post(
            f"/api/v1/projects/{pid}/assets/",
            {
                "file": SimpleUploadedFile("m.png", make_png_bytes(), content_type="image/png"),
                "kind": "photo",
                "label": "MatrixUpload",
            },
            HTTP_X_CSRFTOKEN=csrf_token(client),
            format="multipart",
        )
    if route_key == "asset_detail":
        return client.get(f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/")
    if route_key == "asset_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/",
            {"label": "RenamedAsset"},
            format="json",
        )
    if route_key == "asset_delete":
        return client.delete(
            f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/",
            HTTP_X_CSRFTOKEN=csrf_token(client),
        )
    if route_key == "asset_share":
        return post(client, f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/share/", {})
    if route_key == "asset_unshare":
        return post(client, f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/unshare/", {})
    if route_key == "asset_link_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/links/",
            {"target_type": "requirement", "target_id": str(scenario["requirement"].id)},
        )
    if route_key == "asset_link_delete":
        return client.delete(
            f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/links/{scenario['asset_link'].id}/",
            HTTP_X_CSRFTOKEN=csrf_token(client),
        )
    if route_key == "asset_content":
        return client.get(f"/api/v1/projects/{pid}/assets/{scenario['asset'].id}/content/")
    if route_key == "dashboard":
        return client.get(f"/api/v1/projects/{pid}/dashboard/")
    if route_key == "suppliers_list":
        return client.get(f"/api/v1/projects/{pid}/suppliers/")
    if route_key == "supplier_create":
        return post(client, f"/api/v1/projects/{pid}/suppliers/", {"name": "MatrixNewSupplier"})
    if route_key == "supplier_detail":
        return client.get(f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/")
    if route_key == "supplier_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/",
            {"name": "RenamedSupplier"},
            format="json",
        )
    if route_key == "supplier_archive":
        PurchaseOrder.objects.filter(supplier_id=scenario["supplier"].id).update(status="cancelled")
        return post(
            client, f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/archive/", {}
        )
    if route_key == "supplier_restore":
        Supplier.objects.filter(id=scenario["supplier"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(
            client, f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/restore/", {}
        )
    if route_key == "branches_list":
        return client.get(f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/")
    if route_key == "branch_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/",
            {"name": "MatrixNewBranch"},
        )
    if route_key == "branch_detail":
        return client.get(
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/{scenario['branch'].id}/"
        )
    if route_key == "branch_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/{scenario['branch'].id}/",
            {"name": "RenamedBranch"},
            format="json",
        )
    if route_key == "branch_archive":
        return post(
            client,
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/{scenario['branch'].id}/archive/",
            {},
        )
    if route_key == "branch_restore":
        SupplierBranch.objects.filter(id=scenario["branch"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(
            client,
            f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/branches/{scenario['branch'].id}/restore/",
            {},
        )
    if route_key == "options_list":
        return client.get(f"/api/v1/projects/{pid}/options/")
    if route_key == "option_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/options/",
            {"name": "MatrixNewOption", "requirement": str(scenario["requirement"].id)},
        )
    if route_key == "option_detail":
        return client.get(f"/api/v1/projects/{pid}/options/{scenario['option'].id}/")
    if route_key == "option_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/",
            {"name": "RenamedOption"},
            format="json",
        )
    if route_key == "option_complete":
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['draft_option'].id}/complete/",
            {"requirement": str(scenario["requirement"].id)},
        )
    if route_key == "option_status":
        ProductOption.objects.filter(id=scenario["option"].id).update(status="candidate")
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/status/",
            {"to": "shortlisted"},
        )
    if route_key == "option_archive":
        Decision.objects.filter(option_id=scenario["option"].id).update(state="declined")
        return post(client, f"/api/v1/projects/{pid}/options/{scenario['option'].id}/archive/", {})
    if route_key == "option_restore":
        ProductOption.objects.filter(id=scenario["option"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(client, f"/api/v1/projects/{pid}/options/{scenario['option'].id}/restore/", {})
    if route_key == "option_preferred":
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/preferred-offer/",
            {"offer": str(scenario["offer2"].id)},
        )
    if route_key == "offers_list":
        return client.get(f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/")
    if route_key == "offer_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/",
            {"supplier": str(scenario["supplier"].id)},
        )
    if route_key == "offer_detail":
        return client.get(
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/"
        )
    if route_key == "offer_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/",
            {"supplier_sku": "SKU-1"},
            format="json",
        )
    if route_key == "offer_archive":
        ProductOption.objects.filter(id=scenario["option"].id).update(preferred_offer=None)
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/archive/",
            {},
        )
    if route_key == "offer_restore":
        Offer.objects.filter(id=scenario["offer"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/restore/",
            {},
        )
    if route_key == "prices_list":
        return client.get(
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/prices/"
        )
    if route_key == "price_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/options/{scenario['option'].id}/offers/{scenario['offer'].id}/prices/",
            {"amount": "11.0000", "currency": "GBP", "captured_on": "2026-01-02"},
        )
    if route_key == "photos":
        return client.get(f"/api/v1/projects/{pid}/photos/")
    if route_key == "photo_summary":
        return client.get(f"/api/v1/projects/{pid}/photos/summary/")
    if route_key == "room_items":
        return client.get(f"/api/v1/projects/{pid}/room-items/?unassigned=true")
    if route_key == "comparison":
        return client.get(
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/comparison/"
        )
    if route_key == "supplier_overviews":
        return client.get(f"/api/v1/projects/{pid}/supplier-overviews/")
    if route_key == "supplier_products":
        return client.get(f"/api/v1/projects/{pid}/suppliers/{scenario['supplier'].id}/products/")
    if route_key == "visits_list":
        return client.get(f"/api/v1/projects/{pid}/visits/")
    if route_key == "visit_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/visits/",
            {"supplier": str(scenario["supplier"].id), "visited_on": "2026-01-20"},
        )
    if route_key == "visit_detail":
        return client.get(f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/")
    if route_key == "visit_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/",
            {"internal_notes": "Matrix note"},
            format="json",
        )
    if route_key == "visit_archive":
        return post(client, f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/archive/", {})
    if route_key == "visit_restore":
        SupplierVisit.objects.filter(id=scenario["visit"].id).update(
            archived_at=scenario["project"].created_at
        )
        return post(client, f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/restore/", {})
    if route_key == "visit_actions_list":
        return client.get(f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/actions/")
    if route_key == "visit_action_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/actions/",
            {"description": "Matrix new action", "due_on": "2026-03-01"},
        )
    if route_key == "visit_action_detail":
        return client.get(
            f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/actions/{scenario['visit_action'].id}/"
        )
    if route_key == "visit_action_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/actions/{scenario['visit_action'].id}/",
            {"description": "Matrix edited action"},
            format="json",
        )
    if route_key == "visit_action_complete":
        return post(
            client,
            f"/api/v1/projects/{pid}/visits/{scenario['visit'].id}/actions/{scenario['visit_action'].id}/complete/",
            {},
        )
    if route_key == "decisions_list":
        return client.get(
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/decisions/"
        )
    if route_key == "decision_create":
        fresh = ProductOption.objects.create(
            project=scenario["project"],
            requirement=scenario["requirement"],
            name="MatrixFresh",
            status="candidate",
        )
        return post(
            client,
            f"/api/v1/projects/{pid}/requirements/{scenario['requirement'].id}/decisions/",
            {"option": str(fresh.id), "quantity": "1"},
        )
    if route_key == "decision_approve":
        Decision.objects.filter(id=scenario["decision"].id).update(state="proposed")
        ProductOption.objects.filter(id=scenario["option2"].id).update(status="candidate")
        Requirement.objects.filter(id=scenario["requirement"].id).update(status="awaiting_decision")
        return post(
            client, f"/api/v1/projects/{pid}/decisions/{scenario['decision'].id}/approve/", {}
        )
    if route_key == "decision_decline":
        Decision.objects.filter(id=scenario["decision"].id).update(state="proposed")
        return post(
            client,
            f"/api/v1/projects/{pid}/decisions/{scenario['decision'].id}/decline/",
            {"reason": "no"},
        )
    if route_key == "decision_revoke":
        Decision.objects.filter(id=scenario["decision"].id).update(state="approved")
        ProductOption.objects.filter(id=scenario["option2"].id).update(status="approved")
        Requirement.objects.filter(id=scenario["requirement"].id).update(status="approved")
        return post(
            client,
            f"/api/v1/projects/{pid}/decisions/{scenario['decision'].id}/revoke/",
            {"reason": "changed"},
        )
    if route_key == "comments_list":
        return client.get(f"/api/v1/projects/{pid}/comments/")
    if route_key == "comment_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/comments/",
            {
                "requirement": str(scenario["requirement"].id),
                "body": "Matrix new comment",
                "visibility": "shared",
            },
        )
    if route_key == "orders_list":
        return client.get(f"/api/v1/projects/{pid}/purchase-orders/")
    if route_key == "order_create":
        return client.post(
            f"/api/v1/projects/{pid}/purchase-orders/",
            {
                "supplier": str(scenario["supplier"].id),
                "lines": [
                    {
                        "decision": str(scenario["purchase_decision"].id),
                        "quantity": "1",
                        "offer": str(scenario["offer"].id),
                    }
                ],
            },
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="matrix-create",
            format="json",
        )
    if route_key == "order_detail":
        return client.get(f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/")
    if route_key == "order_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/",
            {"delivery_charge": "3.00"},
            format="json",
        )
    if route_key == "order_add_line":
        return post(
            client,
            f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/lines/",
            {
                "decision": str(scenario["purchase_decision"].id),
                "quantity": "1",
                "offer": str(scenario["offer"].id),
            },
        )
    if route_key == "order_update_line":
        return patch(
            client,
            f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/lines/{scenario['order_line'].id}/",
            {"quantity": "1"},
            format="json",
        )
    if route_key == "order_remove_line":
        return client.delete(
            f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/lines/{scenario['order_line'].id}/",
            HTTP_X_CSRFTOKEN=csrf_token(client),
        )
    if route_key == "order_place":
        return client.post(
            f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/place/",
            {},
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="matrix-place",
            format="json",
        )
    if route_key == "order_cancel":
        return post(
            client, f"/api/v1/projects/{pid}/purchase-orders/{scenario['order'].id}/cancel/", {}
        )
    if route_key == "approved_items":
        return client.get(f"/api/v1/projects/{pid}/purchase-orders/approved-items/")
    if route_key == "deliveries_list":
        return client.get(f"/api/v1/projects/{pid}/deliveries/")
    if route_key == "delivery_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/deliveries/",
            {
                "order": str(scenario["placed_order"].id),
                "expected_on": "2026-02-02",
                "lines": [
                    {"order_line": str(scenario["placed_line"].id), "quantity_expected": "1"}
                ],
            },
        )
    if route_key == "delivery_receive":
        return post(
            client,
            f"/api/v1/projects/{pid}/deliveries/{scenario['delivery'].id}/receive/",
            {
                "lines": [
                    {"delivery_line": str(scenario["delivery_line"].id), "quantity_received": "1"}
                ]
            },
        )
    if route_key == "delivery_cancel":
        return post(
            client, f"/api/v1/projects/{pid}/deliveries/{scenario['delivery'].id}/cancel/", {}
        )
    if route_key == "budget_summary":
        return client.get(f"/api/v1/projects/{pid}/budget/")
    if route_key == "budget_allocations_list":
        return client.get(f"/api/v1/projects/{pid}/budget/allocations/")
    if route_key == "budget_allocation_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/budget/allocations/",
            {
                "scope": "room",
                "room": str(scenario["room"].id),
                "amount": "10.00",
            },
        )
    if route_key == "budget_allocation_patch":
        return patch(
            client,
            f"/api/v1/projects/{pid}/budget/allocations/{scenario['budget_allocation'].id}/",
            {"amount": "42.00"},
            format="json",
        )
    if route_key == "revisions_list":
        return client.get(f"/api/v1/projects/{pid}/schedule-revisions/")
    if route_key == "revision_create":
        return client.post(
            f"/api/v1/projects/{pid}/schedule-revisions/",
            {"title": "Matrix issue"},
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="matrix-issue",
            format="json",
        )
    if route_key == "revision_detail":
        return client.get(
            f"/api/v1/projects/{pid}/schedule-revisions/{scenario['schedule_revision'].id}/"
        )
    if route_key == "revision_pdf":
        return client.get(
            f"/api/v1/projects/{pid}/schedule-revisions/{scenario['schedule_revision'].id}/pdf/"
        )
    if route_key == "revision_csv":
        return client.get(
            f"/api/v1/projects/{pid}/schedule-revisions/{scenario['schedule_revision'].id}/csv/"
        )
    if route_key == "exports_list":
        return client.get(f"/api/v1/projects/{pid}/exports/")
    if route_key == "export_create":
        return post(client, f"/api/v1/projects/{pid}/exports/", {})
    if route_key == "export_download":
        export = project_export.request_export(scenario["owner"], scenario["project"])
        return client.get(f"/api/v1/projects/{pid}/exports/{export.id}/download/")
    if route_key == "report_budget_summary":
        return client.get(f"/api/v1/projects/{pid}/reports/budget-summary.csv")
    if route_key == "report_requirements":
        return client.get(f"/api/v1/projects/{pid}/reports/requirements.csv")
    if route_key == "report_comparison":
        return client.get(
            f"/api/v1/projects/{pid}/reports/comparison.csv?requirement={scenario['requirement'].id}"
        )
    if route_key == "import_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/imports/",
            {"url": "https://shop.example.com/item"},
        )
    if route_key == "import_detail":
        return client.get(f"/api/v1/projects/{pid}/imports/{scenario['import_job'].id}/")
    if route_key == "ocr_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/ocr-jobs/",
            {"asset": str(scenario["asset"].id), "target": "product"},
        )
    if route_key == "ocr_detail":
        return client.get(f"/api/v1/projects/{pid}/ocr-jobs/{scenario['ocr_job'].id}/")
    if route_key == "sort_list":
        return client.get(f"/api/v1/projects/{pid}/sort-photos/")
    if route_key == "sort_create":
        return post(
            client,
            f"/api/v1/projects/{pid}/sort-photos/",
            {"asset": str(scenario["unsorted_asset"].id)},
        )
    if route_key == "sort_place":
        return post(
            client,
            f"/api/v1/projects/{pid}/sort-photos/place/",
            {
                "placements": [
                    {
                        "photos": [{"photo": str(scenario["sort_photo"].id), "index": 0}],
                        "requirement": str(scenario["requirement"].id),
                        "name": "Sorted",
                    }
                ]
            },
        )
    if route_key == "sort_dismiss":
        return post(
            client,
            f"/api/v1/projects/{pid}/sort-photos/dismiss/",
            {"photos": [str(scenario["sort_photo"].id)]},
        )
    raise AssertionError(route_key)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "actor_kind",
    ["owner", "editor", "builder", "viewer", "nonmember", "revoked", "expired"],
)
def test_s04_password_change_required_restricts_actor_to_allowed_endpoints(
    actor_kind: str,
) -> None:
    method_by_key = {key: method for key, method, _expected in CASES}
    scenario = _scenario(f"pw-{actor_kind}")
    actor = scenario["actors"][actor_kind]
    User.objects.filter(id=actor.id).update(must_change_password=True)
    client = _client_for(scenario, actor_kind)

    # Allowed endpoints behave normally (no 403 password_change_required).
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert me.json()["must_change_password"] is True
    assert client.get("/api/v1/auth/csrf/").status_code == 204
    wrong = post(
        client,
        "/api/v1/auth/password/change/",
        {"current_password": "wrong-password", "new_password": NEW_PASSWORD},
    )
    assert wrong.status_code == 400
    assert wrong.json()["error"]["code"] == "validation_error"

    # Every other project/invitation route returns the 403 envelope and no data.
    for route_key, method in method_by_key.items():
        response = _call(scenario, route_key, method, client)
        assert response.status_code == 403, (actor_kind, route_key, response.status_code)
        body = response.json()
        assert set(body) == {"error"}, (actor_kind, route_key)
        assert body["error"]["code"] == "password_change_required", (actor_kind, route_key)
        assert body["error"]["details"] == {}
        assert "results" not in body
        # Never leak project/media/audit payload fields in the blocked response.
        assert not ({"name", "label", "storage_key", "project", "items"} & set(body))

    # Change lifts the restriction immediately and persists; other actors are
    # unaffected (owner of the same scenario remains a normal member).
    changed = post(
        client,
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert changed.status_code == 204
    assert client.get("/api/v1/auth/me/").json()["must_change_password"] is False
    # Some blocked route setup mutates rows before the request is rejected
    # (e.g. project_restore marks archived); keep the project readable for the
    # post-change assertion.
    Project.objects.filter(id=scenario["project"].id).update(status="active")
    after = _call(scenario, "project_detail", "GET", client)
    assert after.status_code != 403
    if actor_kind in {"owner", "editor", "builder", "viewer"}:
        assert after.status_code == 200
    else:
        assert after.status_code == 404
    # For non-owner actors the owner's session is untouched; when the owner
    # itself changed its password the epoch intentionally invalidated the
    # owner's older sessions.
    if actor_kind != "owner":
        owner_client = client_for(scenario["owner"])
        assert owner_client.get(f"/api/v1/projects/{scenario['project'].id}/").status_code == 200


@pytest.mark.django_db
def test_s04_password_change_required_anonymous_and_public_unchanged() -> None:
    client = anon_client()
    assert client.get("/api/v1/projects/").status_code == 401
    blocked = client.get("/api/v1/projects/")
    assert blocked.json()["error"]["code"] == "unauthenticated"
    assert client.get("/api/v1/auth/csrf/").status_code == 204
    wrong = post(client, "/api/v1/auth/login/", {"email": "nobody@example.com", "password": "bad"})
    assert wrong.status_code in (401, 400)
    assert wrong.json()["error"]["code"] != "password_change_required"


@pytest.mark.django_db
def test_s04_password_change_required_keeps_health_and_invitation_public() -> None:
    scenario = _scenario("pw-public")
    actor = scenario["actors"]["owner"]
    User.objects.filter(id=actor.id).update(must_change_password=True)
    client = _client_for(scenario, "owner")

    for path in (
        "/api/v1/health/live",
        "/api/v1/health/live/",
        "/api/v1/health/ready",
        "/api/v1/health/ready/",
        "/api/v1/invitations/some-invite-token/",
    ):
        response = client.get(path)
        assert response.status_code != 403, path
        body = response.json()
        assert isinstance(body, dict), path
        assert body.get("error", {}).get("code") != "password_change_required", path
        assert response["X-Request-ID"], path

    accept = post(client, "/api/v1/invitations/some-invite-token/accept/", {})
    assert accept.status_code != 403
    accept_body = accept.json()
    assert isinstance(accept_body, dict)
    assert accept_body.get("error", {}).get("code") != "password_change_required"


_UUID_REQUEST_ID_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


@pytest.mark.django_db
def test_s04_short_circuit_403_validates_request_id() -> None:
    restricted = _scenario("reqid-restricted")
    restricted_actor = restricted["actors"]["owner"]
    User.objects.filter(id=restricted_actor.id).update(must_change_password=True)
    client = _client_for(restricted, "owner")

    bad = client.get("/api/v1/projects/", HTTP_X_REQUEST_ID="bad id/with space")
    assert bad.status_code == 403
    bad_body = bad.json()
    assert bad_body["error"]["code"] == "password_change_required"
    assert bad_body["error"]["request_id"] == bad["X-Request-ID"]
    assert _UUID_REQUEST_ID_RE.match(bad_body["error"]["request_id"])

    good = client.get("/api/v1/projects/", HTTP_X_REQUEST_ID="test-req-456")
    assert good.status_code == 403
    good_body = good.json()
    assert good_body["error"]["request_id"] == "test-req-456"
    assert good["X-Request-ID"] == "test-req-456"


@pytest.mark.django_db
def test_s04_short_circuit_401_validates_request_id() -> None:
    expired = _scenario("reqid-expired")
    expired_client = _client_for(expired, "owner")
    session = expired_client.session
    session["last_activity"] = int(time.time()) - 13 * 3600
    session.save()
    timed_out = expired_client.get("/api/v1/auth/me/", HTTP_X_REQUEST_ID="bad id/with space")
    assert timed_out.status_code == 401
    timed_out_body = timed_out.json()
    assert timed_out_body["error"]["code"] == "unauthenticated"
    assert timed_out_body["error"]["request_id"] == timed_out["X-Request-ID"]
    assert _UUID_REQUEST_ID_RE.match(timed_out_body["error"]["request_id"])


@pytest.mark.django_db
def test_s04_short_circuit_401_preserves_valid_request_id() -> None:
    expired = _scenario("reqid-expired-valid")
    expired_client = _client_for(expired, "owner")
    session = expired_client.session
    session["last_activity"] = int(time.time()) - 13 * 3600
    session.save()
    timed_out = expired_client.get("/api/v1/auth/me/", HTTP_X_REQUEST_ID="test-req-789")
    assert timed_out.status_code == 401
    assert timed_out.json()["error"]["request_id"] == "test-req-789"
    assert timed_out["X-Request-ID"] == "test-req-789"


@pytest.mark.django_db
@pytest.mark.parametrize("actor", ACTORS)
@pytest.mark.parametrize(("route_key", "method", "expected"), CASES)
def test_s04_permission_matrix(
    actor: str, route_key: str, method: str, expected: dict[str, int], settings: Any
) -> None:
    if route_key in ("import_create", "import_detail"):
        # Matrix exercises the routes with the optional feature enabled; the
        # feature-off fail-closed policy is pinned separately (S26).
        settings.FEATURE_URL_IMPORT = True
    if route_key.startswith(("ocr_", "sort_")):
        settings.FEATURE_OCR_IMPORT = True
    scenario = _scenario(f"{route_key}-{actor}")
    client = _client_for(scenario, actor)
    resp = _call(scenario, route_key, method, client)
    assert resp.status_code == expected[actor], (
        f"{route_key} as {actor}: got {resp.status_code} {resp.content!r}"
    )


def test_s04_every_template_covered_by_cases_or_public() -> None:
    found = _templates()
    covered = set(ROUTE_TEMPLATES.values()) | PUBLIC_TEMPLATES
    uncovered = found - covered
    assert not uncovered, (
        f"uncovered templates (add CASES or PUBLIC_TEMPLATES): {sorted(uncovered)}"
    )
    stale = covered - found
    assert not stale, f"declared templates not discovered: {sorted(stale)}"
    case_keys = {key for key, _method, _exp in CASES}
    assert set(ROUTE_TEMPLATES) <= case_keys, (
        f"ROUTE_TEMPLATES without CASES: {sorted(set(ROUTE_TEMPLATES) - case_keys)}"
    )


def test_s04_expected_codes_match_capability_map() -> None:
    cases_by_key = {key: exp for key, _m, exp in CASES}
    # project_create capability is declared but service-gated by can_create_projects.
    assert ProjectViewSet.capability_map["create"]
    assert cases_by_key["project_create"]["owner"] == 201
    assert cases_by_key["project_create"]["editor"] == 403
    for route_key, (cls, action, success) in ROUTE_CAPABILITY.items():
        capability = cls.capability_map[action]
        expected = cases_by_key[route_key]
        for role in ("owner", "editor", "builder", "viewer"):
            member = Membership(
                role=role,
                can_approve=False,
                can_view_prices=False,
                can_view_budget=False,
                can_view_orders=False,
            )
            derived = success if caps_module.has_capability(member, capability) else 403
            if route_key == "project_restore" and role in ("builder", "viewer"):
                # An archived project does not exist for guests (ADR 0067).
                derived = 404
            assert expected[role] == derived, (
                f"{route_key} ({cls.__name__}.{action}={capability}) as {role}: "
                f"expected {expected[role]} != derived {derived}"
            )

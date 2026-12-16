"""Database-backed edge-case coverage for core services/selectors (Phase 15 gates)."""

from __future__ import annotations

import time
import uuid
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, Throttled
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts import services as accounts_services
from apps.accounts.models import PasswordResetToken
from apps.budgets import services as budget_services
from apps.comments import selectors as comment_selectors
from apps.comments import services as comment_services
from apps.decisions import selectors as decision_selectors
from apps.decisions import services as decision_services
from apps.decisions.models import Decision
from apps.exports import selectors as export_selectors
from apps.exports import services as export_services
from apps.exports.models import ScheduleRevision
from apps.imports import selectors as import_selectors
from apps.media import selectors as media_selectors
from apps.media import services as media_services
from apps.media.models import AssetLink, MediaAsset
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import make_png_bytes, uploaded
from apps.products import selectors as product_selectors
from apps.products.tests.helpers import make_option
from apps.projects import selectors as project_selectors
from apps.projects import services as project_services
from apps.projects.models import Membership, Project, ProjectStatus, Role
from apps.projects.services import Conflict
from apps.projects.tests.helpers import add_member, make_project, make_user
from apps.requirements import selectors as requirement_selectors
from apps.requirements.models import Requirement, RequirementStatusEvent
from apps.requirements.tests.helpers import make_requirement, make_room
from apps.suppliers import selectors as supplier_selectors
from apps.suppliers.models import Supplier
from apps.visits import selectors as visit_selectors
from apps.visits.models import SupplierVisit, VisitAction

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


def _owner_project(email: str = "owner@example.com", name: str = "House") -> tuple[Any, Any]:
    owner = make_user(email)
    project = make_project(owner, name)
    return owner, project


def _archive(project: Any) -> Any:
    Project.objects.filter(id=project.id).update(status=ProjectStatus.ARCHIVED)
    refreshed = Project.objects.get(id=project.id)
    return refreshed


def _make_asset(project: Any, owner: Any, **kwargs: Any) -> MediaAsset:
    defaults: dict[str, Any] = {
        "project": project,
        "kind": "other",
        "label": "asset",
        "content_type": "image/png",
        "size_bytes": 1,
        "sha256": "0" * 64,
        "status": "ready",
        "storage_key": "assets/x/original.png",
        "uploaded_by": owner,
        "visibility": "internal",
    }
    defaults.update(kwargs)
    return MediaAsset.objects.create(**defaults)


# --- budgets, comments, decisions ---


def test_budget_duplicate_allocation_and_update_paths() -> None:
    owner, project = _owner_project()
    room = make_room(project)
    project_alloc = budget_services.create_allocation(
        owner, project, {"scope": "project", "amount": "100"}
    )
    with pytest.raises(DRFValidationError):
        budget_services.create_allocation(owner, project, {"scope": "project", "amount": "5"})
    room_alloc = budget_services.create_allocation(
        owner, project, {"scope": "room", "room": room, "amount": "5"}
    )
    with pytest.raises(DRFValidationError):
        budget_services.create_allocation(
            owner, project, {"scope": "room", "room": room, "amount": "5"}
        )

    other_owner, other_project = _owner_project("other@example.com", "Other")
    with pytest.raises(DRFValidationError):
        budget_services.update_allocation(other_owner, other_project, project_alloc, {})
    with pytest.raises(DRFValidationError):
        budget_services.update_allocation(owner, project, room_alloc, {"contingency_amount": "1"})
    updated = budget_services.update_allocation(owner, project, project_alloc, {"notes": "hi"})
    assert updated.notes == "hi"


def test_comment_service_validation_paths_and_external_selectors() -> None:
    owner, project = _owner_project()
    owner_member = Membership.objects.get(project=project, user=owner)
    req = make_requirement(project)
    option = make_option(project, requirement=req)
    other_owner, other_project = _owner_project("other@example.com", "Other")
    other_req = make_requirement(other_project, name="Other req")
    viewer = make_user("viewer@example.com")
    viewer_member = add_member(project, viewer, Role.VIEWER)

    archived_project = _archive(make_project(owner, "Archived"))
    with pytest.raises(Conflict):
        comment_services.create_comment(
            owner,
            archived_project,
            owner_member,
            {"requirement": str(req.id), "body": "hi"},
        )
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(
            owner, project, owner_member, {"visibility": "public", "body": "hi"}
        )
    with pytest.raises(PermissionDenied):
        comment_services.create_comment(
            viewer,
            project,
            viewer_member,
            {"requirement": str(req.id), "visibility": "shared", "body": "hi"},
        )
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(owner, project, owner_member, {"body": "hi"})
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(
            owner, project, owner_member, {"requirement": str(req.id), "body": "   "}
        )
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(
            owner, project, owner_member, {"requirement": str(req.id), "body": "x" * 4001}
        )
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(
            owner, project, owner_member, {"requirement": str(other_req.id), "body": "hi"}
        )
    with pytest.raises(DRFValidationError):
        comment_services.create_comment(
            owner, project, owner_member, {"option": str(uuid.uuid4()), "body": "hi"}
        )
    valid = comment_services.create_comment(
        owner, project, owner_member, {"option": str(option.id), "body": "hi"}
    )
    assert valid.option_id == option.id

    external = SimpleNamespace(project_id=project.id, is_external=True)
    assert list(comment_selectors.for_requirement(external, req)) == []
    assert list(decision_selectors.visible_to(external)) == []


def test_decision_service_error_paths() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    req = make_requirement(project)
    option = make_option(project, requirement=req)
    other_req = make_requirement(other_project, name="Other req")

    with pytest.raises(DRFValidationError):
        decision_services.propose_decision(owner, project, other_req, None, {})

    decision = Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity=Decimal("1"),
        state="proposed",
        proposed_by=owner,
    )
    with pytest.raises(DRFValidationError):
        decision_services.approve_decision(other_owner, other_project, decision)
    with pytest.raises(DRFValidationError):
        decision_services.decline_decision(other_owner, other_project, decision)
    with pytest.raises(DRFValidationError):
        decision_services.revoke_decision(other_owner, other_project, decision)
    with pytest.raises(Exception) as revoke_state:
        decision_services.revoke_decision(owner, project, decision)
    assert revoke_state.value.status_code == 409  # type: ignore[attr-defined]

    req_archived = make_requirement(project, name="Archived req")
    option_archived = make_option(project, requirement=req_archived, name="Archived opt")
    decision_archived = Decision.objects.create(
        project=project,
        requirement=req_archived,
        option=option_archived,
        quantity=Decimal("1"),
        state="proposed",
        proposed_by=owner,
    )
    Requirement.objects.filter(id=req_archived.id).update(archived_at=timezone.now())
    with pytest.raises(Exception) as archived_req:
        decision_services.approve_decision(owner, project, decision_archived)
    assert archived_req.value.status_code == 409  # type: ignore[attr-defined]

    archived_owner, archived_project = _owner_project("arch@example.com", "Arch")
    archived_project = _archive(archived_project)
    req3 = make_requirement(project, name="Third req")
    option3 = make_option(project, requirement=req3, name="Third opt")
    decision3 = Decision.objects.create(
        project=project,
        requirement=req3,
        option=option3,
        quantity=Decimal("1"),
        state="proposed",
        proposed_by=owner,
    )
    with pytest.raises(Conflict):
        decision_services.decline_decision(archived_owner, archived_project, decision3)


# --- exports selectors/services ---


def test_exports_snapshot_and_thumb_resolver_edges(tmp_path: Path) -> None:
    owner, project = _owner_project()
    req = make_requirement(project)
    option = make_option(project, requirement=req)
    assert (
        export_selectors.build_snapshot_rows(
            project,
            room_ids=None,
            category_ids=[str(uuid.uuid4())],
            include_prices=False,
        )
        == []
    )
    assert (
        export_selectors.build_snapshot_rows(
            project, room_ids=None, category_ids=None, include_prices=False
        )
        == []
    )
    Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity=Decimal("1"),
        state="approved",
        proposed_by=owner,
    )
    rows = export_selectors.build_snapshot_rows(
        project, room_ids=None, category_ids=None, include_prices=True
    )
    assert len(rows) == 1
    assert rows[0]["unit_price"] == ""
    assert rows[0]["line_total"] == ""

    asset = _make_asset(project, owner)
    AssetLink.objects.create(
        project=project,
        asset=asset,
        target_type="product_option",
        target_id=option.id,
        is_cover=True,
    )
    covers = export_selectors._cover_photo_ids(project.id, [req.id], [option.id])
    assert covers["_by_option"][option.id] == str(asset.id)  # type: ignore[index]

    asset_thumb = _make_asset(project, owner, thumb_key="missing/thumb.jpg")
    asset_no_thumb = _make_asset(project, owner, thumb_key="")
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        resolver_cached = export_services._thumb_resolver(project.id, [str(asset_thumb.id)])
        assert resolver_cached(str(asset_thumb.id)) is None
        resolver = export_services._thumb_resolver(project.id)
        assert resolver(str(asset_no_thumb.id)) is None
        assert resolver(str(uuid.uuid4())) is None
        assert resolver(str(asset_thumb.id)) is None

    assert export_services.generate_revision_files(str(uuid.uuid4())) is None
    revision = ScheduleRevision.objects.create(
        project=project,
        number=1,
        title="Ready",
        status="ready",
        issued_by=owner,
        issued_at=timezone.now(),
    )
    assert export_services.generate_revision_files(str(revision.id)) is None


# --- media services/selectors ---


def test_media_upload_validation_and_non_eager_enqueue(tmp_path: Path) -> None:
    owner, project = _owner_project()
    archived_project = _archive(make_project(owner, "Archived"))
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        with pytest.raises(Conflict):
            media_services.upload_asset(owner, archived_project, uploaded(make_png_bytes()), {})
        with pytest.raises(DRFValidationError):
            media_services.upload_asset(
                owner, project, uploaded(make_png_bytes()), {"visibility": "public"}
            )
        with pytest.raises(DRFValidationError):
            media_services.upload_asset(
                owner, project, uploaded(make_png_bytes()), {"link_type": "requirement"}
            )
        with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
            asset = media_services.upload_asset(owner, project, uploaded(make_png_bytes()), {})
    assert asset.status == "pending_scan"


def test_media_mutation_cross_project_deleted_and_link_guards() -> None:
    owner, project = _owner_project()
    other_owner, other_project = _owner_project("other@example.com", "Other")
    asset = _make_asset(project, owner)
    deleted = _make_asset(project, owner, status="deleted")
    link = AssetLink.objects.create(
        project=project,
        asset=asset,
        target_type="requirement",
        target_id=uuid.uuid4(),
    )
    with pytest.raises(DRFValidationError):
        media_services.update_asset_metadata(owner, other_project, asset, {})
    with pytest.raises(Conflict):
        media_services.update_asset_metadata(owner, project, deleted, {})
    with pytest.raises(DRFValidationError):
        media_services.share_asset(owner, other_project, asset)
    with pytest.raises(Conflict):
        media_services.share_asset(owner, project, deleted)
    with pytest.raises(DRFValidationError):
        media_services.unshare_asset(owner, other_project, asset)
    with pytest.raises(Conflict):
        media_services.unshare_asset(owner, project, deleted)
    with pytest.raises(DRFValidationError):
        media_services.create_asset_link(
            owner, other_project, asset, {"target_type": "requirement", "target_id": uuid.uuid4()}
        )
    with pytest.raises(Conflict):
        media_services.create_asset_link(
            owner, project, deleted, {"target_type": "requirement", "target_id": uuid.uuid4()}
        )
    with pytest.raises(DRFValidationError):
        media_services.delete_asset_link(owner, other_project, asset, link)
    with pytest.raises(DRFValidationError):
        media_services.soft_delete_asset(owner, other_project, asset)
    with pytest.raises(Conflict):
        media_services.soft_delete_asset(owner, project, deleted)


def test_media_process_asset_invalid_paths_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project = _owner_project()
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        assert media_services.process_asset(str(uuid.uuid4())) is None
        no_key = _make_asset(project, owner, status="pending_scan", storage_key="")
        media_services.process_asset(no_key.id)
        no_key.refresh_from_db()
        assert no_key.status == "rejected"

        missing_file = _make_asset(
            project, owner, status="pending_scan", storage_key="quarantine/missing.png"
        )
        media_services.process_asset(missing_file.id)
        missing_file.refresh_from_db()
        assert missing_file.status == "rejected"

        storage = get_media_storage()
        storage.save("quarantine/bad.bin", ContentFile(b"not-an-image"))
        invalid = _make_asset(
            project, owner, status="pending_scan", storage_key="quarantine/bad.bin"
        )
        media_services.process_asset(invalid.id)
        invalid.refresh_from_db()
        assert invalid.status == "rejected"
        assert invalid.reject_reason == "invalid_image"

        storage.save("quarantine/valid.png", ContentFile(make_png_bytes()))

        def _fail_move(*_args: object, **_kwargs: object) -> None:
            raise OSError("move failed")

        monkeypatch.setattr(media_services, "_move_key", _fail_move)
        cleanup = _make_asset(
            project, owner, status="pending_scan", storage_key="quarantine/valid.png"
        )
        media_services.process_asset(cleanup.id)
        cleanup.refresh_from_db()
        assert cleanup.status == "rejected"


def test_media_selectors_edges() -> None:
    owner, project = _owner_project()
    archived_project = _archive(make_project(owner, "Archived"))
    internal = SimpleNamespace(project_id=project.id, is_external=False)
    external = SimpleNamespace(project_id=project.id, is_external=True)
    archived_external = SimpleNamespace(project_id=archived_project.id, is_external=True)
    assert media_selectors._project_is_archived(SimpleNamespace(project_id=None)) is False
    assert list(media_selectors.visible_to(archived_external, AssetLink)) == []
    assert list(media_selectors.visible_to(internal, AssetLink)) == []
    assert list(media_selectors.visible_to(external, AssetLink)) == []


def test_other_selectors_edges() -> None:
    owner, project = _owner_project()
    external = SimpleNamespace(project_id=project.id, is_external=True)
    assert list(import_selectors.visible_to(external)) == []
    req = make_requirement(project)
    assert (
        product_selectors.option_unit_price(
            SimpleNamespace(preferred_offer_id="missing", preferred_offer=None),
            project,
            price=None,
        )["unpriced"]
        is True
    )
    assert list(project_selectors.visible_to(SimpleNamespace(project_id=project.id), Project)) == [
        project
    ]
    assert (
        requirement_selectors.visible_to(
            SimpleNamespace(project_id=project.id, is_external=False),
            RequirementStatusEvent,
        ).count()
        == 0
    )
    assert (
        list(
            supplier_selectors.visible_to(SimpleNamespace(project_id=project.id, is_external=True))
        )
        == []
    )
    assert (
        list(
            supplier_selectors.visible_to(
                SimpleNamespace(project_id=project.id, is_external=True), Supplier
            )
        )
        == []
    )
    assert (
        list(
            visit_selectors.visible_to(
                SimpleNamespace(project_id=project.id, is_external=True), VisitAction
            )
        )
        == []
    )
    assert (
        list(
            visit_selectors.visible_to(
                SimpleNamespace(project_id=project.id, is_external=True), SupplierVisit
            )
        )
        == []
    )
    assert req.id is not None


def test_requirements_selector_lookup_error_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner, project = _owner_project()
    make_requirement(project)

    def _missing_model(*_args: object, **_kwargs: object) -> Any:
        raise LookupError

    monkeypatch.setattr(requirement_selectors.apps, "get_model", _missing_model)
    qs = requirement_selectors.visible_to(SimpleNamespace(project_id=project.id, is_external=False))
    assert list(qs) == list(Requirement.objects.filter(project_id=project.id))


# --- projects services ---


def test_project_validation_and_state_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(DRFValidationError):
        project_services._validate_flags(Role.OWNER, {"can_view_prices": True})
    assert project_services._ensure_owner_active_at_expiry(SimpleNamespace(), None) is None  # type: ignore[arg-type]

    owner, project = _owner_project()

    def _missing_model(*_args: object, **_kwargs: object) -> Any:
        raise LookupError

    monkeypatch.setattr(project_services.apps, "get_model", _missing_model)
    assert project_services.project_currency_locked(project) is False
    monkeypatch.undo()

    project_services.archive_project(owner, project)
    with pytest.raises(Conflict):
        project_services.update_project(owner, project, {"name": "Changed"})
    with pytest.raises(Conflict):
        project_services.archive_project(owner, project)
    active = make_project(owner, "Active")
    with pytest.raises(Conflict):
        project_services.restore_project(owner, active)

    other_owner, other_project = _owner_project("other@example.com", "Other")
    other_member = Membership.objects.get(project=other_project, user=other_owner)
    with pytest.raises(DRFValidationError):
        project_services.change_member(owner, active, other_member, {})
    owner_member = Membership.objects.get(project=active, user=owner)
    monkeypatch.setattr(
        project_services,
        "_lock_project_for_owners",
        lambda _project_id: SimpleNamespace(id=uuid.uuid4()),
    )
    with pytest.raises(DRFValidationError):
        project_services.change_member(owner, active, owner_member, {"role": Role.OWNER})
    with pytest.raises(DRFValidationError):
        project_services.revoke_member(owner, active, owner_member)
    monkeypatch.undo()

    with pytest.raises(DRFValidationError):
        project_services.revoke_member(owner, active, other_member)
    editor = make_user("editor@example.com")
    editor_member = add_member(active, editor, Role.EDITOR)
    project_services.revoke_member(owner, active, editor_member)
    with pytest.raises(DRFValidationError):
        project_services.revoke_member(owner, active, editor_member)


def test_project_invitation_and_accept_error_paths() -> None:
    owner, project = _owner_project()
    other_project = make_project(owner, "Other")
    with override_settings(EMAIL_CONFIGURED=False):
        assert project_services._maybe_send_invitation_email("missing", "plain") is None
        invitation, _plain = project_services.create_invitation(
            owner, project, {"email": "invitee@example.com", "role": "editor"}
        )
        with pytest.raises(DRFValidationError):
            project_services.revoke_invitation(owner, other_project, invitation)
        project_services.revoke_invitation(owner, project, invitation)
        with pytest.raises(DRFValidationError):
            project_services.revoke_invitation(owner, project, invitation)

        archived_inv, archived_plain = project_services.create_invitation(
            owner, project, {"email": "new-archived@example.com", "role": "viewer"}
        )
        _archive(project)
        request = SimpleNamespace(META={"REMOTE_ADDR": "198.51.100.41"}, user=None)
        with pytest.raises(Conflict):
            project_services.accept_invitation(request, archived_plain)
        assert archived_inv.id is not None
    assert project_services.revoke_invitations_for_anonymisation("") == []


def test_accept_invitation_error_paths() -> None:
    owner, project = _owner_project()
    with override_settings(EMAIL_CONFIGURED=False):
        inv_unknown, plain_unknown = project_services.create_invitation(
            owner, project, {"email": "unknown@example.com", "role": "viewer"}
        )
        assert inv_unknown.id is not None
        authenticated = make_user("auth@example.com")
        request_auth = SimpleNamespace(META={"REMOTE_ADDR": "198.51.100.42"}, user=authenticated)
        with pytest.raises(PermissionDenied):
            project_services.accept_invitation(request_auth, plain_unknown)

        inv_missing, plain_missing = project_services.create_invitation(
            owner, project, {"email": "new-missing@example.com", "role": "viewer"}
        )
        assert inv_missing.id is not None
        request_anon = SimpleNamespace(META={"REMOTE_ADDR": "198.51.100.43"}, user=None)
        with pytest.raises(DRFValidationError):
            project_services.accept_invitation(request_anon, plain_missing)

        inv_weak, plain_weak = project_services.create_invitation(
            owner, project, {"email": "new-weak@example.com", "role": "viewer"}
        )
        assert inv_weak.id is not None
        with pytest.raises(DRFValidationError):
            project_services.accept_invitation(
                request_anon, plain_weak, display_name="New Person", password="short"
            )


# --- accounts service edge paths ---


def test_pending_user_and_mfa_throttle_edges() -> None:
    user = make_user("mfa@example.com")
    pending_key = accounts_services.MFA_PENDING_KEY
    expired = {pending_key: {"user_id": str(user.id), "expires_at": int(time.time()) - 10}}
    request = SimpleNamespace(session=expired)
    with pytest.raises(AuthenticationFailed):
        accounts_services._pending_user(request)
    assert pending_key not in expired

    unknown = {pending_key: {"user_id": str(uuid.uuid4()), "expires_at": int(time.time()) + 100}}
    with pytest.raises(AuthenticationFailed):
        accounts_services._pending_user(SimpleNamespace(session=unknown))
    assert pending_key not in unknown

    user.is_active = False
    user.save(update_fields=["is_active"])
    inactive = {pending_key: {"user_id": str(user.id), "expires_at": int(time.time()) + 100}}
    with pytest.raises(AuthenticationFailed):
        accounts_services._pending_user(SimpleNamespace(session=inactive))
    assert pending_key not in inactive


def test_verify_mfa_throttle_clears_pending_marker(monkeypatch: pytest.MonkeyPatch) -> None:
    user = make_user("mfa-throttle@example.com")
    pending_key = accounts_services.MFA_PENDING_KEY
    session = {pending_key: {"user_id": str(user.id), "expires_at": int(time.time()) + 100}}

    def _throttled(*_args: object, **_kwargs: object) -> None:
        raise Throttled(wait=60)

    monkeypatch.setattr(accounts_services, "check_throttle", _throttled)
    with pytest.raises(Throttled):
        accounts_services.verify_mfa(SimpleNamespace(session=session), "000000")
    assert pending_key not in session


def test_password_reset_inactive_user_paths() -> None:
    user = make_user("inactive-reset@example.com")
    user.is_active = False
    user.save(update_fields=["is_active"])
    request = SimpleNamespace(META={"REMOTE_ADDR": "203.0.113.61"})
    with override_settings(EMAIL_CONFIGURED=True):
        accounts_services.request_password_reset(request, user.email)
    assert not PasswordResetToken.objects.filter(user=user).exists()

    token = PasswordResetToken.objects.create(
        user=user,
        token_hash=accounts_services.token_hash("plain-token"),
        expires_at=timezone.now() + timedelta(hours=1),
    )
    assert token.id is not None
    with pytest.raises(DRFValidationError):
        accounts_services.confirm_password_reset(request, "plain-token", "Valid-Password-123!")

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import PasswordResetToken, SecurityEvent, User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, force_login_with_markers, login
from apps.audit.models import AuditEvent
from apps.budgets.models import BudgetAllocation
from apps.comments.models import Comment
from apps.decisions.models import Decision
from apps.exports.models import ScheduleRevision
from apps.media.models import AssetLink, MediaAsset
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Membership, Project, Role
from apps.projects.services import create_invitation
from apps.projects.tests.helpers import make_project, make_user
from apps.purchasing.models import Delivery, DeliveryLine, PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier, SupplierBranch
from apps.visits.models import SupplierVisit, VisitAction


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
@pytest.mark.parametrize("app_env", ["production", "staging", "", "PRODUCTION"])
def test_seed_demo_refuses_outside_development_or_test(
    app_env: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", app_env)
    with override_settings(APP_ENV=app_env):
        with pytest.raises(CommandError, match="development or test"):
            call_command("seed_demo")
    assert Project.objects.count() == 0
    assert User.objects.count() == 0


@pytest.mark.django_db
def test_seed_demo_refuses_unset_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    with override_settings(APP_ENV="development"):
        with pytest.raises(CommandError, match="development or test"):
            call_command("seed_demo")
    assert Project.objects.count() == 0
    assert User.objects.count() == 0


@pytest.mark.django_db
def test_seed_demo_refuses_production_settings_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.production")
    with override_settings(APP_ENV="development"):
        with pytest.raises(CommandError, match="development or test"):
            call_command("seed_demo")


@pytest.mark.django_db
def test_seed_demo_creates_fictional_data_and_is_idempotent(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    media_root = tmp_path / "media"
    media_root.mkdir()
    with override_settings(APP_ENV="test", MEDIA_ROOT=str(media_root)):
        call_command("seed_demo")

    assert User.objects.count() == 4
    emails = sorted(User.objects.values_list("email", flat=True))
    assert emails == [
        "demo-builder@example.invalid",
        "demo-editor@example.invalid",
        "demo-owner@example.invalid",
        "demo-viewer@example.invalid",
    ]
    for user in User.objects.all():
        assert not user.has_usable_password()
        assert user.is_superuser is False
    owner = User.objects.get(email="demo-owner@example.invalid")
    project = Project.objects.get(name="DEMO: Fictional Renovation")
    assert project.created_by_id == owner.id
    roles = set(Membership.objects.filter(project=project).values_list("role", flat=True))
    assert roles == {Role.OWNER, Role.EDITOR, Role.BUILDER, Role.VIEWER}
    assert Room.objects.filter(project=project).count() == 2
    assert Category.objects.filter(project=project, name="Kitchen").exists()
    assert Requirement.objects.filter(project=project).count() == 2
    supplier = Supplier.objects.get(project=project, name="DEMO Fictional Supplies")
    assert supplier.email.endswith("@example.invalid")
    assert SupplierBranch.objects.filter(project=project, supplier=supplier).exists()
    option = ProductOption.objects.get(project=project, name="DEMO Chrome Mixer Tap")
    offer = Offer.objects.get(project=project, option=option)
    price = OfferPrice.objects.get(project=project, offer=offer)
    assert price.amount == Decimal("180.0000")
    assert SupplierVisit.objects.filter(project=project, supplier=supplier).exists()
    assert VisitAction.objects.filter(project=project).exists()
    decision = Decision.objects.get(project=project, state="approved")
    assert decision.option_id == option.id
    assert BudgetAllocation.objects.filter(project=project, scope="project").exists()
    order = PurchaseOrder.objects.get(project=project)
    assert order.reference == "PO-0001"
    assert PurchaseOrderLine.objects.filter(order=order).exists()
    delivery = Delivery.objects.get(project=project, order=order)
    assert delivery.status == "received"
    assert DeliveryLine.objects.filter(delivery=delivery).exists()
    assert Comment.objects.filter(project=project, author=owner).exists()
    assert MediaAsset.objects.filter(project=project, status="ready").exists()
    assert AssetLink.objects.filter(project=project).exists()
    revision = ScheduleRevision.objects.get(project=project, title="DEMO Schedule Revision 1")
    assert revision.status == "ready"
    assert revision.snapshot["rows"]
    # Audit rows exist and metadata never leaks the demo email addresses.
    assert AuditEvent.objects.filter(project_id=project.id).exists()
    for event in AuditEvent.objects.all():
        assert "@" not in str(event.metadata)

    tracked_models = (
        User,
        Project,
        Membership,
        Category,
        Room,
        Requirement,
        Supplier,
        SupplierBranch,
        ProductOption,
        Offer,
        OfferPrice,
        SupplierVisit,
        VisitAction,
        Decision,
        BudgetAllocation,
        PurchaseOrder,
        PurchaseOrderLine,
        Delivery,
        DeliveryLine,
        MediaAsset,
        AssetLink,
        Comment,
        ScheduleRevision,
    )
    before = {model.__name__: model.objects.count() for model in tracked_models}
    project_id = project.id

    with override_settings(APP_ENV="test", MEDIA_ROOT=str(media_root)):
        call_command("seed_demo")

    after = {model.__name__: model.objects.count() for model in tracked_models}
    assert after == before
    assert Project.objects.get(name="DEMO: Fictional Renovation").id == project_id


@pytest.mark.django_db
def test_anonymise_user_by_email_clears_pii_and_blocks_access(tmp_path: Any) -> None:
    owner = make_user("owner@example.com")
    target = User.objects.create_user(
        email="Target.Person@Example.com", display_name="Target Person", password=PASSWORD
    )
    project = make_project(owner)
    membership = Membership.objects.create(
        project=project, user=target, role=Role.EDITOR, created_by=owner
    )
    invitation, _plain = create_invitation(
        owner, project, {"email": target.email, "role": Role.VIEWER}
    )
    PasswordResetToken.objects.create(
        user=target,
        token_hash="a" * 64,
        expires_at=timezone.now() + timedelta(hours=1),
    )
    TOTPDevice.objects.create(user=target, name="totp", confirmed=True)
    device = StaticDevice.objects.create(user=target, name="recovery-codes")
    StaticToken.objects.create(device=device, token="recovery-token")
    client = csrf_client()
    force_login_with_markers(client, target)
    old_epoch = target.session_epoch
    old_id = target.id

    call_command("anonymise_user", "target.person@example.com")

    target.refresh_from_db()
    assert target.id == old_id
    assert target.email.startswith("anonymised-") and target.email.endswith("@invalid")
    assert "target" not in target.email
    assert target.display_name != "Target Person"
    assert target.display_name == "Anonymised user"
    assert target.is_active is False
    assert target.anonymised_at is not None
    assert target.session_epoch == old_epoch + 1
    assert not target.has_usable_password()
    assert not target.check_password(PASSWORD)
    assert PasswordResetToken.objects.get(user=target).used_at is not None
    assert not TOTPDevice.objects.filter(user=target).exists()
    assert not StaticDevice.objects.filter(user=target).exists()
    assert not StaticToken.objects.filter(device__user=target).exists()
    membership.refresh_from_db()
    assert membership.revoked_at is not None
    invitation.refresh_from_db()
    assert invitation.revoked_at is not None
    assert client.get("/api/v1/auth/me/").status_code == 401
    fresh = csrf_client()
    assert login(fresh, "target.person@example.com", PASSWORD).status_code == 401
    event = SecurityEvent.objects.get(user=target, event_type="user_anonymised")
    assert "target.person" not in event.email_hash
    membership_event = AuditEvent.objects.filter(
        project_id=project.id, event_type="membership.revoked", target_id=membership.id
    ).first()
    assert membership_event is not None
    assert membership_event.metadata == {"cause": "user_anonymised"}
    assert "target.person@example.com" not in str(membership_event.metadata)


@pytest.mark.django_db
def test_anonymise_user_by_uuid_and_idempotent_rerun() -> None:
    user = User.objects.create_user(
        email="by-id@example.com", display_name="By Id", password=PASSWORD
    )
    call_command("anonymise_user", str(user.id))
    user.refresh_from_db()
    first_email = user.email
    first_epoch = user.session_epoch
    first_anonymised_at = user.anonymised_at
    event_count = SecurityEvent.objects.filter(user=user).count()
    assert first_email.startswith("anonymised-")

    call_command("anonymise_user", str(user.id))
    user.refresh_from_db()
    assert user.email == first_email
    assert user.session_epoch == first_epoch
    assert user.anonymised_at == first_anonymised_at
    assert SecurityEvent.objects.filter(user=user).count() == event_count


@pytest.mark.django_db
def test_anonymise_user_preserves_last_active_owner_membership() -> None:
    owner = make_user("sole-owner@example.com")
    project = make_project(owner)
    membership = Membership.objects.get(project=project, user=owner)
    call_command("anonymise_user", owner.email)
    owner.refresh_from_db()
    membership.refresh_from_db()
    assert owner.anonymised_at is not None
    assert membership.revoked_at is None
    assert Project.objects.filter(id=project.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "identifier",
    ["", "   ", "not-an-email-or-uuid", "nobody@example.com"],
)
def test_anonymise_user_rejects_invalid_or_missing_targets(identifier: str) -> None:
    with pytest.raises(CommandError):
        call_command("anonymise_user", identifier)


@pytest.mark.django_db
def test_anonymise_user_rejects_unknown_uuid() -> None:
    with pytest.raises(CommandError, match="No user matches that UUID"):
        call_command("anonymise_user", "00000000-0000-0000-0000-000000000000")


@pytest.mark.django_db
def test_anonymise_user_revokes_owner_membership_when_another_owner_exists() -> None:
    target = make_user("target-owner@example.com")
    other_owner = make_user("other-owner@example.com")
    project = make_project(target)
    Membership.objects.create(project=project, user=other_owner, role=Role.OWNER, created_by=target)
    target_membership = Membership.objects.get(project=project, user=target)
    call_command("anonymise_user", target.email)
    target_membership.refresh_from_db()
    assert target_membership.revoked_at is not None
    assert Membership.objects.filter(
        project=project, user=other_owner, revoked_at__isnull=True, role=Role.OWNER
    ).exists()

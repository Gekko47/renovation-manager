"""Phase 6 products: workflow, validation, comparison, S02/S03/S05/S15, audit."""

import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.products import selectors, services, workflow
from apps.products.models import Offer, OptionStatusEvent, ProductOption
from apps.products.tests.helpers import (
    approved_option_with_offer,
    make_offer,
    make_option,
    make_price,
)
from apps.projects.models import Project, Role
from apps.projects.services import Conflict
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements.models import Requirement
from apps.requirements.tests.helpers import make_requirement
from apps.suppliers.tests.helpers import make_branch, make_supplier


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _options_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/options/"


def _offers_url(project: Any, option_id: Any) -> str:
    return f"{_options_url(project)}{option_id}/offers/"


def _prices_url(project: Any, option_id: Any, offer_id: Any) -> str:
    return f"{_offers_url(project, option_id)}{offer_id}/prices/"


def _comparison_url(project: Any, req_id: Any) -> str:
    return f"/api/v1/projects/{project.id}/requirements/{req_id}/comparison/"


# --- Workflow table (16 ordered pairs, independent literal oracle) ---
_ALLOWED = {
    ("candidate", "shortlisted"),
    ("shortlisted", "candidate"),
    ("candidate", "rejected"),
    ("shortlisted", "rejected"),
    ("rejected", "candidate"),
}
_STATUSES = ["candidate", "shortlisted", "rejected", "approved"]


@pytest.mark.django_db
@pytest.mark.parametrize("from_status", _STATUSES)
@pytest.mark.parametrize("to_status", _STATUSES)
def test_workflow_table_all_16_pairs(from_status: str, to_status: str) -> None:
    owner, project, _client = _setup()
    option = make_option(project, status=from_status)
    if (from_status, to_status) in _ALLOWED:
        result = services.change_option_status(owner, project, option, to_status, "why")
        assert result.status == to_status
        event = OptionStatusEvent.objects.filter(option=option).latest("created_at")
        assert event.from_status == from_status
        assert event.to_status == to_status
        assert event.reason == "why"
    else:
        with pytest.raises(workflow.InvalidTransition):
            services.change_option_status(owner, project, option, to_status, "why")
        option.refresh_from_db()
        assert option.status == from_status


@pytest.mark.django_db
def test_status_api_409_envelope_and_reason_not_in_audit() -> None:
    owner, project, client = _setup()
    option = make_option(project, status="candidate")
    resp = post(client, f"{_options_url(project)}{option.id}/status/", {"to": "approved"})
    assert resp.status_code == 409, resp.content
    assert resp.json()["error"]["code"] == "invalid_transition"
    resp = post(
        client,
        f"{_options_url(project)}{option.id}/status/",
        {"to": "rejected", "reason": "too expensive secret reason"},
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["rejection_reason"] == "too expensive secret reason"
    event = AuditEvent.objects.filter(
        project_id=project.id, event_type="option.status_changed"
    ).first()
    assert event is not None
    assert event.metadata == {"from_status": "candidate", "to_status": "rejected"}
    assert "too expensive" not in str(event.metadata)
    # rejected -> candidate clears rejection_reason
    resp = post(client, f"{_options_url(project)}{option.id}/status/", {"to": "candidate"})
    assert resp.status_code == 200
    assert resp.json()["rejection_reason"] == ""


@pytest.mark.django_db
def test_draft_rules_and_status_blocked() -> None:
    owner, project, client = _setup()
    # No requirement and not draft -> 400
    assert post(client, _options_url(project), {"name": "NoReq"}).status_code == 400
    resp = post(client, _options_url(project), dict[str, Any]({"name": "Drafty", "is_draft": True}))
    assert resp.status_code == 201, resp.content
    draft_id = resp.json()["id"]
    assert resp.json()["is_draft"] is True
    assert resp.json()["requirement"] is None
    # Draft cannot change status
    resp = post(client, f"{_options_url(project)}{draft_id}/status/", {"to": "shortlisted"})
    assert resp.status_code == 409, resp.content
    # Draft invisible to external
    user = make_user("ext@example.com", can_create=False)
    add_member(project, user, Role.VIEWER)
    ext = client_for(user)
    assert ext.get(f"{_options_url(project)}{draft_id}/").status_code == 404


# --- Validation: GTIN / specs / dimensions / url / price ---
@pytest.mark.django_db
@pytest.mark.parametrize(
    "barcode,ok",
    [
        ("96385074", True),  # GTIN-8 valid
        ("96385075", False),
        ("036000291452", True),  # GTIN-12 valid
        ("036000291453", False),
        ("5901234123457", True),  # GTIN-13 valid
        ("5901234123458", False),
        ("10012345678902", True),  # GTIN-14 valid
        ("10012345678903", False),
        ("ABC-12345", True),  # alphanumeric printable
        ("", True),
        ("x" * 65, False),
        ("  5901234123457  ", True),  # trimmed
    ],
)
def test_gtin_validation(barcode: str, ok: bool) -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    resp = post(
        client,
        _options_url(project),
        {"name": "GTINOpt", "requirement": str(req.id), "barcode": barcode},
    )
    assert (resp.status_code == 201) is ok, (barcode, resp.content)
    if ok and barcode.strip():
        assert resp.json()["barcode"] == barcode.strip()


@pytest.mark.django_db
def test_specifications_validation() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    base: dict[str, Any] = {"name": "SpecOpt", "requirement": str(req.id)}
    good = [{"name": "Width", "value": "600", "unit": "mm"}, {"name": "Finish", "value": "Matt"}]
    resp = post(client, _options_url(project), dict[str, Any]({**base, "specifications": good}))
    assert resp.status_code == 201, resp.content
    assert resp.json()["specifications"] == good
    for bad in (
        "not-a-list",
        [{"name": "Only"}],
        [{"value": "Only"}],
        [{"name": "  ", "value": "x"}],
        [{"name": "n", "value": "v", "extra": "x"}],
        [{"name": "n" * 201, "value": "v"}],
        [{"name": "n", "value": "v" * 201}],
        [{"name": "n", "value": "v", "unit": "u" * 201}],
        [{"name": f"n{i}", "value": "v"} for i in range(51)],
        ["not-a-dict"],
    ):
        resp = post(client, _options_url(project), dict[str, Any]({**base, "specifications": bad}))
        assert resp.status_code == 400, (bad, resp.content)


@pytest.mark.django_db
def test_dimensions_and_product_url_validation() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    base: dict[str, Any] = {"name": "DimOpt", "requirement": str(req.id)}
    resp = post(
        client,
        _options_url(project),
        {**base, "width": "600.5", "dimension_unit": "cm", "product_url": "https://example.com/p"},
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["width"] == "600.500"
    assert resp.json()["dimension_unit"] == "cm"
    for payload in (
        {"width": "-1"},
        {"height": "-0.001"},
        {"dimension_unit": "furlong"},
        {"product_url": "javascript:alert(1)"},
        {"product_url": "ftp://example.com/x"},
        {"product_url": "https://example.com/" + "a" * 500},
    ):
        resp = post(client, _options_url(project), {**base, **payload})
        assert resp.status_code == 400, (payload, resp.content)


@pytest.mark.django_db
def test_offer_price_validation_bounds() -> None:
    owner, project, client = _setup()
    option = make_option(project)
    offer = make_offer(project, option)
    url = _prices_url(project, option.id, offer.id)
    good = {
        "amount": "12.3456",
        "currency": "gbp",
        "tax_basis": "inclusive",
        "captured_on": "2026-01-01",
    }
    resp = post(client, url, good)
    assert resp.status_code == 201, resp.content
    assert resp.json()["currency"] == "GBP"  # upper-cased
    assert resp.json()["amount"] == "12.3456"
    for payload in (
        {"amount": "-1"},
        {"currency": "GB"},
        {"currency": "GBPX"},
        {"currency": "G1P"},
        {"tax_rate": "-1"},
        {"tax_rate": "100.01"},
        {"tax_basis": "bogus"},
        {"source": "bogus"},
        {"valid_until": "2025-12-31"},  # before captured_on
        {"source_reference": "x" * 201},
        {"captured_on": "not-a-date"},
    ):
        resp = post(client, url, {**good, **payload})
        assert resp.status_code == 400, (payload, resp.content)
    # tax_rate null + boundary 100 accepted
    assert (
        post(client, url, {**good, "tax_rate": "100", "captured_on": "2026-01-02"}).status_code
        == 201
    )
    assert (
        post(
            client, url, dict[str, Any]({**good, "tax_rate": None, "captured_on": "2026-01-03"})
        ).status_code
        == 201
    )


# --- CRUD / preferred / archive semantics ---
@pytest.mark.django_db
def test_option_offer_price_crud_first_offer_preferred_and_audit() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)
    resp = post(
        client,
        _options_url(project),
        {"name": "Tap", "requirement": str(req.id), "internal_notes": "secret-note"},
    )
    assert resp.status_code == 201, resp.content
    option_id = resp.json()["id"]
    assert resp.json()["status"] == "candidate"
    supplier = make_supplier(project, name="TapSupplier")
    resp = post(client, _offers_url(project, option_id), {"supplier": str(supplier.id)})
    assert resp.status_code == 201, resp.content
    offer_id = resp.json()["id"]
    assert resp.json()["supplier_summary"]["name"] == "TapSupplier"
    assert "internal_notes" not in resp.json()["supplier_summary"]
    got = client.get(f"{_options_url(project)}{option_id}/")
    assert got.json()["preferred_offer"] == offer_id  # first offer auto-preferred
    # Second offer does not steal preferred
    supplier2 = make_supplier(project, name="Second")
    resp2 = post(client, _offers_url(project, option_id), {"supplier": str(supplier2.id)})
    assert resp2.status_code == 201
    got = client.get(f"{_options_url(project)}{option_id}/")
    assert got.json()["preferred_offer"] == offer_id
    # Explicit preferred change
    resp = post(
        client,
        f"{_options_url(project)}{option_id}/preferred-offer/",
        {"offer": resp2.json()["id"]},
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["preferred_offer"] == resp2.json()["id"]
    # Price append + audit ids/amounts only
    resp = post(
        client,
        _prices_url(project, option_id, offer_id),
        {"amount": "9.9900", "currency": "GBP", "captured_on": "2026-01-01"},
    )
    assert resp.status_code == 201, resp.content
    events = {e.event_type: e for e in AuditEvent.objects.filter(project_id=project.id)}
    for key in (
        "option.created",
        "offer.created",
        "offer_price.created",
        "option.preferred_offer_changed",
    ):
        assert key in events, events.keys()
    assert "secret-note" not in str(events["option.created"].metadata)
    assert events["offer_price.created"].metadata == {"amount": "9.9900", "currency": "GBP"}


@pytest.mark.django_db
def test_preferred_rejections_and_archive_preferred_409() -> None:
    owner, project, client = _setup()
    opt_a = make_option(project, name="A")
    opt_b = make_option(project, name="B")
    offer_a = make_offer(project, opt_a)
    opt_a.preferred_offer = offer_a
    opt_a.save(update_fields=["preferred_offer", "updated_at"])
    # Cross-option preferred -> 400
    resp = post(
        client, f"{_options_url(project)}{opt_b.id}/preferred-offer/", {"offer": str(offer_a.id)}
    )
    assert resp.status_code == 400, resp.content
    # Archive preferred offer -> 409
    resp = post(client, f"{_offers_url(project, opt_a.id)}{offer_a.id}/archive/", {})
    assert resp.status_code == 409, resp.content
    # Archived offer cannot become preferred
    offer_b = make_offer(project, opt_b)
    Offer.objects.filter(id=offer_b.id).update(archived_at=offer_b.created_at)
    resp = post(
        client, f"{_options_url(project)}{opt_b.id}/preferred-offer/", {"offer": str(offer_b.id)}
    )
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_double_archive_restore_409_and_no_delete_route() -> None:
    _owner, project, client = _setup()
    option = make_option(project)
    base = f"{_options_url(project)}{option.id}"
    assert post(client, f"{base}/restore/", {}).status_code == 409
    assert post(client, f"{base}/archive/", {}).status_code == 200
    assert post(client, f"{base}/archive/", {}).status_code == 409
    assert post(client, f"{base}/restore/", {}).status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 409
    # No DELETE anywhere (405 from DRF for unsupported method on detail)
    assert client.delete(f"{base}/").status_code in (401, 403, 404, 405)
    assert ProductOption.objects.filter(id=option.id).exists()
    # Offer double-archive likewise (non-preferred offer)
    offer = make_offer(project, option)
    offer2 = make_offer(project, option)
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    obase = f"{_offers_url(project, option.id)}{offer2.id}"
    assert post(client, f"{obase}/archive/", {}).status_code == 200
    assert post(client, f"{obase}/archive/", {}).status_code == 409
    assert post(client, f"{obase}/restore/", {}).status_code == 200
    assert post(client, f"{obase}/restore/", {}).status_code == 409


@pytest.mark.django_db
def test_archived_project_writes_409() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)
    Project.objects.filter(id=project.id).update(status="archived")
    project.refresh_from_db()
    resp = post(client, _options_url(project), {"name": "Nope", "requirement": str(req.id)})
    assert resp.status_code == 409, resp.content
    with pytest.raises(Conflict):
        services.create_option(owner, project, {"name": "Nope", "requirement": req})


# --- S02 / S03 ---
@pytest.mark.django_db
def test_s02_cross_project_every_route() -> None:
    owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign_req = make_requirement(other_project)
    foreign_opt = make_option(other_project, requirement=foreign_req, name="ForeignOpt")
    foreign_offer = make_offer(other_project, foreign_opt)
    make_price(other_project, foreign_offer, other_owner)
    # Option detail/patch/status/archive/restore/preferred under this project -> 404
    base = f"{_options_url(project)}{foreign_opt.id}"
    assert client.get(f"{base}/").status_code == 404
    assert patch(client, f"{base}/", {"name": "Hijack"}, format="json").status_code == 404
    assert post(client, f"{base}/status/", {"to": "shortlisted"}).status_code == 404
    assert post(client, f"{base}/archive/", {}).status_code == 404
    assert post(client, f"{base}/restore/", {}).status_code == 404
    assert (
        post(client, f"{base}/preferred-offer/", {"offer": str(foreign_offer.id)}).status_code
        == 404
    )
    # Offers under foreign option -> 404; prices under foreign offer -> 404
    assert client.get(_offers_url(project, foreign_opt.id)).status_code == 404
    assert client.get(_prices_url(project, foreign_opt.id, foreign_offer.id)).status_code == 404
    # Comparison for foreign requirement -> 404
    assert client.get(_comparison_url(project, foreign_req.id)).status_code == 404
    listed = client.get(_options_url(project)).json()["results"]
    assert all(r["name"] != "ForeignOpt" for r in listed)


@pytest.mark.django_db
def test_s03_fk_mismatches_rejected() -> None:
    owner, project, client = _setup()
    other_owner = make_user("other3@example.com")
    other_project = make_project(other_owner, name="Other3")
    foreign_supplier = make_supplier(other_project, name="ForeignSup")
    foreign_branch = make_branch(other_project, foreign_supplier, name="ForeignBranch")
    foreign_req = make_requirement(other_project)
    option = make_option(project)
    # offer -> foreign supplier (API scoped field 400)
    resp = post(client, _offers_url(project, option.id), {"supplier": str(foreign_supplier.id)})
    assert resp.status_code == 400, resp.content
    # offer -> foreign branch via service
    own_supplier = make_supplier(project, name="OwnSup")
    with pytest.raises(ValidationError):
        services.create_offer(
            owner, project, option, {"supplier": own_supplier, "branch": foreign_branch}
        )
    # branch belongs to another supplier (same project)
    other_supplier = make_supplier(project, name="OtherSup")
    branch_of_other = make_branch(project, other_supplier, name="BranchOther")
    with pytest.raises(ValidationError):
        services.create_offer(
            owner, project, option, {"supplier": own_supplier, "branch": branch_of_other}
        )
    # archived supplier excluded
    archived_supplier = make_supplier(project, name="ArchSup")
    archived_supplier.archived_at = archived_supplier.created_at
    archived_supplier.save(update_fields=["archived_at", "updated_at"])
    with pytest.raises(ValidationError):
        services.create_offer(owner, project, option, {"supplier": archived_supplier})
    # option -> foreign requirement (API 400)
    resp = post(
        client,
        _options_url(project),
        {"name": "BadReq", "requirement": str(foreign_req.id)},
    )
    assert resp.status_code == 400, resp.content
    # option -> archived requirement via service
    arch_req = make_requirement(project)
    arch_req.archived_at = arch_req.created_at
    arch_req.save(update_fields=["archived_at", "updated_at"])
    with pytest.raises(ValidationError):
        services.create_option(owner, project, {"name": "BadArch", "requirement": arch_req})
    # preferred -> cross-project offer via service
    foreign_opt = make_option(other_project, requirement=foreign_req)
    foreign_offer = make_offer(other_project, foreign_opt)
    with pytest.raises(ValidationError):
        services.set_preferred_offer(owner, project, option, foreign_offer)


# --- S05 redaction ---
@pytest.mark.django_db
def test_s05_external_redaction_and_price_gating() -> None:
    owner, project, _client = _setup()
    req = make_requirement(project, status="approved", quantity=Decimal("2"))
    option, offer, _price = approved_option_with_offer(
        project, owner, requirement=req, amount=Decimal("120.0000"), tax_basis="inclusive"
    )
    option.internal_notes = "internal-secret"
    option.save(update_fields=["internal_notes", "updated_at"])
    candidate = make_option(project, requirement=req, name="CandidateSecret", status="candidate")
    for role, can_prices in ((Role.BUILDER, False), (Role.VIEWER, True)):
        user = make_user(f"{role}-s05@example.com", can_create=False)
        member = add_member(project, user, role)
        if can_prices:
            member.can_view_prices = True
            member.save(update_fields=["can_view_prices", "updated_at"])
        ext = client_for(user)
        # Approved option visible, internal_notes redacted, candidate hidden 404
        resp = ext.get(f"{_options_url(project)}{option.id}/")
        assert resp.status_code == 200, resp.content
        assert "internal_notes" not in resp.json()
        assert "internal-secret" not in resp.content.decode()
        assert ext.get(f"{_options_url(project)}{candidate.id}/").status_code == 404
        listed = ext.get(_options_url(project)).json()["results"]
        assert [r["id"] for r in listed] == [str(option.id)]
        # Prices list: 403 without prices.view, 200 with it
        price_resp = ext.get(_prices_url(project, option.id, offer.id))
        if can_prices:
            assert price_resp.status_code == 200, price_resp.content
            assert price_resp.json()["count"] == 1
            # MINOR 8: prices.view is read-only — price CREATE still needs
            # catalog.write, so an external viewer gets 403.
            create_resp = post(
                ext,
                _prices_url(project, option.id, offer.id),
                {
                    "amount": "1.0000",
                    "currency": "GBP",
                    "tax_basis": "inclusive",
                    "captured_on": "2026-01-02",
                },
            )
            assert create_resp.status_code == 403, create_resp.content
        else:
            assert price_resp.status_code == 403, price_resp.content
            # The request id is random and can contain "120" by chance.
            error = price_resp.json()["error"]
            error.pop("request_id")
            assert "120" not in str(error)
        # Comparison: price block omitted without prices.view
        comp = ext.get(_comparison_url(project, req.id))
        assert comp.status_code == 200, comp.content
        entry = comp.json()["options"][0]
        if can_prices:
            assert entry["price"] is not None
            assert entry["price"]["amount"] == "120.0000"
        else:
            assert entry["price"] is None
            assert entry["converted_unit_price"] is None
            # MAJOR 5: price-status signals are neutral without prices.view.
            assert entry["unpriced"] is False
            assert comp.json()["foreign_currency_prices"] == 0
            assert "120.0000" not in comp.content.decode()
        assert "internal-secret" not in comp.content.decode()


@pytest.mark.django_db
def test_s05_comparison_external_404_when_requirement_not_visible() -> None:
    owner, project, _client = _setup()
    req = make_requirement(project, status="to_research")
    approved_option_with_offer(project, owner, requirement=req)
    user = make_user("ext404@example.com", can_create=False)
    add_member(project, user, Role.BUILDER)
    ext = client_for(user)
    assert ext.get(_comparison_url(project, req.id)).status_code == 404


# --- S15 XSS inert ---
@pytest.mark.django_db
def test_s15_xss_payloads_inert_in_all_text_fields() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    payload = "<script>alert(1)</script>"
    resp = post(
        client,
        _options_url(project),
        dict[str, Any](
            {
                "name": payload,
                "requirement": str(req.id),
                "description": payload,
                "manufacturer": "<img src=x onerror=alert(1)>",
                "internal_notes": payload,
                "specifications": [{"name": payload, "value": "<svg onload=alert(1)>"}],
                "product_url": "https://example.com/?q=" + payload,
            }
        ),
    )
    assert resp.status_code == 201, resp.content
    oid = resp.json()["id"]
    got = client.get(f"{_options_url(project)}{oid}/")
    assert got["Content-Type"].startswith("application/json")
    assert got.json()["name"] == payload
    assert got.json()["specifications"][0]["value"] == "<svg onload=alert(1)>"
    # javascript: product_url rejected
    resp = post(
        client,
        _options_url(project),
        {"name": "BadUrl", "requirement": str(req.id), "product_url": "javascript:alert(1)"},
    )
    assert resp.status_code == 400
    assert not ProductOption.objects.filter(project=project, name="BadUrl").exists()


# --- Prices: ordering/current/unpriced, comparison conversion ---
@pytest.mark.django_db
def test_current_price_latest_captured_then_created_expired_still_current() -> None:
    owner, project, _client = _setup()
    option = make_option(project)
    offer = make_offer(project, option)
    make_price(project, offer, owner, amount=Decimal("10"), captured_on="2026-01-01")
    latest = make_price(
        project,
        offer,
        owner,
        amount=Decimal("20"),
        captured_on="2026-02-01",
        valid_until="2026-02-02",
    )
    make_price(project, offer, owner, amount=Decimal("15"), captured_on="2026-01-15")
    current = selectors.current_price(offer)
    assert current is not None and current.id == latest.id  # expired-by-valid_until still current


@pytest.mark.django_db
def test_comparison_tax_conversion_both_directions_and_round_once() -> None:
    owner, project, client = _setup()
    # Project inclusive, default tax 20. Price exclusive 100 -> converted 120 inc.
    req = make_requirement(project, quantity=Decimal("3"), status="approved")
    opt_ex = make_option(project, requirement=req, name="ExOpt", status="candidate")
    offer_ex = make_offer(project, opt_ex)
    opt_ex.preferred_offer = offer_ex
    opt_ex.save(update_fields=["preferred_offer", "updated_at"])
    make_price(
        project,
        offer_ex,
        owner,
        amount=Decimal("100.0000"),
        tax_basis="exclusive",
        tax_rate=None,
        captured_on="2026-01-01",
    )
    # Price inclusive 120 with explicit rate 20 (same-basis conversion stays 120)
    opt_in = make_option(project, requirement=req, name="InOpt", status="shortlisted")
    offer_in = make_offer(project, opt_in)
    opt_in.preferred_offer = offer_in
    opt_in.save(update_fields=["preferred_offer", "updated_at"])
    make_price(
        project,
        offer_in,
        owner,
        amount=Decimal("120.0000"),
        tax_basis="inclusive",
        tax_rate=Decimal("20.00"),
        captured_on="2026-01-01",
    )
    resp = client.get(_comparison_url(project, req.id))
    assert resp.status_code == 200, resp.content
    by_name = {o["name"]: o for o in resp.json()["options"]}
    # Ordering: shortlisted before candidate
    assert [o["name"] for o in resp.json()["options"]] == ["InOpt", "ExOpt"]
    assert by_name["ExOpt"]["converted_unit_price"] == "120.0000"
    assert by_name["ExOpt"]["line_total"] == "360.00"
    assert by_name["ExOpt"]["price"]["tax_rate"] == "20.00"  # effective fallback to project default
    assert by_name["InOpt"]["converted_unit_price"] == "120.0000"
    assert by_name["InOpt"]["line_total"] == "360.00"
    assert by_name["InOpt"]["unpriced"] is False

    # Reverse direction: project exclusive, price inclusive 120 @20% -> 100 ex
    Project.objects.filter(id=project.id).update(price_basis="exclusive")
    project.refresh_from_db()
    resp = client.get(_comparison_url(project, req.id))
    by_name = {o["name"]: o for o in resp.json()["options"]}
    assert by_name["InOpt"]["converted_unit_price"] == "100.0000", by_name["InOpt"]
    assert by_name["InOpt"]["line_total"] == "300.00"


@pytest.mark.django_db
def test_comparison_unpriced_foreign_and_no_preferred_and_rejected_filter() -> None:
    owner, project, client = _setup()
    req = make_requirement(project, quantity=Decimal("2"))
    # No preferred offer -> unpriced
    make_option(project, requirement=req, name="NoOffer", status="candidate")
    # Foreign currency preferred price -> unpriced, raw shown, excluded from totals
    opt_fx = make_option(project, requirement=req, name="FxOpt", status="candidate")
    offer_fx = make_offer(project, opt_fx)
    opt_fx.preferred_offer = offer_fx
    opt_fx.save(update_fields=["preferred_offer", "updated_at"])
    make_price(
        project, offer_fx, owner, amount=Decimal("50"), currency="EUR", captured_on="2026-01-01"
    )
    # Rejected excluded by default
    make_option(project, requirement=req, name="RejOpt", status="rejected")
    resp = client.get(_comparison_url(project, req.id))
    assert resp.status_code == 200, resp.content
    names = [o["name"] for o in resp.json()["options"]]
    assert "RejOpt" not in names
    by_name = {o["name"]: o for o in resp.json()["options"]}
    assert by_name["NoOffer"]["unpriced"] is True
    assert by_name["NoOffer"]["price"] is None
    assert by_name["FxOpt"]["unpriced"] is True
    assert by_name["FxOpt"]["price"]["currency"] == "EUR"
    assert by_name["FxOpt"]["price"]["amount"] == "50.0000"
    assert by_name["FxOpt"]["converted_unit_price"] is None
    assert by_name["FxOpt"]["line_total"] is None
    assert resp.json()["foreign_currency_prices"] == 1
    resp = client.get(_comparison_url(project, req.id) + "?include_rejected=true")
    assert "RejOpt" in [o["name"] for o in resp.json()["options"]]


@pytest.mark.django_db
def test_price_history_ordering_api() -> None:
    owner, project, client = _setup()
    option = make_option(project)
    offer = make_offer(project, option)
    make_price(project, offer, owner, amount=Decimal("10"), captured_on="2026-01-01")
    make_price(project, offer, owner, amount=Decimal("30"), captured_on="2026-03-01")
    make_price(project, offer, owner, amount=Decimal("20"), captured_on="2026-02-01")
    resp = client.get(_prices_url(project, option.id, offer.id))
    assert resp.status_code == 200
    amounts = [r["amount"] for r in resp.json()["results"]]
    assert amounts == ["30.0000", "20.0000", "10.0000"]


# --- Currency lock (m7) ---
@pytest.mark.django_db
def test_currency_lock_after_first_price() -> None:
    owner, project, client = _setup()
    option = make_option(project)
    offer = make_offer(project, option)
    # Before any price: currency PATCH works
    resp = patch(client, f"/api/v1/projects/{project.id}/", {"currency": "EUR"}, format="json")
    assert resp.status_code == 200, resp.content
    project.refresh_from_db()
    make_price(project, offer, owner, currency="EUR")
    resp = patch(client, f"/api/v1/projects/{project.id}/", {"currency": "USD"}, format="json")
    assert resp.status_code == 409, resp.content
    resp = patch(
        client, f"/api/v1/projects/{project.id}/", {"price_basis": "exclusive"}, format="json"
    )
    assert resp.status_code == 409, resp.content


# --- option_counts + query counts ---
@pytest.mark.django_db
def test_option_counts_internal_and_external() -> None:
    owner, project, client = _setup()
    req = make_requirement(project, status="approved")
    make_option(project, requirement=req, name="C1", status="candidate")
    make_option(project, requirement=req, name="S1", status="shortlisted")
    make_option(project, requirement=req, name="R1", status="rejected")
    make_option(project, requirement=req, name="A1", status="approved")
    make_option(project, requirement=None, is_draft=True, name="D1")
    arch = make_option(project, requirement=req, name="Arch", status="candidate")
    arch.archived_at = arch.created_at
    arch.save(update_fields=["archived_at", "updated_at"])
    resp = client.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/")
    assert resp.status_code == 200, resp.content
    assert resp.json()["option_counts"] == {
        "candidate": 1,
        "shortlisted": 1,
        "rejected": 1,
        "approved": 1,
    }
    user = make_user("extcounts@example.com", can_create=False)
    add_member(project, user, Role.VIEWER)
    ext = client_for(user)
    resp = ext.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/")
    assert resp.json()["option_counts"] == {
        "candidate": 0,
        "shortlisted": 0,
        "rejected": 0,
        "approved": 1,
    }


@pytest.mark.django_db
def test_query_counts_bounded_no_n_plus_1() -> None:
    owner, project, client = _setup()
    reqs = []
    for i in range(10):
        req = make_requirement(project, name=f"Req{i}")
        reqs.append(req)
        opt = make_option(project, requirement=req, name=f"Opt{i}")
        offer = make_offer(project, opt)
        opt.preferred_offer = offer
        opt.save(update_fields=["preferred_offer", "updated_at"])
        make_price(project, offer, owner, captured_on="2026-01-01")
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(f"/api/v1/projects/{project.id}/requirements/")
    assert resp.status_code == 200
    assert len(resp.json()["results"]) == 10
    assert len(ctx.captured_queries) <= 10, len(ctx.captured_queries)

    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_options_url(project))
    assert resp.status_code == 200
    assert len(ctx.captured_queries) <= 10, len(ctx.captured_queries)

    # MINOR 7: comparison over >=5 options/offers/prices, so a per-option
    # N+1 (one extra query per option) would breach the bound.
    comp_req = make_requirement(project, name="CompReq", quantity=Decimal("2"))
    for i in range(6):
        opt = make_option(project, requirement=comp_req, name=f"CompOpt{i}", status="candidate")
        offer = make_offer(project, opt)
        opt.preferred_offer = offer
        opt.save(update_fields=["preferred_offer", "updated_at"])
        make_price(project, offer, owner, captured_on="2026-01-01")
        make_price(project, offer, owner, captured_on="2026-01-02")
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_comparison_url(project, comp_req.id))
    assert resp.status_code == 200, resp.content
    # One query for the photos of all alternatives together (ADR 0071).
    assert len(resp.json()["options"]) == 6
    assert len(ctx.captured_queries) <= 13, len(ctx.captured_queries)


@pytest.mark.django_db
def test_option_list_search_never_internal_notes_and_rejected_filter() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    make_option(project, requirement=req, name="AlphaTap", internal_notes="needle-secret")
    make_option(project, requirement=req, name="BetaTap", status="rejected")
    resp = client.get(_options_url(project) + "?search=needle-secret")
    assert resp.json()["count"] == 0
    resp = client.get(_options_url(project) + "?search=AlphaTap")
    assert resp.json()["count"] == 1
    resp = client.get(_options_url(project))
    assert [r["name"] for r in resp.json()["results"]] == ["AlphaTap"]
    resp = client.get(_options_url(project) + "?include_rejected=true")
    assert resp.json()["count"] == 2
    # Rejected never deleted: no DELETE route, row persists after archive attempt flows
    assert ProductOption.objects.filter(project=project, status="rejected").exists()


@pytest.mark.django_db
def test_media_hooks_visibility() -> None:
    from apps.media.targets import is_target_visible_to

    owner, project, _client = _setup()
    req = make_requirement(project, status="approved")
    option, offer, _price = approved_option_with_offer(project, owner, requirement=req)
    candidate = make_option(project, requirement=req, name="Cand", status="candidate")
    builder = make_user("builder-media@example.com", can_create=False)
    member = add_member(project, builder, Role.BUILDER)
    owner_member = project.memberships.filter(user=owner).first()
    assert is_target_visible_to(member, "product_option", option) is True
    assert is_target_visible_to(member, "product_option", candidate) is False
    assert is_target_visible_to(member, "offer", offer) is True
    other_offer = make_offer(project, option)
    assert is_target_visible_to(member, "offer", other_offer) is False
    assert is_target_visible_to(owner_member, "product_option", candidate) is True


# --- Review regressions: BLOCKING 3, MAJOR 4, MAJOR 5 ---
@pytest.mark.django_db
def test_external_hidden_option_offers_and_prices_lists_404() -> None:
    """BLOCKING 3: hidden option/offer -> 404 (not 200-empty), like a
    nonexistent UUID, for an external member WITH prices.view."""
    owner, project, _client = _setup()
    req = make_requirement(project, status="approved")
    candidate = make_option(project, requirement=req, name="CandHidden", status="candidate")
    cand_offer = make_offer(project, candidate)
    candidate.preferred_offer = cand_offer
    candidate.save(update_fields=["preferred_offer", "updated_at"])
    make_price(project, cand_offer, owner, captured_on="2026-01-01")
    approved, approved_offer, _p = approved_option_with_offer(
        project, owner, requirement=req, amount=Decimal("10.0000")
    )
    user = make_user("ext-oracle@example.com", can_create=False)
    member = add_member(project, user, Role.VIEWER)
    member.can_view_prices = True
    member.save(update_fields=["can_view_prices", "updated_at"])
    ext = client_for(user)
    # Candidate (non-approved) option: offers + prices lists are 404.
    assert ext.get(_offers_url(project, candidate.id)).status_code == 404
    assert ext.get(_prices_url(project, candidate.id, cand_offer.id)).status_code == 404
    # Nonexistent UUIDs are indistinguishable (also 404).
    missing = uuid.uuid4()
    assert ext.get(_offers_url(project, missing)).status_code == 404
    assert ext.get(_prices_url(project, missing, missing)).status_code == 404
    assert ext.get(_prices_url(project, candidate.id, missing)).status_code == 404
    # Sanity: the approved option's lists still work.
    assert ext.get(_offers_url(project, approved.id)).status_code == 200
    assert ext.get(_prices_url(project, approved.id, approved_offer.id)).status_code == 200


@pytest.mark.django_db
def test_draft_completion_via_patch_rejected() -> None:
    """Phase 13 (ADR 0026 BLOCKER-1): PATCH still cannot complete a draft nor
    draft a non-draft; completion uses the dedicated complete endpoint.
    Ordinary draft edits and same-value resends still work."""
    _owner, project, client = _setup()
    req = make_requirement(project)
    resp = post(client, _options_url(project), dict[str, Any]({"name": "Drafty", "is_draft": True}))
    assert resp.status_code == 201, resp.content
    draft_id = resp.json()["id"]
    url = f"{_options_url(project)}{draft_id}/"
    # is_draft=false alone -> 400 with complete-endpoint guidance
    resp = patch(client, url, {"is_draft": False}, format="json")
    assert resp.status_code == 400
    assert "complete endpoint" in str(resp.json()["error"]["details"])
    # requirement set alone -> 400
    resp = patch(client, url, {"requirement": str(req.id)}, format="json")
    assert resp.status_code == 400
    assert "complete endpoint" in str(resp.json()["error"]["details"])
    # both together -> 400
    resp = patch(client, url, {"requirement": str(req.id), "is_draft": False}, format="json")
    assert resp.status_code == 400, resp.content
    # Ordinary edit + same-value is_draft=true still work; still a draft.
    resp = patch(client, url, {"name": "Drafty2", "is_draft": True}, format="json")
    assert resp.status_code == 200, resp.content
    assert resp.json()["is_draft"] is True
    assert resp.json()["requirement"] is None
    # Non-draft: is_draft=true -> 400; same requirement + is_draft=false -> 200.
    option = make_option(project, requirement=req, name="RealOpt")
    ourl = f"{_options_url(project)}{option.id}/"
    assert patch(client, ourl, {"is_draft": True}, format="json").status_code == 400
    resp = patch(client, ourl, {"requirement": str(req.id), "is_draft": False}, format="json")
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_s05_comparison_price_status_neutral_without_prices_view() -> None:
    """MAJOR 5: without prices.view, foreign_currency_prices=0 and every
    unpriced flag is neutral False — priced, foreign and unpriced options
    are indistinguishable. With prices.view the signals are truthful."""
    owner, project, _client = _setup()
    req = make_requirement(project, status="approved", quantity=Decimal("1"))
    # Approved + foreign-currency price (project currency is GBP by default).
    fx_opt, fx_offer, _p = approved_option_with_offer(
        project, owner, requirement=req, amount=Decimal("50.0000"), currency="EUR"
    )
    # Approved + no price at all (truthfully unpriced).
    bare = make_option(project, requirement=req, name="BareApproved", status="approved")
    bare_offer = make_offer(project, bare)
    bare.preferred_offer = bare_offer
    bare.save(update_fields=["preferred_offer", "updated_at"])
    user = make_user("ext-neutral@example.com", can_create=False)
    add_member(project, user, Role.BUILDER)
    ext = client_for(user)
    comp = ext.get(_comparison_url(project, req.id))
    assert comp.status_code == 200, comp.content
    assert comp.json()["foreign_currency_prices"] == 0
    assert comp.json()["options"], "expected approved options in comparison"
    assert all(o["unpriced"] is False for o in comp.json()["options"])
    assert all(o["price"] is None for o in comp.json()["options"])
    # With prices.view the truthful signals return.
    member = project.memberships.filter(user=user).first()
    member.can_view_prices = True
    member.save(update_fields=["can_view_prices", "updated_at"])
    comp = ext.get(_comparison_url(project, req.id))
    assert comp.status_code == 200, comp.content
    assert comp.json()["foreign_currency_prices"] == 1
    by_name = {o["name"]: o for o in comp.json()["options"]}
    assert by_name[fx_opt.name]["unpriced"] is True
    assert by_name["BareApproved"]["unpriced"] is True


# --- Phase 13 draft completion (ADR 0026 BLOCKER-1) ---
def _complete_url(project: Any, option_id: Any) -> str:
    return f"{_options_url(project)}{option_id}/complete/"


def _make_draft(client: Any, project: Any, name: str = "Drafty", **extra: Any) -> str:
    resp = post(
        client,
        _options_url(project),
        dict[str, Any]({"name": name, "is_draft": True, **extra}),
    )
    assert resp.status_code == 201, resp.content
    return str(resp.json()["id"])


@pytest.mark.django_db
def test_complete_option_success_transitions_and_audit() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)
    # Names stay required at draft creation.
    blank_create = post(
        client, _options_url(project), dict[str, Any]({"name": "   ", "is_draft": True})
    )
    assert blank_create.status_code == 400
    draft_id = _make_draft(
        client,
        project,
        name="Captured option",
        barcode="5901234123457",
        description="capture notes",
        internal_notes="internal capture notes",
    )
    # Completion payload is requirement-only: extra name/barcode are ignored.
    resp = post(
        client,
        _complete_url(project, draft_id),
        {
            "requirement": str(req.id),
            "name": "Hacked",
            "barcode": "96385074",
            "internal_notes": "overwritten",
        },
    )
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["is_draft"] is False
    assert body["requirement"] == str(req.id)
    assert body["status"] == "candidate"
    assert body["name"] == "Captured option"
    assert body["barcode"] == "5901234123457"
    assert body["description"] == "capture notes"
    assert body["internal_notes"] == "internal capture notes"
    assert body["allowed_transitions"] == ["shortlisted", "rejected"]
    audit = AuditEvent.objects.filter(project_id=project.id, event_type="option.completed").first()
    assert audit is not None
    assert audit.target_type == "product_option"
    assert str(audit.target_id) == draft_id
    assert audit.metadata == {}
    assert "5901234123457" not in str(audit.metadata)
    assert "capture notes" not in str(audit.metadata)
    # Normal manual transitions work after completion.
    resp = post(client, f"{_options_url(project)}{draft_id}/status/", {"to": "shortlisted"})
    assert resp.status_code == 200, resp.content
    assert resp.json()["status"] == "shortlisted"


@pytest.mark.django_db
def test_complete_option_validation_errors() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    draft_id = _make_draft(client, project)
    # Missing and null requirement -> 400.
    payloads: list[dict[str, Any]] = [{}, {"requirement": None}]
    for payload in payloads:
        resp = post(client, _complete_url(project, draft_id), payload)
        assert resp.status_code == 400, resp.content
        assert "requirement" in resp.json()["error"]["details"]
    # A draft whose stored name is blank cannot be completed (direct ORM write).
    blank = make_option(project, requirement=None, is_draft=True, name="   ")
    resp = post(client, _complete_url(project, blank.id), {"requirement": str(req.id)})
    assert resp.status_code == 400, resp.content
    assert "name" in resp.json()["error"]["details"]
    blank.refresh_from_db()
    assert blank.is_draft is True and blank.requirement_id is None


@pytest.mark.django_db
def test_s03_complete_cross_project_and_archived_requirement_rejected() -> None:
    owner, project, client = _setup()
    draft_id = _make_draft(client, project)
    other_owner = make_user("other-owner@example.com")
    other_project = make_project(other_owner)
    foreign_req = make_requirement(other_project)
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(foreign_req.id)})
    assert resp.status_code == 400, resp.content
    assert "requirement" in resp.json()["error"]["details"]
    req = make_requirement(project)
    req.archived_at = req.created_at
    req.save(update_fields=["archived_at"])
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 400, resp.content
    assert "requirement" in resp.json()["error"]["details"]
    # Service-level defense in depth (serializer scoping alone is not trusted).
    draft = ProductOption.objects.get(id=draft_id)
    with pytest.raises(ValidationError):
        services.complete_option(owner, project, draft, {"requirement": foreign_req})
    with pytest.raises(ValidationError):
        services.complete_option(owner, project, draft, {"requirement": req})


@pytest.mark.django_db
def test_complete_option_rechecks_requirement_row_fresh() -> None:
    """A stale requirement instance passed to the service is re-fetched inside
    the transaction; a row archived after the caller loaded it is rejected."""
    owner, project, _client = _setup()
    req = make_requirement(project)
    draft = make_option(project, requirement=None, is_draft=True, name="StaleReqDraft")
    stale_requirement = Requirement.objects.get(pk=req.pk)
    assert stale_requirement.archived_at is None
    req.archived_at = req.created_at
    req.save(update_fields=["archived_at"])
    with pytest.raises(ValidationError) as excinfo:
        services.complete_option(owner, project, draft, {"requirement": stale_requirement})
    assert "Must not be archived." in str(excinfo.value.detail)
    draft.refresh_from_db()
    assert draft.is_draft is True and draft.requirement_id is None


@pytest.mark.django_db
def test_complete_option_state_conflicts_409() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    # Archived draft -> 409 (reachable through the complete action's queryset).
    archived_draft = make_option(project, requirement=None, is_draft=True, name="ArchivedDraft")
    archived_draft.archived_at = archived_draft.created_at
    archived_draft.save(update_fields=["archived_at"])
    resp = post(client, _complete_url(project, archived_draft.id), {"requirement": str(req.id)})
    assert resp.status_code == 409, resp.content
    # Non-draft -> 409.
    real = make_option(project, requirement=req, name="RealOption")
    resp = post(client, _complete_url(project, real.id), {"requirement": str(req.id)})
    assert resp.status_code == 409, resp.content
    # Double complete -> 409, state from the first call preserved.
    draft_id = _make_draft(client, project)
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 200, resp.content
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 409, resp.content
    option = ProductOption.objects.get(id=draft_id)
    assert option.is_draft is False and option.requirement_id == req.id


@pytest.mark.django_db
def test_s04_complete_capability_and_visibility_ordering() -> None:
    owner, project, client = _setup()
    req = make_requirement(project)
    draft_id = _make_draft(client, project)
    url = _complete_url(project, draft_id)
    # Anonymous -> 401.
    from apps.projects.tests.helpers import anon_client

    assert post(anon_client(), url, {"requirement": str(req.id)}).status_code == 401
    # Non-member -> 404 (membership resolved before capability).
    outsider = make_user("outsider-complete@example.com", can_create=False)
    assert post(client_for(outsider), url, {"requirement": str(req.id)}).status_code == 404
    # Builder/viewer lack catalog.write -> 403 capability-first, even though
    # the draft is hidden from them (ordering pinned here and in the matrix).
    for role in (Role.BUILDER, Role.VIEWER):
        member_user = make_user(f"{role}-complete@example.com", can_create=False)
        add_member(project, member_user, role)
        resp = post(client_for(member_user), url, {"requirement": str(req.id)})
        assert resp.status_code == 403, resp.content
        assert resp.json()["error"]["code"] == "permission_denied"
    # Editor can complete.
    editor = make_user("editor-complete@example.com", can_create=False)
    add_member(project, editor, Role.EDITOR)
    resp = post(client_for(editor), url, {"requirement": str(req.id)})
    assert resp.status_code == 200, resp.content
    # Revoked/expired memberships -> 404 on the next request (S10).
    from apps.projects.tests.helpers import set_expired, set_revoked

    revoked_user = make_user("revoked-complete@example.com", can_create=False)
    revoked_m = add_member(project, revoked_user, Role.EDITOR)
    set_revoked(revoked_m, owner)
    assert post(client_for(revoked_user), url, {"requirement": str(req.id)}).status_code == 404
    expired_user = make_user("expired-complete@example.com", can_create=False)
    expired_m = add_member(project, expired_user, Role.EDITOR)
    set_expired(expired_m)
    assert post(client_for(expired_user), url, {"requirement": str(req.id)}).status_code == 404


@pytest.mark.django_db
def test_s05_external_draft_list_empty_and_retrieve_404() -> None:
    _owner, project, _client = _setup()
    req = make_requirement(project)
    draft_id = _make_draft(client=_client, project=project)
    _make_draft(client=_client, project=project, name="SecondDraft")
    user = make_user("ext-draft@example.com", can_create=False)
    add_member(project, user, Role.VIEWER)
    ext = client_for(user)
    # Canonical filter is is_draft=true; externals get an empty list (200).
    resp = ext.get(_options_url(project) + "?is_draft=true")
    assert resp.status_code == 200, resp.content
    assert resp.json()["count"] == 0
    assert resp.json()["results"] == []
    # Draft retrieve is 404 for externals (indistinguishable from missing).
    assert ext.get(f"{_options_url(project)}{draft_id}/").status_code == 404
    # Complete is capability-first 403 for external roles.
    resp = ext.post(_complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 403, resp.content
    # Internal canonical draft filter lists drafts.
    owner_client = client_for(project.created_by)
    resp = owner_client.get(_options_url(project) + "?is_draft=true")
    assert resp.status_code == 200, resp.content
    assert resp.json()["count"] == 2


@pytest.mark.django_db
def test_draft_gtin_regression_complete_preserves_barcode() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    # Invalid GTIN is rejected at draft creation too.
    resp = post(
        client,
        _options_url(project),
        dict[str, Any]({"name": "BadBarcode", "is_draft": True, "barcode": "5901234123458"}),
    )
    assert resp.status_code == 400, resp.content
    assert "barcode" in resp.json()["error"]["details"]
    draft_id = _make_draft(client, project, name="GoodBarcode", barcode="5901234123457")
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 200, resp.content
    assert resp.json()["barcode"] == "5901234123457"


@pytest.mark.django_db
def test_complete_then_propose_decision_succeeds() -> None:
    _owner, project, client = _setup()
    req = make_requirement(project)
    draft_id = _make_draft(client, project, name="CompleteThenPropose")
    resp = post(client, _complete_url(project, draft_id), {"requirement": str(req.id)})
    assert resp.status_code == 200, resp.content
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/decisions/",
        {"option": draft_id, "quantity": "1"},
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["option"] == draft_id
    assert resp.json()["state"] == "proposed"


@pytest.mark.django_db
def test_draft_list_query_count_bounded() -> None:
    _owner, project, client = _setup()
    for i in range(10):
        make_option(project, requirement=None, is_draft=True, name=f"Draft {i}")
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_options_url(project) + "?is_draft=true&limit=200")
    assert resp.status_code == 200, resp.content
    assert resp.json()["count"] == 10
    assert len(ctx.captured_queries) <= 10, len(ctx.captured_queries)

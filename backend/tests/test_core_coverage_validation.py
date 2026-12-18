"""Pure validation/helper coverage for security-critical service modules (Phase 15)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from rest_framework.exceptions import Throttled
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts import services as accounts_services
from apps.audit.services import _validate_metadata
from apps.budgets import services as budget_services
from apps.decisions import services as decision_services
from apps.exports import services as export_services
from apps.media import services as media_services
from apps.products import services as product_services
from apps.purchasing import services as purchasing_services
from apps.requirements import services as requirement_services
from apps.suppliers import services as supplier_services
from apps.visits import services as visit_services

# --- audit metadata validation ---


def test_audit_metadata_rejects_unsupported_value_and_forbidden_key() -> None:
    with pytest.raises(ValueError, match="Unsupported audit metadata value"):
        _validate_metadata({"target": object()})
    with pytest.raises(ValueError, match="Forbidden audit metadata key"):
        _validate_metadata({"password": "x"})


# --- budgets validation helpers ---


def test_budget_scope_combo_reports_every_invalid_combination() -> None:
    marker = object()
    cases = [
        (budget_services.BudgetScope.PROJECT, marker, None, Decimal("0")),
        (budget_services.BudgetScope.PROJECT, None, marker, Decimal("0")),
        (budget_services.BudgetScope.CATEGORY, None, None, Decimal("0")),
        (budget_services.BudgetScope.CATEGORY, marker, marker, Decimal("0")),
        (budget_services.BudgetScope.CATEGORY, marker, None, Decimal("1")),
        (budget_services.BudgetScope.ROOM, None, None, Decimal("0")),
        (budget_services.BudgetScope.ROOM, marker, marker, Decimal("0")),
        (budget_services.BudgetScope.ROOM, None, marker, Decimal("1")),
        ("unknown", None, None, Decimal("0")),
    ]
    for scope, category, room, contingency in cases:
        with pytest.raises(DRFValidationError):
            budget_services._validate_scope_combo(scope, category, room, contingency)


def test_budget_same_project_target_and_amounts_reject_bad_inputs() -> None:
    project = SimpleNamespace(id="p1")
    category = SimpleNamespace(project_id="other", archived_at=None)
    room = SimpleNamespace(project_id="p1", archived_at=object())
    with pytest.raises(DRFValidationError):
        budget_services._validate_same_project_target(project, category, room)
    with pytest.raises(DRFValidationError):
        budget_services._validate_amounts(Decimal("-1"), Decimal("-2"))


# --- decisions validation helpers ---


def test_decision_validation_helpers_reject_bad_inputs() -> None:
    with pytest.raises(DRFValidationError):
        decision_services._validate_quantity("not-a-number")
    with pytest.raises(DRFValidationError):
        decision_services._validate_quantity("0")
    with pytest.raises(DRFValidationError):
        decision_services._clean_reason("x" * 501)

    project = SimpleNamespace(id="p1")
    requirement = SimpleNamespace(id="r1")
    base = {
        "project_id": "p1",
        "requirement_id": "r1",
        "is_draft": False,
        "archived_at": None,
        "status": "candidate",
    }
    with pytest.raises(DRFValidationError):
        decision_services._verify_option_for_decision(project, requirement, None)
    for override in (
        {"project_id": "other"},
        {"requirement_id": "other"},
        {"is_draft": True},
        {"archived_at": object()},
        {"status": "rejected"},
    ):
        option = SimpleNamespace(**{**base, **override})
        with pytest.raises(DRFValidationError):
            decision_services._verify_option_for_decision(project, requirement, option)
    approved = SimpleNamespace(**{**base, "status": "approved"})
    with pytest.raises(Exception) as exc:
        decision_services._verify_option_for_decision(
            project, requirement, approved, for_approve=True
        )
    assert exc.value.status_code == 409  # type: ignore[attr-defined]


# --- products validation helpers ---


def test_product_validators_cover_limits_and_enum_errors() -> None:
    with pytest.raises(DRFValidationError):
        product_services.validate_name("x" * 201)
    with pytest.raises(DRFValidationError):
        product_services.validate_barcode("x" * 65)
    with pytest.raises(DRFValidationError):
        product_services.validate_barcode("bad\x00barcode")
    assert product_services.validate_specifications(None) == []
    assert product_services.validate_dimension(None, "width") is None
    assert product_services.validate_dimension("", "width") is None
    with pytest.raises(DRFValidationError):
        product_services.validate_dimension("not-a-number", "width")
    with pytest.raises(DRFValidationError):
        product_services.validate_dimension("-1", "width")
    with pytest.raises(DRFValidationError):
        product_services.validate_dimension_unit("ft")
    with pytest.raises(DRFValidationError):
        product_services.validate_product_url("https://example.invalid/" + "a" * 500)
    with pytest.raises(DRFValidationError):
        product_services.validate_amount("not-a-number")
    with pytest.raises(DRFValidationError):
        product_services.validate_tax_rate("not-a-number")
    with pytest.raises(DRFValidationError):
        product_services.validate_tax_basis("nope")
    with pytest.raises(DRFValidationError):
        product_services.validate_source("nope")
    with pytest.raises(DRFValidationError):
        product_services.validate_availability("nope")
    with pytest.raises(DRFValidationError):
        product_services.validate_lead_time("nope")
    with pytest.raises(DRFValidationError):
        product_services.validate_lead_time("-1")
    with pytest.raises(DRFValidationError):
        product_services._validate_short_text("x" * 201, "sku")
    assert product_services._coerce_date("2026-01-01", "captured_on") == date(2026, 1, 1)
    with pytest.raises(DRFValidationError):
        product_services._coerce_date("not-a-date", "captured_on")


def test_product_parent_verification_rejects_missing_cross_project_and_archived() -> None:
    project = SimpleNamespace(id="p1")
    with pytest.raises(DRFValidationError):
        product_services._verify_supplier(project, None)
    with pytest.raises(DRFValidationError):
        product_services._verify_supplier(project, SimpleNamespace(project_id="other"))
    supplier = SimpleNamespace(id="s1", project_id="p1", archived_at=None)
    with pytest.raises(DRFValidationError):
        product_services._verify_branch(
            project,
            supplier,
            SimpleNamespace(project_id="p1", supplier_id="s1", archived_at=object()),
        )


# --- purchasing validation/pricing helpers ---


def test_purchasing_helpers_validate_numbers_decisions_and_offers() -> None:
    with pytest.raises(DRFValidationError):
        purchasing_services._dec("not-a-number", "unit_price")
    with pytest.raises(DRFValidationError):
        purchasing_services._check_qty_cap(SimpleNamespace(), Decimal("0"))  # type: ignore[arg-type]

    project = SimpleNamespace(id="p1", currency="GBP", default_tax_rate="20.00")
    supplier = SimpleNamespace(id="s1")
    decision = SimpleNamespace(project_id="p1", option_id="o1", state="approved")
    with pytest.raises(DRFValidationError):
        purchasing_services._resolve_pricing(
            project, supplier, decision, SimpleNamespace(project_id="other"), {}
        )
    with pytest.raises(DRFValidationError):
        purchasing_services._resolve_pricing(
            project,
            supplier,
            decision,
            SimpleNamespace(project_id="p1", option_id="other"),
            {},
        )
    with pytest.raises(DRFValidationError):
        purchasing_services._resolve_pricing(
            project,
            supplier,
            decision,
            SimpleNamespace(
                project_id="p1", option_id="o1", archived_at=object(), supplier_id="s1"
            ),
            {},
        )
    with pytest.raises(DRFValidationError):
        purchasing_services._resolve_pricing(
            project, supplier, decision, None, {"unit_price": "-1", "tax_basis": "inclusive"}
        )
    with pytest.raises(DRFValidationError):
        purchasing_services._validate_decision(project, SimpleNamespace(project_id="other"))
    with pytest.raises(DRFValidationError):
        purchasing_services._validate_decision(
            project, SimpleNamespace(project_id="p1", state="proposed")
        )


# --- requirements validation helpers ---


def test_requirement_parent_and_parent_validation_reject_bad_inputs() -> None:
    project = SimpleNamespace(id="p1")
    with pytest.raises(DRFValidationError):
        requirement_services._verify_parent(
            project, SimpleNamespace(project_id="other", archived_at=None), "category"
        )
    with pytest.raises(DRFValidationError):
        requirement_services._verify_parent(
            project, SimpleNamespace(project_id="p1", archived_at=object()), "category"
        )
    with pytest.raises(DRFValidationError):
        requirement_services._validate_requirement_parents(project, {"category": None})
    category = SimpleNamespace(project_id="p1", archived_at=None)
    with pytest.raises(DRFValidationError):
        requirement_services._validate_requirement_parents(
            project, {"category": category, "quantity": "0"}
        )
    with pytest.raises(DRFValidationError):
        requirement_services._validate_requirement_parents(
            project, {"category": category, "quantity": "1", "estimated_unit_cost": "-1"}
        )


# --- suppliers validation helpers ---


def test_supplier_validation_helpers_reject_bad_inputs() -> None:
    project = SimpleNamespace(id="p1")
    with pytest.raises(DRFValidationError):
        supplier_services._verify_supplier_parent(project, None)
    with pytest.raises(DRFValidationError):
        supplier_services._verify_branch_parent(
            project, SimpleNamespace(id="s1"), SimpleNamespace(project_id="other")
        )
    with pytest.raises(DRFValidationError):
        supplier_services._validate_email("a" * 250 + "@example.com")


# --- visits helper validation ---


def test_visit_helpers_coerce_datetime_and_require_supplier() -> None:
    assert visit_services._coerce_date(datetime(2026, 2, 3, 12, 30), "visited_on") == date(
        2026, 2, 3
    )
    project = SimpleNamespace(id="p1")
    with pytest.raises(DRFValidationError):
        visit_services._resolve_supplier(project, None)


# --- exports scope filter validation ---


def test_exports_scope_filter_normalises_none_and_rejects_bad_shapes() -> None:
    project = SimpleNamespace(id="p1")
    assert export_services._normalise_scope_filter(project, None) == {}
    with pytest.raises(DRFValidationError):
        export_services._normalise_scope_filter(project, "not-a-dict")
    with pytest.raises(DRFValidationError):
        export_services._normalise_scope_filter(project, {"unknown": []})
    with pytest.raises(DRFValidationError):
        export_services._normalise_scope_filter(project, {"room_ids": "not-a-list"})


# --- media pure helpers ---


class _NoSeekStream:
    def read(self, size: int = -1) -> bytes:
        return b"prefix-bytes"[:size]


def test_media_read_prefix_handles_stream_without_seek() -> None:
    assert media_services._read_prefix(_NoSeekStream(), 6) == b"prefix"  # type: ignore[arg-type]


def test_media_image_flatten_and_save_cover_cmyk_palette_and_other_formats() -> None:
    from PIL import Image

    from apps.media import sandbox_decode

    rgb = Image.new("RGB", (2, 2), "red")
    assert sandbox_decode._flatten_for_jpeg(rgb) is rgb
    cmyk = Image.new("CMYK", (2, 2))
    assert sandbox_decode._flatten_for_jpeg(cmyk).mode == "RGB"
    palette = Image.new("P", (2, 2))
    assert sandbox_decode._flatten_for_jpeg(palette).mode == "RGB"
    assert sandbox_decode._save_image(Image.new("RGB", (2, 2)), "BMP")


def test_media_revision_reference_check_handles_registry_edges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asset = SimpleNamespace(id="asset-1")
    monkeypatch.setattr(media_services.apps, "is_installed", lambda _label: False)
    assert media_services._is_revision_referenced(asset) is False  # type: ignore[arg-type]

    monkeypatch.setattr(media_services.apps, "is_installed", lambda _label: True)

    def _missing_model(*_args: object, **_kwargs: object) -> Any:
        raise LookupError

    monkeypatch.setattr(media_services.apps, "get_model", _missing_model)
    assert media_services._is_revision_referenced(asset) is False  # type: ignore[arg-type]

    class _FakeQuery:
        def __init__(self, exists: bool) -> None:
            self._exists = exists

        def exists(self) -> bool:
            return self._exists

    class _FakeObjects:
        def __init__(self, exists: bool) -> None:
            self._exists = exists

        def filter(self, **_kwargs: object) -> _FakeQuery:
            return _FakeQuery(self._exists)

    class _FakeRevisionModel:
        def __init__(self, exists: bool) -> None:
            self.objects = _FakeObjects(exists)

    monkeypatch.setattr(
        media_services.apps, "get_model", lambda *_a, **_k: _FakeRevisionModel(True)
    )
    assert media_services._is_revision_referenced(asset) is True  # type: ignore[arg-type]

    calls = {"n": 0}

    class _SequencedObjects:
        def filter(self, **_kwargs: object) -> _FakeQuery:
            calls["n"] += 1
            return _FakeQuery(calls["n"] == 2)

    class _SequencedModel:
        objects = _SequencedObjects()

    monkeypatch.setattr(media_services.apps, "get_model", lambda *_a, **_k: _SequencedModel())
    assert media_services._is_revision_referenced(asset) is True  # type: ignore[arg-type]


# --- accounts pure helpers / cache failure branches ---


class _FakeCache:
    def __init__(
        self,
        *,
        get_raises: bool = False,
        add_result: bool | Exception = False,
        incr_result: int | Exception = 1,
        set_raises: bool = False,
        delete_raises: bool = False,
        ttl_result: int | Exception | None = None,
    ) -> None:
        self.get_raises = get_raises
        self.add_result = add_result
        self.incr_result = incr_result
        self.set_raises = set_raises
        self.delete_raises = delete_raises
        self.ttl_result = ttl_result

    def get(self, _key: str) -> Any:
        if self.get_raises:
            raise RuntimeError("cache down")
        return None

    def add(self, _key: str, _value: int, timeout: int | None = None) -> bool:
        if isinstance(self.add_result, Exception):
            raise self.add_result
        return bool(self.add_result)

    def incr(self, _key: str) -> int:
        if isinstance(self.incr_result, Exception):
            raise self.incr_result
        return int(self.incr_result)

    def set(self, _key: str, _value: int, timeout: int | None = None) -> bool:
        if self.set_raises:
            raise RuntimeError("set failed")
        return True

    def delete(self, _key: str) -> bool:
        if self.delete_raises:
            raise RuntimeError("delete failed")
        return True

    def ttl(self, _key: str) -> int | None:
        if isinstance(self.ttl_result, Exception):
            raise self.ttl_result
        return self.ttl_result


def test_accounts_client_ip_and_request_id_helpers() -> None:
    # ADR 0043/S27: accounts reads the middleware-resolved trusted client IP,
    # never raw X-Forwarded-For.
    request = SimpleNamespace(client_ip="198.51.100.7", META={"REMOTE_ADDR": "203.0.113.5"})
    assert accounts_services.get_client_ip(request) == "198.51.100.7"
    fallback = SimpleNamespace(
        META={
            "REMOTE_ADDR": "203.0.113.5",
            "HTTP_X_FORWARDED_FOR": "198.51.100.1, 198.51.100.2",
        }
    )
    assert accounts_services.get_client_ip(fallback) == "203.0.113.5"
    empty = SimpleNamespace(client_ip="", META={"REMOTE_ADDR": "203.0.113.5"})
    assert accounts_services.get_client_ip(empty) == "203.0.113.5"
    assert accounts_services.request_id_of(None) == ""


def test_accounts_throttle_cache_failure_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    ttl_ok = _FakeCache(ttl_result=42)
    monkeypatch.setattr(accounts_services, "cache", ttl_ok)
    assert accounts_services._cache_retry_after("k", 60) == 42

    ttl_error = _FakeCache(ttl_result=RuntimeError("ttl failed"))
    monkeypatch.setattr(accounts_services, "cache", ttl_error)
    assert accounts_services._cache_retry_after("k", 60) == 60

    # Security counters fail closed: backend errors are never treated as 0
    # (allow) or as a successful no-op increment.
    all_fail = _FakeCache(
        add_result=RuntimeError("add failed"),
        incr_result=RuntimeError("incr failed"),
    )
    monkeypatch.setattr(accounts_services, "cache", all_fail)
    with pytest.raises(RuntimeError):
        accounts_services.increment_throttle("scope", "id", 60)
    with pytest.raises(Throttled):
        accounts_services.reserve_throttle("scope", "id", 5, 60)

    add_ok_incr_fail = _FakeCache(
        add_result=True,
        incr_result=RuntimeError("incr failed"),
    )
    monkeypatch.setattr(accounts_services, "cache", add_ok_incr_fail)
    with pytest.raises(Throttled):
        accounts_services.reserve_throttle("scope", "id", 5, 60)

    add_lost_incr_fail = _FakeCache(
        add_result=False,
        incr_result=RuntimeError("incr failed"),
    )
    monkeypatch.setattr(accounts_services, "cache", add_lost_incr_fail)
    with pytest.raises(Throttled):
        accounts_services.reserve_throttle("scope", "id", 5, 60)

    # A key that expires between add and incr is re-initialized and retried.
    class _ExpiresOnceCache(_FakeCache):
        def __init__(self) -> None:
            super().__init__(add_result=True, incr_result=2)
            self.incr_calls = 0

        def incr(self, _key: str) -> int:
            self.incr_calls += 1
            if self.incr_calls == 1:
                raise ValueError("expired between add and incr")
            return 2

    retry_cache = _ExpiresOnceCache()
    monkeypatch.setattr(accounts_services, "cache", retry_cache)
    assert accounts_services.increment_throttle("scope", "id", 60) == 2
    assert retry_cache.incr_calls == 2

    # Clearing after success is best effort; a failure leaves counters intact.
    delete_fail = _FakeCache(delete_raises=True)
    monkeypatch.setattr(accounts_services, "cache", delete_fail)
    accounts_services.clear_throttle("scope", "id")

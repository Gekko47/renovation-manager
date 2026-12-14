"""Decisions hook/guard registries (ADR 0021 B3/B4/M6/M7).

Registered from ``DecisionsConfig.ready()`` into the owning apps' registries.
Phase 9 registers the real ``decision_in_use`` guard here.
"""

from collections.abc import Callable
from typing import Any

from django.utils import timezone

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.decisions.models import Decision

# --- decision_in_use seam (B4): default False; Phase 9 registers real check ---
DecisionInUseGuard = Callable[[Any], Any]
_decision_in_use_guards: list[DecisionInUseGuard] = []


def register_decision_in_use_guard(fn: DecisionInUseGuard) -> DecisionInUseGuard:
    if fn not in _decision_in_use_guards:
        _decision_in_use_guards.append(fn)
    return fn


def unregister_decision_in_use_guard(fn: DecisionInUseGuard) -> None:
    if fn in _decision_in_use_guards:
        _decision_in_use_guards.remove(fn)


def registered_decision_in_use_guards() -> list[DecisionInUseGuard]:
    return list(_decision_in_use_guards)


def decision_in_use(decision: Any) -> bool:
    """True if any registered guard reports the decision is in use."""
    for fn in list(_decision_in_use_guards):
        if fn(decision):
            return True
    return False


# --- Requirement archive guard (M7) ---
def requirement_archive_guard(requirement: Any) -> str | None:
    if Decision.objects.filter(
        requirement_id=requirement.id, state__in=["proposed", "approved"]
    ).exists():
        return "Requirement has proposed or approved decisions."
    return None


# --- allow_multiple_selections immutability guard (M6) ---
def allow_multiple_guard(requirement: Any, data: Any) -> str | None:
    if not isinstance(data, dict) or "allow_multiple_selections" not in data:
        return None
    if bool(data.get("allow_multiple_selections")) == bool(requirement.allow_multiple_selections):
        return None
    if Decision.objects.filter(requirement_id=requirement.id).exists():
        return "allow_multiple_selections cannot change once a decision exists."
    return None


# --- Option archive guard (B3) ---
def option_archive_guard(option: Any) -> str | None:
    if Decision.objects.filter(option_id=option.id, state__in=["proposed", "approved"]).exists():
        return "Option has proposed or approved decisions."
    return None


# --- Option reject hook (B3): auto-decline proposed decisions ---
def decline_proposed_decisions_for_option(
    actor: Any, project: Any, option: Any, reason: str, request_id: str
) -> None:
    """Decline every proposed decision for ``option`` (inside reject tx).

    Locks each decision row, sets declined + decided_by/at + reason (row
    only, never audit), and audits ``decision.declined`` with ids only.
    """
    proposed = list(
        Decision.objects.select_for_update()
        .filter(option_id=option.id, state="proposed")
        .order_by("created_at")
    )
    now = timezone.now()
    clean_reason = str(reason or "")[:500]
    for decision in proposed:
        decision.state = "declined"
        decision.decided_by = actor
        decision.decided_at = now
        decision.reason = clean_reason or None
        decision.save(update_fields=["state", "decided_by", "decided_at", "reason", "updated_at"])
        audit_services.record(
            project.id,
            actor,
            audit_events.DECISION_DECLINED,
            "decision",
            decision.id,
            {"requirement_id": str(decision.requirement_id), "option_id": str(decision.option_id)},
            request_id,
        )

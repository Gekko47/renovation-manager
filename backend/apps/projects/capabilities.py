"""Role → capability mapping (plan 5.1). The ONLY place this mapping lives."""

from typing import Any

from apps.projects.models import Role

# Ordered as in plan 5.1 table.
ALL_CAPABILITIES = [
    "project.view",
    "project.manage",
    "members.manage",
    "catalog.write",
    "internal.view",
    "media.upload",
    "decisions.propose",
    "decisions.approve",
    "comments.write_shared",
    "budget.manage",
    "budget.view",
    "prices.view",
    "orders.write",
    "orders.view",
    "schedules.issue",
    "schedules.view",
    "reports.export",
    "audit.view",
]


def capabilities_for(member: Any) -> list[str]:
    role = member.role
    caps: set[str] = set()
    caps.add("project.view")
    if role == Role.OWNER:
        caps.update(
            {
                "project.manage",
                "members.manage",
                "catalog.write",
                "internal.view",
                "media.upload",
                "decisions.propose",
                "decisions.approve",
                "comments.write_shared",
                "budget.manage",
                "budget.view",
                "prices.view",
                "orders.write",
                "orders.view",
                "schedules.issue",
                "schedules.view",
                "reports.export",
                "audit.view",
            }
        )
    elif role == Role.EDITOR:
        caps.update(
            {
                "catalog.write",
                "internal.view",
                "media.upload",
                "decisions.propose",
                "comments.write_shared",
                "budget.view",
                "prices.view",
                "orders.write",
                "orders.view",
                "schedules.issue",
                "schedules.view",
                "reports.export",
            }
        )
        if member.can_approve:
            caps.add("decisions.approve")
    elif role == Role.BUILDER:
        caps.add("comments.write_shared")
        caps.add("schedules.view")
        if member.can_view_budget:
            caps.add("budget.view")
        if member.can_view_prices:
            caps.add("prices.view")
        if member.can_view_orders:
            caps.add("orders.view")
    elif role == Role.VIEWER:
        caps.add("schedules.view")
        if member.can_view_budget:
            caps.add("budget.view")
        if member.can_view_prices:
            caps.add("prices.view")
        if member.can_view_orders:
            caps.add("orders.view")
    return [c for c in ALL_CAPABILITIES if c in caps]


def has_capability(member: Any, capability: str) -> bool:
    return capability in capabilities_for(member)

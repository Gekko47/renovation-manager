from datetime import date
from typing import Any

from apps.visits.models import SupplierVisit, VisitAction


def make_visit(project: Any, supplier: Any, actor: Any, **kwargs: Any) -> SupplierVisit:
    kwargs.setdefault("visited_on", date(2026, 1, 15))
    return SupplierVisit.objects.create(
        project=project, supplier=supplier, visited_by=actor, **kwargs
    )


def make_action(project: Any, visit: SupplierVisit, **kwargs: Any) -> VisitAction:
    kwargs.setdefault("description", "Follow up quote")
    kwargs.setdefault("due_on", date(2026, 2, 1))
    return VisitAction.objects.create(project=project, visit=visit, **kwargs)

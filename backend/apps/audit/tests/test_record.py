"""Audit metadata guard (fix 6): recursive validation."""

import uuid
from typing import Any

import pytest

from apps.accounts.models import User
from apps.audit import services as audit_services
from apps.audit.models import AuditEvent
from apps.audit.services import _validate_metadata


@pytest.mark.parametrize(
    "metadata",
    [
        {"payload": {"token": "x"}},
        {"detail": "a@b.com"},
        {"url": "https://x"},
        {"nested": [{"secret": "y"}]},
        {"deep": {"inner": {"password": "z"}}},
        {"link": "http://example.com/x"},
    ],
)
def test_audit_metadata_rejects_forbidden_nested_and_values(metadata: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _validate_metadata(metadata)


@pytest.mark.parametrize(
    "metadata",
    [
        {"fields": ["name"]},
        {"role": "editor"},
        {"status": "active"},
        {"count": 3},
        {"ratio": 1.5},
        {"flag": True},
        {"missing": None},
        {"target": str(uuid.uuid4())},
        {"nested": {"role": "viewer", "fields": ["name", "currency"]}},
    ],
)
def test_audit_metadata_allows_safe_values(metadata: dict[str, Any]) -> None:
    _validate_metadata(metadata)  # must not raise


@pytest.mark.django_db
def test_audit_record_inside_service_still_writes() -> None:
    # Audit layer (2) must not import projects (3); project_id has no FK.
    owner = User.objects.create_user(
        email="owner@example.com",
        display_name="Owner",
        password="correct-horse-battery-1",
    )
    project_id = uuid.uuid4()
    before = AuditEvent.objects.filter(project_id=project_id).count()
    event = audit_services.record(
        project_id, owner, "project.updated", "project", project_id, {"fields": ["name"]}, ""
    )
    assert event.id is not None
    assert AuditEvent.objects.filter(project_id=project_id).count() == before + 1
    with pytest.raises(ValueError):
        audit_services.record(
            project_id, owner, "project.updated", "project", project_id, {"detail": "a@b.com"}, ""
        )

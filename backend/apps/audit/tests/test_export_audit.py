"""Read-only export_audit --before DATE CSV command tests (Phase 4B)."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.audit.models import AuditEvent

pytestmark = pytest.mark.django_db


def test_export_audit_is_read_only_csv_safe_and_filters_before_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import django.utils.timezone as django_timezone

    project_id = uuid.uuid4()
    old_time = datetime(2026, 1, 1, tzinfo=UTC)
    with monkeypatch.context() as mp:
        mp.setattr(django_timezone, "now", lambda: old_time)
        old = AuditEvent.objects.create(
            project_id=project_id,
            event_type="project.updated",
            target_type="project",
            target_id=project_id,
            request_id="=cmd|' /C calc'!A0",
            metadata={"fields": ["name"]},
        )
    AuditEvent.objects.create(
        project_id=project_id,
        event_type="project.updated",
        target_type="project",
        target_id=project_id,
        request_id="future-event",
        metadata={},
    )
    count_before = AuditEvent.objects.count()
    old_updated_at = AuditEvent.objects.get(id=old.id).updated_at

    out = io.StringIO()
    call_command("export_audit", "--before", "2026-02-01", stdout=out)
    rows = list(csv.reader(io.StringIO(out.getvalue())))
    assert rows[0][0] == "id"
    assert len(rows) == 2
    exported = dict(zip(rows[0], rows[1], strict=True))
    assert exported["id"] == str(old.id)
    assert exported["event_type"] == "project.updated"
    assert exported["request_id"] == "'=cmd|' /C calc'!A0"
    assert exported["metadata"] == '{"fields": ["name"]}'
    assert exported["created_at"].endswith("Z")

    # Read-only: rows/count/updated_at untouched (append-only trigger intact).
    assert AuditEvent.objects.count() == count_before
    assert AuditEvent.objects.get(id=old.id).updated_at == old_updated_at


def test_export_audit_output_file_refuses_overwrite_and_validates_date(tmp_path: Any) -> None:
    project_id = uuid.uuid4()
    AuditEvent.objects.create(
        project_id=project_id,
        event_type="project.created",
        target_type="project",
        target_id=project_id,
        metadata={},
    )
    output = tmp_path / "audit.csv"
    call_command("export_audit", "--before", "2999-01-01", "--output", str(output))
    assert output.is_file()
    assert "project.created" in output.read_text(encoding="utf-8")
    with pytest.raises(CommandError, match="refusing to overwrite"):
        call_command("export_audit", "--before", "2999-01-01", "--output", str(output))
    with pytest.raises(CommandError, match="invalid --before"):
        call_command("export_audit", "--before", "not-a-date")

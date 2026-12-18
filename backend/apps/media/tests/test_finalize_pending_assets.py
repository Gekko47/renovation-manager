"""finalize_pending_assets idempotent re-enqueue path tests (Phase 4B)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.media import services
from apps.media.models import MediaAsset
from apps.projects.tests.helpers import make_project, make_user

pytestmark = pytest.mark.django_db


def _asset(owner: Any, project: Any, age_hours: int) -> MediaAsset:
    asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        uploaded_by=owner,
        status="pending_scan",
        storage_key=f"quarantine/{age_hours}.bin",
    )
    MediaAsset.objects.filter(id=asset.id).update(
        created_at=timezone.now() - timedelta(hours=age_hours)
    )
    asset.refresh_from_db()
    return asset


def test_finalize_pending_assets_reenqueues_only_old_pending_without_mutation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = make_user("finalize-owner@example.com")
    project = make_project(owner)
    old = _asset(owner, project, 5)
    recent = _asset(owner, project, 0)
    enqueued: list[str] = []
    monkeypatch.setattr(
        services, "_enqueue_process", lambda asset_id: enqueued.append(str(asset_id))
    )

    first = services.finalize_pending_assets(older_than_seconds=3600)
    assert first == {"enqueued": 1}
    assert enqueued == [str(old.id)]
    old.refresh_from_db()
    recent.refresh_from_db()
    assert old.status == "pending_scan"
    assert recent.status == "pending_scan"
    assert MediaAsset.objects.count() == 2

    # Safe to re-run: still pending and enqueued again, no row deletion/mutation.
    second = services.finalize_pending_assets(older_than_seconds=3600)
    assert second == {"enqueued": 1}
    assert enqueued == [str(old.id), str(old.id)]

    enqueued.clear()
    call_command("finalize_pending_assets", "--older-than-seconds", "3600")
    assert enqueued == [str(old.id)]
    assert MediaAsset.objects.count() == 2

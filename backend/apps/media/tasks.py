"""Media tasks (Phase 5, ADR 0046): ids only, reload + re-check, re-runnable."""

from typing import Any

from django.core.management import call_command
from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.media import services
from apps.media.models import MediaAsset
from apps.media.scan import ScannerUnavailable

_SCAN_MAX_RETRIES = 3


def _mark_processing_failed(asset_id: str) -> None:
    try:
        asset = MediaAsset.objects.get(id=asset_id)
    except (MediaAsset.DoesNotExist, ValueError, TypeError):
        return
    if asset.status == "pending_scan":
        from apps.media.scan import SCAN_BACKENDS, configured_backend

        backend = configured_backend()
        services._mark_rejected(
            asset,
            "processing_failed",
            backend if backend in SCAN_BACKENDS else None,
        )


@task(
    name="apps.media.tasks.process_asset",
    queue="default",
    pass_context=True,
    retry=RetryStrategy(max_attempts=_SCAN_MAX_RETRIES, wait=30, linear_wait=30),
)
def process_asset(context: Any, asset_id: str) -> None:
    try:
        services.process_asset(asset_id)
    except ScannerUnavailable:
        attempts = int(getattr(getattr(context, "job", None), "attempts", 0) or 0)
        if attempts >= _SCAN_MAX_RETRIES:
            _mark_processing_failed(asset_id)
            return
        raise


@task(
    name="apps.media.tasks.purge_deleted_assets",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="40 3 * * *",
    periodic_id="purge-deleted-assets",
)
def purge_deleted_assets(timestamp: int | None = None) -> int:
    return services.purge_deleted_assets()


@task(
    name="apps.media.tasks.reject_stale_pending_assets",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="5 * * * *",
    periodic_id="reject-stale-pending-assets",
)
def reject_stale_pending_assets(timestamp: int | None = None) -> int:
    return services.reject_stale_pending_assets()


@task(
    name="apps.media.tasks.finalize_pending_assets",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="*/30 * * * *",
    periodic_id="finalize-pending-assets",
    queueing_lock="finalize-pending-assets",
)
def finalize_pending_assets(timestamp: int | None = None) -> dict[str, int]:
    return services.finalize_pending_assets()


@task(
    name="apps.media.tasks.verify_media_report",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="0 4 * * *",
    periodic_id="verify-media-daily",
)
def verify_media_report(timestamp: int | None = None) -> str:
    call_command("verify_media", verbosity=0)
    return "ok"


@task(
    name="apps.media.tasks.media_audit_report",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="15 4 * * *",
    periodic_id="media-audit-daily",
)
def media_audit_report(timestamp: int | None = None) -> str:
    call_command("media_audit", verbosity=0)
    return "ok"


@task(
    name="apps.media.tasks.storage_check_report",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="30 * * * *",
    periodic_id="storage-check-hourly",
)
def storage_check_report(timestamp: int | None = None) -> str:
    call_command("storage_check", verbosity=0)
    return "ok"

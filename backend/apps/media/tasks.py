"""Media Celery tasks (plan 8): ids only, reload + re-check, re-runnable."""

from typing import Any

from celery import shared_task
from django.core.management import call_command

from apps.media import services
from apps.media.models import MediaAsset
from apps.media.scan import ScannerUnavailable


def _mark_scan_unavailable(asset_id: str) -> None:
    try:
        asset = MediaAsset.objects.get(id=asset_id)
    except (MediaAsset.DoesNotExist, ValueError, TypeError):
        return
    if asset.status == "pending_scan":
        from apps.media.scan import SCAN_BACKENDS, configured_backend

        backend = configured_backend()
        services._mark_rejected(
            asset,
            "scan_unavailable",
            backend if backend in SCAN_BACKENDS else None,
        )


@shared_task(bind=True, soft_time_limit=120, time_limit=180, max_retries=10)
def process_asset(self: Any, asset_id: str) -> None:
    try:
        services.process_asset(asset_id)
    except ScannerUnavailable:
        from django.conf import settings

        if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
            # Eager mode: Celery retry would propagate as an exception, so
            # execute the retry budget inline (countdown is ignored eagerly).
            for _ in range(10):
                try:
                    services.process_asset(asset_id)
                    return
                except ScannerUnavailable:
                    continue
            _mark_scan_unavailable(asset_id)
            return
        retries = int(getattr(self.request, "retries", 0) or 0)
        if retries >= 10:
            _mark_scan_unavailable(asset_id)
            return
        countdown = min(360, 30 * (2**retries))
        raise self.retry(
            exc=ScannerUnavailable("scanner unavailable"), countdown=countdown
        ) from None


@shared_task(soft_time_limit=300, time_limit=360)
def purge_deleted_assets() -> int:
    return services.purge_deleted_assets()


@shared_task(soft_time_limit=120, time_limit=180)
def reject_stale_pending_assets() -> int:
    return services.reject_stale_pending_assets()


@shared_task(soft_time_limit=180, time_limit=240)
def finalize_pending_assets() -> dict[str, int]:
    return services.finalize_pending_assets()


@shared_task(soft_time_limit=600, time_limit=660)
def verify_media_report() -> str:
    call_command("verify_media", verbosity=0)
    return "ok"


@shared_task(soft_time_limit=300, time_limit=360)
def media_audit_report() -> str:
    call_command("media_audit", verbosity=0)
    return "ok"


@shared_task(soft_time_limit=120, time_limit=180)
def storage_check_report() -> str:
    call_command("storage_check", verbosity=0)
    return "ok"

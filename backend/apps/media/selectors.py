"""Media read queries incl. visible_to(member) (plan 5.2, ADR-1/ADR-2)."""

from typing import Any

from django.db.models import QuerySet

from apps.media import targets as targets_module
from apps.media.models import AssetLink, MediaAsset
from apps.projects.models import Project


def _project_is_archived(member: Any) -> bool:
    """True when the member's project is archived (fresh DB read)."""
    project_id = getattr(member, "project_id", None)
    if project_id is None:
        return False
    return Project.objects.filter(id=project_id, status="archived").exists()


def _external_asset_visible(
    member: Any, asset: MediaAsset, resolved: dict[tuple[str, Any], Any]
) -> bool:
    links = list(asset.links.all())
    if not links:
        return True
    for link in links:
        target = resolved.get((link.target_type, link.target_id))
        # resolved targets exclude archived/cross-project targets; a
        # missing/archived target is not visible, but other links may still
        # make the asset visible.
        if target is not None and targets_module.is_target_visible_to(
            member, link.target_type, target
        ):
            return True
    return False


def visible_to(member: Any, model: type[Any] | None = None) -> QuerySet[Any]:
    target = model or MediaAsset
    # Review M2 (consistent with requirements Phase 3 F1): external members
    # must not see assets of an archived project at all (404 on retrieve and
    # on the content path, which resolves via this queryset). Internal
    # members are unaffected and may still retrieve/restore.
    if member.is_external and _project_is_archived(member):
        if target is AssetLink:
            return AssetLink.objects.none()
        return MediaAsset.objects.none()
    if target is AssetLink:
        qs_link: QuerySet[Any] = AssetLink.objects.filter(project_id=member.project_id)
        if member.is_external:
            asset_ids = list(visible_to(member, MediaAsset).values_list("id", flat=True))
            return qs_link.filter(asset_id__in=asset_ids).select_related("asset")
        return qs_link.select_related("asset")
    # schedule_export assets are system-generated and downloadable only
    # via exports endpoints (ADR 0024 BLOCKING-3): invisible here.
    qs: QuerySet[Any] = MediaAsset.objects.filter(project_id=member.project_id).exclude(
        kind="schedule_export"
    )
    if member.is_external:
        shared_ready = list(
            qs.filter(visibility="shared", status="ready").prefetch_related("links")
        )
        pairs = [
            (link.target_type, link.target_id)
            for asset in shared_ready
            for link in asset.links.all()
        ]
        # One query per target_type instead of one per link (no N+1).
        resolved = targets_module.resolve_targets(member.project_id, pairs)
        visible_ids = [
            asset.id for asset in shared_ready if _external_asset_visible(member, asset, resolved)
        ]
        return MediaAsset.objects.filter(id__in=visible_ids).prefetch_related("links")
    return qs.exclude(status="deleted").prefetch_related("links")

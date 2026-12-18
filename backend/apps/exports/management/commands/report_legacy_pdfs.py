"""Report legacy PDF references (read-only; ADR 0042 Phase 1A).

Lists ScheduleRevisions that still reference a legacy `pdf_asset` and
MediaAssets stored as `application/pdf`. Never deletes rows or bytes and never
prints file contents.
"""

from typing import Any

from django.core.management.base import BaseCommand

from apps.exports.models import ScheduleRevision
from apps.media.models import MediaAsset


class Command(BaseCommand):
    help = "List legacy PDF revision assets and application/pdf media assets (read-only)."

    def handle(self, *args: Any, **options: Any) -> None:
        revision_pdf_ids = list(
            ScheduleRevision.objects.filter(pdf_asset__isnull=False)
            .exclude(pdf_asset_id=None)
            .order_by("project_id", "number")
            .values_list("id", "project_id", "number", "pdf_asset_id")
        )
        self.stdout.write(f"revisions_with_pdf_asset: {len(revision_pdf_ids)}")
        for revision_id, project_id, number, asset_id in revision_pdf_ids:
            self.stdout.write(
                f"revision id={revision_id} project={project_id} number={number} "
                f"pdf_asset={asset_id}"
            )

        pdf_assets = list(
            MediaAsset.objects.filter(content_type__iexact="application/pdf")
            .order_by("project_id", "created_at", "id")
            .values_list("id", "project_id", "kind", "status")
        )
        self.stdout.write(f"assets_content_type_pdf: {len(pdf_assets)}")
        for asset_id, project_id, kind, status in pdf_assets:
            self.stdout.write(
                f"asset id={asset_id} project={project_id} kind={kind} status={status}"
            )

"""Backfill Appendix B categories for pre-Phase-3 projects (ADR-1)."""

from typing import Any

from django.db import migrations

DEFAULT_CATEGORIES = [
    "Flooring",
    "Lighting",
    "Electrical",
    "Plumbing",
    "Heating and ventilation",
    "Kitchen",
    "Bathroom",
    "Tiling",
    "Doors and ironmongery",
    "Windows",
    "Paint and finishes",
    "Joinery and storage",
    "Appliances",
    "Fixtures and fittings",
    "External and landscaping",
    "Other",
]


def backfill(apps: Any, schema_editor: Any) -> None:
    Project = apps.get_model("projects", "Project")
    Category = apps.get_model("requirements", "Category")
    for project in Project.objects.all().iterator():
        existing = {
            name.lower()
            for name in Category.objects.filter(
                project_id=project.id, archived_at__isnull=True
            ).values_list("name", flat=True)
        }
        Category.objects.bulk_create(
            [
                Category(project_id=project.id, name=name, sort_order=index)
                for index, name in enumerate(DEFAULT_CATEGORIES)
                if name.lower() not in existing
            ]
        )


def reverse_backfill(apps: Any, schema_editor: Any) -> None:
    # Intentional no-op (F4 review fix). The previous reverse deleted every
    # category whose name matched a default across ALL projects, including
    # user-created/renamed categories that merely share a default name and
    # categories seeded by the project-created hook for projects created
    # after this migration ran. There is no reliable way, at reverse time,
    # to distinguish rows this migration seeded from rows users created or
    # the hook seeded, and deleting business records on a downgrade is
    # worse than leaving idempotent seed rows behind (they are harmless
    # defaults, archived/restorable like any category). Safest correct
    # reverse: do nothing; a downgrade to pre-Phase-3 code simply leaves
    # the seeded categories in place.
    return None


class Migration(migrations.Migration):
    dependencies = [
        ("requirements", "0001_initial"),
        ("projects", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(backfill, reverse_backfill),
    ]

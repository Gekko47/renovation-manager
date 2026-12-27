"""Give existing types a kind and add the missing ones. Renames and deletes nothing (ADR 0071)."""

from typing import Any

from django.db import migrations

KINDS = {
    "flooring": "Flooring",
    "tiles": "Tiles",
    "paint": "Paint",
    "wallpaper": "Wallpaper",
    "lighting": "Lighting",
    "sockets": "Sockets and switches",
    "heating": "Heating",
    "doors": "Doors",
    "windows": "Windows",
    "curtains": "Curtains and blinds",
    "units": "Kitchen units",
    "worktop": "Worktop",
    "sink": "Sink and tap",
    "appliance": "Appliances",
    "bath": "Bath",
    "shower": "Shower",
    "toilet": "Toilet",
    "basin": "Basin and tap",
    "bed": "Bed",
    "sofa": "Sofa and chairs",
    "storage": "Storage",
    "garden": "Garden",
    "other": "Other",
}
# Earlier default names. Kitchen, Bathroom, Plumbing and "Fixtures and fittings"
# cover several kinds, so they stay "other".
OLD_NAMES = {
    "electrical": "sockets",
    "heating and ventilation": "heating",
    "tiling": "tiles",
    "doors and ironmongery": "doors",
    "paint and finishes": "paint",
    "joinery and storage": "storage",
    "external and landscaping": "garden",
}


def set_kinds(apps: Any, schema_editor: Any) -> None:
    Project = apps.get_model("projects", "Project")
    Category = apps.get_model("requirements", "Category")
    kind_of = {name.lower(): kind for kind, name in KINDS.items()} | OLD_NAMES
    for project_id in Project.objects.values_list("id", flat=True).iterator():
        names, kinds = set(), set()
        for category in Category.objects.filter(project_id=project_id):
            category.kind = kind_of.get(category.name.strip().lower(), "other")
            category.save(update_fields=["kind"])
            if category.archived_at is None:
                names.add(category.name.strip().lower())
            # An archived default was removed on purpose, so it is not added again.
            kinds.add(category.kind)
        Category.objects.bulk_create(
            Category(project_id=project_id, name=name, kind=kind, sort_order=100 + index)
            for index, (kind, name) in enumerate(KINDS.items())
            if kind not in kinds and name.lower() not in names
        )


class Migration(migrations.Migration):
    dependencies = [
        ("requirements", "0003_room_first"),
        ("projects", "0001_initial"),
    ]

    operations = [migrations.RunPython(set_kinds, migrations.RunPython.noop)]

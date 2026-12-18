# Phase 4B D-32: explicit soft-retention marker for ImportJob (no hard delete).

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("imports", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="importjob",
            name="redacted_at",
            field=models.DateTimeField(blank=True, db_index=True, null=True),
        ),
    ]

# Phase 5 (ADR 0046): create the DatabaseCache table on fresh, upgraded and
# Django test databases without a manual createcachetable step. Columns/index
# match Django 5.2 DatabaseCache/cachetable schema. Score: PostgreSQL-only
# target (ADR 0041 decision 4).

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0002_workerheartbeat")]

    operations = [
        migrations.RunSQL(
            sql=[
                "CREATE TABLE IF NOT EXISTS renovation_cache ("
                "cache_key varchar(255) NOT NULL PRIMARY KEY, "
                "value text NOT NULL, "
                "expires timestamp with time zone NOT NULL);",
                "CREATE INDEX IF NOT EXISTS renovation_cache_expires "
                "ON renovation_cache (expires);",
            ],
            reverse_sql=migrations.RunSQL.noop,
        )
    ]

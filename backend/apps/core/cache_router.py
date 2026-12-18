"""Route the DatabaseCache table to its own DB connection (Phase 5, ADR 0046).

Using the default connection would roll cache/throttle writes back with a
failing business transaction (for example an invalid invitation accept). The
cache alias points at the same PostgreSQL database as the default alias, but
with its own connection/transaction, mirroring an external cache store.
"""

from __future__ import annotations

from typing import Any

CACHE_DB_ALIAS = "cache"


def _is_cache_model(model: Any) -> bool:
    meta = getattr(model, "_meta", None)
    return bool(meta is not None and getattr(meta, "app_label", "") == "django_cache")


class CacheRouter:
    def db_for_read(self, model: Any, **hints: Any) -> str | None:
        if _is_cache_model(model):
            return CACHE_DB_ALIAS
        return None

    def db_for_write(self, model: Any, **hints: Any) -> str | None:
        if _is_cache_model(model):
            return CACHE_DB_ALIAS
        return None

    def allow_migrate(
        self,
        db: str,
        app_label: str,
        model_name: str | None = None,
        **hints: Any,
    ) -> bool | None:
        # Never run schema operations on the mirror alias; allow them on the
        # default DB so ``manage.py createcachetable`` can repair a missing
        # cache table (the migration in apps.core creates it on fresh DBs).
        if db == CACHE_DB_ALIAS:
            return False
        return None

    def allow_relation(self, obj1: Any, obj2: Any, **hints: Any) -> bool | None:
        return None

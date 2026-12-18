"""Atomic DatabaseCache backend (Phase 5, ADR 0046/0047, S42).

PostgreSQL is the only supported database (ADR 0041 decision 4). Django 5.2's
``DatabaseCache`` does not override ``BaseCache.incr()``: increments are a
non-atomic get+set and lose updates under concurrency (the P5 spike observed
25/200 increments). This backend serializes cache row mutations with
``SELECT ... FOR UPDATE`` and preserves the existing expiry on increment.
``ttl()`` exposes the remaining window for ``Retry-After`` handling.

``add()``/``incr()`` also preserve Django's max-entry/expired-row culling
semantics (``MAX_ENTRIES``/``CULL_FREQUENCY``/``_cull``) so bypassing
``_base_set`` cannot grow ``renovation_cache`` without bound (Phase 5 review).
"""

from __future__ import annotations

import base64
import pickle
from datetime import UTC, datetime
from typing import Any

from django.core.cache.backends.base import DEFAULT_TIMEOUT
from django.core.cache.backends.db import DatabaseCache
from django.db import DatabaseError, connections, router, transaction
from django.db.backends.base.base import BaseDatabaseWrapper
from django.utils import timezone as django_timezone


class AtomicDatabaseCache(DatabaseCache):
    """``DatabaseCache`` with atomic add/incr on PostgreSQL."""

    def _table_name(self, connection: BaseDatabaseWrapper) -> str:
        return connection.ops.quote_name(str(self._table))  # type: ignore[attr-defined]

    def _encode(self, value: Any) -> str:
        payload = pickle.dumps(value, self.pickle_protocol)
        return base64.b64encode(payload).decode("latin1")

    def _decode(self, connection: BaseDatabaseWrapper, raw: Any) -> Any:
        text = connection.ops.process_clob(str(raw))
        return pickle.loads(base64.b64decode(text.encode()))

    def _expires_at(self, timeout: float | int | None) -> datetime:
        if timeout is None:
            return datetime.max.replace(tzinfo=UTC).replace(microsecond=0)
        return datetime.fromtimestamp(timeout, tz=UTC).replace(microsecond=0)

    _CULL_LOCK_ID = 762431987

    def _cull_if_needed(
        self,
        db: str,
        connection: BaseDatabaseWrapper,
        cursor: Any,
        now: datetime,
    ) -> None:
        table = self._table_name(connection)
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        num = int(cursor.fetchone()[0])
        if num <= self._max_entries:
            return
        if connection.vendor == "postgresql":
            # Serialize concurrent culling passes without blocking plain
            # reads/writes; re-count after taking the transaction lock.
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [self._CULL_LOCK_ID])
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            num = int(cursor.fetchone()[0])
            if num <= self._max_entries:
                return
        if self._cull_frequency == 0:
            cursor.execute(f"DELETE FROM {table}")
            return
        self._cull(db, cursor, now, num)  # type: ignore[attr-defined]

    def add(
        self, key: str, value: Any, timeout: Any = DEFAULT_TIMEOUT, version: int | None = None
    ) -> bool:
        validated = self.make_and_validate_key(key, version=version)
        backend_timeout = self.get_backend_timeout(timeout)
        expires = self._expires_at(backend_timeout)
        encoded = self._encode(value)
        db = router.db_for_write(self.cache_model_class)
        connection = connections[db]
        table = self._table_name(connection)
        now = django_timezone.now()
        with transaction.atomic(using=db):
            with connection.cursor() as cursor:
                cursor.execute(
                    f"UPDATE {table} SET value = %s, expires = %s "
                    f"WHERE cache_key = %s AND expires <= %s RETURNING cache_key",
                    [encoded, expires, validated, now],
                )
                if cursor.fetchone() is not None:
                    self._cull_if_needed(db, connection, cursor, now)
                    return True
                cursor.execute(
                    f"SELECT 1 FROM {table} WHERE cache_key = %s FOR UPDATE",
                    [validated],
                )
                if cursor.fetchone() is not None:
                    return False
                try:
                    with transaction.atomic(using=db):
                        cursor.execute(
                            f"INSERT INTO {table} (cache_key, value, expires) VALUES (%s, %s, %s)",
                            [validated, encoded, expires],
                        )
                except DatabaseError:
                    # Another writer inserted the same key concurrently.
                    return False
                self._cull_if_needed(db, connection, cursor, now)
                return True

    def incr(self, key: str, delta: int = 1, version: int | None = None) -> int:
        validated = self.make_and_validate_key(key, version=version)
        db = router.db_for_write(self.cache_model_class)
        connection = connections[db]
        table = self._table_name(connection)
        now = django_timezone.now()
        with transaction.atomic(using=db):
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT value, expires FROM {table} WHERE cache_key = %s FOR UPDATE",
                    [validated],
                )
                row = cursor.fetchone()
                if row is None:
                    raise ValueError(f"Key '{key}' not found")
                raw_value, expires = row
                if expires <= now:
                    raise ValueError(f"Key '{key}' not found")
                value = self._decode(connection, raw_value)
                if isinstance(value, bool) or not isinstance(value, int):
                    raise ValueError(f"Key '{key}' does not hold an integer")
                new_value = value + delta
                cursor.execute(
                    f"UPDATE {table} SET value = %s WHERE cache_key = %s",
                    [self._encode(new_value), validated],
                )
                self._cull_if_needed(db, connection, cursor, now)
                return new_value

    def ttl(self, key: str, version: int | None = None) -> int | None:
        validated = self.make_and_validate_key(key, version=version)
        db = router.db_for_read(self.cache_model_class)
        connection = connections[db]
        table = self._table_name(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT CEIL(EXTRACT(EPOCH FROM (expires - NOW())))::int "
                f"FROM {table} WHERE cache_key = %s AND expires > NOW()",
                [validated],
            )
            row = cursor.fetchone()
        if row is None or row[0] is None:
            return None
        remaining = int(row[0])
        return remaining if remaining > 0 else None

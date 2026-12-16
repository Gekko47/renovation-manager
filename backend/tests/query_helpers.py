"""Shared helpers for 1,000-row list-endpoint query-count tests (plan 13/15).

Every list endpoint test seeds ``QUERY_ROW_COUNT`` (1,000) rows with
``bulk_create`` and asserts the HTTP list request stays under an explicit,
constant query bound. The default page size is 50, so the bounds used by the
tests are deliberately far below the number of rows on a page: any per-row
query (an N+1 regression) blows past the bound while seeding 1,000 rows proves
the endpoint does not scale its query count with collection size.
"""

from collections.abc import Callable
from typing import Any

from django.db import connection
from django.db.models import Model
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

QUERY_ROW_COUNT = 1000
DEFAULT_PAGE_SIZE = 50


def seed_rows(
    model: type[Model],
    count: int = QUERY_ROW_COUNT,
    factory: Callable[[int], dict[str, Any]] | None = None,
    **defaults: Any,
) -> list[Any]:
    """Bulk-create ``count`` rows with deterministic timestamps.

    ``factory(index)`` supplies per-row values; ``defaults`` are merged in for
    every row. ``created_at`` / ``updated_at`` are filled explicitly because
    ``auto_now*`` fields are not populated during ``bulk_create``. Django
    computes backend-safe insert batching (SQLite variable limits included).
    """
    now = timezone.now()
    field_names = {field.name for field in model._meta.get_fields()}
    make = factory or (lambda _index: {})
    objects = []
    for index in range(count):
        data = {**defaults, **make(index)}
        if "created_at" in field_names:
            data.setdefault("created_at", now)
        if "updated_at" in field_names:
            data.setdefault("updated_at", now)
        objects.append(model(**data))
    return model.objects.bulk_create(objects)


def assert_bounded_queries(
    ctx: CaptureQueriesContext,
    *,
    max_queries: int,
    label: str,
) -> int:
    """Assert the captured query count is at or below ``max_queries``."""
    captured = len(ctx.captured_queries)
    assert captured <= max_queries, (
        f"{label}: expected <= {max_queries} queries, captured {captured} "
        "(N+1 regression?)\n" + "\n".join(q["sql"][:240] for q in ctx.captured_queries)
    )
    return captured


def assert_paginated_list_bounded(
    client: Any,
    url: str,
    *,
    expected_count: int,
    max_queries: int,
    label: str,
    expected_page_size: int = DEFAULT_PAGE_SIZE,
) -> Any:
    """GET a paginated list endpoint and assert envelope, page size and bound."""
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(url)
    assert resp.status_code == 200, f"{label}: HTTP {resp.status_code}: {resp.content[:500]!r}"
    body = resp.json()
    assert isinstance(body, dict), f"{label}: expected pagination envelope, got {type(body)}"
    assert {"count", "next", "previous", "results"} <= set(body), (
        f"{label}: missing pagination envelope keys in {sorted(body)}"
    )
    assert body["count"] == expected_count, f"{label}: count {body['count']} != {expected_count}"
    expected_rows = min(expected_page_size, expected_count)
    assert len(body["results"]) == expected_rows, (
        f"{label}: expected {expected_rows} rows on page, got {len(body['results'])}"
    )
    assert_bounded_queries(ctx, max_queries=max_queries, label=label)
    return body


def assert_unpaginated_list_bounded(
    client: Any,
    url: str,
    *,
    expected_length: int,
    max_queries: int,
    label: str,
) -> Any:
    """GET a non-paginated list endpoint and assert length and query bound."""
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(url)
    assert resp.status_code == 200, f"{label}: HTTP {resp.status_code}: {resp.content[:500]!r}"
    body = resp.json()
    assert isinstance(body, list), f"{label}: expected list, got {type(body)}"
    assert len(body) == expected_length, f"{label}: length {len(body)} != {expected_length}"
    assert_bounded_queries(ctx, max_queries=max_queries, label=label)
    return body


def assert_get_bounded(
    client: Any,
    url: str,
    *,
    max_queries: int,
    label: str,
    expected_status: int = 200,
) -> Any:
    """GET a single-object/CSV endpoint and assert status and query bound."""
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(url)
    assert resp.status_code == expected_status, (
        f"{label}: HTTP {resp.status_code}: {resp.content[:500]!r}"
    )
    assert_bounded_queries(ctx, max_queries=max_queries, label=label)
    return resp

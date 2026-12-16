# Extending

> Phase 0 skeleton: plan section 3.6 verbatim. The project-owned-resource pattern below is the implemented Phase 2 pattern (`projects` app).

## 3.6 Extension guide (build `docs/EXTENDING.md` from this)

| To add… | Do this |
|---|---|
| A new project-owned resource | Create an app at the right layer; model inherits `ProjectOwnedModel`; write `services.py`, `selectors.visible_to`, serializer using project-scoped fields, view inheriting `ProjectScopedViewSet` with a capability map; register external visibility (section 5.2); add the permission-matrix entry; add audit events; regenerate OpenAPI; add a `features/<name>` folder. |
| A field | Model + migration, serializer, tests, regenerate OpenAPI and types, UI form and display. If the field is money or internal-only, add it to the sets in `projects/visibility.py`; a test fails otherwise. |
| A status or transition | Edit the single transition table in the app's `workflow.py`. The table-driven transition test and the UI label map are the only other places to touch. |
| A role or capability | Edit `projects/capabilities.py` only. The permission-matrix test fails until every endpoint's expectations are updated. |
| An export format | Implement the `Exporter` protocol in `exports/` and register it. Reuse `csv_safe()` for any CSV. |
| A storage backend | Add an entry to Django `STORAGES` and select it by environment variable. Application code only uses the storage API. |
| An external integration | Add a provider interface and a disabled-by-default feature flag (`FEATURE_<NAME>`). Run it only in a worker, through the SSRF-safe HTTP client (Phase 14). |
| A feature flag | Add `FEATURE_<NAME>` to `config/env.py`; expose the enabled set to the UI in `GET /api/v1/auth/me/`. |
| A Django or Next.js major upgrade | Upgrade on a branch, run `make ci`, fix, record an ADR. Layering and generated types make breakages visible. |

## Implemented pattern: a new project-owned resource (Phase 2)

The `projects` app is the reference implementation. To add a project-owned resource:

1. **Model:** inherit `ProjectOwnedModel` from `backend/apps/projects/models.py` (direct `project` FK; ADR 0015 F6 — it cannot live in `core`). Add constraints/indexes in `Meta`; migration via `makemigrations`.
2. **Service:** one function per operation in `services.py`, all writes inside `transaction.atomic()`, calling `audit.record()` in the same transaction; verify same-project parents in the service.
3. **Selector:** read querysets in `selectors.py`, including `visible_to(member)` scoping by the caller's active membership.
4. **View:** inherit `ProjectScopedViewSet` (`projects/scoping.py`), declare `capability_map` for every action (missing = system-check error), capabilities only in `projects/capabilities.py`. Views only call services/selectors.
5. **Serializers:** explicit fields (never `__all__`); project-owned FKs use `ProjectScopedPrimaryKeyRelatedField`; classify every new field in `projects/visibility.py` (`INTERNAL_ONLY_FIELDS` / `PRICE_FIELDS`) in the same change — the guard test fails otherwise.
6. **Tests:** extend `backend/tests/security/test_permission_matrix.py` (every route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired) plus service success/validation/permission tests and a cross-project rejection test.
7. **Contract:** run `make schema` and commit `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`.
8. **Frontend:** add a `features/<name>/` folder (`api.ts`, `hooks.ts`, `schemas.ts`, `components/`, `index.ts` public surface) and thin `app/` routes; gate UI on `my_membership.capabilities` (backend remains the authority).

## Guarded lazy app-registry lookup (ADR 0019, Phase 6)

When a lower-layer app needs a count/probe over a higher-layer model (e.g.
`requirements` computing `option_counts` over `products.ProductOption`, or
the project currency-lock probe over `products.OfferPrice`), never import
the higher app. Resolve the model lazily instead:

```python
try:
    model = apps.get_model("products", "ProductOption")
except LookupError:
    model = None  # higher app not installed: degrade to zero counts
```

Rules: the lookup stays inside the selector/service that needs it; absence
degrades gracefully (zero counts, unlocked) and never raises; the higher
app registers nothing — the probe is purely read-only. This keeps the
import-linter contract intact without hooks or upward imports.

## Strict sub-layer insertion (ADR 0018, Phase 5; updated Phase 14)

`backend/.importlinter` now has **two contracts**: `phase14-layers`, a linear
chain (`dashboard > exports > budgets > purchasing > decisions > comments >
visits > products > requirements > suppliers > imports > media > projects >
audit > accounts > core`; `suppliers` and `imports` are strict sub-layers), and
`phase14-imports-independence`, a `forbidden` contract ensuring same-layer
`requirements` and `suppliers` never import `imports`. A new app that must sit
between two existing layers is inserted as a **strict sub-layer** rather than
sharing a layer number: `suppliers` sits between `requirements` and `media`,
and Phase 14 placed `imports` between `suppliers` and `media`. Rules for
future insertions:

- Pick the sub-layer position from the real import needs (who must import
  whom), not from the plan's nominal layer numbers.
- The new app may import everything below it and nothing above it; same-layer
  apps still never import each other. When a same-layer non-import direction
  must be pinned explicitly, add a `forbidden` contract as
  `phase14-imports-independence` does.
- Update `backend/.importlinter` in the same change and keep `make layers`
  green (2 contracts kept, 0 broken).

---

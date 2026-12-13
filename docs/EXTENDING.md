# Extending

> Phase 0 skeleton: plan section 3.6 verbatim.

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

---

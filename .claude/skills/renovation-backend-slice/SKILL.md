---
name: renovation-backend-slice
description: Build one Django vertical slice in Renovation Manager (Phases 2-13) — layered app, models/migrations, services in transaction.atomic, selectors.visible_to, project-scoped serializers, capability-mapped views, workflow tables, audit events. Use for any new backend app/resource or endpoint.
---

# Backend slice (Django/DRF)

Plan: §3.3 layering, §4 domain model, §6 API conventions. Existing pattern to copy:
`backend/apps/accounts/` (services/views/serializers/tasks) and `backend/apps/core/`.

## Layering first

Apps are layered 0–11 (`core` 0 … `dashboard` 11). Higher may import lower; never reverse;
same-layer apps never import each other. Add the new app to `backend/.importlinter` at its
layer in the same change and run `make layers`. Full table: [references/layering-checklist.md](references/layering-checklist.md).

## Slice order

1. **Models/migrations** — inherit `UUIDModel`/`TimestampedModel`; project-owned models get a
   direct `project` FK (`ProjectOwnedModel`, lands Phase 2 per ADR 0002) even if reachable via a
   parent. DB constraints (unique/partial-unique/CHECK) as written in §4.2 — constraints are
   requirements, not decoration. Enums are `TextChoices` in the owning app.
2. **Services** (`services.py`) — all writes/business rules, one function per operation,
   multi-record writes in `transaction.atomic()`, `audit.record(...)` in the same transaction
   (§4.5). Verify every referenced parent shares `project_id`. No signals for business logic.
3. **Selectors** (`selectors.py`) — read queries incl. `visible_to(member)`; internal members
   get the full project queryset, external members the §5.2 subset. Watch query counts (no N+1).
4. **Serializers** — explicit `fields=[...]` (never `__all__`); project-owned FKs use
   `ProjectScopedPrimaryKeyRelatedField`; `project`/`created_by`/service-controlled `status`
   read-only. Classify every new field in `projects/visibility.py` (see access-control skill).
5. **Views/urls** — `ProjectScopedViewSet` under `/api/v1/projects/{pid}/…`, declared
   `capability_map` for every action (missing entry = system-check error). Views call only
   services/selectors. State changes are `POST …/{id}/<verb>/`; no `PUT`; `DELETE` only
   where §6 allows. Archive/restore are actions, not deletes.
6. **Workflow** — if the resource has states, one transition table in `workflow.py` (§4.3);
   manual transitions reject system-only targets with 409 `invalid_transition`.
7. **Tests with the change** — service success/validation/permission, API anonymous/
   non-member/each-role, cross-project FK rejection (S03), table-driven workflow pairs,
   query-count on lists. Name security tests `test_sNN_…`.
8. **Schema + docs** — `make schema`, commit `openapi.yaml` + `schema.d.ts`; update
   `docs/DATA_MODEL.md`/`ARCHITECTURE.md`/`EXTENDING.md` where relevant.

## Non-negotiables

- Money: `Decimal` only, decimals as strings in the API (see domain-transactions skill).
- Archive, never hard-delete business records; append-only histories are never edited.
- Task queue tasks (Procrastinate on PostgreSQL since Phase 5, ADR 0046) take ids only,
  reload + re-check state/permissions, are re-runnable, and use bounded retries.
- Register cross-layer hooks only via the designed registries: `projects/hooks.py`
  (project-created), `media/targets.py` (asset targets, from `AppConfig.ready()`),
  requirement archive guards (`register_archive_guard`, Phase 3+).
- Run `make ci` before finishing; `make layers` + `makemigrations --check` must be clean.

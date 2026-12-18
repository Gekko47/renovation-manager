# Backend layering and services (always on, §3.3)
Consolidation override (ADR 0041): source of truth during consolidation is
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` with ADR 0041 (the legacy
`docs/IMPLEMENTATION_PLAN.md` is retained with a supersession marker). This
layering remains in force unchanged. PostgreSQL-only target; local tests use
`make test-db-up` (SQLite fallback superseded). Phase 5 GO (ADR 0046) replaced
Celery/Redis/beat with Procrastinate on PostgreSQL and `AtomicDatabaseCache`;
ClamAV statements describe the optional external scanner baseline and change
only in the phases/ADRs that replace them (Phase 1/5 spikes and gates per
ADR 0041).
Apps in backend/apps/ layered 0-11: 0 core, 1 accounts, 2 audit, 3 projects,
4 media, 5 requirements/suppliers/imports, 6 products,
7 decisions/comments/visits, 8 purchasing, 9 budgets, 10 exports, 11 dashboard.
Higher may import lower; never reverse; same-layer apps never import each
other. Enforced by make layers (import-linter); add new app to
backend/.importlinter at its layer in same change.
Inside an app: models.py data+constraints only; services.py ALL writes/business
rules, one function per operation, multi-record writes in transaction.atomic(),
audit.record() in same transaction (§4.5); selectors.py reads incl
visible_to(member); views only call services/selectors. No signals for business
logic. Cross-app FKs only downward; media via AssetLink target_type+target_id
registry. State machines: one table in workflow.py, table-driven tests over
every ordered pair, system-only targets rejected manually (409). Task queue
tasks (Procrastinate on PostgreSQL since Phase 5 GO, ADR 0046): ids only,
reload+recheck, re-runnable, bounded retries; eager in unit tests, real
PostgreSQL queue/ClamAV only integration-marked. ProjectOwnedModel/
ArchivableModel land Phase 2 (ADR 0002); every project-owned model gets direct
project FK + cross-project rejection test.

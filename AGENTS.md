# Agent rules for Renovation Manager

Remaining work: `docs/plans/completion-plan.md` (phases R0–R8, decisions in ADR 0064, accepted 2026-12-26). It sets scope and order; one branch and PR per phase.
Architecture and security rules: `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR 0041, as amended by later ADRs. `docs/IMPLEMENTATION_PLAN.md` and the other files in `docs/plans/` are reference only.
Resume point: `docs/PROGRESS.md`. Project skills are in `.claude/skills/`.

## Consolidation amendments (ADR 0041)
- Target is PostgreSQL only. The SQLite local test fallback in ADR 0005 is superseded for consolidation; start the local test database with `make test-db-up`.
- Exactly one published web/app port is approved (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}`, loopback default; web/app service only). db, redis, backend, worker, beat and importer stay unpublished; the trusted-proxy model lands before exposure; local-only data/DB storage and the documented bind-mount ownership apply.
- Automatic backup-retention deletion is approved only for the in-container verified-bundle path with the ADR 0041 decision 2 safety controls. Host `scripts/backup.sh` stays non-destructive and excludes the secret key; never delete or rewrite backups otherwise.
- Next published revision is `v1.0.0-rc3`. The owner approved moving `v1.0.0-rc2` once, because its first release run failed (ADR 0065); published tags are otherwise never moved. Legacy `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched; baseline tag `pre-consolidation`; no history/tag rewrite.
- Security register canonical table is `## 11.2 Security test register` in the consolidation plan, mirrored in `docs/SECURITY.md`; the register is **S01–S49** (S46–S49 were added in R7, ADR 0068; S37/S38/S42 are registered because the Phase 5/6 spikes recorded GO; S41 was added in Phase 8). Any change to the register requires named tests, both register rows, `scripts/check_register.py` and self-tests in the same commit. S12/S20/S22/S23 wording/tests changed only in their behaviour-change phases.
- Image-only uploads/PDF removal/optional ClamAV, backup retention/secret-key inclusion, single-port/S22, PostgreSQL-only and spike go/no-go gates take effect per phase as recorded in ADR 0041 and the consolidation plan.

## Every task
1. Read the phase section and `docs/PROGRESS.md`. Check existing code and tests first.
2. Smallest coherent change. Follow the layering in plan 3.3 (`make layers`).
3. Writes go in `services.py` inside `transaction.atomic()`; views only call services and selectors.
4. Every endpoint: authenticated, project-scoped, capability declared, external redaction considered.
5. Tests with the change. Run `make ci` before finishing a task.
6. Regenerate `backend/openapi.yaml` and frontend types (`make schema`).
7. Ambiguity: choose the simplest secure option, write an ADR in `docs/decisions/` (next free number **0071**; check the folder first), continue.

## Never
- Disable CSRF, auth, throttling or permission checks; wildcard CORS or hosts.
- Commit secrets, real data or real hostnames; add telemetry; call third-party services.
- Publish db, redis or backend/internal service ports; the single approved web/app port (loopback default, ADR 0041 decision 3) is the only exception; never use host network, privileged mode or the Docker socket.
- Use floats for money; return money as anything but decimal strings.
- Hard-delete business records; edit audit rows, price history or issued revisions; delete or rewrite backups except the approved in-container automatic retention path (ADR 0041 decision 2; host `scripts/backup.sh` stays non-destructive).
- Add features that are not in the completion plan (note them in `docs/IDEAS.md`).

## Done means
PostgreSQL-backed `make ci` green (local PostgreSQL via `make test-db-up`), phase tests present, the applicable self-review checklist complete, `docs/PROGRESS.md` and `CHANGELOG.md` updated, Conventional Commits, one PR per phase. The owner pushes release tags.

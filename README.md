# Renovation Manager

Secure, self-hosted web app for managing the decisions and purchasing of a whole-home
renovation: projects, rooms and requirements, suppliers and visits, product options with
offers and dated prices, decisions, purchase orders and deliveries, budgets, private
photos/documents and immutable schedule revisions.

**Release status: v1.0.0-rc1 / Phase 15 (hardening and release readiness).**
Phases 0–14 are implemented and tagged locally; the Phase 15 hardening work is in the
release-candidate tree. See [`docs/PROGRESS.md`](docs/PROGRESS.md) for the final report,
verification evidence, limitations, blockers and operator actions, and
[`CHANGELOG.md`](CHANGELOG.md) for the change history.

## Features

- **Self-hosted accounts:** no open registration; operator-created users, optional TOTP
  MFA with recovery codes, session expiry/revocation, cache-backed throttling, password
  reset and operator recovery commands.
- **Projects and members:** owner/editor/builder/viewer roles, capability-checked
  endpoints, invitations with expiring single-use hashed tokens, revoke/expiry effective on
  the next request, append-only audit log, and a builder portal restricted to shared content.
- **Rooms, categories, requirements and dashboard:** project-scoped CRUD with archive/restore,
  requirement status workflow with history, filters/search/ordering/pagination and a
  read-only dashboard.
- **Suppliers, branches and visits:** supplier directory, branches and visit records with
  linked requirements/options, follow-up actions and internal notes.
- **Product options, offers and prices:** variants, specifications, dimensions, GTIN/barcode
  checks, multiple offers per option, append-only dated price history, preferred offer,
  side-by-side comparison, shortlist/reject/restore and draft mobile capture.
- **Decisions and comments:** propose, approve, decline, revoke and supersede with
  transactional concurrency protection, a unified requirement timeline and internal/shared
  comments.
- **Purchasing and budgets:** purchase orders from approved selections with frozen product
  snapshots and idempotency keys, deliveries and partial receipts, and a server-side budget
  summary separating planned, estimated, approved, committed and actual figures.
- **Media and documents:** private JPEG/PNG/WebP/PDF uploads with signature checks,
  quarantine, scanner integration (ClamAV in production; EICAR stub for development/tests),
  Pillow re-encoding that strips EXIF/GPS, thumbnails, authorised serving and purge tasks.
- **Schedule revisions and exports:** immutable, numbered revisions with snapshot checksums,
  PDF/CSV downloads generated from the snapshot only, formula-safe CSV exports and live
  budget/requirements/comparison reports.
- **Optional URL import (off by default):** SSRF-safe, suggestions-only product import with
  its own queue/worker profile; never overwrites saved fields automatically.
- **Operations:** health endpoints, structured JSON logs with redaction, backup/restore
  scripts with checksum manifests and row-count verification, storage/media audit checks,
  operator commands and hardened production Compose.

## Quick start

Prerequisites: Docker Engine with Compose v2, Python 3.13 with `uv`, Node.js 24 LTS with
`npm`, GNU `make`, and a Bash-capable shell for the helper scripts. Run
`./scripts/preflight.sh` (or `make preflight`) to check the local toolchain. For a fully
clean-checkout validation, see [`docs/TESTING.md`](docs/TESTING.md); the committed
`scripts/fresh_clone_test.sh` clones committed HEAD and runs `make setup` → dev stack →
`seed_demo` → `make e2e-deps` → `make e2e` (observed PASS exit 0 on 2026-12-16 from commit
`ae7e862`, 20 e2e tests in 2.2m; see [`docs/TESTING.md`](docs/TESTING.md) and
[`scripts/fresh_clone_test.sh --help`](scripts/fresh_clone_test.sh)).

```sh
make setup     # check tools, copy .env.example to .env if absent, frozen uv sync + npm ci
make up        # dev stack (Docker): http://localhost:3000/ (localhost-only published ports)
```

The dev stack runs the frontend, backend, database, Redis, Celery worker, beat and
Mailpit on loopback-only ports. In a second terminal, load the fictional demo data
(`seed_demo` refuses production and creates only obviously fictional `example.invalid`
data):

```sh
# Preferred against the running Compose dev stack:
docker compose -f compose.yaml -f compose.dev.yaml exec backend python manage.py seed_demo

# Host-side alternative when the dev-stack environment (APP_ENV, DATABASE_URL,
# MEDIA_ROOT, DJANGO_SETTINGS_MODULE) is exported in your shell:
make seed-demo
```

`make e2e` starts its own isolated Compose test/e2e stack, runs Playwright and the axe
sweep, and tears the stack down. Stop the dev stack first so localhost:3000 is free:

```sh
make down
make e2e
```

Other useful targets:

```sh
make ci                  # full local gate: lint, types, layers, backend/frontend coverage,
                         # schema-check, compose-check, check-register, check-production,
                         # migrations-check, security
make test-backend        # backend tests with coverage gates
make test-frontend       # frontend tests with coverage gate
make schema              # regenerate backend/openapi.yaml + frontend/src/lib/api/schema.d.ts
make check-register      # verify all security register ids S01–S26 have named tests
make check-production    # production-tagged checks + `manage.py check --deploy`
make security-tools      # provision pinned gitleaks/trivy/semgrep binaries
make security            # scanners, SBOMs and allowlist gate (CI=true never skips)
make backup              # timestamped DB + manifest + row counts (non-destructive)
make restore-test        # scratch-database restore verification (S24)
make logs                # follow dev-stack logs
```

`make backup` and `make restore-test` use the host `backend/.venv` created by `make setup`
(local mode). For a Compose deployment, use `scripts/backup.sh`/`scripts/restore_test.sh`
with `DB_MODE=compose` so database and `manage.py` commands run in containers with the
service environment; see [`docs/BACKUP_AND_RECOVERY.md`](docs/BACKUP_AND_RECOVERY.md).
`scripts/fresh_clone_test.sh --help` lists the clean-clone verification options.

Without Docker, backend tests can run against the documented local SQLite fallback
(ADR 0005) and frontend tests use Node on `PATH`; see [`docs/TESTING.md`](docs/TESTING.md)
and [`docs/BLOCKERS.md`](docs/BLOCKERS.md).

## Layout

- `backend/` — Django 5.2 + DRF, apps in `backend/apps/` layered 0–11 and enforced by
  import-linter (`backend/.importlinter`); OpenAPI schema in `backend/openapi.yaml`.
- `frontend/` — Next.js 16 + TypeScript strict + Tailwind v4 + shadcn/ui (minimal),
  features in `frontend/src/features/`, generated API types in
  `frontend/src/lib/api/schema.d.ts`.
- `compose.yaml` — production-shaped base (no published ports, hardened, private
  network); `compose.dev.yaml`, `compose.test.yaml`, `compose.e2e.yaml` overrides.
- `deploy/examples/` — operator-only Traefik, media bind-mount and production env examples
  (placeholders only).
- `scripts/` — preflight/e2e, backup/restore helpers, security scanner wrapper/reporting
  and the security register checker.
- `docs/` — implementation plan, operator documentation, architecture/data model/API,
  security, testing, ADRs, progress and allowlist.
- `Makefile` — local and CI entry points.

## Documentation

- [Deployment guide](docs/DEPLOYMENT.md)
- [Backup and recovery](docs/BACKUP_AND_RECOVERY.md)
- [Operations runbooks](docs/OPERATIONS.md)
- [Operator handover](docs/HANDOVER.md) — human-only steps that are not automated
- [Security](docs/SECURITY.md) and [scan allowlist](docs/security-allowlist.md)
- [Testing](docs/TESTING.md)
- [Architecture](docs/ARCHITECTURE.md), [data model](docs/DATA_MODEL.md) and
  [API conventions](docs/API.md)
- [Extending the codebase](docs/EXTENDING.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md), [decisions (ADRs)](docs/decisions/)
  and [changelog](CHANGELOG.md)
- [Progress and final report](docs/PROGRESS.md)

## Configuration and security notes

All configuration comes from environment variables (see `.env.example` for development
placeholders and `deploy/examples/env.production.example` for production placeholders).
Never commit `.env`, real secrets, real hostnames or real personal data. Production
processes fail closed at startup unless the production checks pass: debug off, strong
non-placeholder secret, explicit non-wildcard hosts, HTTPS public URL, database/Redis URLs,
secure cookie/CSRF settings, the media marker, and the real ClamAV scanner setting.

This application is designed to be deployed by the operator behind their own reverse
proxy with no application ports published by default. Hosts, DNS, TLS, secrets, firewall
egress isolation, backups/offsite copies, monitoring, real ClamAV verification and an
independent penetration test before public exposure are operator responsibilities — see
[`docs/HANDOVER.md`](docs/HANDOVER.md).

Limitations and release-candidate notes (details in [`docs/SECURITY.md`](docs/SECURITY.md),
[`docs/BLOCKERS.md`](docs/BLOCKERS.md) and [`docs/PROGRESS.md`](docs/PROGRESS.md)):

- The pinned `clamav/clamav:1.4.7` image was verified live locally (official
  `clamdcheck.sh` healthcheck and EICAR scan passed); local/e2e default stacks still use
  `eicar_stub`. The GitHub CI `integration` job (which sets `REQUIRE_CLAMAV=1` so an
  unavailable scanner fails rather than skips) has not been observed for this tree, and the
  operator must verify the real scanner in production before relying on it.
- Local backend verification uses the SQLite fallback and skips PostgreSQL row-lock tests
  honestly; local real PostgreSQL S24 backup/restore verification was observed in the
  final-review fix pass, while the CI `backup-restore` job remains unobserved. Latest local
  `make ci`: backend **1880 passed / 8 skipped**, **94.34 % overall / 99 % required-path**
  coverage, frontend **187 passed / 76.9 % lines**, register **26/26 (236 occurrences)**.
- Residual Debian 12 base-image advisories (no fixed bookworm package yet) are narrowly
  allowlisted with an expiry of 2027-01-15 in
  [`docs/security-allowlist.md`](docs/security-allowlist.md); allowlist rows must rank at
  least as severe as the finding they match, and rebuild/review when Debian publishes fixes.
- Optional URL import (`FEATURE_URL_IMPORT`) is off by default and requires an operator
  egress-isolation review before enablement.
- This release candidate has recorded local verification (including full `make e2e` 20
  passed and scripted fresh-clone verification from commit `ae7e862`, 20 passed in 2.2m)
  and local lightweight tags `phase-15`/`v1.0.0-rc1`; nothing was pushed. GitHub CI for the
  Phase 15 commit, real `DB_MODE=compose` backup/restore integration and production ClamAV
  verification must be observed by the operator before claiming CI-verified release status.

# Renovation Manager — Implementation Plan (Agent Edition)

> **Consolidation supersession marker (ADR 0041 decision 6, 2026-12-17).** For consolidation work, [`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`](CONSOLIDATION_IMPLEMENTATION_PLAN.md) supersedes this plan (with ADR 0041: [`docs/decisions/0041-consolidation-owner-decisions.md`](decisions/0041-consolidation-owner-decisions.md)); where scope or fixed decisions conflict, the consolidation plan and ADR 0041 win. This historical text is retained unchanged for traceability. The canonical `## 11.2 Security test register` now lives in the consolidation plan and is mirrored in [`docs/SECURITY.md`](SECURITY.md); this plan's §11.2 table is retained unchanged as history.

**Document version:** 2.0
**Purpose:** The single source of truth for an autonomous coding agent to build version 1 of Renovation Manager, from an empty repository to a release candidate, without human intervention.
**How to read it:** Section 0 first. Then sections 1–14 are reference material that phases link to. Section 15 holds the phases. Section 16 is the definition of done.

---

# 0. Execution protocol (read first)

## 0.1 Autonomy contract

- Build v1 end to end, phase by phase (section 15). **Do not pause for human review between phases.** Each phase has an automated gate; passing the gate is the only approval needed.
- Everything needed to build v1 is in this document. Where it is silent, apply the rules in 0.4.
- **Deployment is out of scope for the agent.** Hosting, DNS, Traefik, NAS mounting, firewall rules, production secrets, backup scheduling and real data are performed by a human operator. The agent produces the configuration, scripts and documentation that make this possible, and lists the operator steps in `docs/HANDOVER.md`.
- Stop only when section 16 is satisfied, or when a hard blocker (0.4 rule 3) leaves no independent work.

## 0.2 Environment and preflight

Required tools: `git`, Docker Engine with Compose v2, Python 3.13 with `uv`, Node.js 24 LTS with `npm`, GNU `make`.

At the start of Phase 0, run each tool with `--version` and record the results in `docs/PROGRESS.md`. If a tool is missing and can be installed with the system or language package manager, install it.

If Docker is unavailable:
- Run backend and frontend tests against locally installed PostgreSQL 17 and Redis (set `DATABASE_URL` and `REDIS_URL`).
- Still write all Compose files, Dockerfiles and infrastructure tests. Mark them "written, not executed locally" in `docs/PROGRESS.md`; CI executes them.

## 0.3 The phase loop

For each phase N in section 15, in order:

1. Read the phase section and every section it references.
2. Write the phase task list into `docs/PROGRESS.md`.
3. Implement as a **vertical slice**, in this order: models and migrations → services → serializers and views → permission declarations → backend tests → regenerate OpenAPI and TypeScript types → UI → frontend tests → end-to-end tests → documentation.
4. Run `make ci`. Fix until it passes.
5. Complete the self-review checklist (0.6).
6. Update `docs/PROGRESS.md` and `CHANGELOG.md`. Commit. Tag `phase-N`.
7. Start phase N+1.

A phase is never "done" because the UI looks right. It is done when `make ci` is green, the phase's listed tests exist and pass, and the checklist is complete.

## 0.4 Decision, ambiguity and blocker rules

1. **Ambiguity.** Choose the simplest option that is consistent with this document, in this priority order: security → correctness → simplicity → convenience. Record a short ADR in `docs/decisions/NNNN-title.md` (context, decision, consequence; ten lines is enough). Continue. Do not ask.
2. **Library reality beats this document.** If a library behaves differently from what this document assumes, follow the library's documented behaviour, keep the intent of the requirement, and write an ADR.
3. **Blockers.** If something outside your control prevents progress (package registry unreachable, tool cannot be installed), write it in `docs/BLOCKERS.md` (what, impact, workaround), continue with independent work, and include it in the final report. Do not stop for blockers that have a workaround.
4. **Hard prohibitions** (never, for any reason, including to make a test pass):
   - Disable CSRF, authentication, throttling or permission checks; use wildcard CORS or `ALLOWED_HOSTS = ["*"]`.
   - Commit secrets, real personal data, real hostnames or real credentials.
   - Publish database, Redis or backend ports in `compose.yaml`; use host networking, privileged containers or the Docker socket.
   - Add telemetry, analytics or any outbound call to a third-party service.
   - Delete or rewrite git history, migrations that have been tagged, or backups.
5. **Scope.** Build only what this document specifies. Put new ideas in `docs/IDEAS.md`; do not implement them.
6. **Dependencies.** Add a dependency only when needed. Record the reason in the commit message and keep the list small. Prefer maintained packages with permissive licences.

## 0.5 Git and progress tracking

- One repository, branch `main`, small commits using Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`).
- Tag `phase-N` when the phase gate passes. Tags are rollback points.
- `docs/PROGRESS.md` is the resume point. It holds: tool versions, one row per phase (status, date, notes), known limitations. At the start of any session, read `AGENTS.md` and `docs/PROGRESS.md`, then continue from the first unfinished phase.

## 0.6 Self-review checklist (end of every phase)

- [ ] Every new endpoint requires authentication, is scoped to a project, and declares its capability (section 5.3).
- [ ] Every foreign key accepted by a serializer is project-scoped (section 5.3).
- [ ] Multi-record changes run in one transaction inside a service function.
- [ ] Audited actions write an audit event (section 4.5).
- [ ] No secrets, tokens or personal data in logs, fixtures or error messages.
- [ ] `makemigrations --check` is clean; migrations apply to an empty database and to the previous phase's seeded database.
- [ ] `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts` are regenerated and committed.
- [ ] Tests exist for anonymous, non-member and each role (where the endpoint is role-sensitive).
- [ ] New UI is keyboard-operable, usable at 360 px width, and passes the axe check in end-to-end tests.
- [ ] Documentation updated (`docs/DATA_MODEL.md`, `docs/ARCHITECTURE.md`, `docs/EXTENDING.md` where relevant).

---

# 1. Product summary

Renovation Manager is a secure, self-hosted web application for managing the decisions and purchasing of a whole-home renovation. Primary users: the homeowner (project owner), their partner or helpers (editors), and an invited builder.

## 1.1 What v1 must do

1. Organise work by **project → rooms and categories → requirements** (things the project needs, with quantity and unit).
2. Record **suppliers, branches and visits**, with notes, photographs and follow-up actions.
3. Capture **product options** per requirement (manual entry, phone photo, barcode entry or scan, product URL), with variants, specifications, dimensions and per-supplier **offers with dated prices**.
4. **Compare** options side by side; shortlist, reject (with reason) and restore options without ever deleting them.
5. **Propose and approve** a selection, with full decision history (who, when, why).
6. Attach private **photos and documents** (JPEG, PNG, WebP, PDF) with labels.
7. Track **budgets** (planned, estimated, approved, committed, actual, contingency, variance).
8. Create **purchase orders** from approved selections and record **deliveries**.
9. Issue immutable, numbered **purchasing schedule revisions** as PDF and CSV.
10. Give an invited **builder** (and optional read-only viewers) project-scoped access to only what the owner has shared; revoke or expire access at any time.
11. Optional, off by default: **product URL import** with SSRF protection (Phase 14).

## 1.2 Non-goals for v1

Accounting or bookkeeping; payments; marketplace or public sharing; open web crawling; automatic purchasing; per-supplier integrations; native mobile apps; multi-currency conversion; offline mode; AI image extraction; barcode lookup services; passkeys; per-project custom workflows. See section 17 for how the design leaves room for these.

---

# 2. Fixed decisions (do not revisit)

## 2.1 Technology stack

Use the latest patch release of each stated major version available when you build; pin exact versions in lockfiles (`uv.lock`, `package-lock.json`) and in Dockerfiles. If two stated components are incompatible, choose the nearest compatible versions and write an ADR.

| Area | Choice |
|---|---|
| Backend language | Python 3.13 |
| Backend framework | Django 5.2 LTS (supported until April 2028), Django REST Framework |
| Backend libraries | `drf-spectacular` (OpenAPI), `django-filter`, `django-otp` (TOTP), `argon2-cffi`, `psycopg` 3, `Pillow`, `ReportLab` (PDF), `celery` 5, `redis` client, `gunicorn`, `dj-database-url` |
| Backend quality | `ruff` (lint and format), `mypy` with `django-stubs` and `djangorestframework-stubs`, `import-linter`, `pytest`, `pytest-django`, `pytest-cov`, `factory-boy`, `pip-audit` |
| Python packaging | `uv` with `pyproject.toml` and `uv.lock` |
| Database | PostgreSQL 17 |
| Queue and cache | Redis (current stable major from the official image; Valkey is an acceptable drop-in) |
| Malware scanner | ClamAV (official image, `clamd` over TCP) |
| Frontend runtime | Node.js 24 LTS, Next.js 16 (App Router), React 19, TypeScript (`strict`) |
| Frontend libraries | Tailwind CSS v4, shadcn/ui, TanStack Query, `react-hook-form` + `zod`, `openapi-typescript` + `openapi-fetch`, `qrcode.react` (TOTP QR code) |
| Frontend quality | ESLint, Prettier, Vitest + Testing Library, Playwright + `@axe-core/playwright` |
| Security tooling (CI) | Gitleaks, Semgrep, `pip-audit`, `npm audit`, Trivy (filesystem and image scans, CycloneDX SBOM) |
| Containers | Dockerfiles per service, Docker Compose v2 (no `version:` key) |
| CI | GitHub Actions workflow that only calls `make` targets, so every check also runs locally |

## 2.2 Resolved deployment and configuration decisions

These were open questions in earlier drafts. They are now decided; implement exactly as written. Everything deployment-specific is read from environment variables (Appendix A).

| Topic | Decision |
|---|---|
| Reverse proxy | The application never installs, configures or assumes a particular proxy. `compose.yaml` publishes **no host ports**. An example override `deploy/examples/compose.traefik.example.yaml` shows how an operator joins the **frontend only** to an external proxy network, with every name taken from environment variables. |
| Public hostname and TLS | `PUBLIC_APP_URL` (must be `https://` in production). TLS terminates at the operator's proxy. |
| Media storage | Django storage on a filesystem directory `MEDIA_ROOT`. Development uses a named volume. Production uses an operator-supplied bind mount (example override `deploy/examples/compose.media-bind.example.yaml`, using `create_host_path: false`). The app does not care whether the directory is local or a NAS share. |
| Fail closed on missing mount | In production the backend and worker refuse to start, and `/api/v1/health/ready` fails, unless the marker file `MEDIA_ROOT/.renovation-media-ok` exists. The operator creates it once with `manage.py init_media_marker` on the real mount. |
| Email | Optional SMTP via `EMAIL_*` variables. If `EMAIL_HOST` is unset, email is disabled: invitation links are shown to the inviting owner in the UI, and password resets are done by the operator with `manage.py set_password`. |
| Account creation | **No open registration.** The operator creates the first user with `manage.py create_user`. Everyone else joins by invitation. |
| MFA | TOTP with recovery codes, optional per user. Passkeys are post-v1. |
| Django admin | **Not installed.** Operator tasks use `manage.py` commands. |
| Malware scanning | ClamAV service (Compose profile `scan`). Development and tests use `SCAN_BACKEND=eicar_stub`, which rejects only the EICAR test string. Production refuses to start with the stub. |
| Barcode lookup, LLM extraction | Not in v1. Barcodes are stored and scanned client side only. |
| Backups | The agent delivers backup and restore scripts, a restore verification command and documentation. Scheduling, offsite copies, encryption keys and retention pruning belong to the operator. The agent writes **no delete or prune logic** for backups. |
| Defaults | Locale `en-GB`, currency `GBP`, time zone `Europe/London`, metric units. All overridable by environment variable and per project. |
| Licence | None. Private repository. Do not add a `LICENSE` file. |
---

# 3. Architecture

## 3.1 Runtime components

```text
Browser ──HTTPS──> [operator's reverse proxy — outside this repository]
                          │
                          ▼
                    frontend (Next.js :3000)
                          │  same-origin /api/v1/* proxied to a fixed internal URL
                          ▼
                    backend (Django + gunicorn :8000) ──> db (PostgreSQL)
                          │                          └─> redis
                          │
                    worker (Celery) ──> clamav (optional profile)
                    beat   (Celery beat, scheduled cleanup)

Private media volume: mounted into backend and worker only.
```

Only `frontend` may ever join an external proxy network. `backend`, `worker`, `beat`, `db`, `redis` and `clamav` stay on the private Compose network.

## 3.2 Frontend-to-backend request flow

The browser only talks to the frontend origin. The frontend forwards API calls using a Next.js Route Handler at `frontend/src/app/api/[...path]/route.ts` (not `rewrites`, because the backend URL must be read at runtime, not baked in at build time).

The handler must:

- Forward **only** paths that start with `/api/v1/`. Reject anything else (404), including paths containing `..`, encoded dots or encoded slashes.
- Send requests to `BACKEND_INTERNAL_URL` (environment variable, validated at startup). Never build the destination from request data.
- Support `GET`, `POST`, `PATCH`, `DELETE`. Stream request and response bodies (`duplex: "half"`), set `redirect: "manual"`.
- **Allowlist request headers:** `accept`, `accept-language`, `content-type`, `content-length`, `cookie`, `x-csrftoken`, `idempotency-key`, `if-none-match`. Drop everything else, including `host`, `x-forwarded-*` and hop-by-hop headers.
- Add `X-Request-ID` (generated), `X-Forwarded-Proto` and `X-Forwarded-Host` derived from `PUBLIC_APP_URL` (never from incoming headers), and append the caller's address to `X-Forwarded-For` from the incoming chain.
- **Allowlist response headers:** `content-type`, `content-length`, `content-disposition`, `cache-control`, `etag`, `set-cookie`, `retry-after`, `x-request-id`. Drop the rest.
- Reject request bodies larger than `UPLOAD_MAX_BYTES` + 1 MiB with 413 before forwarding. Use a 30 s timeout, or 120 s for upload and export paths.
- Expose its own health route at `/healthz` (outside `/api`).

The backend validates authentication, CSRF, permissions and input independently of the proxy. Django settings that make this work behind the proxy (all in section 12.3):

- `CSRF_TRUSTED_ORIGINS` includes the origin of `PUBLIC_APP_URL`.
- `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` in production only.
- `ALLOWED_HOSTS` contains the public host and the internal backend service name.
- DRF `NUM_PROXIES` comes from `TRUSTED_PROXY_COUNT` so throttling sees the client address.

## 3.3 Backend layering rules

Django apps live in `backend/apps/`. They are strictly layered. A higher layer may import a lower layer; **never the reverse**, and apps on the same layer do not import each other. This is enforced in CI by an `import-linter` `layers` contract.

| Layer | Apps | Contains |
|---|---|---|
| 11 | `dashboard` | Read-only aggregation for the project dashboard |
| 10 | `exports` | `ScheduleRevision`, CSV and PDF generation, CSV reports |
| 9 | `budgets` | Budget allocations and budget calculations |
| 8 | `purchasing` | Purchase orders, lines, deliveries |
| 7 | `decisions`, `comments`, `visits` | Approvals, comments, supplier visits |
| 6 | `products` | Product options, offers, prices, option status |
| 5 | `requirements`, `suppliers`, `imports` | Categories, rooms, requirements; suppliers and branches; URL import (Phase 14) |
| 4 | `media` | Assets, links, upload pipeline |
| 3 | `projects` | Projects, memberships, invitations, capabilities, visibility rules |
| 2 | `audit` | Append-only business audit log |
| 1 | `accounts` | Users, authentication, MFA, security events |
| 0 | `core` | Base models, money, units, idempotency, pagination, error format, logging, health |

Inside each app use these modules (create only those needed):

- `models.py` — data and database constraints only.
- `services.py` — **all writes and business rules**, one function per operation, each wrapped in `transaction.atomic()` and calling `audit.record(...)` where section 4.5 requires. Views never contain business logic.
- `selectors.py` — read queries, including `visible_to(member)` querysets.
- `serializers.py`, `views.py`, `urls.py`, `permissions.py` (capability declarations), `tasks.py` (Celery), `workflow.py` (state tables), `tests/`.

Rules:

- Views call services and selectors. Services call other services in lower layers only.
- Cross-app references to lower-layer models use normal foreign keys. Never create a foreign key from a lower layer to a higher one.
- `media.AssetLink` uses a constrained `target_type` + `target_id` pair precisely so `media` can stay below the apps it serves (section 4.4).
- No signals for business logic. Side effects are explicit service calls.

## 3.4 Frontend structure

```text
frontend/src/
├── app/                      # routes only; thin pages that compose features
│   ├── (public)/login, invite/[token]
│   ├── (app)/projects/[projectId]/...
│   ├── api/[...path]/route.ts
│   └── healthz/route.ts
├── features/<feature>/       # one folder per domain feature
│   ├── api.ts                # typed calls using the generated client
│   ├── hooks.ts              # TanStack Query hooks
│   ├── schemas.ts            # zod form schemas
│   ├── components/
│   └── index.ts              # the feature's public surface
├── components/ui/            # shadcn/ui primitives
├── components/common/        # shared composite components (DataTable, MoneyText, ConfirmDialog…)
└── lib/
    ├── api/{client.ts,schema.d.ts}   # schema.d.ts is generated from backend/openapi.yaml
    ├── money.ts, format.ts, capabilities.ts
```

Rules:

- A feature may import from `components/`, `lib/` and other features' `index.ts` only.
- API types come from the generated `schema.d.ts`. Never hand-write API types.
- Money arrives as decimal **strings**. Never convert to `number` for arithmetic; use `lib/money.ts` for display formatting only. All totals come from the backend.
- UI hides actions using the capability list returned by the API (`my_membership.capabilities`). This is a usability aid only; the backend is the authority.
- Server state lives in TanStack Query. Use component state or URL state for everything else; no global store.

## 3.5 Repository layout

```text
renovation-manager/
├── README.md  AGENTS.md  CHANGELOG.md  Makefile
├── .gitignore  .dockerignore  .editorconfig  .env.example
├── compose.yaml            # production-shaped base: no host ports, hardened, private network
├── compose.dev.yaml        # dev override: localhost-only ports, source mounts, mailpit
├── compose.test.yaml       # CI/e2e override
├── backend/
│   ├── Dockerfile  pyproject.toml  uv.lock  manage.py  openapi.yaml
│   ├── config/{settings/{base,development,test,production}.py, urls.py, celery.py, env.py, checks.py}
│   ├── apps/<app>/...      # see 3.3
│   └── tests/{infra,security,e2e_support}/
├── frontend/
│   ├── Dockerfile  package.json  package-lock.json  next.config.ts
│   ├── src/...             # see 3.4
│   └── tests/{unit,e2e}/
├── deploy/examples/        # compose.traefik.example.yaml, compose.media-bind.example.yaml, env.production.example
├── scripts/                # backup.sh, restore.sh, restore_test.sh, preflight.sh
├── docs/
│   ├── ARCHITECTURE.md  DATA_MODEL.md  SECURITY.md  API.md  TESTING.md
│   ├── DEPLOYMENT.md  BACKUP_AND_RECOVERY.md  OPERATIONS.md  EXTENDING.md
│   ├── PROGRESS.md  HANDOVER.md  IDEAS.md  BLOCKERS.md (only if needed)
│   └── decisions/
└── .github/workflows/ci.yml
```

`docs/API.md` describes conventions only (section 6). Endpoint details live in the generated `openapi.yaml`; do not hand-maintain a second endpoint list.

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

# 4. Domain model

Write the full field-level definition to `docs/DATA_MODEL.md` in Phase 0 (copy and refine this section), and keep it current.

## 4.1 Conventions

- **Primary keys** are UUIDv4 (`UUIDModel`). All models have `created_at` and `updated_at` (`TimestampedModel`).
- **Project ownership.** Every project-owned model has a direct `project` foreign key (`ProjectOwnedModel`), even when reachable through a parent. A service function or `clean()` must verify that every referenced parent has the same `project_id`; a test per model proves cross-project references are rejected.
- **Archive, do not delete.** Business records use `archived_at` / `archived_by` (`ArchivableModel`). There are **no hard-delete endpoints** except soft-delete of assets, removal of asset links, and removal of lines from **draft** purchase orders (audited). Archived records are hidden by default and can be restored. Guards: a requirement with an active order line cannot be archived; a supplier with an open order cannot be archived.
- **Users are never hard-deleted.** Deactivation sets `is_active=False`; anonymisation (operator command `manage.py anonymise_user`) replaces email and name with placeholders and sets `anonymised_at`. Historical records keep pointing at the user row.
- **Money.** `Decimal` only. Unit prices: `DecimalField(max_digits=12, decimal_places=4)`. Amounts and totals: `DecimalField(max_digits=14, decimal_places=2)`. Currency is an ISO 4217 code. The API sends decimals as strings. Never use `float`.
- **Quantities:** `DecimalField(max_digits=12, decimal_places=3)`, must be `> 0`.
- **Units of measure (`unit`):** `each, m, m2, m3, kg, l, box, pack, set, roll, sheet`.
- **Dimension units:** `mm, cm, m, in`. Always stored beside the numbers. No implicit conversion.
- **Enumerations** are Django `TextChoices` defined in the owning app and mirrored by the OpenAPI schema (never hard-code strings elsewhere).
- **Internal-only text** fields are always named `internal_notes`. Shareable notes are `description`, `installation_notes`, `technical_notes`.
- **Time:** timestamps are UTC; calendar dates (`visited_on`, `expected_on`, `captured_on`) are `DateField`; display uses the project's time zone.

## 4.2 Entities by app

Constraints are written as they must exist in the database.

### accounts (layer 1)

- **User:** `email` (stored lower-case, unique), `display_name`, `is_active`, `is_superuser`, `can_create_projects` (default false; true for users made with `create_user`), `session_epoch` (int, default 0), `anonymised_at`. Custom user model from the first migration. No `is_staff` use (no admin site). TOTP devices come from `django-otp`.
- **SecurityEvent:** `user` (nullable), `event_type` (`login_success`, `login_failure`, `logout`, `mfa_enabled`, `mfa_disabled`, `password_changed`, `password_reset`, `sessions_revoked`), `email_hash` (HMAC-SHA256 of the lower-cased email using a key derived from `SECRET_KEY`; never the email itself), `request_id`. Purged after `SECURITY_EVENT_RETENTION_DAYS` (default 180) by a scheduled task.

### audit (layer 2)

- **AuditEvent:** `project_id` (UUID, indexed, **no foreign key**), `actor` (FK to User, `PROTECT`, nullable for system events), `event_type`, `target_type`, `target_id` (UUID, nullable), `metadata` (JSON, whitelisted keys only, never secrets or free-text bodies), `request_id`, `created_at`. **Append-only**, enforced by a PostgreSQL trigger created in a `RunSQL` migration that raises on `UPDATE` and `DELETE`. A test proves both raise.

### projects (layer 3)

- **Project:** `name`, `description`, `address` (text, may be blank), `currency` (default `DEFAULT_CURRENCY`), `price_basis` (`inclusive` | `exclusive`; default `inclusive`), `default_tax_rate` (`Decimal(5,2)`, default 20.00), `timezone`, `status` (`active` | `archived`), `created_by`. `currency` and `price_basis` become read-only once any price, allocation or order exists in the project.
- **Membership:** `project`, `user`, `role` (`owner` | `editor` | `builder` | `viewer`), `can_approve` (bool; true for owners; may be granted only to editors), `can_view_prices`, `can_view_orders`, `can_view_budget` (bools, default false, apply to builder and viewer only), `expires_at` (nullable), `revoked_at`, `revoked_by`, `created_by`. Unique `(project, user)` where `revoked_at IS NULL`. A membership is **active** when `revoked_at IS NULL` and (`expires_at IS NULL` or `expires_at > now()`). Invariant: every project keeps at least one active owner (service-enforced; tested).
- **Invitation:** `project`, `email`, `role`, the same flag fields as Membership, `membership_expires_at`, `token_hash` (SHA-256 of a 32-byte URL-safe random token; the token itself is shown once), `expires_at` (default 7 days), `accepted_at`, `revoked_at`, `invited_by`.

### media (layer 4)

- **MediaAsset:** `project`, `kind` (`photo`, `technical_sheet`, `quotation`, `receipt`, `business_card`, `schedule_export`, `other`), `label`, `caption`, `original_filename` (metadata only, never used in paths), `content_type` (from validated content, not from the client), `size_bytes`, `sha256`, `width`, `height`, `status` (`pending_scan`, `ready`, `rejected`, `deleted`), `reject_reason` (code), `storage_key`, `display_key`, `thumb_key`, `visibility` (`internal` | `shared`; default `internal`), `uploaded_by`, `deleted_at`, `purge_after`.
- **AssetLink:** `project`, `asset`, `target_type` (`room`, `requirement`, `product_option`, `offer`, `supplier`, `supplier_visit`, `purchase_order`), `target_id` (UUID), `sort_order`, `is_cover`. Unique `(asset, target_type, target_id)`; partial unique `(project, target_type, target_id)` where `is_cover`. `media/targets.py` holds the registry mapping each `target_type` to its model, resolved lazily with `apps.get_model` so `media` has no import dependency on higher layers. The link service verifies the target exists **in the same project** and the actor may edit it. Targets are archived, never deleted, so links cannot dangle.

### requirements (layer 5)

- **Category:** `project`, `name`, `sort_order`, `archived_at`. Unique `(project, lower(name))` among non-archived. Seeded on project creation from Appendix B.
- **Room:** `project`, `name`, `room_type` (`bedroom, bathroom, kitchen, living_room, dining_room, hallway, utility, office, garage, loft, basement, external, whole_house, other`), `level` (≤ 40 chars), `description`, `internal_notes`, `sort_order`, `archived_at`.
- **Requirement:** `project`, `room` (nullable), `category` (required, `PROTECT`), `name`, `description`, `quantity`, `unit`, `priority` (`low, normal, high, critical`), `status` (4.3), `status_before_pause` (nullable), `estimated_unit_cost` (nullable, price field), `needed_by` (date, nullable), `allow_multiple_selections` (bool, default false; immutable once any decision exists), `installation_notes`, `technical_notes`, `internal_notes`, `archived_at`.
- **RequirementStatusEvent:** `requirement`, `from_status`, `to_status`, `actor`, `reason`, `created_at`. Written by the status service only; never edited.

### suppliers (layer 5)

- **Supplier:** `project`, `name`, `supplier_type` (`retailer, manufacturer, trade_supplier, showroom, other`), `website`, `phone`, `email`, `internal_notes`, `archived_at`.
- **SupplierBranch:** `project`, `supplier`, `name`, `address`, `phone`, `email`, `internal_notes`, `archived_at`.

### products (layer 6)

- **ProductOption:** `project`, `requirement` (nullable only while `is_draft`; CHECK `requirement_id IS NOT NULL OR is_draft`), `is_draft`, `name`, `description`, `manufacturer`, `model_number`, `sku`, `barcode`, `range_name`, `variant`, `style`, `colour`, `colour_code`, `finish`, `material`, `width`, `height`, `depth` (decimals, nullable), `dimension_unit`, `specifications` (JSON list of `{name, value, unit?}`; max 50 entries; strings ≤ 200 chars), `warranty_info`, `certifications`, `product_url`, `installation_notes`, `technical_notes`, `internal_notes`, `status` (`candidate | shortlisted | rejected | approved`), `rejection_reason`, `preferred_offer` (FK to Offer, nullable, same option), `archived_at`.
  - **Barcode rule:** trimmed; if it is all digits with length 8, 12, 13 or 14 it must pass the GTIN check-digit test, otherwise any printable string up to 64 characters is accepted. A barcode is an identifier, not proof of identity: the UI always lets the user edit it.
  - `product_url` must be `http` or `https`; it is stored and shown as a link with `rel="noopener noreferrer"` and never fetched in Phases 0–13.
- **OptionStatusEvent:** `option`, `from_status`, `to_status`, `actor`, `reason`, `created_at`.
- **Offer:** `project`, `option`, `supplier`, `branch` (nullable), `supplier_sku`, `availability` (`unknown, in_stock, to_order, discontinued`), `lead_time_days` (nullable), `internal_notes`, `archived_at`.
- **OfferPrice** (append-only price history): `project`, `offer`, `amount` (unit price, 4 dp), `currency`, `tax_basis` (`inclusive | exclusive`), `tax_rate` (nullable; null means the project default), `captured_on`, `valid_until` (nullable), `source` (`manual, quote, website, in_store, other`), `source_reference` (text), `created_by`. The **current price** of an offer is the row with the latest `(captured_on, created_at)`.

### visits (layer 7)

- **SupplierVisit:** `project`, `supplier`, `branch` (nullable), `visited_on`, `visited_by`, `notes` (internal), many-to-many to Requirement and ProductOption (same project).
- **VisitAction:** `project`, `visit`, `description`, `due_on`, `completed_at`, `completed_by`.

### decisions (layer 7)

- **Decision:** `project`, `requirement`, `option`, `quantity`, `state` (`proposed | approved | declined | superseded | revoked`), `is_exclusive` (copy of `NOT requirement.allow_multiple_selections` at creation), `proposed_by`, `proposed_at`, `decided_by`, `decided_at`, `note`, `supersedes` (self FK, nullable). Constraints: unique `(requirement)` where `state='approved' AND is_exclusive`; unique `(requirement, option)` where `state IN ('proposed','approved')`.
- **Comment:** `project`, `requirement` (nullable), `option` (nullable) — exactly one set (CHECK) — `author`, `body` (≤ 4000 chars, plain text), `visibility` (`internal | shared`), `created_at`. Comments are not edited or deleted in v1.

### purchasing (layer 8)

- **PurchaseOrder:** `project`, `supplier`, `reference` (unique per project; auto-generated `PO-0001`… if blank), `status` (`draft, ordered, partially_delivered, delivered, cancelled`), `ordered_on`, `expected_on`, `delivery_charge` (amount, in the project's `price_basis`, default 0), `actual_total` (nullable; final invoiced total in the project's basis), `internal_notes`, `created_by`.
- **PurchaseOrderLine:** `project`, `order`, `decision` (`PROTECT`), `requirement` (`PROTECT`), `offer` (nullable), `description`, `quantity`, `unit`, `unit_price` (4 dp), `tax_basis`, `tax_rate`, `product_snapshot` (JSON, `schema_version` 1: option name, manufacturer, model, sku, barcode, variant, colour, finish, dimensions, supplier name and branch), `position`.
- **Delivery:** `project`, `order`, `expected_on`, `received_on` (nullable), `status` (`scheduled | received | cancelled`), `notes`.
- **DeliveryLine:** `delivery`, `order_line`, `quantity_expected`, `quantity_received` (nullable until received). Rule: for each order line, the sum of `quantity_received` over received deliveries must not exceed the line quantity.

### budgets (layer 9)

- **BudgetAllocation:** `project`, `scope` (`project | category | room`), `category` / `room` (the one matching the scope; CHECK), `amount` (in the project's basis), `contingency_amount` (default 0; allowed on `scope='project'` only), `notes`, `updated_by`. Unique per `(project, scope, category, room)`.
- Category and room allocations are **independent views of the same spending**. Never add them together.

### exports (layer 10)

- **ScheduleRevision:** `project`, `number` (sequential per project, unique together), `title`, `notes`, `scope_filter` (JSON: optional `room_ids`, `category_ids`), `include_prices`, `shared_with_external`, `status` (`generating | ready | failed`), `snapshot` (JSON, `schema_version` 1), `snapshot_sha256`, `pdf_asset`, `csv_asset` (FKs to MediaAsset, kind `schedule_export`), `generation_error`, `issued_by`, `issued_at`. A PostgreSQL trigger forbids updating `snapshot`, `snapshot_sha256`, `number`, `include_prices`, `issued_at` after insert; tests prove it.

### core (layer 0)

- **IdempotencyKey:** `user`, `key` (≤ 100 chars), `method`, `path`, `request_hash`, `response_status`, `response_body` (JSON), `created_at`. Unique `(user, key, method, path)`. Purged after 48 hours.

## 4.3 State machines

Each table lives in the owning app's `workflow.py` as a dictionary. A table-driven test enumerates **every** ordered pair of states and asserts allowed pairs succeed and all others raise `InvalidTransition` (HTTP 409, code `invalid_transition`).

### Requirement status

Statuses: `to_research, researching, options_available, shortlisted, awaiting_decision, approved, ready_to_purchase, ordered, partially_delivered, delivered, installed, on_hold, cancelled`.

| From | Manual transitions (via `POST …/transition/`) | System-only transitions |
|---|---|---|
| `to_research`, `researching`, `options_available`, `shortlisted`, `awaiting_decision` | any other status in this same group; `on_hold`; `cancelled` | → `approved` (approval service); `awaiting_decision` is also set when an option is proposed |
| `approved` | `ready_to_purchase`; `on_hold`; `cancelled` | → `awaiting_decision` (approval revoked); → `ordered` (order placed) |
| `ready_to_purchase` | `approved`; `on_hold`; `cancelled` | → `ordered` |
| `ordered` | `on_hold`, `cancelled` only if the requirement has no active order lines | → `partially_delivered`, `delivered` (delivery service) |
| `partially_delivered` | none | → `delivered`, `ordered` (if a receipt is corrected) |
| `delivered` | `installed` | → `partially_delivered` (if a receipt is corrected) |
| `installed` | `delivered` | none |
| `on_hold` | back to `status_before_pause` | none |
| `cancelled` | back to `status_before_pause` | none |

`on_hold` and `cancelled` store the previous status in `status_before_pause`. A manual transition into any system-only target is rejected. "Active order line" means a line whose order is `ordered` or `partially_delivered` (or `draft`, for archive and cancel guards).

### Option status

`candidate → shortlisted`, `shortlisted → candidate`, `candidate | shortlisted → rejected` (reason optional), `rejected → candidate` (restore). `approved` is set and cleared **only** by the decision service (`shortlisted → approved`, `approved → shortlisted`). An approved option cannot be rejected until its approval is revoked. Rejecting an option with a `proposed` decision automatically declines that decision. Every change writes an `OptionStatusEvent`.

### Decision state

`proposed → approved | declined`; `approved → superseded | revoked`. No other transitions.

### Purchase order status

`draft → ordered`; `draft → cancelled`; `ordered → cancelled` (only while no delivery has been received). `partially_delivered` and `delivered` are **derived** from received quantities and set by the delivery service. Order lines can be edited only while `draft`.

## 4.4 Business rules

### Approval (`decisions/services.py`)

- `propose(requirement, option, quantity, note)`: needs `decisions.propose`; the option must belong to the requirement, be non-draft, not rejected, not archived; `quantity` defaults to the requirement's quantity. Creates a `proposed` decision. If the requirement is in the pre-decision group, set it to `awaiting_decision`.
- `approve(decision)`: needs `decisions.approve` (owner, or editor with `can_approve`). In one transaction: lock the requirement row (`select_for_update`); if the requirement is exclusive and has a current `approved` decision, mark that one `superseded` (set `supersedes` on the new one) and set its option to `shortlisted`, **unless** a non-cancelled order line references the superseded decision (then fail with 409 `decision_in_use`); set this decision `approved`, its option `approved`, requirement status `approved` (if the requirement is in the pre-decision group or `ready_to_purchase`); write audit events.
- `revoke(decision, reason)`: `approved → revoked`; option back to `shortlisted`; requirement back to `awaiting_decision`; blocked with `decision_in_use` if a non-cancelled order line references it.
- `decline(decision, reason)`: `proposed → declined`; option stays as it was.
- Concurrent approvals must leave a valid state; the partial unique indexes plus the row lock guarantee it, and a test with two threads proves it.

### Money and tax

Implement in `core/money.py` with unit tests covering rounding edge cases:

- `quantize_money(x)` = `x.quantize(Decimal("0.01"), ROUND_HALF_UP)`.
- `convert(amount, from_basis, to_basis, rate)`: same basis → unchanged; `inclusive → exclusive` = `amount / (1 + rate/100)`; `exclusive → inclusive` = `amount * (1 + rate/100)`.
- A line total is computed as `quantize_money(convert(quantity × unit_amount, line_basis, target_basis, rate))`. Round **once**, at the line level, after multiplying and converting. `rate` is the line's `tax_rate`, or the project's `default_tax_rate` when null.
- Everything displayed or budgeted uses the project's `price_basis`; the UI always labels amounts "inc. tax" or "ex. tax".
- Only prices in the project currency are summed. A price in another currency is stored and shown but excluded from totals and counted in `foreign_currency_prices` on the budget summary. There is no currency conversion in v1.

### Unit price used for an option

The option's unit price is the **current price of its `preferred_offer`**, if that price's currency equals the project currency; otherwise the option is "unpriced". An option's first offer becomes the preferred offer automatically; the user can change it.

### Budget calculation (`budgets/selectors.py`, server-side only)

For each non-archived, non-cancelled requirement, count it in exactly one way per unit of quantity:

- **Ordered portion:** lines on orders whose status is `ordered`, `partially_delivered` or `delivered`.
- **Approved portion:** `max(0, approved_quantity − ordered_quantity) × unit price` (unpriced adds 0 and increments `unpriced_requirements`).
- **Estimated portion:** only when the requirement has no approved decision and no ordered lines: `estimated_unit_cost × quantity` (null adds 0 and increments `unpriced_requirements`).

Summary fields (all in the project's currency and basis):

| Field | Definition |
|---|---|
| `planned` | Allocation `amount` for the scope |
| `estimated` | Sum of estimated portions |
| `approved` | Sum of approved portions |
| `committed` | Sum of totals of orders in status `ordered`, `partially_delivered`, `delivered` (lines plus `delivery_charge`) |
| `actual` | Sum of `actual_total` where set |
| `forecast` | `estimated + approved + Σ over those orders (actual_total if set, else computed total)` |
| `remaining` | `planned − forecast` |
| `remaining_after_contingency` | `planned − contingency_amount − forecast` (project scope only) |
| `unallocated` | (project scope only) delivery charges plus `actual_total − computed total` differences; included in project `forecast`, excluded from category and room figures |

Category and room figures use order **lines** attributed to their requirement's category or room. Requirements with no room appear under "No room".

### Purchase orders (`purchasing/services.py`)

- Create from `approved` decisions. Each line's `quantity` must be `> 0`, and the sum of quantities on non-cancelled lines for a decision must not exceed the decision's quantity. Default `unit_price`, `tax_basis`, `tax_rate` come from the chosen offer's current price; the user may override. Take the `product_snapshot` at creation.
- `place(order)`: `draft → ordered`; sets `ordered_on`; moves each line's requirement to `ordered`; audited. Requires at least one line.
- `cancel(order)`: allowed as in 4.3; requirements return to `approved` (or `ready_to_purchase` if they were) when they have no other active lines.
- Delivery receipt: `receive(delivery, quantities)` records `quantity_received`, recomputes each line's received total, sets the order to `partially_delivered` or `delivered`, and sets each requirement to `partially_delivered` or `delivered` when the received total across its active lines reaches part or all of the approved quantity. Over-receipt is rejected (409 `over_received`).
- `PO create` and `place` require an `Idempotency-Key`.

### Schedule revisions (`exports/services.py`)

- `issue(project, title, notes, scope_filter, include_prices, shared_with_external)`: in one transaction, assign the next `number` (lock the project row), build the snapshot from current `approved` decisions of non-cancelled, non-archived requirements (filtered by room or category if given), compute `snapshot_sha256` over canonical JSON (sorted keys, no whitespace), save the revision with status `generating`, and enqueue `generate_revision_files(revision_id)`. Requires an `Idempotency-Key`.
- The worker renders PDF and CSV **from the snapshot only** (never live data), stores them as `schedule_export` assets, sets `ready` or `failed`.
- Assets referenced by an issued snapshot are never purged. Corrections are made by issuing a new revision.

## 4.5 Audited events

`audit.record(project_id, actor, event_type, target_type, target_id, metadata)` is called inside the same transaction as the change. Event types (constants in `audit/events.py`): `project.created|updated|archived|restored`, `membership.invited|accepted|role_changed|flags_changed|revoked|expired_noted`, `requirement.status_changed`, `option.status_changed`, `decision.proposed|approved|declined|revoked|superseded`, `budget.allocation_changed`, `order.created|placed|cancelled|line_changed`, `delivery.received`, `revision.issued`, `asset.uploaded|deleted|shared|unshared|purged`, `export.generated`, `import.requested` (Phase 14). Metadata holds ids, old and new enum values, and amounts; never free-text notes, tokens or file contents.

---

# 5. Access control and authentication

## 5.1 Roles and capabilities

`projects/capabilities.py` is the **only** place that maps roles to capabilities. A capability is a string constant such as `requirements.write`.

Roles `owner` and `editor` are **internal**. Roles `builder` and `viewer` are **external**; external visibility is narrowed by the rules in 5.2 and the three per-member flags.

| Capability | Owner | Editor | Builder | Viewer |
|---|:-:|:-:|:-:|:-:|
| `project.view` (project, rooms, categories) | ✓ | ✓ | ✓ | ✓ |
| `project.manage` (settings, archive) | ✓ | – | – | – |
| `members.manage` (invite, change role, flags, revoke) | ✓ | – | – | – |
| `catalog.write` (rooms, categories, requirements, suppliers, options, offers, visits) | ✓ | ✓ | – | – |
| `internal.view` (internal notes, unapproved and rejected options, visits, internal comments, decisions list) | ✓ | ✓ | – | – |
| `media.upload` | ✓ | ✓ | – | – |
| `decisions.propose` | ✓ | ✓ | – | – |
| `decisions.approve` | ✓ | only if `can_approve` | – | – |
| `comments.write_shared` | ✓ | ✓ | ✓ | – |
| `budget.manage` (allocations) | ✓ | – | – | – |
| `budget.view` | ✓ | ✓ | flag `can_view_budget` | flag `can_view_budget` |
| `prices.view` | ✓ | ✓ | flag `can_view_prices` | flag `can_view_prices` |
| `orders.write` | ✓ | ✓ | – | – |
| `orders.view` | ✓ | ✓ | flag `can_view_orders` | flag `can_view_orders` |
| `schedules.issue` | ✓ | ✓ | – | – |
| `schedules.view` | ✓ | ✓ | shared revisions only | shared revisions only |
| `reports.export` | ✓ | ✓ | – | – |
| `audit.view` | ✓ | – | – | – |

`GET /api/v1/projects/{id}/` returns `my_membership` with `role`, flags and the resolved list of capabilities. The UI uses it to show or hide controls.

## 5.2 What external members can see

| Object | External members see |
|---|---|
| Project | Name, description, address, currency, price basis, time zone |
| Categories, rooms | All non-archived; `internal_notes` removed |
| Requirements | Only those whose status is in `workflow.EXTERNAL_VISIBLE` (`approved`, `ready_to_purchase`, `ordered`, `partially_delivered`, `delivered`, `installed`), plus `on_hold` when `status_before_pause` is one of those; `internal_notes` and `estimated_unit_cost` removed. Status is used (not a query on decisions) so `requirements` need not import a higher layer. |
| Product options | Only approved options; `internal_notes` removed; unapproved, rejected and draft options are invisible (404) |
| Offers and prices | Only the preferred offer of a visible option, with its supplier and branch; prices only with `prices.view` |
| Suppliers and branches | No direct endpoint access (403). Name, website, phone, email, branch name and address appear nested inside the preferred offer of a visible option; `internal_notes` never |
| Visits, decisions, audit, internal comments | Never |
| Comments | `shared` only |
| Assets | `visibility = shared` only (the owner sets it per asset and the UI warns on sharing) |
| Budget | Only with `budget.view`; otherwise 403 |
| Orders and deliveries | Only with `orders.view`; price fields removed without `prices.view` |
| Schedule revisions | Only `shared_with_external` revisions. A revision with `include_prices = true` is visible only to members with `prices.view`; this keeps the generated files free of redaction logic. |
| Dashboard | Reduced: counts of visible requirements by status, plus upcoming deliveries if `orders.view` |

### Implementation

- `projects/visibility.py` defines `INTERNAL_ONLY_FIELDS = {"internal_notes"}` and `PRICE_FIELDS` (an explicit set: `unit_price, amount, line_total, estimated_unit_cost, tax_rate, tax_basis, delivery_charge, actual_total, prices, current_price, subtotal, total, …`).
- A base serializer class removes those fields for members lacking the right, using the `member` in the serializer context.
- **A guard test** introspects every serializer in the project: any field whose name contains `price`, `cost`, `amount`, `total` or `budget` must be listed in `PRICE_FIELDS`, and any field named `*notes*` other than the shareable ones must be in `INTERNAL_ONLY_FIELDS`. The test fails when a new field is added without classification.
- Each app's `selectors.visible_to(member)` returns the queryset an external member may see. Internal members get the full project queryset.

## 5.3 Enforcement mechanics

- **Default deny.** DRF default permission is `IsAuthenticated`. The only public endpoints are: `GET /auth/csrf/`, `POST /auth/login/`, `POST /auth/mfa/verify/`, `POST /auth/password/reset/request/`, `POST /auth/password/reset/confirm/`, `GET /invitations/{token}/`, `POST /invitations/{token}/accept/`, `GET /health/live`, `GET /health/ready`. A test asserts this set exactly.
- **Project scoping.** All project-owned resources live under `/api/v1/projects/{project_id}/…`. `ProjectScopedViewSet` resolves the active membership for `project_id` in `initial()`, exposes `self.project` and `self.member`, and builds querysets from `visible_to(member)`.
- **Capability map.** Each viewset declares `capability_map = {"list": "...", "create": "...", ...}`. A missing entry is a startup error (checked in a Django system check).
- **Error policy.** Unauthenticated → 401. Authenticated but no active membership, or object not in the project, or hidden from the member's role → **404**. Visible object but missing capability → **403**. Use this consistently; document it in `docs/SECURITY.md`.
- **Project-scoped relations.** Serializers must use `ProjectScopedPrimaryKeyRelatedField` (its queryset is filtered by the request's project and member visibility) for every foreign key. A test scans all serializers and fails if a plain `PrimaryKeyRelatedField` appears on a project-owned relation.
- **No mass assignment.** Serializers list fields explicitly (`fields = [...]`, never `__all__`). `project`, `created_by`, `status` (where service-controlled), approval flags and role values are read-only in serializers and changed only by services.
- **Permission-matrix test** (`backend/tests/security/test_permission_matrix.py`): discovers every URL under `/projects/{pid}/`, reads its capability map, and for every role (plus anonymous, non-member, revoked member and expired member) asserts the expected status code. It fails if a route has no declared expectation.
- **Membership changes take effect on the next request** because permissions are read from the database on every request. Do not cache membership.

## 5.4 Authentication and account lifecycle

- **Session authentication** with `django.contrib.sessions` (database backend). Cookie settings: `HttpOnly`, `SameSite=Lax`, `Secure` in production. Sliding idle timeout `SESSION_IDLE_SECONDS` (default 12 h) and absolute lifetime `SESSION_ABSOLUTE_SECONDS` (default 30 d), enforced by a small middleware that stores `login_at` in the session. No tokens in `localStorage` or `sessionStorage`.
- **Session revocation:** each session stores the user's `session_epoch` at login; middleware rejects a session whose stored epoch differs. `POST /auth/sessions/revoke-all/` and password changes increment the epoch (the current session is re-issued after a password change).
- **CSRF:** the CSRF cookie is readable by JavaScript (`CSRF_COOKIE_HTTPONLY = False`, the documented Django pattern) and sent back in `X-CSRFToken`. `GET /auth/csrf/` sets it. DRF only enforces CSRF for already-authenticated requests, so `login`, `mfa/verify`, `password/reset/*` and `invitations/{token}/accept` must call CSRF enforcement explicitly; a test covers each.
- **401 vs 403:** use a session authentication subclass whose `authenticate_header` returns `Session`, so unauthenticated requests receive 401.
- **Passwords:** Django `Argon2PasswordHasher` first in `PASSWORD_HASHERS` (it uses Argon2id). Validators: minimum length 12, common-password, not entirely numeric, user-attribute similarity. No composition rules.
- **Login flow:** `POST /auth/login/` with email and password. Errors are generic ("Invalid email or password") whether or not the account exists. If the user has a confirmed TOTP device, the response is `{mfa_required: true}` and the server stores a pending-login marker (user id, 5-minute expiry) in the session **without** authenticating it; `POST /auth/mfa/verify/` with a TOTP code or recovery code completes login. Rotate the session key on login.
- **Throttling** (cache-backed, Redis): per IP 30 failed logins / 15 min; per normalised email 10 failed logins / 15 min (counted even for unknown emails, to avoid enumeration); responses 429 with `Retry-After`. Similar limits for MFA verify, reset request and invitation accept.
- **MFA:** `POST /auth/mfa/totp/setup/` returns a provisioning URI and secret for a new unconfirmed device; `…/confirm/` activates it with a valid code and returns 10 one-time recovery codes (shown once); `…/disable/` requires the password and a current code; `…/recovery-codes/regenerate/` likewise. Use `django-otp` (`otp_totp`, `otp_static`).
- **Invitations:** an owner creates an invitation (email, role, flags, optional membership expiry). The token is shown once to the owner (always) and emailed if email is configured. `GET /invitations/{token}/` returns project name, role and a masked email. `POST …/accept/` either (a) creates the user (display name, password) when no account exists for that email, or (b) requires the caller to be logged in as that email. Tokens are single-use, expire after 7 days, are stored only as hashes, and are revoked when the invitation is revoked. Users created this way have `can_create_projects = false`.
- **Password reset:** if email is configured, a single-use hashed token with 1-hour expiry; always respond identically whether or not the email exists. If not configured, the operator uses `manage.py set_password`.
- **Operator commands:** `create_user`, `set_password`, `revoke_sessions`, `anonymise_user`, `init_media_marker`, `seed_demo` (refuses outside `APP_ENV` development or test).
- **Security events** for login success and failure, logout, MFA and password changes go to `accounts.SecurityEvent`, not to the audit log.

---

# 6. API conventions

Write these into `docs/API.md` in Phase 0. The endpoint list itself is generated (`backend/openapi.yaml`); each phase section names its resources.

- Base path `/api/v1/`. JSON only (plus multipart for uploads). UUID ids. Decimals are strings. Timestamps ISO 8601 UTC. Dates `YYYY-MM-DD`.
- **Resource shape:** `/projects/{pid}/<resource>/` (list, create), `/projects/{pid}/<resource>/{id}/` (retrieve, partial update with `PATCH`). **No `PUT`.** State changes are `POST …/{id}/<verb>/` actions (`transition`, `archive`, `restore`, `approve`, `place`, `receive`, …). `DELETE` exists only for assets and asset links.
- **Pagination:** `limit` (default 50, max 200) and `offset`; response `{count, next, previous, results}`.
- **Filtering and sorting:** `django-filter` query parameters, `search` (case-insensitive `icontains` across declared text fields), and `ordering`.
- **Errors:** every error uses one envelope, produced by a custom DRF exception handler in `core`:
  ```json
  {"error": {"code": "validation_error", "message": "Human readable summary",
             "details": {"field": ["message"]}, "request_id": "…"}}
  ```
  Codes in use: `unauthenticated`, `permission_denied`, `not_found`, `validation_error`, `invalid_transition`, `conflict`, `decision_in_use`, `over_received`, `throttled`, `payload_too_large`, `unsupported_media_type`, `idempotency_conflict`, `server_error`. Status codes: 400, 401, 403, 404, 409, 413, 415, 429, 500. Never include stack traces or internal details.
- **Idempotency:** `Idempotency-Key` header is **required** on `POST` to create a purchase order, place an order, and issue a schedule revision. Same key and same body → the stored response is replayed. Same key and different body → 409 `idempotency_conflict`. Missing key → 400.
- **Throttle scopes** (DRF scoped throttles, values configurable): anonymous 60/min per IP; authenticated 600/min per user; uploads 60/hour per user; exports 30/hour per user; URL import 20/hour per user.
- **Response headers** from Django: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store` on JSON API responses.
- **OpenAPI:** `drf-spectacular`; the schema endpoint is enabled only in development and test. `make schema` writes `backend/openapi.yaml` and regenerates `frontend/src/lib/api/schema.d.ts`; CI fails if either differs from the committed copy.
- **Concurrency:** ordinary edits are last-write-wins. Operations with invariants (approval, order placement, revision issue, receiving deliveries) are transactional with row locks.

---

# 7. Media pipeline

Treat every upload as hostile.

**Allowed types:** JPEG, PNG, WebP, PDF. Detect type from **file signature** (JPEG `FF D8 FF`; PNG `89 50 4E 47 0D 0A 1A 0A`; WebP `RIFF….WEBP`; PDF `%PDF-`), never from the extension or the client's `Content-Type`. Reject everything else with 415, including SVG and HEIC.

**Upload** — `POST /projects/{pid}/assets/` (multipart: `file`, `kind`, `label`, `caption`, optional `link_type` + `link_id`, `visibility` default `internal`):

1. Check capability, per-file limit `UPLOAD_MAX_BYTES` (default 25 MiB, enforced while streaming) and per-project quota `PROJECT_UPLOAD_QUOTA_BYTES` (default 5 GiB). 413 when exceeded.
2. Check the signature. For images, also check dimensions: reject when `width × height > UPLOAD_MAX_PIXELS` (default 50 000 000), set `Image.MAX_IMAGE_PIXELS` accordingly, and read the size without fully decoding first.
3. Write the bytes to a **quarantine** path under `MEDIA_ROOT/quarantine/<random-uuid>` (never a user-supplied name). Create the `MediaAsset` as `pending_scan`. Enqueue `process_asset(asset_id)`. Return 202 with the asset.

**Worker `process_asset`:**

1. Scan with the configured backend (`clamav` over `clamd` INSTREAM, or the `eicar_stub`). Infected → `rejected` (`malware`), bytes deleted. Scanner unreachable → retry with backoff up to 10 times over about an hour, then `rejected` (`scan_unavailable`). **Fail closed: an unscanned file is never served.**
2. Images: open with Pillow, `verify()`, reopen, apply EXIF orientation, **re-encode without any metadata** (so EXIF and GPS are always removed; there is no option to keep it in v1). Output JPEG (or PNG when the image has alpha). Create `display` (longest side 1600 px) and `thumb` (400 px) JPEG variants. Move to final keys `assets/<aa>/<uuid>/original.<ext>`, `display.jpg`, `thumb.jpg`.
3. PDFs: after a clean scan, move unchanged to `assets/<aa>/<uuid>/original.pdf`. No previews in v1.
4. Compute `sha256`, set `ready`.

**Serving** — `GET /projects/{pid}/assets/{id}/content/?variant=original|display|thumb` (and `?download=1`):

- Authorise with capability and the external rules (5.2) on **every request**; status must be `ready`. Stream with `FileResponse` from the private directory (no public static route, no direct frontend access).
- Headers: `Content-Type` from stored validated type, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`, `ETag` = sha256, `Cache-Control: private, no-cache`. PDFs are always `Content-Disposition: attachment`; images inline unless `download=1`. Filenames in headers come from a slug of the label, never the original filename.

**Delete and cleanup:** `DELETE …/assets/{id}/` soft-deletes (`status=deleted`, `purge_after = now + ASSET_PURGE_DELAY_DAYS`, default 30, audited). A scheduled task removes bytes for assets past `purge_after`, skipping any asset referenced by a ScheduleRevision snapshot. Another scheduled task rejects `pending_scan` assets older than 24 hours and removes their quarantine bytes. `manage.py media_audit` reports (does not fix) orphaned files and missing files, and `manage.py verify_media` checks stored size and sha256 for all `ready` assets.

**Storage:** a `PrivateFileSystemStorage` (Django storage subclass, no public URLs) rooted at `MEDIA_ROOT`. Application code only calls the storage API. The production start-up check for `.renovation-media-ok` is in `core/checks.py` and also reported by `/health/ready`.

---

# 8. Background jobs

- Celery with Redis as broker. `task_acks_late=True`, `worker_prefetch_multiplier=1`, a soft and hard time limit on every task.
- Tasks take **ids only**, reload the objects, and re-check state and permissions before acting. Tasks must be safe to run twice.
- Tasks: `process_asset`, `generate_revision_files`, `purge_deleted_assets`, `reject_stale_pending_assets`, `purge_security_events`, `purge_idempotency_keys`, `note_expired_memberships` (Phase 12), `send_email` (only if email configured), `import_product_url` (Phase 14, separate queue `imports`).
- Celery beat runs the scheduled tasks with a static schedule in settings.
- Tests run tasks eagerly (`CELERY_TASK_ALWAYS_EAGER=True`) in unit tests, and against a real Redis in integration tests (marker `integration`).

---

# 9. Exports and reports

- **Schedule revision files** are generated in the worker from the stored snapshot (section 4.4).
  - **CSV:** UTF-8 with BOM, comma separated. Columns: `revision, issued_on, room, category, requirement, reference_photo_id, manufacturer, model, sku, barcode, colour, finish, dimensions, supplier, branch, supplier_sku, quantity, unit, unit_price, tax_basis, line_total, currency, lead_time_days, installation_notes, technical_notes, requirement_status`. Price columns are empty when `include_prices` is false.
  - **PDF:** ReportLab, A4 landscape. Header (project, revision number, issue date, issued by, currency and "prices inc./ex. tax"), table grouped by room, thumbnail of the reference photo, repeated header row, page numbers, totals when prices are included. Register a bundled Unicode TrueType font (DejaVu Sans) so non-ASCII text renders. ReportLab makes no network requests.
- **CSV formula-injection defence:** one function `core/csv_safe.py::csv_safe(value)` prefixes `'` to any **string** cell that starts with `=`, `+`, `-`, `@`, tab or carriage return. Numeric and decimal columns are written as numbers and are exempt (so negative amounts stay valid). Every CSV writer in the project must use it; a test scans the code base for `csv.writer` use outside the helper.
- **Reports** (synchronous, internal members only, capability `reports.export`, audited, rate limited): `GET /projects/{pid}/reports/budget-summary.csv`, `…/requirements.csv`, `…/comparison.csv?requirement={id}`.
- Safe download filenames: `<project-slug>-schedule-rev<N>.pdf` style, ASCII only.

---

# 10. Frontend requirements

## 10.1 Principles

- Mobile-first for capture and viewing; desktop-first for comparison and administration. Usable down to 360 px width.
- WCAG 2.2 AA target: semantic HTML, labelled controls, visible focus, keyboard operation, sufficient contrast, no information by colour alone. Use shadcn/ui (Radix) primitives. Playwright runs an `@axe-core/playwright` scan on every main screen.
- Show currency and tax basis wherever money appears. Show the date and source of every price.
- Destructive or consequential actions (approve, revoke, place order, issue revision, revoke member) use a confirmation dialog stating the consequence.
- Rejected options are one click away (a "Show rejected" toggle) but hidden by default.
- Every list and detail view has loading, empty and error states. Forms show field-level server errors from the error envelope.
- Security: no `dangerouslySetInnerHTML`; render all user text as text; links to user-supplied URLs use `rel="noopener noreferrer"` and only `http(s)`. The Next.js app sets a Content Security Policy using Next's nonce approach (all pages are dynamic); if that cannot be made to work, fall back to a static policy that allows inline scripts and record an ADR. Always set `object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, and `Permissions-Policy` that allows `camera` for `self` only.

## 10.2 Routes

| Route | Phase |
|---|---|
| `/login`, `/login/mfa`, `/invite/[token]`, `/account` (password, MFA, sign out everywhere) | 1–2 |
| `/projects` (list, create) | 2 |
| `/projects/[id]` dashboard; `/members`; `/settings` | 2–3 |
| `/projects/[id]/rooms`, `/rooms/[roomId]`, `/requirements`, `/requirements/[reqId]` (tabs: options, decisions, comments, files, history) | 3 |
| `/projects/[id]/files` (media library) | 4 |
| `/projects/[id]/suppliers`, `/suppliers/[sid]` | 5 |
| `/projects/[id]/options/[optId]`, `/requirements/[reqId]/compare` | 6 |
| `/projects/[id]/visits`, `/visits/[vid]` | 7 |
| `/projects/[id]/budget` | 10 |
| `/projects/[id]/orders`, `/orders/[oid]` | 9 |
| `/projects/[id]/schedules`, `/schedules/[revId]` | 11 |
| `/projects/[id]/capture` (mobile quick capture) | 13 |
| `/projects/[id]/audit` | 2 (basic), 8 (decisions) |

The **builder portal is not a separate application**. Builders and viewers use the same routes; navigation and data are limited by their capabilities and the visibility rules (5.2). Phase 12 verifies and polishes this experience.

## 10.3 Mobile capture (Phase 13)

Take or choose a photo (`<input type="file" accept="image/jpeg,image/png,image/webp" capture>`), choose project room and requirement (or leave unassigned), add a label and notes, enter or scan a barcode, record supplier and price, and **save as a draft** (`ProductOption.is_draft = true`) to complete later. Use the browser's `BarcodeDetector` when available, otherwise the `barcode-detector` package (or an equivalent maintained library; ADR). Manual barcode entry always works. Ask for camera permission only when the user taps scan. Do not assume connectivity is perfect: show clear upload errors with retry.

---

# 11. Security requirements and test register

Security applies to every phase. The register below is the contract; each row names the phase that introduces the control and where its test lives. `docs/SECURITY.md` (created in Phase 0 from this section) contains the threat table, the register and the error-policy statement.

## 11.1 Threats and controls (starting threat table)

| Threat | Control |
|---|---|
| Account takeover | Argon2id, throttling and lockout, generic errors, optional TOTP, session epoch revocation |
| Horizontal privilege escalation (user A reads project B) | Project-scoped URLs, `visible_to`, 404 policy, permission-matrix test |
| Cross-project reference via tampered UUID | `ProjectScopedPrimaryKeyRelatedField`, service-level project equality checks |
| External member sees internal data | Redaction sets, guard test, `visible_to`, per-member flags |
| CSRF | Django CSRF, explicit enforcement on unauthenticated POSTs, `SameSite=Lax` |
| XSS | React escaping, no raw HTML, CSP, safe link handling |
| Malicious upload | Signature check, size and pixel limits, re-encode, scan, quarantine, random keys, `nosniff`, sandbox CSP |
| Path traversal and file guessing | Random server-side keys, authorisation on every download |
| SSRF (Phase 14) | Public-IP-only, connect-time validation, redirect revalidation, size and time caps, feature off by default |
| Spreadsheet formula injection | `csv_safe` |
| Lost or duplicated critical actions | Transactions, row locks, partial unique indexes, idempotency keys |
| Tampering with history | Append-only audit trigger, immutable revision trigger, append-only price and status events |
| Secret leakage | Env-only secrets, startup validation, log redaction filter, gitleaks |
| Data loss | Backup and restore scripts, verified restore, media manifest and `verify_media` |
| Container breakout or exposure | Non-root, read-only filesystems, dropped capabilities, no published ports, no Docker socket |

## 11.2 Security test register

> **Supersession marker (ADR 0041 decision 6; consolidation Phase 0).** The canonical register is now `## 11.2 Security test register` in [`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`](CONSOLIDATION_IMPLEMENTATION_PLAN.md), mirrored byte-for-byte in [`docs/SECURITY.md`](SECURITY.md). This historical §11.2 table is retained unchanged for traceability; S12/S20/S22/S23 amendments land only with their behaviour-change phases (1B/3A/3B/6B).

Tests live in `backend/tests/security/` (backend), `backend/tests/infra/` (Compose and container checks) or `frontend/tests/e2e/`. Name test functions with the register id (for example `test_s03_cross_project_reference_rejected`).

| Id | Requirement | Phase |
|---|---|---|
| S01 | Every non-public endpoint returns 401 to anonymous callers; the public endpoint set equals the list in 5.3 | 1 |
| S02 | User A cannot read, change, archive or export User B's project data (all resources, all verbs) | 2+ |
| S03 | Foreign keys cannot reference objects of another project (every writable relation) | 2+ |
| S04 | Permission matrix: every route × every role, non-member, revoked and expired member | 2+ |
| S05 | External members never receive `internal_notes`, hidden objects, or price fields they lack rights to (guard test and response tests) | 3+ |
| S06 | CSRF blocks forged state-changing requests, including login, MFA verify, password reset and invitation accept | 1 |
| S07 | Session expiry, logout, epoch revocation and password change invalidate old sessions | 1 |
| S08 | Login, MFA, reset and invitation endpoints are throttled; unknown and known emails behave identically | 1 |
| S09 | Invitation tokens are single-use, expire, are hashed at rest, and fail after revoke | 2 |
| S10 | Membership revoke or expiry denies the very next request | 2, 12 |
| S11 | Oversized, malformed, wrongly typed (including SVG, HEIC) and extension-spoofed uploads are rejected | 4 |
| S12 | The EICAR test file is rejected and its bytes removed; scanner outage fails closed | 4 |
| S13 | Uploaded images lose EXIF and GPS; decompression-bomb images are rejected | 4 |
| S14 | Guessing asset ids, paths or traversal strings never returns file bytes without authorisation | 4 |
| S15 | Injection and XSS payloads in every text field are stored and returned inert (JSON-escaped; rendered as text) | 3+ |
| S16 | Two concurrent approvals leave exactly one approved decision per exclusive requirement | 8 |
| S17 | Duplicate `Idempotency-Key` requests do not create duplicate orders or revisions; changed bodies conflict | 9, 11 |
| S18 | Audit rows cannot be updated or deleted; issued revision snapshots cannot be changed | 2, 11 |
| S19 | CSV exports neutralise formulas in string cells and keep numeric cells numeric | 11 |
| S20 | Frontend proxy forwards only `/api/v1/…`, strips disallowed headers, rejects traversal and oversize bodies | 1 |
| S21 | Logs and error responses contain no passwords, tokens, cookies, `Authorization` values or secrets (log-capture test) | 1 |
| S22 | `compose.yaml` renders with no published ports, no `privileged`, no `network_mode: host`, no Docker socket, application services run as non-root with `cap_drop: [ALL]`, `no-new-privileges` and read-only root filesystems | 0, 15 |
| S23 | Backend and worker refuse to start in production without the media marker file, with the stub scanner, with debug on, with a weak or missing secret key, or with `*` in allowed hosts | 1, 4 |
| S24 | Restoring a backup into an empty database passes `verify_restore` (row counts, media checksums) | 15 |
| S25 | (Phase 14) URL import blocks loopback, private, link-local, multicast, reserved and metadata addresses (IPv4 and IPv6, including IPv4-mapped IPv6 and decimal, octal and hex IP forms), non-http(s) schemes and unusual ports; revalidates every redirect; resists DNS rebinding | 14 |
| S26 | Imported data is only a suggestion and never overwrites saved fields without an explicit user action | 14 |

---

# 12. Containers, configuration and CI

## 12.1 Compose files

- `compose.yaml` is **production-shaped and self-contained**: services `frontend`, `backend`, `worker`, `beat`, `db`, `redis`, optional `clamav` (profile `scan`), `worker-imports` (profile `imports`). One private network. Named volumes `pgdata`, `media`. **No `ports:` anywhere.** It must pass `docker compose config` without any external network or host path.
- `compose.dev.yaml` adds localhost-only ports (`127.0.0.1:3000`, `127.0.0.1:8000`), source bind mounts for hot reload, Mailpit (dev email) and dev environment values.
- `compose.test.yaml` adds what CI and Playwright need (seeded data, stub scanner).
- `deploy/examples/compose.traefik.example.yaml`: joins **only `frontend`** to an external network named by `${PROXY_NETWORK}` and adds Traefik v3 labels built from `${PROXY_ROUTER_NAME}`, `${PROXY_HOST}`, `${PROXY_ENTRYPOINT}`, `${PROXY_CERT_RESOLVER}` and server port 3000. It is an example for the operator and is never applied by the agent.
- `deploy/examples/compose.media-bind.example.yaml`: replaces the `media` volume for `backend` and `worker` with a bind mount of `${MEDIA_HOST_PATH}` using `bind: {create_host_path: false}`.
- Hardening for application services (`frontend`, `backend`, `worker`, `beat`): non-root `user`, `read_only: true` with `tmpfs` for `/tmp`, `cap_drop: [ALL]`, `security_opt: ["no-new-privileges:true"]`, `pids_limit`, memory and CPU limits, `healthcheck`, `restart: unless-stopped`, `depends_on` with `condition: service_healthy`. For the official `postgres`, `redis` and `clamav` images, run non-root where the image supports it; if an image needs extra capabilities, add only the proven minimum and record an ADR.
- Dockerfiles: multi-stage, pinned base image tags, non-root runtime user, no secrets in layers, `.dockerignore` excludes `.env*`, `.git`, tests and docs. Backend runs `gunicorn` (workers from env). Frontend uses Next.js `output: "standalone"`.
- Health: backend `GET /api/v1/health/live` (process up) and `/ready` (database, Redis, media marker; returns only `200`/`503` and `{"status": "ok"|"unavailable"}`); frontend `GET /healthz`.

## 12.2 Required scripts and `make` targets

`make` targets (the only entry points CI uses): `setup`, `up`, `down`, `logs`, `lint`, `format`, `typecheck`, `test-backend`, `test-frontend`, `test-infra`, `e2e`, `schema`, `schema-check`, `security` (gitleaks, semgrep, pip-audit, npm audit, trivy; skips with a clear message when a tool is not installed locally, never in CI), `compose-check`, `layers` (import-linter), `ci` (everything above except `e2e` and `security` when tools are missing locally; CI runs all).

`scripts/`: `preflight.sh` (checks tools), `backup.sh`, `restore.sh`, `restore_test.sh` (section 14).

## 12.3 Configuration

All configuration comes from environment variables (Appendix A), read in `config/env.py` with typed helpers. Settings modules: `base`, `development`, `test`, `production`, chosen by `DJANGO_SETTINGS_MODULE`. `.env.example` contains placeholders only.

`config/checks.py` is a Django system check run at startup in production (and by `manage.py check --deploy` in CI). It **fails with a clear message** when: `DEBUG` is on; `DJANGO_SECRET_KEY` is missing, shorter than 50 characters or a known placeholder; `DJANGO_ALLOWED_HOSTS` is empty or contains `*`; `PUBLIC_APP_URL` is not `https://`; `SCAN_BACKEND` is not `clamav`; the media marker file is missing; database or Redis URLs are missing. Production settings also set `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_PROXY_SSL_HEADER`, `SECURE_CONTENT_TYPE_NOSNIFF`, and `SECURE_HSTS_SECONDS` only when `ENABLE_HSTS=true`.

## 12.4 CI (`.github/workflows/ci.yml`)

Jobs on every push and pull request, each calling `make`:

1. `lint` + `typecheck` + `layers`.
2. `test-backend` with PostgreSQL and Redis services, coverage report.
3. `test-frontend`.
4. `schema-check` (OpenAPI and generated types are current) and `makemigrations --check`.
5. `compose-check` + `test-infra` + image builds.
6. `e2e` (Playwright against the Compose test stack, with `scan` profile off and the stub scanner).
7. `security`: Gitleaks, Semgrep, `pip-audit`, `npm audit --omit=dev`, Trivy filesystem and image scans, SBOM artefact. **High or critical findings fail the job** unless listed with a reason and date in `docs/security-allowlist.md`.
8. `integration` (nightly and on `main`): real ClamAV container with the EICAR test file, real Redis and Celery.

CI never deploys anything.

---

# 13. Testing strategy

| Layer | Tooling | What it covers |
|---|---|---|
| Unit | pytest | models, constraints, services, money, workflows (table-driven), csv_safe |
| API | pytest + DRF test client | auth, permissions, validation, error envelope, pagination, idempotency |
| Security | pytest (`security` marker) | register S01–S26 |
| Integration | pytest (`integration` marker) | PostgreSQL triggers and locks, Redis, Celery, ClamAV |
| Infra | pytest (`backend/tests/infra`) | `docker compose config --format json` assertions (S22), startup checks (S23) |
| Frontend unit | Vitest + Testing Library | forms, components, `lib/money.ts` formatting, capability gating |
| End to end | Playwright + axe | the seven journeys below, on desktop and 390 px mobile viewports |

Standards:

- Use real PostgreSQL in tests (no SQLite). Factories in `tests/factories.py` (factory-boy). Never use real personal data; `seed_demo` produces obviously fictional data.
- Every service function has tests for success, validation failure, permission failure and (where relevant) concurrency.
- Coverage gates: backend ≥ 85 % overall and ≥ 95 % for `services.py`, `selectors.py` and permission code; frontend ≥ 70 %. Do not lower a gate to pass.
- Playwright journeys: (1) sign in, create project, rooms, requirements; (2) add options, compare, reject and restore; (3) upload a photo and see it processed; (4) propose, approve, see budget change; (5) create, place and receive an order; (6) issue a revision, invite a builder, builder accepts and sees only shared content, owner revokes, builder is denied; (7) mobile draft capture. Journeys are added as their phase lands.

---

# 14. Backup, operations and documentation deliverables

## 14.1 What the agent builds

- `scripts/backup.sh`: `pg_dump -Fc` of the database into `$BACKUP_DIR/db-<UTC timestamp>.dump`, plus a media manifest from `manage.py verify_media --write-manifest` (path, size, sha256 for every ready asset). It never deletes anything. Copying media bytes (rsync, NAS snapshots, restic) is the operator's job; the script prints a reminder.
- `scripts/restore.sh`: restores a dump into a **named, empty** target database; refuses a non-empty database unless `--force`.
- `scripts/restore_test.sh`: creates a scratch database, restores the latest dump, runs `manage.py verify_restore` (migrations at head, row counts against a recorded summary, every manifest file present with matching checksum when a media directory is supplied), then drops only the scratch database. CI runs it on seeded data (S24).
- `manage.py storage_check` (marker, writability, free space), `media_audit`, `verify_media`, `verify_restore`.
- Structured JSON logs to stdout with `request_id`; a logging filter masks keys named `password`, `token`, `secret`, `authorization`, `cookie`, `csrf`, `session`. Log levels from `LOG_LEVEL`. No log files inside containers.

## 14.2 What the agent documents (operator-facing)

| Document | Content |
|---|---|
| `docs/DEPLOYMENT.md` | Required environment, first-run steps (`migrate`, `create_user`, `init_media_marker`), how to apply the Traefik and media-bind examples, fail-closed behaviour, health endpoints, update and roll-back procedure, and the **network isolation checklist** (Docker publishes nothing by default; the operator must verify host firewall and Docker forwarding so containers cannot reach the home LAN, NAS administration or other private services; consider a dedicated VM if strong isolation is needed). Does not contain any real value. |
| `docs/BACKUP_AND_RECOVERY.md` | What to back up (database, media, `.env`/secrets, Compose and override files), suggested targets (RPO 24 h, RTO 4 h, 30 daily and 12 monthly points), restore order, how to run the restore test, key custody guidance. Marked as suggestions for the operator to confirm. |
| `docs/OPERATIONS.md` | Runbooks: create a user, reset a password, revoke sessions, investigate a stuck upload, restart workers, rotate the secret key, read audit events, respond to a suspected leak. Signals for alerting (log event codes, `/health/ready`, `storage_check`) for the operator to wire into their own monitoring. |
| `docs/SECURITY.md` | Section 11 plus the final results of the security scans. |
| `docs/HANDOVER.md` | The human-only steps: choose host and hostname, provision the NAS share and mount it, run `init_media_marker`, configure the proxy from the example, set secrets, test egress isolation, schedule backups and offsite copies and test a restore, decide retention, commission an independent penetration test before public exposure, enable the optional URL import only after reviewing its network isolation. |

Data protection defaults (document in `docs/SECURITY.md`): treat the home address, photos, documents and notes as private; collect only what is needed; no public sharing; project archive is read-only and reversible; user deactivation and anonymisation as in 4.1; audit events are retained for the life of the project; backups follow the operator's retention.

---

# 15. Phases

Each phase is a vertical slice (backend, frontend, tests, docs). Phases are ordered so that nothing depends on a later phase. **Gate for every phase:** `make ci` passes, the tests listed for the phase exist and pass, the 0.6 checklist is complete, `docs/PROGRESS.md` is updated, and the commit is tagged `phase-N`.

When a phase says "add to the layers contract", add the new app to `.importlinter` at the layer in 3.3. When it says "register an asset target", add the target type to `media/targets.py` from the owning app's `AppConfig.ready()`.

## Phase 0 — Foundation

**Build**
- Preflight (0.2). Initialise git. Create the repository layout (3.5) with `AGENTS.md` (Appendix C), `README.md` (quick start), `CHANGELOG.md`, `.gitignore`, `.dockerignore`, `.editorconfig`, `.env.example` (placeholders only, from Appendix A).
- Copy this plan verbatim to `docs/IMPLEMENTATION_PLAN.md`.
- Docs skeleton: `ARCHITECTURE.md` (sections 3.1–3.3), `DATA_MODEL.md` (copy section 4), `SECURITY.md` (section 11), `API.md` (section 6), `TESTING.md` (section 13), `EXTENDING.md` (3.6), `PROGRESS.md`, `decisions/0001-record-architecture-decisions.md`.
- Backend: Django project `config` (settings modules, `env.py`, `checks.py`, `celery.py`), `core` app: `UUIDModel`, `TimestampedModel`, `ProjectOwnedModel`, `ArchivableModel` (the last two are defined now, used later), `money.py` and `csv_safe.py` with full unit tests, pagination, error envelope and exception handler, request-id middleware, JSON logging with the redaction filter, health endpoints, DRF defaults (default-deny, throttle scopes).
- `.importlinter` with the layers contract for existing apps (`core` only at this point).
- Frontend: Next.js 16 app with TypeScript strict, Tailwind v4, shadcn/ui initialised, ESLint/Prettier, Vitest, Playwright config, the API proxy Route Handler (3.2) with unit tests, `/healthz`, the `openapi-typescript` generation script, an app shell with a placeholder home page.
- Docker: Dockerfiles for backend and frontend; `compose.yaml`, `compose.dev.yaml`, `compose.test.yaml` (with `db`, `redis`, `backend`, `worker`, `beat`, `frontend`; `worker` and `beat` run a trivial health task); example overrides in `deploy/examples/`.
- `Makefile` with every target in 12.2; `.github/workflows/ci.yml` (12.4); `scripts/preflight.sh`.

**Tests:** money and csv_safe unit tests; error-envelope test; health endpoints; log redaction (S21 basic); frontend proxy tests (S20); Compose render assertions (S22).

**Done when:** `make up` starts the dev stack, `http://localhost:3000/healthz` and `/api/v1/health/ready` respond through the proxy, `make ci` is green.

## Phase 1 — Accounts and authentication

**Build** (`accounts`, layer 1; sections 5.4 and 4.2)
- Custom `User` model in the first migration; Argon2 hasher; password validators.
- Endpoints: `GET /auth/csrf/`, `POST /auth/login/`, `POST /auth/mfa/verify/`, `POST /auth/logout/`, `GET /auth/me/`, `POST /auth/password/change/`, `POST /auth/password/reset/request/` and `…/confirm/`, `POST /auth/sessions/revoke-all/`, TOTP `setup`, `confirm`, `disable`, `recovery-codes/regenerate`.
- Session idle and absolute timeouts, session epoch revocation, 401 behaviour, explicit CSRF enforcement on unauthenticated POSTs, cache-backed throttling, `SecurityEvent` and its purge task.
- Email service (console backend in development, SMTP when configured, disabled otherwise).
- Management commands: `create_user`, `set_password`, `revoke_sessions`.
- Production startup checks (12.3) except the media marker and scanner items, which arrive in Phase 4.
- Frontend: typed API client with CSRF handling (fetch token via `/auth/csrf/`, send `X-CSRFToken`), login page, MFA step, account page (change password, set up MFA with QR code and recovery codes, sign out everywhere), authenticated layout that redirects anonymous users, 401 handling.

**Tests:** S01 (registry of public endpoints), S06, S07, S08, S21 (login paths), S23 (settings portion); unit tests for throttling and MFA; component tests for the login and MFA forms; e2e: sign in, enable MFA, sign out.

## Phase 2 — Projects, members, invitations, audit

**Build** (`audit` layer 2, `projects` layer 3; sections 4.2, 5)
- `audit` app with `AuditEvent`, the `RunSQL` append-only trigger (with reverse SQL), `audit.record()`, event constants, `GET /projects/{pid}/audit-events/` (owner only, filterable).
- `projects` app: `Project`, `Membership`, `Invitation`; `capabilities.py` (5.1); `visibility.py` sets (5.2); `ProjectScopedViewSet`, `ProjectScopedPrimaryKeyRelatedField`, the capability-map system check, `projects/hooks.py` (a small registry: higher-layer apps register callables to run when a project is created, for example seeding categories in Phase 3).
- Endpoints: `GET/POST /projects/` (create requires `can_create_projects`; creator becomes owner), `GET/PATCH /projects/{pid}/`, `POST …/archive/`, `…/restore/`; members list, `PATCH …/members/{id}/` (role, flags, expiry), `POST …/members/{id}/revoke/`; invitations list, create, `POST …/revoke/`; public `GET /invitations/{token}/` and `POST /invitations/{token}/accept/`.
- Service rules: last-owner protection; `can_approve` only for editors; archived projects are read-only (writes return 409 `conflict`); currency and basis lock (4.2).
- Permission-matrix test harness (5.3), initially covering project, member and invitation routes; extend it every phase.
- Frontend: projects list and create, project shell with capability-gated navigation, settings, members page (invite with role and flags, copy invitation link, change role, revoke), accept-invitation page, basic audit page.

**Tests:** S02, S03 (members and invitations), S04 harness, S06 (accept), S09, S10, S18 (audit part); last-owner invariant; archived-project read-only; e2e: create project, invite, accept in a second browser context.

## Phase 3 — Rooms, categories, requirements, dashboard

**Build** (`requirements` layer 5, `dashboard` layer 11)
- `Category`, `Room`, `Requirement`, `RequirementStatusEvent`; `workflow.py` with the transition table, `EXTERNAL_VISIBLE` statuses and a guard registry (`register_archive_guard`) so later phases can block archiving.
- Register the project-created hook that seeds default categories (Appendix B).
- Endpoints: categories, rooms, requirements (list with filters `room, category, status, priority, archived`, `search`, `ordering`), `POST …/requirements/{id}/transition/` (`to`, `reason`), `GET …/requirements/{id}/history/`, archive and restore actions for each.
- `dashboard`: `GET /projects/{pid}/dashboard/` returns requirement counts by status and by room, and recent audit events for internal members; reduced content for external members (5.2).
- Frontend: dashboard, rooms list and detail, requirements list (filters, search, sort, pagination, mobile card layout), requirement detail with status transition control and history, categories management in settings.
- External visibility for requirements uses `EXTERNAL_VISIBLE` status sets (so `requirements` need not import `decisions`).

**Tests:** table-driven transition test over every status pair (4.3); S03 (room and category relations), S05 (`internal_notes` redaction, status-based visibility), S15; archive guards; query-count test for the requirements list.

## Phase 4 — Media and documents

**Build** (`media` layer 4; section 7)
- `MediaAsset`, `AssetLink`, `targets.py` registry; register `room` and `requirement` targets.
- Upload, process (scan, re-encode, thumbnails), serve, delete, link and unlink, share and unshare endpoints; Celery tasks and beat schedule; scan backends `clamav` and `eicar_stub`; the `clamav` Compose profile; commands `init_media_marker`, `storage_check`, `media_audit`, `verify_media`.
- Production checks added: media marker present, scanner not the stub (S23 complete). `/health/ready` includes the marker.
- Frontend: files library (upload with progress and error states, label and caption editing, share toggle with a warning, link to room or requirement, delete), reusable `PhotoGallery` and `AssetUploader` components, photos on room and requirement pages, processing-state polling.

**Tests:** S11, S12, S13, S14, S23, S05 (shared-only visibility); `integration`-marked ClamAV test with the EICAR file; purge and stale-pending tasks; quota and size limits; e2e journey 3.

## Phase 5 — Suppliers and branches

**Build** (`suppliers`, layer 5)
- `Supplier`, `SupplierBranch`; endpoints with search and archive; capability `internal.view` required to read, `catalog.write` to write; register asset target `supplier`.
- Frontend: supplier directory, supplier detail (branches, contact details, files), create and edit forms.

**Tests:** S02, S03, S04 matrix additions, archive guard stub for open orders (completed in Phase 9), S15; external members receive 403 on supplier endpoints.

## Phase 6 — Product options, offers, prices, comparison

**Build** (`products`, layer 6; sections 4.2–4.4)
- `ProductOption`, `OptionStatusEvent`, `Offer`, `OfferPrice`; GTIN validation; first-offer-becomes-preferred rule; price history and "current price" selector; unit price helper (4.4); `workflow.py` for option status.
- Endpoints: options (list filtered by requirement, status, `include_rejected`; create, patch), `POST …/options/{id}/status/` (`candidate | shortlisted | rejected` with reason), offers, `POST …/offers/{id}/prices/`, `POST …/options/{id}/preferred-offer/`, archive, `GET …/requirements/{id}/comparison/` (side-by-side data with prices converted to the project basis and an `unpriced` flag). Register asset targets `product_option` and `offer`.
- Requirement representation gains `option_counts` (by status) for lists.
- Frontend: option form (tabs for identity, variant and dimensions, specifications editor, offers and prices, files), option detail with price history, shortlist/reject/restore with reason dialog, side-by-side comparison screen (sticky label column, horizontal scroll and option picker on mobile), "Show rejected" toggle.

**Tests:** option transition table test; S03 (offer to supplier, branch to supplier); S05 (price redaction, using factory-approved options); GTIN cases; price history ordering; comparison conversion between tax bases; rejected options never deleted; e2e journey 2.

## Phase 7 — Supplier visits

**Build** (`visits`, layer 7)
- `SupplierVisit`, `VisitAction`; endpoints with filters (supplier, date range, requirement, option); register asset target `supplier_visit` (business cards, photos).
- Frontend: visits list and detail (link requirements and options, notes, files, follow-up actions with completion), "log a visit" shortcut on supplier and option pages.

**Tests:** S03 (M2M links must be same-project), S04, S05 (visits invisible to external members), action completion rules.

## Phase 8 — Decisions and comments

**Build** (`decisions`, `comments`; layer 7; section 4.4 approval rules)
- `Decision`, `Comment`; services `propose`, `approve`, `decline`, `revoke`; partial unique indexes; audit events; `GET …/requirements/{id}/history/` extended into a unified timeline (status events, option status events, decisions, shared and internal comments by permission).
- Endpoints: `GET/POST …/requirements/{id}/decisions/`, `POST …/decisions/{id}/approve|decline|revoke/`, `GET/POST …/comments/` (filter by requirement or option).
- Frontend: Decision tab on the requirement page (proposals, approve, revoke with reason, who and when), comment threads with an internal/shared selector, audit page now shows decision events.

**Tests:** S16 (two-thread concurrency), S05 (builders see approved selections only, shared comments only), S04, supersede flow, `decision_in_use` guard (stubbed until Phase 9, then real), multi-selection mode; e2e journey 4 (first half).

## Phase 9 — Purchasing and deliveries

**Build** (`purchasing`, layer 8; section 4.4)
- `core/idempotency.py` (`IdempotencyKey` model, decorator or mixin, purge task).
- `PurchaseOrder`, `PurchaseOrderLine`, `Delivery`, `DeliveryLine`; totals helper (`order_totals`) built on `core/money.py`; services `create_order`, `add_line`, `update_line`, `remove_line` (draft only, audited), `place`, `cancel`, `schedule_delivery`, `receive`, `cancel_delivery`; requirement status propagation; register the requirement archive guard and supplier archive guard; make `decision_in_use` real; register asset target `purchase_order`.
- Endpoints under `/projects/{pid}/purchase-orders/` and `/deliveries/`; `Idempotency-Key` on create and place.
- Frontend: orders list, "create order from approved items" flow (choose supplier, tick approved requirements, quantities and prices prefilled), order detail (lines, totals with tax basis label, status actions, deliveries, receive dialog, files), external view per flags.

**Tests:** S17, S04, S05 (flag-based visibility and price redaction), snapshot stability after product edits, over-receipt, partial deliveries, cancellation rules, rounding and tax-basis cases, query counts; e2e journey 5.

## Phase 10 — Budgets

**Build** (`budgets`, layer 9; section 4.4 budget calculation)
- `BudgetAllocation`; selectors computing every figure in the table (project, category and room scopes, plus "No room" and `unallocated`); `GET /projects/{pid}/budget/` (summary with breakdowns and flags `unpriced_requirements`, `foreign_currency_prices`); `POST/PATCH …/budget/allocations/` (owner); audit events.
- Frontend: budget page (headline cards, category table, room table, allocation editing, unpriced and foreign-currency warnings, clear "inc./ex. tax" label), budget block on the dashboard for permitted members.

**Tests:** calculation cases written as a table of scenarios (estimate only, approved only, partial order, full order, actual total override, delivery charge, mixed tax bases, foreign currency, cancelled and archived requirements, multi-selection); S04 (403 without `budget.view`); S05; one query-count test; e2e journey 4 (second half).

## Phase 11 — Schedule revisions and exports

**Build** (`exports`, layer 10; sections 4.4 and 9)
- `ScheduleRevision` with the immutability trigger; snapshot builder; `issue` service with `Idempotency-Key`; Celery generation of PDF and CSV; `csv_safe` everywhere; bundled Unicode font.
- Endpoints: `GET/POST …/schedule-revisions/`, `GET …/schedule-revisions/{id}/`, `GET …/{id}/pdf/`, `…/{id}/csv/` (authorised downloads, audited as `export.generated`); report endpoints (budget summary, requirements, comparison).
- Frontend: schedules list, "issue revision" dialog (title, notes, optional room and category filters, include prices, share with builder), revision detail with generation status and downloads, report download buttons.

**Tests:** S17, S18 (revision part), S19, S05 (shared-revision and price rules), snapshot determinism (same data gives same `snapshot_sha256`), "later edits do not change an issued revision", PDF smoke test (opens, correct page count, contains revision number), CSV column test; e2e: issue and download.

## Phase 12 — External access and builder portal

**Build** (cross-cutting; no new app)
- Review and complete external-member behaviour across every endpoint: run the full S05 sweep as builder and viewer with every flag combination; fix gaps.
- Membership expiry: expired memberships are rejected immediately (permission check) and a daily task writes `membership.expired_noted` once per expired membership. Revoke and expiry messaging in the UI.
- Builder-focused UI polish: navigation limited to Overview, Approved selections, Files, Schedules, Orders (when permitted); read-only requirement and option views with shared comments; clear "shared with you" labelling; download of shared revisions.
- Viewer role verified as strictly read-only.

**Tests:** S05 full sweep (parametrised over roles and flags), S10, S04 completeness (matrix must cover 100 % of project routes), builder cannot approve or see rejected options, shared-asset-only access; e2e journey 6 in full.

## Phase 13 — Mobile capture and barcode

**Build**
- Backend: draft options without a requirement (`POST …/options/` with `is_draft=true`), `POST …/options/{id}/complete/` (assign requirement, validate required fields, clear draft flag), list filter `drafts=true`; unassigned-asset filter in the files library.
- Frontend: `/projects/{pid}/capture` mobile flow (10.3), barcode scanner component with `BarcodeDetector` / library fallback / manual entry, draft list and "finish later" resume, camera permission requested only on tap, upload retry.

**Tests:** draft constraint and completion; GTIN check in the UI and API; scanner component tests with the detector mocked; Playwright journey 7 on a 390 px viewport (file input fixture instead of a real camera).

## Phase 14 — Product URL import (optional feature, off by default)

**Build** (`imports`, layer 5; section 11 S25 and S26)
- `FEATURE_URL_IMPORT` / `URL_IMPORT_ENABLED` defaults to `false`. Nothing in earlier phases fetches URLs.
- `imports/safe_http.py`: HTTP(S) only, ports 80 and 443 only; **resolve and validate inside the socket-creation hook** so the connection uses exactly the validated address (no separate check-then-connect); reject any non-global address (loopback, private, link-local, multicast, reserved, unspecified, IPv4-mapped IPv6 forms, cloud metadata addresses), all resolved addresses must pass; verify TLS against the original hostname; at most 3 redirects, each fully revalidated; total timeout 10 s; body cap 2 MiB; content types `text/html` and `application/xhtml+xml` only; no cookies, no authorisation headers, no proxy settings; never fetch sub-resources (images are not downloaded).
- `ImportJob` model (`requested_by`, `url`, `status`, `result` JSON, `error_code`), Celery task on queue `imports`, a separate `worker-imports` service under Compose profile `imports`, endpoints `POST …/imports/` (202) and `GET …/imports/{id}/`, rate limit, audit `import.requested`.
- Extraction: page title, Open Graph title, description and image **URL**, and JSON-LD `Product` fields (name, brand, sku, gtin, price, priceCurrency). Strip tags, cap lengths, store as untrusted text.
- Frontend: "Import from URL" on the option form; results appear as suggestions with a per-field "use this" button; saved values are never overwritten automatically.

**Tests:** S25 with a table of hostile inputs (including `127.0.0.1`, `[::1]`, `::ffff:127.0.0.1`, `169.254.169.254`, decimal, octal and hex IP forms, `localhost`, internal service names, a public name that resolves to a private address, a redirect to a private address, a rebinding resolver that changes answers between calls), S26, size and timeout limits, content-type allowlist.

**Rule:** if any S25 test cannot be made to pass, leave the feature disabled, do not register its routes, document the reason in `docs/BLOCKERS.md`, and keep plain URL storage on options (already provided in Phase 6).

## Phase 15 — Hardening and release readiness

**Build**
- Run every suite. Run all scanners; fix or allowlist (with reason and date) findings. Update `docs/SECURITY.md` with results.
- `scripts/check_register.py`: fails if any S-id in 11.2 has no test named for it (except S25 and S26 when Phase 14 was skipped under its rule). Run it in `make ci`.
- Query-count tests on every list endpoint (no N+1) with 1 000 seeded rows.
- Final Compose review: `compose.yaml` against S22; production-mode startup test for S23; fresh-clone test (`git clone` → `make setup` → `make up` → `seed_demo` → e2e).
- Backup scripts and S24 verified in CI (`restore_test.sh`).
- Complete `README.md`, `DEPLOYMENT.md`, `BACKUP_AND_RECOVERY.md`, `OPERATIONS.md`, `HANDOVER.md`, `EXTENDING.md` (verify each command in them by running it).
- Accessibility sweep with axe on every route; keyboard walkthrough notes in `docs/TESTING.md`.
- Write the final report in `docs/PROGRESS.md`: what was built, deviations and ADRs, known limitations, blockers, operator actions. Tag `v1.0.0-rc1`.

---

# 16. Definition of done for v1 (release candidate)

- [ ] All phase gates passed; `make ci` green on a fresh clone; CI workflow green.
- [ ] Users sign in with optional TOTP; there is no open registration; operator commands work.
- [ ] An owner creates a project, rooms and requirements; invites an editor and a builder; changes roles and flags; revokes access (effective on the next request).
- [ ] Suppliers, branches, visits and follow-ups are recorded.
- [ ] Multiple options per requirement with variants, specifications, offers and dated prices; shortlist, reject (with reason) and restore; rejected options never deleted; side-by-side comparison.
- [ ] Propose, approve, supersede and revoke with a complete history; concurrent approvals safe.
- [ ] Private photos and PDFs are uploaded, scanned, re-encoded (EXIF removed), served only after authorisation.
- [ ] Budget summary matches the rules in 4.4, including partial orders and tax basis, and clearly separates estimated, approved, committed and actual.
- [ ] Purchase orders from approved selections, with stable snapshots; deliveries and partial receipts update requirement status.
- [ ] Issued schedule revisions are immutable, downloadable as PDF and CSV, formula-injection safe.
- [ ] Builder and viewer see only what section 5.2 allows; verified by automated sweeps.
- [ ] Security register S01–S24 passes (S25–S26 pass, or Phase 14 skipped under its rule); no unresolved high or critical scanner findings.
- [ ] `compose.yaml` exposes no ports, runs hardened non-root containers, and fails closed without the media marker.
- [ ] Backup, restore and verification scripts work; restore test passes in CI.
- [ ] Documentation set (3.5) is complete and every documented command has been run.
- [ ] `docs/HANDOVER.md` lists every human-only step; known limitations are written down.

---

# 17. After v1 (not to be built now)

Record in `docs/IDEAS.md`; each item fits an extension point already in the design.

Offline capture queue (IndexedDB; never cache private API responses broadly) · passkeys · barcode lookup providers and AI image extraction (provider interface + worker + SSRF-safe client) · XLSX and comparison PDF exports · per-project custom statuses (replace the fixed tables in `workflow.py` with data) · multi-currency with stored exchange rates · email notifications and digests · metrics endpoint with access control · HEIC upload support · optional EXIF retention · copying suppliers between projects · operator command to purge a whole project (requires explicit human decision) · Django 6.2 LTS upgrade · stricter nonce-based CSP if the fallback was used.

---

# Appendix A — Environment variables

Defaults shown are for development. "Prod" means required and validated in production. Never commit real values.

| Variable | Prod | Default / example | Purpose |
|---|:-:|---|---|
| `APP_ENV` | ✓ | `development` (`test`, `production`) | Selects behaviour and checks |
| `DJANGO_SETTINGS_MODULE` | ✓ | `config.settings.development` | Settings module |
| `DJANGO_SECRET_KEY` | ✓ | dev-only placeholder | ≥ 50 chars in production |
| `DJANGO_ALLOWED_HOSTS` | ✓ | `localhost,backend` | Comma list; must include public host and internal backend name |
| `PUBLIC_APP_URL` | ✓ | `http://localhost:3000` | Public origin; `https://` in production |
| `CSRF_TRUSTED_ORIGINS` | – | derived from `PUBLIC_APP_URL` | Override only if needed |
| `TRUSTED_PROXY_COUNT` | ✓ | `1` | Proxies in front of Django (for client IP in throttling) |
| `DATABASE_URL` | ✓ | `postgres://app:change-me@db:5432/app` | PostgreSQL |
| `REDIS_URL` | ✓ | `redis://redis:6379` | Broker, cache and throttling use separate DB numbers |
| `MEDIA_ROOT` | ✓ | `/data/media` | Private media directory |
| `UPLOAD_MAX_BYTES` | – | `26214400` | Per-file limit |
| `UPLOAD_MAX_PIXELS` | – | `50000000` | Image pixel limit |
| `PROJECT_UPLOAD_QUOTA_BYTES` | – | `5368709120` | Per-project quota |
| `ASSET_PURGE_DELAY_DAYS` | – | `30` | Soft-delete retention |
| `SCAN_BACKEND` | ✓ | `eicar_stub` | `clamav` required in production |
| `CLAMAV_HOST`, `CLAMAV_PORT` | if clamav | `clamav`, `3310` | Scanner address |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | – | unset (email disabled) | Optional SMTP |
| `DEFAULT_CURRENCY` | – | `GBP` | Default for new projects |
| `DEFAULT_TIME_ZONE` | – | `Europe/London` | Default for new projects |
| `DEFAULT_LOCALE` | – | `en-GB` | UI locale |
| `SESSION_IDLE_SECONDS`, `SESSION_ABSOLUTE_SECONDS` | – | `43200`, `2592000` | Session lifetimes |
| `SECURITY_EVENT_RETENTION_DAYS` | – | `180` | Security event purge |
| `LOG_LEVEL` | – | `INFO` | Logging |
| `ENABLE_HSTS` | – | `false` | Set `true` only after HTTPS is verified |
| `GUNICORN_WORKERS` | – | `3` | Backend workers |
| `FEATURE_URL_IMPORT` | – | `false` | Phase 14 flag |
| `URL_IMPORT_MAX_BYTES`, `URL_IMPORT_TIMEOUT_SECONDS` | – | `2097152`, `10` | Import limits |
| `BACKEND_INTERNAL_URL` | ✓ (frontend) | `http://backend:8000` | Fixed internal API target |
| `NEXT_PUBLIC_*` | – | none | Do not put secrets or deployment values here |
| `BACKUP_DIR` | scripts | `./backups` | Backup destination for scripts |

# Appendix B — Default categories

Flooring · Lighting · Electrical · Plumbing · Heating and ventilation · Kitchen · Bathroom · Tiling · Doors and ironmongery · Windows · Paint and finishes · Joinery and storage · Appliances · Fixtures and fittings · External and landscaping · Other

# Appendix C — `AGENTS.md` template

Create `AGENTS.md` in Phase 0 with this content (adapt wording, keep every rule):

```markdown
# Agent rules for Renovation Manager

Source of truth: the implementation plan in `docs/` (copy it to `docs/IMPLEMENTATION_PLAN.md` in Phase 0).
Resume point: `docs/PROGRESS.md`. Work phase by phase; do not skip ahead.

## Every task
1. Read the phase section and `docs/PROGRESS.md`. Check existing code and tests first.
2. Smallest coherent change. Follow the layering in plan 3.3 (`make layers`).
3. Writes go in `services.py` inside `transaction.atomic()`; views only call services and selectors.
4. Every endpoint: authenticated, project-scoped, capability declared, external redaction considered.
5. Tests with the change. Run `make ci` before finishing a task.
6. Regenerate `backend/openapi.yaml` and frontend types (`make schema`).
7. Ambiguity: choose the simplest secure option, write an ADR in `docs/decisions/`, continue.

## Never
- Disable CSRF, auth, throttling or permission checks; wildcard CORS or hosts.
- Commit secrets, real data or real hostnames; add telemetry; call third-party services.
- Publish db, redis or backend ports; use host network, privileged mode or the Docker socket.
- Use floats for money; return money as anything but decimal strings.
- Hard-delete business records; edit audit rows, price history or issued revisions.
- Add features that are not in the plan (note them in `docs/IDEAS.md`).

## Done means
`make ci` green, phase tests present, checklist in plan 0.6 complete, PROGRESS.md updated, commit tagged `phase-N`.
```

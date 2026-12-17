# ADR 0041 — Consolidation owner decisions, rule amendments and reversals

Status: Accepted (2026-12-17).

Scope: `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, the legacy
`docs/IMPLEMENTATION_PLAN.md` supersession, `AGENTS.md`/`.roo/rules/*`,
`docs/SECURITY.md`, `scripts/check_register.py`, and the phases that depend on
these decisions. This ADR records decisions only; it does not change
application code, migrations, tests, scripts, Compose files or other docs.

## Context

The consolidation review (`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`) found
several places where the consolidation target changes product scope, security
posture or project rules, and where the owner had to decide before the affected
phase could be implemented safely. The owner approved all eight decisions
below. They are recorded here so later phases do not re-open them and so the
deliberate reversals/amendments of existing rules and ADRs are auditable.

The repo's rules prohibit committing secrets, publishing database/Redis/backend
ports, and deleting backups. Where an approved decision touches one of those
rules this ADR states the reversal or amendment explicitly and the safety
controls that remain mandatory.

## Decisions

### 1. Image-only uploads; PDF removal; ClamAV optional with fail-closed default

Approved: image-only uploads (JPEG, PNG, WebP), rejection of PDF uploads,
removal of PDF generation and PDF libraries, and optional ClamAV.

- The app MUST be secure without ClamAV. Default production
  `SCAN_BACKEND=none` is allowed; it is not a silent bypass:
  - every upload still goes through mandatory magic-byte type detection,
    image-only allowlist, pixel/size limits and the sandboxed decode/re-encode
    pipeline;
  - `SCAN_BACKEND` accepts only explicit `none`, `clamav` (external daemon) and
    `eicar_stub` (development/test/e2e only); production rejects
    `eicar_stub`, empty/unknown values and any implicit fallback;
  - with `clamav`, an unreachable or failing scanner fails closed: assets never
    become `ready` unscanned and remain `pending_scan` or are rejected with
    `scan_unavailable`;
  - the effective scan backend is recorded on the asset (and in project-scoped
    metadata where appropriate) and a startup line is logged for `none`;
  - no bundled `clamav` service/profile/volume is shipped in release Compose.
    Operators may configure an external daemon; CI may keep an optional,
    clearly separated ClamAV integration job proving that optional backend.
- Reverses/supersedes: `docs/IMPLEMENTATION_PLAN.md` §1.1 item 6, §2.1
  ReportLab/ClamAV assumptions, §2.2 malware scanning, §7, §9, §11.2 S12/S22/S23
  and ADRs 0017 (PDF/format scope), 0024 (PDF revision output), 0032/0033
  (bundled ClamAV assumptions). Existing `schedule_export` and legacy PDF
  records are handled by the phase 1 expand/contract plan (stop writes, retain
  a narrow authorised legacy attachment path, report-only legacy listing,
  later column removal with trigger regression tests).

### 2. Automatic backup retention deletion and secret-key inclusion

Approved: automatic retention deletion of old backup bundles and inclusion of
`secrets/secret_key` in backup bundles. This deliberately reverses ADR 0030
(the backup contract said `backup.sh` never deletes and secrets are not
included), `docs/BACKUP_AND_RECOVERY.md` §1/§2, the `AGENTS.md`/`.roo/rules/01`
rule "never delete/rewrite backups", original plan §2.2 "no delete or prune
logic for backups", and the S24 tests that pinned those statements.

Safety controls that remain mandatory:

- `scripts/backup.sh` (host mode) stays non-destructive and never prunes.
  Automatic retention is only the in-container scheduled maintenance operation
  (a management command/task), never a side effect of taking a backup.
- Retention deletes only complete, integrity-verified bundle sets under the
  configured backup directory, after the new bundle has been created and
  verified. It never deletes the newest verified bundle, an unverified/invalid
  bundle or one without a valid manifest, a pre-migration bundle, anything
  under `BACKUP_EXTRA_PATH`, or any path outside the backup directory; symlinks
  and path traversal are refused. Dry-run/status reporting is mandatory and
  deletion results are logged/status-recorded (no `AuditEvent` with a fabricated
  `project_id`).
- Secret-key inclusion applies when the generated `/data/secrets/secret_key`
  exists (or the operator explicitly points at a key file): it is stored as a
  mode-0600 file, listed explicitly in the manifest with kind and checksum,
  never printed, and restored only with the explicit `--restore-secret`
  opt-in. Bundles are documented as sensitive; `/data/backups` is 0700 and
  offsite copies must be encrypted by the operator. If the key is supplied
  only via environment/operator secret store, the manifest states it was not
  included and the operator backs it up separately. ADR 0030 is marked
  superseded for these specific points; all its other contracts remain.

### 3. Single published web/app port; rule and S22 amendments; local-only data

Approved: publishing exactly one host port for the web/app entry point (default
loopback bind `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}`), with a Traefik overlay
that clears it via `!reset []`. Database, Redis, backend, worker, beat and
importer remain unpublished. Local-only media/database storage and the
bind-mount ownership policy are approved.

- Amends:
  - `docs/SECURITY.md` S22 and `docs/IMPLEMENTATION_PLAN.md` §11.2 S22: exactly
    one published port on the web/app service, loopback default, no ports on
    `db`, `redis`, `backend`, `worker`, `beat` or `importer`, plus the existing
    no-privileged/no-host-network/no-Docker-socket/non-root/read-only/cap-drop
    hardening requirements;
  - original plan §2.2/§12.1/§12.3/§16 (through the supersession marker below);
  - `AGENTS.md` and `.roo/rules/01-phase-protocol.md`: the prohibition is
    narrowed to "never publish db, redis or backend/internal service ports; the
    single approved web/app port and its loopback default are the only
    exception";
  - `AGENTS.md` and `.roo/rules/01-phase-protocol.md` backup rule: "never
    delete/rewrite backups" is narrowed to allow only the approved automated
    retention path in decision 2; host `scripts/backup.sh` remains
    non-destructive.
- Local-only policy: live PostgreSQL data (`DB_DATA_LOCATION`) and media
  (`DATA_LOCATION`) live on local disk (named volume or host bind mount); SMB/NFS
  is not supported for the live database or media directory. Bind-mount
  ownership is explicit: app data directories are owned by the container app
  UID/GID `10001:10001`; PostgreSQL data is owned by the pinned image's
  `postgres` UID/GID (`70:70` in the current image); directories must exist or
  be created by the operator and `create_host_path` behaviour must fail
  clearly. Bootstrap never silently escalates or chowns; it fails with the
  exact ownership/`chown` command to run. The S22/tests/docs cover both named
  volumes and host bind paths.
- The trusted-proxy model (Phase 2) MUST land and its tests pass before any
  published port is enabled.

### 4. PostgreSQL only

Approved: the consolidated target is PostgreSQL-only. The SQLite fallback and
the Appendix A SQLite evaluation option are closed for this target.

- Supersedes the SQLite fallback in ADR 0005 for the consolidated target:
  local tests, CI and production use PostgreSQL; settings/docs/test helpers
  that silently fall back to SQLite are removed or fail closed with a clear
  message. Historical vendor-branched trigger code in already-applied
  migrations may remain for backward compatibility until a deliberate
  migration/cleanup change, but SQLite is no longer a supported/tested target
  and must not be presented as one. Phase 5's queue spike starts from
  PostgreSQL-only assumptions.

### 5. Spike gates decide feasibility, with explicit go/no-go criteria and fallbacks

Approved: where the plan proposes a spike, the spike's documented go/no-go
criteria decide feasibility; the plan defines both criteria and the fallback
path. This applies to the Phase 5 task-queue spike (Procrastinate, with one
`django-tasks` evaluation if needed), the Phase 6 static-export/Next 16 spike,
and the Phase 2 Next.js route-handler peer-address spike.

Each spike is time-boxed, records an ADR with observed evidence, and falls back
without weakening security if any mandatory criterion fails or the timebox
expires:

- Phase 5 no-go keeps Celery/Redis/beat and the existing task contracts.
- Phase 6 no-go keeps the Node frontend as a separate service/image and the
  single published port on the frontend; Phase 7 still applies to the backend
  runtime.
- Phase 2 Node-peer no-go uses the documented interim trust-nothing/loopback
  rule and does not enable a non-loopback published port until Phase 6 removes
  the Node hop or a trusted-proxy path is proven.
- The four P5/P6 outcomes are written into the plan as an explicit topology
  matrix so services, images, ports, Compose files and CI jobs do not bake in
  assumptions broken by a fallback.

### 6. S27+ security-register expansion; consolidation plan supersedes the legacy plan

Approved: expanding the enforced security register beyond S01–S26 with new
S-ids for consolidation controls, and making the consolidation implementation
plan the authoritative plan for this work, superseding
`docs/IMPLEMENTATION_PLAN.md`.

Coordinated changes required (same commit as the corresponding tests):

- `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` carries the canonical
  `## 11.2 Security test register` table (S01–S26 preserved, then new
  S27–S45 added phase by phase) and the new-control mappings;
- `docs/SECURITY.md` carries the identical register table and amended S12 (scan
  modes), S20 (Django proxy duties after Phase 6), S22 (single port) and S23
  (production checks) wording;
- `docs/IMPLEMENTATION_PLAN.md` gets a clear supersession marker at the top and
  in §11.2 pointing at the consolidation plan (historical text retained for
  traceability; scope conflicts resolve in favour of the consolidation plan and
  ADR 0041);
- `scripts/check_register.py` updates its canonical source path/docstrings,
  `EXPECTED_IDS` (extended in lockstep as each new S-id's named tests land),
  validation/error text, and `backend/tests/infra/test_check_register.py`
  self-tests (new IDs accepted, missing/duplicate/unexpected IDs including the
  next unallocated ID rejected, docs drift rejected);
- `AGENTS.md` and `.roo/rules/*` point to the consolidation plan as the
  source of truth during consolidation and record the rule amendments above;
- every new/amended S-id ships named `test_sNN_*` tests in the same change as
  its register row and `EXPECTED_IDS` update so `make check-register` and
  `make ci` stay green.

### 7. Next revision is `v1.0.0-rc2`; legacy tags are immutable

Approved: the next published revision is `v1.0.0-rc2`.

- Existing published tags `phase-15` and `v1.0.0-rc1` remain untouched on
  `deda1b1`; they are never moved, deleted or rewritten (the no-rewrite-history
  rule stands). The release workflow explicitly ignores/excludes the legacy
  tags and does not publish `v1.0.0-rc1` again.
- The consolidation branch starts from the current green `main` head and uses
  a local/annotated baseline tag such as `pre-consolidation`. Phase gates may
  use local phase tags (`consolidation-p3`, etc.); the release candidate tag is
  `v1.0.0-rc2` at Phase 8, and any intermediate published prerelease uses a
  new non-legacy tag (for example `v1.0.0-rc2-p3`) rather than reusing
  `v1.0.0-rc1`.
- README/DEPLOYMENT/release assets reference the new version; `APP_VERSION`
  defaults to the release tag baked at release time. Legacy tag handling is
  recorded in `docs/PROGRESS.md`, `docs/HANDOVER.md` and the release ADR.

### 8. Bootstrap admin: unique generated credentials and forced first password change

Approved: bootstrap-admin credentials are unique per deployment, generated at
setup/first boot, documented in the README by mechanism and location, and the
admin is forced to change the password at first login.

Security framing (binding):

- The literal interpretation "store default passwords in README" would violate
  the `AGENTS.md`/`.roo/rules` no-secrets rule and is NOT implemented. Literal
  generated secrets are NEVER committed to the repository, README, tests or
  release assets.
- Implement the secure equivalent: per-deployment generated bootstrap
  credentials, generated at setup/first boot (unique generated default email
  and a cryptographically random one-time password unless the operator provides
  `BOOTSTRAP_ADMIN_EMAIL`/`BOOTSTRAP_ADMIN_DISPLAY_NAME`/an operator secret
  file), written to a local-only, gitignored/untracked location (for example
  `/data/secrets/bootstrap/admin-credentials.txt`, directory 0700, file 0600)
  or read once from an operator-provided secret file. The password is never
  logged, echoed or placed in Compose/env examples. The README documents the
  variable names, the generation mechanism, and the exact command/location to
  read the one-time generated credentials — not literal secrets. The generated
  credentials file is removed/marked consumed after the first successful
  password change, and bootstrap is idempotent.
- Forced password change flow: add a persisted per-user flag
  (migration, `must_change_password=True` only for bootstrap-created admins),
  expose it read-only in the auth/me payload and OpenAPI/frontend types,
  enforce it server-side in middleware/permissions (every API route except
  `GET /auth/me/`, `POST /auth/password/change/`, logout/session-revoke and
  public auth endpoints returns the 403 `password_change_required` envelope;
  no project/media data is served), add the audit/security event in the same
  transaction (`SecurityEvent`, because `AuditEvent` requires a project id),
  clear the flag + increment the session epoch on successful password change,
  and add a dedicated frontend form/route that redirects there and cannot be
  bypassed. Tests must prove the account is restricted until the password is
  changed, the change lifts the restriction, other roles/sessions are
  unaffected, and no secrets appear in logs/files.

## Rule and document amendments (explicit)

| Source | Amendment |
|---|---|
| ADR 0030 / `docs/BACKUP_AND_RECOVERY.md` | Superseded only where ADR 0030 says bundles never include secrets and backups are never deleted: in-container bundles include the secret key as a mode-0600 manifest entry, and the approved automated retention task may delete verified old whole bundles under the safety controls in decision 2. Host `scripts/backup.sh` remains non-destructive. |
| `docs/SECURITY.md` S12 | Scanner `none` is an explicit, recorded production mode; mandatory image validation/re-encode still applies; `clamav`/`eicar_stub` fail closed when selected; production rejects stub/unknown values. |
| `docs/SECURITY.md` S20 | Retargeted to the Django equivalents once Phase 6 lands (request-id validation, body cap, traversal/header filtering, timeouts); Node proxy tests are replaced atomically. |
| `docs/SECURITY.md` S22 | Exactly one published port on the web/app service (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}`), none on db/redis/backend/worker/beat/importer, plus existing hardening. |
| `docs/SECURITY.md` S23 | Production checks accept `SCAN_BACKEND=none` or `clamav` with explicit `CLAMAV_HOST`, reject `eicar_stub`, evaluate resolved secret files, and honour new roles/loopback/insecure-HTTP/traffic-proxy settings. |
| `AGENTS.md`, `.roo/rules/01-phase-protocol.md` | Source of truth during consolidation is `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` (with `docs/IMPLEMENTATION_PLAN.md` supersession marker); the port rule admits the single approved web/app port; the backup rule admits only the approved automated retention path; PostgreSQL-only target; `v1.0.0-rc2` tag policy. |
| `docs/IMPLEMENTATION_PLAN.md` | Supersession marker; historical §11.2 remains traceable, canonical register moves to the consolidation plan and is mirrored in `docs/SECURITY.md`. |
| `scripts/check_register.py` + self-tests | Canonical path/docstring/`EXPECTED_IDS`/error text updated in lockstep as S27–S45 tests land; self-tests cover the expanded register and fail-closed cases. |
| ADR 0005 | SQLite fallback superseded for the consolidated target (PostgreSQL only). |

## Consequences and risks

- More implementation work is now unblocked, but the reversals require
  atomic, tested changes to rules, security docs, register checker and tests;
  any partial change risks a red `make check-register`/`make ci`. The plan
  therefore stages `EXPECTED_IDS` updates with the first named test for each
  new S-id and requires docs/SECURITY mirroring in the same commit.
- Automatic retention is irreversible. Mitigations: verification gate before
  pruning, never delete newest verified/pre-migration bundles or invalid
  bundles, dry-run/status reporting, path/symlink confinement, host script
  remains non-destructive. Operators must still keep offsite backups.
- Secret-key inclusion makes bundles more sensitive. Mitigations: 0600/0700
  permissions, manifest checksum, explicit restore opt-in, no logging, offsite
  encryption documented, generated-only inclusion semantics.
- Single-port exposure before the trusted-proxy model would allow client-IP
  spoofing; Phase 2 is a hard prerequisite and the port defaults to loopback.
- Optional ClamAV means malware scanning is no longer guaranteed in the default
  deployment. Mitigations: image-only allowlist, mandatory sandboxed
  decode/re-encode, headers, limits, explicit recorded mode; operators who
  need scanning configure the optional external daemon and fail-closed
  behaviour is preserved.
- Spike gates can change the final topology. The plan records a four-outcome
  P5/P6 matrix and keeps Node/Celery/Redis fallbacks so no phase assumes an
  outcome before the spike ADR.
- Forced first-login password change adds a restrictive auth state; tests must
  cover the allow-listed endpoints, all other routes blocked, session/epoch
  behaviour, persistence across restarts, and the frontend redirect. The flag
  must never be exposed as an advisory-only hint.
- No application code, migrations, tests, scripts, Compose files or other docs
  were changed by this ADR; the execution plan carries the implementation steps,
  file paths, tests, migrations, schema regeneration and docs updates.

## Addendum — observed legacy tag refs (2026-12-17)

The accepted decision text above is retained unchanged. The observed repository
refs, local and on `origin`, are `phase-15` → `deda1b1` and `v1.0.0-rc1` →
`12e0902` (not both on `deda1b1`). Both published legacy tags remain untouched
and are never moved, deleted, re-created or rewritten; the next published
revision remains `v1.0.0-rc2`, and the Phase 3A release workflow excludes both
legacy tag names `phase-15` and `v1.0.0-rc1`.

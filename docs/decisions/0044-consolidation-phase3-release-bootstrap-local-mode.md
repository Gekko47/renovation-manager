# ADR 0044 — Consolidation Phase 3A/3B: release pipeline, base images, single port, bootstrap/secret ordering and forced password change

Status: Accepted for implementation (2026-12-18).

Scope: Consolidation Phase 3A (release pipeline, base images, Compose layout and
roles) and Phase 3B (bootstrap, generated credentials, secrets, local mode and
prod-boot verification) under `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and
ADR 0041 decisions 3, 4, 6, 7 and 8. Adds S32–S36 to the security register and
amends S22/S23.

## Decisions

1. **Release workflow and tags (ADR 0041 decision 7).**
   - `.github/workflows/release.yml` triggers on `v*.*.*` tag pushes and manual
     `workflow_dispatch`; it explicitly excludes the immutable legacy tags
     `phase-15` and `v1.0.0-rc1` on both paths. The next published revision is
     `v1.0.0-rc2`; no `latest`/`release` moving tag is published. Only a tag
     push may push/sign/upload/create a release; `workflow_dispatch` requires an
     explicit validated `version` input (default `v1.0.0-rc2`) and is dry-run
     only (validate + render, no push, sign, upload or release creation).
   - CI calls Makefile wrappers only (`release-validate`, `release-login`,
     `release-build`, `release-scan`, `release-push`, `release-sign`,
     `release-verify`, `release-upload`, `release-dry-run`) which delegate to
     `scripts/release.sh`; `scripts/release.py` provides deterministic tag
     validation, artifact rendering and keyless cosign verification helpers.
     Every wrapper validates the version at the top (`v\d+\.\d+\.\d+` with an
     optional pre-release suffix, never the legacy tags), so a direct
     `make release-push RELEASE_VERSION=phase-15` (or `v1.0.0-rc1`) fails in the
     script, not only in the workflow condition.
   - Order: authenticated GHCR login (`release-login`; token read from env and
     piped via `--password-stdin`, never printed, wired before push) -> single
     buildx build (`--load --iidfile`; image ID recorded in `build-evidence.env`)
     -> Trivy scan of that exact image ID + allowlist gate (`CI` fail-closed;
     evidence in `scan-evidence.env`) -> push without rebuilding, refusing unless
     scan evidence matches the pushed digests (recorded in `digests.env`) ->
     attach CycloneDX SBOM and SLSA provenance to the pushed digest (fail closed
     in release mode, local mode warns/skips) -> keyless cosign sign and verify
     by digest, pinned to the expected GitHub Actions certificate
     identity/issuer; `release.sh verify` parses the `release.py` JSON result
     and requires `status=verified` with `by_digest=true` in release mode (any
     other, malformed or skipped result fails closed; release mode also fails on
     missing tool, non-digest ref, unauthorized identity or timeout, while local
     mode accepts only a clean `skipped` result when `release.py` exits 0) ->
     render/upload `compose.yaml` + minimal `.env.example` + `README.md`. Raw
     scanner report dirs (`security-reports/release/.raw-*`) are trap-removed on
     every exit path, including scan failure; only sanitized
     summaries/findings/SBOM artifacts are uploaded, never raw scanner output or
     push logs.
   - Actions are pinned (`actions/checkout@v6`, `astral-sh/setup-uv@v6`
     0.13.15, `actions/setup-node@v4` 24.24.0, pinned cosign installer).
     External CI-only services (GHCR, Sigstore, Trivy DB) are documented; no
     application telemetry or third-party calls are added.

2. **Base images and supply chain (S35/S36).**
   - Debian 13 (`trixie`) tags were verified available for the pinned
     interpreters and digest-pinned in both Dockerfiles:
     `python:3.13.18-slim-trixie@sha256:168d3a5d…`,
     `node:24.24.0-trixie-slim@sha256:dba4ec11…`; the uv builder image is
     also digest-pinned. `apt-get update && apt-get upgrade -y` is retained.
   - OCI labels (`org.opencontainers.image.title/description/version/revision/
     source/licenses`) are set in both runtime images; `APP_VERSION` defaults to
     `v1.0.0-rc2`.
   - Third-party Compose images are digest-pinned (`postgres:17.4-alpine@…`,
     `redis:7.4.2-alpine@…`, `axllent/mailpit:v1.27.1@…`). Dependabot covers
     `github-actions`, `docker`, `npm` and `uv`.
   - Measured Trivy 0.77.0 result on the built trixie images (observed
     2026-12-18): 0 critical, 13 unique high findings with no fixed Debian 13
     package (ncurses/libtinfo6, libsqlite3-0, libsystemd0/libudev1, libacl1,
     util-linux packages, dpkg, perl-base). They are narrowly allowlisted in
     `docs/security-allowlist.md` with reasons and 2027-01-15 review date;
     the previous bookworm allowlist rows were replaced by this measured set.
     `apt-get upgrade` is not removed without a new measured result.

3. **Compose layout, single published port and storage (ADR 0041 decision 3, S22).**
   - `compose.yaml` is the image-only release file. Build contexts live in
     `compose.build.yaml` (layered by dev/test/e2e/CI). `compose.traefik.yaml`
     clears the published port with `ports: !reset []`, joins only `frontend`
     to the external `proxy` network, pins the proxy trusted hop
     (`TRAEFIK_TRUSTED_PROXY_CIDRS` default `172.29.0.0/24`), carries a
     security-headers middleware example and documents the proxy body limit.
     Compose >= 2.24 is required for `!reset`/`!override`.
   - Exactly one published port exists on the web entry point (`frontend` at
     Phase 3): `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000`. `db`, `redis`,
     `backend`, `worker`, `beat` and `importer` publish nothing.
   - Local-disk storage only (no SMB/NFS): long-syntax bind mounts with
     `create_host_path: false` for `${DATA_LOCATION:-./data}:/data` and
     `${DB_DATA_LOCATION:-./postgres}:/var/lib/postgresql/data`. The operator
     runs the documented one-time `mkdir -p` + `chown 10001:10001` /
     `chown 70:70` prep (README/DEPLOYMENT); bootstrap fails with the exact
     command and never auto-chowns or escalates. `/data/` and `/postgres/` are
     gitignored. Dev/test/e2e overrides use named volumes so local stacks need
     no host ownership.
   - Pinned private/egress subnets (`172.30.0.0/24`, `172.31.0.0/24`, both
     overridable) give a non-wildcard trusted hop: `backend` trusts only
     `${BACKEND_TRUSTED_PROXY_CIDRS:-172.30.0.0/24}`; the direct edge
     `frontend` defaults to trust-nothing and never forwards inbound
     `X-Forwarded-*`.
   - The `worker-imports` service/role is renamed `importer`;
     `MEDIA_EXEMPT_ROLES = {"beat", "importer"}` and `app` is a recognised
     media-using role. Worker, beat and importer wait on the backend healthcheck
     and still run their own production checks.

4. **Secret resolution and first-boot ordering (ADR 0041 decision 8, S33).**
   - `config/env.py` resolves secrets from `<NAME>` or a validated `<NAME>_FILE`
     (regular, readable, non-empty, 0600; missing/unreadable/empty/insecure
     fails closed naming only variable and path; read once and cached; env wins;
     unset/empty variable means absent; never logged).
   - Entrypoint order in production for `backend`/`app` when
     `RUN_BOOTSTRAP=true` (Compose default true on backend, false on
     worker/beat/importer): (1) `python -m apps.core.bootstrap_preflight`
     resolves `DJANGO_SECRET_KEY` (env) -> `DJANGO_SECRET_KEY_FILE` (validated)
     -> generates `/data/secrets/secret_key` (dir 0700, file 0600, atomic
     `O_CREAT|O_EXCL`, never overwritten), creates `/data/{media,backups,secrets}`
     (secrets 0700) and the media marker before any settings/production check;
     (2) `manage.py bootstrap --noinput` (command lives in
     `apps/accounts/management/commands/bootstrap.py` because layer 0 `core`
     cannot import layer 1 `accounts`; DB wait, PostgreSQL advisory lock,
     dirs/marker with chown advice, pending-migration detection, optional
     pre-migration backup hook, migrations, bootstrap admin);
     (3) `manage.py check --tag production --fail-level ERROR`; (4) exec.
     Worker/beat/importer never run bootstrap even if `RUN_BOOTSTRAP=true` is
     set (logged and ignored); they use a mounted generated key file or their
     explicit `IMPORTER_SECRET_KEY` and always run their own checks. Profile-off
     rendering never requires `IMPORTER_SECRET_KEY`.
   - `BOOTSTRAP_PREMIGRATE_BACKUP` defaults false in Phase 3B; an explicit
     true fails closed when pending migrations would run without the Phase 4B
     `backup_bundle` command.

5. **Bootstrap admin and forced first password change (S32).**
   - With zero users, `bootstrap` creates a unique per-deployment admin:
     generated `owner-<hex>@bootstrap.invalid` unless `BOOTSTRAP_ADMIN_EMAIL`,
     display name `BOOTSTRAP_ADMIN_DISPLAY_NAME` or `Owner`, and a
     cryptographically random one-time password unless
     `BOOTSTRAP_ADMIN_PASSWORD_FILE` (0600, validated) is supplied. Generated
     credentials are written atomically to
     `BOOTSTRAP_ADMIN_CREDENTIALS_FILE` (default
     `/data/secrets/bootstrap/admin-credentials.txt`, dir 0700/file 0600,
     `O_CREAT|O_EXCL`, never overwritten, never logged) with email, display
     name, password, created_at and a first-login-change notice. Idempotent when
     users exist (no regeneration/overwrite). A `SecurityEvent`
     (`bootstrap_admin_created`) is recorded — never `AuditEvent` (no project
     id). There is no unauthenticated setup endpoint.
   - `User.must_change_password` (migration `accounts/0003`) is set only for the
     bootstrap admin; the `SecurityEvent` choice migration is `accounts/0004`.
     `MeSerializer` exposes `must_change_password` read-only.
     `PasswordChangeRequiredMiddleware` (after session/auth) returns the 403
     `password_change_required` envelope for every API route except
     `GET /api/v1/auth/me/`, `POST /api/v1/auth/password/change/`,
     `POST /api/v1/auth/logout/`, `POST /api/v1/auth/sessions/revoke-all/`, the
     public auth endpoints, both slash and no-slash health paths
     (`GET /api/v1/health/live`, `GET /api/v1/health/live/`,
     `GET /api/v1/health/ready`, `GET /api/v1/health/ready/`) and the public
     invitation endpoints (`GET /api/v1/invitations/<token>/` and
     `POST /api/v1/invitations/<token>/accept/`); no project/media/audit data is
     served. Short-circuited 401/403 envelopes (session and forced-change
     middleware) carry the validated or generated request id in the body and in
     the `X-Request-ID` header, matching the normal error envelope.
   - `change_password` clears the flag, increments the session epoch and records
     `password_changed` in the same transaction, then consumes (unlinks) the
     generated credentials file only when it matches that admin's email.
   - Frontend adds `/change-password` (current/new/confirm form, accessible
     labels, 360 px, error envelope handling); `AuthGuard`/login/MFA redirect
     there and never render the app shell while the flag is true; success
     refetches `me` and redirects to validated `next` or `/projects`.

6. **Local mode, origins, hosts and CSRF (S34).**
   - `ALLOW_INSECURE_HTTP` defaults false; when true it is logged as a warning
     and permits http `PUBLIC_APP_URL`/origins and non-secure cookies;
     production cookie/HSTS settings follow the flag. `TRUSTED_ORIGINS`
     requires a scheme and maps to `CSRF_TRUSTED_ORIGINS`;
     `CSRF_TRUSTED_ORIGINS`/`TRUSTED_ORIGINS` must be non-empty, scheme-qualified
     and wildcard-free (https unless explicit insecure mode). Production
     `ALLOWED_HOSTS` never accepts wildcards (E003); E004/E007/E008/E009/E013
     enforce all of this and `make check-production` additionally exercises a
     0600 `DJANGO_SECRET_KEY_FILE` and explicit local/custom-port insecure mode.

7. **Registration and verification (S32–S36).**
   - Canonical plan §11.2 and `docs/SECURITY.md` contain identical S32–S36 rows
     and amended S22/S23 wording; `scripts/check_register.py` expects S01–S36
     and self-tests reject S37/S38 as the next unallocated ids. Named tests:
     `test_s32_*` (bootstrap/password change), `test_s33_*` (secret
     resolution/preflight), `test_s34_*` (loopback/insecure/origins),
     `test_s35_*` (release supply chain static/mocked),
     `test_s36_*` (base images/allowlist). The permission matrix is extended so
     every actor (owner/editor/builder/viewer/non-member/revoked/expired) is
     restricted to the allowed endpoints and gets 403
     `password_change_required` on every other route until the change succeeds.
   - `scripts/prod_boot.sh` / `make prod-boot` / CI `prod-boot` job verify the
     release compose stack: a unique `COMPOSE_PROJECT_NAME` per run (refuses
     collision, never touches an operator stack) with workdir cleanup; temp
     data/postgres ownership (fails closed with the manual-chown command when
     non-root), generated key and credentials file modes, bootstrap login,
     forced-change 403, credential consumption, health live/ready on the
     published origin, valid image upload vs hostile rejection, negative E013,
     and trusted-proxy assertions: direct untrusted `X-Forwarded-*` from
     `compose exec backend` is stripped and shares one bucket, two clients via
     trusted `frontend`->`backend` CIDRs get distinct throttle buckets, and the
     Traefik overlay chain is asserted.
     Approved local deviation: runtime assertions of `make prod-boot` cannot run
     in the current sandbox because host uid 1000 lacks passwordless sudo to
     chown temp dirs to `10001:10001`/`70:70`; the script is not weakened, the
     static/overlay assertions are covered by the infra/security test suites
     (`make test-infra` 45 passed, `make ci` green), and the CI `prod-boot` job
     (with sudo) is the runtime gate.

## Consequences

- Operators get one published loopback-by-default port, local-disk storage with
  explicit ownership, per-deployment bootstrap credentials (never committed) and
  a forced first password change that blocks all data until completed.
- The release workflow refuses legacy tags via both the workflow condition and
  script-level validation, requires an authenticated GHCR login and explicit
  dispatch version, builds once and pushes the exact scanned digest, attaches
  SBOM/provenance attestations, signs/verifies by digest with fail-closed
  cosign identity pinning, removes raw scanner output on every exit path and
  publishes release assets containing compose/env/README only from tag pushes.
- Debian 13 reduces and reshapes residual advisories; 13 high findings with no
  Debian 13 fix are narrowly allowlisted until 2027-01-15.
- Host provisioning manual steps remain operator work: host ownership prep, DNS/
  TLS/Traefik, offsite encryption, real production verification and tag/release
  publication.

# Blockers

## Consolidation Phase 8 GitHub CI run #32 security fix (ADR 0054, 2026-12-18, committed locally) — GitHub CI re-run unobserved; `security-verify` unobserved; `CVE-2026-137717` and `CVE-2026-146838` no-fix Debian 13 allowlist exceptions require security/owner sign-off
- **Observed CI run #32 (`consolidation`, head `b7cfc1618f9c18ce313caed09a23803f11e96c2d9352b1c3769e72976bcbc0aa`, commit `b7cfc16`, workflow run ID `50408567043`) — failure (real GitHub logs):** all jobs succeeded (`compose-check`, `schema-check`, `test-backend`, `test-frontend`, `lint-typecheck-layers`, `backup-restore`, `e2e`) except `security` (`Run make security`); `security-verify` was skipped (`needs: [security]`) and remains unobserved green. Exact `security` log: `security: result FAIL`; gitleaks 5 high/critical; semgrep 1/0; pip-audit 0; npm-audit 0; trivy-fs 0; SBOMs 0; `trivy-image-app` 295 findings / 56 high-critical; `1 unallowlisted high/critical finding(s): trivy CVE-2026-137717 (high)` for `libgssapi-krb5-2`/`libk5crypto3`/`libkrb5-3`/`libkrb5support0` `1.21.3-5+deb13u2` (`fixed: no fix listed`); `allowlist entries=15 matched=14 unused=1 errors=0`.
- **Root cause:** run #31 (`ebf0d54`) was green with the same packages and Trivy 0.77.0 (54 high/critical, `entries=15 matched=15 unused=0`) when `CVE-2026-137717` was medium and `CVE-2026-146838` (glibc) was high; run #32's fresh Trivy DB reclassified `CVE-2026-137717` medium→high and `CVE-2026-146838` high→medium. ADR 0052 had removed the `CVE-2026-137717` row, leaving the newly high advisory unallowlisted. Not a regression from `012f02e`/`b7cfc16`. Verified `scripts/security_report.py`: unused allowlist rows are warnings only (not `errors`/`violations`; `result=pass` when no errors/violations).
- **Fix (ADR 0054):** added narrow `trivy | CVE-2026-137717 | high` row in `docs/security-allowlist.md` (Debian 13 krb5 packages pulled by `postgresql-client-17`; no fixed Debian 13 package; Kerberos/GSSAPI not configured/exposed; runtime non-root read-only rootfs with `cap_drop: ALL`/`no-new-privileges`; rebuild when Debian publishes a fix; `Added: 2026-12-18`, `Expires: 2027-01-15`) and retained the narrow `CVE-2026-146838` row noting the pair was reclassified between DB updates (unused rows are warnings). Allowlist is 16 entries (15 trivy + 1 gitleaks); either classification matches its row and warns on the other without weakening the gate. Added deterministic `test_security_report_unused_allowlist_entry_is_warning_not_failure`; no gate, scanner, workflow or image weakening.
- **Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`, working tree before local commit):** forced fresh Trivy DB (`UpdatedAt 2026-12-18T19:11:35Z`, `DownloadedAt 2026-12-18T23:32:41Z`); before the fix `CI=1 make security` reproduced run #32 (exit 2, `result FAIL`, unallowlisted `CVE-2026-137717 (high)`, 295 findings / 56 high-critical, `entries=15 matched=14 unused=1 errors=0`); targeted `test_security_report.py` + `test_s36_base_image_hygiene.py` **8 passed**; after the fix `CI=1 make security` exit 0 `result PASS` `entries=16 matched=15 unused=1 errors=0` (`unused=["trivy:CVE-2026-146838"]`, `CVE-2026-137717` high x4 allowlisted, `CVE-2026-146838` medium x2); `make ci` **exit 0** (backend **2173 passed, 2 skipped** in 315.57s, 90.78% overall/98% required paths; frontend 25 files/185 passed, 76.88% lines; register 45/45 ids/427 occurrences; lint/mypy/tsc/layers/schema/compose/check-production/migrations/security clean); `git diff --check` clean.
- **Unobserved:** a new pushed GitHub CI run after this local commit (`security` green and `security-verify`, skipped on run #32, green) remains unobserved — do not claim GitHub CI green; the fix is not pushed. Post-fix `make security` was observed only with the refreshed 19:11 DB; the opposite classification rests on the verified unused-row logic/test and run #31's observed result. Both `CVE-2026-137717` and `CVE-2026-146838` allowlist exceptions **require security/owner sign-off** and review/removal by **2027-01-15** (or sooner when Debian publishes a fix). No push, tag or history rewrite; legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) untouched; `v1.0.0-rc2` not tagged.

## Consolidation Phase 8 GitHub CI run #30 fixes (2026-12-18, uncommitted) — new CI run unobserved; `security-verify` unobserved; new high CVE allowlist exception requires security/owner sign-off
- **Observed CI run #30 (`consolidation`, head `25e3726b7671a71b5c80cbc6d76990ab3131b05b3b9ef2452528ad3b5a76543d`, commit `25e3726`) — failure (verified diagnosis supplied by orchestrator; job IDs/timestamps not fetched in this pass):** three jobs failed — `test-backend` (`test_s22_compose_overrides_render_when_docker_available` rendered `db` bind assertion failed because CI Compose elides `create_host_path: false` to `"bind": {}`; `None is False`), `compose-check` (`make test-infra` failed with `django.db.utils.OperationalError: connection to 127.0.0.1:55432 refused` because `backend/conftest.py` marks every test autouse `django_db` and `config.settings.test` is PostgreSQL-only, while the job had no PostgreSQL service/`DATABASE_URL`), and `security` (fresh Trivy DB reported unallowlisted high `CVE-2026-146838`, Debian 13 glibc `libc6`/`libc-bin 2.41-12+deb13u6`, no fixed Debian 13 package; existing `CVE-2026-137717` row reclassified to medium and reported unused: `allowlist entries=15 matched=14 unused=1`). `security-verify` was skipped because `needs: [security]` failed and remains unobserved until a new run.
- **Fixes (ADR 0052):** `backend/tests/infra/test_compose_render.py` adds shared `_assert_rendered_bind` accepting explicit `false` or elided `{}` and rejecting `true`/unexpected keys (raw-YAML literal assertions unchanged) plus deterministic unit coverage for explicit false, `{}`, `true` and an unexpected key; `.github/workflows/ci.yml` `compose-check` mirrors `test-backend`'s pinned `postgres:17.4-alpine` service, healthcheck, ports and `DATABASE_URL` without weakening `conftest.py`, test settings or tests; `docs/security-allowlist.md` removes the unused `CVE-2026-137717` row and adds a narrow `CVE-2026-146838` high row (`Added: 2026-12-18`, `Expires: 2027-01-15`, total remains 15 = 14 trivy + 1 gitleaks).
- **Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`, uncommitted):** `make test-db-up` ready; targeted `test_compose_render.py` + `test_s36_base_image_hygiene.py` + `test_security_report.py` **19 passed**; `make test-infra` **49 passed**; `make compose-check` OK; `make check-production` exit 0; `make check-register` **45/45 ids, 427 occurrences**; `make layers` 2 kept/0 broken; `make migrations-check` No changes; `make schema-check` exit 0 (0 errors/10 existing enum warnings); `.github/workflows/ci.yml` parsed with PyYAML and `compose-check` services/env equal to `test-backend`; with refreshed Trivy DB (`UpdatedAt 2026-12-18T13:11:18Z`) `CI=1 make security` PASS (`allowlist entries=15 matched=15 unused=0 errors=0`, app image 295 findings/54 high-critical all allowlisted) and `make ci` **exit 0** (backend **2156 passed, 2 skipped**, 90.74% overall/98% required paths; frontend 25 files/185 passed, 76.88% lines; security PASS 15/15); `git diff --check` clean. With the stale local Trivy DB (`UpdatedAt 2026-12-18T07:06:25Z`) `CI=1 make security` failed exit 2 on the old `CVE-2026-137717` classification (`entries=15 matched=14 unused=1`), which is expected stale-cache behaviour; run `trivy image --download-db-only` to refresh.
- **Unobserved:** a new pushed GitHub CI run after these uncommitted fixes (`test-backend`, `compose-check`, `security` green) and CI `security-verify` remain unobserved — do not claim CI security or `security-verify` green; no commit/tag/push performed. New high `CVE-2026-146838` allowlist exception **requires security/owner sign-off** and review/removal by **2027-01-15** (or sooner when Debian publishes a fix). Legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) untouched; `v1.0.0-rc2` not tagged.

## Consolidation Phase 8 (2026-12-18) — release candidate `v1.0.0-rc2` ready for review; no local gate blocked; host firewall/egress probe, `make prod-boot` runtime assertions, `release-scan`, `ci-backup-restore-container` and GitHub CI/release unobserved locally
- **Observed vs unobserved gates are recorded in [`PROGRESS.md`](PROGRESS.md)** (Phase 8 section). Observed exit 0 after the security-review blocking-fix pass: `make test-phase8` (45 passed), `make test-infra` (45 passed), `make typecheck` (mypy 330 files no issues, tsc exit 0), `make lint` (ruff 380 files formatted; eslint 0 errors, 1 pre-existing warning), `make check-register` (45/45 ids, 426 occurrences), `make check-production`, `make compose-check`, `make layers` (2 kept, 0 broken), `make migrations-check`, `make schema-check`, `SECURITY_VERIFY_RELEASE_VERIFY=0 make security-verify` (suites 30 + 55+1 skip + 196 + 127 + 56 + 45; register 45/45/426; runtime docker inspect PASS on the built image; reports OK 3 SBOMs allowlist 15/15; cosign skipped and not claimed), `make ci` (backend 2151 passed/2 skipped, 90.74% overall/98% required paths; frontend 25 files/185 passed, 76.88% lines; security PASS 15/15 allowlist), `make release-validate`, `make release-dry-run` (built `v1.0.0-rc2` image digest `sha256:06d5cc095f88670f50ed630679347f11019f20f2c1f0ce47812f986c223a7778`, rendered `release-artifacts/compose.yaml`; no push/sign/upload), `make check-egress-isolation ARGS='--dry-run'`, shell syntax checks and `git diff --check`. `make e2e` (27 passed, 2.4m; cleanup verified) was observed before the blocking-fix pass and skipped after it because only scripts/workflows/docs/tests changed. Commands not listed as observed must not be claimed.
- **Exact local gate limitations observed at Phase 8:** `make prod-boot` exits 2 with `prod-boot: ERROR: cannot chown /home/gekko/repos/renovation-manager/.prod-boot-c1FDV7/data to 10001:10001; run: sudo chown -R 10001:10001 "..."` (sandbox has no passwordless sudo). `make release-scan` exits 2 (make) after `release: tag v1.0.0-rc2 accepted` — `release.sh scan` exits 1 silently before scan evidence because local Trivy cannot use the Docker engine/socket path in this sandbox; no scan evidence or signature claim is made (`make security` Trivy image scan via `docker save` is the local equivalent and passed with 291 findings/56 high-critical all allowlisted). `make ci-backup-restore-container` was not run (host lacks PostgreSQL 17 client tools). `make check-egress-isolation --confirm` is an operator host firewall probe and was not run locally; `--dry-run` printed `NOT VERIFIED` with no Docker calls. Live GHCR push/sign/cosign verification and GitHub CI/release remain unobserved.
- **Operator host egress isolation (S41) not observed locally as a real host firewall check:** `scripts/check-egress-isolation.sh --dry-run` and the safety/Compose posture/SSRF-primary/probe-classification contracts (`test_s41_*`, mocked sockets, no host firewall privileges) are exercised locally; a real `--confirm` probe requires a host with Docker and the documented `DOCKER-USER`/iptables privileges. NAS/OS hosts may restrict iptables; app-level SSRF checks remain primary. Run `scripts/check-egress-isolation.sh --confirm` on the target host and test DNS forwarding after applying the rules in `docs/NETWORKING.md`.
- **Unchanged sandbox limitations (see earlier entries):** `make prod-boot` runtime assertions need host chown privileges (`sudo` unavailable here); `make release-scan` cannot reach `/var/run/docker.sock` for Trivy image scanning; `make ci-backup-restore-container` needs host PostgreSQL 17 client tools not installed here. The CI jobs (`prod-boot`, `backup-restore`, `security`, `security-verify`, `release.yml`) are the runtime gates.
- **GitHub CI/release unobserved:** no commit, tag or push was performed (per orchestrator-review instructions), including no `v1.0.0-rc2` tag creation. Legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched. Recommended tag policy: after review and observed green gates, create a new tag `v1.0.0-rc2` on the verified commit and push it; never move, delete, re-create or rewrite the legacy tags; the release workflow excludes both by name and runs `make release-verify` (cosign by digest) before uploading release assets.
- **Release-candidate state:** this working tree is the Phase 8 release-candidate tree for `v1.0.0-rc2`; readiness for review/commit is recorded in `docs/PROGRESS.md`. No secrets, real hostnames or telemetry were added.

## Consolidation Phase 7 (2026-12-18) — no open local blockers; `make prod-boot` runtime assertions, `ci-backup-restore-container`, `release-scan` and GitHub CI unobserved locally
- **Observed local gates (after security-review blocking-fix pass):**
  PostgreSQL-backed `make ci` exit 0 (backend **2142 passed, 2 skipped** in
  578.96s, coverage **90.74% overall** and required paths **98%**; frontend
  **25 files / 185 passed**, **76.88% lines**; ruff 379 files formatted, mypy
  330 files no issues, tsc clean, eslint 0 errors/1 warning; `make layers`
  2 kept/0 broken; `schema-check` 0 errors/10 existing enum warnings;
  `migrations-check` no changes; `compose-check` OK; `check-register` **44/44
  ids, 421 named occurrences**; `check-production` exit 0; `security` PASS with
  **15/15 allowlist entries matched**, 0 unused/errors — gitleaks 5 findings all
  allowlisted, app image 291 findings / 56 high-critical all allowlisted; no
  new allowlist row). Also observed: `make test-phase7` **179 passed, 1
  deselected** (51.24s); `make test-infra` **45 passed** (4.94s); `make e2e`
  exit 0 (**27 Playwright tests passed**, 2.4m; combined runner stack healthy,
  cleanup removed containers and `renovation-manager_private`); `bash -n
  scripts/*.sh` OK; `git diff --check` clean.
- **Security-review blocking fixes verified locally:** S40 shared-anchor
  secret separation (main key only in `x-backend-env`; importer key only on
  `importer`; importer blanks the main key; role-scoped settings resolution;
  static + real profile-off `docker compose config` tests); `prod_boot.sh`
  inspect output parsed via file argument (`$WORKDIR/app-inspect.json`) with
  static regression assertions; runner requested-shutdown exits 1 on SIGKILL
  escalation, 0 on clean grace exit, internal grace 55s under Compose 60s,
  with unit + real subprocess escalation/spawn-failure tests; backup docs
  default `app` with legacy `backend` alias; stale wording and SECURITY
  separator fixed. `docs/PROGRESS.md` records exact counts.
- **Gitleaks note:** the first Phase 7 `make ci` failed in `security` on two
  hardcoded test secret literals in
  `backend/tests/security/test_phase7_s40_importer_isolation.py` (lines 19–20).
  Replaced them with runtime SHA-256-derived constants; re-ran `make security`
  and `make ci`: `security: result PASS` with the same 15-entry allowlist
  (15 matched, 0 unused, 0 errors) and no allowlist change.
- **What is unobserved locally — `make prod-boot` runtime assertions:** the
  target was attempted and fails closed in this sandbox at
  `prod-boot: ERROR: cannot chown /home/gekko/repos/renovation-manager/.prod-boot-qt85za/data to 10001:10001`
  because the host user (uid 1000) lacks passwordless sudo (host chown
  privilege limitation; ADR 0044 Decision 7, Phase 3 entry above). The Phase 7
  additions to `scripts/prod_boot.sh` (`docker inspect` non-root/read-only/
  cap-drop/init/port/Docker-socket assertions and the default-worker-child
  kill/restart/readiness check) are covered statically by `test_s39_*` and
  targeted tests, but live execution requires `sudo make prod-boot` or the CI
  `prod-boot` job on a runner with sudo. Not claimed green.
- **What is unobserved locally — `make ci-backup-restore-container`:** unchanged
  from Phase 4 — the in-container restore drill needs Docker plus host
  `psql`/`pg_dump`/`pg_restore` binaries the sandbox does not provide; the CI
  `backup-restore` job remains the place it runs.
- **What is unobserved locally — `make release-scan`:** unchanged from Phase 3 —
  local Trivy cannot reach `/var/run/docker.sock` in this sandbox; `make
  security` and the CI `security` job cover the image scan/allowlist checks.
- **What is unobserved — GitHub CI/release workflow:** no commit, tag or push
  was performed (per orchestrator-review instructions), so GitHub CI has not
  been observed for this Phase 7 tree, including the combined runner rebuild,
  Compose healthchecks, inf/security suites, e2e single-origin stack, and the
  CI `prod-boot`/`backup-restore` jobs. Do not claim GitHub-green for Phase 7.
- **Operator notes:** `app` now runs both Gunicorn and the `default`
  Procrastinate worker under `backend/runner.py` (fail-together; `init: true`;
  60s Compose stop grace with 55s internal runner grace; `mem_limit: 1g`); the
  optional `importer` profile requires a strong separate `IMPORTER_SECRET_KEY`
  or 0600 `IMPORTER_SECRET_KEY_FILE` before start (`core.E002`), and
  profile-off rendering needs no importer key. `app` never receives the importer
  key and `importer` never receives the main app key.
  See `docs/HANDOVER.md` §10b and `docs/OPERATIONS.md` §Consolidation Phase 7
  operations notes.
- **Unchanged prior sandbox limitations/legacy tags:** legacy tags `phase-15`
  (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) were not touched. The Phase 7
  working-tree changes exist only locally until the orchestrator commits them.

## Consolidation Phase 5 (2026-12-18) — no open local blockers; fresh container build, queue-container CI and GitHub CI unobserved locally
- **Observed local gates:** PostgreSQL-backed `make ci` exit 0 (backend 2080
  passed/2 skipped, coverage 90.93% overall, required paths 98%; frontend 26
  files/195 passed, 77.5% lines; lint/typecheck/layers 2 kept/schema-check/
  migrations-check/compose-check/check-register 40/40 with 374 occurrences/
  check-production/security PASS with 14/14 allowlist matched),
  `make test-phase5` 247 passed, `make test-queue` 21 passed, `make test-infra`
  45 passed (re-run after the `scripts/e2e.sh` fix), `make check-register` 40/40,
  plus migrations/layers/schema/compose/production checks. `make e2e` first failed
  (`compose up -d --build` exit 2; `renovation-manager-backend-1 is unhealthy`
  because `/api/v1/health/ready` returns 503 while migrations are pending and
  worker/importer/frontend wait on `backend: service_healthy`) and passed after
  the migration-before-stack fix in `scripts/e2e.sh` (21 passed, 3.6m). No local
  gate is blocked.
- **What is unobserved locally — `make ci-backup-restore-container`:** unchanged
  from Phase 4 — the in-container restore drill needs Docker plus host
  `psql`/`pg_dump`/`pg_restore` binaries the sandbox does not provide; the CI
  `backup-restore` job remains the place it runs.
- **What is unobserved locally — `make prod-boot` runtime assertions:** unchanged
  — host chown privileges block the runtime assertions (Phase 3 entry above /
  ADR 0044 Decision 7).
- **What is unobserved locally — `make release-scan`:** unchanged — Trivy cannot
  reach `/var/run/docker.sock` in this sandbox.
- **What is unobserved — GitHub CI:** no commit, tag or push was performed (per
  orchestrator-review instructions), so GitHub CI has not been observed,
  including the fresh Docker build without Redis/Celery, the Compose
  worker/importer healthchecks, the CI integration queue-isolation run and the
  `make test-queue` step. Do not claim GitHub-green for Phase 5.
- **Unchanged prior sandbox limitations:** `make prod-boot` and `make
  release-scan` blockers as recorded in Phase 3/4; legacy tags `phase-15`
  (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) were not touched. The Redis service
  removal exists only in the working tree until the orchestrator commits.
- **Gitleaks note:** `make ci` security reported 4 gitleaks findings, all matched
  by the existing 14-entry allowlist (0 unused, 0 errors); no new allowlist
  entry was required.
- **Operator action:** for a Phase 5 GO upgrade, stop the legacy Celery
  worker/importer/beat services and drain in-flight jobs, take and verify a
  backup (`backup_bundle`/`backup_verify`), run `migrate` (applies the 47
  Procrastinate migrations plus `core/0002_workerheartbeat`,
  `core/0003_cache_table` and `media/0003`), start `worker` and the optional
  `importer`, then confirm `manage.py worker_heartbeat --queue default --max-age
  900` exits 0. Pending email links issued before the upgrade are invalidated
  because tokens are re-derived from `SECRET_KEY` + nonce (legacy blank nonce
  fails closed), so re-send as needed. See `docs/HANDOVER.md` §10a and
  `docs/OPERATIONS.md` §3.

## Consolidation Phase 4 (2026-12-18) — no open local blockers; in-container CI restore step and GitHub CI unobserved locally
- **Observed local gates:** PostgreSQL-backed `make ci` exit 0 (backend 2051
  passed/2 skipped, coverage 90.79% overall; frontend 26 files/195 passed; lint/
  typecheck/layers 2 kept/schema-check/migrations-check/compose-check/
  check-register 39/39 with 351 occurrences/check-production/security PASS with
  14/14 allowlist matched), `make test-phase4` 37 passed, `make test-s24` 27
  passed/1 skipped, `make test-infra` 45 passed, `make check-register` 39/39,
  plus migrations/layers/schema/compose/production checks. No local gate is
  blocked.
- **What is unobserved locally — `make ci-backup-restore-container`:** the script
  `scripts/in_container_backup_restore_test.sh` was not executed on this host
  because `psql`/`pg_dump`/`pg_restore` are not installed outside containers. The
  script is bash-syntax checked, and the backup/verify/restore contracts are
  covered by the fake-pg-tool unit tests (`test_s43_*`, `test_s44_*`,
  `test_s45_*`); the GitHub CI `backup-restore` job runs this target against
  PostgreSQL 17 in the runtime image, and is the runtime gate for the in-container
  restore into a fresh stack (row counts/media checksums/audit triggers/secret
  opt-in).
- **What is unobserved locally — real-PostgreSQL S24 test:** `make test-s24`
  skipped 1 opt-in test (`test_s24_real_postgres_backup_and_restore_test_when_enabled`)
  because `S24_REAL_POSTGRES_RESTORE=1` was not set in this run; CI sets it in
  the `backup-restore` job. This is not a failure.
- **What is unobserved locally — `make e2e`:** not run because Phase 4 has no
  user-visible frontend/API change (maintenance mode is an operator flag; no UI
  changes).
- **What is unobserved — GitHub CI:** no commit, tag or push was performed (per
  orchestrator-review instructions), so GitHub CI (including the new in-container
  restore step) has not been observed. Do not claim GitHub-green for Phase 4.
- **Unchanged prior sandbox limitations:** `make prod-boot` runtime assertions
  remain blocked by host chown privileges (Phase 3 entry above / ADR 0044
  Decision 7); `make release-scan` remains unobservable locally (Trivy cannot
  reach `/var/run/docker.sock`); legacy tags `phase-15` (`deda1b1`) and
  `v1.0.0-rc1` (`12e0902`) were not touched.
- **Gitleaks note:** `make ci` security reported 4 gitleaks findings, all matched
  by the existing 14-entry allowlist (0 unused, 0 errors); no new allowlist
  entry was required.
- **Operator action:** run the CI `backup-restore` job (or
  `make ci-backup-restore-container` in an environment with PostgreSQL 17 client
  tools) and observe GitHub CI after the orchestrator commits/pushes.

## Consolidation Phase 3 (2026-12-18) — local `make prod-boot` runtime assertions blocked by host chown privilege (approved deviation, ADR 0044 Decision 7); GitHub CI/release unobserved
- **What:** `make prod-boot` (`scripts/prod_boot.sh`) fails closed in this sandbox at
  `prod-boot: ERROR: cannot chown /home/gekko/repos/renovation-manager/.prod-boot-…/data to 10001:10001`
  because the host user (uid 1000) lacks passwordless sudo; the release bind mounts require
  `10001:10001` (`/data`) and `70:70` (`/var/lib/postgresql/data`) as documented in
  `README.md`/`docs/DEPLOYMENT.md`/`docs/HANDOVER.md`. The script does not bypass ownership
  checks and prints the exact manual `sudo chown -R …` command.
- **Impact:** the live release-stack verification (health, generated credentials/secret key
  modes, bootstrap login + forced change, 403 restriction, upload accept/reject, negative E013,
  trusted-proxy spoof/throttle assertions and Traefik overlay chain) has not been observed
  locally. Its static/unit coverage is green (`test_s32_*`–`test_s36_*`, `test_s23_*`,
  `test_s35_*` 13 tests, `make ci` backend 2015 passed/2 skipped at 92.99%, `make test-infra`
  45 passed, `make e2e` 21 passed (2.1m)), and the new CI `prod-boot` job
  (main/schedule/dispatch) runs the full script on a runner with sudo.
- **Approved deviation:** ADR 0044 Decision 7 records that the runtime `prod-boot` assertions
  (including direct untrusted `X-Forwarded-*` stripped/single bucket, two clients via trusted
  `frontend`→`backend` CIDRs getting distinct buckets, and the Traefik overlay chain) cannot run
  in this sandbox; the static/overlay assertions are covered by the infra/security test suites
  (`make test-infra` 45 passed, `make ci` green) and the script was not weakened. The CI
  `prod-boot` job is the runtime gate.
- **Workaround / operator action:** run `sudo make prod-boot` (or run as root / on a host where
  the operator can chown the temp dirs, or in GitHub CI). No product change is required.
- **Release scan/push/sign:** `make release-scan` cannot run in this sandbox because local Trivy
  cannot reach `/var/run/docker.sock`; measured via `docker save` + `trivy image --input`
  (0 critical, 13 unique high, allowlist matches) and `make ci` `security` PASS. Local buildx is
  unavailable (classic builder), so GHCR push with digest-bound provenance/SBOM attestations and
  keyless cosign signing are exercised only by `.github/workflows/release.yml` in CI. `make
  release-validate` and `make release-dry-run` passed locally (tag `v1.0.0-rc2`; dry-run built
  the frontend image and rendered `release-artifacts/compose.yaml`).
- **Unobserved:** GitHub CI and the GitHub release workflow have not run (no commit/tag/push per
  orchestrator-review instructions). Legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1`
  (`12e0902`) were not touched. Do not claim a live `prod-boot`, registry pull, signature or
  GitHub-green result that was not observed.

## Consolidation Phase 1 (2026-12-18) — no open local blockers; GitHub CI not observed (not pushed)
- Local Phase 1 gates passed on branch `consolidation` (base commit `2027921`; changes left uncommitted for orchestrator review): PostgreSQL-backed `make ci` exit 0, `make e2e` 20 passed, `make test-infra` 27 passed, `make check-register` 30/30/251, `make check-production` exit 0 for both accepted scan modes, schema/migrations/compose/layers checks clean. Before `make e2e` was green, baseline Playwright selectors stale from the ADR 0040 rooms-first UI were corrected (`a-media`, `a-requirements`, `a-suppliers`, `a-purchasing`, `auth`, `a-visits`) and a capture query-param supplier-prefill bug was fixed in `capture.tsx` with a unit regression test; no assertions or gates were weakened.
- Unobserved: GitHub CI has not run for Phase 1 because no commit, tag or push was performed (per orchestrator-review instructions). External production `clamav` backend verification remains operator work only if scanning is enabled (see Optional ClamAV section). No local gate is blocked.

## RESOLVED 2026-12-17 (governance) — legacy tag/release decision and PostgreSQL-only target (ADR 0041)
- **Tag/release decision resolved (ADR 0041 decision 7):** next published revision is `v1.0.0-rc2` (Phase 8). Legacy published tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`; observed local and remote refs) remain untouched; never move, delete, re-create or rewrite them or git history. The consolidation branch starts from the current green `main` head with local/annotated baseline tag `pre-consolidation`; intermediate phase gates may use local `consolidation-pN` or new prerelease names (for example `v1.0.0-rc2-p3`), never reusing `v1.0.0-rc1`. Release workflow must exclude both legacy tags by name (legacy tag handling recorded in `docs/PROGRESS.md`, `docs/HANDOVER.md` and the release ADR).
- **SQLite fallback closed (ADR 0041 decision 4):** PostgreSQL-only target; ADR 0005 fallback superseded for consolidation; `make test-db-up` starts the pinned local PostgreSQL test database (`postgres:17.4-alpine`, `127.0.0.1:55432`, database `renovation_test`) and `config.settings.test` fails closed with the exact `make test-db-up` command/URL message when no PostgreSQL connection is configured (implemented in Phase 0). Historical vendor-branched trigger migrations may remain until deliberate cleanup. Real `DB_MODE=compose` backup/restore integration remains an operator/unobserved item below; ClamAV is optional and not bundled (ADR 0042).

## RESOLVED 2026-12-16 — Phase 15 security scanner release blockers (image CVEs + DRF advisories)
- Image findings: refreshed `backend/Dockerfile` to `python:3.13.18-slim-bookworm` and `frontend/Dockerfile` to `node:24.24.0-bookworm-slim` (exact pins; Node 24 major/minor unchanged, CI `actions/setup-node` updated consistently to 24.24.0), applied Debian security upgrades at build time, removed unused runtime pip/ensurepip (backend) and npm/corepack (frontend runtime), and added Dockerfile `HEALTHCHECK`s (clears low Trivy `DS-0026`; Compose healthchecks unchanged). After `make build-images`, `CI=1 make security` passed locally: backend image 251 findings (17 high/critical occurrences across 13 distinct advisories), frontend image 213 findings (10 high/critical occurrences across 7 distinct advisories), down from 76/50 and 96/73 high/critical before. All 13 residual high/critical advisories are Debian 12 packages with Trivy `fixed: no fix listed`; each has its own narrow allowlist row (specific CVE id, package/image scope, mitigation reason, expiry 2027-01-15) rather than a wildcard/blanket image entry.
- Dependency findings: `djangorestframework` upgraded 3.16.1 → 3.18.3 (`backend/pyproject.toml` + `backend/uv.lock`); `pip-audit` and Trivy filesystem scans now report 0 findings and all 8 DRF allowlist rows were removed. OpenAPI/frontend types regenerated via `make schema` (`backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`) with one added read-only `default: true` on `is_exclusive`.
- Observed locally 2026-12-16: `make ci` exit 0 (latest after final-review fixes: backend 1880 passed, 8 skipped, 94.34% overall / 99% required-path coverage; frontend 187 passed, 76.9% lines; register 26/26 with 236 occurrences; lint/typecheck/layers/schema-check/compose-check/check-register/check-production/migrations-check/security all clean), `make build-images` exit 0, `CI=1 make security` PASS with 14/14 allowlist entries matched and 0 unused/errors. GitHub CI is NOT claimed green.

## RESOLVED 2026-12-17 — Phase 15 GitHub CI run #21/#23 failures fixed; run #25 green (remaining operator checks below)
- What: `main` and lightweight tags `phase-15` (`deda1b1`) and `v1.0.0-rc1`
  (`12e0902`; observed refs) were pushed. GitHub CI run #21 (`49938703249`, head `deda1b1`) observed **failure** on 3
  test-only issues (`compose-check`/`test-backend` Compose rendered-bind assertion; `e2e`
  axe-sweep alert locator); fixed in `9e52df7` (ADR 0039). Run #23 (`49945832124`, head
  `9e52df7`) observed 8/9 jobs success with `e2e` failing at test 15's owner `signIn` from
  the test-stack cumulative anonymous `60/min` throttle (local Redis MONITOR: 89 anonymous
  requests, 55/60s peak; faster CI crossed 60); fixed test-only (`anon` 6000/min, production
  pinned) in `2d88a58`. **Run #25 (`50029838239`, head `2d88a58`, completed
  `2026-12-17T10:22:26Z`) observed SUCCESS with all 9 jobs success**, and scheduled run #24
  (`50020232244`, head `9e52df7`) also succeeded all 9 jobs. Local fresh-clone verification
  from `ae7e862` passed earlier (exit 0; 20 Playwright tests in 2.2m; cleanup verified;
  log `/home/gekko/fresh-clone-phase15-20261216/fresh_clone_test.log`).
- Impact: CI workflow is observed green on `main` head `2d88a58`; observed legacy tags
  are `phase-15` → `deda1b1` and `v1.0.0-rc1` → `12e0902` (both left untouched; ADR 0041
  decision 7 resolves the operator decision as next published revision `v1.0.0-rc2`). Real `DB_MODE=compose`
  backup/restore integration remains
  unobserved/open; fresh-clone verification has not been re-run on `2d88a58`. The 13
  residual Debian 12 high/critical advisories remain narrowly allowlisted to 2027-01-15.
- Workaround / operator action: no legacy-tag action (both tags stay untouched; next
  revision `v1.0.0-rc2` per ADR 0041 decision 7);
  run real `DB_MODE=compose` backup/restore integration and (only if scanning is desired) verify an external ClamAV
  scanner; optionally re-run `scripts/fresh_clone_test.sh` on `2d88a58`. Never claim CI
  green for a run not actually observed.

## RESOLVED 2026-12-13 — Docker daemon access + full build/up/curl verification PASS
- Host `/etc/group` now lists `gekko` in `docker` (`docker:x:129:gekko`), but the long-lived host session predates the addition (`id`/`groups` via host-spawn still show no `docker`). Plain `docker info` still exits 1 `permission denied ... unix:///var/run/docker.sock` (socket `srw-rw---- root:docker`); `sudo -n` still requires a password. Working access: `host-spawn sg docker -c 'docker info'` exit 0 (server 29.1.3, Linux Mint 22.3). The gitignored local shim `.tools/bin/docker` was updated to `host-spawn sg docker -c "exec docker ..."` (not committed) so `make up/down/ci` work unchanged in the Flatpak sandbox. A fresh login would make plain `docker` work without `sg`.
- Evidence (2026-12-13): `docker --version` 29.1.3 exit 0; `docker compose version` v5.8.1 exit 0; `docker info` (via shim) exit 0. `docker compose -f compose.yaml -f compose.dev.yaml config` exit 0; base-only config publishes NO ports; dev ports all `127.0.0.1`. `docker compose build` exit 0 (backend + frontend). Stack up: all six services (db, redis, backend, worker, beat, frontend) + mailpit up/healthy, logs clean. Curl: `http://127.0.0.1:3000/healthz` → 200 `{"status":"ok"}`; `http://127.0.0.1:8000/api/v1/health/ready` → 200 `{"status":"ok"}`; through frontend proxy `http://127.0.0.1:3000/api/v1/health/ready` → 200 `{"status":"ok"}`. Bare `make ci` exit 0 (backend 37 passed, frontend 7 passed, infra 2 passed). `make down` exit 0; no containers left running.
- Defects found and fixed during this verification (smallest coherent changes): (1) dev published ports never bound while the sole network inherited `internal: true` from base — `compose.dev.yaml` now overrides `networks.private.internal: false` (dev only; base stays internal, no published ports). (2) Host PostgreSQL 16 already listens on `127.0.0.1:5432` on this host — dev db host port changed to `127.0.0.1:5433` (container-internal 5432 unchanged). (3) Frontend dev ran `next dev` against the production standalone image (`next: not found`) — added a `dev` build stage to `frontend/Dockerfile` (full `node_modules`) and `target: dev` in `compose.dev.yaml`; dev container runs as host uid 1000 so bind-mounted source (`next-env.d.ts`, `.next`) is writable (prod stays 10001). (4) Beat crashed `PermissionError: celerybeat-schedule` (read-only rootfs) — schedule now `--schedule=/tmp/celerybeat-schedule` (tmpfs) in `compose.yaml`. (5) Gunicorn control-socket `Permission denied: '/home/app'` — `HOME=/tmp` in `backend/Dockerfile` runtime.
- Note: mid-verification `down -v` was used once to drop stale anonymous frontend volumes (standalone `node_modules`/`.next` owned by uid 10001) that poisoned the new dev image; final teardown was `make down` without `-v` (named volumes pgdata/redisdata/media retained, containers/network removed).

## Docker daemon socket permission denied — build/up/curl still blocked (2026-12-13, PARTIAL, superseded above)
- History: Phase 0 recorded Docker binary missing in the Flatpak sandbox (`command not found`, exit 127) — written-not-executed. Deferred verification re-run 2026-12-13 found host Docker via `/app/bin/host-spawn`: `docker --version` = Docker 29.1.3 (`/usr/bin/docker`, exit 0 on host), daemon `active`, socket `srw-rw---- root:docker /var/run/docker.sock`.
- What still blocks: user `gekko` is not in the `docker` group (`id` groups: adm, cdrom, sudo, dip, plugdev, users, lpadmin, sambashare); `docker info` / `docker compose ps` / `build` / `make down` all fail exit 1 with `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock`. `sudo -n true` fails (password required, exit 1); `sg docker` fails (`Invalid password`, exit 1). No rootless tools installed (`dockerd-rootless.sh`/`rootlesskit`/`newuidmap` absent; subuid/subgid for gekko present). Buildx plugin also absent (classic-builder fallback warning).
- Compose plugin was missing on host (`docker compose` = unknown command; only `docker-trust` in `/usr/libexec/docker/cli-plugins/`). Fixed user-level (no sudo): installed Compose v5.8.1 to `~/.docker/cli-plugins/docker-compose`; host `docker compose version` then exit 0. A `docker` shim delegating to `host-spawn docker` was placed on the sandbox PATH (`.tools/bin/docker`, gitignored, plus VSCodium cargo bin) so bare `make ci` finds it.
- Impact: `docker compose config` (base + dev) renders PASS (client-side, no daemon needed) and the S22 Docker-render test now runs; image builds, `make up`, `ps`/logs, and curl through the proxy could NOT be executed. CI / a docker-group shell must still execute build + up + curl.
- Fix required (host admin, interactive): `sudo usermod -aG docker gekko` then re-login (or run verification via `sudo`); optionally install `docker-buildx` plugin. Then re-run: `docker compose -f compose.yaml -f compose.dev.yaml build`, `make up`, curl `http://127.0.0.1:3000/healthz`, `http://127.0.0.1:3000/api/v1/health/ready` (proxied), `http://127.0.0.1:8000/api/v1/health/ready` (direct).
- Defects fixed during verification (see PROGRESS.md): `.env.example` lacked required `POSTGRES_PASSWORD` (base config exit 1 before fix, exit 0 after); `compose.dev.yaml` bind-mount hid the image `/app/.venv` behind the host venv whose interpreter symlink target does not exist in-container — added `/app/.venv` preservation volumes for backend/worker/beat. The `.venv` fix is static-evidence based; runtime proof still needs the daemon access above.
- Provisioned versions: uv 0.13.15, Python 3.13.18 (uv-managed), Node v24.11.0, npm (bundled with Node 24.11.0), Docker Engine 29.1.3 (host, docker.io), Docker Compose v5.8.1 (user-level plugin).

## Optional ClamAV verification status (updated 2026-12-17, ADR 0042)
- **Decision/status:** ClamAV is optional and no longer bundled (ADR 0041 decision 1, ADR 0042). Production defaults to explicit `SCAN_BACKEND=none`; mandatory image-only magic-byte validation, pixel/size limits and sandboxed decode/re-encode still run, and `none` logs one startup line and is recorded on the asset.
- **What was observed:** the external `clamav` backend is implemented fail-closed (unreachable/failing scanner rejects `scan_unavailable`, never falls back to `none`); the optional CI job `clamav-integration` pins `clamav/clamav:1.4.7` and sets `REQUIRE_CLAMAV=1` so the EICAR/outage tests fail rather than skip when required. The earlier local pinned-image healthcheck/EICAR check and CI runs #21/#24/#25 remain historical evidence for the external daemon path.
- **Operator action (only if scanning is desired):** deploy an external clamd reachable from the private network, set `SCAN_BACKEND=clamav` with an explicit non-default `CLAMAV_HOST`, and verify clean/EICAR verdicts through the backend. Default production without ClamAV is supported and secure; do not claim production scanner verification that was not performed.

## Consolidation Phase 5 review remediation (ADR 0047, 2026-12-18) — local gates observed; GitHub CI still unobserved
- **Observed locally (uncommitted tree on `consolidation`, HEAD `69281c2`):** `make test-db-up` ready; `make test-queue` 31 passed; `make test-phase5` 263 passed; targeted S42/S23/queue 129 passed; `make test-infra` 45 passed; `make check-register` 40/40 ids mapped (383 named occurrences); `make layers` 2 kept/0 broken; `make migrations-check` No changes detected; `make schema-check` exit 0; `make check-production` exit 0; `make compose-check` OK; `make ci` exit 0 (backend 2097 passed/2 skipped, coverage 90.77% overall and 98% required paths; frontend 195 passed/26 files, 77.5% lines; security PASS 14/14 allowlist); `make e2e` exit 0 (21 Playwright tests passed in 2.3m, cleanup verified); `git diff --check` clean.
- **Unobserved (no commit/tag/push):** GitHub CI for this tree; `make prod-boot` runtime assertions (host chown privilege limitation, ADR 0044 Decision 7); `make release-scan` (Trivy cannot reach `/var/run/docker.sock` locally); `make ci-backup-restore-container` (host lacks PostgreSQL 17 client tools). Do not claim these observed.
- **Residual risks documented, not blockers:** abandoned libc `getaddrinfo` threads are bounded per process by `MAX_CONCURRENT_DNS_LOOKUPS=4` but cannot be forcibly cancelled (worker restart remains operator control); failed/aborted/cancelled queue jobs are retained for `TASK_FAILED_JOB_RETENTION_HOURS` (default 168 h) then purged daily; backend `/api/v1/health/ready` intentionally excludes worker liveness (ADR 0047 explicit deviation; Compose worker/importer healthchecks are the worker-liveness gate). Legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) were not touched.

## Consolidation Phase 6 (ADR 0048/0049, 2026-12-18) — no local gate blocked; several items unobserved
- **Observed locally (uncommitted tree on `consolidation`, HEAD `1b7a9d2`):** the P6 spike PoC evidence is recorded in ADR 0048; implementation gates are recorded in `docs/PROGRESS.md` (local PostgreSQL via `make test-db-up`). No local phase gate remains blocked.
- **Unobserved (no commit/tag/push performed):** GitHub CI and the release workflow for this uncommitted tree; `make prod-boot` runtime assertions (sandbox lacks the privilege to chown temp bind volumes, ADR 0044 Decision 7; static/overlay checks pass); `make release-scan`/push/sign (local Trivy cannot reach `/var/run/docker.sock`; local images were scanned via `make security`/`docker save` where available); `make ci-backup-restore-container` (host lacks PostgreSQL 17 client tools). Do not claim these observed.
- **Allowlist:** one new no-fix high advisory, `CVE-2026-137717` (Debian 13 krb5 packages pulled in by `postgresql-client-17`), was added to `docs/security-allowlist.md` with a narrow rationale and 2027-01-15 expiry (15 entries total). Kerberos/GSSAPI is not configured or exposed; rebuild the app image when Debian publishes a fix and review/remove the row before expiry. Never widen or blanket the allowlist. **Historical note (ADR 0052, 2026-12-18):** a fresh Trivy DB later reclassified `CVE-2026-137717` to medium, so that row was removed and replaced with the narrow `CVE-2026-146838` (Debian 13 glibc) high row (still 15 entries total).
- **Known risks/limitations:** the static serving layer depends on Next.js export/RSC filenames (validated at build and covered by S37/S20 tests; re-run on Next upgrades); HTML is served `no-store` while hashed assets are immutable; frontend changes require rebuilding the app image or `make frontend-build` in dev (no Node runtime in the image); `/api/v1/health/ready` intentionally excludes worker liveness (ADR 0047); legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched.

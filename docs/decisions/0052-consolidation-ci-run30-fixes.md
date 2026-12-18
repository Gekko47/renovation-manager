# ADR 0052 — Consolidation GitHub CI run #30 diagnosis and fixes

Status: Accepted for implementation (2026-12-18).

Scope: GitHub Actions CI run **#30** on the `consolidation` branch at commit
`25e3726`, head SHA
`25e3726b7671a71b5c80cbc6d76990ab3131b05b3b9ef2452528ad3b5a76543d`. This pass
received the verified diagnosis from the orchestrator (job/step failure
summary and root causes below); no additional GitHub job logs or job IDs were
fetched in this pass, so none are invented here. All fixes were reproduced and
verified locally only; no commit, tag or push was performed.

## Run #30 observed failures (from the supplied diagnosis)

Three real job failures:

1. **`test-backend`** — `make test-backend` failed in
   `backend/tests/infra/test_compose_render.py`
   (`test_s22_compose_overrides_render_when_docker_available`, media-overlay
   `db` bind assertion at the previous line 794):
   `(binds[0].get("bind") or {}).get("create_host_path") is False` raised
   `AssertionError` because CI's Docker Compose elides
   `create_host_path: false` to `"bind": {}` (`None is False`).
2. **`compose-check`** — `make test-infra` failed with
   `django.db.utils.OperationalError: connection to 127.0.0.1:55432 refused`:
   `backend/conftest.py` gives every collected pytest item an autouse
   `django_db` marker and `backend/config/settings/test.py` is PostgreSQL-only
   (ADR 0041 decision 4), but the `compose-check` job had no PostgreSQL
   service and no `DATABASE_URL`.
3. **`security`** — with CI's fresh Trivy DB the image scan reported an
   unallowlisted high finding `CVE-2026-146838` (Debian 13 glibc
   `libc6`/`libc-bin 2.41-12+deb13u6`; no fixed Debian 13 package listed), and
   the existing `trivy | CVE-2026-137717` row was reclassified to medium, so
   the gate reported `allowlist entries=15 matched=14 unused=1`.

`security-verify` (`needs: [security]`) was **skipped** on run #30 because the
`security` job failed; it remains unobserved until a new CI run.

## Root causes

1. **Rendered-vs-raw Compose serialization regression (same class as ADR
   0039):** ADR 0039 made the rendered app/base/media bind assertions tolerant
   to an elided `"bind": {}`, but the later Phase 3A/8 media-example `db` bind
   check added at line 794 used a strict `is False` lookup on the rendered
   map. Local Docker Compose v5.8.1 emits `{"create_host_path": false}`, while
   the CI runner's Compose elides it to `{}`. The raw YAML still pins
   `bind: { create_host_path: false }`.
2. **Missing CI service parity:** `make test-infra` now collects Django tests
   requiring real PostgreSQL (autouse `django_db` in `backend/conftest.py` +
   PostgreSQL-only `config.settings.test`), but `compose-check` was never given
   the `postgres:17.4-alpine` service/`DATABASE_URL` that `test-backend` and
   `security-verify` already declare. The fix restores parity rather than
   weakening `conftest.py`, test settings or skipping tests.
3. **Trivy DB reclassification:** vulnerability metadata changed between the
   previous local/CI DB and run #30's fresh DB: `CVE-2026-137717` (Debian 13
   krb5 packages) is now medium (not gated), and `CVE-2026-146838` (Debian 13
   glibc) is classified high. The allowlist must reflect the fresh DB exactly:
   the stale `CVE-2026-137717` row was reported `unused` (a warning, not a gate
   failure), while the unallowlisted high `CVE-2026-146838` finding caused the
   `security` gate failure; the fix replaces the stale row with the narrow
   current high finding row.

## Fixes

- **`backend/tests/infra/test_compose_render.py`:** added a shared helper
  `_assert_rendered_bind(volume, label)` that asserts `type == "bind"`, accepts
  either explicit `create_host_path: false` or the elided empty `bind: {}`,
  and rejects `create_host_path: true` and any unexpected bind key. It is used
  consistently by the rendered base app/db assertions, the media example
  rendered app assertion, and the previously missed media example `db`
  assertion. All raw-YAML assertions that pin literal
  `{"create_host_path": False}` are unchanged. Added deterministic
  parametrized unit test
  `test_s22_rendered_bind_helper_accepts_only_false_or_elided` covering
  explicit false, elided `{}`, `true` and an unexpected key (runs without
  Docker).
- **`.github/workflows/ci.yml`:** added the exact pinned
  `postgres:17.4-alpine` service (env, ports mapping, healthcheck options) and
  `DATABASE_URL: postgres://postgres:ci@localhost:5432/postgres` to the
  `compose-check` job, mirroring `test-backend`; steps (`make setup`,
  `make compose-check`, `make test-infra`, `make build-images`), pinned
  checkout@v6/uv/Node, frozen installs and timeouts are unchanged. No
  `conftest.py`, test settings or tests were weakened or skipped.
- **`docs/security-allowlist.md`:** removed the now-unused
  `trivy | CVE-2026-137717` row and added a narrow
  `trivy | CVE-2026-146838 | high` row (Debian 13 glibc; no fixed Debian 13
  package listed by Trivy; runtime non-root, read-only rootfs, `cap_drop:
  ALL`, `no-new-privileges`; rebuild once Debian publishes a fix) with
  `Added: 2026-12-18` and `Expires: 2027-01-15`. Entry total remains 15
  (14 trivy + 1 gitleaks), matching the exact table parser in
  `scripts/security_report.py`.

## Security exception sign-off required

The new high `CVE-2026-146838` allowlist exception is a temporary, expiring
exception to the fail-closed security gate. It **requires security/owner
sign-off** before `v1.0.0-rc2` is tagged/published, and **must be reviewed or
removed by 2027-01-15**; if Debian publishes a fixed Debian 13 package first,
rebuild the runtime image and remove the row. The allowlist is never to be
widened or blanket-suppressed.

## Local verification (observed 2026-12-18, PostgreSQL via `make test-db-up`)

- `make test-db-up` -> ready (`renovation-test-db` already running,
  `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`).
- `.github/workflows/ci.yml` parsed via PyYAML: `compose-check` job
  `services` and `env` are byte-for-byte equal to `test-backend`; steps remain
  valid Make/uses entries (`make setup`, `make compose-check`, `make test-infra`,
  `make build-images`); pinned tooling/frozen installs unchanged.
- `backend` targeted pytest
  `tests/infra/test_compose_render.py tests/infra/test_s36_base_image_hygiene.py tests/infra/test_security_report.py -q`
  -> **19 passed** in 3.27s.
- `make test-infra` -> **49 passed** in 4.87s (45 prior + 4 new helper cases;
  includes `test_s36_base_image_hygiene.py` and `test_security_report.py`).
- `make compose-check` -> `docker compose config OK`;
  `make check-production` -> exit 0; `make check-register` -> `OK - 45/45 ids
  mapped, 427 named test occurrence(s)`; `make layers` -> `Contracts: 2 kept,
  0 broken.`; `make migrations-check` -> `No changes detected`;
  `make schema-check` -> exit 0 (0 errors, 10 existing enum warnings).
- `make security` local behavior: with the **stale local Trivy DB**
  (`UpdatedAt 2026-12-18T07:06:25Z`) `CI=1 make security` failed exit 2 with
  unallowlisted `trivy CVE-2026-137717 (high)` and
  `allowlist entries=15 matched=14 unused=1` — the old classification.
  After refreshing the Trivy DB (`trivy image --download-db-only`, cache
  `UpdatedAt 2026-12-18T13:11:18Z`) and re-running, `CI=1 make security`
  passed with `security: result PASS`, image scan 295 findings / 54
  high-critical, `allowlist entries=15 matched=15 unused=0 errors=0`.
- `make ci` (with the refreshed Trivy DB) -> **exit 0**: ruff check/format
  clean (380 files formatted), mypy strict 330 files no issues, eslint 0
  errors (1 pre-existing warning), tsc clean, layers 2 kept/0 broken, backend
  **2156 passed, 2 skipped** in 282.19s, coverage **90.74% overall** / **98%
  required paths**, frontend **25 files / 185 passed** and **76.88% lines**,
  schema-check/migrations-check clean, compose-check OK, check-register 45/45
  (427 occurrences), check-production exit 0, security PASS 15/15 allowlist
  matched, 0 unused/errors.
- `git diff --check` -> clean.

## Unobserved / honest limits

- GitHub CI **run #30 itself remains failed**; the fixes are local and
  uncommitted. A new pushed CI run is required to observe `test-backend`,
  `compose-check` and `security` green.
- CI `security-verify` was skipped on run #30 and remains unobserved until a
  new run (with `security` succeeding). Do not claim CI security or
  `security-verify` green from local results.
- Local Trivy success depends on the refreshed local DB (`UpdatedAt
  2026-12-18T13:11:18Z`); a local checkout with an older cached DB will
  reproduce the old `CVE-2026-137717` classification and fail the updated
  allowlist until `trivy image --download-db-only` refreshes the cache. CI
  downloads a fresh DB each run; future reclassifications must be handled with
  the same evidence-based allowlist update.
- No commit, tag or push was performed; legacy tags `phase-15` (`deda1b1`) and
  `v1.0.0-rc1` (`12e0902`) remain untouched.

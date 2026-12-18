# ADR 0051 — Consolidation Phase 8: egress isolation, consolidated verification and release candidate `v1.0.0-rc2`

Status: Accepted for implementation (2026-12-18). Implements the final Phase 8
requirements in `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` with ADR 0041
decisions 3, 5, 6 and 7 and the accepted spike outcomes:

- Phase 5 GO: [ADR 0046](0046-consolidation-phase5-queue-spike-go.md)
  (Procrastinate on PostgreSQL + `DatabaseCache`; Redis/Celery/beat removed);
- Phase 6 GO: [ADR 0048](0048-consolidation-phase6-spike-go.md) and
  [ADR 0049](0049-consolidation-phase6b-implementation.md) (static export
  served by Django on the single app origin; Node frontend/proxy removed);
- Phase 7 GO/GO: [ADR 0050](0050-consolidation-phase7-combined-runtime.md)
  (`app` combined runner + `db` + optional `importer`).

No owner decision remains open; only operator-host checks and GitHub CI/release
runs remain unobserved locally.

Security-review follow-up (2026-12-18, uncommitted): the blocking fixes recorded
in sections 2 and 3 below were applied after review — CI no longer invokes
release-mode verification, the egress probe classifies socket errors fail-closed
with a scoped link-local target, the no-Node runtime check uses an explicit exit
protocol, and the register/release/bind-mount docs were reconciled to S01–S45,
`v1.0.0-rc2` and local-disk bind mounts.

## Decisions

### 1. Network-level egress isolation topology (S41)

- The Compose topology keeps `db`, `app` and `importer` on the Docker-`internal`
  `private` network (`${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}`, `internal:
  true`).
- Only the profile-gated `importer` joins `egress` (`${EGRESS_NETWORK_SUBNET:-
  172.31.0.0/24}`, pinned subnet, `external: false`, no published ports). `db`
  and `app` never join it.
- The `egress` network is **intentionally not `internal: true`**: the optional
  URL import must reach the public internet, and Docker's `internal` flag
  removes external connectivity entirely (breaking the feature). Isolation
  from RFC1918 (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), CGNAT
  (`100.64.0.0/10`), link-local/metadata (`169.254.0.0/16` including
  `169.254.169.254`) and IPv6 ULA/link-local (`fc00::/7`, `fe80::/10`)
  destinations is enforced by host `DOCKER-USER` drop rules documented in
  `docs/NETWORKING.md`, with DNS forwarding tested after applying them.
- The plan's named test
  `test_s41_compose_egress_network_is_internal_with_documented_subnet_and_no_public_ports`
  is preserved verbatim for register continuity; it asserts the honest secure
  topology (private network internal; egress pinned/documented/non-external/no
  ports/only `importer`; single loopback-default app port; no `db`/`importer`
  ports; no importer `/data`). The test docstring records this deviation from
  the name's literal wording.
- NAS/OS platforms may restrict or reset `iptables`/`DOCKER-USER` rules. No
  portable host-firewall guarantee is claimed; the app-level SSRF client
  (`backend/apps/imports/safe_http.py`, S25) remains the primary control and
  `FEATURE_URL_IMPORT` stays `false` by default. The limitation is recorded in
  `docs/NETWORKING.md`, `docs/OPERATIONS.md`, `docs/HANDOVER.md` and
  `docs/BLOCKERS.md`, with a future egress-appliance idea in `docs/IDEAS.md`.

### 2. Operator verification script (`scripts/check-egress-isolation.sh`)

- Operator-run only (not executed by CI; never claims CI-verified host firewall
  rules). It requires explicit operator confirmation (`--confirm` or
  `EGRESS_CHECK_CONFIRM=1`); `--dry-run` prints planned commands, performs no
  Docker calls and outputs `NOT VERIFIED`.
- It creates/removes only its own throwaway bridge network in the pinned subnet
  (or probes an operator-named existing network without removing it), and runs
  a read-only, non-root (`10001:10001`), `cap_drop: ALL`,
  `no-new-privileges` probe container with no host bind mounts, no privileged
  mode, no host networking, no Docker socket and no host data/secrets. It probes
  private, link-local, metadata and IPv6 ULA/link-local targets. Socket errors
  are classified explicitly: refused/reset/broken-pipe means a reachable target
  (failure); timeout/unreachable/no-route/host-down/network-down means blocked;
  address/unsupported/unresolvable errors and a missing non-loopback interface
  for a scoped `fe80::1%<iface>` probe are untestable and fail closed. Any
  reachable or untestable result fails closed. When `--network` names an
  existing network the script reports that network's actual subnet. DNS lookup
  is reported as a warning to test DNS forwarding separately.
- Offline/static/mocked `test_s41_*` tests cover script safety, explicit
  confirmation/dry-run honesty, Compose/docs posture, SSRF-primary behaviour
  with no host firewall, and `security-verify` wiring. Additional mocked tests
  load the embedded probe module and assert exception classification, scoped
  link-local handling and fail-closed `main()` exit codes; none needs host
  firewall privileges.

### 3. Consolidated security verification (`make security-verify`)

- `scripts/security_verify.sh` / `make security-verify` runs the cross-cutting
  security suites (forwarded headers S27/S34, hostile uploads/headers
  S11–S14/S28–S31, SSRF S25/S26, single-origin/CSP/health/startup/request
  limits S20/S23/S30/S34/S37/S38, log-secret/bootstrap/secret resolution
  S21/S32/S33, egress isolation + Compose/runtime posture S22/S39/S40/S41),
  `scripts/check_register.py`, and conditional checks that report honestly when
  their prerequisites are absent:
  - runtime `docker inspect`/uid/no-Node assertions (when Docker and the built
    image exist; `SECURITY_VERIFY_RUNTIME=require` fails closed; the no-Node
    check uses an explicit exit protocol — `exit 42` when node/npm is present,
    `exit 0` when absent — and any other status, including Docker/daemon/exec
    errors, fails closed; full live stack assertions remain `make prod-boot`);
  - SBOM/Trivy report verification against `security-reports/summary.json`
    (`SECURITY_VERIFY_REPORTS_REQUIRED=1` fails closed; the CI
    `security-verify` job downloads the `security` job's reports artifact and
    builds the app image);
  - cosign release signature verification (conditional on release
    artifacts/tag; `SECURITY_VERIFY_RELEASE_VERIFY=1` runs
    `RELEASE_MODE=release ./scripts/release.sh verify`, so missing release
    digests fail closed even when the ambient environment is local mode, and
    the log no longer claims it "skips cleanly"; the release workflow runs
    `make release-verify` on tag pushes). The CI
    `security-verify` job sets `SECURITY_VERIFY_RELEASE_VERIFY=0` and never
    invokes release-mode verification, because release digests exist only in
    `.github/workflows/release.yml`; a CI test enforces this.
- CI adds one `security-verify` job (checkout@v6, pinned uv/Node, frozen
  `make setup`, PostgreSQL service for the PostgreSQL-only target, artifact
  download, `make build-images`, `make security-verify`). CI calls Make targets
  only and every gate/test/check remains enforced; nothing is weakened.

### 4. Cleanup and retention decision (C-03/D-27)

- Host-mode compatibility scripts `scripts/backup.sh`, `scripts/restore.sh`,
  `scripts/restore_test.sh` and `scripts/_backup_common.sh` are **retained**, not
  deleted. They remain non-destructive, never auto-prune and never include the
  secret key; the in-container verified-bundle pipeline keeps the only approved
  automatic retention deletion path (ADR 0041 decision 2, S45). No required
  script, S24 test or register row was removed.
- Obsolete/stale documentation and README sample claims (named media volume
  default, manual-only bootstrap, missing egress rules) were reconciled with the
  current Compose/app behaviour; release Compose uses local-disk bind mounts
  (`./data` → `/data`, `./postgres` → `/var/lib/postgresql/data`, with
  `create_host_path: false`) while dev/test Compose keep named volumes, and the
  operational docs now match. Historical phase counts are marked historical and
  the current observations are recorded in `docs/PROGRESS.md`.
- No obsolete Compose file was removed: `compose.yaml`, `compose.build.yaml`,
  `compose.dev.yaml`, `compose.test.yaml`, `compose.e2e.yaml`,
  `compose.traefik.yaml` and the two operator examples are all in active use and
  covered by `test_compose_render.py`.

### 5. Final register S01–S45

- Phase 8 adds **S41** to the canonical `## 11.2 Security test register` in
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and the byte-identical
  `docs/SECURITY.md` mirror, with named tests in the same change.
- Because both gated spikes recorded GO (ADR 0046/0048), S37/S38/S42 are
  registered; **no conditional ID is skipped**. `scripts/check_register.py`
  `EXPECTED_IDS` becomes the full S01–S45 set, with updated docstrings and
  `backend/tests/infra/test_check_register.py` self-tests (next unallocated ID
  S46).
- Cross-app schemas, API shapes, migrations, access-control and money/audit
  rules are unchanged in Phase 8; `make migrations-check` and `make schema-check`
  remain clean.

### 6. Release candidate `v1.0.0-rc2` and tag policy

- The verified commit after orchestrator review is the release-candidate tree
  for `v1.0.0-rc2` (ADR 0041 decision 7). The agent does **not** create, move or
  push tags.
- Recommended operator/orchestrator procedure: after review and observed green
  gates, create a new tag `v1.0.0-rc2` on the verified commit and push it; never
  move, delete, re-create or rewrite legacy `phase-15` (`deda1b1`) or
  `v1.0.0-rc1` (`12e0902`). `.github/workflows/release.yml` excludes both legacy
  tags by name, scans before push, signs by digest and runs `make release-verify`
  before uploading release assets (`compose.yaml`, `.env.example`, `README.md`).
- Locally feasible release checks (`make release-validate`, `make release-dry-run`)
  may be exercised; live GHCR push/sign/verify and GitHub CI remain unobserved
  until an operator/orchestrator commits, tags and pushes.
- External CI-only services (GHCR, Sigstore/cosign keyless, Trivy DB) remain
  documented CI-only dependencies; no application telemetry or third-party calls
  are added.

## Consequences and risks

- Host firewall rules are a host responsibility and can be restricted on NAS/OS
  platforms; this is documented honestly and the app-level SSRF validation stays
  primary. Test DNS forwarding after applying rules because a LAN host resolver
  may be blocked by the private-range drops.
- `make security-verify` reports skipped/conditional stages honestly and its
  final line states verification completed with stages as reported (skipped or
  conditional stages are not claimed); observed results are recorded in
  `docs/PROGRESS.md` and unobserved host/CI items in
  `docs/BLOCKERS.md`/`docs/HANDOVER.md`.
- The final register is S01–S45; any future control addition must extend both
  register tables, `scripts/check_register.py`, its self-tests and named tests
  atomically, and the next free ADR number is 0052.

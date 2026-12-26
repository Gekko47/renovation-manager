---
name: renovation-hardening-release
description: Harden and release Renovation Manager (Phase 15 and any red CI) — security register S01-S26 completeness, scanners, Compose S22/S23, backup/restore S24, fresh-clone verification, CI parity lessons (SHA-256 checkout, frozen installs). Use when make ci or GitHub CI is red, for security reviews, or for Phase 15/release readiness.
---

# Hardening, CI diagnosis and release readiness

Plan: §11 security register, §12 containers/CI, §13 testing, §14 backup/ops, §16 definition of done.
CI failure history and lessons (read before touching CI): [references/ci-lessons.md](references/ci-lessons.md).
Register-to-phase/test map: [references/security-register.md](references/security-register.md).

## When CI is red

1. Get the real log first (`gh run view <n> --log-failed` or MCP Actions). Never diagnose
   from memory, never fabricate error lines, never claim green you did not observe.
2. Reproduce locally with the same `make` targets CI calls (parity, ADR 0008). A clean-clone
   simulation is evidence about the code, not about GitHub — label it as such in PROGRESS/ADR.
3. Smallest coherent fix; no test weakening, no gate lowering, no disabling checks.
   Timing flakes: fix the cause (e.g. ADR 0014 TOTP throttle shape-guard), don't add retries/sleeps.
4. Record diagnosis + fix as an ADR in `docs/decisions/`; update `docs/PROGRESS.md` honestly
   (observed vs simulated vs blocked-on-push are different states).

## Phase 15 checklist (§15, §16)

- [ ] Every suite run; scanners run (gitleaks, semgrep, pip-audit, npm audit, trivy fs+image,
      SBOM artefact); high/critical fixed or allowlisted with reason+date in
      `docs/security-allowlist.md`; results written into `docs/SECURITY.md`
- [ ] `scripts/check_register.py` in `make ci`: fails if any S-id (§11.2) has no test named
      for it (except S25/S26 if Phase 14 was skipped under its rule)
- [ ] Query-count tests on every list endpoint with 1,000 seeded rows (no N+1)
- [ ] Final Compose review vs S22 (no published ports in base, non-root, `cap_drop: [ALL]`,
      `no-new-privileges`, read-only roots, no privileged/host-network/Docker socket);
      production startup test vs S23 (media marker, non-stub scanner, no DEBUG, strong secret,
      no `*` hosts — fail closed)
- [ ] Backup/restore verified: `backup.sh` (never deletes), `restore.sh` (empty target only),
      `restore_test.sh` + `verify_restore` in CI on seeded data (S24); `storage_check`,
      `media_audit`, `verify_media` commands work
- [ ] Fresh-clone test: `git clone` → `make setup` → `make up` → `seed_demo` → e2e
- [ ] Axe sweep on every route; keyboard walkthrough notes in `docs/TESTING.md`
- [ ] Docs complete and every documented command actually run: README, DEPLOYMENT,
      BACKUP_AND_RECOVERY, OPERATIONS, HANDOVER (operator-only steps), EXTENDING, SECURITY
- [ ] Final report in `docs/PROGRESS.md` (built, deviations/ADRs, limitations, blockers,
      operator actions); tag `v1.0.0-rc1`. §16 definition-of-done all boxes checked

## Standing invariants (never regress)

- CI only calls `make` targets; every job provisions pinned uv (0.13.15) + Node 24.11.0;
  installs frozen (`uv sync --frozen`, strict `npm ci`); `actions/checkout@v6` (SHA-256 repo,
  ADR 0013); per-context `.dockerignore` files present; service healthchecks with retries.
- `compose.yaml` publishes only the single loopback-default `app` port
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`); only `app` may join an operator proxy
  network (example override, env-named); `db`/`worker`/`importer` stay unpublished. One root
  multi-stage `Dockerfile` builds the static frontend and the Node-free Python runtime. No
  secrets in layers/images.
- Coverage gates (§13) enforced from Phase 15: backend ≥85%, services/selectors/permissions
  ≥95%, frontend ≥70% — report-only/deferred before that (ADR 0004), never silently lowered.

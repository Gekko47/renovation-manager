# ADR 0034 — Phase 15 fresh-clone verification, release tagging and final report

Status: Accepted (2026-12-16; updated after final review B3).
Scope: Fresh-clone verification procedure, release tagging policy, CI evidence
rules and final report contents (plan §15, §16, §0.3, §0.5; review B8/B12;
final-review B3 script choice and execution timing).

## Context

Plan §15 requires a fresh-clone test (`git clone` → `make setup` → `make up` →
`seed_demo` → e2e) and tagging the release `v1.0.0-rc1`, while the phase loop
tags `phase-N`. The review found no fresh-clone procedure, `seed_demo` missing
(added by ADR 0035), `make up` is foreground, and PROGRESS records that Phase 13
and Phase 14 tags were not pushed and GitHub-green was not claimed. The operator
has since confirmed the previous CI run was green, but no run ID was supplied and
the agent has not independently observed that run. Evidence must remain honest.

## Decisions

1. **Fresh-clone verification — chosen implementation.** The repository
   commits `scripts/fresh_clone_test.sh` as the fresh-clone artifact. It:
   - accepts `--help`, `--source PATH_OR_URL`, `--ref REF`,
     `--workdir DIR` (must be empty and outside/not containing the source) and
     `--keep-workdir`; environment defaults are `FRESH_CLONE_SOURCE` (this repo
     root), `FRESH_CLONE_REF` (cloned HEAD) and `FRESH_CLONE_PROJECT`; it clones
     committed HEAD (or the requested ref) into a temporary directory with no
     `.tools`, `.env` or caches (fictional/placeholder configuration only);
   - requires host prerequisites `git`, `make`, `curl`, Docker Engine with
     Compose v2, `uv`, Node.js 24 with `npm` (or the documented
     host-provisioned `.tools/` toolchain, never copied into the clone), and
     port 3000 free;
   - runs `make setup`;
   - starts the dev stack non-interactively with an isolated Compose project
     (`docker compose --project-directory <clone> --env-file <clone>/.env -f
     compose.yaml -f compose.dev.yaml up -d --build`), waits for
     `http://localhost:3000/healthz`, then runs `manage.py migrate` and
     `manage.py seed_demo` through the backend service (development/test only,
     ADR 0035);
   - tears the dev stack down, then runs `make e2e-deps` (Playwright Chromium +
     OS dependencies) before `make e2e` with a second isolated project name, so
     the real e2e stack starts from a clean database and browser provisioning
     failures are not masked;
   - always attempts teardown for both stacks, prints teardown errors and lets
     a teardown failure override a successful test exit (no masking, mirroring
     `scripts/e2e.sh`); an auto-created workdir is kept on failure for
     diagnosis.

   **Execution status:** the script exists and is committed with the Phase 15
   change, but running it before the first Phase 15 commit would clone the
   previous commit. Execution/observation is therefore still pending after the
   first Phase 15 commit; the exact observed commands, output, commit SHA and
   date must be recorded in `docs/PROGRESS.md`, and any failed step fails the
   verification. No fresh-clone pass is claimed until then.
2. **Release tags.** Only after every gate and review passes (`make ci`,
   `make e2e`, `make security`, restore test, fresh-clone verification,
   `check_register`, coverage gates, schema/migrations/layers and the §0.6/§16
   checklists), tag the release commit with both `phase-15` (phase loop) and
   `v1.0.0-rc1` (plan §15), using lightweight tags consistent with prior
   `phase-N` tags. Tags are rollback points and are never created before gates
   pass. `CHANGELOG.md` and the final report are updated before tagging.
3. **Push and CI observation rule.** The agent never claims observed GitHub
   green without a real observed run ID, head SHA and conclusion. The operator
   pushes `main` and tags and observes GitHub CI; once observed, the run ID,
   head SHA and conclusion are recorded in `docs/PROGRESS.md` and earlier notes
   are reconciled honestly (Phase 13/14 were not pushed by the agent; the
   operator-confirmed previous green had no run ID supplied). If push or
   observation is unavailable, record it as a blocker/operator action in
   `docs/BLOCKERS.md`/`docs/PROGRESS.md` and do not check §16's “CI workflow
   green” box. A locally tagged release candidate is not claimed as CI-verified.
4. **Final report contents.** The Phase 15 final report in `docs/PROGRESS.md`
   covers: what was built (with references to phase history), deviations and
   ADRs (including 0028–0035), known limitations (for example the real-ClamAV
   blocker if unresolved, SQLite local fallback, accepted v1 limits), blockers,
   operator actions from `docs/HANDOVER.md`, and evidence: exact results for
   `make ci`, `make e2e`, `make security`, restore test, fresh clone,
   `check_register`, migrations/layers/schema, coverage percentages, scanner
   results/allowlist and the §16 definition-of-done checklist with honest
   checkboxes.

## Consequences

A clean clone can be verified reproducibly with the committed script without
hidden local state, browser provisioning failures are surfaced, teardown
failures cannot be masked, and the release carries both phase and release
candidate tags. Because the script clones committed HEAD, its execution is a
post-commit gate and remains unobserved until the first Phase 15 commit exists;
no fresh-clone pass is claimed before that. Evidence rules prevent claiming
unobserved GitHub success, and the final report is an auditable handover
artifact.

# ADR 0034 — Phase 15 fresh-clone verification, release tagging and final report

Status: Accepted (2026-12-16; updated after final review B3 and again after observed fresh-clone execution).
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
   - tears the dev stack down, then runs `make e2e-deps` (non-root Playwright
     Chromium install, plus OS dependencies when elevation is available; ADR
     0038) before `make e2e` with a second isolated project name, so the real
     e2e stack starts from a clean database and browser provisioning failures
     are not masked;
   - always attempts teardown for both stacks, prints teardown errors and lets
     a teardown failure override a successful test exit (no masking, mirroring
     `scripts/e2e.sh`); an auto-created workdir is kept on failure for
     diagnosis.

   **Execution status (observed 2026-12-16): PASS, exit 0** from commit
   `ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb` with:

   ```sh
   ./scripts/fresh_clone_test.sh --source "$PWD" --ref HEAD \
     --workdir /home/gekko/fresh-clone-phase15-20261216 --keep-workdir
   ```

   Phases 1–7 passed: clean clone of committed HEAD, `make setup`, detached dev
   stack healthy at `http://localhost:3000/healthz`, `migrate` + `seed_demo`
   (fictional data), dev teardown, `make e2e-deps` (Chromium installed non-root;
   OS-dependency elevation unavailable non-interactively, warning printed per
   ADR 0038), and full `make e2e` in a second isolated project with **20
   Playwright tests passed (2.2m)**; teardown removed containers, network and
   volumes (`docker compose ls -a`/`docker ps -a` empty, port 3000 free).
   Evidence: `/home/gekko/fresh-clone-phase15-20261216/fresh_clone_test.log`
   (1094 lines) and `/home/gekko/fresh-clone-phase15-20261216-console.log`.

   The first attempt from commit `7aa0a67` passed phases 1–5 but failed phase
   6/7 `make e2e-deps` with exit 2 (`Error: spawn su ENOENT`; Playwright
   `install --with-deps` unconditionally escalates via `sudo`/`apt-get`, which
   was unavailable in the non-interactive terminal and password-protected on
   the host). Fixed in `ae7e862` (ADR 0038) by splitting the non-root Chromium
   install from OS dependency elevation; the rerun from `ae7e862` passed. Exact
   observed commands, output, commit SHA and date are recorded in
   `docs/PROGRESS.md` and `docs/TESTING.md`; any failed step still fails the
   verification. GitHub CI for these commits was unobserved at the time; later
   observation of runs #21 (head `deda1b1`), #23 (`9e52df7`) and #24
   (scheduled, `9e52df7`), the test-only CI fixes (`9e52df7`, `2d88a58`) and
   the all-green run #25 (`50029838239`, head `2d88a58`) are recorded in
   ADR 0039.
2. **Release tags.** Only after every gate and review passes (`make ci`,
   `make e2e`, `make security`, restore test, fresh-clone verification,
   `check_register`, coverage gates, schema/migrations/layers and the §0.6/§16
   checklists), tag the release commit with both `phase-15` (phase loop) and
   `v1.0.0-rc1` (plan §15), using lightweight tags consistent with prior
   `phase-N` tags. Tags are rollback points and are never created before gates
   pass. `CHANGELOG.md` and the final report are updated before tagging.
   Status (2026-12-16): local gates passed (`make ci`, full `make e2e` 20
   passed, fresh-clone from `ae7e862` 20 passed in 2.2m, local restore/security
   observations); lightweight tags `phase-15` and `v1.0.0-rc1` were created
   locally on the final docs-evidence commit. Status (2026-12-17): `main` and
   both tags were pushed; GitHub CI run #21 (`49938703249`, head `deda1b1` =
   tag commit) was observed **failure** on 3 test-only issues; run #23
   (`49945832124`, head `9e52df7`) observed 8/9 jobs success with the
   remaining `e2e` cumulative anonymous-throttle failure; test-only fixes
   were pushed (`9e52df7`, `2d88a58`), and **run #25 (`50029838239`, head
   `2d88a58`) observed success with all 9 jobs success**. Scheduled run #24
   (`50020232244`, head `9e52df7`) also passed all 9 jobs. The published tags
   `phase-15`/`v1.0.0-rc1` remain at `deda1b1` and were not moved; the
   tag/release decision remains with the operator (decision 3).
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
post-commit gate; the first such run (from `7aa0a67`) exposed the local
non-interactive `sudo`/`apt-get` problem in `make e2e-deps`, fixed in `ae7e862`
(ADR 0038), after which the script was observed PASS exit 0. Local fresh-clone
evidence does not substitute for GitHub CI; evidence rules prevent claiming
unobserved GitHub success, and the final report is an auditable handover
artifact.

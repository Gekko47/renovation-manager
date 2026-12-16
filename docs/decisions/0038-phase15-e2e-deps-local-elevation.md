# ADR 0038 — Phase 15 `make e2e-deps` local elevation handling

Status: Accepted (2026-12-16).
Scope: `Makefile` `e2e-deps` target used by CI and `scripts/fresh_clone_test.sh`
(ADR 0034); observed during the first scripted fresh-clone verification run.

## Context

`make e2e-deps` previously ran `npx playwright install --with-deps chromium`.
Playwright's `--with-deps` unconditionally installs system packages via
`sudo -- sh -c "apt-get update && apt-get install ..."` (or `su` when `sudo`
is absent). During the first scripted fresh-clone verification of the Phase 15
commit (`7aa0a67`), phases 1–5 passed (clone, `make setup`, detached dev stack
with `/healthz`, `migrate`, `seed_demo`, dev teardown), but phase 6 failed with
exit 2:

```
BEWARE: your OS is not officially supported by Playwright; installing dependencies for ubuntu24.04-x64 as a fallback.
Installing dependencies...
Switching to root user to install dependencies...
Failed to install browsers
Error: spawn su ENOENT
make: *** [Makefile:78: e2e-deps] Error 1
```

Two environmental facts caused this:

1. The local verification terminal runs inside a Flatpak sandbox that has
   Docker via `host-spawn` but no `sudo` or `su` binaries, so Playwright's
   fallback `su` spawn fails with `ENOENT`.
2. On the host, `sudo` exists but requires an interactive password (no
   passwordless sudo), so a non-interactive scripted run cannot complete
   `apt-get` either.

The failure is not a missing Playwright browser: Chromium is downloaded
without root into the user cache, and a full local `make e2e` had already
passed 20 tests with that browser and the host's installed shared libraries.
Playwright's dry-run only reported optional font packages and `xvfb` as
missing (not required for headless Chromium launch in this environment).

## Decision

Split the two operations in `make e2e-deps`:

1. Always run `npx playwright install chromium` (non-root, downloads the
   browser if absent, failure is never masked).
2. Run `npx playwright install-deps --dry-run chromium`; if it succeeds, OS
   dependencies are already present. If it reports missing packages, run
   `npx playwright install-deps chromium` only when:
   - running as root, or
   - non-interactive `sudo -n true` succeeds (CI runners with passwordless
     sudo take this path, unchanged from before), or
   - an interactive terminal (`[ -t 0 ] && [ -t 1 ]`) with `sudo`/`su` is
     available, so the developer can answer a password prompt.
3. Otherwise print an explicit warning with the exact manual command
   (`cd frontend && sudo npx playwright install-deps chromium`) and continue;
   Playwright still validates required shared libraries at Chromium launch
   and `make e2e` fails closed if any required library is missing.

`scripts/fresh_clone_test.sh` continues to call `make e2e-deps` before
`make e2e`; the script itself is unchanged.

## Consequences

- CI (`ubuntu-24.04` with passwordless sudo) keeps installing OS
  dependencies when needed, so the gate is not weakened.
- Local fresh-clone verification can complete without root on a developer
  machine whose shared libraries already support Chromium, instead of failing
  on a non-interactive `sudo` prompt; genuinely missing runtime libraries
  still fail the e2e step.
- Optional Playwright packages (extra fonts, `xvfb`) may remain uninstalled
  on local machines; e2e is headless and does not need them here. Operators
  needing them can run the documented manual command.
- The fresh-clone evidence for the fix commit must be re-run from the new
  commit because the script clones committed HEAD (ADR 0034).

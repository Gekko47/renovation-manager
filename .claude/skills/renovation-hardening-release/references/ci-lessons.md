# CI lessons from Phases 0–1 (ADRs 0008–0014) — do not regress these

Evidence standard: several early diagnoses were made without log access and were wrong or
unverifiable. The durable rules below are the ones proven by observed runs or reproduction.

1. **SHA-256 repo ⇒ `actions/checkout@v6`** (ADR 0013). v4/v5 fail every job at checkout with
   `fatal: couldn't find remote ref <sha>` (exit 128) because SHA-1 fetch cannot address a
   SHA-256 object store. v6 detects the format. Never downgrade; verify in the run log
   (`Detected SHA-256 repository object format`).
2. **Local/CI parity** (ADR 0008): every job provisions uv + Node via setup actions and calls
   the same `make` targets. `Makefile` must fail loudly (`make doctor`) when tools are missing
   instead of fabricating `.tools/` paths that exit 127 later. A job missing a setup step
   (run #2) fails before any test runs.
3. **Frozen installs** (ADR 0009): `uv sync --frozen`, strict `npm ci` (no `|| npm install`
   fallback masking lock drift). Pin runners (`ubuntu-24.04`), exact Node (`24.11.0`, not
   floating `"24"`), service health retries ≥20, per-job `timeout-minutes`.
4. **Per-context `.dockerignore`** (ADR 0011): root ignore does not apply to `./backend` /
   `./frontend` build contexts; host `.venv`/`node_modules` leaked into CI images without them.
5. **Timing flakes are real defects** (ADR 0014): recovery-code submissions consumed the
   django-otp throttle and the genuine TOTP control landed in the backoff window on the faster
   runner (suite 21s CI vs ~45s local). Fix: shape-guard input so non-TOTP codes never reach
   `verify_token`. Prefer cause fixes over retries/sleeps/test edits.
6. **Sandbox ≠ CI**: host-spawn docker shims, missing `gh`, read-only PATs, and private-repo
   API 404s all distort evidence. State exactly what was observed (local pass, simulated pass,
   pushed-but-unobserved, observed-green) in `docs/PROGRESS.md`; Phase 2 stays blocked until
   a GitHub run is observed green.
7. **Teardown must not mask results** (Phase 1 D1): `scripts/e2e.sh` cleanup failures exit
   non-zero loudly; run compose commands from the repo root, not `frontend/`.

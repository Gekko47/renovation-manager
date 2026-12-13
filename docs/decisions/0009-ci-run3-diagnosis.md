# 0009 — CI run #3 diagnosis: not reproducible; remove runner-only variance

Context: GitHub CI run #3 (push of `efce7a5`, the ADR 0008 parity fix) was
reported failed by the user. No `gh` CLI and no GitHub credentials exist in the
agent sandbox (`git ls-remote` → exit 128; unauthenticated API → 404 for this
private repo), so run logs were inaccessible. Diagnosis therefore used a
faithful clean-clone simulation: clone without `.tools/`, `.env`, caches,
`.venv` or `node_modules`; uv 0.13.15 + Node 24 provisioned on PATH only (as
`setup-uv`/`setup-node` do); PostgreSQL 17.4/Redis 7.4.2 services matching the
workflow; `CI=true`; every job's commands run in order.

Evidence: every job passed in simulation — `make setup` from scratch (fresh
uv/npm caches, fresh Python 3.13 download), lint/typecheck/layers,
PG-backed backend 70/70, frontend 14/14, schema-check + `makemigrations
--check`, compose-check + infra 2/2, and both Docker image builds with
`--no-cache`. A second fresh clone re-verified `test-frontend` standalone.
External pins verified live: uv 0.13.15 release asset, `setup-uv@v6`
`version:` input, `setup-node@v4`, `checkout@v4`, postgres/redis/python/node
image tags, and `ghcr.io/astral-sh/uv:0.9.7` all exist. No sleep-based or
otherwise timing-fragile tests were found. Conclusion: no deterministic
defect at `efce7a5` reproduces run #3; the failure is consistent with
transient runner infrastructure (allocation, service startup, or registry
network during provisioning) and/or runner-only variance that simulation
cannot reproduce.

Decision: remove the remaining runner-only variance instead of guessing at a
single cause. (1) Runner image pinned to `ubuntu-24.04` (was floating
`ubuntu-latest`). (2) PostgreSQL/Redis service health window widened from 10
to 20 retries. (3) Per-job `timeout-minutes: 30` so a hung service fails fast
with a clear signal instead of running to the 6-hour default. (4)
`workflow_dispatch` trigger added so a run can be re-triggered manually
without a new commit. (5) `make setup` installs exact lockfiles:
`uv sync --frozen` (previously unfrozen — a stale lock would silently
re-resolve to newest allowed versions on the runner while local stayed
green) and `npm ci` with the `|| npm install` fallback removed (lock drift
must fail loudly, per ADR 0008). No tests weakened; no jobs removed.

Consequence: if run #3 was a transient, the next push (or manual re-run)
should be green with no code change needed; the hardening above shrinks the
space of runner-only failures regardless. GitHub-green is NOT claimed until
a run is actually observed green — push still requires user credentials.
If a specific job fails again, capture `gh run view <n> --log-failed` and
attach it to the follow-up diagnosis.

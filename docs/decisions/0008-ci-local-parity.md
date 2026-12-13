# 0008 — CI/local parity: provision tools in every job, fail loudly locally

Context: GitHub CI run #2 failed while local `make ci` passed. The
`test-frontend` job in `.github/workflows/ci.yml` provisioned Node but not uv,
so `make setup` resolved `UV` to the gitignored `.tools/bin/uv` (absent on a
runner) and exited 127; the `test-backend` job had the mirror gap (no
`setup-node`, so runner-default Node 22 ran against `engines >=24`). Local
passed only because `.tools/` provisioning masked both gaps. Reproduced in a
clean clone: `make setup` → `.tools/bin/uv: No such file or directory`,
`Error 127`. Backend suite verified green against real PostgreSQL 17/Redis
with CI env vars (70 passed), ruling out SQLite-masked failures.

Decision: (1) Every CI job provisions both uv (pinned `0.13.15`, matching the
local toolchain) and Node 24, then runs the same `Makefile` entry points as
local `make ci`; only environment provisioning differs. (2) Service containers
declare `health-cmd` so steps never race PostgreSQL/Redis startup.
(3) `Makefile` tool resolution no longer fabricates a `.tools/bin/uv` path:
PATH first, then the documented gitignored `.tools/` provisioning, otherwise
parse-time error; `make doctor` (a `setup` prerequisite) verifies uv/node/npm
executables and versions. (4) Workflow declares least-privilege
`permissions: contents: read`. E2E/security/integration/coverage remain
deferred per ADR 0004 (echo jobs; `make e2e` runs locally).

Consequence: GitHub CI is green whenever local `make ci` is green, given the
same entry points; missing local tools now fail immediately with an actionable
message instead of a late exit 127. Push/verification of the new run requires
GitHub credentials not available in the agent sandbox (see PROGRESS).

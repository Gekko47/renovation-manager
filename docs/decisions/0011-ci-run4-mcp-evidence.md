# 0011 — CI run #4 retry with GitHub MCP present: PAT lacks repo access, no Actions tool; parity hardening

Context: ADR 0010 recorded an MCP-mode session with no GitHub MCP tools at
all. The user then configured GitHub MCP (`.roo/mcp.json`) and asked for the
run #4 log via MCP. This session re-checked.

Evidence — MCP inventory (exact): this session exposes 26 GitHub MCP tools
(`search_repositories`, `get_file_contents`, `list_commits`, `search_code`,
`search_issues`, `search_users`, `list_issues`, `get_issue`, `create_issue`,
`update_issue`, `add_issue_comment`, `list_pull_requests`, `get_pull_request`,
`get_pull_request_files`, `get_pull_request_status`,
`get_pull_request_comments`, `get_pull_request_reviews`,
`create_pull_request`, `create_pull_request_review`, `merge_pull_request`,
`update_pull_request_branch`, `create_branch`, `create_or_update_file`,
`push_files`, `create_repository`, `fork_repository`). There is **no**
Actions/workflow-runs tool (no run, job, step, or log access) in this server
toolset, and `.roo/mcp.json` in the workspace is `{"mcpServers": {}}` — the
tools come from the user-level MCP settings, not the workspace file.
`search_repositories` works (public results only; the private
`Gekko47/renovation-manager` is absent). Both repo-scoped reads were denied
by the configured personal access token, verbatim:
`Permission Denied: Resource not accessible by personal access token`
(`list_commits` on `main`; `get_file_contents` on
`.github/workflows/ci.yml`). Fallbacks: `gh` — `command not found`. Run #4
jobs, steps and logs were therefore still not observable, and no run #4
error lines are quoted anywhere in this record — none were seen. No MCP
write was attempted against the repo (the same PAT denial applies).

Evidence — faithful clean-clone simulation of HEAD `7e8e999` (clone to a
host-visible path; no `.tools/`, `.env`, `.venv`, `node_modules`; uv 0.13.15
+ Node 24.11.0 on PATH only, as `setup-uv`/`setup-node` provide; `TZ=UTC`,
`CI=true`; real `postgres:17.4-alpine` + `redis:7.4.2-alpine` services with
the workflow's `DATABASE_URL`/`REDIS_URL`): `make setup` exit 0 (frozen
`uv sync` + strict `npm ci`, 645 packages); `make lint`, `make typecheck`,
`make layers` exit 0; `make test-backend` 70 passed (Postgres + RedisCache,
including `test_s22_compose_config_when_docker_available` against real
Docker); `make test-frontend` 14 passed; `make schema-check` and
`makemigrations --check` exit 0; `make compose-check` + `make test-infra`
(2 passed) exit 0; both `docker build --no-cache` commands exit 0. Hypotheses
cleared by inspection: `config/env.py` reads `os.environ` only (the
`.env.example` copied by `make setup` cannot override the workflow's
`DATABASE_URL`); accounts tests clear the cache via autouse fixtures (no
RedisCache cross-test leakage); timezone assertions use aware datetimes
(no UTC-vs-Europe/London sensitivity). Bare `make ci` in the main repo also
passes (backend 70, frontend 14, infra 2). No deterministic defect at
`7e8e999` (docs-only on `6b215d2`, the run #4 commit) reproduces run #4.

Decision: remove the two remaining runner-only variance sources found by
parity inspection; no tests weakened, no jobs removed. (1) Per-context
`.dockerignore` files (`backend/.dockerignore`, `frontend/.dockerignore`):
the root `.dockerignore` does not apply to the `./backend`/`./frontend`
build contexts, so host `node_modules`/`.next`/`.venv` from `make setup`
leaked into every CI Docker build (and `COPY . .` overwrote the deps-stage
`node_modules` with the runner's host copy). (2) `setup-node` pinned to
exact `24.11.0` in all five jobs (was floating `"24"`), matching
`frontend/Dockerfile` and the local `.tools` provisioning. Both Docker
builds re-verified green with the ignore files present.

Consequence: GitHub-green is NOT claimed and Phase 2 stays blocked — no run
has been observed green, and the run #4 root cause remains unobserved (the
changes above remove variance; they are not proven to be the run #4 defect).
Next step on a credentialed machine: `git push origin main && git push
origin phase-1 --force-with-lease` (tag moved locally to this commit), then
observe the new run; if it fails, capture `gh run view <n> --log-failed`
and attach the failing job/step excerpt. To make MCP useful next time, the
PAT needs access to this private repository (and an Actions-capable MCP
toolset for run logs).

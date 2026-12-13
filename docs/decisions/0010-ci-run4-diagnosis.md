# 0010 — CI run #4 diagnosis: MCP mode has no GitHub MCP; simulation green, logs still needed

Context: GitHub CI run #4 (push of `6b215d2`, the ADR 0009 hardening) was
reported failed by the user. This subtask ran in MCP Integration mode
specifically to use GitHub MCP access. It does not have any.

Evidence — tool inventory: the session exposes only `apply_diff`,
`ask_followup_question`, `attempt_completion`, `codebase_search`,
`execute_command`, `list_files`, `new_task`, `read_command_output`,
`read_file`, `skill`, `search_files`, `switch_mode`, `update_todo_list`,
`write_to_file`. There is no `use_mcp_tool` / `access_mcp_resource` function
and no GitHub MCP server tool (no workflow-run, job, or log access) in this
mode. Fallbacks tried once each: `gh` — `command not found`; unauthenticated
`GET https://api.github.com/repos/Gekko47/renovation-manager/actions/runs`
— HTTP 404 `{"message": "Not Found"}` (private repo);
`git ls-remote origin HEAD` — `fatal: could not read Username for
'https://github.com': No such device or address`; push dry-run —
`fatal: could not read Username for 'https://github.com': terminal prompts
disabled`. Run #4 jobs, steps and logs were therefore not observable, and no
error lines from run #4 are quoted anywhere in this record — none were seen.

Evidence — clean-clone simulation of `6b215d2` (clone to a fresh directory
with no `.tools/`, `.env`, `.venv` or `node_modules`; uv 0.13.15 + Node
24.11.0 on PATH only, as `setup-uv`/`setup-node` provide): `uv lock --check`
exit 0; `make setup` exit 0 (`uv sync --frozen` + strict `npm ci`, 645
packages — the ADR 0009 frozen installs are not the defect); `make lint`,
`make typecheck`, `make layers`, `make test-frontend` (14 passed),
`make schema-check` and `makemigrations --check` all exit 0. `make
test-backend` in the clone: 69 passed, 1 failed —
`test_s22_compose_config_when_docker_available` — and `make compose-check`
exit 127, both with `Failed to start command: Failed to change to directory
"/tmp/rm-ci4-sim..." (No such file or directory)`. That is a simulation
artifact, not a CI defect: the local `docker` shim is host-spawned and the
clone path under the sandbox-private `/tmp` does not exist on the host. In
the main repo (host-visible path) bare `make ci` passes (backend 70,
frontend 14, infra 2) and both CI Docker builds pass
(`renovation-backend:ci`, `renovation-frontend:ci`). No containers left
running afterwards.

Decision: no code or workflow change. Without the run #4 log there is no
observed defect to fix, and guessing a second hardening round on top of
ADR 0009 would be unfalsifiable churn. The failure remains consistent with
transient runner infrastructure or runner-only variance that local
simulation cannot reproduce (same conclusion class as ADR 0009, now with
the frozen-install change explicitly cleared).

Consequence / next step: GitHub-green is NOT claimed and Phase 2 stays
blocked. To unblock, capture the real log on a credentialed machine —
`gh run view 4 --log-failed` (or download the run's logs from the Actions
UI) — and attach the failing job/step excerpt to the follow-up diagnosis;
or re-run via `workflow_dispatch` and report the new run's conclusion. Push
still requires user credentials: `git push origin main && git push origin
phase-1 --force-with-lease`.

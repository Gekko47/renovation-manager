# 0012 — CI run #4 observed failure (new MCP): checkout fetch-by-SHA fails on all runs; new server wired

Context: ADR 0010/0011 could not observe any GitHub CI log (legacy GitHub MCP
PAT denied / no Actions tool). The user asked to install the newer official
GitHub MCP server. This record supersedes the "unobserved" conclusion class
of ADR 0010/0011 for run #4 evidence only — the parity hardening in ADR 0011
(`.dockerignore` files, exact Node 24.11.0) is not re-litigated here; it
cannot be validated or invalidated by run #4, because run #4 never reached
those steps.

Evidence — new server: `github/github-mcp-server` v2.3.0 native Linux binary
(checksum-verified against the release `checksums.txt`), installed to the
user bin dir. The user-level MCP `github` entry now runs that binary
(`stdio --toolsets=default,actions,users --read-only`) instead of the legacy
`@modelcontextprotocol/server-github`, sourcing `GITHUB_PERSONAL_ACCESS_TOKEN`
from the existing secrets env file exactly as before (no secret values copied
or committed; backup of the settings file kept alongside). `actions` is not
in the default toolset, so it is enabled explicitly. The Docker image
(`ghcr.io/github/github-mcp-server`) was also pulled as a fallback but the
native binary was preferred (no ports published, no long-lived
host-spawn/docker-shim dependency from the Flatpak sandbox).

Evidence — run #4 (id `49130380288`, `run_number` 4, head
`6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d`,
`conclusion: failure`): 8 jobs — the five real jobs
(`lint-typecheck-layers` `151131826584`, `test-backend` `151131827076`,
`test-frontend` `151131827091`, `schema-check` `151131826986`,
`compose-check` `151131826999`) all failed at step 2/3
`Run actions/checkout@v4`; the three echo-only jobs (`e2e`, `security`,
`integration`) succeeded. Verbatim log lines (checkout retried 3x):

    [command]/usr/bin/git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules --depth=1 origin +6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d:refs/remotes/origin/main
    ##[error]fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d
    ##[error]The process '/usr/bin/git' failed with exit code 128

Evidence — pattern: runs #1–#3 (ids `49118477869`, `49121943913`,
`49124424101`) fail identically — same five jobs, same checkout step, same
`couldn't find remote ref <head-sha>` for that run's head SHA (e.g. run #1 failed on
`9cd42bf0702e494d89528cd1a270b2780ac7863b170e4541a0b9360ce14aada6` with the
same exit code 128); the three echo-only jobs (no checkout step) succeeded in
every run.

Evidence — mechanism: the raw single-job log for run #4 job `151131826584`
(`lint-typecheck-layers`) shows `actions/checkout@v4` with `fetch-depth: 1`
fetching `+<head-sha>:refs/remotes/origin/main`; git treated the SHA as a
remote ref name to find and failed, even though a branch listing confirms
remote `main` points at that same head SHA and is the only branch. The
Node.js 20 deprecation warning in the log is incidental and is not recorded
as the cause.

Decision: record only. No workflow fix is decided or claimed in this ADR —
the exact underlying reason every push run fails at checkout fetch-by-SHA is
not proven beyond the log lines above, and a specific remedy (explicit ref,
checkout version change, or fetch-depth change) must not be presented as
established. Consequence: ADR 0008/0009/0011 parity changes have never been
exercised by GitHub CI reaching setup/test steps, so local green simulations
do not validate them on GitHub. Phase 2 remains blocked until a GitHub run is
observed green. Next step: apply the smallest coherent checkout fix as a
separate change, push from a credentialed context, and observe the new run
with the new MCP Actions tools before claiming green. Note: the current
session's exposed tools may still be the legacy server until the host reloads
MCP servers; direct stdio probes against the new binary proved the config.

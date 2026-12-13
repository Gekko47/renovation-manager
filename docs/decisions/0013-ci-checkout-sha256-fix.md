# 0013 — CI checkout failure root cause: SHA-256 object format; upgrade to actions/checkout@v6

Context: ADR 0012 recorded the observed run #4 failure without deciding a
remedy. This ADR was written after re-verifying ADR 0012 against live GitHub
MCP evidence (PAT now works): run #4 id `49130380288`, `run_number` 4,
`conclusion: failure`, head
`6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d`; the five
real jobs failed at `Run actions/checkout@v4` and the three echo-only jobs
succeeded. Verbatim job log (job `151131826584`):

    [command]/usr/bin/git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules --depth=1 origin +6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d:refs/remotes/origin/main
    ##[error]fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d
    ##[error]The process '/usr/bin/git' failed with exit code 128

Root cause (proven locally against the real remote): this repository uses
the SHA-256 object format. `actions/checkout@v4` (and v5) initialise a
SHA-1 repository, so the fetch cannot see the SHA-256 objects:

    $ git init /tmp/x && git -C /tmp/x fetch --depth=1 origin +refs/heads/main:refs/remotes/origin/main
    fatal: mismatched algorithms: client sha1; server sha256
    $ git init --object-format=sha256 /tmp/y && git -C /tmp/y fetch --depth=1 origin +<head-sha>:refs/remotes/origin/main
    * [new ref] 6b215d2... -> origin/main   (succeeds)

Upstream fix: `actions/checkout` v6.0.3 release notes include "Fix checkout
init for SHA-256 repositories" (PR #2439) and SHA-256 test cases; v5.0.0
only moved to Node 24 and does not contain the fix. The v6 line also
requires runner >= 2.329.0 for credential persistence; run #4 runners were
2.338.2.

Decision: upgrade all five real jobs in `.github/workflows/ci.yml` from
`actions/checkout@v4` to `actions/checkout@v6`. No `fetch-depth` change
(fetch-by-SHA works once the repo is initialised as SHA-256, verified
above), no test weakening, no job changes. Local bare `make ci` PASS
(backend 70, frontend 14, infra 2) after the change.

Consequence: runs #1–#4 never exercised any setup/test step, so ADR
0008/0009/0011 parity changes remain unvalidated on GitHub until a run is
observed green. Green is NOT claimed by this ADR; it requires an observed
successful run of the pushed fix via the GitHub MCP Actions tools.

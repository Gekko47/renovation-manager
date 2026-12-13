# 0004 — Phase 0 `make ci` gate scoping

Context: Plan 12.2/12.4/13 define full ci incl. e2e, security scanners, integration, coverage gates ≥85%/≥70%.
Decision: Phase 0 `make ci` = lint + typecheck + layers + backend tests + frontend tests + schema-check + compose-check/test-infra + image builds where Docker available. E2E/security/integration/coverage targets exist but skip-with-message locally in Phase 0.
Consequence: Gate is honest and green-able without Docker/scanners; full gates land per-phase (e2e Phase 1+, security Phase 15, coverage enforced once suites grow).

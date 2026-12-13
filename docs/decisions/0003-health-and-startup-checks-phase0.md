# 0003 — Health readiness and startup checks scoped to Phase 0

Context: Plan readiness includes media marker/scanner (Phase 4); production checks include those items (plan 12.3, S23 phases 1+4).
Decision: Phase 0 readiness = database + Redis only, exact body `{"status":"ok"|"unavailable"}` with 200/503. Production startup checks in Phase 0 cover only secret/hosts/URL/debug/DB/Redis items, gated to production. Media marker/scanner checks deferred to Phase 4.
Consequence: Health contract stable; Phase 4 extends readiness/checks without changing Phase 0 body shape.

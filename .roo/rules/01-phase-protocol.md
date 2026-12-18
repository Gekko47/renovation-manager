# Phase protocol (always on)
Consolidation override (ADR 0041): during consolidation the source of truth is
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` (with `docs/decisions/0041-consolidation-owner-decisions.md`); the historical `docs/IMPLEMENTATION_PLAN.md` carries a supersession marker and its text is retained for traceability. Where they conflict, the consolidation plan and ADR 0041 win. Resume point: `docs/PROGRESS.md`. The "Current state" and legacy-plan references below are historical; verify the current phase and gate in `docs/PROGRESS.md` before acting.
Recorded consolidation amendments: PostgreSQL-only target (`make test-db-up` for local tests; SQLite fallback superseded); exactly one published web/app port (loopback default; db/backend/worker/importer unpublished; Redis and beat were removed in Phase 5, ADR 0046; trusted-proxy model first); network-level egress isolation for the optional importer via pinned `egress` subnet + host `DOCKER-USER` rules and the operator-run `scripts/check-egress-isolation.sh` (Phase 8, S41; app SSRF checks remain primary); automatic backup retention only via the approved in-container verified-bundle path (host `scripts/backup.sh` stays non-destructive and excludes the secret key; host-mode scripts retained in Phase 8); `v1.0.0-rc2` next revision with legacy `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) untouched; canonical security register in the consolidation plan §11.2 mirrored in `docs/SECURITY.md` (final S01–S45 after Phase 8).
Historical legacy plan (superseded; retained for traceability): docs/IMPLEMENTATION_PLAN.md. Resume point: docs/PROGRESS.md.
Read AGENTS.md + docs/PROGRESS.md + current phase section (§15) and every
section it references before writing code. Check existing code/tests first.
Phase loop (§0.3, §15 gate): (1) write phase task list into docs/PROGRESS.md;
(2) vertical slice: models/migrations → services → serializers/views →
permission declarations → backend tests → make schema → UI → frontend tests →
e2e → docs; (3) run make ci, fix until green — never done because UI looks
right; (4) §0.6 checklist, update docs/PROGRESS.md + CHANGELOG.md;
(5) Conventional Commit on main, tag phase-N per the tag policy; (6) only then next phase.
Do not skip phases; ideas go to docs/IDEAS.md.
Current state (verify in PROGRESS.md): Phase 0/1 done and tagged. Phase 2
blocked until a GitHub CI run is observed green — do not start Phase 2 on
red/unobserved main; diagnose CI from real log (gh run view N --log-failed),
never weaken a test to pass, never claim unverified green.
Ambiguity/blockers/deps (§0.4): simplest secure option (security → correctness
→ simplicity → convenience) + short ADR in docs/decisions/NNNN-title.md,
continue; library reality beats plan assumptions (follow library, keep intent,
ADR); external blocker → docs/BLOCKERS.md (what/impact/workaround), continue
independent work; add deps only when needed with reason in commit.
Hard prohibitions: never disable CSRF/auth/throttling/permissions or wildcard
CORS/hosts; never commit secrets/real data/hostnames, add telemetry, or call
third-party services (Phase 14 URL import sole off-by-default exception); never
publish db/backend/internal service ports — the single approved web/app
port with loopback default is the only exception; never use host network,
privileged mode or the Docker socket; never delete/rewrite git history, tagged
migrations or backups except the approved in-container automatic retention path
(ADR 0041 decision 2); no LICENSE file. Deployment is operator's — agent ships
config/scripts/docs, operator steps in docs/HANDOVER.md.

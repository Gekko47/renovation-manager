# Phase protocol (always on)
Source of truth: docs/IMPLEMENTATION_PLAN.md. Resume point: docs/PROGRESS.md.
Read AGENTS.md + docs/PROGRESS.md + current phase section (§15) and every
section it references before writing code. Check existing code/tests first.
Phase loop (§0.3, §15 gate): (1) write phase task list into docs/PROGRESS.md;
(2) vertical slice: models/migrations → services → serializers/views →
permission declarations → backend tests → make schema → UI → frontend tests →
e2e → docs; (3) run make ci, fix until green — never done because UI looks
right; (4) §0.6 checklist, update docs/PROGRESS.md + CHANGELOG.md;
(5) Conventional Commit on main, tag phase-N; (6) only then next phase.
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
publish db/redis/backend ports in compose.yaml, host network, privileged,
Docker socket; never delete/rewrite git history, tagged migrations, backups;
no LICENSE file. Deployment is operator's — agent ships config/scripts/docs,
operator steps in docs/HANDOVER.md.

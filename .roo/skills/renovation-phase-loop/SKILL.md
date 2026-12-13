---
name: renovation-phase-loop
description: Run one Renovation Manager implementation phase end-to-end (Phases 2-15) per docs/IMPLEMENTATION_PLAN.md §0.3/§15 — read the phase, vertical slice, make ci gate, §0.6 checklist, PROGRESS/CHANGELOG, tag phase-N. Use at the start of every phase, when resuming work, or when deciding which skill/mode to use next.
---

# Renovation Manager — phase loop

Source of truth: `docs/IMPLEMENTATION_PLAN.md`. Resume point: `docs/PROGRESS.md`.
Read `AGENTS.md` first. Work phase by phase; never skip ahead.

## Current state (verify in PROGRESS.md before acting)

- Phase 0 (foundation) and Phase 1 (accounts/auth) are done and tagged `phase-0`/`phase-1`.
- Phase 2 is blocked until a GitHub CI run is **observed** green (ADRs 0008–0014).
  Do not start Phase 2 on red/unobserved main; diagnose CI from the real log first
  (see `renovation-hardening-release` → `references/ci-lessons.md`).

## Procedure (plan §0.3)

1. Read the phase section in §15 and every section it references (§§3–14 as linked).
   Check existing code and tests before writing anything.
2. Write the phase task list into `docs/PROGRESS.md`. Pick skills/modes from
   [references/phase-map.md](references/phase-map.md).
3. Implement a vertical slice in this order: models/migrations → services →
   serializers/views → permission declarations → backend tests → `make schema` →
   UI → frontend tests → e2e → documentation.
4. Run `make ci` (and `make e2e` for user-visible changes). Fix until green.
   Never weaken a test, gate, or security check to pass.
5. Complete the §0.6 self-review checklist (below). Update `docs/PROGRESS.md`
   and `CHANGELOG.md`. Commit (Conventional Commits, `main`), tag `phase-N`.
6. Start phase N+1 only when the gate passes.

## §0.6 self-review checklist (every phase)

- [ ] Every new endpoint authenticated, project-scoped, capability declared (§5.3)
- [ ] Every serializer FK project-scoped; cross-project references rejected by test
- [ ] Multi-record writes in one transaction inside a service function
- [ ] Audited actions write an audit event (§4.5); no secrets/PII in logs/fixtures/errors
- [ ] `makemigrations --check` clean; migrations apply to empty + previous-phase DBs
- [ ] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`)
- [ ] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended
- [ ] New UI keyboard-operable, usable at 360px, passes axe in e2e
- [ ] Docs updated (`DATA_MODEL.md`, `ARCHITECTURE.md`, `EXTENDING.md`, `SECURITY.md` as relevant)

## Decisions and blockers (§0.4)

- Ambiguity → simplest secure option (security → correctness → simplicity → convenience),
  short ADR in `docs/decisions/NNNN-title.md` (template: [assets/adr-template.md](assets/adr-template.md)), continue.
- Library behaviour differs from plan → follow the library, keep intent, ADR it.
- External blocker → `docs/BLOCKERS.md` (what, impact, workaround), continue independent work.
  Never claim a verification you did not observe (local simulation ≠ GitHub-green).
- New ideas → `docs/IDEAS.md` only. Deployment is the operator's; list steps in `docs/HANDOVER.md`.

## Navigation

- Phase-by-phase apps, tests, skills and best modes: [references/phase-map.md](references/phase-map.md)
- Validate these skills after editing: `python3 scripts/check_skills.py` (from this skill dir)

---
name: renovation-phase-loop
description: Run one Renovation Manager completion phase (R0-R8) end-to-end per docs/plans/completion-plan.md — read the phase, vertical slice, make ci gate, self-review checklist, PROGRESS/CHANGELOG, PR. Use at the start of every phase, when resuming work, or when deciding which project skill to use next.
---

# Renovation Manager — phase loop

What is left to build: `docs/plans/completion-plan.md` (decisions: ADR 0064).
Resume point: `docs/PROGRESS.md`. Read `AGENTS.md` first.

Section numbers (§) in these skills refer to the historical `docs/IMPLEMENTATION_PLAN.md`.
Its domain rules still apply unless a later ADR changed them.

## Procedure

1. Read the phase in the completion plan, plus any UX plan section or ADR it names.
   Check existing code and tests before writing anything.
2. Branch from `main`. Write a short task list with `superpowers:writing-plans`.
3. Implement a vertical slice in this order: models/migrations → services →
   serializers/views → permission declarations → backend tests → `make schema` →
   UI → frontend tests → e2e → documentation.
4. Run `make ci`, and `make e2e` for user-visible changes. Fix until green.
   Never weaken a test, gate, or security check to pass.
5. Complete the checklist below. For endpoint changes, run the `access-control-reviewer`
   agent. Add brief entries to `docs/PROGRESS.md` and `CHANGELOG.md`.
6. Open one PR per phase. Do not tag: the owner pushes release tags.

## Self-review checklist (every phase)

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

- How phases 2–15 were built, with their register ids (historical): [references/phase-map.md](references/phase-map.md)
- Validate these skills after editing: `python3 scripts/check_skills.py` (from this skill dir)

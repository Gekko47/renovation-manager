# Agent rules for Renovation Manager

Source of truth: the implementation plan in `docs/IMPLEMENTATION_PLAN.md` (copy of `renovation_app_implementation_plan_v2.md`).
Resume point: `docs/PROGRESS.md`. Work phase by phase; do not skip ahead.

## Every task
1. Read the phase section and `docs/PROGRESS.md`. Check existing code and tests first.
2. Smallest coherent change. Follow the layering in plan 3.3 (`make layers`).
3. Writes go in `services.py` inside `transaction.atomic()`; views only call services and selectors.
4. Every endpoint: authenticated, project-scoped, capability declared, external redaction considered.
5. Tests with the change. Run `make ci` before finishing a task.
6. Regenerate `backend/openapi.yaml` and frontend types (`make schema`).
7. Ambiguity: choose the simplest secure option, write an ADR in `docs/decisions/`, continue.

## Never
- Disable CSRF, auth, throttling or permission checks; wildcard CORS or hosts.
- Commit secrets, real data or real hostnames; add telemetry; call third-party services.
- Publish db, redis or backend ports; use host network, privileged mode or the Docker socket.
- Use floats for money; return money as anything but decimal strings.
- Hard-delete business records; edit audit rows, price history or issued revisions.
- Add features that are not in the plan (note them in `docs/IDEAS.md`).

## Done means
`make ci` green, phase tests present, checklist in plan 0.6 complete, PROGRESS.md updated, commit tagged `phase-N`.

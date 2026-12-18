# Layering checklist (§3.3) and per-app modules

| Layer | Apps | Phase introduced |
|---|---|---|
| 0 | `core` | 0 ✓ |
| 1 | `accounts` | 1 ✓ |
| 2 | `audit` | 2 |
| 3 | `projects` | 2 |
| 4 | `media` | 4 |
| 5 | `requirements`, `suppliers`, `imports` | 3, 5, 14 |
| 6 | `products` | 6 |
| 7 | `decisions`, `comments`, `visits` | 8, 8, 7 |
| 8 | `purchasing` | 9 |
| 9 | `budgets` | 10 |
| 10 | `exports` | 11 |
| 11 | `dashboard` | 3 |

## Per-app modules (create only those needed)

- `models.py` data + constraints only · `services.py` all writes · `selectors.py` reads/`visible_to`
- `serializers.py`, `views.py`, `urls.py`, `permissions.py` (capability declarations),
  `tasks.py` (Procrastinate), `workflow.py` (state tables), `tests/`

## Pre-merge checks for a new app/resource

- [ ] `.importlinter` updated at the correct layer; `make layers` passes
- [ ] No lower→higher FK; `media` links via `target_type`+`target_id` registry only
- [ ] Direct `project` FK on every project-owned model; same-project checks in service/`clean()`
- [ ] Partial uniques/CHECKs from §4.2 present (e.g. one active membership per user,
      one approved decision per exclusive requirement, one cover asset per target)
- [ ] `capability_map` complete; permission-matrix test extended (access-control skill)
- [ ] Audit events from §4.5 emitted in-transaction; metadata whitelisted (ids/enums/amounts)
- [ ] Migrations apply to empty DB and previous phase's seeded DB; `makemigrations --check` clean
- [ ] `make schema` run; both generated files committed; `make ci` green

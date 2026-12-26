# Capabilities (§5.1) and external visibility (§5.2) — condensed

Source of truth: plan §5.1/§5.2 and (from Phase 2) `projects/capabilities.py` /
`projects/visibility.py`. If this file and the plan disagree, the plan wins — fix this file.

## Capability matrix

Roles: `owner`/`editor` = internal; `builder`/`viewer` = external. Flags apply to external
roles only (except `can_approve`, editor-only grant).

| Capability | Owner | Editor | Builder | Viewer |
|---|:-:|:-:|:-:|:-:|
| `project.view` | ✓ | ✓ | ✓ | ✓ |
| `project.manage` | ✓ | – | – | – |
| `members.manage` | ✓ | – | – | – |
| `catalog.write` | ✓ | ✓ | – | – |
| `internal.view` | ✓ | ✓ | – | – |
| `media.upload` | ✓ | ✓ | – | – |
| `decisions.propose` | ✓ | ✓ | – | – |
| `decisions.approve` | ✓ | only if `can_approve` | – | – |
| `comments.write_shared` | ✓ | ✓ | ✓ | – |
| `budget.manage` | ✓ | – | – | – |
| `budget.view` | ✓ | ✓ | flag | flag |
| `prices.view` | ✓ | ✓ | flag | flag |
| `orders.write` | ✓ | ✓ | – | – |
| `orders.view` | ✓ | ✓ | flag | flag |
| `schedules.issue` | ✓ | ✓ | – | – |
| `schedules.view` | ✓ | ✓ | shared revisions only | shared only |
| `reports.export` | ✓ | ✓ | – | – |
| `audit.view` | ✓ | – | – | – |

`GET /projects/{id}/` returns `my_membership` (role, flags, resolved capabilities) — the UI
gates on this; the backend remains the authority.

## External visibility (§5.2) summary

- Project: name/description/address/currency/price basis/timezone only.
- Categories/rooms: all non-archived, `internal_notes` stripped.
- Requirements: only `EXTERNAL_VISIBLE` statuses (`approved`, `ready_to_purchase`, `ordered`,
  `partially_delivered`, `delivered`, `installed`, plus `on_hold` paused from one of those);
  `internal_notes` + `estimated_unit_cost` stripped.
- Options: approved only (others 404); offers: preferred offer of a visible option only;
  prices only with `prices.view`. Suppliers: no direct access (403), nested data only.
- Never: visits, decisions, audit, internal comments. Comments: `shared` only.
- Assets: `visibility=shared` only. Budget/orders: flag-gated; order price fields stripped
  without `prices.view`. Revisions: `shared_with_external` only; `include_prices` revisions
  additionally need `prices.view`. Dashboard: reduced counts (+ deliveries if `orders.view`).

## Membership lifecycle

Active = `revoked_at IS NULL` and not expired. Unique `(project, user)` among non-revoked.
Invitations: 32-byte token, SHA-256 hash at rest, shown once, 7-day expiry, single-use,
revoked on revoke; accept creates user (`can_create_projects=false`) or requires login as
that email. Last-owner protection and archived-project read-only are service-enforced (Phase 2).

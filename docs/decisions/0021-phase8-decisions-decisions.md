# ADR 0021 — Phase 8 decisions and comments (expert-review resolutions B1–B4, M1–M11)

Status: adopted 2026-12-14 (expert plan review; implemented literally).
Scope: Phase 8 (`decisions` + `comments`, layer 7 sub-layers). No commit/tag in
the implementing subtask — the orchestrator reviews, then commits + tags
`phase-8`. Phase 8 is Decisions and comments (plan §15 Phase 8), NOT purchasing
(Phase 9). Money appears only as the decision `quantity` Decimal string; no
totals. S17 (idempotency) is Phase 9/11, not Phase 8.

## B1 — Timeline ownership and layering

The unified timeline lives in the `decisions` app at
`GET …/requirements/{id}/history/` (merged `created_at`-ordered list with a
`kind` discriminator: `requirement_status`, `option_status`, `decision`,
`comment`). Decisions URLs are included before requirements URLs in
`backend/config/urls.py`; the requirements `history` action is removed.
Sub-layering in `backend/.importlinter`: `decisions > comments > visits`, so
decisions may import comments selectors. Timeline is `internal.view` only
(external → 403 capability-first). Frontend `getRequirementHistory` shape is
updated to the unified item type.

## B2 — System transitions

Owning apps expose system services beside the manual ones:
`set_option_status_system` in products (beside `change_option_status`) and
`set_requirement_status_system` in requirements (beside
`transition_requirement`). Each validates an explicit system-pair table,
writes the status-event row + audit event exactly once, and is callable only
from higher-layer services — never from an endpoint. Table-driven tests cover
every system pair (allowed and rejected).

System pairs:
- Option: `candidate|shortlisted → approved`, `approved → shortlisted`.
- Requirement: pre-decision group or `ready_to_purchase → approved`;
  `approved|ready_to_purchase → awaiting_decision` (revoke path, only when no
  other approved decision remains — the decision service decides);
  pre-decision group `→ awaiting_decision` (propose path).

## B3 — Auto-decline and archive hooks

A hook registry in products (precedent: `register_archive_guard` in
requirements `workflow.py`, media targets). The decisions app registers its
decline hook from `ready()`, invoked inside the reject transaction in
`change_option_status` (lock decision, decline, audit `decision.declined`).
The same mechanism blocks option archive while a proposed/approved decision
exists (`archive_option` was unconditional).

## B4 — `decision_in_use` seam

Registry hook in decisions (`register_decision_in_use_guard`, default False).
Phase 9 registers the real check (non-cancelled order line references the
decision). Tests: fake guard → approve-supersede and revoke return 409
`decision_in_use` with no state change; default → supersede succeeds.

## M1 — Comment visibility capabilities

POST `visibility=internal` requires `internal.view`; `visibility=shared`
requires `comments.write_shared`; viewer has neither (403). Reads: internal
members see all; external members see shared comments only on visible targets
(hidden target → 404).

## M2 — Decision capabilities

Approve + revoke = `decisions.approve`; decline = `decisions.propose`.
Matrix pins editor-without-`can_approve`: propose 201, decline 201, approve
403, revoke 403.

## M3 — Reason and decider fields

Nullable `reason` ≤500 on `Decision`, set on decline/revoke, stored on the row
only — never in audit metadata. `decided_by`/`decided_at` updated on every
terminal transition; the original approver is preserved in the
`decision.superseded` audit metadata.

## M4 — Revoke / approve requirement status

Revoke → requirement `awaiting_decision` only if no other approved decision
remains, else it stays `approved`. Approve from `ready_to_purchase` →
`approved`; approve while `on_hold`/`cancelled`/archived/`ordered`+ → 409
`invalid_transition`.

## M5 — Validation

Propose → 409 for archived requirement or status
`ordered|partially_delivered|delivered|installed|cancelled` (proposing a
superseder while `approved` is allowed). Option must be same-project,
same-requirement, non-draft, non-rejected, non-archived at propose AND
approve; approve accepts `candidate|shortlisted` options. Duplicate
(requirement, option) proposed/approved → 409 `conflict` (partial-unique
`IntegrityError` mapped, never 500).

## M6 — `allow_multiple_selections` immutability

Immutable once any decision exists → 400. Enforced via a decisions-registered
guard in the requirements workflow registry (registered from decisions
`ready()`), checked in `update_requirement`.

## M7 — Requirement archive guard

Requirement archive blocked 409 while a proposed/approved decision exists
(decisions registers a guard via the `archive_guard_veto` registry).

## M8 — Comment endpoints

Project-level `/projects/{pid}/comments/`. POST exactly one of
requirement/option (both/neither → 400; DB CHECK mirrors). GET
`?requirement=`/`?option=` (both → 400). No PATCH/DELETE. Timeline includes
option-comments of the requirement's options (internal only).

## M9 — Audit events

Added to `backend/apps/audit/events.py`: `comment.created` (ids + visibility
enum only, never body) and `decision.proposed|approved|declined|revoked|
superseded`. Approve/revoke emit decision + option + requirement events
exactly once each via the B2 system services.

## M10 — Concurrency (S16)

Lock order requirement → decision → option everywhere. Test
`test_s16_concurrent_approvals_leave_one_approved` (`transaction=True`,
barrier, per-thread connections): two different proposed decisions → exactly
one approved (loser superseded/409); same decision twice → one 200, one 409.
SQLite lock proof is PostgreSQL/CI-backed; the partial uniques guarantee the
invariant regardless.

## M11 — Frontend

New `features/decisions/` + `features/comments/` (api/hooks/schemas/
components/index.ts public surface only). Decision section on requirement
detail (propose form, approve/decline/revoke confirm dialogs stating
consequences, supersede warning), comment threads (internal/shared selector)
on requirement page + option detail. External members fire NO decisions query
(enabled-gating). Quantity is a decimal string only via `lib/money` display
patterns, zod-validated.

## Minors

Singular `note` needs no visibility classification; quantity >0 only, no cap
in Phase 8; `reason` optional ≤500, prompted in UI; FK `on_delete=PROTECT`
for requirement/option/supersedes; comment CHECK exactly-one-target.

# 0025 — Phase 12 external access and builder portal decisions

Status: accepted (2026-12-15). Expert plan review BLOCKING 1–4, MAJOR 5–9,
MINORs; this ADR pins resolutions (simplest secure option, plan §0.4) before
coding. No new app (plan §15 Phase 12); no `.importlinter` change — the expiry
task lives in layer-3 `projects` and imports layer-2 `audit` only.

## Context

Phases 2–11 pre-implemented most external-member behaviour (capabilities §5.1,
visibility §5.2, active-membership checks, S04 matrix, scattered S05 tests,
reduced external dashboard, priced-revision gate). Phase 12 must complete:
the daily `note_expired_memberships` task (§8/§15), a unified S05 sweep over
roles × flags with response-body assertions, builder-portal UI polish (§15,
§10.2), viewer read-only proof, and e2e journey 6 (§13). The plan is silent or
ambiguous on five points, pinned below.

## Decisions

- **BLOCKING-1 Expiry noting (dedupe field).** `Membership.expired_noted_at`
  (nullable `DateTimeField`, one `projects` migration) is the once-per-
  membership dedupe marker. Daily Celery task
  `apps.projects.tasks.note_expired_memberships` (beat schedule 86400s in
  `config/settings/base.py`) selects **ids only** where
  `revoked_at IS NULL AND expires_at IS NOT NULL AND expires_at <= now AND expired_noted_at IS NULL`. For each id, service
  `note_expired_membership(id)` runs in `transaction.atomic()`: `select_for_update`,
  recheck (revoked null, expired, not yet noted), set `expired_noted_at=now`, and
  `audit.record(project_id, actor=None, membership.expired_noted, "membership", id)`
  in the same transaction. Re-running is a no-op (idempotent). If `change_member`
  later sets `expires_at` to null/future (membership active again), `expired_noted_at`
  is cleared so a subsequent expiry is noted once more; setting a past expiry on an
  already-noted membership keeps the marker. `expired_noted_at` is NOT exposed in
  `MembershipSerializer` (internal bookkeeping; no schema change for it).
- **BLOCKING-2 Last-owner expiry.** Invariant (§4.2): every project keeps at least
  one active owner at all times. Setting a finite `expires_at` on an owner is
  rejected (409) unless another owner is **non-expiring** (`expires_at IS NULL`).
  Merely being active at the expiry instant is insufficient: two owners with
  staggered finite expiries would orphan the project when the later lapses.
  Demotion/revocation of an active owner likewise requires another non-expiring
  owner, closing the sequence "set A expiry, then demote B". The same
  non-expiring-owner check applies when an owner invitation with finite
  `membership_expires_at` is accepted.
- **BLOCKING-3/MAJOR-8 Unified S05 sweep.** New
  `backend/tests/security/test_s05_full_sweep.py`: builder/viewer × all 8 flag
  combinations (`can_view_prices`/`can_view_budget`/`can_view_orders`) = 16 actors
  against one rich project fixture. GET sweep asserts status per flag
  (budget/orders 403 without the flag; priced revisions hidden without
  `prices.view`) and response-body sentinel absence (internal notes, rejected/
  candidate options, candidate requirements, internal assets, visits, decisions,
  internal comments, member emails, distinctive money values) whenever the actor
  lacks the right. Verb sweep asserts viewer writes → 403/404 with no mutation on
  every write route family, and builder cannot approve/decline/propose, reject
  options, or write catalog/orders/budget/members. Money-signal checks: comparison
  `foreign_currency_prices`/`unpriced` counters are present but neutralized to
  `0`/`false` without `prices.view`, order totals and approved-items prices are
  stripped, and the dashboard budget block is omitted without the corresponding
  capability (existing per-app behaviour re-verified in the sweep).
- **BLOCKING-4 Member-list redaction.** §5.2 is silent on the members list.
  External members keep `project.view` list access (role/flags of members are
  project metadata they may need), but `MembershipSerializer` redacts `user`,
  `user_email` and `display_name` for external actors (internal actors unchanged).
  The frontend hides the Members nav/page for external roles. Invitations remain
  `members.manage`-only.
- **MAJOR-5 "Approved selections" definition.** No new route (§10.2 has none):
  for builder/viewer the existing `/projects/[id]/requirements` route is labelled
  "Approved selections" (backend already restricts externals to
  `workflow.EXTERNAL_VISIBLE` requirements with approved options only). External
  nav = Overview, Approved selections, Rooms (§5.2: externals see non-archived
  rooms/categories), Files (shared assets only, backend-enforced), Schedules,
  Orders (only with `orders.view`), Budget (only with `budget.view`, §5.2).
  Internal nav unchanged except Members is shown only with `members.manage`.
  External pages carry visible "shared with you" labelling (shell status line +
  Approved selections heading note; schedules already label shared revisions).
- **MAJOR-6 Revoke/expiry UI messaging.** Generic only: the shell maps 403+404 to
  the existing `NotFoundState` ("This project is not available…"). Distinguishing
  expired/revoked/nonexistent would violate §5.3 indistinguishability. No copy
  change beyond keeping the generic wording.
- **MINORs.** 360px viewport in e2e (stricter than §13's 390px); coverage gates
  remain deferred/report-only (ADR 0004) — no percentages claimed; stale
  `PROGRESS.md` "Next" line superseded by the Phase 12 task list.

## Expert-review fix addendum (2026-12-15)

- **MAJOR-1 Last-owner race.** `change_member`, `revoke_member` and
  `accept_invitation` now take `select_for_update()` on the project row
  (`_lock_project_for_owners`) before evaluating the non-expiring-owner guard;
  member operations also row-lock the target membership. Concurrent owner
  changes therefore serialize and the second observes the first's committed
  result instead of both reading the pre-change owner set. Two-thread
  `transaction=True` tests (expiry-vs-expiry and demote-vs-expiry) mirror the
  S16 barrier pattern, assert `[200, 409]` and that a non-expiring owner
  remains; they skip on SQLite (no row locks) and run on PostgreSQL in CI.
- **MAJOR-2 S05 sweep completeness.** The full sweep now enumerates every
  external GET family with sentinels: projects list, member detail,
  invitations list/detail, audit-events list/detail, supplier/category detail,
  shared/internal asset detail and content, priced revision CSV, and
  budget-summary/requirements/comparison reports (correct paths without a
  trailing slash, 403 capability-first). The previous report probe used a
  trailing slash and asserted an accidental 404; it is corrected to the real
  route and 403 expectation.
- **`issued_by_name` decision: shareable document attribution.** External
  members see `issued_by_name` on shared schedule revisions (and inside the
  shared PDF) because it attributes the issued document — the same attribution
  already embedded in the PDF cover — and is not a member-directory listing.
  Bulk member identity redaction (`user`, `user_email`, `display_name` on the
  members endpoints) remains in force; `issued_by_name` is a deliberate,
  documented exception pinned by
  `test_s05_issued_by_name_is_shareable_document_attribution` (positive
  sentinel presence on a shared revision, absence on the members list).
- **MAJOR-3 Invitation/revoke guard coverage.** Tests cover accept blocked
  (finite owner invitation with no non-expiring owner → 409, user rollback,
  invitation still pending), accept allowed (one non-expiring owner exists →
  201), and revoke blocked (revoking the last non-expiring owner → 409) while
  revoking a finite-expiry owner with a non-expiring owner present succeeds.
- **Fail-closed member serializer.** `MembershipSerializer` now redacts
  identity fields whenever the member context is absent or belongs to another
  project (previously it failed open); the invitation-accept view passes the
  newly created membership explicitly as context.

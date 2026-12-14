# 0015 — Phase 2 ambiguity decisions (expert review of IMPLEMENTATION_PLAN.md)

Context: Expert (code-reviewer) review of `docs/IMPLEMENTATION_PLAN.md` v2.0
before Phase 2 found the plan implementable as written for Phase 2, with the
ambiguities below. Per plan 0.4 the simplest secure option is chosen and
recorded here; the plan itself is not rewritten.

Findings (severity for Phase 2):
- F1 (high, resolved): 5.4 `can_approve` is "true for owners; may be granted
  only to editors" — contradictory as a stored field. Decision: stored flag
  is meaningful only for editors; owners derive `decisions.approve` from
  role. Setting `can_approve=true` for non-editors is rejected (400);
  role change away from editor clears it.
- F2 (high, resolved): 5.4 invitation accept cases (existing account not
  logged in / logged in as different email / already a member) unspecified.
  Decision: no account -> create user (`can_create_projects=false`);
  logged in as the invited email -> accept; logged in as another email ->
  403; not logged in but account exists -> 401 (must log in first);
  already an active member -> 409 `conflict`. Invalid/expired/revoked/
  accepted token -> 400 generic (token is the secret; no oracle beyond it).
- F3 (medium, resolved): duplicate pending invitations for one email are
  unspecified. Decision: creating an invitation revokes prior pending
  (unaccepted, unrevoked, unexpired) invitations for the same
  project+email in the same transaction.
- F4 (medium, resolved): currency/`price_basis` lock (4.2) references
  prices/allocations/orders that do not exist until Phases 6/9/10.
  Decision: `projects/services.project_currency_locked()` checks those
  models via the app registry when installed, else False; PATCH of
  `currency`/`price_basis` when locked -> 409 `conflict`.
- F5 (medium, resolved): audit append-only trigger (4.2) is PostgreSQL
  SQL, but local tests run SQLite (ADR 0005). Decision: vendor-branched
  trigger creation (PostgreSQL + SQLite `RAISE(ABORT)`), reverse SQL
  drops it; S18 asserts UPDATE/DELETE raise on both.
- F6 (medium, resolved): `ProjectOwnedModel` cannot live in `core`
  (layer 0) with a concrete FK to layer-3 `projects.Project`. Decision:
  define `ProjectOwnedModel`/`ArchivableModel` in `projects/models.py`
  (higher layers import downward); `core` keeps UUID/Timestamped bases.
- F7 (low, resolved): members list capability is unnamed in 5.1.
  Decision: list = `project.view` (any active member); patch/revoke =
  `members.manage`; invitations list/create/revoke = `members.manage`;
  audit list = `audit.view`. Archived project: reads allowed, all
  writes except `restore` -> 409 `conflict`.
- F8 (low, resolved): frontend route groups in 3.4 (`(app)/projects/...`)
  differ from the shipped flat structure (Phase 1). Decision: keep flat
  `/projects`, `/projects/[id]`, `/projects/[id]/members|settings|audit`,
  `/invite/[token]`; features under `frontend/src/features/projects/`.

Consequence: Phase 2 implements F1–F8 as above; later phases extend the
permission matrix and visibility guard rather than revisiting these.

## Addendum (review fixes)

Independent Phase 2 review fixes, recorded per plan 0.4:

- List-path redaction: `ProjectViewSet.list()` resolves one active
  `Membership` per project for the requesting user in a single query and
  passes a `membership_map` in serializer context; `RedactingMixin`
  resolves the member per instance (`context["member"]` if it matches,
  else the map). If no member resolves, the safe default is to redact
  external-sensitive fields (`default_tax_rate`, `created_by`) rather
  than assume internal. Detail/retrieve keeps the single resolved member.
- External `created_by` redaction: external (builder/viewer) members do
  not receive `created_by` on project representations (list or detail).
- Last-owner expiry rule: expiring the sole active owner (PATCH
  `expires_at` in the past) is treated like demotion/revocation —
  `_ensure_not_last_owner` runs before save when the resulting state
  would not be an active owner (409 `conflict`, membership unchanged).
- Role-change flag clearing (F1): on role change, flags that no longer
  apply are cleared before validation (`can_approve` unless editor;
  `can_view_*` for internal roles), then explicitly provided values are
  overlaid and validated — explicit `can_approve=true` for a non-editor
  still fails (400).
- Malformed UUIDs: invalid project/member UUIDs return the 404
  `not_found` envelope (`ValidationError` caught alongside
  `DoesNotExist`/`ValueError`/`TypeError`), never 500.
- Audit metadata guard: validation is recursive over nested dicts/lists;
  forbidden key parts anywhere are rejected, as are string values that
  look like emails (`@` with a dotted domain) or URLs (`://`). UUIDs,
  enums, numbers, booleans, `None`, and simple labels remain allowed.
- Invitation email: dispatch is deferred with
  `transaction.on_commit(...)` (hashing-only storage unchanged); a
  dispatch failure logs a warning without token/email and does not roll
  back the invitation.
- `ProjectScopedPrimaryKeyRelatedField` visibility: deferred to the
  first writable project-owned FK (Phase 6), with a required
  cross-project rejection test at that time; Phase 2 serializers have no
  writable project-owned FKs.

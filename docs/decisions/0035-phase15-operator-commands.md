# ADR 0035 — Phase 15 operator commands and verification contracts

Status: Accepted (2026-12-16; updated after final review F8/F9).
Scope: `seed_demo`, `anonymise_user`, `verify_restore`, `storage_check` and
`verify_media` contracts (plan §4.1, §5.4, §14.1; ADR 0007; review B8/B13;
final-review F8/F9 wording fixes).

## Context

Plan §5.4 lists `seed_demo` and `anonymise_user` as operator commands, and
§14.1 requires `storage_check`, `media_audit`, `verify_media` and
`verify_restore`. ADR 0007 deferred `anonymise_user` and `seed_demo`; the Phase
15 review found them absent, `verify_restore` absent, `verify_media
--write-manifest` omitting asset paths and writing inside `MEDIA_ROOT`, and
`storage_check` only checking writability. User rows are never hard-deleted
(plan §4.1).

## Decisions

1. **`seed_demo`.** A management command allowed only when the environment
   variable `APP_ENV` is explicitly set to exactly `development` or `test`; it
   refuses (non-zero exit with a clear message) in production or any
   other/unset environment. An unset `APP_ENV` refuses even when the Django
   settings module falls back to development (the environment must opt in
   explicitly), and production settings are always refused. It creates only
   obviously fictional data with deterministic demo markers, sufficient for
   fresh-clone verification and S24 seeded restore: demo users/roles, a project,
   rooms and categories, requirements, suppliers/branches, options/offers/prices,
   a visit, a decision, a purchase order and a budget allocation, plus any demo
   media fixture stored under `MEDIA_ROOT` through normal storage. It is
   idempotent via deterministic keys/`get_or_create`: re-running does not
   duplicate, overwrite or delete existing data. It never uses real personal
   data or secrets and prints only a non-sensitive summary.
2. **`anonymise_user`.** An operator command that never hard-deletes the user
   row; historical records continue pointing at it per plan §4.1/ADR 0007. It
   sets `anonymised_at`, sets `is_active=False`, replaces `email` and
   `display_name` with non-identifying, unique placeholders (for example
   `anonymised-<uuid>@invalid` / a placeholder display name), increments
   `session_epoch` to revoke sessions, and makes authentication impossible by
   setting an unusable password, marking unused password-reset tokens used and
   deleting TOTP/static MFA devices. It revokes the user's active memberships
   and pending invitations addressed to the old email (auditing each as
   `membership.revoked` with cause `user_anonymised`), **except** an active
   sole-owner membership, which is deliberately left active so the project
   keeps an active owner. It records a `user_anonymised` security event and
   `user.anonymised` audit events in affected projects. No user or business
   rows are deleted; historical references remain, and the command is safe to
   re-run for an already anonymised user. No PII or secrets are printed.
3. **`verify_restore`.** Implements the ADR 0030 contract: read-only verification
   with `--summary FILE` (required), `--manifest FILE` and optional
   `--media-dir DIR`; checks migrations at head, row counts against the recorded
   summary, and manifest path/size/sha256 when a media directory is supplied;
   exits non-zero on any mismatch with clear errors; `--write-summary FILE`
   writes the summary used by `backup.sh`. No database or media mutation.
4. **`storage_check`.** Checks that the media marker exists, that the storage
   directory is writable via a temporary probe that is cleaned up (no business
   data touched), and that free space is at least `MEDIA_MIN_FREE_MB` (default
   1024 MiB, documented as operator-adjustable). It exits non-zero with a clear
   message on any failure.
5. **`verify_media`.** `verify_media --write-manifest PATH` writes a
   `schema_version: 1` JSON manifest containing `{id, path, size_bytes, sha256}`
   for every ready, non-deleted asset, where `path` is the storage path relative
   to `MEDIA_ROOT`. `PATH` is required and must be outside `MEDIA_ROOT`; the
   command refuses a path inside the media root and fails non-zero if ready
   asset bytes are missing/unreadable. Report/verification mode checks stored
   files against DB metadata without mutating assets. `media_audit` remains
   report-only.
6. **Tests and documentation.** Add tests for refusal outside development/test,
   fictional/idempotent seeding, anonymisation semantics and non-deletion,
   `verify_restore` mismatch cases, and `storage_check`/`verify_media` failure
   modes. Every documented operator command in `docs/OPERATIONS.md`,
   `docs/BACKUP_AND_RECOVERY.md` and `docs/HANDOVER.md` is actually run during
   Phase 15 documentation verification.

## Consequences

Demo seeding cannot run without an explicit development/test `APP_ENV` and is
repeatable; user anonymisation preserves referential history and blocks access
without deleting users or business rows, while deliberately cleaning up
memberships/invitations (keeping an active sole-owner membership) and writing
security/audit events; backup and restore share one manifest/summary contract
with explicit, testable failure behavior. Operator documentation can reference
verified command contracts.

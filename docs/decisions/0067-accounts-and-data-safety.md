# ADR 0067: Accounts and data safety

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Implements ADR 0059 and completion plan phase R6; changes ADR 0007 (sign-in throttle, session
  length) and ADR 0025 (archived projects) in the points below

## Decision

1. **Lockout per typed address.** Four wrong passwords are free. From the fifth on, each attempt
   first takes a lock and only then checks the password, so parallel guesses gain nothing: 1 minute
   for failures 5 to 7, 5 minutes for 8 and 9, 15 minutes from 10. Failures count for 24 hours. The
   limit of 30 attempts per 15 minutes per IP address stays. A correct password, a password reset
   or `manage.py unlock_account` ends the lock. It applies to unknown addresses too, so it does not
   reveal who has an account. At the tenth failure a real account gets one email, if email is set
   up. If the counter cannot be read, sign-in is refused.
2. **Passwords have 12 to 30 characters** and must not be in a bundled list of leaked ones (46,132
   entries of that length from SecLists, MIT). Nothing is looked up online. Longer passwords that
   already exist keep working. Production does not start when the list is missing or changed.
3. **Two-factor authentication stays optional.** An owner can require it from a member; only that
   project stays closed until it is set up. The operator can require it from everyone who can create
   projects with `REQUIRE_ADMIN_MFA=true`.
4. **Guests sign in again after 14 days** (`SESSION_EXTERNAL_ABSOLUTE_SECONDS`). A guest is someone
   who is only a builder or viewer and cannot create projects. Others keep 30 days.
5. **Archiving closes a project for builders and viewers:** 404, and it leaves their list. Their
   memberships stay, so restoring gives access back.
6. **Edit conflicts:** items and alternatives carry an `ETag` made from `updated_at`. A `PATCH` with
   `If-Match` is refused with 412 `edit_conflict` when the record changed since. The check runs under
   the row lock. Without the header the last write wins, which the offline queue relies on. The form
   offers their version or saving yours anyway.
7. **Project export:** owners only, one at a time, made by the worker: CSV files, photos and a
   README in one zip. It is kept for 7 days, the newest replaces older ones, and it is not part of
   backups. An export that has not finished after 6 hours counts as failed.
8. **Storage:** new photos are stored at no more than 2,048 px on the longest side. Existing ones
   are not changed. Below `MEDIA_LOW_SPACE_MB` (5 GB) people who can create projects see a warning.

## Consequences

- Someone who knows an address can keep its sign-in locked. Open sessions keep working, and a
  password reset or the operator can end it. Locking per address and IP would let a guesser with
  many addresses continue, so this was accepted.
- An export contains prices and internal notes. The page says so.
- The list of leaked passwords is a snapshot; `scripts/build_breached_passwords.py` renews it.
- Permanent deletion of a project stays out (no hard deletes).
- Three migrations, all additive. No new security register row: S05, S09, S32 and S43 were extended.

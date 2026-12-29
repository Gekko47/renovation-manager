# ADR 0074: Django 6.1, PostgreSQL 18 and cosign 3

- Status: accepted (2026-12-29)
- Date: 2026-12-29
- Requested and approved by the owner
- Amends the "Not upgraded" list of ADR 0073

## Context

ADR 0073 held back Django 6.1, PostgreSQL 18 and cosign 3 by choice. The application is in
development and no user data needs to be kept, so the owner asked for all three.

## Decision

1. Django 6.1 now; 6.2, the next long-term support release, when it is published. Email is set up
   with `MAILERS`. The `EMAIL_*` environment variables keep their names. Running without SMTP stays
   supported, so production silences Django's `mail.E001` when `EMAIL_HOST` is empty, and only then.
2. PostgreSQL 18.7. The data volume is mounted at `/var/lib/postgresql`, as the official image
   requires from 18. No automatic data migration.
3. The app image takes `postgresql-client-18` from the PostgreSQL project's apt repository, because
   Debian 13 ships 17 and an older `pg_dump` cannot dump an 18 server. The signing key is pinned by
   checksum.
4. cosign v3.1.7 with `cosign-installer` v4.1.4.

TypeScript 7 waits for `typescript-eslint` (see `docs/IDEAS.md`).

## Consequences

- A PostgreSQL 17 data directory does not start on 18. Keep data by backing up on 17 and restoring
  into an empty 18 directory.
- The image build now depends on `apt.postgresql.org`. A changed signing key fails the build.
- cosign 3 stores signatures and attestations in the Sigstore bundle format. Verify releases signed
  with it using cosign 3. Signing is only fully proven by the next tagged release.

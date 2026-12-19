# ADR 0056 — OCR capture and suggestions: approved plan, sandbox, queue, retention and S46–S49

Status: Accepted (2026-12-19).

## Context

The UX revision plan proposes a new OCR suggestion capability for store cards,
product labels and price tags. It reverses the legacy v1 non-goal “AI image
extraction” recorded in `docs/IMPLEMENTATION_PLAN.md` §1.2 and noted in
`docs/IDEAS.md`; decision-log A6 keeps OCR in scope for this work.

The post-consolidation runtime provides the relevant controls: image-only
magic-byte uploads and sandboxed re-encoding (`apps/media/sandbox.py`,
`apps/media/sandbox_decode.py`), Procrastinate on PostgreSQL with the existing
`app` runner consuming the `default` queue, the optional `importer` profile, and
the canonical S01–S45 security register. On 2026-12-19 the owner approved OCR
per the implementation plan (owner decision 2).

## Decision

Approve and implement the OCR suggestion capability in phase U7 as follows:

- **Owner/feature gating:** `FEATURE_OCR_IMPORT=false` by default in base,
  release and Compose configuration; the feature is enabled only by explicit
  owner/operator configuration after the U7-T4 evaluation/review. `/auth/me/`
  exposes an additive `features.ocr_import` boolean so the UI hides every OCR
  control and fires no OCR requests when disabled. Feature-off requests return
  a deterministic fail-closed `404` after authentication/capability ordering
  (consistent with URL import); no public endpoint is added.
- **Backend choice:** default **option B, local Tesseract**
  (`OCR_BACKEND=none|tesseract|http`; `none` disables, `tesseract` runs offline
  in the image, `http` is an admin-configured service endpoint only — never
  user-supplied, validated/allowlisted in production checks, never called from
  the browser). Default when enabled is `tesseract`; no external service or
  network call is required or enabled by default.
- **Queue/topology:** run OCR as a Procrastinate task on the existing
  `default` queue in the existing `app` worker with a concurrency semaphore of
  **1**, id-only task arguments, reload/recheck of feature flag/project/asset/
  target/state/capabilities, bounded retries and sanitized failures. No new
  Compose service or published port is added by default. Measure memory/CPU
  against the `app` container limit; if the limit is insufficient, record a
  further ADR and use an optional `ocr` profile/worker in the same image
  (private network, media volume read-only, no published port, never the
  `importer`), updating S22/S39/S40/Compose tests. OCR never runs in the
  `importer` (no media key/volume).
- **Sandbox and input:** `apps/ocr/sandbox.py` plus a child executable using the
  same bounded parent/child pattern as media decode — minimal environment
  (no Django settings/secrets), RLIMIT memory/CPU, wall timeout, temporary
  directory only, local English Tesseract data. The worker reads only the
  re-encoded **display variant** from private storage, never raw/quarantine
  uploads. Output parsing/text/box/suggestion caps are enforced; missing
  binary/timeout/non-zero errors map to sanitized failure codes.
- **Data model/API:** new `apps/ocr` app with layer/independence contract in
  `.importlinter`, project-owned `OcrResult` (asset, target enum, status,
  backend, language, capped text, word boxes/confidence, suggestions,
  confidence, timings, error code, requested_by, timestamps, `redacted_at`); no
  hard delete. Add project-scoped `POST
  /api/v1/projects/{pid}/ocr-jobs/` (`202`) and `GET
  /api/v1/projects/{pid}/ocr-jobs/{id}/` with declared `capability_map`,
  internal-only access, external member 403/no OCR data, anonymous 401,
  non-member/revoked/expired 404, dedicated throttle scope, audit events
  (`ocr.requested/completed/failed/redacted`, ids/enums only) and OpenAPI/
  frontend type regeneration. Results are excluded from exports/schedule
  revisions and hidden from external members.
- **Suggestion UX/safety:** deterministic rules only (no language model):
  prices/currency formats and was/now handling (remaining untrusted strings;
  no money arithmetic/totals), SKU/model patterns, EAN-13/UPC checksum
  validation, dimensions, contact/URL/postcode and store name. Every suggestion
  carries field/value/source text/confidence/box with strict length/count caps.
  Output is rendered as escaped text, never HTML/script, and nothing is saved
  without an explicit field-level user action (`Use this`/`Use all`); failure
  and manual entry stay available. Reuse the suggestion-only UX contract from
  URL import (S26).
- **Retention/redaction (Q-10):** OCR output is derived operational data. On
  asset soft-delete/purge or retention, redact in place (`redacted_at`, clear
  text/boxes/suggestions, exclude from selectors) through the existing asset/
  target hook pattern, preserving rows and audit links. Hard deletion is not
  approved. No OCR text appears in logs or audit metadata; no telemetry.
- **Security register (lockstep in the U7 implementation commit):** add
  **S46–S49** with these exact controls:
  - **S46:** OCR runs only on the re-encoded image, in the sandbox child with
    memory, CPU and time limits.
  - **S47:** OCR output is untrusted text: length-capped, rendered as text,
    never executed, never auto-saved.
  - **S48:** The OCR service endpoint is admin-configured only, never
    user-supplied, and reachable only from the OCR worker.
  - **S49:** OCR results are redacted with their asset and hidden from external
    members.

  Update the canonical `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and
  byte-identical `docs/SECURITY.md` rows, `scripts/check_register.py`
  (`EXPECTED_IDS` S01–S49, docstrings/error text) and
  `backend/tests/infra/test_check_register.py` (including next-unallocated
  S50+ assertions) in the same commit as named `test_s46_*`–`test_s49_*` tests
  and the other U7 security/permission/S05/query tests. The register is not
  changed by this planning ADR.
- **Evaluation:** U7-T4 uses the owner-supplied 30-photo set, records hit rates
  and latency in `docs/ux/OCR_EVAL.md`, and tunes only deterministic mapper
  rules. The UX plan §7.5 targets (suggestions within 5 s p50 on the target NAS;
  ≥80% price tags and ≥70% product labels yield a usable price/name) are
  accuracy/acceptance gates. If targets are not met or the set is unavailable,
  OCR stays feature-off/hidden and no unverified accuracy is claimed; the owner
  enables production only after review.

## Consequences

- U7 may start once its prerequisites land without a further owner gate; the
  production feature stays off and owner/operator-gated. This ADR records the
  approval; it does not implement code.
- U7 adds an app/model/migration, endpoints, OpenAPI/types, worker task,
  sandbox/mapper, image packages (`tesseract-ocr`/English data), memory
  measurement, security-register/self-test updates, docs and tests (e2e stub
  default-off + J10).
- If the measured memory budget is insufficient, a new ADR is required before
  adding any optional `ocr` worker/profile; no published port or external
  service is introduced by default. Memory/accuracy results remain unobserved
  until implementation/CI and evaluation run.

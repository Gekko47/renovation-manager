# Security

> Phase 0 skeleton: plan section 11 verbatim. Phase 0 implements S20 (proxy), S21 basic (log redaction), S22 (compose render). Phase 1 (ADR 0007) implements S01 (adjusted public set), S06 (login/MFA/reset parts), S07, S08 (login/MFA/reset parts), S21 (login paths), S23 (settings portion: E007-E009). Phase 2 (ADR 0015) implements S01–S05, S06 (invitation accept), S09, S10, S18. Phase 4 (ADR 0017) implements S05 (media shared-only), S11–S14, S15 (media text), S20 (media headers/timeout), S21 (media filenames), S22 (clamav profile), S23 (media marker + scanner) — see Phase 4 implementation notes below. Phase 14 (ADR 0027) implements S25 (SSRF-safe URL import), S26 (suggestions never auto-overwrite), S22 extension (worker-imports profile/egress/hardening) — see Phase 14 implementation notes below.

## 11.1 Threats and controls (starting threat table)

| Threat | Control |
|---|---|
| Account takeover | Argon2id, throttling and lockout, generic errors, optional TOTP, session epoch revocation |
| Horizontal privilege escalation (user A reads project B) | Project-scoped URLs, `visible_to`, 404 policy, permission-matrix test |
| Cross-project reference via tampered UUID | `ProjectScopedPrimaryKeyRelatedField`, service-level project equality checks |
| External member sees internal data | Redaction sets, guard test, `visible_to`, per-member flags |
| CSRF | Django CSRF, explicit enforcement on unauthenticated POSTs, `SameSite=Lax` |
| XSS | React escaping, no raw HTML, CSP, safe link handling |
| Malicious upload | Signature check, size and pixel limits, re-encode, scan, quarantine, random keys, `nosniff`, sandbox CSP |
| Path traversal and file guessing | Random server-side keys, authorisation on every download |
| SSRF (Phase 14) | Public-IP-only, connect-time validation, redirect revalidation, size and time caps, feature off by default |
| Spreadsheet formula injection | `csv_safe` |
| Lost or duplicated critical actions | Transactions, row locks, partial unique indexes, idempotency keys |
| Tampering with history | Append-only audit trigger, immutable revision trigger, append-only price and status events |
| Secret leakage | Env-only secrets, startup validation, log redaction filter, gitleaks |
| Data loss | Backup and restore scripts, verified restore, media manifest and `verify_media` |
| Container breakout or exposure | Non-root, read-only filesystems, dropped capabilities, no published ports, no Docker socket |

## 11.2 Security test register

Tests live in `backend/tests/security/` (backend), `backend/tests/infra/` (Compose and container checks) or `frontend/tests/e2e/`. Name test functions with the register id (for example `test_s03_cross_project_reference_rejected`).

| Id | Requirement | Phase |
|---|---|---|
| S01 | Every non-public endpoint returns 401 to anonymous callers; the public endpoint set equals the list in 5.3 | 1 |
| S02 | User A cannot read, change, archive or export User B's project data (all resources, all verbs) | 2+ |
| S03 | Foreign keys cannot reference objects of another project (every writable relation) | 2+ |
| S04 | Permission matrix: every route × every role, non-member, revoked and expired member | 2+ |
| S05 | External members never receive `internal_notes`, hidden objects, or price fields they lack rights to (guard test and response tests) | 3+ |
| S06 | CSRF blocks forged state-changing requests, including login, MFA verify, password reset and invitation accept | 1 |
| S07 | Session expiry, logout, epoch revocation and password change invalidate old sessions | 1 |
| S08 | Login, MFA, reset and invitation endpoints are throttled; unknown and known emails behave identically | 1 |
| S09 | Invitation tokens are single-use, expire, are hashed at rest, and fail after revoke | 2 |
| S10 | Membership revoke or expiry denies the very next request | 2, 12 |
| S11 | Oversized, malformed, wrongly typed (including SVG, HEIC) and extension-spoofed uploads are rejected | 4 |
| S12 | The EICAR test file is rejected and its bytes removed; scanner outage fails closed | 4 |
| S13 | Uploaded images lose EXIF and GPS; decompression-bomb images are rejected | 4 |
| S14 | Guessing asset ids, paths or traversal strings never returns file bytes without authorisation | 4 |
| S15 | Injection and XSS payloads in every text field are stored and returned inert (JSON-escaped; rendered as text) | 3+ |
| S16 | Two concurrent approvals leave exactly one approved decision per exclusive requirement | 8 |
| S17 | Duplicate `Idempotency-Key` requests do not create duplicate orders or revisions; changed bodies conflict | 9, 11 |

Phase 9 implementation (ADR 0022 A8): `core.IdempotencyKey` stores only 2xx responses in the same transaction as the write (`request_hash` = SHA-256 of canonical JSON body); replay is verbatim (including order placement); same key with a different body → 409 `idempotency_conflict`; missing/oversized (>100 chars) key → 400; keys are per-user/per-method/per-path and purged after 48h by the `purge_idempotency_keys` beat task. Covered by `test_s17_*` in `apps/purchasing/tests/test_purchasing.py`. Phase 9 S05 note (review fix 2026-12-15): `GET …/purchase-orders/approved-items/` redacts `PRICE_FIELDS` (incl. `unpriced`) for external members lacking `prices.view` via `PurchasingRedactingMixin` + member context; covered by `test_s05_external_approved_items_without_prices_strips_prices`. |
| S18 | Audit rows cannot be updated or deleted; issued revision snapshots cannot be changed | 2, 11 |
| S19 | CSV exports neutralise formulas in string cells and keep numeric cells numeric | 11 |
| S20 | Frontend proxy forwards only `/api/v1/…`, strips disallowed headers, rejects traversal and oversize bodies | 1 |
| S21 | Logs and error responses contain no passwords, tokens, cookies, `Authorization` values or secrets (log-capture test) | 1 |
| S22 | `compose.yaml` renders with no published ports, no `privileged`, no `network_mode: host`, no Docker socket, application services run as non-root with `cap_drop: [ALL]`, `no-new-privileges` and read-only root filesystems | 0, 15 |
| S23 | Backend and worker refuse to start in production without the media marker file, with the stub scanner, with debug on, with a weak or missing secret key, or with `*` in allowed hosts | 1, 4 |
| S24 | Restoring a backup into an empty database passes `verify_restore` (row counts, media checksums) | 15 |
| S25 | (Phase 14) URL import blocks loopback, private, link-local, multicast, reserved and metadata addresses (IPv4 and IPv6, including IPv4-mapped IPv6 and decimal, octal and hex IP forms), non-http(s) schemes and unusual ports; revalidates every redirect; resists DNS rebinding | 14 |
| S26 | Imported data is only a suggestion and never overwrites saved fields without an explicit user action | 14 |

---


## Phase 10 implementation notes (ADR 0023)

- S03: allocation `category`/`room` FKs use `ProjectScopedPrimaryKeyRelatedField` and are re-validated same-project + non-archived in the service inside `transaction.atomic()`; cross-project and archived targets → 400 (`test_s03_cross_project_and_archived_targets_400`).
- S04: permission matrix extended with the 4 budget routes (`budget/`, `budget/allocations/` GET+POST, `budget/allocations/{id}/` PATCH) × owner/editor/builder/viewer/anonymous/non-member/revoked/expired; `budget.view` gates reads (owner/editor, or external with `can_view_budget`), `budget.manage` gates writes (owner only).
- S05: external members without `can_view_budget` get 403 on the summary and allocations list; with it they get 200 regardless of `prices.view` (B7), with allocation `notes` stripped (`INTERNAL_ONLY_FIELDS`); editor PATCH → 403. Visibility guard classifies the new fields (`amount`/`contingency_amount`/`foreign_currency_prices` already classified; `budget` dashboard key and `unpriced_requirements` added to `PRICE_FIELDS`).
- S15: allocation notes are stored/returned as inert text (`test_s15_allocation_notes_inert_text`); audit metadata for `budget.allocation_changed` carries ids/scope/old/new amounts only — never notes (B8).
- Currency lock: creating the first allocation activates the existing project currency/basis lock (`project_currency_locked` probes `budgets.BudgetAllocation`); covered by `test_currency_lock_after_first_allocation`.


## Phase 14 implementation notes (ADR 0027)

- S25 — `apps/imports/safe_http.py` uses stdlib `http.client` with keyword-only test seams (default path uses the real verifying context); validation runs inside the socket-creation hook (`_PinnedConnection.connect`), resolving once, validating ALL answers (full IANA special-purpose deny prefixes + `is_global`/`is_reserved`; mapped/NAT64/6to4/Teredo/CGNAT/benchmarking/documentation/metadata/ORCHIDv2/DETs/AS112/AMT/SRv6), and connecting only to the validated sockaddr (no check-then-connect/rebinding window). TLS verifies against the original IDNA hostname while the socket uses the validated IP; any injected `ssl_context` must require cert + hostname verification and TLS ≥ 1.2. Redirects ≤3 each fully revalidated (including redirects to hostnames resolving private), https→http downgrade rejected, meta-refresh never followed.
- S25 deadline and response limits (expert-review fixes 2026-12-16): ONE monotonic deadline covers DNS resolution (resolver runs in a daemon thread, waited on only for the remaining deadline and abandoned on expiry because blocking `getaddrinfo` is not cancellable; errors → `dns_failure`, expiry → `timeout`), connect (remaining timeout + post-check), TLS handshake (default path uses `do_handshake_on_connect=False` + non-blocking `do_handshake()` with `select()` bounded by remaining; test seam gets a deadline-aware `_DeadlineSocket` proxy and before/after checks), send, headers and body via `_DeadlineSocket`. 2 MiB streaming cap (declared Content-Length is only an upper bound; malformed ignored); `text/html`/`application/xhtml+xml` only; no cookies/auth/proxy; ALL `Content-Encoding` header occurrences are checked with `get_all()` and any non-empty non-`identity` value (e.g. duplicate `identity` + `gzip`) is refused as `unsupported_encoding` without decompression. Table-driven `test_s25_*` tests (`apps/imports/tests/test_s25_safe_http.py`, **141 passed**) cover hostile URL/IP forms incl. newly added IANA rows (`2001:20::1`, `2001:30::1`, `2001:1::1`, `2001:3::1`, `2001:4:112::1`, `5f00::1`, `2620:4f:8000::1`, `192.31.196.1`, `192.52.193.1`, `192.175.48.1`), mixed/rebinding resolvers, redirects + hostname-resolving-private redirect, TLS hostname mismatch, default verifying-context path + IDNA `server_hostname`, slow/blocked DNS deadlines, slow TLS handshake in the injected seam and the production default path (non-blocking handshake loop through `select` bounded by the deadline, aborting as `timeout` and closing both wrapped and raw sockets), slow headers/body/chunked drip, lying Content-Length, oversized headers, duplicate Content-Encoding, content-type allowlist and gzip bomb — with no real DNS/network (socketpair + injected seams).
- URL syntax blocked before DNS: non-http(s), userinfo, scheme-default ports only (80/443), whitespace/control/CRLF/backslash, trailing dot/empty labels/underscores/zone ids, `localhost`/`*.localhost`, single-label internal names, all-numeric/hex/octal/shorthand IP forms; canonical IP literals validated directly. Special-purpose deny lists mirror the IANA IPv4/IPv6 registries (incl. the full `2001::/23` block) and are asserted alongside `is_global`/`is_reserved`.
- S26 — `ImportJob.result` is suggestion-only; extraction (`apps/imports/extraction.py`) strips tags, caps lengths aligned with ProductOption API/frontend limits (name/manufacturer/sku 200, gtin/barcode 64, description 500), tolerates malformed JSON-LD, keeps prices as untrusted strings (JSON numbers parsed with `parse_float=str`/`parse_int=str`), never fetches sub-resources and only allows http(s) OG image URLs. `test_s26_*` tests (`backend/tests/security/test_s26_url_import.py`, **54 passed**; `apps/imports/tests/test_extraction.py`, **11 passed**) pin: no ProductOption/Offer/OfferPrice/Decision created or changed, external result redaction, actor matrix (builder/viewer 403, anonymous 401, non-member/revoked/expired 404), cross-project detail rejection (job of another project fetched under a wrong project URL → generic 404 with no leak; own project → 200; non-member of the job's project denied under both URLs), feature-off fail-closed ordering (repeated 404 never 429; archived project 404 before 409; feature-on archived still 409), POST throttle 20/hour with GET detail unthrottled, extraction boundary lengths, worker membership/flag rechecks before and after fetch, sanitised error taxonomy, and `import.requested` audit ids-only (no URL/query).
- S22 extension — `compose.yaml` adds `worker-imports` (profile `imports`, queue `imports`, private + egress networks, no media volume, no ports, hardened non-root) and pins the default worker to `-Q celery`; `x-backend-env` now carries `FEATURE_URL_IMPORT` (`${FEATURE_URL_IMPORT:-false}`), `URL_IMPORT_MAX_BYTES` (`2097152`) and `URL_IMPORT_TIMEOUT_SECONDS` (`10`) inherited by backend/worker/worker-imports/beat; `deploy/examples/env.production.example` + `.env.example` document them and `compose.dev.yaml` has a matching `worker-imports` override with no media volume. `tests/infra/test_compose_render.py` (**3 passed**) asserts env interpolation defaults, profile/queue/network invariants, no ports/media volume, hardening and the dev override. `CELERY_TASK_ROUTES` routes `apps.imports.tasks.*` to `imports`; task limits soft 30 s / hard 40 s.
- Capability/visibility: `catalog.write` gates both POST and GET (no new capability); feature-off gate runs after membership/capability and before the archived-project 409 and throttles, preserving anonymous 401 / non-member 404 / builder-viewer 403; S04 permission matrix extended with the two imports routes (feature enabled in matrix only; feature-off policy tested separately). Nested `price`/`price_currency` suggestion keys are classified in `PRICE_FIELDS` and `result` is redacted for external/missing member context. `.importlinter` keeps `phase14-layers` with `apps.imports` at layer 5 plus added `forbidden` contract `phase14-imports-independence` (requirements/suppliers must not import imports) — `make layers`: 2 kept, 0 broken. `imports` never imports products.
- S25 gate result: every S25 row passes with the stdlib client, so the escape rule was not invoked; routes are registered and the feature remains off by default. Final pre-commit polish 2026-12-16 (two regression tests added, no production change): `make ci` PASS exit 0 (backend **1657 passed + 7 skipped**, frontend **133 passed**, infra **3 passed**; lint/types/layers/schema-check/compose-check clean); targeted imports + S26 **206 passed** (S25 141, extraction 11, S26 54); `make layers` 2 kept, 0 broken; `makemigrations --check --dry-run` clean; no commit/tag/push (pending orchestrator gate); GitHub-green not claimed.


- Phase 11 (ADR 0024) implements S17 (revision part), S18 (revision part), S19, S05 (shared/price download rules):
  - S17 — `test_s17_idempotent_issue_replay_conflict_missing` (`apps/exports/tests/test_exports.py`): replay returns the same revision, changed body -> 409 `idempotency_conflict`, missing key -> 400; on_commit enqueue fires once (no second generation on replay).
  - S18 — `test_s18_immutable_columns_rejected_mutable_allowed`: vendor-branched trigger rejects updates to snapshot/sha256/number/include_prices/issued_at/shared_with_external/project/issued_by on PostgreSQL and SQLite; worker columns remain mutable.
  - S19 — `test_s19_formula_cells_neutralised_numeric_untouched` + `test_s19_csv_writer_only_in_exports_helper`: every string cell passes `csv_safe()`; Decimal/int cells stay numeric; `csv.writer` appears only in `apps/exports/csv_writer.py`.
  - S05 — `test_s05_external_download_matrix`: external members see only shared revisions (priced ones only with `prices.view`), hidden -> 404, `notes` stripped, snapshot never serialised; `include_prices` classified in `PRICE_FIELDS`.
  - Downloads are authorised per request on the exports endpoints only; `schedule_export` assets are invisible on all media routes (`media.visible_to` excludes the kind) and the upload rejection of that kind is unchanged. Exports throttle (30/hour) covers issue/downloads/reports (429 tested). ReportLab escapes all user text; generation failures store only a sanitised code.

## Phase 7 implementation notes (ADR 0020)

- Visits are internal-only (§5.2): reads require `internal.view`, writes `catalog.write`; external builder/viewer members get 403 capability-first on every visit/action route and no visit data (S05). `internal_notes` was already classified in `INTERNAL_ONLY_FIELDS`; the S05 guard passes unchanged.
- S03: supplier/branch FKs and requirement/option M2M links are service-validated same-project + non-archived inside `transaction.atomic()` (serializer scoping alone is never trusted); branch must belong to the visit's supplier; cross-project and archived-parent links rejected by test.
- S04: permission matrix extended with every visit/action route (11 routes × owner/editor/builder/viewer/anonymous/non-member/revoked/expired).
- S15: visit notes and action descriptions are stored as inert text (JSON responses, never HTML); audit metadata carries ids only — never notes/descriptions.
- Completion: `complete` sets `completed_at`/`completed_by` under a `select_for_update` row lock; double-complete 409; actions immutable once the visit is archived; completed actions cannot be edited.
- Media: `supplier_visit` target hook is internal-member AND non-archived (fail-closed for externals, suppliers precedent).

## Phase 6 implementation notes (ADR 0019)

- **Capability map (B1):** options/offers/comparison list+retrieve = `project.view` with `visible_to` filtering; all writes/status/preferred/archive/restore = `catalog.write`; price-history list = `prices.view`; price create = `catalog.write`. Capability is checked before queryset visibility, so an external member without `prices.view` gets 403 on the price list, while one with `prices.view` on a hidden option gets 404. An external member WITH `prices.view` still gets 403 on price CREATE (S05 assertion, review MINOR 8).
- **External 404 rule (BLOCKING 3):** offers/prices list existence is checked against `selectors.visible_to(...)`, so a hidden option/offer returns 404 — indistinguishable from a nonexistent UUID — never 200-empty. External visibility: approved, non-draft, non-archived options whose requirement is `EXTERNAL_VISIBLE`; only the preferred offer (and its prices) is visible.
- **Comparison redaction (MAJOR 5):** without `prices.view` the price block is omitted AND the price-status signals are neutral — every `unpriced` is `False` and `foreign_currency_prices` is 0 — so priced/foreign/unpriced options are indistinguishable. `internal_notes` is redacted on options/offers for external members (serializer mixin + visibility guard classification).
- **S02/S03:** cross-project option/offer/price access 404; foreign supplier/branch/requirement/preferred-offer FKs rejected 400 (project-scoped fields + service same-project checks); archived parents rejected.
- **S04:** permission matrix extended to every Phase 6 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired.
- **S05:** external redaction + price gating tests (`test_s05_external_redaction_and_price_gating`, `test_s05_comparison_external_404_when_requirement_not_visible`, `test_s05_comparison_price_status_neutral_without_prices_view`); visibility guard classifies the new price/notes fields.
- **S15:** XSS payloads in every option/offer/price text field stored/returned inert; `product_url` http(s)-only (never fetched), rendered with `rel="noopener noreferrer"`.
- **Draft guard (MAJOR 4):** PATCH cannot complete a draft or draft a non-draft (400) until Phase 13 — no status change is possible on drafts.
- Audit metadata holds ids/enums/amounts only; the status-transition reason lives only on `OptionStatusEvent`, never in audit metadata.

## Phase 5 implementation notes (ADR 0018)

- Capability-first 403 (ADR-2): every supplier/branch route requires `internal.view` (reads) or `catalog.write` (writes); external members (builder/viewer) get 403 and never supplier data. The frontend mirrors this as usability only — the shell Suppliers link, directory and detail render only with `internal.view`, write actions only with `catalog.write`, and supplier queries are disabled without it — backend remains the authority.
- S15/XSS: supplier/branch user text (names, contact details, notes) is rendered as text (no `dangerouslySetInnerHTML`); `website` is validated http(s)-only server-side and in the zod schema, and the UI renders it as a link only when `safeHttpUrl()` accepts http(s), always with `rel="noopener noreferrer"` — non-http(s) values stay plain text and are never an `href`.
- Media: the `supplier` asset target visibility hook fails closed for external members and archived suppliers (ADR-7); the files library only offers supplier linking to `internal.view` holders.
- S04 permission matrix covers every supplier/branch route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired (backend slice).

## Phase 3 implementation notes (ADR 0016)

- S03 — cross-project room/category FKs rejected on create/PATCH (400), cross-project detail 404, archived FK targets rejected; plain-PK scan (`test_s03_no_plain_pk_field_on_project_owned_relation`) covers the new serializers (`ProjectScopedPrimaryKeyRelatedField` on requirement room/category and status-event requirement).
- S05 — external builder/viewer (including `prices.view` holders) never receive `internal_notes` or `estimated_unit_cost` on requirements (list + detail, ADR-4) nor room `internal_notes`; invisible requirements are absent from lists and 404 on detail, with `on_hold` following `status_before_pause` ∈ `EXTERNAL_VISIBLE`; dashboard counts use the same visibility and omit recent audit events without `audit.view` (ADR-6). Guard test `test_s05_every_price_or_notes_field_is_classified` covers the new fields.
- S15 — XSS payloads in room/requirement name, description, internal_notes, level and transition reason are stored and returned as inert JSON text (frontend renders user text as text, no raw HTML).
- S04 — permission matrix extended to every Phase 3 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired; capability-before-visibility (403 for writes lacking capability, 404 for reads of invisible objects) documented per ADR-2. S01 public set unchanged; S02 covered by the matrix anonymous cases.

## Phase 2 implementation notes (ADR 0015)

- **Error policy (§5.3):** anonymous → 401 `unauthenticated`; no active membership, wrong project, or hidden-from-role → 404 `not_found`; visible but lacking the declared capability → 403 `permission_denied`. Malformed UUIDs → 404 envelope, never 500.
- **Membership is read from the DB on every request** (never cached in the session), so revoke/expiry denies the very next request (S10).
- **Public set (§5.3)** now also includes the invitation endpoints: `GET /api/v1/invitations/{token}/` (masked preview) and `POST /api/v1/invitations/{token}/accept/` (CSRF-enforced, throttled). Everything else requires authentication.
- Implemented register items and their tests:
  - S01 — `test_s01_public_endpoint_set_exact`, `test_s01_anon_401_envelope_on_non_public` (`backend/apps/accounts/tests/test_auth_flow.py`).
  - S02 — `test_s02_nonmember_cannot_read_or_change_project` (`backend/apps/projects/tests/test_projects.py`).
  - S03 — `test_s03_cross_project_member_and_invitation_ids_404` (`test_projects.py`); `test_s03_no_plain_pk_field_on_project_owned_relation` (`backend/tests/security/test_visibility_guard.py`).
  - S04 — `test_s04_permission_matrix` and companions (`backend/tests/security/test_permission_matrix.py`): every Phase 2 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired.
  - S05 — `test_s05_every_price_or_notes_field_is_classified` (`test_visibility_guard.py`); `test_s05_project_list_redacts_external`, `test_s05_project_list_owner_sees_tax_rate` (`backend/tests/security/test_s05_response_redaction.py`). External members never receive `internal_notes`, `default_tax_rate`, or `created_by`.
  - S06 (accept) — `test_s06_accept_requires_csrf` (`backend/apps/projects/tests/test_invitations.py`).
  - S09 — `test_s09_preview_masked_and_single_use_accept_new_user`, `test_s09_expired_and_revoked_tokens_fail` (`test_invitations.py`): tokens single-use, expiring, SHA-256 hashed at rest, shown once.
  - S10 — `test_s10_revoke_and_expiry_deny_next_request` (`test_projects.py`).
  - S18 — `test_s18_audit_rows_cannot_be_updated_or_deleted` (`test_projects.py`): append-only trigger raises on UPDATE/DELETE (PostgreSQL + SQLite).
- Audit metadata guard: recursive validation rejects forbidden key parts and email/URL-shaped string values; metadata holds ids/enums/amounts only.

## Phase 1 implementation notes (ADR 0007)

- Public endpoint set is exactly: `GET auth/csrf/`, `POST auth/login/`,
  `POST auth/mfa/verify/`, `POST auth/password/reset/request/`,
  `POST auth/password/reset/confirm/`, `GET health/live`, `GET health/ready`
  (invitation endpoints join in Phase 2). A registry test asserts this set.
- Public POSTs enforce Django CSRF explicitly and return the 403
  `permission_denied` envelope on failure. Session idle/absolute timeouts and
  the session-epoch revocation are enforced by accounts middleware.
- Throttling is cache-backed with HMAC-hashed keys (never raw emails);
  limits and `Retry-After` behaviour are in ADR 0007. Unknown and known
  emails behave identically on login and reset-request paths.
- Frontend CSP is nonce-based via the Next 16 proxy (`src/proxy.ts`);
  `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`, and
  `form-action 'self'` are retained.

## Phase 8 implementation notes (ADR 0021)

- Decisions are internal-only: list/create/actions/timeline require `internal.view` / `decisions.propose` / `decisions.approve` (approve+revoke = `decisions.approve`, decline = `decisions.propose`); external members get 403 capability-first and the frontend fires no decisions query for them (S05 `test_s05_decisions_never_visible_to_external`).
- Comments: POST `visibility=internal` requires `internal.view`, `visibility=shared` requires `comments.write_shared` (viewer has neither → 403); external reads return shared comments only on visible targets (hidden target → 404) (S05 `test_s05_shared_comments_only_for_external`).
- Concurrency (S16): approve locks requirement → decision → option; partial uniques guarantee one approved per exclusive requirement and one active decision per (requirement, option). `test_s16_concurrent_approvals_leave_one_approved` (transaction=True, barrier threads) proves the invariant; the same-decision race is PostgreSQL/CI-backed (skipped on SQLite, which has no `select_for_update`).
- Audit: `decision.proposed|approved|declined|revoked|superseded` and `comment.created` carry ids/enums only — never note/body/reason text (S15). The original approver of a superseded decision is preserved in the `decision.superseded` metadata (`original_decided_by`).
- Archive guards: requirement archive 409 while a proposed/approved decision exists; option archive likewise; `allow_multiple_selections` immutable once any decision exists (400). `decision_in_use` is a registry seam defaulting False (Phase 9 registers the real order-line check); a fake guard in tests proves approve-supersede and revoke fail 409 `decision_in_use` with no state change.

## Phase 13 implementation notes (ADR 0026)

- Completion is a write gated by `catalog.write`; `ProjectScopedViewSet.initial` checks capability before object visibility, so external builder/viewer gets 403 on a hidden draft (ordering pinned in products tests and the S04 matrix). Non-member/revoked/expired get 404, anonymous 401. `CompleteOptionSerializer.requirement` is a `ProjectScopedPrimaryKeyRelatedField` (project-scoped, archived-filtered) and `complete_option()` re-verifies `_verify_requirement()` + non-blank name inside `transaction.atomic()` under an option row lock (S03). Audit `option.completed` metadata is `{}` — ids only, never barcode/notes.
- External draft visibility (S05): `?is_draft=true` returns an empty list for externals; draft retrieve is 404; draft complete is capability-first 403. The S05 full sweep now includes a `SENTINEL-DRAFT-OPTION` in ALWAYS_ABSENT, an `options/?is_draft=true` route (200, empty), draft detail (404), and a complete verb in the write sweep; owner positive control lists the draft. S04 matrix adds the complete route × 8 actors.
- Unassigned media filter: `MediaAssetFilterSet.unassigned` is applied to `selectors.visible_to(member, MediaAsset)` and excludes assets present in `AssetLink` for visible assets, so external visibility (`_external_asset_visible`), `schedule_export` exclusion and deleted exclusion compose. Media (layer 4) imports no higher layer (layers contract kept); external subset tested (S05); query count bounded.
- Frontend: `Permissions-Policy: camera=(self)` added in `src/proxy.ts` (unit-tested). Scanner feature-detects native `BarcodeDetector`, lazily imports `barcode-detector` only as fallback (MIT; ADR 0026), restricts formats to EAN-8/EAN-13/UPC-A/UPC-E/Code-128, requests camera only on Scan tap, stops tracks on stop/unmount, and always keeps manual entry (validated by `isValidBarcode()` GTIN rules). Upload retry preserves File+values and reuses `uploadAssetXhr` with the saved draft id; no IndexedDB offline queue and no invented Idempotency-Key; ambiguous create failures direct the user to the draft list / Files library (unassigned). Capture route/nav gated on `catalog.write` (external forbidden, no capture-specific queries); upload controls additionally need `media.upload`.

## Phase 12 implementation notes (ADR 0025)

- S05 full sweep (`backend/tests/security/test_s05_full_sweep.py`): builder/viewer x all 8 flag combinations (`can_view_prices`/`can_view_budget`/`can_view_orders`) against one rich fixture — per-flag statuses and response-body sentinel absence across the full enumerated GET family list: projects list, project detail, members list, member detail, invitations list/detail (403), audit-events list/detail (403), rooms/room detail, categories/category detail, requirements/requirement detail/candidate requirement (404)/history (403), options/approved/rejected (404)/candidate (404), offers, prices (403 without `prices.view`), comparison, suppliers list/detail (403), visits (403), decisions (403), comments, assets list/shared detail/shared content and internal asset detail/content (404), dashboard, budget/allocations (403 without `budget.view`), orders/order/approved-items/deliveries (403 without `orders.view`), schedule revisions list/shared unpriced/shared priced (404 without `prices.view`)/unshared (404)/priced PDF and CSV (404 without `prices.view`), and budget-summary/requirements/comparison reports (403 capability-first). Deliberate exception: `issued_by_name` is shareable document attribution on shared revisions/PDFs (ADR 0025 addendum; pinned by `test_s05_issued_by_name_is_shareable_document_attribution`). Verb sweep proves viewer strictly read-only and builder cannot approve/decline/propose, reject options, or write catalog/orders/budget/members/invitations (shared comments remain builder-only); mutation counts cover membership, invitation, product, offer, supplier, comment, media, revision and audit rows in addition to rooms/requirements/decisions/orders/budgets. S04 matrix unchanged (no new routes) and re-verified.
- Membership expiry (S10): expired memberships are denied on the next request (active-membership check reads the DB every request); the daily `note_expired_memberships` task writes `membership.expired_noted` once per expired membership (`expired_noted_at` dedupe, system actor, ids/enums only in audit metadata).
- Member-list redaction: external members never receive `user`/`user_email`/`display_name` in `MembershipSerializer` output (ADR 0025); the serializer fails closed when member context is absent or from another project, and the invitation-accept path passes the new membership explicitly; invitations remain `members.manage`-only.
- Last-owner invariant: finite owner expiry, demotion and revocation require another non-expiring owner (409), so staggered expiries cannot orphan a project. `change_member`, `revoke_member` and `accept_invitation` lock the project row (and target membership where applicable) before the guard so concurrent owner changes serialize (S16 two-thread tests, PostgreSQL CI; skipped on SQLite).

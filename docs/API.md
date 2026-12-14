# API conventions

> Phase 0 skeleton: plan section 6 verbatim. Endpoint details live in generated backend/openapi.yaml.

- Base path `/api/v1/`. JSON only (plus multipart for uploads). UUID ids. Decimals are strings. Timestamps ISO 8601 UTC. Dates `YYYY-MM-DD`.
- **Resource shape:** `/projects/{pid}/<resource>/` (list, create), `/projects/{pid}/<resource>/{id}/` (retrieve, partial update with `PATCH`). **No `PUT`.** State changes are `POST …/{id}/<verb>/` actions (`transition`, `archive`, `restore`, `approve`, `place`, `receive`, …). `DELETE` exists only for assets and asset links.
- **Pagination:** `limit` (default 50, max 200) and `offset`; response `{count, next, previous, results}`.
- **Filtering and sorting:** `django-filter` query parameters, `search` (case-insensitive `icontains` across declared text fields), and `ordering`.
- **Errors:** every error uses one envelope, produced by a custom DRF exception handler in `core`:
  ```json
  {"error": {"code": "validation_error", "message": "Human readable summary",
             "details": {"field": ["message"]}, "request_id": "…"}}
  ```
  Codes in use: `unauthenticated`, `permission_denied`, `not_found`, `validation_error`, `invalid_transition`, `conflict`, `decision_in_use`, `over_received`, `throttled`, `payload_too_large`, `unsupported_media_type`, `idempotency_conflict`, `server_error`. Status codes: 400, 401, 403, 404, 409, 413, 415, 429, 500. Never include stack traces or internal details.
- **Idempotency:** `Idempotency-Key` header is **required** on `POST` to create a purchase order, place an order, and issue a schedule revision. Same key and same body → the stored response is replayed. Same key and different body → 409 `idempotency_conflict`. Missing key → 400.
- **Throttle scopes** (DRF scoped throttles, values configurable): anonymous 60/min per IP; authenticated 600/min per user; uploads 60/hour per user; exports 30/hour per user; URL import 20/hour per user.
- **Response headers** from Django: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store` on JSON API responses.
- **OpenAPI:** `drf-spectacular`; the schema endpoint is enabled only in development and test. `make schema` writes `backend/openapi.yaml` and regenerates `frontend/src/lib/api/schema.d.ts`; CI fails if either differs from the committed copy.
- **Concurrency:** ordinary edits are last-write-wins. Operations with invariants (approval, order placement, revision issue, receiving deliveries) are transactional with row locks.

---


## Phase 5: suppliers and branches (ADR 0018)

All under `/api/v1/projects/{pid}/`. Reads require `internal.view`; writes require `catalog.write`; external members get 403 on every supplier/branch route. No `PUT`/`DELETE`.

- `GET|POST suppliers/` — list filters `supplier_type` (`retailer|manufacturer|trade_supplier|showroom|other`) + `archived`, `search` by name only, ordering `name`; create validates `name` ≤200, `website` blank-or-http(s) ≤500, `email` blank-or-valid, `phone` ≤40.
- `GET|PATCH suppliers/{id}/`, `POST suppliers/{id}/archive/`, `POST suppliers/{id}/restore/`.
- `GET|POST suppliers/{supplier_id}/branches/` — branch `supplier` comes from the URL (read-only in the body); list filters `archived`, searches by name, ordering `name`.
- `GET|PATCH suppliers/{supplier_id}/branches/{id}/`, `POST …/branches/{id}/archive/`, `POST …/branches/{id}/restore/`.

Frontend consumes these via generated types only (`features/suppliers/api.ts`); the browser talks only to the frontend origin through the existing `/api/v1/…` proxy.

## Phase 1: accounts and authentication (ADR 0007)

All under `/api/v1/`. Public: `GET auth/csrf/` (204, sets the CSRF cookie),
`POST auth/login/`, `POST auth/mfa/verify/`,
`POST auth/password/reset/request/` (always 204),
`POST auth/password/reset/confirm/`. Authenticated: `POST auth/logout/`,
`GET auth/me/`, `POST auth/password/change/`,
`POST auth/sessions/revoke-all/`, `POST auth/mfa/totp/setup/`,
`POST auth/mfa/totp/confirm/`, `POST auth/mfa/totp/disable/`,
`POST auth/mfa/totp/recovery-codes/regenerate/`. Login returns either the me
payload (`id,email,display_name,can_create_projects,mfa_enabled,features{}`)
or `{"mfa_required": true}`. Errors use the envelope above; throttled
responses are 429 `throttled` with `Retry-After`.

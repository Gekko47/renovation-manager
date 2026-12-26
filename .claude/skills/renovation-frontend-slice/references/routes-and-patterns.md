# Routes by phase (§10.2) and reusable patterns

| Route | Phase |
|---|---|
| `/login`, `/login/mfa`, `/invite/[token]`, `/account` | 1–2 ✓ (login/account/mfa/reset exist) |
| `/projects` (list, create) | 2 |
| `/projects/[id]` dashboard, `/members`, `/settings` | 2–3 |
| `/projects/[id]/rooms`, `/rooms/[roomId]`, `/requirements`, `/requirements/[reqId]` (tabs: options, decisions, comments, files, history) | 3 |
| `/projects/[id]/files` (media library) | 4 |
| `/projects/[id]/suppliers`, `/suppliers/[sid]` | 5 |
| `/projects/[id]/options/[optId]`, `/requirements/[reqId]/compare` | 6 |
| `/projects/[id]/visits`, `/visits/[vid]` | 7 |
| `/projects/[id]/orders`, `/orders/[oid]` | 9 |
| `/projects/[id]/budget` | 10 |
| `/projects/[id]/schedules`, `/schedules/[revId]` | 11 |
| `/projects/[id]/capture` (mobile quick capture) | 13 |
| `/projects/[id]/audit` | 2 (basic), 8 (decisions) |

## Patterns to reuse (build once, in their phase)

- `components/common/`: DataTable, MoneyText, ConfirmDialog (Phase 2–3); `PhotoGallery`,
  `AssetUploader` (Phase 4, reused by visits/options/orders/capture).
- Typed client: `openapi-fetch` over generated `schema.d.ts`; CSRF token fetched from
  `GET /auth/csrf/` and sent as `X-CSRFToken`; 401 → login redirect handling (Phase 1 pattern).
- Comparison screen (Phase 6): sticky label column, horizontal scroll + option picker on
  mobile, prices converted server-side to project basis with `unpriced` flag — never recompute
  totals client-side.
- Mobile capture (Phase 13): `<input type="file" accept="image/jpeg,image/png,image/webp" capture>`,
  camera permission only on tap, `BarcodeDetector` → library fallback → manual entry always works,
  save-as-draft with resume, clear upload errors with retry. No real camera in e2e (file fixture).
- Builder portal (Phase 12): same routes; navigation limited to Overview, Approved selections,
  Files, Schedules, Orders (when permitted); "shared with you" labelling; viewer strictly read-only.

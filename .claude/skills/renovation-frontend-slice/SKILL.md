---
name: renovation-frontend-slice
description: Build one Next.js frontend feature in Renovation Manager (Phases 2-13) — features/<name> folder, generated OpenAPI types, TanStack Query, react-hook-form+zod, capability-gated UI, money-as-strings display, WCAG/360px/axe, Playwright journeys. Use for any new page, form, list or component.
---

# Frontend slice (Next.js 16 / React 19 / TS strict)

Plan: §3.4 structure, §10 frontend requirements, §3.2 proxy. Existing pattern:
`frontend/src/lib/api/client.ts`, `frontend/src/lib/auth.ts`, `frontend/src/app/login|account|mfa/`.

## Structure

- Thin routes in `src/app/` compose features; domain UI lives in `src/features/<feature>/`
  with `api.ts` (typed calls), `hooks.ts` (TanStack Query), `schemas.ts` (zod),
  `components/`, and `index.ts` as the only public surface. Features import only
  `components/`, `lib/`, and other features' `index.ts`.
- API types come **only** from generated `src/lib/api/schema.d.ts` (`make schema`).
  Never hand-write API types; never convert money strings to `number` for arithmetic —
  format for display via `lib/money.ts`; all totals come from the backend.
- Server state in TanStack Query; component/URL state otherwise; no global store.
  Forms: react-hook-form + zod; show field-level errors from the API error envelope.

## Capability-gated, accessible UI

- Hide/disable actions from `my_membership.capabilities` (usability only — backend is
  authority; a hidden button is never a security control). External members use the same
  routes with reduced navigation/data (builder portal is not a separate app, Phase 12).
- WCAG 2.2 AA: semantic HTML, labelled controls, visible focus, keyboard operation,
  no information by colour alone, shadcn/ui (Radix) primitives. Usable at 360px
  (mobile-first capture/viewing, desktop-first comparison/admin).
- Every list/detail has loading, empty and error states. Consequential actions
  (approve, revoke, place order, issue revision, revoke member) use a confirmation
  dialog stating the consequence. Rejected options hidden by default behind a toggle.
- Show currency + tax basis ("inc. tax"/"ex. tax") and price date/source wherever money appears.

## Design system (UX U0–U2, `docs/UX_GUIDE.md`)

- Build from `src/components/ui/` (`PageHeader`, `ListRow`/`RowGroup`, `StatusChip`,
  `ChipGroup`, `Combobox`, `Field`, `Sheet`, `Toast`, `EmptyState`). Do not add a native
  `<dialog>` or `<select multiple>`.
- Use token classes (`text-ink`, `bg-surface`, `border-line`), never raw palette classes such
  as `neutral-500`. Remove a file from the `check-ui-tokens` allowlist once it is clean.
- Status labels and tones come from `src/lib/ui/tone.ts`. Interface words follow the
  glossary: Renovation item, Alternative, Store, Store visit.
- `(app)` pages render inside `AppShell`; add destinations only in
  `features/navigation/nav.config.ts`.

## Security invariants

- No `dangerouslySetInnerHTML`; all user text rendered as text (S15). User-supplied URLs:
  `http(s)` only, `rel="noopener noreferrer"`. Nonce CSP: build-time
  `inject-nonce-placeholder.mjs` tags every `<script>` and script-preload `<link>` with
  `__CSP_NONCE__`; Django (`apps/core/spa.py`) substitutes a fresh per-response nonce into
  the placeholder and sends `script-src 'self' 'nonce-…' 'strict-dynamic'` with
  `object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'`.
- Browser talks only to the single app origin: Django serves the exported static SPA and
  `/api/v1/…` on one origin; there is no Next.js proxy, route handler, `headers()` or Node
  runtime. Dynamic route shapes live in `frontend/src/lib/route-table.json` and are served
  from `routes.json` only; use `useRouteParams()` (and Suspense for `searchParams`). Never
  add a proxy or trust incoming forwarded headers; forwarded headers are accepted only from
  pinned `TRUSTED_PROXY_CIDRS` peers (S20/S37).
- No tokens in localStorage/sessionStorage; session cookie + CSRF header flow as in Phase 1.

## Tests with the change

- Vitest/Testing Library: forms, components, `lib/money.ts` formatting, capability gating.
- Playwright + axe on every main screen; add/extend the phase journey (§13 journeys 1–7)
  on desktop and 390px viewports. Run `make ci` and `make e2e` before finishing.

Routes by phase: [references/routes-and-patterns.md](references/routes-and-patterns.md).

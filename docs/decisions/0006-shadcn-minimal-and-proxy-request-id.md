# 0006 — shadcn/ui minimal init, proxy request-ID reuse, basic security headers

Context: Plan requires shadcn/ui init, proxy adds X-Request-ID (3.2), CSP nonce deferred to Phase 1 per review.
Decision: Minimal shadcn init: `components.json`, `src/lib/utils.ts` (`cn`), Tailwind v4 CSS variables, no generated primitives beyond placeholder shell (primitives added per-feature). Proxy reuses a valid incoming `X-Request-ID` (`[A-Za-z0-9_-]{1,64}`) else generates UUID. Frontend sets basic security headers only (nosniff, Referrer-Policy, frame-ancestors/object-src/base-uri/form-action via next.config headers); nonce CSP deferred to Phase 1.
Consequence: Phase 0 shell builds; Phase 1 adds nonce CSP + real primitives.

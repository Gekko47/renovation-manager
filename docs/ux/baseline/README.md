# U0 visual baseline — approved reference set

Captured 2026-12-19 from the current post-consolidation application tree
(application code at HEAD `243d3a3`; U0 adds test/docs/CI upload only) using
`frontend/tests/e2e/visual-baseline.spec.ts`.

These eight images are the small, reviewable reference subset of the full
30-route × 2-viewport (390×844 and 1440×900) baseline captured on every CI
e2e run and uploaded as the `visual-baseline` artifact
(`frontend/test-results/visual-baseline/`).

| Route | Viewports | Files |
|---|---|---|
| Login (`/login/`) | 390×844, 1440×900 | `*/login.png` |
| Projects (`/projects/`) | 390×844, 1440×900 | `*/projects.png` |
| Rooms (`/projects/{id}/rooms/`) | 390×844, 1440×900 | `*/rooms.png` |
| Capture (`/projects/{id}/capture/`) | 390×844, 1440×900 | `*/project-capture.png` |

Deterministic seeded fixtures (`Visual Baseline Project`, `Kitchen`,
`Sample Tile Store`, `Wall tiles`, `Metro 600`, fictional data only) are
created by the spec; dynamic values (timestamps, UUIDs, generated dates,
invitation expiry, plus timestamped fixtures from other e2e journeys) are
masked in grey before capture.

To refresh this reference set after an approved visual change:

```sh
VISUAL_BASELINE_UPDATE_REFERENCE=1 E2E_SPA_EMAIL=spa@example.com \
  E2E_SPA_PASSWORD=spa-password-12345 PLAYWRIGHT_BASE_URL=http://localhost:3000 \
  npx playwright test tests/e2e/visual-baseline.spec.ts
```

Run from `frontend/` against the e2e stack. Review the diff and commit only
intended reference changes; do not auto-accept unrelated visual drift.

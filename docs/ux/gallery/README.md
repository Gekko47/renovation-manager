# U1 Design Gallery Review Checkpoint

Screenshots captured by `frontend/tests/e2e/a-design-gallery.spec.ts` from the
route-less design gallery (`/?design-gallery=1` in a build with
`NEXT_PUBLIC_DESIGN_GALLERY=1`; no production route or route-table entry was
added):

- `gallery-1440x900.png` — desktop, full page, 1440×900 viewport.
- `gallery-360x740.png` — phone, full page, 360×740 viewport.

The gallery renders the accepted U1 defaults recorded in ADR 0055 and
`docs/UX_GUIDE.md` §2 (owner decision 1):

- semantic palette (`plaster`/`surface`/`ink`/`slate`/`line`/`edge`/`blueprint`/
  `tape`/`sage`/`rust`/`danger` with tints), room swatches and status tones;
- self-hosted Archivo variable font (weight 100–900, width 62–125%) with the
  OFL licence at `frontend/src/app/fonts/Archivo-OFL.txt`;
- `lucide-react` navigation icon set;
- all U1 primitives, form controls, overlays and states.

Refresh procedure:

```sh
make e2e
cp frontend/test-results/design-gallery/gallery-1440x900.png docs/ux/gallery/
cp frontend/test-results/design-gallery/gallery-360x740.png docs/ux/gallery/
```

The gallery stand-up is also covered by `frontend/tests/unit/ui-gallery.test.tsx`
(build flag off, query parsing, and gallery render). The Playwright spec runs
axe on the gallery and on an open dialog at desktop and 360 px and checks that
there is no horizontal overflow. Owner-requested visual changes, if any, are
applied before U2 starts.

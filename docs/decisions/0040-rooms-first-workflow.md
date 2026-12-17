# ADR 0040 — Rooms-first workflow and focused project tools

Status: Accepted (2026-12-17).

## Context

The app has a broad feature set, but the main homeowner workflow starts with
rooms, renovation items and product alternatives. Project tools and account
settings should be available without competing with that workflow. Store visits
also need to connect a supplier to a room and renovation type before products
are captured.

## Decision

- After sign-in, show the project list; opening or creating a project goes to its
  Rooms page. Accepting an invitation goes to that project's Rooms page.
- Keep rooms, renovation items, store visits and product capture in primary
  project navigation. Put overview, administration, reporting and account
  settings under the Project tools disclosure in the side menu.
- Show a room's renovation items on its detail page. Create rooms from a dialog
  at the bottom of the Rooms page.
- Collect store, room and renovation type in the visit dialog, then filter the
  available items and alternatives to that context. Link visit detail to the
  existing product capture flow with the item and supplier prefilled.
- Keep automatic photo specification OCR outside v1 as required by plan §1.2;
  record its proposed matching and create behavior in `docs/IDEAS.md`.

## Consequences

The workflow uses existing project, room, requirement, product option, supplier
visit and media records, so it adds no endpoint or migration. The existing
capability checks continue to control which primary and tool links appear.

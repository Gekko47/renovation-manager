# 0064. Completion plan: rooms first, volumes by default

Status: accepted (owner, 2026-12-26)

## Context
- The original build, the consolidation and UX phases U0–U2 are done. Five plans
  described the rest, with overlaps and outdated parts.
- A new user cannot install the release: the image address names a GitHub account
  that does not exist, and no release has been published since `v1.0.0-rc1`.
- The room page lists items without the chosen product, price or photo.

## Decision
`docs/plans/completion-plan.md` sets the remaining scope and order (R0–R8).

- **Room view:** a room switcher with the chosen room's items directly below.
  Replaces the tiles and tabs of UX plan U6-T1/T2.
- **Order:** rooms first. Replaces the U3–U10 order of ADR 0055.
- **Storage:** Docker volumes by default; `DATA_LOCATION` and `DB_DATA_LOCATION`
  can still name host folders. Amends ADR 0041 and ADR 0044. Built in R1.
- **Tags:** `v1.0.0-rc2` is published after R2, so the owner can test on a phone.
  Amends ADR 0060. The owner pushes tags.
- **Required before `v1.0.0`:** account security (ADR 0059), project export, edit
  conflicts, the offline photo queue (ADR 0058) and OCR, switched off (ADR 0056).
- **Archive:** archiving a project will remove external access. Permanent deletion
  is deferred because it conflicts with the no-hard-delete rule.
- **Decision log E–H:** blank answers take the recommended default unless ADRs
  0055–0063 decided otherwise.

## Consequences
- Project skills move to `.claude/skills`; `.roo/skills` links to them.
- Until R1 lands, the release still uses host folders and the old image address.
- Licence choice stays open until R8.

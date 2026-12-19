# ADR 0060 — Post-UX tag/release gate: no intermediate UX tags

Status: Accepted (2026-12-19).

## Context

ADR 0041 records the consolidation release/tag policy: legacy `phase-15`
(`deda1b1`) and `v1.0.0-rc1` (`12e0902`) stay untouched, history/tags are never
rewritten, `v1.0.0-rc2` is the current release-candidate naming, and phase
gates may use local/temporary tags for consolidation work.

The UX revision plan runs phases U0–U10 (plus U5B) and originally discussed
per-phase tags under ADR 0041. On 2026-12-19 the owner decided that repository
tag/release happens after the UX scope is completed, not at intermediate UX
phases (owner decision 7).

## Decision

- Commit each UX phase (Conventional Commits, `docs/PROGRESS.md` and
  `CHANGELOG.md` updates, observed/unobserved gate notes), but create **no git
  tags at intermediate UX phases U0–U9** (including U5B).
- Execute a single **post-UX tag/release step** only after the approved UX
  scope (U0–U10, including any owner-enabled OCR) is complete, the required
  gates are green, and owner phone/desktop review is recorded. The step is
  documented in `docs/PROGRESS.md`/`docs/HANDOVER.md`/release notes with
  evidence.
- The exact next release version/tag, release/public visibility and registry
  choices, multi-arch decisions and repository licence are **not fixed by this
  ADR**: they remain explicit owner/release decisions at that step (Q-18; F1/
  F4/B7/B8/B9). B9 licensing cannot be safely defaulted under the repository
  no-`LICENSE`-file rule; do not add a licence file silently.
- ADR 0041's legacy-tag rules remain in force: never move/delete `phase-15`
  (`deda1b1`) or `v1.0.0-rc1` (`12e0902`), never reuse `v1.0.0-rc1`, never
  rewrite history, and keep the release workflow exclusions of legacy tags.
  Until the post-UX decision, the current `v1.0.0-rc2` candidate and
  consolidation tags (if any) are unchanged; no new version is invented.
- Any later phase ADR uses the next free number (`0061+`; verify at action
  time). No tag/history action is taken by this planning ADR.

## Consequences

- UX phases are tracked by commits, PROGRESS, CHANGELOG and green gate evidence
  rather than tags. U10's acceptance/verification includes the post-UX release
  checklist; the actual tag/release is an owner-gated step after U10.
- The implementation plan's phase/release sections, traceability and open
  questions are updated to distinguish the decided tag gate (ADR 0060) from the
  remaining out-of-scope release/licence/visibility decisions.
- No repository source, configuration, tag or release state was changed by this
  ADR.

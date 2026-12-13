# Phase map — Phases 2–15 (plan §15)

Gate for every phase: `make ci` green, listed tests exist/pass, §0.6 checklist complete,
`docs/PROGRESS.md` updated, commit tagged `phase-N`. Layers per §3.3; add each new app to
`backend/.importlinter` at its layer in the same change.

| Phase | Build (apps/layer) | Key tests (register ids) | Primary mode → supporting |
|---|---|---|---|
| 2 Projects, members, invitations, audit | `audit` (2), `projects` (3): Project/Membership/Invitation, `capabilities.py`, `visibility.py`, `ProjectScopedViewSet`, hooks registry | S02, S03, S04 harness, S06 (accept), S09, S10, S18 (audit); last-owner; archived read-only; e2e invite/accept 2nd context | Architect (slice plan) → Code/backend-developer → security-auditor (matrix) → frontend-developer |
| 3 Rooms, categories, requirements, dashboard | `requirements` (5), `dashboard` (11); `workflow.py`, `EXTERNAL_VISIBLE`, archive-guard registry, category seeding hook | Transition table (all pairs); S03, S05, S15; archive guards; list query-count | Code/backend-developer + frontend-developer; tdd for workflow table |
| 4 Media and documents | `media` (4): upload/scan/re-encode/serve, `targets.py`, ClamAV profile, media commands, S23 complete | S11–S14, S23, S05 (shared-only); integration ClamAV EICAR; purge/stale tasks; e2e journey 3 | Code/backend-developer → cybersecurity-expert/security-auditor → devops-engineer (ClamAV profile) |
| 5 Suppliers and branches | `suppliers` (5); asset target `supplier`; external 403 | S02, S03, S04 additions, S15; archive-guard stub (real in Ph.9) | Code/backend-developer (reuse Ph.3 pattern) + frontend-developer |
| 6 Product options, offers, prices, comparison | `products` (6): GTIN, preferred-offer, current-price, comparison endpoint; targets `product_option`, `offer` | Option transition table; S03, S05 (price redaction); GTIN; price ordering; tax-basis conversion; e2e journey 2 | Code/backend-developer + tdd (GTIN/money) → frontend-developer (comparison UI) |
| 7 Supplier visits | `visits` (7); target `supplier_visit`; M2M same-project | S03 (M2M), S04, S05 (visits invisible externally) | Code/backend-developer + frontend-developer |
| 8 Decisions and comments | `decisions`, `comments` (7): propose/approve/decline/revoke, partial uniques, unified timeline | S16 (2-thread concurrency), S05, S04; supersede; `decision_in_use` stub→real Ph.9; e2e journey 4a | Code/backend-developer + tdd → security-auditor |
| 9 Purchasing and deliveries | `purchasing` (8), `core/idempotency.py`: PO/lines/deliveries, snapshots, archive guards real, target `purchase_order` | S17, S04, S05; snapshot stability; over-receipt; partial delivery; rounding/tax; e2e journey 5 | Code/backend-developer + tdd → qa-expert |
| 10 Budgets | `budgets` (9): allocation + all summary figures per scope | Scenario table (estimate/approved/partial/full/actual/foreign-ccy/multi-select…); S04, S05; query-count; e2e journey 4b | Code/backend-developer + algorithmic-problem-solver (calc) + tdd |
| 11 Schedule revisions and exports | `exports` (10): snapshot, immutability trigger, PDF/CSV worker, reports | S17, S18 (revision), S19, S05; snapshot determinism; PDF smoke; CSV columns; e2e issue/download | Code/backend-developer → security-auditor (S19) |
| 12 External access / builder portal | Cross-cutting, no new app: full S05 sweep, expiry task, builder UI polish | S05 full sweep (roles×flags), S10, S04 = 100% routes; e2e journey 6 | security-auditor (lead) → code-reviewer → frontend-developer |
| 13 Mobile capture and barcode | Draft options + `complete/`; capture UI, BarcodeDetector/fallback/manual | Draft constraint/completion; GTIN UI+API; scanner mocked tests; e2e journey 7 @390px | Code/frontend-developer + uiux-vibe-master (mobile viewport) |
| 14 Product URL import (optional, off by default) | `imports` (5): `safe_http.py`, ImportJob, `imports` queue + `worker-imports` profile | S25 hostile-input table, S26; size/timeout/content-type. **If any S25 test cannot pass: leave disabled, no routes, BLOCKERS.md** | cybersecurity-expert/penetration-tester (lead) → Code/backend-developer |
| 15 Hardening and release | No new features: scanners, `check_register.py`, query-count @1000 rows, backup/restore S24, fresh-clone, docs set | S22 final, S23 prod startup, S24 restore; axe every route; tag `v1.0.0-rc1` | security-auditor + devops-engineer/deployment-engineer → qa-expert, code-reviewer, documentation-engineer |

## Skill selection by phase

- Every phase: `renovation-phase-loop` + `renovation-backend-slice` + `renovation-access-control`
- UI phases (2–13): add `renovation-frontend-slice`
- Phase 4 (+13 uploads): add `renovation-media-pipeline`
- Phases 6, 8, 9, 10: add `renovation-domain-transactions`
- Phases 11, 14: add `renovation-exports-and-imports`
- Phase 12, 15, and any red CI: add `renovation-hardening-release`

## Mode notes

- Start each phase in **Architect** only to slice the phase into tasks; do the build in **Code**
  (backend-developer/frontend-developer specialisations). Use **tdd** where the plan demands
  table-driven/concurrency proof (Phases 3, 6, 8–10). Use **security-auditor** as reviewer,
  not author, for S-register work. Reserve **orchestrator/agent-organizer** for multi-phase
  planning sessions, not single-phase execution.

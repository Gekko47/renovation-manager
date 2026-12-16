# ADR 0031 — Phase 15 security register checker

Status: Accepted (2026-12-16; updated after final review F7).
Scope: `scripts/check_register.py`, `make check-register`, `make ci`, and the
S20/S23/S24 test naming fixes (plan §11.2, §15; review B4/B14; final-review F7
matching/fail-closed hardening).

## Context

Plan §15 requires `scripts/check_register.py` to fail if any S-id in §11.2 has
no test named for it, and to run in `make ci`. The review found the script
missing, no make target, S24 with no named test, S20 only present in a
`describe` title, and a location mismatch between plan §11.2 prose and the actual
tree: S25 lives under `backend/apps/imports/tests/`, and S20 is a frontend unit
test. The plan's S25/S26 exemption applies only if Phase 14 was skipped; Phase 14
is implemented (ADR 0027), so that exemption no longer applies.

## Decisions

1. **Canonical register source.** `scripts/check_register.py` is a stdlib-only
   Python script that parses the §11.2 table in `docs/IMPLEMENTATION_PLAN.md`.
   It expects exactly the 26 unique ids S01–S26 and fails if parsing yields a
   different count or duplicate/missing ids. It also cross-checks that
   `docs/SECURITY.md` lists the same register ids and fails on drift.
2. **Discovery roots.** Test names are discovered across:
   - `backend/tests/**/*.py`;
   - `backend/apps/*/tests/**/*.py`;
   - `frontend/tests/**/*.{ts,tsx}` (unit and e2e).

   Excluded: `.venv`, `node_modules`, `.git`, `__pycache__`, `.pytest_cache`,
   coverage output, `dist`, `.next` and generated files. Missing roots emit a
   clear diagnostic rather than a traceback.
3. **Matching and naming.** Only test modules are inspected: Python files
   matching `test_*.py` or `*_test.py`, and frontend files matching
   `*.test.{ts,tsx}` or `*.spec.{ts,tsx}`. Python S-ids are collected from the
   AST of collected test definitions only — module-level `test_sNN...`
   functions and `test_sNN...` methods on collected test classes (`Test*` /
   `*TestCase`) — matching `(?i)^test_s(\d{2})(?:_|$)`. Frontend S-ids are
   extracted from executable `it(...)`/`test(...)` call titles (including
   chained modifiers such as `test.skip`), not from `describe(...)` suite names,
   comments, string literals or object properties; titles must contain a
   case-insensitive token `sNN` delimited by non-alphanumerics or string
   boundaries. Helper classes/functions, non-test modules, describe-only titles,
   comments and string text therefore do not satisfy an S-id. A missing S-id is
   reported with the searched roots and the script exits non-zero. S20
   additionally gets an explicit `it("test_s20_...")` title in
   `frontend/tests/unit/proxy.test.ts` so the register id is attached to a real
   test, not only a `describe` block.
4. **No S25/S26 exemption now.** Because Phase 14 is complete, S25 and S26 are
   required like every other id; the `--phase14-skipped` exemption is not passed
   (the obsolete exemption path is removed from the normal flow). S25 is found
   in `backend/apps/imports/tests/` and S26 in `backend/tests/security/`.
5. **Wiring and test locations.** Add `make check-register` invoking
   `python3 scripts/check_register.py`, include it in `make ci`, and let CI call
   the make target only (ADR 0008). Tests for S23/S24 must be named
   `test_s23_*` / `test_s24_*`; the actual test tree locations above take
   precedence over the plan §11.2 prose about where tests live.
6. **Fail closed on unreadable sources.** An unreadable or unparseable test
   source is a gate failure (non-zero exit with the offending path), never a
   silent skip, so a corrupt/unreadable test file cannot hide a missing S-id.
7. **Diagnostics.** On failure the script lists each missing S-id and the roots
   searched; on success it reports the count of discovered ids/tests. It does
   not edit files and adds no dependencies.
8. **Self-tests.** Deterministic self-tests live in
   `backend/tests/infra/test_check_register.py` and cover false-positive and
   false-negative cases: Python helper classes / nested functions / non-test
   modules are ignored; comments, block comments, string literals, `describe`
   titles and object-property calls do not satisfy frontend ids; executable
   `it`/`test` (including `test.skip`) titles do; unreadable/unparseable sources
   and scan errors fail the gate. Current observed output:
   `26/26 ids mapped, 236 named test occurrence(s)`.

## Consequences

A missing named security test — or an unreadable/unparseable test source —
fails `make check-register`, `make ci` and CI. Only real collected test
definitions (Python) and executable `it`/`test` titles (frontend) satisfy an id,
so comments, describes, strings and helpers cannot create false positives. The
checker reflects real repository locations (app test packages and frontend unit
tests) without weakening the register. S20, S23 and S24 require explicit named
tests before the gate passes. The self-tests pin the discovery rules.

#!/usr/bin/env python3
"""Security test register checker (consolidation plan 11.2 / 15, ADR 0031/0041).

Parses the final canonical S01-S49 register table from
docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md §11.2, cross-checks that
docs/SECURITY.md mirrors the exact normalized rows (id, requirement, phase cells
and row order), and scans the real test locations for named tests carrying each
register id.

Discovery roots:
  - backend/tests/**/*.py
  - backend/apps/*/tests/**/*.py
  - frontend/tests/**/*.{ts,tsx}

Only test modules are inspected: Python files matching ``test_*.py`` or
``*_test.py``, and frontend files matching ``*.test.{ts,tsx}`` or
``*.spec.{ts,tsx}``. Python S-ids are collected from AST test definitions
(module-level ``test_sNN...`` functions and ``test_sNN...`` methods on
collected test classes), never from arbitrary class names, comments or
non-test helper text. Frontend S-ids are collected from executable
``it(...)``/``test(...)`` call titles, not ``describe`` suite names, comments
or string literals. Unreadable/unparseable test sources fail the gate instead
of being skipped silently.

Stdlib only, deterministic (all output sorted). Exits non-zero if parsing
yields anything other than the registered unique ids (the final S01-S49 set),
if docs/SECURITY.md register rows drift from the canonical consolidation plan
(changed id, requirement or phase cell, or changed row order), if a required
discovery root is missing, if any test source cannot be read/parsed, or if any
S-id has no named test. EXPECTED_IDS expands in lockstep as each phase's
registered named tests land (ADR 0041 decision 6; Phase 1B added S28-S31;
Phase 2 added S27; Phase 3A/3B added S32-S36; Phase 4 added S43-S45; Phase 5
GO added S42; Phase 6 GO added S37-S38; Phase 7 added S39-S40; Phase 8 added
S41; completion phase R7 added S46-S49 - the conditional IDs S37/S38/S42 are registered because ADR 0046/0048
recorded GO, so no conditional ID is skipped).
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_PATH = ROOT / "docs" / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"
SECURITY_PATH = ROOT / "docs" / "SECURITY.md"
REGISTER_HEADING = "## 11.2 Security test register"
# S01-S26 baseline, S27 Phase 2 trusted-proxy model, S28-S31 Phase 1B,
# S32-S36 Phase 3A/3B (release supply chain, base images, bootstrap/secret/
# loopback posture), S42 Phase 5 GO (DatabaseCache/throttle semantics), S43-S45
# Phase 4 (backup/restore, secret-key handling, safety-gated retention).
# S37/S38 were added by the Phase 6 GO (ADR 0048); S39/S40 by Phase 7
# (ADR 0050); S41 by Phase 8 (network-level egress isolation + operator
# verification script, ADR 0051). The final register is the full S01-S49 set:
# conditional IDs S37/S38/S42 are present because their spike ADRs recorded GO.
EXPECTED_IDS = tuple(f"S{number:02d}" for number in range(1, 50))


def _display(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)

EXCLUDED_PARTS = {
    ".venv",
    "node_modules",
    ".git",
    "__pycache__",
    ".pytest_cache",
    "coverage",
    "htmlcov",
    "dist",
    ".next",
}
PY_SUFFIXES = {".py"}
FRONTEND_SUFFIXES = {".ts", ".tsx"}

PY_TEST_FILE_RE = re.compile(r"^(?:test_.+|.+_test)\.py$")
FRONTEND_TEST_FILE_RE = re.compile(r"\.(?:test|spec)\.(?:ts|tsx)$")
PY_TEST_NAME_RE = re.compile(r"^test_s(\d{2})(?:_|$)", re.IGNORECASE)
TOKEN_RE = re.compile(r"(?i)(?<![A-Za-z0-9])s(\d{2})(?![0-9])")

RegisterRow = tuple[str, str, str]


def _normalise_register_cell(cell: str) -> str:
    return re.sub(r"\s+", " ", cell).strip()


def _parse_register_rows(text: str, source: Path) -> list[RegisterRow] | None:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip().lower() == REGISTER_HEADING.lower():
            start = index
            break
    if start is None:
        print(
            f"check_register: register heading {REGISTER_HEADING!r} "
            f"not found in {_display(source)}"
        )
        return None

    rows: list[RegisterRow] = []
    for line in lines[start + 1 :]:
        stripped = line.strip()
        if re.match(r"^#{1,6}\s", line) or stripped.startswith("---"):
            break
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.split("|")]
        if cells and cells[0] == "":
            cells = cells[1:]
        if cells and cells[-1] == "":
            cells = cells[:-1]
        if not cells or not re.match(r"^S\d{2}$", cells[0]):
            continue
        if len(cells) != 3:
            print(
                f"check_register: malformed register row in {_display(source)}: "
                f"{stripped}"
            )
            return None
        rows.append(
            (
                cells[0],
                _normalise_register_cell(cells[1]),
                _normalise_register_cell(cells[2]),
            )
        )
    return rows


def _parse_register_ids(text: str, source: Path) -> list[str] | None:
    rows = _parse_register_rows(text, source)
    if rows is None:
        return None
    return [sid for sid, _requirement, _phase in rows]


def _validate_ids(ids: list[str], source: Path) -> list[str] | None:
    problems: list[str] = []
    duplicates = sorted({sid for sid in ids if ids.count(sid) > 1})
    if duplicates:
        problems.append(f"duplicate ids: {', '.join(duplicates)}")
    unexpected = sorted(set(ids) - set(EXPECTED_IDS))
    if unexpected:
        problems.append(f"unexpected ids: {', '.join(unexpected)}")
    missing = sorted(set(EXPECTED_IDS) - set(ids))
    if missing:
        problems.append(f"missing ids: {', '.join(missing)}")
    if len(ids) != len(EXPECTED_IDS):
        problems.append(f"expected {len(EXPECTED_IDS)} ids, parsed {len(ids)}")
    for problem in problems:
        print(f"check_register: {_display(source)} register parse error: {problem}")
    return problems or None


def _describe_row_difference(
    plan_row: RegisterRow, security_row: RegisterRow
) -> str:
    labels = ("id", "requirement", "phase")
    differences = [
        f"{label} plan={plan_value!r} security={security_value!r}"
        for label, plan_value, security_value in zip(labels, plan_row, security_row)
        if plan_value != security_value
    ]
    return "; ".join(differences)


def _register_rows_match(
    plan_rows: list[RegisterRow], security_rows: list[RegisterRow]
) -> bool:
    if plan_rows == security_rows:
        return True
    print(
        f"check_register: {_display(SECURITY_PATH)} register rows drift from "
        f"{_display(PLAN_PATH)}:"
    )
    max_rows = max(len(plan_rows), len(security_rows))
    for index in range(max_rows):
        row_number = index + 1
        if index >= len(plan_rows):
            print(f"  row {row_number}: only in security: {security_rows[index]}")
        elif index >= len(security_rows):
            print(f"  row {row_number}: only in plan: {plan_rows[index]}")
        elif plan_rows[index] != security_rows[index]:
            print(
                f"  row {row_number}: "
                f"{_describe_row_difference(plan_rows[index], security_rows[index])}"
            )
    return False


def _is_excluded(path: Path) -> bool:
    return any(part in EXCLUDED_PARTS for part in path.parts)


def _collect_files(root: Path, suffixes: set[str]) -> list[Path]:
    files: list[Path] = []
    if not root.is_dir():
        return files
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in suffixes and not _is_excluded(path):
            files.append(path)
    return sorted(files)


def _record(
    found: dict[str, list[tuple[str, int, str]]],
    sid: str,
    rel_path: str,
    line: int,
    name: str,
) -> None:
    found.setdefault(sid, []).append((rel_path, line, name))


def _base_name(node: ast.expr) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _python_named_test_definitions(tree: ast.AST) -> list[tuple[str, int]]:
    """Return collected test definitions named test_sNN... with line numbers."""
    results: list[tuple[str, int]] = []

    def visit_module(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if PY_TEST_NAME_RE.match(node.name):
                    results.append((node.name, node.lineno))
            elif isinstance(node, ast.ClassDef):
                is_test_class = node.name.startswith("Test") or any(
                    _base_name(base).endswith("TestCase") for base in node.bases
                )
                if not is_test_class:
                    continue
                for member in node.body:
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)) and (
                        member.name.startswith("test") and PY_TEST_NAME_RE.match(member.name)
                    ):
                        results.append((member.name, member.lineno))

    visit_module(list(getattr(tree, "body", [])))
    return results


def _scan_python(
    path: Path, display: str, found: dict[str, list[tuple[str, int, str]]]
) -> str | None:
    if not PY_TEST_FILE_RE.match(path.name):
        return None
    try:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=display)
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        return f"could not read/parse {display}: {exc}"
    for name, line in _python_named_test_definitions(tree):
        match = PY_TEST_NAME_RE.match(name)
        if match:
            _record(found, f"S{match.group(1)}", display, line, name)
    return None


def _tokenize_frontend(text: str) -> list[tuple[str, str, int]]:
    """Small TypeScript lexer: skips comments, keeps string and ident tokens."""
    tokens: list[tuple[str, str, int]] = []
    index = 0
    line = 1
    length = len(text)
    while index < length:
        char = text[index]
        if char in " \t\r\n":
            if char == "\n":
                line += 1
            index += 1
            continue
        if char == "/" and index + 1 < length and text[index + 1] == "/":
            index += 2
            while index < length and text[index] != "\n":
                index += 1
            continue
        if char == "/" and index + 1 < length and text[index + 1] == "*":
            index += 2
            while index + 1 < length and not (
                text[index] == "*" and text[index + 1] == "/"
            ):
                if text[index] == "\n":
                    line += 1
                index += 1
            index = min(length, index + 2)
            continue
        if char in "'\"`":
            quote = char
            start_line = line
            index += 1
            chars: list[str] = []
            while index < length:
                current = text[index]
                if current == "\\" and index + 1 < length:
                    next_char = text[index + 1]
                    if next_char == "\n":
                        line += 1
                    else:
                        chars.append(next_char)
                    index += 2
                    continue
                if current == quote:
                    index += 1
                    break
                if current == "\n":
                    line += 1
                chars.append(current)
                index += 1
            tokens.append(("string", "".join(chars), start_line))
            continue
        if char.isalpha() or char in "_$":
            start = index
            start_line = line
            index += 1
            while index < length and (text[index].isalnum() or text[index] in "_$"):
                index += 1
            tokens.append(("ident", text[start:index], start_line))
            continue
        tokens.append(("punct", char, line))
        index += 1
    return tokens


def _frontend_test_titles(text: str) -> list[tuple[str, int]]:
    tokens = _tokenize_frontend(text)
    titles: list[tuple[str, int]] = []
    index = 0
    while index < len(tokens):
        kind, value, line = tokens[index]
        if kind != "ident" or value not in {"it", "test"}:
            index += 1
            continue
        if index > 0 and tokens[index - 1][0] == "punct" and tokens[index - 1][1] == ".":
            index += 1
            continue
        cursor = index + 1
        # Allow chained test modifiers, e.g. test.skip / it.only / test.each.
        while (
            cursor + 1 < len(tokens)
            and tokens[cursor][0] == "punct"
            and tokens[cursor][1] == "."
            and tokens[cursor + 1][0] == "ident"
        ):
            cursor += 2
        if (
            cursor + 1 < len(tokens)
            and tokens[cursor][0] == "punct"
            and tokens[cursor][1] == "("
            and tokens[cursor + 1][0] == "string"
        ):
            titles.append((tokens[cursor + 1][1], line))
            index = cursor + 2
            continue
        index += 1
    return titles


def _scan_frontend(
    path: Path, display: str, found: dict[str, list[tuple[str, int, str]]]
) -> str | None:
    if not FRONTEND_TEST_FILE_RE.search(path.name):
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return f"could not read {display}: {exc}"
    for title, line in _frontend_test_titles(text):
        for token in TOKEN_RE.finditer(title):
            _record(found, f"S{token.group(1)}", display, line, title)
    return None


def main() -> int:
    for path, label in (
        (PLAN_PATH, "consolidation plan"),
        (SECURITY_PATH, "security doc"),
    ):
        if not path.is_file():
            print(f"check_register: {label} not found: {_display(path)}")
            return 2
        try:
            path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"check_register: could not read {label} {_display(path)}: {exc}")
            return 2

    plan_rows = _parse_register_rows(PLAN_PATH.read_text(encoding="utf-8"), PLAN_PATH)
    if plan_rows is None:
        return 2
    plan_ids = [sid for sid, _requirement, _phase in plan_rows]
    if _validate_ids(plan_ids, PLAN_PATH):
        return 2

    security_rows = _parse_register_rows(
        SECURITY_PATH.read_text(encoding="utf-8"), SECURITY_PATH
    )
    if security_rows is None:
        return 2
    security_ids = [sid for sid, _requirement, _phase in security_rows]
    security_problems = _validate_ids(security_ids, SECURITY_PATH)
    if security_problems:
        return 2
    if not _register_rows_match(plan_rows, security_rows):
        return 2

    roots: list[tuple[Path, str, set[str]]] = []
    backend_tests = ROOT / "backend" / "tests"
    app_tests = sorted(
        path for path in (ROOT / "backend" / "apps").glob("*/tests") if path.is_dir()
    )
    frontend_tests = ROOT / "frontend" / "tests"

    missing_roots: list[str] = []
    if backend_tests.is_dir():
        roots.append((backend_tests, "backend/tests", PY_SUFFIXES))
    else:
        missing_roots.append("backend/tests/**/*.py")
    if app_tests:
        for path in app_tests:
            roots.append((path, path.relative_to(ROOT).as_posix(), PY_SUFFIXES))
    else:
        missing_roots.append("backend/apps/*/tests/**/*.py")
    if frontend_tests.is_dir():
        roots.append((frontend_tests, "frontend/tests", FRONTEND_SUFFIXES))
    else:
        missing_roots.append("frontend/tests/**/*.{ts,tsx}")

    if missing_roots:
        print("check_register: required discovery roots missing:")
        for pattern in missing_roots:
            print(f"  - {pattern}")
        return 1

    searched_roots = [
        "backend/tests/**/*.py",
        "backend/apps/*/tests/**/*.py",
        "frontend/tests/**/*.{ts,tsx}",
    ]
    found: dict[str, list[tuple[str, int, str]]] = {}
    scan_errors: list[str] = []
    for root, _display_root, suffixes in roots:
        for path in _collect_files(root, suffixes):
            display = path.relative_to(ROOT).as_posix()
            error = (
                _scan_python(path, display, found)
                if path.suffix in PY_SUFFIXES
                else _scan_frontend(path, display, found)
            )
            if error is not None:
                scan_errors.append(error)

    if scan_errors:
        print(f"check_register: FAIL - {len(scan_errors)} test source(s) unreadable/unparseable:")
        for error in scan_errors:
            print(f"  - {error}")
        return 2

    for sid in found:
        found[sid] = sorted(set(found[sid]))

    missing_ids = [sid for sid in EXPECTED_IDS if not found.get(sid)]
    if missing_ids:
        print(f"check_register: FAIL - {len(missing_ids)} S-id(s) have no named test:")
        for sid in missing_ids:
            print(f"  - {sid}")
        print("check_register: searched roots:")
        for pattern in searched_roots:
            print(f"  - {pattern}")
        print(
            "check_register: add a real test named test_sNN_* (backend test module) "
            "or an executable it/test title containing sNN (frontend)."
        )
        return 1

    total_tests = sum(len(entries) for entries in found.values())
    print(
        f"check_register: OK - {len(EXPECTED_IDS)}/{len(EXPECTED_IDS)} ids mapped, "
        f"{total_tests} named test occurrence(s) across:"
    )
    for pattern in searched_roots:
        print(f"  searched {pattern}")
    for sid in EXPECTED_IDS:
        entries = found[sid]
        samples = ", ".join(f"{path}:{line} ({name})" for path, line, name in entries[:3])
        suffix = f" (+{len(entries) - 3} more)" if len(entries) > 3 else ""
        print(f"  {sid}: {len(entries)} test(s) - {samples}{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

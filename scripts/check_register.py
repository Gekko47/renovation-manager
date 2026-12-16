#!/usr/bin/env python3
"""Security test register checker (plan 11.2 / 15, ADR 0031).

Parses the canonical S01-S26 register table from docs/IMPLEMENTATION_PLAN.md
§11.2, cross-checks docs/SECURITY.md lists the same ids, and scans the real
test locations for named tests carrying each register id.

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
yields anything other than exactly 26 unique ids S01-S26, if docs/SECURITY.md
drifts from the plan, if a required discovery root is missing, if any test
source cannot be read/parsed, or if any S-id has no named test.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_PATH = ROOT / "docs" / "IMPLEMENTATION_PLAN.md"
SECURITY_PATH = ROOT / "docs" / "SECURITY.md"
REGISTER_HEADING = "## 11.2 Security test register"
EXPECTED_IDS = tuple(f"S{number:02d}" for number in range(1, 27))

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


def _parse_register_ids(text: str, source: Path) -> list[str] | None:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip().lower() == REGISTER_HEADING.lower():
            start = index
            break
    if start is None:
        print(f"check_register: register heading {REGISTER_HEADING!r} not found in {source}")
        return None

    ids: list[str] = []
    for line in lines[start + 1 :]:
        stripped = line.strip()
        if re.match(r"^#{1,6}\s", line) or stripped.startswith("---"):
            break
        match = re.match(r"^\|\s*(S\d{2})\s*\|", stripped)
        if match:
            ids.append(match.group(1))
    return ids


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
        print(f"check_register: {source} register parse error: {problem}")
    return problems or None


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
    for path, label in ((PLAN_PATH, "implementation plan"), (SECURITY_PATH, "security doc")):
        if not path.is_file():
            print(f"check_register: {label} not found: {path}")
            return 2
        try:
            path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            print(f"check_register: could not read {label} {path}: {exc}")
            return 2

    plan_ids = _parse_register_ids(PLAN_PATH.read_text(encoding="utf-8"), PLAN_PATH)
    if plan_ids is None:
        return 2
    if _validate_ids(plan_ids, PLAN_PATH):
        return 2

    security_ids = _parse_register_ids(SECURITY_PATH.read_text(encoding="utf-8"), SECURITY_PATH)
    if security_ids is None:
        return 2
    security_problems = _validate_ids(security_ids, SECURITY_PATH)
    if security_problems:
        return 2
    if set(security_ids) != set(plan_ids):
        print(
            "check_register: docs/SECURITY.md register ids drift from "
            f"docs/IMPLEMENTATION_PLAN.md: only in plan={sorted(set(plan_ids) - set(security_ids))}, "
            f"only in security={sorted(set(security_ids) - set(plan_ids))}"
        )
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

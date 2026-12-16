"""Deterministic self-tests for scripts/check_register.py discovery rules."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "check_register.py"


def _load_checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_register_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_register_python_collects_only_test_definitions(tmp_path: Path) -> None:
    checker = _load_checker()
    test_file = tmp_path / "test_sample.py"
    test_file.write_text(
        "def test_s09_real():\n"
        "    pass\n\n"
        "class Helper:\n"
        "    def test_s10_helper_method(self):\n"
        "        pass\n\n"
        "class TestCollected:\n"
        "    def test_s11_class_method(self):\n"
        "        pass\n\n"
        "def outer():\n"
        "    def test_s12_nested():\n"
        "        pass\n",
        encoding="utf-8",
    )
    found: dict[str, list[tuple[str, int, str]]] = {}
    assert checker._scan_python(test_file, "test_sample.py", found) is None
    assert set(found) == {"S09", "S11"}
    assert found["S09"][0][2] == "test_s09_real"
    assert found["S11"][0][2] == "test_s11_class_method"

    helper = tmp_path / "helper.py"
    helper.write_text("def test_s13_not_a_test_module():\n    pass\n", encoding="utf-8")
    assert checker._scan_python(helper, "helper.py", found) is None
    assert "S13" not in found


def test_check_register_frontend_collects_only_executable_it_test_titles(
    tmp_path: Path,
) -> None:
    checker = _load_checker()
    file = tmp_path / "sample.test.ts"
    file.write_text(
        '// it("test_s09_comment", () => {});\n'
        '/* test("test_s10_block", () => {}); */\n'
        "const text = 'it(\"test_s11_in_string\")';\n"
        'describe("test_s12_describe_only", () => {});\n'
        'it("test_s13_real", () => {});\n'
        "test.skip(`test_s14_skipped`, () => {});\n"
        'obj.test("test_s15_property", () => {});\n',
        encoding="utf-8",
    )
    found: dict[str, list[tuple[str, int, str]]] = {}
    assert checker._scan_frontend(file, "sample.test.ts", found) is None
    assert set(found) == {"S13", "S14"}
    assert found["S13"][0][2] == "test_s13_real"
    assert found["S14"][0][2] == "test_s14_skipped"


def test_check_register_fails_on_unreadable_test_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = _load_checker()
    test_file = tmp_path / "test_unreadable.py"
    test_file.write_text("def test_s23_example():\n    pass\n", encoding="utf-8")
    real_read_text = Path.read_text

    def deny(self: Path, *args: object, **kwargs: object) -> str:
        if self == test_file:
            raise PermissionError("denied")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", deny)
    found: dict[str, list[tuple[str, int, str]]] = {}
    error = checker._scan_python(test_file, "test_unreadable.py", found)
    assert error is not None
    assert "could not read/parse" in error
    assert found == {}

    frontend = tmp_path / "unreadable.test.ts"
    frontend.write_text('it("test_s20_x", () => {});\n', encoding="utf-8")

    def deny_frontend(self: Path, *args: object, **kwargs: object) -> str:
        if self == frontend:
            raise OSError("denied")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", deny_frontend)
    assert checker._scan_frontend(frontend, "unreadable.test.ts", found) is not None


def test_check_register_main_fails_closed_on_scan_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo"
    (root / "backend" / "tests").mkdir(parents=True)
    (root / "backend" / "apps" / "core" / "tests").mkdir(parents=True)
    (root / "frontend" / "tests").mkdir(parents=True)
    (root / "backend" / "tests" / "test_a.py").write_text(
        "def test_s01_example():\n    pass\n", encoding="utf-8"
    )
    (root / "frontend" / "tests" / "a.test.ts").write_text(
        'it("test_s20_example", () => {});\n', encoding="utf-8"
    )
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "_scan_python", lambda *_a, **_k: "simulated read failure")
    assert checker.main() == 2

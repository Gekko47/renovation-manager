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


def _register_text(
    ids: list[str],
    requirements: dict[str, str] | None = None,
    phases: dict[str, str] | None = None,
) -> str:
    requirement_overrides = requirements or {}
    phase_overrides = phases or {}
    rows = "\n".join(
        f"| {sid} | {requirement_overrides.get(sid, 'control description')} "
        f"| {phase_overrides.get(sid, '0')} |"
        for sid in ids
    )
    return (
        "# Plan fixture\n\n"
        "## 11.2 Security test register\n\n"
        "| ID | Control | Phase |\n"
        "|---|---|---|\n"
        f"{rows}\n\n"
        "## Next section\n"
    )


def _write_register_fixture(
    root: Path,
    plan_ids: list[str],
    security_ids: list[str],
    *,
    plan_requirements: dict[str, str] | None = None,
    plan_phases: dict[str, str] | None = None,
    security_requirements: dict[str, str] | None = None,
    security_phases: dict[str, str] | None = None,
) -> tuple[Path, Path]:
    docs = root / "docs"
    docs.mkdir(parents=True)
    (root / "backend" / "tests").mkdir(parents=True)
    (root / "backend" / "apps" / "core" / "tests").mkdir(parents=True)
    (root / "frontend" / "tests").mkdir(parents=True)
    plan = docs / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"
    security = docs / "SECURITY.md"
    plan.write_text(_register_text(plan_ids, plan_requirements, plan_phases), encoding="utf-8")
    security.write_text(
        _register_text(security_ids, security_requirements, security_phases),
        encoding="utf-8",
    )
    return plan, security


def test_check_register_canonical_source_is_consolidation_plan() -> None:
    checker = _load_checker()
    assert checker.PLAN_PATH == ROOT / "docs" / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"
    assert checker.SECURITY_PATH == ROOT / "docs" / "SECURITY.md"
    assert checker.REGISTER_HEADING == "## 11.2 Security test register"
    expected = tuple(f"S{number:02d}" for number in range(1, 37)) + ("S42",) + ("S43", "S44", "S45")
    assert checker.EXPECTED_IDS == expected
    assert "S27" in checker.EXPECTED_IDS
    assert "S32" in checker.EXPECTED_IDS and "S36" in checker.EXPECTED_IDS
    assert "S42" in checker.EXPECTED_IDS
    assert "S43" in checker.EXPECTED_IDS and "S45" in checker.EXPECTED_IDS
    assert "CONSOLIDATION_IMPLEMENTATION_PLAN.md" in (checker.__doc__ or "")
    assert "S01-S36" in (checker.__doc__ or "")
    assert "S42" in (checker.__doc__ or "")
    assert "S43-S45" in (checker.__doc__ or "")
    assert "S28-S31" in (checker.__doc__ or "")
    assert "S32-S36" in (checker.__doc__ or "")
    for reserved in ("S37", "S38", "S39", "S40", "S41", "S46"):
        assert reserved not in checker.EXPECTED_IDS

    plan_ids = checker._parse_register_ids(
        checker.PLAN_PATH.read_text(encoding="utf-8"), checker.PLAN_PATH
    )
    security_ids = checker._parse_register_ids(
        checker.SECURITY_PATH.read_text(encoding="utf-8"), checker.SECURITY_PATH
    )
    assert plan_ids == list(checker.EXPECTED_IDS)
    assert security_ids == list(checker.EXPECTED_IDS)
    plan_rows = checker._parse_register_rows(
        checker.PLAN_PATH.read_text(encoding="utf-8"), checker.PLAN_PATH
    )
    security_rows = checker._parse_register_rows(
        checker.SECURITY_PATH.read_text(encoding="utf-8"), checker.SECURITY_PATH
    )
    assert plan_rows is not None
    assert plan_rows == security_rows
    assert [row[0] for row in plan_rows] == list(checker.EXPECTED_IDS)
    assert all(row[1] and row[2] for row in plan_rows)


def test_check_register_validate_ids_rejects_missing_duplicate_and_unexpected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    source = tmp_path / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"
    valid = list(checker.EXPECTED_IDS)
    assert checker._validate_ids(valid, source) is None
    assert checker._validate_ids([sid for sid in valid if sid != "S07"], source) is not None
    assert checker._validate_ids(valid + ["S01"], source) is not None
    assert checker._validate_ids(valid + ["S37"], source) is not None
    assert checker._validate_ids(valid + ["S38"], source) is not None
    assert checker._validate_ids(valid + ["S39"], source) is not None
    assert checker._validate_ids(valid + ["S40"], source) is not None
    assert checker._validate_ids(valid + ["S41"], source) is not None
    assert checker._validate_ids(valid + ["S46"], source) is not None
    output = capsys.readouterr().out
    assert "missing ids: S07" in output
    assert "duplicate ids: S01" in output
    assert "unexpected ids: S37" in output
    assert "unexpected ids: S38" in output
    assert "unexpected ids: S39" in output
    assert "unexpected ids: S40" in output
    assert "unexpected ids: S41" in output
    assert "unexpected ids: S46" in output


def test_check_register_main_accepts_new_plan_path_and_named_tests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo"
    plan_ids = list(checker.EXPECTED_IDS)
    plan, security = _write_register_fixture(root, plan_ids, plan_ids)
    (root / "backend" / "tests" / "test_fixture.py").write_text(
        "".join(f"def test_{sid.lower()}_fixture():\n    pass\n" for sid in checker.EXPECTED_IDS),
        encoding="utf-8",
    )
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 0


def test_check_register_main_rejects_mirror_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo"
    plan_ids = list(checker.EXPECTED_IDS)
    plan, security = _write_register_fixture(
        root, plan_ids, [sid for sid in plan_ids if sid != "S26"]
    )
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    output = capsys.readouterr().out
    assert "docs/SECURITY.md register parse error: missing ids: S26" in output
    expected_fragment = (
        f"expected {len(checker.EXPECTED_IDS)} ids, parsed {len(checker.EXPECTED_IDS) - 1}"
    )
    assert expected_fragment in output


def test_check_register_main_rejects_row_cell_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    plan_ids = list(checker.EXPECTED_IDS)

    requirement_root = tmp_path / "repo-requirement"
    plan, security = _write_register_fixture(
        requirement_root,
        plan_ids,
        plan_ids,
        security_requirements={"S07": "changed requirement text"},
    )
    monkeypatch.setattr(checker, "ROOT", requirement_root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    output = capsys.readouterr().out
    assert (
        "docs/SECURITY.md register rows drift from docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md"
        in output
    )
    assert (
        "row 7: requirement plan='control description' security='changed requirement text'"
    ) in output

    phase_root = tmp_path / "repo-phase"
    plan, security = _write_register_fixture(
        phase_root,
        plan_ids,
        plan_ids,
        security_phases={"S12": "99"},
    )
    monkeypatch.setattr(checker, "ROOT", phase_root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    output = capsys.readouterr().out
    assert (
        "docs/SECURITY.md register rows drift from docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md"
        in output
    )
    assert "row 12: phase plan='0' security='99'" in output


def test_check_register_main_rejects_row_order_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo-order"
    plan_ids = list(checker.EXPECTED_IDS)
    security_ids = list(plan_ids)
    security_ids[0], security_ids[1] = security_ids[1], security_ids[0]
    plan, security = _write_register_fixture(root, plan_ids, security_ids)
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    output = capsys.readouterr().out
    assert (
        "docs/SECURITY.md register rows drift from docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md"
        in output
    )
    assert "row 1: id plan='S01' security='S02'" in output
    assert "row 2: id plan='S02' security='S01'" in output


def test_check_register_main_rejects_next_unallocated_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo-s37"
    plan_ids = list(checker.EXPECTED_IDS)
    plan, security = _write_register_fixture(root, plan_ids + ["S37"], plan_ids + ["S37"])
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    output = capsys.readouterr().out
    assert "unexpected ids: S37" in output
    assert "docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md register parse error" in output


def test_check_register_main_fails_closed_on_unreadable_canonical_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    checker = _load_checker()
    root = tmp_path / "repo"
    plan_ids = list(checker.EXPECTED_IDS)
    plan, security = _write_register_fixture(root, plan_ids, plan_ids)
    real_read_text = Path.read_text

    def deny(self: Path, *args: object, **kwargs: object) -> str:
        if self in (plan, security):
            raise PermissionError("denied")
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", deny)
    monkeypatch.setattr(checker, "ROOT", root)
    monkeypatch.setattr(checker, "PLAN_PATH", plan)
    monkeypatch.setattr(checker, "SECURITY_PATH", security)
    assert checker.main() == 2
    assert "could not read consolidation plan" in capsys.readouterr().out

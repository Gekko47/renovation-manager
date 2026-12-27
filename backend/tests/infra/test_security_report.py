"""Deterministic tests for scripts/security_report.py allowlist severity matching."""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "security_report.py"


def _load_report_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("security_report_under_test", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_scenario(
    tmp_path: Path, *, finding_severity: str, allowlist_severity: str
) -> tuple[Path, Path, Path]:
    raw = tmp_path / "trivy-fs.json"
    raw.write_text(
        json.dumps(
            {
                "SchemaVersion": 2,
                "ArtifactName": "test",
                "Results": [
                    {
                        "Target": "fixture",
                        "Vulnerabilities": [
                            {
                                "VulnerabilityID": "CVE-2099-0001",
                                "PkgName": "fixture-package",
                                "InstalledVersion": "1.0.0",
                                "FixedVersion": "",
                                "Severity": finding_severity,
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    meta = tmp_path / "meta.tsv"
    meta.write_text(f"trivy-fs\tran\t0.77.0\t{raw}\t\n", encoding="utf-8")
    allowlist = tmp_path / "allowlist.md"
    allowlist.write_text(
        "# Security scan allowlist\n\n"
        "## Allowlist entries\n\n"
        "| Tool | Finding ID | Severity | Reason | Added | Expires |\n"
        "|---|---|---|---|---|---|\n"
        f"| trivy | CVE-2099-0001 | {allowlist_severity} | "
        "Synthetic fixture verifying allowlist severity rank enforcement. | "
        "2020-01-01 | - |\n",
        encoding="utf-8",
    )
    return meta, allowlist, tmp_path / "reports"


@pytest.mark.parametrize(
    ("finding_severity", "allowlist_severity", "expected_rc", "expected_allowlisted"),
    [
        ("CRITICAL", "high", 1, False),
        ("CRITICAL", "critical", 0, True),
        ("HIGH", "critical", 0, True),
        ("HIGH", "high", 0, True),
    ],
)
def test_security_report_allowlist_severity_rank(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    finding_severity: str,
    allowlist_severity: str,
    expected_rc: int,
    expected_allowlisted: bool,
) -> None:
    module = _load_report_module()
    meta, allowlist, report_dir = _write_scenario(
        tmp_path,
        finding_severity=finding_severity,
        allowlist_severity=allowlist_severity,
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(SCRIPT),
            "--report-dir",
            str(report_dir),
            "--allowlist",
            str(allowlist),
            "--meta",
            str(meta),
        ],
    )
    rc = module.main()
    summary: dict[str, Any] = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
    findings: list[dict[str, Any]] = json.loads(
        (report_dir / "findings.json").read_text(encoding="utf-8")
    )
    assert rc == expected_rc
    assert summary["result"] == ("pass" if expected_rc == 0 else "fail")
    assert len(findings) == 1
    assert findings[0]["id"] == "CVE-2099-0001"
    assert findings[0]["allowlisted"] is expected_allowlisted
    if expected_rc == 1:
        assert any(
            "severity" in error and "cannot allow critical finding" in error
            for error in summary["errors"]
        )
        assert [v["id"] for v in summary["violations"]] == ["CVE-2099-0001"]
    else:
        assert summary["violations"] == []
        assert summary["errors"] == []


def test_security_report_unused_allowlist_entry_is_warning_not_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = _load_report_module()
    meta, allowlist, report_dir = _write_scenario(
        tmp_path,
        finding_severity="HIGH",
        allowlist_severity="high",
    )
    with allowlist.open("a", encoding="utf-8") as handle:
        handle.write(
            "| trivy | CVE-2099-0002 | high | "
            "Synthetic unused fixture row verifying stale rows are warnings only. | "
            "2020-01-01 | - |\n"
        )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(SCRIPT),
            "--report-dir",
            str(report_dir),
            "--allowlist",
            str(allowlist),
            "--meta",
            str(meta),
        ],
    )
    rc = module.main()
    summary: dict[str, Any] = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
    assert rc == 0
    assert summary["result"] == "pass"
    assert summary["violations"] == []
    assert summary["errors"] == []
    assert summary["allowlist"]["entries"] == 2
    assert summary["allowlist"]["matched"] == ["trivy:CVE-2099-0001"]
    assert summary["allowlist"]["unused"] == ["trivy:CVE-2099-0002"]
    assert summary["allowlist"]["errors"] == []


def _run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, fixed: str = "", expires: str = "-"
) -> tuple[int, dict[str, Any]]:
    module = _load_report_module()
    meta, allowlist, report_dir = _write_scenario(
        tmp_path, finding_severity="HIGH", allowlist_severity="high"
    )
    raw = tmp_path / "trivy-fs.json"
    raw.write_text(raw.read_text().replace('"FixedVersion": ""', f'"FixedVersion": "{fixed}"'))
    allowlist.write_text(allowlist.read_text().replace("| - |", f"| {expires} |"))
    args = {"--report-dir": report_dir, "--allowlist": allowlist, "--meta": meta}
    argv = [str(part) for pair in args.items() for part in pair]
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--ci", *argv])
    code = module.main()
    return code, json.loads((report_dir / "summary.json").read_text())


def test_an_exception_ends_when_a_fix_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, summary = _run(tmp_path, monkeypatch, fixed="1.0.1")
    assert code == 1
    assert any("a fixed version exists" in error for error in summary["errors"])
    assert [v["id"] for v in summary["violations"]] == ["CVE-2099-0001"]


def test_ci_warns_before_an_exception_expires(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    today = dt.datetime.now(dt.UTC).date()
    code, summary = _run(tmp_path, monkeypatch, expires=str(today + dt.timedelta(20)))
    assert code == 0
    assert len(summary["allowlist"]["expiring"]) == 1
    assert "::warning title=Security exceptions expire soon::" in capsys.readouterr().out
    code, summary = _run(tmp_path, monkeypatch, expires=str(today + dt.timedelta(40)))
    assert code == 0
    assert summary["allowlist"]["expiring"] == []
    code, _ = _run(tmp_path, monkeypatch, expires=str(today))
    assert code == 1


def test_dependabot_watches_the_folder_of_the_dockerfile() -> None:
    text = (ROOT / ".github" / "dependabot.yml").read_text()
    folders = re.findall(r'package-ecosystem: "docker"\n    directory: "/([^"]*)"', text)
    assert folders
    assert all((ROOT / folder / "Dockerfile").is_file() for folder in folders)

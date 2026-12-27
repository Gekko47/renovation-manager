#!/usr/bin/env python3
"""Normalize security scanner output, enforce the allowlist and write a summary.

Contract (ADR 0032):
- Parses raw scanner reports produced by scripts/security.sh (raw files live in a
  temporary directory and are deleted after parsing).
- High/critical findings fail unless listed in docs/security-allowlist.md with
  tool, finding id, severity at least as high as the finding, reason, added date
  and (optionally) expiry date. A lower-severity row never suppresses a higher
  severity finding and is reported as a gate error.
- Medium/low findings are reported only.
- Any scanner/parse error, malformed/expired allowlist entry, or skipped step
  in CI fails the gate. Skipped steps outside CI are reported explicitly.
- Never writes or prints secret values, source snippets or connection strings.

Stdlib only; all output is deterministic apart from the generated timestamp.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

TOOL_NAMES = ("gitleaks", "semgrep", "pip-audit", "npm-audit", "trivy")
SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
HIGH_LEVELS = {"high", "critical"}
ALLOWLIST_COLUMNS = ["tool", "finding id", "severity", "reason", "added", "expires"]
FINDING_ID_RE = re.compile(r"^[A-Za-z0-9_.:@/\-]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EXPIRY_WARNING_DAYS = 21
NO_FIX = "(fixed: no fix listed)"
PLACEHOLDER_REASONS = {"todo", "tbd", "n/a", "na", "none", "placeholder", "fixme"}
STEP_SEVERITY_MAP = {
    "CRITICAL": "critical",
    "HIGH": "high",
    "MEDIUM": "medium",
    "LOW": "low",
    "UNKNOWN": "medium",
    "ERROR": "high",
    "WARNING": "medium",
    "INFO": "low",
}
NPM_SEVERITY_MAP = {
    "critical": "critical",
    "high": "high",
    "moderate": "medium",
    "medium": "medium",
    "low": "low",
    "info": "low",
}


class ReportError(Exception):
    """Raised when a scanner report is missing or malformed."""


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC).replace(microsecond=0)


def _iso_utc(value: dt.datetime) -> str:
    return value.astimezone(dt.UTC).isoformat().replace("+00:00", "Z")


def _clean(value: Any, *, limit: int = 240) -> str:
    text = " ".join(str(value or "").replace("\t", " ").replace("\r", " ").split())
    text = text.replace("`", "'")
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


def _severity(value: Any, default: str = "medium") -> str:
    raw = str(value or "").strip()
    mapped = STEP_SEVERITY_MAP.get(raw.upper(), raw.lower())
    return mapped if mapped in SEVERITY_RANK else default


def _add_finding(
    findings: dict[tuple[str, str], dict[str, Any]],
    tool: str,
    finding_id: str,
    severity: str,
    detail: str,
) -> None:
    fid = _clean(finding_id, limit=200) or "unknown"
    key = (tool, fid)
    item = findings.get(key)
    if item is None:
        item = {
            "tool": tool,
            "id": fid,
            "severity": severity if severity in SEVERITY_RANK else "medium",
            "count": 0,
            "details": set(),
        }
        findings[key] = item
    else:
        if SEVERITY_RANK[severity] > SEVERITY_RANK[item["severity"]]:
            item["severity"] = severity
    item["count"] += 1
    cleaned = _clean(detail)
    if cleaned:
        item["details"].add(cleaned)


def _load_json(path: Path) -> Any:
    if not path.is_file():
        raise ReportError(f"report file missing: {path.name}")
    try:
        raw = path.read_text(encoding="utf-8").strip()
        if not raw:
            raise ReportError(f"report file is empty: {path.name}")
        return json.loads(raw)
    except ReportError:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReportError(f"report file is not valid JSON: {path.name} ({exc})") from exc


def _parse_gitleaks(raw: Path, findings: dict[tuple[str, str], dict[str, Any]]) -> dict[str, int]:
    data = _load_json(raw)
    if not isinstance(data, list):
        raise ReportError("gitleaks report must be a JSON array")
    count = high = 0
    for item in data:
        if not isinstance(item, dict):
            continue
        rule = _clean(item.get("RuleID") or item.get("RuleId") or "unknown", limit=120)
        path = _clean(item.get("File") or "<unknown>").replace("\\", "/")
        while path.startswith("./"):
            path = path[2:]
        line = item.get("StartLine") or item.get("StartLineNumber") or "?"
        # Never read or emit Secret/Match; only rule/file/line are safe metadata.
        _add_finding(findings, "gitleaks", f"{rule}@{path}", "high", f"{path}:{line}")
        count += 1
        high += 1
    return {"findings": count, "high_or_critical": high}


def _parse_semgrep(raw: Path, findings: dict[tuple[str, str], dict[str, Any]]) -> dict[str, int]:
    data = _load_json(raw)
    if not isinstance(data, dict):
        raise ReportError("semgrep report must be a JSON object")
    results = data.get("results")
    if not isinstance(results, list):
        raise ReportError("semgrep report is missing a results array")
    scan_errors = data.get("errors")
    if isinstance(scan_errors, list) and scan_errors:
        first = scan_errors[0] if isinstance(scan_errors[0], dict) else {}
        message = str(first.get("message") or first.get("type") or "scan error")
        raise ReportError(f"semgrep reported {len(scan_errors)} scan error(s): {message[:160]}")
    count = high = 0
    for item in results:
        if not isinstance(item, dict):
            continue
        check_id = _clean(item.get("check_id") or item.get("checkId") or "unknown", limit=180)
        path = _clean(item.get("path") or "<unknown>")
        start = item.get("start") if isinstance(item.get("start"), dict) else {}
        line = start.get("line") or "?"
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        severity = _severity(extra.get("severity"), default="medium")
        message = _clean(extra.get("message"), limit=180)
        detail = f"{path}:{line}" + (f" {message}" if message else "")
        _add_finding(findings, "semgrep", check_id, severity, detail)
        count += 1
        if severity in HIGH_LEVELS:
            high += 1
    return {"findings": count, "high_or_critical": high}


def _parse_pip_audit(raw: Path, findings: dict[tuple[str, str], dict[str, Any]]) -> dict[str, int]:
    data = _load_json(raw)
    if not isinstance(data, dict) or not isinstance(data.get("dependencies"), list):
        raise ReportError("pip-audit report must contain a dependencies array")
    count = high = 0
    for dep in data["dependencies"]:
        if not isinstance(dep, dict):
            continue
        name = _clean(dep.get("name") or "unknown", limit=120)
        version = _clean(dep.get("version") or "?", limit=60)
        for vuln in dep.get("vulns") or []:
            if not isinstance(vuln, dict):
                continue
            vid = _clean(vuln.get("id") or "unknown", limit=120)
            fixes = ", ".join(str(v) for v in (vuln.get("fix_versions") or [])) or "no fix listed"
            aliases = ", ".join(str(v) for v in (vuln.get("aliases") or []))
            detail = f"{name} {version} (fixed: {fixes})"
            if aliases:
                detail += f" aliases: {aliases}"
            # pip-audit does not emit severity; fail closed and gate as high.
            _add_finding(findings, "pip-audit", vid, "high", detail)
            count += 1
            high += 1
    return {"findings": count, "high_or_critical": high}


def _parse_npm_audit(raw: Path, findings: dict[tuple[str, str], dict[str, Any]]) -> dict[str, int]:
    data = _load_json(raw)
    if not isinstance(data, dict):
        raise ReportError("npm audit report must be a JSON object")
    vulns = data.get("vulnerabilities")
    metadata = data.get("metadata")
    if not isinstance(vulns, dict) or not isinstance(metadata, dict):
        raise ReportError("npm audit report is missing vulnerabilities/metadata")
    count = high = 0
    for name in sorted(vulns):
        item = vulns.get(name)
        if not isinstance(item, dict):
            continue
        raw_severity = str(item.get("severity") or "low").lower()
        severity = NPM_SEVERITY_MAP.get(raw_severity, "medium")
        via_parts: list[str] = []
        for via in item.get("via") or []:
            if isinstance(via, str):
                via_parts.append(_clean(via, limit=120))
            elif isinstance(via, dict):
                ident = via.get("name") or via.get("title") or via.get("source") or "advisory"
                title = via.get("title")
                part = _clean(ident, limit=120)
                if title and str(title) != str(ident):
                    part += f": {_clean(title, limit=120)}"
                via_parts.append(part)
        fix_available = item.get("fixAvailable")
        detail = (
            f"{_clean(name, limit=120)} range {_clean(item.get('range'), limit=60)} "
            f"fix={_clean(fix_available, limit=60)} via: {'; '.join(sorted(set(via_parts)))}"
        )
        _add_finding(findings, "npm-audit", _clean(name, limit=120), severity, detail)
        count += 1
        if severity in HIGH_LEVELS:
            high += 1
    return {"findings": count, "high_or_critical": high}


def _parse_trivy(
    raw: Path, context: str, findings: dict[tuple[str, str], dict[str, Any]]
) -> dict[str, int]:
    data = _load_json(raw)
    if not isinstance(data, dict):
        raise ReportError("trivy report must be a JSON object")
    if not any(key in data for key in ("Results", "SchemaVersion", "ArtifactName")):
        raise ReportError("trivy report is missing Results/SchemaVersion/ArtifactName")
    results = data.get("Results") or []
    if not isinstance(results, list):
        raise ReportError("trivy report Results must be a list")
    count = high = 0
    for result in results:
        if not isinstance(result, dict):
            continue
        target = _clean(result.get("Target") or "<unknown>", limit=180)
        if context.startswith("image:") and ("/" in target or target.endswith(".tar")):
            # trivy scans exported temp image tars; never expose local temp paths.
            target = context
        for vuln in result.get("Vulnerabilities") or []:
            if not isinstance(vuln, dict):
                continue
            vid = _clean(vuln.get("VulnerabilityID") or "unknown", limit=120)
            severity = _severity(vuln.get("Severity"), default="medium")
            detail = (
                f"{context} {target}: {_clean(vuln.get('PkgName'), limit=120)} "
                f"{_clean(vuln.get('InstalledVersion'), limit=80)} "
                f"(fixed: {_clean(vuln.get('FixedVersion') or 'no fix listed', limit=80)})"
            )
            _add_finding(findings, "trivy", vid, severity, detail)
            count += 1
            if severity in HIGH_LEVELS:
                high += 1
        for misconfig in result.get("Misconfigurations") or []:
            if not isinstance(misconfig, dict):
                continue
            mid = _clean(misconfig.get("ID") or misconfig.get("AVDID") or "unknown", limit=120)
            severity = _severity(misconfig.get("Severity"), default="low")
            title = _clean(misconfig.get("Title") or misconfig.get("Message"), limit=160)
            _add_finding(
                findings, "trivy", mid, severity, f"{context} {target}: {title}"
            )
            count += 1
            if severity in HIGH_LEVELS:
                high += 1
        for secret in result.get("Secrets") or []:
            if not isinstance(secret, dict):
                continue
            rule = _clean(secret.get("RuleID") or "unknown", limit=120)
            fid = f"{rule}@{target}"
            severity = _severity(secret.get("Severity"), default="high")
            line = secret.get("StartLine") or "?"
            # Never read or emit Match; only target/line/title are safe metadata.
            _add_finding(
                findings,
                "trivy",
                fid,
                severity,
                f"{context} {target}:{line} {_clean(secret.get('Title'), limit=160)}",
            )
            count += 1
            if severity in HIGH_LEVELS:
                high += 1
    return {"findings": count, "high_or_critical": high}


def _read_meta(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise ReportError(f"scanner metadata file missing: {path.name}")
    steps: list[dict[str, str]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 5:
            raise ReportError(f"scanner metadata line {number} must have 5 tab-separated fields")
        step, status, version, raw, message = (part.strip() for part in parts)
        if status not in {"ran", "skipped", "error"}:
            raise ReportError(f"scanner metadata line {number} has invalid status {status!r}")
        steps.append(
            {
                "step": step,
                "status": status,
                "version": version,
                "raw": raw,
                "message": message,
            }
        )
    return steps


def _parse_date(raw: str, field: str, line: int, errors: list[str]) -> dt.date | None:
    if not DATE_RE.match(raw):
        errors.append(f"allowlist line {line}: {field} must be YYYY-MM-DD")
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        errors.append(f"allowlist line {line}: {field} is not a valid date: {raw}")
        return None


def _parse_allowlist(
    path: Path, today: dt.date
) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    entries: list[dict[str, Any]] = []
    if not path.is_file():
        return entries, [f"allowlist file not found: {path}"]
    lines = path.read_text(encoding="utf-8").splitlines()
    heading_index: int | None = None
    for index, line in enumerate(lines):
        if line.strip().lower() == "## allowlist entries":
            heading_index = index
            break
    if heading_index is None:
        return entries, ["allowlist heading '## Allowlist entries' not found"]

    table_start: int | None = None
    for index in range(heading_index + 1, len(lines)):
        if lines[index].strip().startswith("|"):
            table_start = index
            break
        if lines[index].strip().startswith("#"):
            break
    if table_start is None:
        return entries, ["allowlist markdown table not found under '## Allowlist entries'"]
    header = [cell.strip().lower() for cell in lines[table_start].strip().strip("|").split("|")]
    if header != ALLOWLIST_COLUMNS:
        return entries, [
            "allowlist table header must be: | "
            + " | ".join(ALLOWLIST_COLUMNS)
            + " | (found: "
            + " | ".join(header)
            + ")"
        ]
    if table_start + 1 >= len(lines) or not re.match(
        r"^\s*\|?[\s:|-]+\|?\s*$", lines[table_start + 1]
    ):
        return entries, ["allowlist table is missing its markdown separator row"]

    seen: set[tuple[str, str]] = set()
    for line_number in range(table_start + 2, len(lines)):
        raw_line = lines[line_number]
        if not raw_line.strip().startswith("|"):
            break
        row = [cell.strip() for cell in raw_line.strip().strip("|").split("|")]
        if len(row) != len(ALLOWLIST_COLUMNS):
            errors.append(
                f"allowlist line {line_number + 1}: expected {len(ALLOWLIST_COLUMNS)} cells, "
                f"got {len(row)}"
            )
            continue
        tool, finding_id, severity, reason, added_raw, expires_raw = row
        tool_key = tool.lower()
        severity_key = severity.lower()
        row_errors_before = len(errors)
        if tool_key not in TOOL_NAMES:
            errors.append(
                f"allowlist line {line_number + 1}: tool must be one of {', '.join(TOOL_NAMES)}"
            )
        if not finding_id or not FINDING_ID_RE.match(finding_id):
            errors.append(
                f"allowlist line {line_number + 1}: finding id must be non-empty and contain "
                "only letters, digits and _.:@/-"
            )
        if severity_key not in HIGH_LEVELS:
            errors.append(
                f"allowlist line {line_number + 1}: severity must be high or critical"
            )
        if (
            len(reason) < 10
            or reason.lower() in PLACEHOLDER_REASONS
            or reason.lower().startswith("todo")
        ):
            errors.append(
                f"allowlist line {line_number + 1}: reason must be a real explanation "
                "(at least 10 characters, not a placeholder)"
            )
        added = _parse_date(added_raw, "added", line_number + 1, errors)
        if added is not None and added > today:
            errors.append(
                f"allowlist line {line_number + 1}: added date {added.isoformat()} is in the future"
            )
        expires: dt.date | None = None
        if expires_raw in {"", "-"}:
            expires = None
        else:
            expires = _parse_date(expires_raw, "expires", line_number + 1, errors)
            if expires is not None:
                if added is not None and expires < added:
                    errors.append(
                        f"allowlist line {line_number + 1}: expires date is before added date"
                    )
                if expires <= today:
                    errors.append(
                        f"allowlist line {line_number + 1}: entry expired on "
                        f"{expires.isoformat()}"
                    )
        key = (tool_key, finding_id)
        if key in seen:
            errors.append(
                f"allowlist line {line_number + 1}: duplicate entry for {tool_key} {finding_id}"
            )
        seen.add(key)
        if len(errors) != row_errors_before:
            continue
        entries.append(
            {
                "tool": tool_key,
                "id": finding_id,
                "severity": severity_key,
                "reason": _clean(reason, limit=400),
                "added": added.isoformat() if added else added_raw,
                "expires": expires.isoformat() if expires else None,
            }
        )
    return entries, errors


def _parse_raw_for_step(
    step: str, raw: Path, findings: dict[tuple[str, str], dict[str, Any]]
) -> dict[str, int]:
    if step == "gitleaks":
        return _parse_gitleaks(raw, findings)
    if step == "semgrep":
        return _parse_semgrep(raw, findings)
    if step == "pip-audit":
        return _parse_pip_audit(raw, findings)
    if step == "npm-audit":
        return _parse_npm_audit(raw, findings)
    if step == "trivy-fs":
        return _parse_trivy(raw, "fs", findings)
    if step == "trivy-image-app":
        return _parse_trivy(raw, "image:app", findings)
    if step == "trivy-image-backend":
        return _parse_trivy(raw, "image:backend", findings)
    if step == "trivy-image-frontend":
        return _parse_trivy(raw, "image:frontend", findings)
    return {"findings": 0, "high_or_critical": 0}


def _write_reports(
    report_dir: Path,
    summary: dict[str, Any],
    findings: list[dict[str, Any]],
) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (report_dir / "findings.json").write_text(
        json.dumps(findings, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    versions = "\n".join(
        f"{step['step']}\t{step['status']}\t{step['version']}" for step in summary["steps"]
    )
    (report_dir / "versions.txt").write_text(versions + ("\n" if versions else ""), encoding="utf-8")

    lines: list[str] = [
        "# Security scan summary",
        "",
        f"- Generated: {summary['generated_at']}",
        f"- CI mode: {'yes' if summary['ci'] else 'no'}",
        f"- Result: **{summary['result'].upper()}**",
        "",
        "## Scanner steps",
        "",
        "| Step | Status | Version | Findings | High/Critical | Message |",
        "|---|---|---|---:|---:|---|",
    ]
    for step in summary["steps"]:
        lines.append(
            f"| {step['step']} | {step['status']} | {step['version'] or '-'} | "
            f"{step['findings']} | {step['high_or_critical']} | {step['message'] or '-'} |"
        )
    lines += ["", "## Gate errors", ""]
    if summary["errors"]:
        lines += [f"- {error}" for error in summary["errors"]]
    else:
        lines.append("- None")
    lines += ["", "## Unallowlisted high/critical findings", ""]
    violations = summary["violations"]
    if violations:
        for violation in violations:
            details = "; ".join(violation.get("details") or [])
            lines.append(
                f"- `{violation['tool']}` `{violation['id']}` "
                f"({violation['severity']}): {details}"
            )
    else:
        lines.append("- None")
    lines += ["", "## Allowlisted high/critical findings", ""]
    allowlisted = [f for f in findings if f["severity"] in HIGH_LEVELS and f["allowlisted"]]
    if allowlisted:
        for finding in allowlisted:
            entry = finding.get("allowlist") or {}
            details = "; ".join(finding.get("details") or [])
            expires = entry.get("expires") or "no expiry"
            lines.append(
                f"- `{finding['tool']}` `{finding['id']}` ({finding['severity']}, "
                f"x{finding['count']}, expires {expires}): {entry.get('reason', '')} "
                f"| {details}"
            )
    else:
        lines.append("- None")
    lines += ["", "## Medium/low findings (reported, not gated)", ""]
    lower = [
        f for f in findings if f["severity"] not in HIGH_LEVELS
    ]
    if lower:
        for finding in lower:
            details = "; ".join(finding.get("details") or [])
            lines.append(
                f"- `{finding['tool']}` `{finding['id']}` "
                f"({finding['severity']}, x{finding['count']}): {details}"
            )
    else:
        lines.append("- None")
    lines += [
        "",
        "## Allowlist status",
        "",
        f"- Entries: {summary['allowlist']['entries']}",
        f"- Matched: {len(summary['allowlist']['matched'])}",
        f"- Unused: {len(summary['allowlist']['unused'])}",
        f"- Errors: {len(summary['allowlist']['errors'])}",
    ]
    if summary["allowlist"]["unused"]:
        lines.append("- Unused entries: " + ", ".join(summary["allowlist"]["unused"]))
    (report_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", required=True)
    parser.add_argument("--allowlist", required=True)
    parser.add_argument("--meta", required=True)
    parser.add_argument("--ci", action="store_true", help="treat skipped tools as failures")
    args = parser.parse_args()

    report_dir = Path(args.report_dir)
    allowlist_path = Path(args.allowlist)
    meta_path = Path(args.meta)
    now = _utc_now()
    today = now.date()
    errors: list[str] = []

    try:
        raw_steps = _read_meta(meta_path)
    except ReportError as exc:
        raw_steps = []
        errors.append(str(exc))

    is_ci = bool(args.ci)
    steps: list[dict[str, Any]] = []
    findings: dict[tuple[str, str], dict[str, Any]] = {}
    for meta_step in raw_steps:
        step = meta_step["step"]
        status = meta_step["status"]
        raw = meta_step.get("raw", "")
        version = meta_step.get("version", "")
        message = meta_step.get("message", "")
        counts = {"findings": 0, "high_or_critical": 0}
        if status == "ran":
            if step.startswith("sbom-"):
                pass
            elif raw:
                try:
                    counts = _parse_raw_for_step(step, Path(raw), findings)
                except ReportError as exc:
                    errors.append(f"{step}: {exc}")
                    message = message or str(exc)
            else:
                errors.append(f"{step}: scanner reported success without a report file")
        elif status == "error":
            errors.append(f"{step}: {message or 'scanner failed'}")
        elif status == "skipped":
            if is_ci:
                errors.append(f"{step}: skipped in CI ({message or 'missing tool'})")
            else:
                message = message or "not installed"
        steps.append(
            {
                "step": step,
                "status": status,
                "version": version,
                "findings": counts["findings"],
                "high_or_critical": counts["high_or_critical"],
                "message": message,
            }
        )

    allowlist_entries, allowlist_errors = _parse_allowlist(allowlist_path, today)
    errors.extend(allowlist_errors)
    allow_map = {(entry["tool"], entry["id"]): entry for entry in allowlist_entries}

    violations: list[dict[str, Any]] = []
    matched_entries: set[str] = set()
    for key in sorted(findings):
        finding = findings[key]
        finding["allowlisted"] = False
        finding["allowlist"] = None
        if finding["severity"] in HIGH_LEVELS:
            entry = allow_map.get(key)
            if (
                entry is not None
                and SEVERITY_RANK[entry["severity"]] < SEVERITY_RANK[finding["severity"]]
            ):
                errors.append(
                    f"allowlist entry {entry['tool']}:{entry['id']} severity "
                    f"{entry['severity']} cannot allow {finding['severity']} finding"
                )
                entry = None
            if entry is not None and any(
                "(fixed: " in detail and NO_FIX not in detail for detail in finding["details"]
            ):
                errors.append(
                    f"allowlist entry {entry['tool']}:{entry['id']}: a fixed version exists; "
                    "install it instead of keeping the exception"
                )
                entry = None
            if entry is not None:
                finding["allowlisted"] = True
                finding["allowlist"] = {
                    "reason": entry["reason"],
                    "added": entry["added"],
                    "expires": entry["expires"],
                }
                matched_entries.add(f"{entry['tool']}:{entry['id']}")
            else:
                violations.append(
                    {
                        "tool": finding["tool"],
                        "id": finding["id"],
                        "severity": finding["severity"],
                        "count": finding["count"],
                        "details": sorted(finding["details"]),
                    }
                )
    unused_entries = sorted(
        f"{entry['tool']}:{entry['id']}"
        for entry in allowlist_entries
        if f"{entry['tool']}:{entry['id']}" not in matched_entries
    )

    finding_list: list[dict[str, Any]] = sorted(
        (
            {
                "tool": item["tool"],
                "id": item["id"],
                "severity": item["severity"],
                "count": item["count"],
                "details": sorted(item["details"]),
                "allowlisted": bool(item.get("allowlisted")),
                "allowlist": item.get("allowlist"),
            }
            for item in findings.values()
        ),
        key=lambda item: (
            -SEVERITY_RANK[item["severity"]],
            item["tool"],
            item["id"],
        ),
    )
    expiring = sorted(
        f"{entry['tool']}:{entry['id']} ({entry['expires']})"
        for entry in allowlist_entries
        if entry["expires"]
        and dt.date.fromisoformat(entry["expires"]) <= today + dt.timedelta(EXPIRY_WARNING_DAYS)
    )
    result = "pass" if not errors and not violations else "fail"
    summary = {
        "schema_version": 1,
        "generated_at": _iso_utc(now),
        "ci": is_ci,
        "result": result,
        "steps": steps,
        "allowlist": {
            "entries": len(allowlist_entries),
            "matched": sorted(matched_entries),
            "unused": unused_entries,
            "expiring": expiring,
            "errors": allowlist_errors,
        },
        "violations": violations,
        "errors": errors,
    }
    _write_reports(report_dir, summary, finding_list)

    print(f"security: result {result.upper()}")
    for step in steps:
        print(
            f"security: {step['step']}: {step['status']}"
            + (f" ({step['version']})" if step["version"] else "")
            + f", {step['findings']} finding(s), {step['high_or_critical']} high/critical"
            + (f" - {step['message']}" if step["message"] else "")
        )
    if errors:
        print(f"security: {len(errors)} gate error(s):")
        for error in errors:
            print(f"  - {error}")
    if violations:
        print(f"security: {len(violations)} unallowlisted high/critical finding(s):")
        shown = violations[:25]
        for violation in shown:
            details = "; ".join(violation.get("details") or [])
            print(
                f"  - {violation['tool']} {violation['id']} "
                f"({violation['severity']}): {details}"
            )
        if len(violations) > len(shown):
            print(f"  - ... and {len(violations) - len(shown)} more (see summary.json)")
    print(
        "security: allowlist entries="
        f"{len(allowlist_entries)} matched={len(matched_entries)} "
        f"unused={len(unused_entries)} errors={len(allowlist_errors)}"
    )
    if expiring:
        prefix = "::warning title=Security exceptions expire soon::" if is_ci else "security: WARNING: "
        print(f"{prefix}{len(expiring)} within {EXPIRY_WARNING_DAYS} days: {', '.join(expiring)}")
    print(f"security: reports written to {report_dir}")
    return 0 if result == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

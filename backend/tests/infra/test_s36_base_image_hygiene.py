"""S36 base-image hygiene and justified allowlist policy (static/offline)."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _allowlist_rows() -> list[list[str]]:
    lines = (ROOT / "docs" / "security-allowlist.md").read_text().splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip() == "## Allowlist entries")
    rows: list[list[str]] = []
    for line in lines[start + 1 :]:
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.split("|")]
        if cells and cells[0] == "":
            cells = cells[1:]
        if cells and cells[-1] == "":
            cells = cells[:-1]
        if not cells or cells[0].lower() in {"tool", "---"} or set(cells[0]) <= {"-"}:
            continue
        rows.append(cells)
    return rows


def test_s36_dockerfiles_base_images_oci_labels_match_allowlist_policy() -> None:
    # Phase 6B (ADR 0048): one root multi-stage Dockerfile replaces the two
    # per-context Dockerfiles (Node static build stage -> Python runtime).
    assert not (ROOT / "backend" / "Dockerfile").exists()
    assert not (ROOT / "frontend" / "Dockerfile").exists()
    dockerfile = (ROOT / "Dockerfile").read_text()
    runtime = dockerfile.split(" AS runtime", 1)[1]
    # Debian 13 (trixie) tags verified available and digest-pinned; apt-get
    # upgrade kept (measured Trivy evidence recorded in docs/SECURITY.md/ADR).
    assert "python:3.14.11-slim-trixie@sha256:" in dockerfile
    assert "node:26.15.1-trixie-slim@sha256:" in dockerfile
    assert "apt-get upgrade -y" in dockerfile
    # Debian upgrades run in the shared base stage inherited by runtime.
    assert "apt-get upgrade -y --no-install-recommends" in dockerfile
    # Phase 4A S43: matching PostgreSQL 18 client tools in the runtime image.
    assert "postgresql-client-18" in runtime
    # The apt signing key is pinned, without flags the classic builder rejects.
    assert "0144068502a1eddd2a0280ede10ef607d1ec592ce819940991203941564e8e76" in runtime
    assert "sha256sum -c" in runtime
    assert "ADD --" not in runtime
    assert 'org.opencontainers.image.title="renovation-manager-app"' in dockerfile
    assert "org.opencontainers.image.version" in dockerfile
    assert "org.opencontainers.image.revision" in dockerfile
    assert "org.opencontainers.image.licenses" in dockerfile
    assert "ARG APP_VERSION" in dockerfile
    assert "USER app" in dockerfile
    # Runtime never installs/copies Node or npm (build stage only) and fails
    # the build if node/npm were present; pip tooling is removed.
    assert "node_modules" not in dockerfile
    assert "npm ci" not in runtime
    assert "npm install" not in runtime
    assert "COPY --from=frontend-build /frontend/.dist /app/frontend-dist" in runtime
    assert "command -v node" in runtime and "command -v npm" in runtime
    assert "FROM node:" in dockerfile
    assert "rm -rf /usr/local/lib/python3.14/site-packages/pip" in runtime
    # No suspicious privileged runtime or root CMD.
    assert "USER root" not in dockerfile
    assert "privileged" not in dockerfile
    assert "/var/run/docker.sock" not in dockerfile


def test_s36_allowlist_rows_scoped_and_not_weakened_when_trivy_unavailable() -> None:
    rows = _allowlist_rows()
    assert rows, "allowlist rows must be parseable"
    for cells in rows:
        assert len(cells) == 6, cells
        tool, finding_id, severity, reason, added, expires = cells
        assert tool in {"gitleaks", "semgrep", "pip-audit", "npm-audit", "trivy"}, tool
        assert severity in {"high", "critical"}, cells
        assert len(reason) >= 10 and reason.lower() not in {"todo", "tbd", "n/a"}, cells
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", added), cells
        assert expires == "-" or re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires), cells
        assert "*" not in finding_id, cells
        if tool == "gitleaks":
            assert "@" in finding_id, finding_id
        if tool == "trivy":
            assert finding_id.startswith("CVE-") or "@" in finding_id, finding_id
    # The security gate remains fail-closed in CI when scanners are missing.
    security_sh = (ROOT / "scripts" / "security.sh").read_text()
    assert 'if [ "$IS_CI" = "1" ]; then' in security_sh
    assert "required scanner not installed in CI" in security_sh
    assert "--ci" in security_sh
    # No apt-upgrade removal without measured evidence: both Dockerfiles keep it
    # and the docs/ADR record the trixie verification/Trivy evidence marker.
    security_doc = (ROOT / "docs" / "SECURITY.md").read_text()
    adr_path = (
        ROOT / "docs" / "decisions" / "0044-consolidation-phase3-release-bootstrap-local-mode.md"
    )
    adr = adr_path.read_text()
    for text in (security_doc, adr):
        lower = text.lower()
        assert "trixie" in lower or "debian 13" in lower
        assert "trivy" in lower


def test_s36_no_apt_upgrade_removal_without_measured_evidence_marker() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "apt-get upgrade -y --no-install-recommends" in dockerfile
    assert "rm -rf /var/lib/apt/lists/*" in dockerfile
    # Base image tags are pinned by tag+digest and OCI labels carry the version.
    assert re.search(r"FROM python:3\.14\.11-slim-trixie@sha256:[0-9a-f]{64}", dockerfile)
    assert re.search(r"FROM node:26\.15\.1-trixie-slim@sha256:[0-9a-f]{64}", dockerfile)

"""S22 (Phase 0 scope): compose.yaml renders with no published ports etc.

Uses `docker compose config` when available; otherwise parses YAML and
asserts the same invariants, noting docker was unavailable.
"""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]


def _load(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text())


def test_s22_compose_no_published_ports_and_hardened() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    assert set(services) == {"db", "redis", "backend", "worker", "beat", "frontend", "clamav"}
    # Phase 4 (S22/S23): clamav is profile-gated, private, hardened, no ports.
    clamav = services["clamav"]
    assert clamav.get("profiles") == ["scan"]
    assert "ports" not in clamav
    assert clamav.get("cap_drop") == ["ALL"]
    assert "no-new-privileges:true" in clamav.get("security_opt", [])
    assert clamav.get("networks") == ["private"]
    assert clamav.get("healthcheck"), "clamav needs a healthcheck"
    for name, svc in services.items():
        assert "ports" not in svc, f"{name} publishes ports"
        assert svc.get("privileged") is not True
        assert svc.get("network_mode") != "host"
        blob = str(svc)
        assert "/var/run/docker.sock" not in blob
    for name in ("frontend", "backend", "worker", "beat"):
        svc = services[name]
        assert svc.get("cap_drop") == ["ALL"], name
        assert svc.get("read_only") is True, name
        assert "no-new-privileges:true" in svc.get("security_opt", []), name
        assert svc.get("user"), name


def test_s22_compose_config_when_docker_available() -> None:
    if shutil.which("docker") is None:
        pytest.skip(
            "docker unavailable locally; YAML assertions above still ran (written-not-executed)"
        )
    result = subprocess.run(
        ["docker", "compose", "-f", str(ROOT / "compose.yaml"), "config", "--format", "json"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr

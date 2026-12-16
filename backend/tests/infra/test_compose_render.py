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
    assert set(services) == {
        "db",
        "redis",
        "backend",
        "worker",
        "worker-imports",
        "beat",
        "frontend",
        "clamav",
    }
    networks = compose["networks"]
    assert networks["private"].get("internal") is True
    assert not (networks.get("egress") or {}).get("internal", False)
    # Phase 14 (ADR 0027): URL import worker is profile-gated on the imports
    # queue, joins egress + private, has no media volume and no ports.
    worker_imports = services["worker-imports"]
    assert worker_imports.get("profiles") == ["imports"]
    assert worker_imports.get("command", [])[:5] == [
        "celery",
        "-A",
        "config",
        "worker",
        "-Q",
    ]
    assert "imports" in worker_imports.get("command", [])
    assert worker_imports.get("networks") == ["private", "egress"]
    assert "media:/data/media" not in str(worker_imports.get("volumes", []))
    assert worker_imports.get("cap_drop") == ["ALL"]
    assert worker_imports.get("read_only") is True
    assert "no-new-privileges:true" in worker_imports.get("security_opt", [])
    assert worker_imports.get("user") == "10001:10001"
    # Default worker is pinned to the default queue (never consumes imports).
    assert services["worker"].get("command", [])[-3:] == ["-Q", "celery", "--loglevel=INFO"]
    assert services["worker"].get("networks") == ["private"]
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


def test_s22_compose_url_import_env_defaults_and_dev_override() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    # Base anchor env is inherited by backend, worker and worker-imports:
    # feature off by default with explicit limits. Values are the same
    # `${VAR:-default}` interpolation pattern as the other env vars.
    for name in ("backend", "worker", "worker-imports"):
        env = services[name]["environment"]
        assert env.get("FEATURE_URL_IMPORT") == "${FEATURE_URL_IMPORT:-false}", name
        assert env.get("URL_IMPORT_MAX_BYTES") == "${URL_IMPORT_MAX_BYTES:-2097152}", name
        assert env.get("URL_IMPORT_TIMEOUT_SECONDS") == "${URL_IMPORT_TIMEOUT_SECONDS:-10}", name
    worker_imports = services["worker-imports"]
    assert worker_imports.get("profiles") == ["imports"]
    assert worker_imports.get("networks") == ["private", "egress"]
    assert "imports" in worker_imports.get("command", [])
    assert "ports" not in worker_imports
    assert "media:/data/media" not in str(worker_imports.get("volumes", []))
    assert worker_imports.get("cap_drop") == ["ALL"]
    assert worker_imports.get("read_only") is True
    assert "no-new-privileges:true" in worker_imports.get("security_opt", [])
    assert worker_imports.get("user") == "10001:10001"
    # Dev override exists for worker-imports, follows dev conventions (source
    # mount, eicar stub, writable rootfs) and still never mounts media.
    dev = _load("compose.dev.yaml")
    dev_worker_imports = dev["services"]["worker-imports"]
    dev_env = dev_worker_imports["environment"]
    assert dev_env["APP_ENV"] == "development"
    assert dev_env["DJANGO_SETTINGS_MODULE"] == "config.settings.development"
    assert dev_env["SCAN_BACKEND"] == "eicar_stub"
    assert dev_worker_imports.get("read_only") is False
    assert "./backend:/app" in dev_worker_imports.get("volumes", [])
    assert "/app/.venv" in dev_worker_imports.get("volumes", [])
    assert "media:/data/media" not in str(dev_worker_imports.get("volumes", []))
    # Env examples document the same settings for operators.
    for example in (".env.example", "deploy/examples/env.production.example"):
        text = (ROOT / example).read_text()
        assert "FEATURE_URL_IMPORT=false" in text, example
        assert "URL_IMPORT_MAX_BYTES=2097152" in text, example
        assert "URL_IMPORT_TIMEOUT_SECONDS=10" in text, example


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

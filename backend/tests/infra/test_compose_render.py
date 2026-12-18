"""S22 (Phase 15 final): compose.yaml renders with every §12.1 hardening rule.

Asserts the full invariant set on raw YAML (no Docker required) and, when the
Docker CLI is available, on the rendered `docker compose config --format json`
output for the base stack, overrides and operator examples. Worker/beat
healthchecks and official-image user deviations follow ADR 0033; the
production startup gate runs in the image ENTRYPOINT (ADR 0029).
"""

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]

EXPECTED_SERVICES = {
    "db",
    "redis",
    "backend",
    "worker",
    "worker-imports",
    "beat",
    "frontend",
}
APP_SERVICES = ("frontend", "backend", "worker", "beat", "worker-imports")
EXPECTED_PROFILES = {"worker-imports": ["imports"]}
EXPECTED_DEPENDENCIES = {
    "db": set(),
    "redis": set(),
    "backend": {"db", "redis"},
    "worker": {"db", "redis"},
    "worker-imports": {"db", "redis"},
    "beat": {"db", "redis"},
    "frontend": {"backend"},
}
EXPECTED_NETWORKS = {
    "db": {"private"},
    "redis": {"private"},
    "backend": {"private"},
    "worker": {"private"},
    "beat": {"private"},
    "frontend": {"private"},
    "worker-imports": {"private", "egress"},
}
# Deterministic, fictional placeholders for `docker compose config`. Written to
# a temporary env file so local `.env` values cannot change assertions, and so
# interpolated defaults (APP_ENV, SCAN_BACKEND, URL import limits) are really
# resolved by Compose.
_COMPOSE_ENV = {
    "POSTGRES_PASSWORD": "placeholder-password",
    "DJANGO_SECRET_KEY": "placeholder-secret-not-real",
    "PUBLIC_APP_URL": "https://example.invalid",
    "PROXY_ROUTER_NAME": "rm-router-placeholder",
    "PROXY_HOST": "app.example.invalid",
    "PROXY_ENTRYPOINT": "websecure",
    "PROXY_CERT_RESOLVER": "placeholder-resolver",
    "PROXY_NETWORK": "proxy-placeholder",
    "MEDIA_HOST_PATH": "/srv/renovation-media-placeholder",
}


def _load(name: str) -> dict:
    return yaml.safe_load((ROOT / name).read_text())


@contextmanager
def _compose_env_file() -> Iterator[Path]:
    # Keep the temp env file inside the workspace: CI's Docker sees normal
    # /tmp, but local host-spawn shims may not see the sandbox's private /tmp.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".s22-env-") as tmp:
        path = Path(tmp) / "compose.env"
        path.write_text(
            "".join(f"{key}={value}\n" for key, value in _COMPOSE_ENV.items()),
            encoding="utf-8",
        )
        yield path


def _render_compose(*files: str) -> dict:
    if shutil.which("docker") is None:
        pytest.skip("docker CLI unavailable locally; raw YAML S22 assertions still ran")
    with _compose_env_file() as env_file:
        command = [
            "docker",
            "compose",
            "--env-file",
            str(env_file),
            "--profile",
            "*",
        ]
        for name in files:
            command.extend(["-f", str(ROOT / name)])
        command.extend(["config", "--format", "json"])
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=ROOT,
        )
    assert result.returncode == 0, result.stderr
    rendered: dict = json.loads(result.stdout)
    return rendered


def _unescape_dollars(text: str) -> str:
    return text.replace("$$", "$")


def _tmpfs_paths(value: object) -> set[str]:
    assert isinstance(value, list) and value, "tmpfs must be a non-empty list"
    return {str(item).split(":", 1)[0] for item in value}


def _network_names(service: dict) -> set[str]:
    raw = service.get("networks")
    if isinstance(raw, dict):
        return set(raw)
    if isinstance(raw, list):
        return set(raw)
    return set()


def _volume_targets(service: dict) -> list[str]:
    targets: list[str] = []
    for entry in service.get("volumes") or []:
        if isinstance(entry, str):
            parts = entry.split(":")
            if len(parts) >= 2:
                targets.append(parts[1])
        elif isinstance(entry, dict) and entry.get("target"):
            targets.append(str(entry["target"]))
    return targets


def _memory_bytes(value: object) -> int:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    assert isinstance(value, str) and value.strip(), f"invalid memory limit {value!r}"
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([kmgt]?)b?", value.strip().lower())
    assert match, f"unsupported memory limit {value!r}"
    multiplier = {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3, "t": 1024**4}[match.group(2)]
    number = match.group(1)
    if "." in number:
        return int(float(number) * multiplier)
    return int(number) * multiplier


def _cpus(value: object) -> float:
    assert value not in (None, ""), "cpus limit missing"
    parsed = float(str(value))
    assert parsed > 0, f"invalid cpus limit {value!r}"
    return parsed


def _is_non_root_user(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    uid = value.split(":", 1)[0].strip()
    if not uid or uid == "root":
        return False
    try:
        return int(uid) > 0
    except ValueError:
        return True


def _assert_no_dangerous_container_settings(services: dict) -> None:
    for name, service in services.items():
        assert service.get("privileged") is not True, f"{name} is privileged"
        assert service.get("network_mode") != "host", f"{name} uses host networking"
        assert "docker.sock" not in str(service), f"{name} references Docker socket"


def _assert_full_s22_posture(services: dict) -> None:
    assert set(services) == EXPECTED_SERVICES
    _assert_no_dangerous_container_settings(services)
    for name, service in services.items():
        assert not service.get("ports"), f"{name} publishes ports"
        assert service.get("cap_drop") == ["ALL"], name
        assert "no-new-privileges:true" in (service.get("security_opt") or []), name
        assert service.get("read_only") is True, name
        assert "/tmp" in _tmpfs_paths(service.get("tmpfs")), name
        pids = service.get("pids_limit")
        assert isinstance(pids, int) and not isinstance(pids, bool) and pids > 0, name
        assert _memory_bytes(service.get("mem_limit")) > 0, name
        assert _cpus(service.get("cpus")) > 0, name
        assert service.get("restart") == "unless-stopped", name

        healthcheck = service.get("healthcheck")
        assert isinstance(healthcheck, dict), f"{name} needs a healthcheck"
        test = healthcheck.get("test")
        assert isinstance(test, list) and test, f"{name} healthcheck test missing"
        assert all(isinstance(part, str) for part in test), name
        for field in ("interval", "timeout", "start_period"):
            assert isinstance(healthcheck.get(field), str) and healthcheck[field], (
                f"{name} healthcheck {field} missing"
            )
        retries = healthcheck.get("retries")
        assert isinstance(retries, int) and not isinstance(retries, bool) and retries > 0, name
        command = _unescape_dollars(" ".join(test))
        if name == "backend":
            assert "api/v1/health/live" in command
        elif name == "frontend":
            assert "/healthz" in command
        elif name == "db":
            assert "pg_isready" in command
        elif name == "redis":
            assert "redis-cli" in command
        elif name in ("worker", "worker-imports"):
            assert "celery -A config inspect ping" in command
            assert "celery@$(hostname)" in command
            assert "--timeout 5" in command
        elif name == "beat":
            assert "test -f /tmp/celerybeat-schedule" in command

        depends_on = service.get("depends_on") or {}
        assert set(depends_on) == EXPECTED_DEPENDENCIES[name], name
        for dependency, config in depends_on.items():
            assert isinstance(config, dict), (name, dependency)
            assert config.get("condition") == "service_healthy", (name, dependency)

        assert (service.get("profiles") or []) == EXPECTED_PROFILES.get(name, []), name
        assert _network_names(service) == EXPECTED_NETWORKS[name], name

    for name in APP_SERVICES:
        assert _is_non_root_user(services[name].get("user")), name
    # Official images: postgres/redis support non-root entrypoints.
    for name in ("db", "redis"):
        assert _is_non_root_user(services[name].get("user")), name

    targets = {name: set(_volume_targets(service)) for name, service in services.items()}
    assert "/data/media" in targets["backend"]
    assert "/data/media" in targets["worker"]
    assert "/data/media" not in targets["worker-imports"]
    assert "/var/lib/postgresql/data" in targets["db"]
    assert "/data" in targets["redis"]

    worker_command = services["worker"].get("command")
    assert isinstance(worker_command, list)
    assert worker_command[worker_command.index("-Q") + 1] == "celery"
    assert "imports" not in worker_command
    imports_command = services["worker-imports"].get("command")
    assert isinstance(imports_command, list)
    assert imports_command[imports_command.index("-Q") + 1] == "imports"
    beat_command = services["beat"].get("command")
    assert isinstance(beat_command, list)
    assert "--schedule=/tmp/celerybeat-schedule" in beat_command

    # S23 (ADR 0029): production backend processes use the image ENTRYPOINT
    # (backend/entrypoint.sh) rather than a Compose entrypoint override.
    for name in ("backend", "worker", "beat", "worker-imports"):
        assert services[name].get("entrypoint") is None, name


def test_s22_compose_no_published_ports_and_hardened() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    assert set(services) == EXPECTED_SERVICES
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
    # ADR 0042: no bundled ClamAV service/profile/volume is shipped.
    assert "clamav" not in services
    assert "scan" not in str(compose.get("profiles") or "")
    backend_env = services["backend"]["environment"]
    assert backend_env.get("SCAN_BACKEND") == "${SCAN_BACKEND:-none}"
    assert backend_env.get("CLAMAV_HOST") == "${CLAMAV_HOST:-}"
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
    # Full §12.1/S22 posture plus ADR 0033 worker/beat/imports healthchecks,
    # resource limits, depends_on conditions and official-image posture.
    _assert_full_s22_posture(services)
    source = (ROOT / "compose.yaml").read_text()
    assert "No bundled ClamAV service" in source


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
        assert env.get("APP_SERVICE_ROLE") == name, name
    assert services["beat"]["environment"].get("APP_SERVICE_ROLE") == "beat"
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
        # ADR 0043/S27 trusted-proxy and single-port exposure policy.
        assert "APP_BIND=127.0.0.1" in text, example
        assert "APP_PORT=8080" in text, example
        assert "ALLOW_DIRECT_EXPOSURE=false" in text, example
        assert "TRUSTED_PROXY_CIDRS=" in text, example
        assert "TRUSTED_PROXY_COUNT" not in text, example


def test_s27_compose_loopback_default_and_exposure_env_wiring() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    for name in ("backend", "worker", "worker-imports", "beat"):
        env = services[name]["environment"]
        assert env["APP_BIND"] == "${APP_BIND:-127.0.0.1}", name
        assert env["APP_PORT"] == "${APP_PORT:-8080}", name
        assert env["ALLOW_DIRECT_EXPOSURE"] == "${ALLOW_DIRECT_EXPOSURE:-false}", name
        assert env["TRUSTED_PROXY_CIDRS"] == "${TRUSTED_PROXY_CIDRS:-}", name
    frontend_env = services["frontend"]["environment"]
    assert frontend_env["APP_BIND"] == "${APP_BIND:-127.0.0.1}"
    assert frontend_env["APP_PORT"] == "${APP_PORT:-8080}"
    assert frontend_env["ALLOW_DIRECT_EXPOSURE"] == "${ALLOW_DIRECT_EXPOSURE:-false}"
    # Phase 2 stays unpublished; Phase 3A adds exactly one loopback-default port.
    for name, service in services.items():
        assert not service.get("ports"), f"{name} publishes a port before Phase 3A"


def test_s22_compose_overrides_examples_and_dockerignore() -> None:
    base = _load("compose.yaml")
    assert set(base["networks"]) == {"private", "egress"}
    assert base["networks"]["private"].get("internal") is True
    for network in base["networks"].values():
        assert network.get("external") is not True
    for name, service in base["services"].items():
        assert not service.get("ports"), f"{name} publishes ports in base"
        for volume in service.get("volumes", []):
            assert isinstance(volume, str), f"{name} has non-named base volume"
            assert not volume.startswith(("/", ".")), f"{name} has host path in base"

    dev = _load("compose.dev.yaml")
    _assert_no_dangerous_container_settings(dev["services"])
    assert dev["networks"]["private"]["internal"] is False
    dev_ports = {
        name: service["ports"] for name, service in dev["services"].items() if service.get("ports")
    }
    assert set(dev_ports) == {"db", "redis", "backend", "frontend", "mailpit"}
    for name, ports in dev_ports.items():
        for port in ports:
            assert isinstance(port, str) and port.startswith("127.0.0.1:"), (
                f"{name} dev port is not loopback-only: {port}"
            )

    test_override = _load("compose.test.yaml")
    _assert_no_dangerous_container_settings(test_override["services"])
    assert set(test_override["services"]) == {
        "backend",
        "worker",
        "worker-imports",
        "beat",
        "frontend",
    }
    for name in ("backend", "worker", "worker-imports", "beat"):
        env = test_override["services"][name]["environment"]
        assert env["APP_ENV"] == "test", f"{name} must not use production settings in test stack"
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    for name, service in test_override["services"].items():
        assert not service.get("ports"), f"{name} publishes ports in test override"

    e2e = _load("compose.e2e.yaml")
    _assert_no_dangerous_container_settings(e2e["services"])
    assert set(e2e["services"]) == {"frontend"}
    assert e2e["services"]["frontend"].get("ports") == ["127.0.0.1:3000:3000"]
    assert e2e["networks"]["private"]["internal"] is False

    traefik = _load("deploy/examples/compose.traefik.example.yaml")
    _assert_no_dangerous_container_settings(traefik["services"])
    assert set(traefik["services"]) == {"frontend"}
    assert "ports" not in traefik["services"]["frontend"]
    proxy = traefik["networks"]["proxy"]
    assert proxy.get("external") is True
    assert "${PROXY_NETWORK" in proxy["name"]
    assert set(traefik["services"]["frontend"]["networks"]) == {"private", "proxy"}
    labels = "\n".join(traefik["services"]["frontend"]["labels"])
    for variable in (
        "PROXY_ROUTER_NAME",
        "PROXY_HOST",
        "PROXY_ENTRYPOINT",
        "PROXY_CERT_RESOLVER",
    ):
        assert "${" + variable in labels
    assert "loadbalancer.server.port=3000" in labels
    for name, service in base["services"].items():
        if name != "frontend":
            assert "proxy" not in (service.get("networks") or []), name

    media = _load("deploy/examples/compose.media-bind.example.yaml")
    _assert_no_dangerous_container_settings(media["services"])
    assert set(media["services"]) == {"backend", "worker"}
    for name in ("backend", "worker"):
        service = media["services"][name]
        assert "ports" not in service
        volumes = service["volumes"]
        assert len(volumes) == 1 and isinstance(volumes[0], dict)
        volume = volumes[0]
        assert volume["type"] == "bind"
        assert volume["source"] == "${MEDIA_HOST_PATH:?set MEDIA_HOST_PATH}"
        assert volume["target"] == "/data/media"
        assert volume["bind"] == {"create_host_path": False}

    # Secret-like values in compose/example service env must interpolate from
    # the environment; no literals are baked into the Compose files.
    for relative in (
        "compose.yaml",
        "compose.dev.yaml",
        "compose.test.yaml",
        "compose.e2e.yaml",
        "deploy/examples/compose.traefik.example.yaml",
        "deploy/examples/compose.media-bind.example.yaml",
    ):
        data = _load(relative)
        for name, service in (data.get("services") or {}).items():
            env = service.get("environment") or {}
            for key, value in env.items():
                if key == "DJANGO_SECRET_KEY" or key.endswith("_PASSWORD"):
                    assert isinstance(value, str) and "${" in value, (
                        f"{relative}:{name}:{key} must interpolate from env"
                    )

    # Build-context hygiene: a .dockerignore exists for each Docker context.
    for context in (ROOT, ROOT / "backend", ROOT / "frontend"):
        ignore = context / ".dockerignore"
        assert ignore.is_file(), ignore
        assert ignore.read_text().strip(), ignore
    backend_ignore = {
        line.strip()
        for line in (ROOT / "backend" / ".dockerignore").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for pattern in (".env", ".env.*", "tests", "**/tests", "docs", "**/docs"):
        assert pattern in backend_ignore, pattern


def test_s22_compose_config_when_docker_available() -> None:
    base = _render_compose("compose.yaml")
    services = base["services"]
    _assert_full_s22_posture(services)
    assert set(base["networks"]) == {"private", "egress"}
    assert base["networks"]["private"].get("internal") is True
    for network in base["networks"].values():
        assert network.get("external") is not True
    for name, service in services.items():
        for volume in service.get("volumes") or []:
            assert volume.get("type") != "bind", f"{name} has bind mount in base"
    # Rendered env defaults prove `.env`-independent production shaping and
    # per-service S23 role wiring.
    for name in ("backend", "worker", "worker-imports", "beat"):
        env = services[name]["environment"]
        assert env["APP_ENV"] == "production", name
        assert env["APP_SERVICE_ROLE"] == name, name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.production", name
        assert env["DJANGO_ALLOWED_HOSTS"] == "backend", name
        assert env["MEDIA_ROOT"] == "/data/media", name
        assert env["SCAN_BACKEND"] == "none", name
        assert env["CLAMAV_HOST"] == "", name
        assert env["FEATURE_URL_IMPORT"] == "false", name
        assert env["URL_IMPORT_MAX_BYTES"] == "2097152", name
        assert env["URL_IMPORT_TIMEOUT_SECONDS"] == "10", name
        assert env["BACKEND_INTERNAL_URL"] == "http://backend:8000", name
        assert env["APP_BIND"] == "127.0.0.1", name
        assert env["APP_PORT"] == "8080", name
        assert env["ALLOW_DIRECT_EXPOSURE"] == "false", name
        assert env["TRUSTED_PROXY_CIDRS"] == "", name
    assert "clamav" not in services
    frontend_env = services["frontend"]["environment"]
    assert frontend_env["PUBLIC_APP_URL"] == "https://example.invalid"
    assert frontend_env["UPLOAD_MAX_BYTES"] == "26214400"
    assert frontend_env["APP_BIND"] == "127.0.0.1"
    assert frontend_env["APP_PORT"] == "8080"
    assert frontend_env["ALLOW_DIRECT_EXPOSURE"] == "false"
    assert services["db"]["environment"]["POSTGRES_USER"] == "app"
    assert services["db"]["environment"]["POSTGRES_DB"] == "app"


def test_s22_compose_overrides_render_when_docker_available() -> None:
    dev = _render_compose("compose.yaml", "compose.dev.yaml")
    _assert_no_dangerous_container_settings(dev["services"])
    assert dev["networks"]["private"].get("internal", False) is False
    dev_ports = {
        name: service.get("ports") or []
        for name, service in dev["services"].items()
        if service.get("ports")
    }
    assert set(dev_ports) == {"db", "redis", "backend", "frontend", "mailpit"}
    for name, ports in dev_ports.items():
        for port in ports:
            assert port.get("host_ip") == "127.0.0.1", f"{name} dev port not loopback: {port}"

    test_only = _render_compose("compose.yaml", "compose.test.yaml")
    _assert_no_dangerous_container_settings(test_only["services"])
    assert test_only["networks"]["private"].get("internal") is True
    for name, service in test_only["services"].items():
        assert not service.get("ports"), f"{name} publishes ports in test stack"
    for name in ("backend", "worker", "worker-imports", "beat"):
        env = test_only["services"][name]["environment"]
        assert env["APP_ENV"] == "test", name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name

    e2e = _render_compose("compose.yaml", "compose.test.yaml", "compose.e2e.yaml")
    _assert_no_dangerous_container_settings(e2e["services"])
    for name, service in e2e["services"].items():
        ports = service.get("ports") or []
        if name == "frontend":
            assert len(ports) == 1, ports
            port = ports[0]
            assert port.get("host_ip") == "127.0.0.1", port
            assert str(port.get("published")) == "3000", port
            assert int(port.get("target", 0)) == 3000, port
        else:
            assert not ports, f"{name} unexpectedly publishes ports in e2e stack"
    frontend_env = e2e["services"]["frontend"]["environment"]
    assert frontend_env["PUBLIC_APP_URL"] == "http://localhost:3000"
    assert frontend_env["BACKEND_INTERNAL_URL"] == "http://backend:8000"
    assert frontend_env["NODE_ENV"] == "production"
    for name in ("backend", "worker", "worker-imports", "beat"):
        env = e2e["services"][name]["environment"]
        assert env["APP_ENV"] == "test", name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    for name in APP_SERVICES:
        service = e2e["services"][name]
        assert service.get("cap_drop") == ["ALL"], name
        assert service.get("read_only") is True, name
        assert "no-new-privileges:true" in (service.get("security_opt") or []), name

    traefik = _render_compose("compose.yaml", "deploy/examples/compose.traefik.example.yaml")
    _assert_no_dangerous_container_settings(traefik["services"])
    for name, service in traefik["services"].items():
        assert not service.get("ports"), f"{name} publishes ports via traefik example"
    proxy = traefik["networks"]["proxy"]
    assert proxy.get("external") is True
    assert proxy.get("name") == "proxy-placeholder"
    assert "proxy" in traefik["services"]["frontend"]["networks"]
    for name, service in traefik["services"].items():
        if name != "frontend":
            assert "proxy" not in (service.get("networks") or {}), name
    labels = traefik["services"]["frontend"].get("labels") or {}
    assert labels.get("traefik.enable") == "true"
    assert labels.get("traefik.http.routers.rm-router-placeholder.rule") == (
        "Host(`app.example.invalid`)"
    )
    assert (
        labels.get("traefik.http.services.rm-router-placeholder.loadbalancer.server.port") == "3000"
    )

    media = _render_compose("compose.yaml", "deploy/examples/compose.media-bind.example.yaml")
    _assert_no_dangerous_container_settings(media["services"])
    for name, service in media["services"].items():
        assert not service.get("ports"), f"{name} publishes ports via media example"
    for name in ("backend", "worker"):
        volumes = media["services"][name].get("volumes") or []
        assert len(volumes) == 1, name
        volume = volumes[0]
        assert volume.get("type") == "bind", name
        assert volume.get("source") == "/srv/renovation-media-placeholder", name
        assert volume.get("target") == "/data/media", name
        # Compose versions differ in their rendered JSON: some emit
        # {"create_host_path": false}, others elide the false field and emit {}.
        # The raw YAML assertion above pins create_host_path: false in the
        # example itself; rendered output must never enable host-path creation.
        bind = volume.get("bind") or {}
        assert set(bind) <= {"create_host_path"}, (name, bind)
        assert bind.get("create_host_path", False) is False, name
    for name in ("db", "redis", "frontend", "beat", "worker-imports"):
        for volume in media["services"][name].get("volumes") or []:
            assert volume.get("type") != "bind", f"{name} unexpectedly has bind mount"


def test_s22_ci_integration_clamav_pin_and_required_gate() -> None:
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    # Optional ClamAV is a clearly separated CI job (ADR 0042), not the
    # default integration job.
    assert "clamav" not in (ci["jobs"]["integration"].get("services") or {})
    assert ci["jobs"]["integration"]["env"]["SCAN_BACKEND"] == "eicar_stub"
    clamav_job = ci["jobs"]["clamav-integration"]
    clamav = clamav_job["services"]["clamav"]
    assert clamav["image"] == "clamav/clamav:1.4.7"
    assert clamav["env"]["CLAMAV_NO_FRESHCLAMD"] == "true"
    assert "clamdcheck.sh" in clamav["options"]
    assert "clamdscan --ping" not in clamav["options"]
    assert clamav_job["env"]["REQUIRE_CLAMAV"] == "1"
    assert clamav_job["env"]["SCAN_BACKEND"] == "clamav"
    assert clamav_job["env"]["CLAMAV_HOST"] == "127.0.0.1"

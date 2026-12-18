"""S22 (Phase 3A) Compose posture: exactly one published web port, release
compose is image-only, local-disk bind mounts with create_host_path: false,
pinned trusted-proxy hop CIDRs, role rename worker-imports -> importer.

Runs on raw YAML (custom loader accepting Compose `!reset`/`!override` tags,
Compose >= 2.24 documented in docs/DEPLOYMENT.md) and, when Docker is
available, on rendered `docker compose config --format json` output.
"""

import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]

EXPECTED_SERVICES = {
    "db",
    "redis",
    "backend",
    "worker",
    "importer",
    "beat",
    "frontend",
}
APP_SERVICES = ("frontend", "backend", "worker", "beat", "importer")
EXPECTED_PROFILES = {"importer": ["imports"]}
EXPECTED_DEPENDENCIES = {
    "db": set(),
    "redis": set(),
    "backend": {"db", "redis"},
    "worker": {"db", "redis", "backend"},
    "importer": {"db", "redis", "backend"},
    "beat": {"db", "redis", "backend"},
    "frontend": {"backend"},
}
EXPECTED_NETWORKS = {
    "db": {"private"},
    "redis": {"private"},
    "backend": {"private"},
    "worker": {"private"},
    "beat": {"private"},
    "frontend": {"private"},
    "importer": {"private", "egress"},
}
EXPECTED_IMAGES = {
    "db": (
        "postgres:17.4-alpine@sha256:"
        "7062a2109c4b51f3c792c7ea01e83ed12ef9a980886e3b3d380a7d2e5f6ce3f5"
    ),
    "redis": (
        "redis:7.4.2-alpine@sha256:02419de7eddf55aa5bcf49efb74e88fa8d931b4d77c07eff8a6b2144472b6952"
    ),
}
# Deterministic, fictional placeholders for `docker compose config`.
_COMPOSE_ENV = {
    "POSTGRES_PASSWORD": "placeholder-password",
    "PUBLIC_APP_URL": "https://example.invalid",
    "PROXY_ROUTER_NAME": "rm-router-placeholder",
    "PROXY_HOST": "app.example.invalid",
    "PROXY_ENTRYPOINT": "websecure",
    "PROXY_CERT_RESOLVER": "placeholder-resolver",
    "PROXY_NETWORK": "proxy-placeholder",
    "MEDIA_HOST_PATH": "/srv/renovation-media-placeholder",
}


class _ComposeLoader(yaml.SafeLoader):
    """SafeLoader accepting Compose `!reset` and `!override` tags."""


def _construct_reset(loader: yaml.SafeLoader, node: yaml.Node) -> Any:
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return []


def _construct_override(loader: yaml.SafeLoader, node: yaml.Node) -> Any:
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    return {}


_ComposeLoader.add_constructor("!reset", _construct_reset)
_ComposeLoader.add_constructor("!override", _construct_override)


def _load(name: str) -> dict[str, Any]:
    data = yaml.load((ROOT / name).read_text(), Loader=_ComposeLoader)
    assert isinstance(data, dict)
    return data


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


def _render_compose(*files: str) -> dict[str, Any]:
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
    rendered: dict[str, Any] = json.loads(result.stdout)
    return rendered


def _unescape_dollars(text: str) -> str:
    return text.replace("$$", "$")


def _tmpfs_paths(value: object) -> set[str]:
    assert isinstance(value, list) and value, "tmpfs must be a non-empty list"
    return {str(item).split(":", 1)[0] for item in value}


def _network_names(service: dict[str, Any]) -> set[str]:
    raw = service.get("networks")
    if isinstance(raw, dict):
        return set(raw)
    if isinstance(raw, list):
        return set(raw)
    return set()


def _volume_targets(service: dict[str, Any]) -> list[str]:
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


def _assert_no_dangerous_container_settings(services: dict[str, Any]) -> None:
    for name, service in services.items():
        assert service.get("privileged") is not True, f"{name} is privileged"
        assert service.get("network_mode") != "host", f"{name} uses host networking"
        assert "docker.sock" not in str(service), f"{name} references Docker socket"


def _assert_single_web_port(services: dict[str, Any]) -> None:
    published: dict[str, list[Any]] = {
        name: list(service.get("ports") or [])
        for name, service in services.items()
        if service.get("ports")
    }
    assert set(published) == {"frontend"}, f"unexpected published ports: {set(published)}"
    assert len(published["frontend"]) == 1, published["frontend"]
    port = published["frontend"][0]
    if isinstance(port, str):
        # Raw YAML form: loopback default and the single approved port only.
        assert port == "${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000", port
    else:
        assert port.get("host_ip") == "127.0.0.1", port
        assert int(port.get("target", 0)) == 3000, port


def _assert_full_s22_posture(services: dict[str, Any]) -> None:
    assert set(services) == EXPECTED_SERVICES
    _assert_no_dangerous_container_settings(services)
    _assert_single_web_port(services)
    for name, service in services.items():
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
            assert "api/v1/health/ready" in command
        elif name == "frontend":
            assert "/healthz" in command
        elif name == "db":
            assert "pg_isready" in command
        elif name == "redis":
            assert "redis-cli" in command
        elif name in ("worker", "importer"):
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
    for name in ("db", "redis"):
        assert _is_non_root_user(services[name].get("user")), name

    targets = {name: set(_volume_targets(service)) for name, service in services.items()}
    assert "/data" in targets["backend"]
    assert "/data" in targets["worker"]
    assert "/data" in targets["beat"]
    assert "/data" not in targets["importer"]
    assert "/var/lib/postgresql/data" in targets["db"]
    assert "/data" in targets["redis"]

    worker_command = services["worker"].get("command")
    assert isinstance(worker_command, list)
    assert worker_command[worker_command.index("-Q") + 1] == "celery"
    assert "imports" not in worker_command
    imports_command = services["importer"].get("command")
    assert isinstance(imports_command, list)
    assert imports_command[imports_command.index("-Q") + 1] == "imports"
    beat_command = services["beat"].get("command")
    assert isinstance(beat_command, list)
    assert "--schedule=/tmp/celerybeat-schedule" in beat_command

    # S23 (ADR 0029): production processes use the image ENTRYPOINT rather than
    # a Compose entrypoint override.
    for name in ("backend", "worker", "beat", "importer"):
        assert services[name].get("entrypoint") is None, name


def test_s22_compose_no_published_ports_and_hardened() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    assert set(services) == EXPECTED_SERVICES
    networks = compose["networks"]
    assert networks["private"].get("internal") is True
    assert not (networks.get("egress") or {}).get("internal", False)
    # Phase 14 (ADR 0027) + Phase 3A rename: importer is profile-gated on the
    # imports queue, joins egress + private, has no /data volume and no ports.
    importer = services["importer"]
    assert importer.get("profiles") == ["imports"]
    assert importer.get("command", [])[:5] == ["celery", "-A", "config", "worker", "-Q"]
    assert "imports" in importer.get("command", [])
    assert importer.get("networks") == ["private", "egress"]
    assert "/data" not in str(importer.get("volumes", []))
    assert importer.get("cap_drop") == ["ALL"]
    assert importer.get("read_only") is True
    assert "no-new-privileges:true" in importer.get("security_opt", [])
    assert importer.get("user") == "10001:10001"
    assert services["worker"].get("command", [])[-3:] == ["-Q", "celery", "--loglevel=INFO"]
    assert services["worker"].get("networks") == ["private"]
    # ADR 0042: no bundled ClamAV service/profile/volume is shipped.
    assert "clamav" not in services
    assert "scan" not in str(compose.get("profiles") or "")
    backend_env = services["backend"]["environment"]
    assert backend_env.get("SCAN_BACKEND") == "${SCAN_BACKEND:-none}"
    assert backend_env.get("CLAMAV_HOST") == "${CLAMAV_HOST:-}"
    # S22 amendment (ADR 0041 decision 3): exactly ONE published port on the
    # web/app entry point (`frontend` at Phase 3), loopback default; db, redis,
    # backend, worker, beat and importer publish nothing.
    assert services["frontend"]["ports"] == ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000"]
    for name, svc in services.items():
        if name != "frontend":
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
    _assert_full_s22_posture(services)
    source = (ROOT / "compose.yaml").read_text()
    assert "No bundled ClamAV" in source
    assert "compose.build.yaml" in source


def test_s22_compose_url_import_env_defaults_and_dev_override() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    for name in ("backend", "worker", "importer"):
        env = services[name]["environment"]
        assert env.get("FEATURE_URL_IMPORT") == "${FEATURE_URL_IMPORT:-false}", name
        assert env.get("URL_IMPORT_MAX_BYTES") == "${URL_IMPORT_MAX_BYTES:-2097152}", name
        assert env.get("URL_IMPORT_TIMEOUT_SECONDS") == "${URL_IMPORT_TIMEOUT_SECONDS:-10}", name
        assert env.get("APP_SERVICE_ROLE") == name, name
    assert services["beat"]["environment"].get("APP_SERVICE_ROLE") == "beat"
    importer = services["importer"]
    assert importer.get("profiles") == ["imports"]
    assert importer.get("networks") == ["private", "egress"]
    assert "imports" in importer.get("command", [])
    assert "ports" not in importer
    assert "/data" not in str(importer.get("volumes", []))
    assert importer.get("cap_drop") == ["ALL"]
    assert importer.get("read_only") is True
    assert "no-new-privileges:true" in importer.get("security_opt", [])
    assert importer.get("user") == "10001:10001"
    # Dev override exists for importer, follows dev conventions (source mount,
    # eicar stub, writable rootfs) and still never mounts /data.
    dev = _load("compose.dev.yaml")
    dev_importer = dev["services"]["importer"]
    dev_env = dev_importer["environment"]
    assert dev_env["APP_ENV"] == "development"
    assert dev_env["DJANGO_SETTINGS_MODULE"] == "config.settings.development"
    assert dev_env["SCAN_BACKEND"] == "eicar_stub"
    assert dev_importer.get("read_only") is False
    assert any(
        volume == "./backend:/app"
        or (
            isinstance(volume, dict)
            and volume.get("type") == "bind"
            and volume.get("source") == "./backend"
            and volume.get("target") == "/app"
            and (volume.get("bind") or {}).get("create_host_path") is False
        )
        for volume in dev_importer.get("volumes", [])
    )
    assert "/app/.venv" in dev_importer.get("volumes", [])
    assert "/data" not in str(dev_importer.get("volumes", []))
    assert "worker-imports" not in (ROOT / "compose.yaml").read_text()
    # Env examples document the minimal release + bootstrap variables with no
    # literal secrets.
    for example in (".env.example", "deploy/examples/env.production.example"):
        text = (ROOT / example).read_text()
        assert "FEATURE_URL_IMPORT=false" in text, example
        assert "APP_BIND=127.0.0.1" in text, example
        assert "APP_PORT=8080" in text, example
        assert "ALLOW_DIRECT_EXPOSURE=false" in text, example
        assert "TRUSTED_PROXY_CIDRS=" in text or "BACKEND_TRUSTED_PROXY_CIDRS=" in text, example
        assert "TRUSTED_PROXY_COUNT" not in text, example
        assert "BOOTSTRAP_ADMIN_PASSWORD_FILE=" in text, example
        assert "BOOTSTRAP_ADMIN_CREDENTIALS_FILE=" in text, example
        assert "ALLOW_INSECURE_HTTP=false" in text, example
        assert "TRUSTED_ORIGINS=" in text, example
    dev_example = (ROOT / ".env.dev.example").read_text()
    assert "DATABASE_URL=postgres://" in dev_example
    assert "SCAN_BACKEND=eicar_stub" in dev_example


def test_s27_compose_loopback_default_and_pinned_proxy_hops() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    # Backend trusts only the pinned private subnet containing frontend; never
    # a wildcard CIDR.
    backend_env = services["backend"]["environment"]
    assert backend_env["APP_BIND"] == "${APP_BIND:-127.0.0.1}"
    assert backend_env["APP_PORT"] == "${APP_PORT:-8080}"
    assert backend_env["ALLOW_DIRECT_EXPOSURE"] == "${ALLOW_DIRECT_EXPOSURE:-false}"
    backend_cidrs = backend_env["TRUSTED_PROXY_CIDRS"]
    assert "BACKEND_TRUSTED_PROXY_CIDRS" in backend_cidrs
    assert "0.0.0.0/0" not in backend_cidrs and "::/0" not in backend_cidrs
    frontend_env = services["frontend"]["environment"]
    assert frontend_env["APP_BIND"] == "${APP_BIND:-127.0.0.1}"
    assert frontend_env["APP_PORT"] == "${APP_PORT:-8080}"
    assert frontend_env["ALLOW_DIRECT_EXPOSURE"] == "${ALLOW_DIRECT_EXPOSURE:-false}"
    assert frontend_env["TRUSTED_PROXY_CIDRS"] == "${FRONTEND_TRUSTED_PROXY_CIDRS:-}"
    # Pinned network subnets (no implicit random subnet).
    private_cfg = compose["networks"]["private"]["ipam"]["config"][0]
    assert private_cfg["subnet"] == "${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}"
    egress_cfg = compose["networks"]["egress"]["ipam"]["config"][0]
    assert egress_cfg["subnet"] == "${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}"
    # Traefik overlay clears the published port and pins its own trusted hop.
    traefik = _load("compose.traefik.yaml")
    assert traefik["services"]["frontend"]["ports"] == []
    assert (
        "TRAEFIK_TRUSTED_PROXY_CIDRS"
        in traefik["services"]["frontend"]["environment"]["TRUSTED_PROXY_CIDRS"]
    )
    labels = "\n".join(traefik["services"]["frontend"]["labels"])
    assert "security.headers" in labels
    assert "maxRequestBodyBytes" in (ROOT / "compose.traefik.yaml").read_text()
    # No wildcard trusted CIDRs anywhere in compose/example files.
    for relative in ("compose.yaml", "compose.traefik.yaml", ".env.example"):
        text = (ROOT / relative).read_text()
        assert "0.0.0.0/0" not in text or "never" in text.lower(), relative
    assert "ALLOW_DIRECT_EXPOSURE=false" in (ROOT / ".env.example").read_text()


def test_s27_env_examples_allow_compose_healthcheck_and_proxy_hosts() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    backend_health = " ".join(str(part) for part in services["backend"]["healthcheck"]["test"])
    assert "http://localhost:8000/api/v1/health/ready" in backend_health
    assert services["frontend"]["environment"]["BACKEND_INTERNAL_URL"] == "http://backend:8000"
    assert services["backend"]["environment"]["BACKEND_INTERNAL_URL"] == "http://backend:8000"

    def _allowed_hosts(path: str) -> set[str]:
        for line in (ROOT / path).read_text().splitlines():
            if line.startswith("DJANGO_ALLOWED_HOSTS="):
                value = line.split("=", 1)[1]
                assert value, path
                return {host.strip() for host in value.split(",") if host.strip()}
        raise AssertionError(f"DJANGO_ALLOWED_HOSTS missing from {path}")

    for example in (".env.example", "deploy/examples/env.production.example"):
        hosts = _allowed_hosts(example)
        assert "localhost" in hosts, example
        assert "backend" in hosts, example
        assert "*" not in hosts, example


def test_s22_compose_overrides_examples_and_dockerignore() -> None:
    base = _load("compose.yaml")
    assert set(base["networks"]) == {"private", "egress"}
    assert base["networks"]["private"].get("internal") is True
    assert base["networks"]["egress"].get("internal") is not True
    for network in base["networks"].values():
        assert network.get("external") is not True
    # Release base is image-only with pinned third-party digests and local-disk
    # long-syntax bind mounts using create_host_path: false (ADR 0044).
    assert "build" not in base["services"]["backend"]
    assert "build" not in base["services"]["frontend"]
    for name, image in EXPECTED_IMAGES.items():
        assert base["services"][name]["image"] == image, name
    for name in ("backend", "worker", "importer", "beat", "frontend"):
        assert ":${APP_VERSION:-v1.0.0-rc2}" in base["services"][name]["image"], name
    backend_volume = base["services"]["backend"]["volumes"][0]
    assert backend_volume["type"] == "bind"
    assert backend_volume["source"] == "${DATA_LOCATION:-./data}"
    assert backend_volume["target"] == "/data"
    assert backend_volume["bind"] == {"create_host_path": False}
    db_volume = base["services"]["db"]["volumes"][0]
    assert db_volume["type"] == "bind"
    assert db_volume["source"] == "${DB_DATA_LOCATION:-./postgres}"
    assert db_volume["target"] == "/var/lib/postgresql/data"
    assert db_volume["bind"] == {"create_host_path": False}
    assert base["services"]["beat"]["volumes"][0].get("read_only") is True
    # .gitignore excludes local data/secret and postgres paths (Phase 3A).
    gitignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "/data/" in gitignore
    assert "/postgres/" in gitignore
    # compose.build.yaml holds the build contexts.
    build = _load("compose.build.yaml")
    for name in ("backend", "worker", "importer", "beat"):
        assert build["services"][name]["build"] == {"context": "./backend"}
    assert build["services"]["frontend"]["build"] == {"context": "./frontend"}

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
        "db",
        "backend",
        "worker",
        "importer",
        "beat",
        "frontend",
    }
    for name in ("backend", "worker", "beat", "importer"):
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
    assert traefik["services"]["frontend"].get("ports") == []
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
        assert volume["target"] == "/data"
        assert volume["bind"] == {"create_host_path": False}

    for relative in (
        "compose.yaml",
        "compose.dev.yaml",
        "compose.test.yaml",
        "compose.e2e.yaml",
        "compose.traefik.yaml",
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
    # Rendered bind mounts: local disk, create_host_path false (Compose may
    # elide the false field; never true).
    for name, target in (("backend", "/data"), ("db", "/var/lib/postgresql/data")):
        volume = next(v for v in services[name]["volumes"] if v.get("target") == target)
        assert volume.get("type") == "bind", name
        bind = volume.get("bind") or {}
        assert set(bind) <= {"create_host_path"}, (name, bind)
        assert bind.get("create_host_path", False) is False, name
    for name in ("backend", "worker", "importer", "beat"):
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
        assert env["ALLOW_INSECURE_HTTP"] == "false", name
    backend_env = services["backend"]["environment"]
    assert backend_env["TRUSTED_PROXY_CIDRS"] == "172.30.0.0/24"
    assert backend_env["RUN_BOOTSTRAP"] == "true"
    for name in ("worker", "beat", "importer"):
        assert services[name]["environment"]["RUN_BOOTSTRAP"] == "false", name
    assert "clamav" not in services
    frontend_env = services["frontend"]["environment"]
    assert frontend_env["PUBLIC_APP_URL"] == "https://example.invalid"
    assert frontend_env["UPLOAD_MAX_BYTES"] == "26214400"
    assert frontend_env["APP_BIND"] == "127.0.0.1"
    assert frontend_env["APP_PORT"] == "8080"
    assert frontend_env["ALLOW_DIRECT_EXPOSURE"] == "false"
    assert frontend_env["TRUSTED_PROXY_CIDRS"] == ""
    assert services["db"]["environment"]["POSTGRES_USER"] == "app"
    assert services["db"]["environment"]["POSTGRES_DB"] == "app"


def test_s22_compose_overrides_render_when_docker_available() -> None:
    dev = _render_compose("compose.yaml", "compose.build.yaml", "compose.dev.yaml")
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
    # Only localhost:3000 remains on frontend (base 8080 replaced by !override).
    assert len(dev_ports["frontend"]) == 1
    assert str(dev_ports["frontend"][0]["published"]) == "3000"

    test_only = _render_compose("compose.yaml", "compose.test.yaml")
    _assert_no_dangerous_container_settings(test_only["services"])
    assert test_only["networks"]["private"].get("internal") is True
    published = {
        name: service.get("ports") or [] for name, service in test_only["services"].items()
    }
    for name, ports in published.items():
        if name == "frontend":
            assert len(ports) == 1, ports
            assert ports[0].get("host_ip") == "127.0.0.1"
        else:
            assert not ports, f"{name} publishes ports in test stack"
    for name in ("backend", "worker", "beat", "importer"):
        env = test_only["services"][name]["environment"]
        assert env["APP_ENV"] == "test", name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    # Test override replaces host binds with named volumes.
    for name in ("backend", "worker", "beat"):
        volume = test_only["services"][name]["volumes"][0]
        assert volume.get("type") == "volume", name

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
    for name in ("backend", "worker", "beat", "importer"):
        env = e2e["services"][name]["environment"]
        assert env["APP_ENV"] == "test", name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    for name in APP_SERVICES:
        service = e2e["services"][name]
        assert service.get("cap_drop") == ["ALL"], name
        assert service.get("read_only") is True, name
        assert "no-new-privileges:true" in (service.get("security_opt") or []), name

    traefik = _render_compose("compose.yaml", "compose.traefik.yaml")
    _assert_no_dangerous_container_settings(traefik["services"])
    for name, service in traefik["services"].items():
        if name == "frontend":
            assert not service.get("ports"), "traefik overlay must clear the published port"
        else:
            assert not service.get("ports"), f"{name} publishes ports via traefik overlay"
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
    _assert_single_web_port(media["services"])
    for name in ("backend", "worker"):
        volumes = media["services"][name].get("volumes") or []
        assert len(volumes) == 1, name
        volume = volumes[0]
        assert volume.get("type") == "bind", name
        assert volume.get("source") == "/srv/renovation-media-placeholder", name
        assert volume.get("target") == "/data", name
        bind = volume.get("bind") or {}
        assert set(bind) <= {"create_host_path"}, (name, bind)
        assert bind.get("create_host_path", False) is False, name
    for name in ("redis", "frontend", "importer"):
        for volume in media["services"][name].get("volumes") or []:
            assert volume.get("type") != "bind", f"{name} unexpectedly has bind mount"
    # Base local-disk binds stay in place for db (/var/lib/postgresql/data) and
    # beat (/data read-only) with create_host_path: false (Phase 3A).
    for name, target in (("db", "/var/lib/postgresql/data"), ("beat", "/data")):
        binds = [
            volume
            for volume in media["services"][name].get("volumes") or []
            if volume.get("type") == "bind"
        ]
        assert len(binds) == 1, name
        assert binds[0].get("target") == target, name
        assert (binds[0].get("bind") or {}).get("create_host_path") is False, name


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
    # Phase 3B prod-boot job exists and calls make targets only.
    prod_boot = ci["jobs"]["prod-boot"]
    steps = prod_boot["steps"]
    assert any(step.get("run") == "make prod-boot" for step in steps)
    assert all(step.get("run", "").startswith("make ") or "uses" in step for step in steps)

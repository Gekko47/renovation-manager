"""S22 (Phase 3A/5/6/7) Compose posture: exactly one published web port,
release compose is image-only, local-disk bind mounts with create_host_path:
false, pinned trusted-proxy hop CIDRs, and the GO/GO topology (`db`, combined
`app` web+worker `runner`, optional `importer`; no Redis/Celery/beat/frontend;
ADR 0046, ADR 0048, ADR 0050).

Runs on raw YAML (custom loader accepting Compose `!reset`/`!override` tags,
Compose >= 2.24 documented in docs/DEPLOYMENT.md) and, when Docker is
available, on rendered `docker compose config --format json` output.
"""

import json
import re
import shutil
import subprocess
import sys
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
    "app",
    "importer",
}
APP_SERVICES = ("app", "importer")
EXPECTED_PROFILES = {"importer": ["imports"]}
EXPECTED_DEPENDENCIES = {
    "db": set(),
    "app": {"db"},
    "importer": {"db", "app"},
}
EXPECTED_NETWORKS = {
    "db": {"private"},
    "app": {"private", "edge"},
    "importer": {"private", "egress"},
}
EXPECTED_IMAGES = {
    "db": (
        "postgres:17.4-alpine@sha256:"
        "7062a2109c4b51f3c792c7ea01e83ed12ef9a980886e3b3d380a7d2e5f6ce3f5"
    ),
}
# Service -> (default volume, mount point).
STORAGE = {
    "app": ("app-data", "/data"),
    "db": ("db-data", "/var/lib/postgresql/data"),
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
    assert isinstance(node, yaml.MappingNode)
    return loader.construct_mapping(node, deep=True)


_ComposeLoader.add_constructor("!reset", _construct_reset)
_ComposeLoader.add_constructor("!override", _construct_override)


def _load(name: str) -> dict[str, Any]:
    data = yaml.load((ROOT / name).read_text(), Loader=_ComposeLoader)
    assert isinstance(data, dict)
    return data


@contextmanager
def _compose_env_file(extra: dict[str, str] | None = None) -> Iterator[Path]:
    # Keep the temp env file inside the workspace: CI's Docker sees normal
    # /tmp, but local host-spawn shims may not see the sandbox's private /tmp.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".s22-env-") as tmp:
        path = Path(tmp) / "compose.env"
        path.write_text(
            "".join(f"{key}={value}\n" for key, value in (_COMPOSE_ENV | (extra or {})).items()),
            encoding="utf-8",
        )
        yield path


def _render_compose(*files: str, extra_env: dict[str, str] | None = None) -> dict[str, Any]:
    if shutil.which("docker") is None:
        pytest.skip("docker CLI unavailable locally; raw YAML S22 assertions still ran")
    with _compose_env_file(extra_env) as env_file:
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
            # Drop "${NAME:-default}" first: it has a colon of its own.
            parts = re.sub(r"\$\{[^}]*\}", "", entry).split(":")
            if len(parts) >= 2:
                targets.append(parts[1])
        elif isinstance(entry, dict) and entry.get("target"):
            targets.append(str(entry["target"]))
    return targets


def _assert_rendered_bind(volume: dict[str, Any], label: str) -> None:
    """Assert a rendered bind mount pins ``create_host_path: false``.

    Docker Compose serialises explicit ``create_host_path: false`` as
    ``"bind": {}`` on some versions/CI runners and as
    ``{"create_host_path": false}`` on others; both are accepted. ``true`` and
    unexpected bind keys are still rejected.
    """
    assert volume.get("type") == "bind", label
    bind = volume.get("bind") or {}
    assert isinstance(bind, dict), (label, bind)
    assert set(bind) <= {"create_host_path"}, (label, bind)
    assert bind.get("create_host_path", False) is False, (label, bind)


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
    assert set(published) == {"app"}, f"unexpected published ports: {set(published)}"
    assert len(published["app"]) == 1, published["app"]
    port = published["app"][0]
    if isinstance(port, str):
        # Raw YAML form: loopback default and the single approved port only.
        assert port == "${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000", port
    else:
        assert port.get("host_ip") == "127.0.0.1", port
        assert int(port.get("target", 0)) == 8000, port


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
        if name != "db":
            # Phase 7 (ADR 0050, S39): Docker init + non-root fail-together runner.
            assert service.get("init") is True, name
            # Compose renders 60s as "1m0s"; raw YAML keeps "60s".
            assert service.get("stop_grace_period") in {"60s", "1m0s"}, name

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
        if name == "app":
            # Combined web readiness + default queue worker heartbeat (ADR 0050).
            assert "api/v1/health/ready" in command
            assert "worker_heartbeat" in command
            assert "--queue default" in command
        elif name == "db":
            assert "pg_isready" in command
        elif name == "importer":
            assert "worker_heartbeat" in command
            assert "--queue imports" in command

        depends_on = service.get("depends_on") or {}
        assert set(depends_on) == EXPECTED_DEPENDENCIES[name], name
        for dependency, config in depends_on.items():
            assert isinstance(config, dict), (name, dependency)
            assert config.get("condition") == "service_healthy", (name, dependency)

        assert (service.get("profiles") or []) == EXPECTED_PROFILES.get(name, []), name
        assert _network_names(service) == EXPECTED_NETWORKS[name], name

    for name in APP_SERVICES:
        assert _is_non_root_user(services[name].get("user")), name
    assert _is_non_root_user(services["db"].get("user"))

    targets = {name: set(_volume_targets(service)) for name, service in services.items()}
    assert "/data" in targets["app"]
    assert "/data" not in targets["importer"]
    assert "/var/lib/postgresql/data" in targets["db"]

    # app uses the image default CMD (python runner.py: web + default worker).
    assert services["app"].get("command") is None
    imports_command = services["importer"].get("command")
    assert isinstance(imports_command, list)
    assert imports_command[0:3] == ["python", "manage.py", "worker"]
    assert imports_command[imports_command.index("--queue") + 1] == "imports"
    assert "celery" not in " ".join(imports_command).lower()

    # S23 (ADR 0029): production processes use the image ENTRYPOINT rather than
    # a Compose entrypoint override.
    for name in APP_SERVICES:
        assert services[name].get("entrypoint") is None, name


def test_s22_compose_no_published_ports_and_hardened() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    assert set(services) == EXPECTED_SERVICES
    networks = compose["networks"]
    assert networks["private"].get("internal") is True
    assert not (networks.get("egress") or {}).get("internal", False)
    # ADR 0063: a published port needs a non-internal network; no masquerading.
    edge = networks["edge"]
    assert edge.get("internal") is not True
    assert edge["driver_opts"] == {"com.docker.network.bridge.enable_ip_masquerade": "false"}
    assert services["app"]["networks"] == ["private", "edge"]
    assert services["db"]["networks"] == ["private"]
    assert services["app"]["dns"] == ["127.0.0.1"]
    # Phase 14 (ADR 0027) + Phase 3A rename + Phase 5 (ADR 0046): importer is
    # profile-gated on the imports queue, joins egress + private, has no /data
    # volume and no ports.
    importer = services["importer"]
    assert importer.get("profiles") == ["imports"]
    assert importer.get("command", [])[:3] == ["python", "manage.py", "worker"]
    assert "imports" in importer.get("command", [])
    assert importer.get("networks") == ["private", "egress"]
    assert "/data" not in str(importer.get("volumes", []))
    assert importer.get("cap_drop") == ["ALL"]
    assert importer.get("read_only") is True
    assert "no-new-privileges:true" in importer.get("security_opt", [])
    assert importer.get("user") == "10001:10001"
    # Phase 7 GO/GO (ADR 0050): no separate worker service; app runs the
    # fail-together web + default worker runner (image CMD).
    assert "worker" not in services
    assert "frontend" not in services
    assert services["app"].get("command") is None
    # ADR 0042: no bundled ClamAV service/profile/volume is shipped.
    assert "clamav" not in services
    assert "scan" not in str(compose.get("profiles") or "")
    app_env = services["app"]["environment"]
    assert app_env.get("SCAN_BACKEND") == "${SCAN_BACKEND:-none}"
    assert app_env.get("CLAMAV_HOST") == "${CLAMAV_HOST:-}"
    # S40: app never receives the importer secret; importer never receives the
    # main app signing key from the shared anchor.
    assert "IMPORTER_SECRET_KEY" not in app_env
    assert "IMPORTER_SECRET_KEY_FILE" not in app_env
    importer_env = services["importer"]["environment"]
    assert importer_env.get("DJANGO_SECRET_KEY", "") == ""
    assert importer_env.get("DJANGO_SECRET_KEY_FILE", "") == ""
    assert importer_env.get("IMPORTER_SECRET_KEY") == "${IMPORTER_SECRET_KEY:-}"
    assert importer_env.get("IMPORTER_SECRET_KEY_FILE") == "${IMPORTER_SECRET_KEY_FILE:-}"
    # S22 amendment (ADR 0041 decision 3, Phase 6B ADR 0048): exactly ONE
    # published port on the app entry point, loopback default; db and importer
    # publish nothing.
    assert services["app"]["ports"] == ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000"]
    for name, svc in services.items():
        if name != "app":
            assert "ports" not in svc, f"{name} publishes ports"
        assert svc.get("privileged") is not True
        assert svc.get("network_mode") != "host"
        blob = str(svc)
        assert "/var/run/docker.sock" not in blob
    for name in APP_SERVICES:
        svc = services[name]
        assert svc.get("cap_drop") == ["ALL"], name
        assert svc.get("read_only") is True, name
        assert "no-new-privileges:true" in svc.get("security_opt", []), name
        assert svc.get("user"), name
        assert svc.get("init") is True, name
    _assert_full_s22_posture(services)
    source = (ROOT / "compose.yaml").read_text()
    assert "No bundled ClamAV" in source
    assert "compose.build.yaml" in source


# Optional settings the README example leaves out because the app's own default
# is the same. A new variable in compose.yaml must be added here or to the README.
README_OMITTED_ENV = {
    "APP_PORT",
    "APP_VERSION",
    "BACKUP_DIR",
    "BACKUP_EXTRA_PATH",
    "BACKUP_INCLUDE_MEDIA",
    "BACKUP_INCLUDE_SECRET_KEY",
    "BACKUP_KEEP_DAILY",
    "BACKUP_KEEP_MONTHLY",
    "BACKUP_KEEP_WEEKLY",
    "BACKUP_MIN_FREE_GB",
    "BACKUP_RETENTION_ENABLED",
    "BACKUP_SCHEDULE",
    "BOOTSTRAP_ADMIN_CREDENTIALS_FILE",
    "BOOTSTRAP_ADMIN_DISPLAY_NAME",
    "BOOTSTRAP_ADMIN_EMAIL",
    "BOOTSTRAP_ADMIN_PASSWORD_FILE",
    "BOOTSTRAP_PREMIGRATE_BACKUP",
    "CLAMAV_HOST",
    "CLAMAV_PORT",
    "CSRF_TRUSTED_ORIGINS",
    "DJANGO_ALLOWED_HOSTS",
    "DJANGO_SECRET_KEY",
    "DJANGO_SECRET_KEY_FILE",
    "ENABLE_HSTS",
    "FEATURE_URL_IMPORT",
    "FRONTEND_DIST_DIR",
    "GUNICORN_THREADS",
    "GUNICORN_WORKERS",
    "IMPORT_JOB_RETENTION_DAYS",
    "SCAN_BACKEND",
    "TRUSTED_ORIGINS",
    "UPLOAD_DECODE_CONCURRENCY",
    "URL_IMPORT_MAX_BYTES",
    "URL_IMPORT_TIMEOUT_SECONDS",
}


# Fixed values the image already contains, checked against compose.yaml by
# test_s22_image_defaults_match_the_release_app_service.
IMAGE_DEFAULT_ENV = {
    "APP_ENV",
    "APP_SERVICE_ROLE",
    "DATA_DIR",
    "DB_STATEMENT_TIMEOUT_MS",
    "DJANGO_SETTINGS_MODULE",
    "MEDIA_ROOT",
    "RUN_BOOTSTRAP",
}


def test_s22_readme_compose_example_matches_release_file() -> None:
    """The README example is compose.yaml minus what the image or app defaults to."""
    blocks = re.findall(r"^```yaml\n(.*?)^```$", (ROOT / "README.md").read_text(), re.M | re.S)
    assert len(blocks) == 2
    example = yaml.load(blocks[0], Loader=_ComposeLoader)
    override = yaml.load(blocks[1], Loader=_ComposeLoader)
    release = _load("compose.yaml")

    # A project name here would hide existing volumes after switching files.
    assert set(example) == {"services", "volumes", "networks"}
    assert set(example["services"]) == {"app", "db"}
    assert example["services"]["db"] == release["services"]["db"]
    app, release_app = example["services"]["app"], release["services"]["app"]
    env, release_env = app.pop("environment"), release_app.pop("environment")
    # The image sets these two itself; its test compares them with compose.yaml.
    assert not {"healthcheck", "user"} & set(app)
    del release_app["healthcheck"], release_app["user"]
    assert app == release_app
    assert env == {key: release_env.get(key) for key in env}
    assert set(release_env) - set(env) == README_OMITTED_ENV | IMAGE_DEFAULT_ENV
    assert example["volumes"] == release["volumes"]
    release["networks"].pop("egress")
    assert example["networks"] == release["networks"]

    # The override example only sets app variables the settings really read.
    assert set(override) == {"services"} and set(override["services"]) == {"app"}
    assert set(override["services"]["app"]) == {"environment"}
    settings = (ROOT / "backend/config/settings/base.py").read_text()
    for key in override["services"]["app"]["environment"]:
        assert f'"{key}"' in settings, key


def test_s22_image_defaults_match_the_release_app_service() -> None:
    """A short compose file that omits the fixed values runs the same app."""
    dockerfile = (ROOT / "Dockerfile").read_text().replace("\\\n", "")
    baked = dict(
        pair.split("=", 1)
        for line in re.findall(r"^ENV (.+)$", dockerfile, re.M)
        for pair in line.split()
    )
    app = _load("compose.yaml")["services"]["app"]
    for key in IMAGE_DEFAULT_ENV:
        release = re.sub(r"^\$\{\w+:-(.*)\}$", r"\1", app["environment"][key])
        assert baked[key] == release, key
    assert app["user"] == "10001:10001"
    assert "groupadd -r -g 10001 app && useradd -r -g app -u 10001 app" in dockerfile
    assert re.findall(r"^USER (.+)$", dockerfile, re.M)[-1] == "app"

    health = app["healthcheck"]
    flags = " ".join(
        f"--{flag}={health[key]}"
        for flag, key in (
            ("interval", "interval"),
            ("timeout", "timeout"),
            ("start-period", "start_period"),
            ("retries", "retries"),
        )
    )
    line = re.sub(r"\s+", " ", next(x for x in dockerfile.splitlines() if "HEALTHCHECK" in x))
    assert line == f"HEALTHCHECK {flags} CMD {health['test'][1]}"


def test_s22_compose_url_import_env_defaults_and_dev_override() -> None:
    compose = _load("compose.yaml")
    services = compose["services"]
    for name in APP_SERVICES:
        env = services[name]["environment"]
        assert env.get("FEATURE_URL_IMPORT") == "${FEATURE_URL_IMPORT:-false}", name
        assert env.get("FEATURE_OCR_IMPORT") == "${FEATURE_OCR_IMPORT:-false}", name
        assert env.get("URL_IMPORT_MAX_BYTES") == "${URL_IMPORT_MAX_BYTES:-2097152}", name
        assert env.get("URL_IMPORT_TIMEOUT_SECONDS") == "${URL_IMPORT_TIMEOUT_SECONDS:-10}", name
        assert env.get("APP_SERVICE_ROLE") == name, name
        assert env.get("UPLOAD_DECODE_CONCURRENCY") == "${UPLOAD_DECODE_CONCURRENCY:-2}", name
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
    dev_app_env = dev["services"]["app"]["environment"]
    assert dev_app_env["APP_ENV"] == "development"
    assert dev_app_env["DJANGO_SETTINGS_MODULE"] == "config.settings.development"
    # ADR 0053: the normal dev runner launch auto-runs preflight + migrate.
    assert dev_app_env["RUN_BOOTSTRAP"] == "true"
    dev_importer = dev["services"]["importer"]
    dev_env = dev_importer["environment"]
    assert "RUN_BOOTSTRAP" not in dev_env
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
    assert "worker" not in services
    # Env examples document the minimal release + bootstrap variables with no
    # literal secrets.
    for example in (".env.example", "deploy/examples/env.production.example"):
        text = (ROOT / example).read_text()
        assert "FEATURE_URL_IMPORT=false" in text, example
        assert "FEATURE_OCR_IMPORT=false" in text, example
        assert "APP_BIND=127.0.0.1" in text, example
        assert "APP_PORT=8080" in text, example
        assert "ALLOW_DIRECT_EXPOSURE=false" in text, example
        assert "TRUSTED_PROXY_CIDRS=" in text or "APP_TRUSTED_PROXY_CIDRS=" in text, example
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
    app_env = services["app"]["environment"]
    assert app_env["APP_BIND"] == "${APP_BIND:-127.0.0.1}"
    assert app_env["APP_PORT"] == "${APP_PORT:-8080}"
    assert app_env["ALLOW_DIRECT_EXPOSURE"] == "${ALLOW_DIRECT_EXPOSURE:-false}"
    app_cidrs = app_env["TRUSTED_PROXY_CIDRS"]
    assert "APP_TRUSTED_PROXY_CIDRS" in app_cidrs
    assert "0.0.0.0/0" not in app_cidrs and "::/0" not in app_cidrs
    # Pinned network subnets (no implicit random subnet).
    private_cfg = compose["networks"]["private"]["ipam"]["config"][0]
    assert private_cfg["subnet"] == "${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}"
    egress_cfg = compose["networks"]["egress"]["ipam"]["config"][0]
    assert egress_cfg["subnet"] == "${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}"
    # Traefik overlay clears the published port and pins its own trusted hop.
    traefik = _load("compose.traefik.yaml")
    assert traefik["services"]["app"]["ports"] == []
    assert (
        "TRAEFIK_TRUSTED_PROXY_CIDRS"
        in traefik["services"]["app"]["environment"]["TRUSTED_PROXY_CIDRS"]
    )
    labels = "\n".join(traefik["services"]["app"]["labels"])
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
    app_health = " ".join(str(part) for part in services["app"]["healthcheck"]["test"])
    assert "http://localhost:8000/api/v1/health/ready" in app_health
    assert "worker_heartbeat" in app_health
    compose_source = (ROOT / "compose.yaml").read_text()
    assert "BACKEND_INTERNAL_URL" not in compose_source
    assert "frontend" not in services
    assert "worker" not in services

    # Left unset, hosts are the PUBLIC_APP_URL host plus app and localhost
    # (test_s23_allowed_hosts_follow_public_url_only_when_unset). The commented
    # example must still show a list that keeps the healthcheck working.
    def _allowed_hosts(path: str) -> set[str]:
        for line in (ROOT / path).read_text().splitlines():
            assert not line.startswith("DJANGO_ALLOWED_HOSTS="), path
            if line.startswith("#DJANGO_ALLOWED_HOSTS="):
                return {host.strip() for host in line.split("=", 1)[1].split(",")}
        raise AssertionError(f"DJANGO_ALLOWED_HOSTS missing from {path}")

    for example in (".env.example", "deploy/examples/env.production.example"):
        hosts = _allowed_hosts(example)
        assert "localhost" in hosts, example
        assert "app" in hosts, example
        assert "*" not in hosts, example


def test_s22_compose_overrides_examples_and_dockerignore() -> None:
    base = _load("compose.yaml")
    assert set(base["networks"]) == {"private", "egress", "edge"}
    assert base["networks"]["private"].get("internal") is True
    assert base["networks"]["egress"].get("internal") is not True
    for network in base["networks"].values():
        assert network.get("external") is not True
    # Release base is image-only with pinned third-party digests. Storage is a
    # Docker volume unless the operator names a folder (ADR 0064).
    assert "build" not in base["services"]["app"]
    assert "frontend" not in base["services"]
    for name, image in EXPECTED_IMAGES.items():
        assert base["services"][name]["image"] == image, name
    for name in APP_SERVICES:
        assert ":${APP_VERSION:-v1.0.0-rc3}" in base["services"][name]["image"], name
        assert "ghcr.io/gekko47/renovation-app" in base["services"][name]["image"], name
    assert base["services"]["app"]["volumes"] == ["${DATA_LOCATION:-app-data}:/data"]
    assert base["services"]["db"]["volumes"] == [
        "${DB_DATA_LOCATION:-db-data}:/var/lib/postgresql/data"
    ]
    assert set(base["volumes"]) == {"app-data", "db-data"}
    # .gitignore excludes local data/secret and postgres paths (Phase 3A).
    gitignore = (ROOT / ".gitignore").read_text().splitlines()
    assert "/data/" in gitignore
    assert "/postgres/" in gitignore
    # compose.build.yaml holds the build contexts.
    build = _load("compose.build.yaml")
    for name in APP_SERVICES:
        assert build["services"][name]["build"] == {"context": ".", "dockerfile": "Dockerfile"}
    assert "frontend" not in build["services"]
    assert "worker" not in build["services"]

    dev = _load("compose.dev.yaml")
    _assert_no_dangerous_container_settings(dev["services"])
    assert dev["networks"]["private"]["internal"] is False
    dev_ports = {
        name: service["ports"] for name, service in dev["services"].items() if service.get("ports")
    }
    assert set(dev_ports) == {"db", "app", "mailpit"}
    for name, ports in dev_ports.items():
        for port in ports:
            assert isinstance(port, str) and port.startswith("127.0.0.1:"), (
                f"{name} dev port is not loopback-only: {port}"
            )

    test_override = _load("compose.test.yaml")
    _assert_no_dangerous_container_settings(test_override["services"])
    assert set(test_override["services"]) == {
        "db",
        "app",
        "importer",
    }
    for name in APP_SERVICES:
        env = test_override["services"][name]["environment"]
        assert env["APP_ENV"] == "test", f"{name} must not use production settings in test stack"
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    for name, service in test_override["services"].items():
        assert not service.get("ports"), f"{name} publishes ports in test override"

    e2e = _load("compose.e2e.yaml")
    _assert_no_dangerous_container_settings(e2e["services"])
    assert set(e2e["services"]) == {"app"}
    assert e2e["services"]["app"].get("ports") == ["127.0.0.1:3000:8000"]
    assert e2e["networks"]["private"]["internal"] is False

    traefik = _load("deploy/examples/compose.traefik.example.yaml")
    _assert_no_dangerous_container_settings(traefik["services"])
    assert set(traefik["services"]) == {"app"}
    assert traefik["services"]["app"].get("ports") == []
    proxy = traefik["networks"]["proxy"]
    assert proxy.get("external") is True
    assert "${PROXY_NETWORK" in proxy["name"]
    assert set(traefik["services"]["app"]["networks"]) == {"private", "proxy"}
    labels = "\n".join(traefik["services"]["app"]["labels"])
    for variable in (
        "PROXY_ROUTER_NAME",
        "PROXY_HOST",
        "PROXY_ENTRYPOINT",
        "PROXY_CERT_RESOLVER",
    ):
        assert "${" + variable in labels
    assert "loadbalancer.server.port=8000" in labels
    for name, service in base["services"].items():
        if name != "app":
            assert "proxy" not in (service.get("networks") or []), name

    other = _load("deploy/examples/compose.proxy.example.yaml")
    _assert_no_dangerous_container_settings(other["services"])
    assert set(other["services"]) == {"app"}
    assert other["services"]["app"]["ports"] == []
    assert set(other["services"]["app"]["networks"]) == {"private", "proxy"}
    assert other["networks"]["proxy"]["external"] is True
    # The proxy configurations use the name that this file gives to app.
    (alias,) = other["services"]["app"]["networks"]["proxy"]["aliases"]
    for name in ("Caddyfile.example", "nginx.example.conf"):
        assert f"{alias}:8000" in (ROOT / "deploy/examples" / name).read_text()

    media = _load("deploy/examples/compose.media-bind.example.yaml")
    _assert_no_dangerous_container_settings(media["services"])
    assert set(media["services"]) == {"app"}
    for name in ("app",):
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
        "deploy/examples/compose.proxy.example.yaml",
        "deploy/examples/compose.media-bind.example.yaml",
    ):
        data = _load(relative)
        for name, service in (data.get("services") or {}).items():
            env = service.get("environment") or {}
            for key, value in env.items():
                if key in {
                    "DJANGO_SECRET_KEY",
                    "DJANGO_SECRET_KEY_FILE",
                    "IMPORTER_SECRET_KEY",
                    "IMPORTER_SECRET_KEY_FILE",
                } or key.endswith("_PASSWORD"):
                    # Empty string is the explicit S40 "key not supplied to this
                    # service" override; any non-empty value must interpolate.
                    assert isinstance(value, str) and (value == "" or "${" in value), (
                        f"{relative}:{name}:{key} must interpolate from env"
                    )

    for context in (ROOT, ROOT / "backend", ROOT / "frontend"):
        ignore = context / ".dockerignore"
        assert ignore.is_file(), ignore
        assert ignore.read_text().strip(), ignore
    root_ignore = {
        line.strip()
        for line in (ROOT / ".dockerignore").read_text().splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for pattern in (
        ".env",
        ".env.*",
        "backend/.venv",
        "frontend/node_modules",
        "frontend/.dist",
        "frontend/tests",
        "docs",
    ):
        assert pattern in root_ignore, pattern


def test_s22_compose_config_when_docker_available() -> None:
    base = _render_compose("compose.yaml")
    services = base["services"]
    _assert_full_s22_posture(services)
    assert set(base["networks"]) == {"private", "egress", "edge"}
    assert base["networks"]["private"].get("internal") is True
    for network in base["networks"].values():
        assert network.get("external") is not True
    for name, (source, target) in STORAGE.items():
        assert [(v["type"], v["source"], v["target"]) for v in services[name]["volumes"]] == [
            ("volume", source, target)
        ], name
    assert "volumes" not in services["importer"]
    for name in APP_SERVICES:
        env = services[name]["environment"]
        assert env["APP_ENV"] == "production", name
        assert env["APP_SERVICE_ROLE"] == name, name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.production", name
        assert env["DJANGO_ALLOWED_HOSTS"] == "", name
        assert env["MEDIA_ROOT"] == "/data/media", name
        assert env["SCAN_BACKEND"] == "none", name
        assert env["CLAMAV_HOST"] == "", name
        assert env["FEATURE_URL_IMPORT"] == "false", name
        assert env["FEATURE_OCR_IMPORT"] == "false", name
        assert env["URL_IMPORT_MAX_BYTES"] == "2097152", name
        assert env["URL_IMPORT_TIMEOUT_SECONDS"] == "10", name
        assert env["APP_BIND"] == "127.0.0.1", name
        assert env["APP_PORT"] == "8080", name
        assert env["ALLOW_DIRECT_EXPOSURE"] == "false", name
        assert env["ALLOW_INSECURE_HTTP"] == "false", name
        assert env["FRONTEND_DIST_DIR"] == "/app/frontend-dist", name
        assert env["UPLOAD_DECODE_CONCURRENCY"] == "2", name
        assert "BACKEND_INTERNAL_URL" not in env, name
    app_env = services["app"]["environment"]
    assert app_env["TRUSTED_PROXY_CIDRS"] == ""
    assert app_env["RUN_BOOTSTRAP"] == "true"
    assert "IMPORTER_SECRET_KEY" not in app_env
    assert "IMPORTER_SECRET_KEY_FILE" not in app_env
    importer_env = services["importer"]["environment"]
    assert importer_env["RUN_BOOTSTRAP"] == "false"
    assert importer_env.get("DJANGO_SECRET_KEY", "") == ""
    assert importer_env.get("DJANGO_SECRET_KEY_FILE", "") == ""
    assert importer_env.get("IMPORTER_SECRET_KEY", "") == ""
    assert importer_env.get("IMPORTER_SECRET_KEY_FILE", "") == ""
    assert "clamav" not in services
    assert "frontend" not in services
    assert "worker" not in services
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
    assert set(dev_ports) == {"db", "app", "mailpit"}
    for name, ports in dev_ports.items():
        for port in ports:
            assert port.get("host_ip") == "127.0.0.1", f"{name} dev port not loopback: {port}"
    # Dev app UI stays on localhost:3000 (base 8080 replaced by !override).
    assert len(dev_ports["app"]) == 1
    assert str(dev_ports["app"][0]["published"]) == "3000"
    assert int(dev_ports["app"][0]["target"]) == 8000
    dev_app_env = dev["services"]["app"]["environment"]
    assert dev_app_env["APP_ENV"] == "development"
    assert dev_app_env["DJANGO_SETTINGS_MODULE"] == "config.settings.development"
    # ADR 0053: dev always runs the preflight + migrate startup path on app.
    assert dev_app_env["RUN_BOOTSTRAP"] == "true"
    # The importer role stays excluded from dev bootstrap/auto-migrate.
    assert dev["services"]["importer"]["environment"]["RUN_BOOTSTRAP"] == "false"

    test_only = _render_compose("compose.yaml", "compose.test.yaml")
    _assert_no_dangerous_container_settings(test_only["services"])
    assert test_only["networks"]["private"].get("internal") is True
    published = {
        name: service.get("ports") or [] for name, service in test_only["services"].items()
    }
    for name, ports in published.items():
        if name == "app":
            assert len(ports) == 1, ports
            assert ports[0].get("host_ip") == "127.0.0.1"
        else:
            assert not ports, f"{name} publishes ports in test stack"
    for name in APP_SERVICES:
        env = test_only["services"][name]["environment"]
        assert env["APP_ENV"] == "test", name
        assert env["DJANGO_SETTINGS_MODULE"] == "config.settings.test", name
        assert env["SCAN_BACKEND"] == "eicar_stub", name
    # The test override uses its own volumes, never the release ones.
    for name in ("app",):
        volume = test_only["services"][name]["volumes"][0]
        assert volume.get("type") == "volume", name
        assert volume.get("source") not in ("app-data", "db-data"), name

    e2e = _render_compose("compose.yaml", "compose.test.yaml", "compose.e2e.yaml")
    _assert_no_dangerous_container_settings(e2e["services"])
    for name, service in e2e["services"].items():
        ports = service.get("ports") or []
        if name == "app":
            assert len(ports) == 1, ports
            port = ports[0]
            assert port.get("host_ip") == "127.0.0.1", port
            assert str(port.get("published")) == "3000", port
            assert int(port.get("target", 0)) == 8000, port
        else:
            assert not ports, f"{name} unexpectedly publishes ports in e2e stack"
    app_env = e2e["services"]["app"]["environment"]
    assert app_env["PUBLIC_APP_URL"] == "http://localhost:3000"
    assert app_env["TRUSTED_PROXY_CIDRS"] == ""
    assert "BACKEND_INTERNAL_URL" not in app_env
    for name in APP_SERVICES:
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
        assert not service.get("ports"), f"{name} publishes ports via traefik overlay"
    proxy = traefik["networks"]["proxy"]
    assert proxy.get("external") is True
    assert proxy.get("name") == "proxy-placeholder"
    assert "proxy" in traefik["services"]["app"]["networks"]
    for name, service in traefik["services"].items():
        if name != "app":
            assert "proxy" not in (service.get("networks") or {}), name
    labels = traefik["services"]["app"].get("labels") or {}
    assert labels.get("traefik.enable") == "true"
    assert labels.get("traefik.http.routers.rm-router-placeholder.rule") == (
        "Host(`app.example.invalid`)"
    )
    assert (
        labels.get("traefik.http.services.rm-router-placeholder.loadbalancer.server.port") == "8000"
    )

    media = _render_compose("compose.yaml", "deploy/examples/compose.media-bind.example.yaml")
    _assert_no_dangerous_container_settings(media["services"])
    _assert_single_web_port(media["services"])
    for name in ("app",):
        volumes = media["services"][name].get("volumes") or []
        assert len(volumes) == 1, name
        volume = volumes[0]
        assert volume.get("type") == "bind", name
        assert volume.get("source") == "/srv/renovation-media-placeholder", name
        assert volume.get("target") == "/data", name
        _assert_rendered_bind(volume, name)
    for name in ("importer",):
        for volume in media["services"][name].get("volumes") or []:
            assert volume.get("type") != "bind", f"{name} unexpectedly has bind mount"
    # The database keeps its volume; only /data moves.
    assert [v["type"] for v in media["services"]["db"]["volumes"]] == ["volume"]


def test_s22_storage_paths_render_as_folders_when_docker_available() -> None:
    """Naming a folder in .env replaces the volume and changes nothing else."""
    folders = {"DATA_LOCATION": "/srv/reno/data", "DB_DATA_LOCATION": "/srv/reno/postgres"}
    rendered = _render_compose("compose.yaml", extra_env=folders)
    services = rendered["services"]
    _assert_full_s22_posture(services)
    for name, source in (("app", "/srv/reno/data"), ("db", "/srv/reno/postgres")):
        assert [(v["type"], v["source"], v["target"]) for v in services[name]["volumes"]] == [
            ("bind", source, STORAGE[name][1])
        ], name


@pytest.mark.parametrize(
    ("bind", "valid"),
    [
        ({"create_host_path": False}, True),
        ({}, True),
        ({"create_host_path": True}, False),
        ({"create_host_path": False, "unexpected": True}, False),
    ],
)
def test_s22_rendered_bind_helper_accepts_only_false_or_elided(
    bind: dict[str, Any], valid: bool
) -> None:
    volume = {"type": "bind", "bind": bind}
    if valid:
        _assert_rendered_bind(volume, "fixture")
    else:
        with pytest.raises(AssertionError):
            _assert_rendered_bind(volume, "fixture")


def test_prod_boot_env_names_the_image_it_builds() -> None:
    """compose.yaml appends :APP_VERSION, so APP_IMAGE must not carry a tag."""
    script = (ROOT / "scripts" / "prod_boot.sh").read_text(encoding="utf-8")
    values = dict(
        re.findall(r'^(APP_IMAGE|APP_VERSION|VERSION|REGISTRY)="?([^"\n]*)', script, re.M)
    )

    def expand(text: str) -> str:
        return re.sub(r"\$(VERSION|REGISTRY)", lambda match: values[match.group(1)], text)

    image = _load("compose.yaml")["services"]["app"]["image"]
    for name in ("APP_IMAGE", "APP_VERSION"):
        image = re.sub(rf"\$\{{{name}:-[^}}]*\}}", expand(values[name]), image)
    # release.sh build tags exactly this reference.
    assert image == f"{values['REGISTRY']}/renovation-app:{values['VERSION']}"


def test_prod_boot_inspect_check_reads_docker_inspect_output(tmp_path: Path) -> None:
    """`docker inspect` prints a list, even for one container."""
    script = (ROOT / "scripts" / "prod_boot.sh").read_text(encoding="utf-8")
    check = script.split('python3 - "$APP_INSPECT" "$PORT" <<\'PY\'\n', 1)[1].split("\nPY\n", 1)[0]
    host = {
        "ReadonlyRootfs": True,
        "CapDrop": ["ALL"],
        "Init": True,
        "SecurityOpt": ["no-new-privileges:true"],
        "PortBindings": {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "18080"}]},
    }
    inspect = tmp_path / "inspect.json"
    inspect.write_text(json.dumps([{"Config": {"User": "10001:10001"}, "HostConfig": host}]))
    subprocess.run([sys.executable, "-c", check, str(inspect), "18080"], check=True)


def test_s22_ci_integration_clamav_pin_and_required_gate() -> None:
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text())
    # Optional ClamAV is a clearly separated CI job (ADR 0042), not the
    # default integration job.
    assert "clamav" not in (ci["jobs"]["integration"].get("services") or {})
    assert "redis" not in (ci["jobs"]["integration"].get("services") or {})
    assert ci["jobs"]["integration"]["env"]["SCAN_BACKEND"] == "eicar_stub"
    integration_runs = [step.get("run") for step in ci["jobs"]["integration"]["steps"]]
    assert "make test-integration" in integration_runs
    assert "make test-queue" in integration_runs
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

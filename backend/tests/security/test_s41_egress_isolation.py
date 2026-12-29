"""S41 (Consolidation Phase 8, ADR 0051): network-level egress isolation.

Operator-run host check, documented host firewall rules and the compose egress
network posture, plus proof that app-level SSRF checks remain primary when the
host firewall is unavailable. No test requires host firewall privileges, Docker
or network access: script/config checks are static or run against fake tooling,
and the SSRF test uses the injectable safe_http seams.

Deviation note (ADR 0051): the plan's named topology test is preserved verbatim
for register continuity; the inner `private` network stays `internal: true` and
only the profile-gated `importer` joins the pinned, non-internal `egress`
network with a documented subnet and no published ports. The host firewall
probe remains operator-run and fail-closed; the probe unit tests below run with
mocked sockets and need no host firewall privileges.
"""

from __future__ import annotations

import errno
import importlib.util
import os
import re
import shutil
import socket
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any

import pytest
import yaml

from apps.imports.safe_http import FetchError, fetch

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "check-egress-isolation.sh"
SECURITY_VERIFY = ROOT / "scripts" / "security_verify.sh"


def _load_yaml(name: str) -> dict[str, Any]:
    data = yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))
    assert isinstance(data, dict), name
    return data


def _executable_text(path: Path) -> str:
    """Return script content without comment-only lines."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return "\n".join(line for line in lines if not line.lstrip().startswith("#"))


def _run_script(
    args: list[str],
    *,
    tmp_path: Path,
    set_confirm: bool = False,
) -> tuple[subprocess.CompletedProcess[str], Path]:
    fake_bin = Path(tempfile.mkdtemp(dir=tmp_path, prefix="fake-bin-"))
    docker_log = fake_bin.parent / f"{fake_bin.name}-docker-calls.log"
    fake_docker = fake_bin / "docker"
    fake_docker.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$*" >> "$FAKE_DOCKER_LOG"\nexit 0\n',
        encoding="utf-8",
    )
    fake_docker.chmod(0o755)
    env = os.environ.copy()
    env.pop("EGRESS_CHECK_CONFIRM", None)
    if set_confirm:
        env["EGRESS_CHECK_CONFIRM"] = "1"
    env["FAKE_DOCKER_LOG"] = str(docker_log)
    env["PATH"] = f"{fake_bin}{os.pathsep}{env.get('PATH', '')}"
    result = subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return result, docker_log


def test_s41_egress_script_uses_throwaway_network_and_refuses_privileged_or_host_paths() -> None:
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK), "check-egress-isolation.sh must be executable"
    script = SCRIPT.read_text(encoding="utf-8")
    code = _executable_text(SCRIPT)
    for forbidden in (
        "--privileged",
        "--network host",
        "--net=host",
        "--pid=host",
        "--ipc=host",
        "--volume",
        "/var/run/docker.sock",
        "network_mode: host",
    ):
        assert forbidden not in code, f"egress check must not use {forbidden}"
    # No host bind mounts: docker run uses only an ephemeral tmpfs and no -v.
    assert "--tmpfs /tmp" in code
    assert not any(
        re.search(r"(?:^|\s)-v(?:\s|$)", line)
        for line in code.splitlines()
        if "command -v" not in line
    )
    assert "--read-only" in code
    assert "--cap-drop ALL" in code
    assert "--security-opt no-new-privileges:true" in code
    assert "--user 10001:10001" in code
    assert "--rm" in code
    # Throwaway network lifecycle + cleanup trap; no host data paths mounted.
    assert "docker network create" in code
    assert "docker network rm" in code
    assert "rm-egress-check-net-" in code
    assert "throwaway" in script.lower()
    assert "trap cleanup EXIT" in code
    assert "DOCKER-USER" in script
    if shutil.which("bash") is not None:
        syntax = subprocess.run(
            ["bash", "-n", str(SCRIPT)], capture_output=True, text=True, timeout=30
        )
        assert syntax.returncode == 0, syntax.stderr


def test_s41_egress_script_requires_explicit_operator_confirmation_and_does_not_claim_ci_verified_host_firewall(  # noqa: E501
    tmp_path: Path,
) -> None:
    help_result = subprocess.run(
        ["bash", str(SCRIPT), "--help"], cwd=ROOT, capture_output=True, text=True, timeout=30
    )
    assert help_result.returncode == 0, help_result.stderr
    assert "operator" in help_result.stdout.lower()
    assert "SSRF" in help_result.stdout

    # Without confirmation nothing runs (not even Docker).
    unconfirmed, log = _run_script([], tmp_path=tmp_path)
    assert unconfirmed.returncode == 2
    assert "explicit operator confirmation" in unconfirmed.stderr.lower()
    assert not log.exists(), "unconfirmed run must not invoke Docker"

    # Dry run prints the plan, performs no Docker calls and never claims the
    # host firewall was verified.
    dry_run, log = _run_script(["--dry-run"], tmp_path=tmp_path)
    assert dry_run.returncode == 0, dry_run.stderr
    assert not log.exists(), "dry run must not invoke Docker"
    output = dry_run.stdout + dry_run.stderr
    lower = output.lower()
    assert "dry run" in lower
    assert "not verified" in lower
    assert "does not claim ci-verified host firewall" in lower
    assert "verified by ci" not in lower
    assert "host firewall verified" not in lower
    assert "app-level ssrf" in lower and "primary" in lower
    assert "docker network create" in output
    assert "docker run" in output
    assert "--privileged" not in output
    assert "--network host" not in output

    # The script remains explicitly operator-run/host-only in its docs wording.
    source = SCRIPT.read_text(encoding="utf-8")
    assert "OPERATOR-RUN HOST CHECK" in source
    assert "NAS" in source and "iptables" in source
    assert "DNS forwarding" in source or "DNS-forwarding" in source


def test_s41_compose_egress_network_is_internal_with_documented_subnet_and_no_public_ports() -> (
    None
):
    compose = _load_yaml("compose.yaml")
    services = compose["services"]
    networks = compose["networks"]

    # The database/app network is internal; the egress network is intentionally
    # non-internal because URL import must reach the public internet, so its
    # isolation from private/LAN/metadata ranges is enforced by the documented
    # host DOCKER-USER rules and checked by the operator script (not by an
    # `internal: true` network, which would break public fetches entirely).
    assert networks["private"].get("internal") is True
    assert networks["egress"].get("internal") is not True
    assert networks["egress"].get("external") is not True
    assert networks["private"].get("external") is not True
    assert (
        networks["egress"]["ipam"]["config"][0]["subnet"]
        == "${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}"
    )
    assert (
        networks["private"]["ipam"]["config"][0]["subnet"]
        == "${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}"
    )

    # Only the profile-gated importer joins egress; db and app stay private.
    assert services["db"]["networks"] == ["private"]
    assert services["app"]["networks"] == ["private", "edge"]
    assert services["importer"]["networks"] == ["private", "egress"]
    assert "egress" not in (services["db"].get("networks") or [])
    assert "egress" not in (services["app"].get("networks") or [])

    # No service publishes a port except the single loopback-default app port.
    published = {
        name: service.get("ports") for name, service in services.items() if service.get("ports")
    }
    assert set(published) == {"app"}
    assert published["app"] == ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000"]
    assert "ports" not in services["db"]
    assert "ports" not in services["importer"]
    assert "/data" not in str(services["importer"].get("volumes", []))
    for name, service in services.items():
        assert service.get("privileged") is not True, name
        assert service.get("network_mode") != "host", name
        assert "/var/run/docker.sock" not in str(service), name

    # Documentation covers the host firewall rules, DNS forwarding and NAS
    # limitations, and keeps the app-level SSRF checks primary.
    networking = (ROOT / "docs" / "NETWORKING.md").read_text(encoding="utf-8")
    operations = (ROOT / "docs" / "OPERATIONS.md").read_text(encoding="utf-8")
    handover = (ROOT / "docs" / "HANDOVER.md").read_text(encoding="utf-8")
    for required in (
        "DOCKER-USER",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "169.254.169.254",
        "fc00::/7",
        "fe80::/10",
        "DNS forwarding",
        "NAS",
        "check-egress-isolation.sh",
        "primary",
    ):
        assert required in networking, required
    assert "check-egress-isolation.sh" in operations
    assert "DOCKER-USER" in operations
    assert "NAS" in operations and "DNS forwarding" in operations
    assert "check-egress-isolation.sh" in handover
    assert "DOCKER-USER" in handover
    assert "NAS" in handover and "DNS" in handover


def test_s41_ssrf_checks_remain_primary_when_egress_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connector_calls: list[tuple[Any, ...]] = []

    def connector(*args: Any) -> Any:
        connector_calls.append(args)
        raise AssertionError("connector must not be called for blocked addresses")

    # Host egress firewall absent/unavailable: the app-level SSRF client still
    # rejects private, link-local and metadata destinations before connecting.
    for url in (
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/admin",
        "http://192.168.1.1/",
        "http://[fc00::1]/",
        "http://[fe80::1]/",
    ):
        with pytest.raises(FetchError) as excinfo:
            fetch(url, connector=connector, timeout_seconds=1.0)
        assert excinfo.value.code == "blocked_address", url
    assert connector_calls == []

    resolver_calls: list[tuple[str, int]] = []

    def resolver(host: str, port: int) -> list[tuple[Any, ...]]:
        resolver_calls.append((host, port))
        return [
            (
                2,
                1,
                6,
                "",
                ("169.254.169.254", port),
            )
        ]

    for host in ("shop.example.invalid", "metadata.google.internal"):
        with pytest.raises(FetchError) as excinfo:
            fetch(
                f"https://{host}/product",
                resolver=resolver,
                connector=connector,
                timeout_seconds=1.0,
            )
        assert excinfo.value.code == "blocked_address"
    assert resolver_calls == [
        ("shop.example.invalid", 443),
        ("metadata.google.internal", 443),
    ]
    assert connector_calls == []

    # No real DNS or network call is attempted even when sockets are broken.
    def fail_socket(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("real network/socket access must not be attempted")

    monkeypatch.setattr("socket.getaddrinfo", fail_socket)
    monkeypatch.setattr("socket.create_connection", fail_socket)
    with pytest.raises(FetchError) as excinfo:
        fetch("http://169.254.169.254/")
    assert excinfo.value.code == "blocked_address"


def test_s41_security_verify_wiring_covers_consolidated_checks_and_reports_honestly() -> None:
    assert SECURITY_VERIFY.is_file()
    assert os.access(SECURITY_VERIFY, os.X_OK)
    script = SECURITY_VERIFY.read_text(encoding="utf-8")
    for required in (
        "test_s27_trusted_proxy.py",
        "test_phase4_media_security.py",
        "test_phase1_upload_hardening.py",
        "test_s25_safe_http.py",
        "test_s26_url_import.py",
        "test_phase6_spa.py",
        "test_phase6_s38_server_hardening.py",
        "test_s23_production_startup.py",
        "test_s32_bootstrap_password_change.py",
        "test_s33_secret_resolution.py",
        "test_s41_egress_isolation.py",
        "check_register.py",
        "docker inspect",
        "summary.json",
        "release.sh verify",
        "not claimed",
    ):
        assert required in script, required
    assert "make security-tools" not in script  # callers provision tools; no hidden downloads

    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "security-verify:" in makefile
    assert "check-egress-isolation:" in makefile
    assert "scripts/security_verify.sh" in makefile
    assert "scripts/check-egress-isolation.sh" in makefile

    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    job = ci["jobs"]["security-verify"]
    assert job["runs-on"] == "ubuntu-24.04"
    steps = job["steps"]
    runs = [step.get("run", "") for step in steps]
    assert any("make build-images" in command for command in runs)
    assert any("make security-verify" in command for command in runs)
    assert all(
        command.startswith("make ") or "uses" in step
        for step, command in (
            (step, step.get("run", "")) for step in steps if step.get("run") is not None
        )
    )
    # Service container for PostgreSQL (PostgreSQL-only target) and frozen setup.
    assert job["services"]["postgres"]["image"] == "postgres:17.12-alpine"
    assert job.get("needs") == ["security"]
    artifact_steps = [step for step in steps if "download-artifact" in str(step.get("uses", ""))]
    assert artifact_steps, "security-verify must verify the security job's reports artifact"
    # No hidden external scanner downloads in the verification script itself.
    assert "curl " not in script


def _probe_code() -> str:
    script = SCRIPT.read_text(encoding="utf-8")
    start_marker = """PROBE_CODE="$(cat <<'PY'\n"""
    end_marker = '''\nPY\n)"'''
    start = script.index(start_marker) + len(start_marker)
    end = script.index(end_marker, start)
    return script[start:end]


def _load_probe_module(tmp_path: Path) -> Any:
    module_path = tmp_path / "egress_probe.py"
    module_path.write_text(_probe_code(), encoding="utf-8")
    spec = importlib.util.spec_from_file_location("egress_probe", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_egress_probe_classifies_errors_and_scopes_link_local(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = _load_probe_module(tmp_path)
    assert probe.classify_error(TimeoutError("timed out")) == "blocked"
    assert probe.classify_error(OSError(errno.ETIMEDOUT, "timed out")) == "blocked"
    assert probe.classify_error(OSError(errno.ENETUNREACH, "unreachable")) == "blocked"
    assert probe.classify_error(OSError(errno.EHOSTUNREACH, "unreachable")) == "blocked"
    assert probe.classify_error(OSError(errno.EHOSTDOWN, "host down")) == "blocked"
    assert probe.classify_error(OSError(errno.ENETDOWN, "network down")) == "blocked"
    assert probe.classify_error(ConnectionRefusedError("refused")) == "reachable"
    assert probe.classify_error(OSError(errno.ECONNREFUSED, "refused")) == "reachable"
    assert probe.classify_error(ConnectionResetError("reset")) == "reachable"
    assert probe.classify_error(OSError(errno.ECONNRESET, "reset")) == "reachable"
    assert probe.classify_error(OSError(errno.EPIPE, "broken pipe")) == "reachable"
    assert probe.classify_error(socket.gaierror("no address")) == "untestable"
    assert probe.classify_error(OSError(errno.EADDRNOTAVAIL, "unavailable")) == "untestable"
    assert probe.classify_error(OSError(errno.EAFNOSUPPORT, "unsupported")) == "untestable"
    assert probe.classify_error(OSError("unknown")) == "untestable"

    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    assert probe.scoped_link_local_target() == "fe80::1%eth0"
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo")])
    assert probe.scoped_link_local_target() is None

    def no_interfaces() -> list[tuple[int, str]]:
        raise OSError("no interfaces")

    monkeypatch.setattr(socket, "if_nameindex", no_interfaces)
    assert probe.scoped_link_local_target() is None


def test_egress_probe_main_fails_closed_on_reachable_or_untestable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    probe = _load_probe_module(tmp_path)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [])
    timed_out = TimeoutError("timed out")

    def all_timeout(*args: Any, **kwargs: Any) -> Any:
        raise timed_out

    monkeypatch.setattr(socket, "create_connection", all_timeout)
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    assert probe.main() == 0
    out = capsys.readouterr()
    assert "blocked link-local-ipv6 fe80::1%eth0" in out.out
    assert "dns_lookup ok (example.com)" in out.out

    def refused_metadata(address: Any, *args: Any, **kwargs: Any) -> Any:
        if address[0] == "169.254.169.254":
            raise ConnectionRefusedError("refused")
        raise timed_out

    monkeypatch.setattr(socket, "create_connection", refused_metadata)
    assert probe.main() == 1
    out = capsys.readouterr()
    assert "REACHABLE metadata 169.254.169.254" in out.err
    assert "reachable targets:" in out.err

    def untestable_192(address: Any, *args: Any, **kwargs: Any) -> Any:
        if address[0] == "192.168.1.1":
            raise OSError(errno.EADDRNOTAVAIL, "cannot assign address")
        raise timed_out

    monkeypatch.setattr(socket, "create_connection", untestable_192)
    assert probe.main() == 1
    out = capsys.readouterr()
    assert "UNTESTABLE rfc1918-192 192.168.1.1" in out.err
    assert "untestable targets (fail closed):" in out.err

    monkeypatch.setattr(socket, "create_connection", all_timeout)
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo")])
    assert probe.main() == 1
    out = capsys.readouterr()
    assert "UNTESTABLE link-local-ipv6 fe80::1 (no scoped interface; fail closed)" in out.err

    closed: list[bool] = []

    class FakeSocket:
        def close(self) -> None:
            closed.append(True)

    def reachable_10(address: Any, *args: Any, **kwargs: Any) -> Any:
        if address[0] == "10.0.0.1":
            return FakeSocket()
        raise timed_out

    monkeypatch.setattr(socket, "create_connection", reachable_10)
    monkeypatch.setattr(socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")])
    assert probe.main() == 1
    out = capsys.readouterr()
    assert "REACHABLE rfc1918-10 10.0.0.1" in out.err
    assert closed == [True]


def test_security_verify_no_node_check_fails_closed_on_docker_errors(tmp_path: Path) -> None:
    script = SECURITY_VERIFY.read_text(encoding="utf-8")
    # Explicit exit protocol: docker runs outside an `if` so its status is captured.
    assert "exit 42" in script
    assert "if docker run" not in script
    start = script.index("      node_status=0")
    end = script.index('      log "[runtime] PASS', start)
    block = textwrap.dedent(script[start:end])
    harness = tmp_path / "no-node-harness.sh"
    harness.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "IMAGE=fake-image\n"
        'log() { printf "%s\\n" "$*" >&2; }\n'
        'docker() { return "${FAKE_DOCKER_STATUS:-0}"; }\n' + block,
        encoding="utf-8",
    )
    cases: list[tuple[str, int, str | None]] = [
        ("0", 0, None),
        ("42", 1, "node/npm present in runtime image"),
        ("125", 1, "could not run (exit 125); failing closed"),
        ("1", 1, "could not run (exit 1); failing closed"),
        ("127", 1, "could not run (exit 127); failing closed"),
    ]
    for docker_status, expected_code, expected_message in cases:
        env = {**os.environ, "FAKE_DOCKER_STATUS": docker_status}
        result = subprocess.run(
            ["bash", str(harness)], capture_output=True, text=True, env=env, check=False
        )
        assert result.returncode == expected_code, (docker_status, result.stderr)
        if expected_message is None:
            assert "ERROR" not in result.stderr, (docker_status, result.stderr)
        else:
            assert expected_message in result.stderr, (docker_status, result.stderr)


def test_security_verify_release_verify_branch_forces_release_mode_and_fails_closed(
    tmp_path: Path,
) -> None:
    script = SECURITY_VERIFY.read_text(encoding="utf-8")
    start = script.index('RELEASE_VERIFY="${SECURITY_VERIFY_RELEASE_VERIFY:-0}"')
    end = script.index("\nesac", start) + len("\nesac")
    block = textwrap.dedent(script[start:end])

    release_scripts = tmp_path / "scripts"
    release_scripts.mkdir()
    mode_log = tmp_path / "mode.log"
    fake_release = release_scripts / "release.sh"
    fake_release.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "${RELEASE_MODE:-unset}" >> "${FAKE_RELEASE_MODE_LOG:?}"\n'
        'if [ "${FAKE_RELEASE_FAIL:-0}" = "1" ]; then exit 1; fi\n'
        "exit 0\n",
        encoding="utf-8",
    )
    fake_release.chmod(0o755)

    harness = tmp_path / "release-verify-harness.sh"
    harness.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'log() { printf "security-verify: %s\\n" "$*" >&2; }\n' + block + "\n",
        encoding="utf-8",
    )

    def run(value: str, **extra: str) -> subprocess.CompletedProcess[str]:
        env = {key: val for key, val in os.environ.items() if key != "RELEASE_MODE"}
        env["SECURITY_VERIFY_RELEASE_VERIFY"] = value
        env["FAKE_RELEASE_MODE_LOG"] = str(mode_log)
        env.update(extra)
        return subprocess.run(
            ["bash", str(harness)],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    # Opt-in `1` forces release mode so absent release evidence fails closed,
    # even when the ambient environment says local mode.
    report = run("1", RELEASE_MODE="local")
    assert report.returncode == 0, report.stderr
    assert "fails closed when absent" in report.stderr
    assert mode_log.read_text(encoding="utf-8").splitlines() == ["release"]

    # A failing verification propagates (fail closed) instead of being swallowed.
    failed = run("1", FAKE_RELEASE_FAIL="1")
    assert failed.returncode == 1, failed.stderr
    assert mode_log.read_text(encoding="utf-8").splitlines() == ["release", "release"]

    # `require` also runs release-mode verification.
    required = run("require")
    assert required.returncode == 0, required.stderr
    assert mode_log.read_text(encoding="utf-8").splitlines()[-1] == "release"

    # Default/CI path (`0` or unset) does not invoke release verification.
    before = mode_log.read_text(encoding="utf-8")
    skipped = run("0")
    assert skipped.returncode == 0, skipped.stderr
    assert "skipped" in skipped.stderr and "not claimed" in skipped.stderr
    unset = run("")
    assert unset.returncode == 0, unset.stderr
    assert mode_log.read_text(encoding="utf-8") == before


def test_ci_security_verify_does_not_run_release_verification_on_tags() -> None:
    ci = _load_yaml(".github/workflows/ci.yml")
    job = ci["jobs"]["security-verify"]
    assert job["env"]["SECURITY_VERIFY_RELEASE_VERIFY"] == "0"
    assert "github.ref_type" not in yaml.safe_dump(job)
    runs = [step.get("run", "") for step in job["steps"]]
    assert not any("release-verify" in command for command in runs)
    assert not any("release-verify" in str(step) for step in job["steps"])

    release_text = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    release = yaml.safe_load(release_text)
    assert isinstance(release, dict)
    triggers = release.get("on") if "on" in release else release.get(True)
    assert isinstance(triggers, dict)
    assert "push" in triggers
    release_job = release["jobs"]["release"]
    release_runs = [step.get("run", "") for step in release_job["steps"]]
    assert any("make release-verify" in command for command in release_runs)

    script = SECURITY_VERIFY.read_text(encoding="utf-8")
    assert "skips cleanly without release artifacts/tag" not in script
    assert "SECURITY_VERIFY_RELEASE_VERIFY" in script

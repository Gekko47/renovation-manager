"""S39 (Phase 7, ADR 0050): fail-together app runner and non-root hardened runtime."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from types import ModuleType

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT / "backend"
RUNNER_PATH = BACKEND_DIR / "runner.py"


def _load_runner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("runner_under_test", RUNNER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeProcess:
    def __init__(
        self,
        *,
        pid: int,
        returncode: int | None = None,
        ignore_term: bool = False,
    ) -> None:
        self.pid = pid
        self.returncode = returncode
        self.ignore_term = ignore_term
        self.signals: list[int] = []
        self.killed = False
        self.waited = False

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if self.returncode is None and not self.ignore_term:
            self.returncode = 0

    def kill(self) -> None:
        self.killed = True
        if self.returncode is None:
            self.returncode = -signal.SIGKILL

    def wait(self, timeout: float | None = None) -> int:
        self.waited = True
        assert self.returncode is not None
        return self.returncode


def test_s39_runner_defaults_and_image_compose_posture() -> None:
    runner = _load_runner()
    # Internal grace stays below Compose's 60s stop_grace_period so the runner
    # can reap children and exit before Docker's forced SIGKILL.
    assert runner.DEFAULT_GRACE_SECONDS == 55.0
    assert runner.DEFAULT_GRACE_SECONDS < 60.0
    web = runner.web_command()
    assert web[0] == "gunicorn"
    assert "--config" in web
    assert str(BACKEND_DIR / "gunicorn.conf.py") in web
    assert web[-1] == "config.wsgi:application"
    worker = runner.worker_command()
    assert worker[0] == sys.executable
    assert worker[1] == str(BACKEND_DIR / "manage.py")
    assert worker[2:4] == ["worker", "--queue"]
    assert worker[worker.index("--queue") + 1] == "default"
    assert worker[worker.index("--concurrency") + 1] == "2"
    assert worker[worker.index("--name") + 1] == "worker"

    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend/runner.py ./runner.py" in dockerfile
    assert 'CMD ["python", "runner.py"]' in dockerfile
    assert "supervisord" not in dockerfile.lower()
    assert "USER app" in dockerfile
    assert "USER root" not in dockerfile
    assert "privileged" not in dockerfile
    assert "/var/run/docker.sock" not in dockerfile

    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert set(compose["services"]) == {"db", "app", "importer"}
    app = compose["services"]["app"]
    assert app.get("command") is None  # image CMD = python runner.py
    assert app["user"] == "10001:10001"
    assert app["init"] is True
    assert app["stop_grace_period"] == "60s"
    assert app["read_only"] is True
    assert app["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in app["security_opt"]
    assert app["ports"] == ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000"]
    health = " ".join(str(part) for part in app["healthcheck"]["test"])
    assert "api/v1/health/ready" in health
    assert "worker_heartbeat" in health
    assert "--queue default" in health
    assert "worker" not in compose["services"]
    for name, service in compose["services"].items():
        if name != "app":
            assert "ports" not in service, name
        assert service.get("privileged") is not True
        assert service.get("network_mode") != "host"
        assert "/var/run/docker.sock" not in json.dumps(service)
    prod_boot = (ROOT / "scripts" / "prod_boot.sh").read_text(encoding="utf-8")
    assert 'data["Config"]["User"]' in prod_boot
    assert 'host.get("ReadonlyRootfs")' in prod_boot
    assert 'host.get("Init")' in prod_boot
    assert "RestartCount" in prod_boot
    assert 'args[index + 1] == "worker"' in prod_boot
    # Regression: inspect output goes to a file read via argv, never through
    # stdin (a heredoc replaces stdin so `inspect | python3 - <<` cannot work).
    assert not re.search(r"docker inspect[^\n]*\|\s*python3[^\n]*<<", prod_boot)
    assert 'docker inspect "$APP_CID" > "$APP_INSPECT"' in prod_boot
    assert 'python3 - "$APP_INSPECT" "$PORT" <<\'PY\'' in prod_boot
    assert "json.load(sys.stdin)" not in prod_boot
    assert 'with open(sys.argv[1], encoding="utf-8") as handle:' in prod_boot
    assert "port = sys.argv[2]" in prod_boot
    # The escaped literal `\n` sequence must never appear in a shell comment.
    assert "hop onto app\\n#" not in prod_boot


def test_s39_runner_fails_together_and_escalates_sigkill() -> None:
    runner = _load_runner()
    web = _FakeProcess(pid=101, ignore_term=True)
    worker = _FakeProcess(pid=102, returncode=7)
    spawned: list[list[str]] = []

    def spawn(argv: list[str], *, env: dict[str, str]) -> _FakeProcess:
        assert env  # child inherits the container environment
        spawned.append(list(argv))
        return web if len(spawned) == 1 else worker

    code = runner.run_supervisor(
        ["web"],
        ["worker"],
        spawn=spawn,
        grace_seconds=0.01,
        poll_interval=0.001,
        install_signal_handlers=False,
    )
    assert code == 7
    assert spawned == [["web"], ["worker"]]
    assert signal.SIGTERM in web.signals
    assert web.killed is True
    assert web.waited is True
    assert signal.SIGTERM not in worker.signals  # already exited


def test_s39_runner_sigkill_escalation_returns_escalated() -> None:
    runner = _load_runner()
    stubborn = _FakeProcess(pid=151, ignore_term=True)
    assert (
        runner._terminate(
            [("web", stubborn)],
            signal.SIGTERM,
            grace_seconds=0.01,
            poll_interval=0.001,
            sleep=time.sleep,
            monotonic=time.monotonic,
        )
        is True
    )
    assert stubborn.killed is True
    assert stubborn.waited is True
    compliant = _FakeProcess(pid=152)
    assert (
        runner._terminate(
            [("worker", compliant)],
            signal.SIGTERM,
            grace_seconds=0.01,
            poll_interval=0.001,
            sleep=time.sleep,
            monotonic=time.monotonic,
        )
        is False
    )
    assert compliant.killed is False


def test_s39_runner_spawn_failure_cleans_up_started_child_and_exits_nonzero() -> None:
    runner = _load_runner()
    web = _FakeProcess(pid=161, ignore_term=True)
    calls = 0

    def spawn(argv: list[str], *, env: dict[str, str]) -> _FakeProcess:
        nonlocal calls
        calls += 1
        if calls == 1:
            return web
        raise OSError("simulated spawn failure")

    code = runner.run_supervisor(
        ["web"],
        ["worker"],
        spawn=spawn,
        grace_seconds=0.01,
        poll_interval=0.001,
        install_signal_handlers=False,
    )
    assert code == 1
    assert signal.SIGTERM in web.signals
    assert web.killed is True
    assert web.waited is True


def test_s39_runner_zero_exit_child_is_still_a_failure() -> None:
    runner = _load_runner()
    web = _FakeProcess(pid=201)
    worker = _FakeProcess(pid=202, returncode=0)
    spawned = 0

    def spawn(argv: list[str], *, env: dict[str, str]) -> _FakeProcess:
        nonlocal spawned
        spawned += 1
        return web if spawned == 1 else worker

    code = runner.run_supervisor(
        ["web"],
        ["worker"],
        spawn=spawn,
        grace_seconds=0.01,
        poll_interval=0.001,
        install_signal_handlers=False,
    )
    assert code == 1
    assert signal.SIGTERM in web.signals
    assert web.returncode == 0


def test_s39_runner_forward_signal_skips_exited_children() -> None:
    runner = _load_runner()
    live = _FakeProcess(pid=301)
    exited = _FakeProcess(pid=302, returncode=0)
    runner.forward_signal([("web", live), ("worker", exited)], signal.SIGTERM)
    assert live.signals == [signal.SIGTERM]
    assert exited.signals == []


def _wait_for_file(path: Path, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text(encoding="utf-8").strip():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {path}")


def _driver_code(
    *,
    web_script: str,
    worker_script: str,
    web_pid: Path,
    worker_pid: Path,
    grace: float = 2.0,
) -> str:
    return textwrap.dedent(
        f"""
        import importlib.util
        import sys
        from pathlib import Path

        spec = importlib.util.spec_from_file_location("runner_driver", {str(RUNNER_PATH)!r})
        runner = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runner)
        web = [sys.executable, "-c", {web_script!r}]
        worker = [sys.executable, "-c", {worker_script!r}]
        code = runner.run_supervisor(
            web,
            worker,
            grace_seconds={grace!r},
            poll_interval=0.05,
            install_signal_handlers=True,
        )
        raise SystemExit(code)
        """
    ).strip()


def _pid_script(pid_file: Path, body: str, *, prelude: str = "") -> str:
    # `prelude` runs before the pid file signals readiness, so signal handling
    # (installed by a test body) cannot race the parent's SIGTERM/SIGKILL send.
    prefix = (
        f"from pathlib import Path; import os; {prelude} "
        f"Path({str(pid_file)!r}).write_text(str(os.getpid())); "
    )
    return prefix + body


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _wait_pid_gone(pid: int, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        # A zombie child may remain visible briefly to kill(pid, 0); check /proc state.
        try:
            state = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").split()[2]
            if state == "Z":
                return
        except OSError:
            return
        time.sleep(0.05)
    raise AssertionError(f"child pid {pid} is still alive")


def test_s39_runner_integration_fails_together_on_child_exit(tmp_path: Path) -> None:
    web_pid = tmp_path / "web.pid"
    worker_pid = tmp_path / "worker.pid"
    web_script = _pid_script(web_pid, "import sys, time; time.sleep(0.5); sys.exit(7)")
    worker_script = _pid_script(
        worker_pid,
        "import time; time.sleep(60)",
        prelude="import signal, sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0));",
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            _driver_code(
                web_script=web_script,
                worker_script=worker_script,
                web_pid=web_pid,
                worker_pid=worker_pid,
            ),
        ],
        cwd=BACKEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        out, err = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
        pytest.fail("runner did not exit after a child failed")
    assert process.returncode == 7, f"stdout={out}\nstderr={err}"
    _wait_for_file(worker_pid)
    _wait_pid_gone(int(worker_pid.read_text(encoding="utf-8")))


def test_s39_runner_integration_forwards_sigterm_gracefully(tmp_path: Path) -> None:
    web_pid = tmp_path / "web.pid"
    worker_pid = tmp_path / "worker.pid"
    body = "import time; time.sleep(60)"
    prelude = "import signal, sys; signal.signal(signal.SIGTERM, lambda *_: sys.exit(0));"
    web_script = _pid_script(web_pid, body, prelude=prelude)
    worker_script = _pid_script(worker_pid, body, prelude=prelude)
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            _driver_code(
                web_script=web_script,
                worker_script=worker_script,
                web_pid=web_pid,
                worker_pid=worker_pid,
            ),
        ],
        cwd=BACKEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _wait_for_file(web_pid)
        _wait_for_file(worker_pid)
        process.send_signal(signal.SIGTERM)
        out, err = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
        pytest.fail("runner did not exit after SIGTERM")
    assert process.returncode == 0, f"stdout={out}\nstderr={err}"
    _wait_pid_gone(int(web_pid.read_text(encoding="utf-8")))
    _wait_pid_gone(int(worker_pid.read_text(encoding="utf-8")))


def test_s39_runner_integration_sigkill_escalation_exits_nonzero(tmp_path: Path) -> None:
    web_pid = tmp_path / "web.pid"
    worker_pid = tmp_path / "worker.pid"
    body = "import time; time.sleep(60)"
    prelude = "import signal; signal.signal(signal.SIGTERM, signal.SIG_IGN);"
    web_script = _pid_script(web_pid, body, prelude=prelude)
    worker_script = _pid_script(worker_pid, body, prelude=prelude)
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            _driver_code(
                web_script=web_script,
                worker_script=worker_script,
                web_pid=web_pid,
                worker_pid=worker_pid,
                grace=0.5,
            ),
        ],
        cwd=BACKEND_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        _wait_for_file(web_pid)
        _wait_for_file(worker_pid)
        process.send_signal(signal.SIGTERM)
        out, err = process.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)
        pytest.fail("runner did not exit after SIGTERM")
    assert process.returncode == 1, f"stdout={out}\nstderr={err}"
    assert "sending SIGKILL" in err
    _wait_pid_gone(int(web_pid.read_text(encoding="utf-8")))
    _wait_pid_gone(int(worker_pid.read_text(encoding="utf-8")))

"""Phase 5 queue/task/heartbeat/token integration tests (ADR 0046).

Runs against real PostgreSQL: Procrastinate schema/migrations, named queue
isolation (default vs imports), enqueue-after-commit, eager execution/retry,
retry/failure path, durable worker heartbeat and id-only plain-token payloads.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, connections, transaction
from django.test import override_settings
from django.utils import timezone
from procrastinate import RetryStrategy
from procrastinate.contrib.django import app as procrastinate_app

import healthcheck
from apps.accounts.models import PasswordResetToken, User
from apps.accounts.tasks import purge_security_events, send_email, send_lockout_notice
from apps.core import tokens
from apps.core.management.commands.worker import Command as WorkerCommand
from apps.core.models import WorkerHeartbeat
from apps.core.tasking import configure_procrastinate_app, enqueue_after_commit, task
from apps.core.tasks import (
    clear_sessions,
    health_task,
    purge_idempotency_keys,
    purge_old_jobs,
    retry_stalled_jobs,
    scheduled_backup,
    verify_latest_backup,
)
from apps.core.worker_heartbeat import LoopLiveness, heartbeat_loop, record_heartbeat
from apps.exports.tasks import (
    generate_project_export,
    generate_revision_files,
    purge_project_exports,
)
from apps.imports.tasks import apply_import_job_retention, process_import_job
from apps.media.models import MediaAsset
from apps.media.tasks import (
    finalize_pending_assets,
    media_audit_report,
    process_asset,
    purge_deleted_assets,
    reject_stale_pending_assets,
    storage_check_report,
    verify_media_report,
)
from apps.ocr.tasks import read_photo, redact_old_results
from apps.projects.models import Invitation, Project, Role
from apps.projects.tasks import note_expired_memberships, send_invitation_email
from apps.projects.tests.helpers import make_project, make_user
from apps.sorting import services as sorting_services
from apps.sorting.models import SortPhoto
from apps.sorting.tasks import read_next, redact_old

pytestmark = pytest.mark.django_db(transaction=True)

BACKEND_DIR = Path(__file__).resolve().parents[2]

_EXECUTIONS: list[str] = []
_RETRY_ATTEMPTS: list[int] = []
_FAIL_ATTEMPTS: list[int] = []


@task(name="tests.queue.default_job", queue="default")
def default_job(value: str) -> str:
    _EXECUTIONS.append(f"default:{value}")
    return value


@task(name="tests.queue.imports_job", queue="imports")
def imports_job(value: str) -> str:
    _EXECUTIONS.append(f"imports:{value}")
    return value


@task(
    name="tests.queue.eager_retry",
    retry=RetryStrategy(max_attempts=2, wait=0),
    pass_context=True,
)
def eager_retry_job(context: Any, marker: str) -> str:
    _RETRY_ATTEMPTS.append(int(context.job.attempts))
    if int(context.job.attempts) < 2:
        raise RuntimeError("retry me")
    return marker


@task(
    name="tests.queue.worker_retry",
    retry=RetryStrategy(max_attempts=2, wait=0),
    pass_context=True,
)
def worker_retry_job(context: Any, marker: str) -> str:
    _RETRY_ATTEMPTS.append(int(context.job.attempts))
    if int(context.job.attempts) < 2:
        raise RuntimeError("retry me")
    return marker


@task(
    name="tests.queue.worker_fail",
    retry=RetryStrategy(max_attempts=1, wait=0),
    pass_context=True,
)
def worker_fail_job(context: Any) -> str:
    _FAIL_ATTEMPTS.append(int(context.job.attempts))
    raise RuntimeError("always fails")


@contextmanager
def _no_periodic() -> Iterator[None]:
    """Prevent the worker's periodic deferrer from scheduling real tasks."""
    registry = procrastinate_app.periodic_registry
    saved = dict(registry.periodic_tasks)
    registry.periodic_tasks.clear()
    try:
        yield
    finally:
        registry.periodic_tasks.clear()
        registry.periodic_tasks.update(saved)


def _run_worker(queues: list[str]) -> None:
    connector = procrastinate_app.connector
    get_worker_connector = getattr(connector, "get_worker_connector", None)
    kwargs = {
        "queues": queues,
        "wait": False,
        "install_signal_handlers": False,
        "listen_notify": False,
        "fetch_job_polling_interval": 0.05,
    }
    with _no_periodic():
        if callable(get_worker_connector):
            with procrastinate_app.replace_connector(get_worker_connector()) as worker_app:
                worker_app.run_worker(**kwargs)
        else:
            procrastinate_app.run_worker(**kwargs)


def _delete_test_jobs(*task_names: str) -> None:
    if not task_names:
        task_names = (
            "tests.queue.default_job",
            "tests.queue.imports_job",
            "tests.queue.worker_retry",
            "tests.queue.worker_fail",
        )
    placeholders = ", ".join(["%s"] * len(task_names))
    with connection.cursor() as cursor:
        cursor.execute(
            f"DELETE FROM procrastinate_jobs WHERE task_name IN ({placeholders})",
            list(task_names),
        )


def _job_rows(task_name: str) -> list[tuple[Any, ...]]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT queue_name, task_name, args, status, attempts "
            "FROM procrastinate_jobs WHERE task_name = %s ORDER BY id",
            [task_name],
        )
        return list(cursor.fetchall())


def test_phase5_queue_register_all_tasks_queues_and_retries() -> None:
    expected = {
        "apps.imports.tasks.process_import_job": ("imports", 2, True),
        "apps.imports.tasks.apply_import_job_retention": ("default", 3, False),
        "apps.media.tasks.process_asset": ("default", 3, True),
        "apps.media.tasks.purge_deleted_assets": ("default", 3, False),
        "apps.media.tasks.reject_stale_pending_assets": ("default", 3, False),
        "apps.media.tasks.finalize_pending_assets": ("default", 3, False),
        "apps.media.tasks.verify_media_report": ("default", 3, False),
        "apps.media.tasks.media_audit_report": ("default", 3, False),
        "apps.media.tasks.storage_check_report": ("default", 3, False),
        "apps.accounts.tasks.send_email": ("default", 5, True),
        "apps.accounts.tasks.send_lockout_notice": ("default", 5, True),
        "apps.accounts.tasks.purge_security_events": ("default", 3, False),
        "apps.core.tasks.health_task": ("default", 0, False),
        "apps.core.tasks.purge_idempotency_keys": ("default", 3, False),
        "apps.core.tasks.scheduled_backup": ("default", 2, False),
        "apps.core.tasks.verify_latest_backup": ("default", 3, False),
        "apps.core.tasks.clear_sessions": ("default", 3, False),
        "apps.core.tasks.retry_stalled_jobs": ("default", 0, False),
        "apps.core.tasks.purge_old_jobs": ("default", 3, False),
        "apps.projects.tasks.send_invitation_email": ("default", 5, True),
        "apps.projects.tasks.note_expired_memberships": ("default", 3, False),
        "apps.exports.tasks.generate_revision_files": ("default", 3, False),
        "apps.exports.tasks.generate_project_export": ("default", 3, False),
        "apps.exports.tasks.purge_project_exports": ("default", 3, False),
        "apps.ocr.tasks.read_photo": ("default", 0, False),
        "apps.ocr.tasks.redact_old_results": ("default", 3, False),
        "apps.sorting.tasks.read_next": ("default", 0, False),
        "apps.sorting.tasks.redact_old": ("default", 3, False),
    }
    tasks = {
        name: wrapped
        for name, wrapped in (
            ("apps.imports.tasks.process_import_job", process_import_job),
            ("apps.imports.tasks.apply_import_job_retention", apply_import_job_retention),
            ("apps.media.tasks.process_asset", process_asset),
            ("apps.media.tasks.purge_deleted_assets", purge_deleted_assets),
            ("apps.media.tasks.reject_stale_pending_assets", reject_stale_pending_assets),
            ("apps.media.tasks.finalize_pending_assets", finalize_pending_assets),
            ("apps.media.tasks.verify_media_report", verify_media_report),
            ("apps.media.tasks.media_audit_report", media_audit_report),
            ("apps.media.tasks.storage_check_report", storage_check_report),
            ("apps.accounts.tasks.send_email", send_email),
            ("apps.accounts.tasks.send_lockout_notice", send_lockout_notice),
            ("apps.accounts.tasks.purge_security_events", purge_security_events),
            ("apps.core.tasks.health_task", health_task),
            ("apps.core.tasks.purge_idempotency_keys", purge_idempotency_keys),
            ("apps.core.tasks.scheduled_backup", scheduled_backup),
            ("apps.core.tasks.verify_latest_backup", verify_latest_backup),
            ("apps.core.tasks.clear_sessions", clear_sessions),
            ("apps.core.tasks.retry_stalled_jobs", retry_stalled_jobs),
            ("apps.core.tasks.purge_old_jobs", purge_old_jobs),
            ("apps.projects.tasks.send_invitation_email", send_invitation_email),
            ("apps.projects.tasks.note_expired_memberships", note_expired_memberships),
            ("apps.exports.tasks.generate_revision_files", generate_revision_files),
            ("apps.exports.tasks.generate_project_export", generate_project_export),
            ("apps.exports.tasks.purge_project_exports", purge_project_exports),
            ("apps.ocr.tasks.read_photo", read_photo),
            ("apps.ocr.tasks.redact_old_results", redact_old_results),
            ("apps.sorting.tasks.read_next", read_next),
            ("apps.sorting.tasks.redact_old", redact_old),
        )
    }
    assert set(tasks) == set(expected)
    for name, (queue, max_attempts, pass_context) in expected.items():
        wrapped = tasks[name]
        assert wrapped.name == name
        assert wrapped.queue == queue, name
        assert wrapped._raw.queue == queue, name
        assert wrapped.max_attempts == max_attempts, name
        assert wrapped.pass_context is pass_context, name
        assert wrapped._raw in procrastinate_app.tasks.values() or name in procrastinate_app.tasks

    # Only the importer job uses the `imports` queue.
    assert [name for name in expected if expected[name][0] == "imports"] == [
        "apps.imports.tasks.process_import_job"
    ]

    periodic = procrastinate_app.periodic_registry.periodic_tasks
    periodic_ids = {key[1] for key in periodic}
    assert periodic_ids == {
        "core-health",
        "purge-idempotency-keys",
        "scheduled-backup",
        "backup-verify-weekly",
        "clearsessions-daily",
        "retry-stalled-jobs",
        "purge-old-jobs",
        "purge-security-events",
        "note-expired-memberships",
        "purge-deleted-assets",
        "purge-project-exports",
        "reject-stale-pending-assets",
        "finalize-pending-assets",
        "verify-media-daily",
        "media-audit-daily",
        "storage-check-hourly",
        "import-job-retention-daily",
        "redact-ocr-results",
        "redact-sort-photos",
    }


def test_phase5_queue_importer_role_clears_periodic_registry() -> None:
    app = SimpleNamespace(
        periodic_registry=SimpleNamespace(periodic_tasks={"a": object(), "b": object()})
    )
    with override_settings(APP_SERVICE_ROLE="importer"):
        configure_procrastinate_app(app)
    assert app.periodic_registry.periodic_tasks == {}
    app = SimpleNamespace(
        periodic_registry=SimpleNamespace(periodic_tasks={"a": object(), "b": object()})
    )
    with override_settings(APP_SERVICE_ROLE="worker"):
        configure_procrastinate_app(app)
    assert set(app.periodic_registry.periodic_tasks) == {"a", "b"}
    with override_settings(APP_SERVICE_ROLE="backend"):
        configure_procrastinate_app(app)
    assert set(app.periodic_registry.periodic_tasks) == {"a", "b"}


def test_phase5_queue_schema_migrate_is_idempotent() -> None:
    tables = set(connections["default"].introspection.table_names())
    assert {
        "procrastinate_jobs",
        "procrastinate_events",
        "procrastinate_periodic_defers",
        "procrastinate_workers",
    } <= tables
    call_command("migrate", verbosity=0, interactive=False)
    call_command("migrate", verbosity=0, interactive=False)
    call_command("migrate", check=True, verbosity=0, interactive=False)
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM django_migrations WHERE app = 'procrastinate'")
        assert cursor.fetchone()[0] > 0


def test_phase5_queue_enqueue_after_commit_and_rollback() -> None:
    _delete_test_jobs("tests.queue.default_job")
    with override_settings(TASK_ALWAYS_EAGER=False):
        with transaction.atomic():
            enqueue_after_commit(default_job, "rolled-back")
            assert _job_rows("tests.queue.default_job") == []
            transaction.set_rollback(True)
        assert _job_rows("tests.queue.default_job") == []
        with transaction.atomic():
            enqueue_after_commit(default_job, "committed")
            assert _job_rows("tests.queue.default_job") == []
        rows = _job_rows("tests.queue.default_job")
        assert len(rows) == 1
        queue_name, task_name, args, status, _attempts = rows[0]
        assert queue_name == "default"
        assert task_name == "tests.queue.default_job"
        payload = args if isinstance(args, dict) else json.loads(args)
        assert payload == {"value": "committed"}
        assert status == "todo"
    _delete_test_jobs("tests.queue.default_job")


def test_phase5_queue_eager_execution_and_retry() -> None:
    _EXECUTIONS.clear()
    _RETRY_ATTEMPTS.clear()
    with override_settings(TASK_ALWAYS_EAGER=True):
        assert default_job.delay("inline") == "inline"
        assert _EXECUTIONS == ["default:inline"]
        enqueue_after_commit(default_job, "inline-commit")
        assert _EXECUTIONS == ["default:inline", "default:inline-commit"]
        assert eager_retry_job.delay(marker="ok") == "ok"
        assert _RETRY_ATTEMPTS == [0, 1, 2]
    # Eager execution does not write queue rows.
    assert _job_rows("tests.queue.default_job") == []


def test_phase5_queue_worker_isolation_real_postgresql() -> None:
    _EXECUTIONS.clear()
    _delete_test_jobs()
    with override_settings(TASK_ALWAYS_EAGER=False):
        default_job.delay("one")
        imports_job.delay("two")
        assert len(_job_rows("tests.queue.default_job")) == 1
        assert len(_job_rows("tests.queue.imports_job")) == 1
        _run_worker(["imports"])
        assert _EXECUTIONS == ["imports:two"]
        # The default-queue job must remain untouched by an imports-only worker.
        default_rows = _job_rows("tests.queue.default_job")
        assert len(default_rows) == 1
        assert default_rows[0][0] == "default"
        assert default_rows[0][3] == "todo"
        _run_worker(["default"])
        assert _EXECUTIONS == ["imports:two", "default:one"]
    _delete_test_jobs()


def test_phase5_queue_worker_retry_and_terminal_failure() -> None:
    _RETRY_ATTEMPTS.clear()
    _FAIL_ATTEMPTS.clear()
    _delete_test_jobs()
    with override_settings(TASK_ALWAYS_EAGER=False):
        worker_retry_job.delay(marker="retry")
        _run_worker(["default"])
        assert _RETRY_ATTEMPTS == [0, 1, 2]
        worker_fail_job.delay()
        _run_worker(["default"])
        assert _FAIL_ATTEMPTS == [0, 1]
        rows = _job_rows("tests.queue.worker_fail")
        assert len(rows) == 1
        assert rows[0][3] == "failed"
        assert rows[0][4] == 2
        assert _job_rows("tests.queue.worker_retry") == []
    _delete_test_jobs()


def test_phase5_queue_token_design_and_id_only_payloads() -> None:
    nonce = tokens.new_token_nonce()
    reset_plain = tokens.derive_email_token(tokens.RESET_TOKEN_PURPOSE, "row-1", nonce)
    invite_plain = tokens.derive_email_token(tokens.INVITATION_TOKEN_PURPOSE, "row-1", nonce)
    assert reset_plain != invite_plain
    assert len(reset_plain) >= 43
    with pytest.raises(ValueError):
        tokens.derive_email_token(tokens.RESET_TOKEN_PURPOSE, "row-1", "")

    # The task functions accept only the row id (plus job context).
    assert list(inspect.signature(send_email.func).parameters) == ["context", "token_id"]
    assert list(inspect.signature(send_invitation_email.func).parameters) == [
        "context",
        "invitation_id",
    ]
    _delete_test_jobs(
        "apps.accounts.tasks.send_email",
        "apps.projects.tasks.send_invitation_email",
    )
    with override_settings(TASK_ALWAYS_EAGER=False):
        send_email.delay("reset-row-id")
        send_invitation_email.delay("invitation-row-id")
        reset_rows = _job_rows("apps.accounts.tasks.send_email")
        invite_rows = _job_rows("apps.projects.tasks.send_invitation_email")
        assert len(reset_rows) == 1 and len(invite_rows) == 1
        reset_payload = reset_rows[0][2]
        invite_payload = invite_rows[0][2]
        if not isinstance(reset_payload, dict):
            reset_payload = json.loads(reset_payload)
        if not isinstance(invite_payload, dict):
            invite_payload = json.loads(invite_payload)
        assert reset_payload == {"token_id": "reset-row-id"}
        assert invite_payload == {"invitation_id": "invitation-row-id"}
        serialized = json.dumps([reset_payload, invite_payload])
        assert reset_plain not in serialized and invite_plain not in serialized
        assert "token" not in reset_payload
    _delete_test_jobs(
        "apps.accounts.tasks.send_email",
        "apps.projects.tasks.send_invitation_email",
    )


def test_phase5_queue_heartbeat_missing_stale_fresh_and_loop(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    WorkerHeartbeat.objects.filter(queue="phase5-test").delete()
    with pytest.raises(CommandError, match="missing"):
        call_command("worker_heartbeat", queue="phase5-test", max_age=900)
    WorkerHeartbeat.objects.create(
        queue="phase5-test",
        last_seen_at=timezone.now() - timezone.timedelta(seconds=1000),
        worker_name="old",
    )
    with pytest.raises(CommandError, match="stale"):
        call_command("worker_heartbeat", queue="phase5-test", max_age=900)
    record_heartbeat("phase5-test", "worker-a")
    call_command("worker_heartbeat", queue="phase5-test", max_age=900)
    assert WorkerHeartbeat.objects.get(queue="phase5-test").worker_name == "worker-a"

    # The daemon loop writes a fresh row and stops promptly when signalled.
    WorkerHeartbeat.objects.filter(queue="phase5-loop").delete()
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    assert not healthcheck.is_beating("phase5-loop", 900)
    stop_event = threading.Event()
    thread = threading.Thread(
        target=heartbeat_loop,
        args=(["phase5-loop"], "loop-worker", stop_event),
        daemon=True,
    )
    thread.start()
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if WorkerHeartbeat.objects.filter(queue="phase5-loop").exists():
            break
        time.sleep(0.05)
    stop_event.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
    row = WorkerHeartbeat.objects.get(queue="phase5-loop")
    assert row.worker_name == "loop-worker"
    assert healthcheck.is_beating("phase5-loop", 900)
    assert (timezone.now() - row.last_seen_at).total_seconds() < 60


def test_phase5_queue_worker_command_runs_requested_queue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, Any]] = []

    def _capture(_app: Any, **kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr("apps.core.management.commands.worker._run_liveness_worker", _capture)
    monkeypatch.setattr(
        "procrastinate.contrib.django.procrastinate_app.current_app",
        SimpleNamespace(connector=object()),
    )
    command = WorkerCommand()
    command.handle(queues=["imports"], concurrency=1, name="importer-test")
    assert len(calls) == 1
    assert calls[0]["queues"] == ["imports"]
    assert calls[0]["concurrency"] == 1
    assert calls[0]["name"] == "importer-test"
    calls.clear()
    command.handle(queues=None, concurrency=2, name="")
    assert calls[0]["queues"] == ["default"]
    assert calls[0]["concurrency"] == 2
    WorkerHeartbeat.objects.filter(queue__in=["imports", "default"]).delete()


def test_phase5_queue_heartbeat_stops_when_loop_liveness_stale() -> None:
    queue = "phase5-liveness"
    WorkerHeartbeat.objects.filter(queue=queue).delete()
    liveness = LoopLiveness(stale_after=0.2)
    liveness.tick()
    stop_event = threading.Event()
    with override_settings(WORKER_HEARTBEAT_INTERVAL_SECONDS=0.1):
        thread = threading.Thread(
            target=heartbeat_loop,
            args=([queue], "liveness-worker", stop_event, liveness),
            daemon=True,
        )
        thread.start()
        try:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if WorkerHeartbeat.objects.filter(queue=queue).exists():
                    break
                time.sleep(0.02)
            assert WorkerHeartbeat.objects.filter(queue=queue).exists()
            # Let the liveness window expire without any loop tick; the
            # heartbeat must stop refreshing.
            time.sleep(0.6)
            stale_at = WorkerHeartbeat.objects.get(queue=queue).last_seen_at
            time.sleep(0.4)
            assert WorkerHeartbeat.objects.get(queue=queue).last_seen_at == stale_at
            # A fresh real loop tick resumes refreshing.
            liveness.tick()
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if WorkerHeartbeat.objects.get(queue=queue).last_seen_at > stale_at:
                    break
                time.sleep(0.05)
            assert WorkerHeartbeat.objects.get(queue=queue).last_seen_at > stale_at
        finally:
            stop_event.set()
            thread.join(timeout=5)
            assert not thread.is_alive()
    WorkerHeartbeat.objects.filter(queue=queue).delete()


def _worker_subprocess_env() -> dict[str, str]:
    db = connection.settings_dict
    user = str(db.get("USER") or "postgres")
    password = str(db.get("PASSWORD") or "postgres")
    host = str(db.get("HOST") or "127.0.0.1")
    port = str(db.get("PORT") or "5432")
    name = str(db.get("NAME") or "")
    env = os.environ.copy()
    python_path = env.get("PYTHONPATH", "")
    env.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.test",
            "DATABASE_URL": f"postgres://{user}:{password}@{host}:{port}/{name}",
            "PYTHONPATH": str(BACKEND_DIR) + (os.pathsep + python_path if python_path else ""),
            "APP_ENV": "test",
            "TASK_ALWAYS_EAGER": "true",
            "WORKER_HEARTBEAT_INTERVAL_SECONDS": "1",
            "WORKER_LOOP_STALE_SECONDS": "5",
            "WORKER_HEARTBEAT_MAX_AGE_SECONDS": "3",
        }
    )
    return env


def test_phase5_queue_real_worker_process_death_makes_heartbeat_stale() -> None:
    queue = f"phase5-death-{uuid.uuid4().hex[:8]}"
    WorkerHeartbeat.objects.filter(queue=queue).delete()
    env = _worker_subprocess_env()
    process = subprocess.Popen(
        [
            sys.executable,
            str(BACKEND_DIR / "manage.py"),
            "worker",
            "--queue",
            queue,
            "--concurrency",
            "1",
            "--name",
            "death-test-worker",
        ],
        cwd=BACKEND_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 30
        row = None
        while time.monotonic() < deadline:
            if process.poll() is not None:
                out, err = process.communicate(timeout=5)
                pytest.fail(
                    f"worker exited early rc={process.returncode}\nstdout={out}\nstderr={err}"
                )
            row = WorkerHeartbeat.objects.filter(queue=queue).first()
            if row is not None:
                break
            time.sleep(0.1)
        assert row is not None, "real worker process never wrote a liveness heartbeat"
        assert row.worker_name == "death-test-worker"
        process.kill()
        process.wait(timeout=10)
        assert process.returncode != 0
        # No ticks after process death: the row ages out and the check exits 1.
        time.sleep(2.0)
        checker = subprocess.run(
            [
                sys.executable,
                str(BACKEND_DIR / "manage.py"),
                "worker_heartbeat",
                "--queue",
                queue,
                "--max-age",
                "1",
            ],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert checker.returncode != 0, checker.stdout + checker.stderr
        assert "stale" in (checker.stdout + checker.stderr)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
        WorkerHeartbeat.objects.filter(queue=queue).delete()


def test_phase5_queue_token_tasks_fail_closed_on_rotation_tamper_and_nonce() -> None:
    from django.utils import timezone as dj_timezone

    user = User.objects.create_user(
        email="phase5-token-task@example.invalid",
        display_name="Token Task",
        password="strong-password-12345",
    )
    project = Project.objects.create(
        name="Phase 5 Token Task Project",
        created_by=user,
    )
    reset_nonce = tokens.new_token_nonce()
    reset_id = uuid.uuid4()
    reset_plain = tokens.derive_email_token(tokens.RESET_TOKEN_PURPOSE, reset_id, reset_nonce)
    reset_token = PasswordResetToken.objects.create(
        id=reset_id,
        user=user,
        token_nonce=reset_nonce,
        token_hash=tokens.token_hash(reset_plain),
        expires_at=dj_timezone.now() + dj_timezone.timedelta(hours=1),
    )
    invitation_id = uuid.uuid4()
    invite_nonce = tokens.new_token_nonce()
    invite_plain = tokens.derive_email_token(
        tokens.INVITATION_TOKEN_PURPOSE, invitation_id, invite_nonce
    )
    invitation = Invitation.objects.create(
        id=invitation_id,
        project=project,
        email="phase5-invitee@example.invalid",
        role=Role.VIEWER,
        token_nonce=invite_nonce,
        token_hash=tokens.token_hash(invite_plain),
        expires_at=dj_timezone.now() + dj_timezone.timedelta(days=1),
        invited_by=user,
    )
    try:
        with override_settings(
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            EMAIL_CONFIGURED=True,
        ):
            mail.outbox.clear()
            assert send_email.delay(str(reset_token.id)) is True
            assert send_invitation_email.delay(str(invitation.id)) is True
            assert len(mail.outbox) == 2
            mail.outbox.clear()
            with override_settings(SECRET_KEY="rotated-phase5-task-key-" + "r" * 40):
                assert send_email.delay(str(reset_token.id)) is False
                assert send_invitation_email.delay(str(invitation.id)) is False
                assert mail.outbox == []
            PasswordResetToken.objects.filter(pk=reset_token.pk).update(
                token_nonce="tampered-reset-nonce"
            )
            Invitation.objects.filter(pk=invitation.pk).update(token_nonce="tampered-invite-nonce")
            assert send_email.delay(str(reset_token.id)) is False
            assert send_invitation_email.delay(str(invitation.id)) is False
            assert mail.outbox == []
            PasswordResetToken.objects.filter(pk=reset_token.pk).update(
                token_nonce=reset_nonce,
                token_hash="0" * 64,
            )
            Invitation.objects.filter(pk=invitation.pk).update(
                token_nonce=invite_nonce,
                token_hash="0" * 64,
            )
            assert send_email.delay(str(reset_token.id)) is False
            assert send_invitation_email.delay(str(invitation.id)) is False
            assert mail.outbox == []
    finally:
        Invitation.objects.filter(pk=invitation.pk).delete()
        PasswordResetToken.objects.filter(pk=reset_token.pk).delete()
        project.delete()
        user.delete()


def test_phase5_queue_stalled_job_recovery_retries_doing_job() -> None:
    _delete_test_jobs("tests.queue.default_job")
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO procrastinate_workers (last_heartbeat) "
            "VALUES (NOW() - INTERVAL '10 minutes') RETURNING id"
        )
        worker_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO procrastinate_jobs "
            "(queue_name, task_name, args, status, worker_id) "
            "VALUES ('default', 'tests.queue.default_job', '{\"value\": \"stalled\"}', "
            "'doing', %s) RETURNING id",
            [worker_id],
        )
        job_id = cursor.fetchone()[0]
        cursor.execute(
            "INSERT INTO procrastinate_events (job_id, type) VALUES (%s, 'started')",
            [job_id],
        )
    result = asyncio.run(retry_stalled_jobs())
    assert result >= 1
    rows = _job_rows("tests.queue.default_job")
    assert len(rows) == 1
    assert rows[0][3] == "todo"
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM procrastinate_jobs WHERE id = %s", [job_id])
        cursor.execute("DELETE FROM procrastinate_workers WHERE id = %s", [worker_id])


def test_phase5_queue_one_reader_works_through_all_photos_to_sort(
    monkeypatch: pytest.MonkeyPatch, settings: Any
) -> None:
    settings.FEATURE_OCR_IMPORT = True
    settings.TASK_ALWAYS_EAGER = False
    name = "apps.sorting.tasks.read_next"
    _delete_test_jobs(name)
    owner = make_user(f"queue-{uuid.uuid4().hex[:8]}@example.com")
    project = make_project(owner)
    for number in range(3):
        asset = MediaAsset.objects.create(
            project=project, kind="photo", status="ready", uploaded_by=owner
        )
        SortPhoto.objects.create(
            project=project, asset=asset, added_by=owner, taken_at=timezone.now(), status="waiting"
        )
        # Every added photo asks for a reader; one waiting in the queue is enough.
        sorting_services._wake_reader()
        assert [row[3] for row in _job_rows(name)] == ["todo"], number
    read: list[Any] = []

    def read_one(photo: SortPhoto) -> None:
        read.append(photo.id)
        SortPhoto.objects.filter(id=photo.id).update(status="read")

    monkeypatch.setattr(sorting_services, "_read_one", read_one)
    _run_worker(["default"])
    assert len(read) == 3
    # Finished jobs are removed, and none is left behind.
    assert _job_rows(name) == []

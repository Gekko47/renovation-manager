"""Phase 0 core bases; Phase 5 worker heartbeat (ADR 0002, ADR 0046)."""

import uuid

from django.db import models


class UUIDModel(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimestampedModel(UUIDModel):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class IdempotencyKey(UUIDModel):
    """Stored 2xx response for an idempotent request (plan 4.2, ADR 0022 A8)."""

    user = models.ForeignKey(
        "accounts.User", on_delete=models.CASCADE, related_name="idempotency_keys"
    )
    key = models.CharField(max_length=100)
    method = models.CharField(max_length=10)
    path = models.CharField(max_length=500)
    request_hash = models.CharField(max_length=64)
    response_status = models.IntegerField()
    response_body = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = "core"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "key", "method", "path"],
                name="uniq_idempotency_user_key_method_path",
            )
        ]
        indexes = [models.Index(fields=["created_at"])]

    def __str__(self) -> str:
        return f"idempotency:{self.method}:{self.path}:{self.key}"


class WorkerHeartbeat(models.Model):
    """Durable per-queue worker liveness row (ADR 0046, Phase 5B)."""

    queue = models.CharField(max_length=64, primary_key=True)
    last_seen_at = models.DateTimeField()
    worker_name = models.CharField(max_length=128, blank=True, default="")

    class Meta:
        app_label = "core"

    def __str__(self) -> str:
        return f"worker-heartbeat:{self.queue}@{self.last_seen_at:%Y-%m-%dT%H:%M:%SZ}"

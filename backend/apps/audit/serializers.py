from typing import Any

from rest_framework import serializers

from apps.audit.models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer[Any]):
    actor_email = serializers.EmailField(source="actor.email", read_only=True, default=None)

    class Meta:
        model = AuditEvent
        fields = [
            "id",
            "project_id",
            "actor",
            "actor_email",
            "event_type",
            "target_type",
            "target_id",
            "metadata",
            "request_id",
            "created_at",
        ]
        read_only_fields = fields

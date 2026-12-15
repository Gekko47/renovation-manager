"""Dashboard serializer (read-only aggregate)."""

from typing import Any

from rest_framework import serializers


class DashboardSerializer(serializers.Serializer[Any]):
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_room = serializers.ListField(child=serializers.DictField())
    recent_audit_events = serializers.ListField(child=serializers.DictField(), required=False)
    upcoming_deliveries = serializers.ListField(child=serializers.DictField(), required=False)

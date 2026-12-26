"""Dashboard serializer (read-only aggregate)."""

from typing import Any

from rest_framework import serializers


class DashboardRoomSerializer(serializers.Serializer[Any]):
    room_id = serializers.UUIDField(allow_null=True)
    room_name = serializers.CharField()
    count = serializers.IntegerField()
    total = serializers.IntegerField()
    decided = serializers.IntegerField()
    needs_decision = serializers.IntegerField()


class DashboardSerializer(serializers.Serializer[Any]):
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_room = DashboardRoomSerializer(many=True)
    recent_audit_events = serializers.ListField(child=serializers.DictField(), required=False)
    upcoming_deliveries = serializers.ListField(child=serializers.DictField(), required=False)

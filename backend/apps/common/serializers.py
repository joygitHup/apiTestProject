"""审计日志序列化。"""
from rest_framework import serializers

from apps.common.models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "username",
            "action",
            "action_code",
            "target_type",
            "target_id",
            "target_name",
            "detail",
            "ip",
            "created_at",
        ]

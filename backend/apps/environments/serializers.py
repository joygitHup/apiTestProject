"""环境序列化：密钥字段默认脱敏。"""
from rest_framework import serializers

from apps.common.crypto import mask_value
from apps.environments.models import Environment, EnvironmentVariable


class EnvironmentVariableSerializer(serializers.ModelSerializer):
    value = serializers.CharField(write_only=True, required=False, allow_blank=True)
    display_value = serializers.SerializerMethodField()

    class Meta:
        model = EnvironmentVariable
        fields = [
            "id",
            "environment",
            "key",
            "scope",
            "is_secret",
            "value",
            "display_value",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["environment", "created_at", "updated_at"]

    def get_display_value(self, obj) -> str:
        if obj.is_secret:
            return mask_value(obj.get_plain_value())
        return obj.value

    def create(self, validated_data):
        raw = validated_data.pop("value", "")
        instance = EnvironmentVariable(**validated_data)
        instance.set_plain_value(raw)
        instance.save()
        return instance

    def update(self, instance, validated_data):
        raw = validated_data.pop("value", None)
        was_secret = instance.is_secret
        for key, value in validated_data.items():
            setattr(instance, key, value)
        if raw is not None:
            instance.set_plain_value(raw)
        elif was_secret != instance.is_secret:
            # 加密标记切换时迁移已有值，避免明文/密文混淆
            plain = instance.get_plain_value() if was_secret else instance.value
            instance.set_plain_value(plain)
        instance.save()
        return instance


class EnvironmentSerializer(serializers.ModelSerializer):
    variables = EnvironmentVariableSerializer(many=True, read_only=True)
    variable_count = serializers.IntegerField(source="variables.count", read_only=True)
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = Environment
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "label",
            "base_url",
            "timeout",
            "verify_ssl",
            "auth_type",
            "default_headers",
            "description",
            "is_active",
            "variable_count",
            "variables",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

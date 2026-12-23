"""接口定义序列化。"""
from rest_framework import serializers

from apps.apis.models import ApiDefinition, MockRule


class ApiDefinitionSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = ApiDefinition
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "method",
            "path",
            "group",
            "tags",
            "status",
            "description",
            "headers",
            "query_params",
            "body_template",
            "auth_type",
            "source",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["source", "created_at", "updated_at"]

    def validate_path(self, value):
        if not value.startswith("/"):
            raise serializers.ValidationError("请求路径需以 / 开头")
        return value


class MockRuleSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = MockRule
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "method",
            "path",
            "match_type",
            "status_code",
            "headers",
            "body",
            "delay_ms",
            "priority",
            "enabled",
            "description",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate_path(self, value):
        if not value.startswith("/"):
            raise serializers.ValidationError("匹配路径需以 / 开头")
        return value

    def validate_status_code(self, value):
        if not 100 <= int(value) <= 599:
            raise serializers.ValidationError("状态码需在 100-599 之间")
        return value

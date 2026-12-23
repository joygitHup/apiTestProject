"""项目序列化。"""
from rest_framework import serializers

from apps.accounts.serializers import UserBriefSerializer
from apps.projects.models import Project, ProjectMember


class ProjectMemberSerializer(serializers.ModelSerializer):
    user_detail = UserBriefSerializer(source="user", read_only=True)

    class Meta:
        model = ProjectMember
        fields = ["id", "project", "user", "user_detail", "role", "joined_at"]
        read_only_fields = ["project", "joined_at"]


class ProjectSerializer(serializers.ModelSerializer):
    owner_detail = UserBriefSerializer(source="owner", read_only=True)
    api_count = serializers.IntegerField(read_only=True, default=0)
    case_count = serializers.IntegerField(read_only=True, default=0)
    member_count = serializers.IntegerField(read_only=True, default=0)
    environment_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "code",
            "description",
            "status",
            "owner",
            "owner_detail",
            "api_count",
            "case_count",
            "member_count",
            "environment_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["owner", "created_at", "updated_at"]

    def validate_code(self, value):
        if not value:
            raise serializers.ValidationError("项目编码不能为空")
        return value

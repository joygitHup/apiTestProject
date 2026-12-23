"""账号与角色序列化。"""
import secrets
from datetime import timedelta

from rest_framework import serializers
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.accounts.capabilities import validate_permissions
from apps.accounts.models import Role, User
from apps.common.exceptions import AccountLocked
from apps.common.security import (
    clear_login_failures,
    client_ip,
    lock_remaining,
    register_login_failure,
    revoke_user_tokens,
    session_hours,
    validate_password_policy,
)


class RoleSerializer(serializers.ModelSerializer):
    user_count = serializers.IntegerField(source="users.count", read_only=True)

    class Meta:
        model = Role
        fields = [
            "id",
            "code",
            "name",
            "description",
            "permissions",
            "is_system",
            "user_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["is_system", "created_at", "updated_at"]

    def validate_permissions(self, value):
        try:
            return validate_permissions(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class UserBriefSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "name", "display_name", "email", "avatar"]


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    role_name = serializers.CharField(source="role.name", read_only=True)
    role_code = serializers.CharField(source="role.code", read_only=True)
    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "name",
            "display_name",
            "email",
            "phone",
            "avatar",
            "role",
            "role_name",
            "role_code",
            "is_active",
            "is_staff",
            "last_active_at",
            "date_joined",
            "password",
        ]
        read_only_fields = ["last_active_at", "date_joined", "is_staff"]

    def validate_password(self, value):
        if value:
            validate_password_policy(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", "")
        user = User(**validated_data)
        user.set_password(password or secrets.token_urlsafe(12))
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", "")
        for key, value in validated_data.items():
            setattr(instance, key, value)
        if password:
            instance.set_password(password)
        instance.save()
        if password or validated_data.get("is_active") is False:
            revoke_user_tokens(instance)
        return instance


class ProfileSerializer(UserSerializer):
    permissions = serializers.ListField(source="permissions_list", read_only=True)
    is_platform_admin = serializers.BooleanField(read_only=True)

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["permissions", "is_platform_admin"]


class LoginSerializer(TokenObtainPairSerializer):
    """登录返回 JWT + 用户信息与能力列表。"""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["username"] = user.username
        token["name"] = user.display_name
        token["role"] = user.role.code if user.role else None
        # 会话有效期由系统设置控制（默认 8 小时）
        token.set_exp(lifetime=timedelta(hours=session_hours()))
        return token

    def validate(self, attrs):
        request = self.context.get("request")
        username = attrs.get("username") or ""
        ip = client_ip(request) if request is not None else ""
        remaining = lock_remaining(username, ip)
        if remaining:
            raise AccountLocked(f"登录失败次数过多，账号已锁定，请 {remaining} 秒后再试")
        try:
            data = super().validate(attrs)
        except AuthenticationFailed:
            left = register_login_failure(username, ip)
            if left <= 0:
                raise AccountLocked("登录失败次数过多，账号已被临时锁定，请稍后再试")
            raise
        clear_login_failures(username, ip)
        data["user"] = ProfileSerializer(self.user).data
        return data

"""账号相关接口。"""
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from apps.accounts.models import Role, User
from apps.accounts.serializers import (
    LoginSerializer,
    ProfileSerializer,
    RoleSerializer,
    UserSerializer,
)
from apps.common.security import revoke_user_tokens, validate_password_policy
from apps.common.viewset import BaseModelViewSet


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer


class LogoutView(APIView):
    """登出：拉黑当前 refresh 令牌，防止被继续刷新使用。"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh = (request.data or {}).get("refresh") or ""
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass
        return Response({"message": "已退出登录"})


class MeView(APIView):
    """当前登录用户资料与能力。"""

    permission_classes = [IsAuthenticated]

    # 个人中心仅开放这些字段，避免通过资料接口提权
    editable_fields = {"name", "email", "phone", "avatar"}

    def get(self, request):
        request.user.last_active_at = timezone.now()
        request.user.save(update_fields=["last_active_at"])
        return Response(ProfileSerializer(request.user).data)

    def patch(self, request):
        payload = {
            key: value
            for key, value in (request.data or {}).items()
            if key in self.editable_fields
        }
        serializer = ProfileSerializer(request.user, data=payload, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    """当前登录用户自助修改密码（需校验原密码）。"""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        payload = request.data or {}
        old_password = payload.get("old_password") or ""
        new_password = payload.get("new_password") or ""
        confirm_password = payload.get("confirm_password")

        if not request.user.check_password(old_password):
            return Response(
                {"message": "原密码不正确"}, status=status.HTTP_400_BAD_REQUEST
            )
        if not new_password:
            return Response(
                {"message": "请输入新密码"}, status=status.HTTP_400_BAD_REQUEST
            )
        if confirm_password is not None and confirm_password != new_password:
            return Response(
                {"message": "两次输入的新密码不一致"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_password_policy(new_password, request.user)
        except DjangoValidationError as exc:
            return Response(
                {"message": "；".join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.set_password(new_password)
        request.user.save(update_fields=["password"])
        revoke_user_tokens(request.user)
        return Response({"message": "密码已更新，请使用新密码重新登录"})


class UserViewSet(BaseModelViewSet):
    queryset = User.objects.select_related("role").order_by("id")
    serializer_class = UserSerializer
    capability_namespace = "user"
    search_fields = ["username", "name", "email", "phone"]
    filterset_fields = ["role", "is_active"]
    ordering_fields = ["id", "date_joined", "last_active_at"]

    def get_required_capability(self) -> str:
        if self.action == "reset_password":
            return "user:write"
        return super().get_required_capability()

    def perform_update(self, serializer):
        if (
            serializer.instance.pk == self.request.user.pk
            and serializer.validated_data.get("is_active") is False
        ):
            raise ValidationError("不能禁用当前登录账号")
        super().perform_update(serializer)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        """管理员重置成员密码。"""
        user = self.get_object()
        password = request.data.get("password") or ""
        if not password:
            return Response(
                {"message": "请输入新密码"}, status=status.HTTP_400_BAD_REQUEST
            )
        try:
            validate_password_policy(password, user)
        except DjangoValidationError as exc:
            return Response(
                {"message": "；".join(exc.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user.set_password(password)
        user.save(update_fields=["password"])
        revoke_user_tokens(user)
        self.log_action(
            action="重置成员密码",
            action_code="update",
            instance=user,
        )
        return Response({"message": "密码已重置"})

    def perform_destroy(self, instance):
        if instance.pk == self.request.user.pk:
            raise ValidationError("不能删除当前登录账号")
        super().perform_destroy(instance)


class RoleViewSet(BaseModelViewSet):
    """角色管理：能力码校验与角色权限矩阵，读写均需对应能力。"""

    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    capability_namespace = "role"
    search_fields = ["code", "name", "description"]
    ordering_fields = ["id", "created_at"]

    @action(detail=False, methods=["get"], url_path="capabilities")
    def capabilities(self, request):
        """能力码清单，供角色权限矩阵渲染。"""
        from apps.accounts.capabilities import CAPABILITY_GROUPS, WILDCARD

        return Response({"groups": CAPABILITY_GROUPS, "wildcard": WILDCARD})

    def perform_update(self, serializer):
        role = serializer.instance
        if role.code == "admin" and "permissions" in serializer.validated_data:
            raise ValidationError("管理员角色的权限不可修改")
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        if instance.is_system:
            raise ValidationError("系统内置角色不可删除")
        if instance.users.exists():
            raise ValidationError("该角色下仍有成员，请先调整成员角色")
        super().perform_destroy(instance)

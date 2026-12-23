"""RBAC 能力校验。"""
from rest_framework.permissions import BasePermission


def capability_matches(granted: list[str] | None, required: str) -> bool:
    """支持通配：* / 资源:*"""
    if not required:
        return True
    for permission in granted or []:
        permission = str(permission).strip()
        if permission == "*" or permission == required:
            return True
        if permission.endswith(":*") and required.startswith(permission[:-1]):
            return True
    return False


class CapabilityPermission(BasePermission):
    message = "当前角色无权限执行该操作"

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated):
            return False
        required = None
        if hasattr(view, "get_required_capability"):
            required = view.get_required_capability()
        if not required:
            return True
        return user.has_capability(required)


class IsPlatformAdmin(BasePermission):
    message = "仅平台管理员可执行该操作"

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_platform_admin)

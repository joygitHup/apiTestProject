"""通用 ViewSet：RBAC 能力校验 + 项目隔离 + 操作审计。"""
from __future__ import annotations

import logging

from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from apps.common.models import AuditLog
from apps.common.pagination import StandardPagination
from apps.common.permissions import CapabilityPermission

logger = logging.getLogger(__name__)


class AuditMixin:
    """操作审计能力，可被 ModelViewSet / ReadOnlyModelViewSet 复用。"""

    audit_enabled = True

    def _client_ip(self) -> str | None:
        forwarded = self.request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return self.request.META.get("REMOTE_ADDR")

    def log_action(
        self,
        action: str,
        action_code: str = "",
        instance=None,
        target_name: str = "",
        detail: dict | None = None,
        target_type: str = "",
    ) -> None:
        if not self.audit_enabled:
            return
        user = getattr(self.request, "user", None)
        if not (user and user.is_authenticated):
            return
        try:
            if instance is not None:
                target_type = target_type or instance._meta.model_name
                target_id = str(getattr(instance, "pk", "") or "")
                target_name = target_name or str(instance)
            else:
                target_id = ""
            AuditLog.objects.create(
                user=user,
                username=user.username,
                action=action,
                action_code=action_code,
                target_type=target_type,
                target_id=target_id,
                target_name=target_name[:255],
                detail=detail or {},
                ip=self._client_ip(),
            )
        except Exception:  # 审计失败不影响业务
            logger.exception("写入审计日志失败")


class BaseModelViewSet(AuditMixin, ModelViewSet):
    permission_classes = [IsAuthenticated, CapabilityPermission]
    pagination_class = StandardPagination

    # 由子类声明，如 capability_namespace = "case"
    capability_namespace = "platform"
    write_actions = {"create", "update", "partial_update", "destroy"}
    action_capabilities: dict[str, str] = {}
    # 若模型带 project 外键，自动按项目成员隔离
    project_field: str | None = None

    def get_required_capability(self) -> str | None:
        if self.action in self.action_capabilities:
            return self.action_capabilities[self.action]
        suffix = "write" if self.action in self.write_actions else "read"
        if not self.capability_namespace:
            return None
        return f"{self.capability_namespace}:{suffix}"

    def get_queryset(self):
        queryset = super().get_queryset()
        return self.scope_queryset(queryset)

    def filter_queryset(self, queryset):
        """搜索与筛选仅作用于列表，避免详情类动作被查询参数过滤后 404。"""
        if self.action == "list":
            return super().filter_queryset(queryset)
        return queryset

    def scope_queryset(self, queryset):
        if not self.project_field:
            return queryset
        user = self.request.user
        if user.is_platform_admin:
            return queryset
        from apps.projects.models import ProjectMember

        project_ids = ProjectMember.objects.filter(user=user).values_list(
            "project_id", flat=True
        )
        return queryset.filter(**{f"{self.project_field}_id__in": project_ids})

    def assert_project_writable(self, project) -> None:
        """非管理员写项目数据时，需为项目成员且项目角色不是只读。"""
        if not self.project_field or project is None:
            return
        project_id = getattr(project, "pk", project)
        if not project_id:
            return
        user = self.request.user
        if user.is_platform_admin:
            return
        from apps.projects.models import ProjectMember

        member = ProjectMember.objects.filter(
            project_id=project_id, user=user
        ).only("role").first()
        if member is None:
            raise PermissionDenied("无权操作该项目的数据")
        if member.role == ProjectMember.Role.VIEWER:
            raise PermissionDenied("只读项目成员无权修改数据")

    def perform_create(self, serializer):
        self.assert_project_writable(serializer.validated_data.get(self.project_field))
        instance = serializer.save()
        self.log_action(
            action=f"创建{instance._meta.verbose_name}",
            action_code="create",
            instance=instance,
        )

    def perform_update(self, serializer):
        if self.project_field:
            self.assert_project_writable(
                getattr(serializer.instance, self.project_field, None)
            )
        instance = serializer.save()
        self.log_action(
            action=f"修改{instance._meta.verbose_name}",
            action_code="update",
            instance=instance,
        )

    def perform_destroy(self, instance):
        if self.project_field:
            self.assert_project_writable(
                getattr(instance, self.project_field, None)
            )
        target = str(instance)
        model_name = instance._meta.model_name
        verbose = instance._meta.verbose_name
        target_id = instance.pk
        instance.delete()
        self.log_action(
            action=f"删除{verbose}",
            action_code="delete",
            target_type=model_name,
            target_name=target,
            detail={"id": str(target_id)},
        )

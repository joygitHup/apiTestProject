"""账号、角色与 RBAC 能力。"""
from django.contrib.auth.models import AbstractUser
from django.db import models

from apps.common.models import TimeStampedModel
from apps.common.permissions import capability_matches


class Role(TimeStampedModel):
    """平台角色，permissions 为能力码列表，支持 * 与 资源:* 通配。"""

    code = models.CharField("角色编码", max_length=32, unique=True)
    name = models.CharField("角色名称", max_length=64)
    description = models.CharField("说明", max_length=255, blank=True)
    permissions = models.JSONField("能力码", default=list, blank=True)
    is_system = models.BooleanField("系统内置", default=False)

    class Meta:
        db_table = "role"
        verbose_name = "角色"
        verbose_name_plural = verbose_name
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name


class User(AbstractUser):
    """平台用户，角色决定功能权限，项目成员关系决定数据范围。"""

    name = models.CharField("姓名", max_length=64, blank=True)
    phone = models.CharField("手机号", max_length=20, blank=True)
    avatar = models.CharField("头像", max_length=255, blank=True)
    role = models.ForeignKey(
        Role,
        verbose_name="角色",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="users",
    )
    last_active_at = models.DateTimeField("最近活跃", null=True, blank=True)
    # 统一身份认证绑定信息：external_id 存 IdP 的 sub（工号/登录名）
    external_provider = models.CharField("外部身份来源", max_length=32, blank=True)
    external_id = models.CharField("外部身份标识", max_length=128, blank=True)
    sso_bound_at = models.DateTimeField("绑定时间", null=True, blank=True)

    class Meta:
        db_table = "platform_user"
        verbose_name = "用户"
        verbose_name_plural = verbose_name
        constraints = [
            models.UniqueConstraint(
                fields=["external_provider", "external_id"],
                condition=models.Q(external_id__gt=""),
                name="uniq_user_external_identity",
            )
        ]

    @property
    def display_name(self) -> str:
        return self.name or self.username

    @property
    def is_platform_admin(self) -> bool:
        return bool(
            self.is_superuser or (self.role and self.role.code == "admin")
        )

    @property
    def permissions_list(self) -> list[str]:
        return list(self.role.permissions) if self.role else []

    def has_capability(self, capability: str) -> bool:
        if self.is_superuser:
            return True
        if not self.is_active:
            return False
        if not self.role:
            return False
        return capability_matches(self.role.permissions, capability)

"""项目与项目成员。"""
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class Project(TimeStampedModel):
    """测试项目，接口/用例/数据在项目内隔离。"""

    class Status(models.TextChoices):
        ACTIVE = "active", "活跃"
        ARCHIVED = "archived", "已归档"

    name = models.CharField("项目名称", max_length=128)
    code = models.CharField("项目编码", max_length=64, unique=True)
    description = models.CharField("描述", max_length=255, blank=True)
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="负责人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_projects",
    )

    class Meta:
        db_table = "project"
        verbose_name = "项目"
        verbose_name_plural = verbose_name
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name


class ProjectMember(models.Model):
    """项目成员关系，决定非管理员的可见数据范围。"""

    class Role(models.TextChoices):
        OWNER = "owner", "负责人"
        MAINTAINER = "maintainer", "维护者"
        MEMBER = "member", "成员"
        VIEWER = "viewer", "只读"

    project = models.ForeignKey(
        Project, verbose_name="项目", on_delete=models.CASCADE, related_name="members"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="成员",
        on_delete=models.CASCADE,
        related_name="project_memberships",
    )
    role = models.CharField(
        "项目角色", max_length=16, choices=Role.choices, default=Role.MEMBER
    )
    joined_at = models.DateTimeField("加入时间", auto_now_add=True)

    class Meta:
        db_table = "project_member"
        verbose_name = "项目成员"
        verbose_name_plural = verbose_name
        unique_together = [("project", "user")]
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.project.name} - {self.user.display_name}"

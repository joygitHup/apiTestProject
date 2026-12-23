"""公共基础模型。"""
from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """统一维护创建/更新时间。"""

    created_at = models.DateTimeField("创建时间", auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        abstract = True


class SystemSetting(TimeStampedModel):
    """平台级配置（执行参数、安全策略等），值为 JSON。"""

    key = models.CharField("配置项", max_length=64, unique=True)
    value = models.JSONField("配置值", default=dict, blank=True)
    description = models.CharField("说明", max_length=255, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="更新人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        db_table = "system_setting"
        verbose_name = "系统设置"
        verbose_name_plural = verbose_name
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class AuditLog(models.Model):
    """操作审计日志。"""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="操作人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="audit_logs",
    )
    username = models.CharField("操作人账号", max_length=64, blank=True)
    action = models.CharField("操作", max_length=64)
    action_code = models.CharField("操作类型", max_length=32, blank=True)
    target_type = models.CharField("对象类型", max_length=64, blank=True)
    target_id = models.CharField("对象ID", max_length=64, blank=True)
    target_name = models.CharField("对象名称", max_length=255, blank=True)
    detail = models.JSONField("详情", default=dict, blank=True)
    ip = models.GenericIPAddressField("IP", null=True, blank=True)
    created_at = models.DateTimeField("时间", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "audit_log"
        verbose_name = "审计日志"
        verbose_name_plural = verbose_name
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["target_type", "target_id"])]

    def __str__(self) -> str:
        return f"{self.username} {self.action}"

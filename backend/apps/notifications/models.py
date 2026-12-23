"""通知渠道配置。"""
from django.db import models

from apps.common.models import TimeStampedModel


class NotificationChannel(TimeStampedModel):
    class Type(models.TextChoices):
        WECHAT_WORK = "wechat_work", "企业微信"
        DINGTALK = "dingtalk", "钉钉"
        EMAIL = "email", "邮件"
        WEBHOOK = "webhook", "Webhook"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="notification_channels",
        help_text="为空表示平台级全局渠道",
    )
    type = models.CharField("渠道类型", max_length=16, choices=Type.choices)
    name = models.CharField("渠道名称", max_length=64)
    target = models.CharField("接收目标", max_length=255, blank=True)
    webhook_url = models.URLField("Webhook 地址", max_length=512, blank=True)
    enabled = models.BooleanField("启用", default=True)
    events = models.JSONField("触发事件", default=list, blank=True)
    template = models.TextField(
        "消息模板",
        blank=True,
        help_text="支持 {name} {code} {status} {total} {passed} {failed} {pass_rate} "
        "{duration} {environment} {owner} 占位符，留空使用默认模板",
    )
    mention_owner = models.BooleanField("提醒项目负责人", default=True)

    class Meta:
        db_table = "notification_channel"
        verbose_name = "通知渠道"
        verbose_name_plural = verbose_name
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name

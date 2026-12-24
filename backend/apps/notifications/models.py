"""通知渠道配置与发送记录。"""
from django.conf import settings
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
    trigger_filter = models.JSONField(
        "允许的触发方式",
        default=list,
        blank=True,
        help_text="为空表示不限制；可选 manual/cron/ci，例如定时执行频繁时可只保留 cron",
    )
    min_interval_minutes = models.PositiveIntegerField(
        "最短发送间隔(分钟)",
        default=0,
        help_text="0 表示不限制；同一渠道在该时间窗口内只发送一条，用于失败刷屏时降频",
    )

    class Meta:
        db_table = "notification_channel"
        verbose_name = "通知渠道"
        verbose_name_plural = verbose_name
        ordering = ["id"]

    def __str__(self) -> str:
        return self.name


class NotificationLog(models.Model):
    """通知发送记录：区分自动派发与手动发送，便于追溯谁在何时发给了谁。"""

    class Trigger(models.TextChoices):
        AUTO = "auto", "自动"
        MANUAL = "manual", "手动"

    class Status(models.TextChoices):
        SUCCESS = "success", "成功"
        FAILED = "failed", "失败"

    run = models.ForeignKey(
        "executions.TestRun",
        verbose_name="执行记录",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="notification_logs",
    )
    channel = models.ForeignKey(
        NotificationChannel,
        verbose_name="通知渠道",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="logs",
    )
    channel_name = models.CharField("渠道名称", max_length=64, blank=True)
    recipients = models.TextField("收件人", blank=True)
    subject = models.CharField("标题", max_length=255, blank=True)
    status = models.CharField(
        "发送状态", max_length=16, choices=Status.choices, default=Status.SUCCESS
    )
    trigger = models.CharField(
        "触发方式", max_length=16, choices=Trigger.choices, default=Trigger.AUTO
    )
    attachment = models.CharField("附件", max_length=128, blank=True)
    error_message = models.TextField("错误信息", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="操作人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField("发送时间", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "notification_log"
        verbose_name = "通知发送记录"
        verbose_name_plural = verbose_name
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["run", "created_at"])]

    def __str__(self) -> str:
        return f"{self.run_id or '-'} {self.status}"

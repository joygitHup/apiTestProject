"""环境与变量：敏感值使用 AES 加密落库。"""
from django.db import models

from apps.common.crypto import decrypt_text, encrypt_text
from apps.common.models import TimeStampedModel
from apps.projects.models import Project


class Environment(TimeStampedModel):
    """执行环境，缓存到 Redis 供执行引擎注入。"""

    class AuthType(models.TextChoices):
        NONE = "none", "无"
        BEARER = "bearer", "Bearer Token"
        BASIC = "basic", "Basic Auth"
        API_KEY = "api_key", "API Key"
        OAUTH2 = "oauth2", "OAuth 2.0"

    project = models.ForeignKey(
        Project, verbose_name="项目", on_delete=models.CASCADE, related_name="environments"
    )
    name = models.CharField("环境标识", max_length=64)
    label = models.CharField("显示名称", max_length=64, blank=True)
    base_url = models.CharField("Base URL", max_length=512)
    timeout = models.PositiveIntegerField("超时时间(秒)", default=30)
    verify_ssl = models.BooleanField("校验 SSL", default=True)
    auth_type = models.CharField(
        "鉴权方式", max_length=16, choices=AuthType.choices, default=AuthType.NONE
    )
    default_headers = models.JSONField("默认请求头", default=dict, blank=True)
    description = models.CharField("描述", max_length=255, blank=True)
    is_active = models.BooleanField("启用", default=True)

    class Meta:
        db_table = "environment"
        verbose_name = "环境"
        verbose_name_plural = verbose_name
        unique_together = [("project", "name")]
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.name} ({self.project.name})"


class EnvironmentVariable(TimeStampedModel):
    """环境变量；is_secret=True 时仅保存 AES 密文，接口默认脱敏。"""

    environment = models.ForeignKey(
        Environment,
        verbose_name="环境",
        on_delete=models.CASCADE,
        related_name="variables",
    )
    key = models.CharField("变量名", max_length=128)
    scope = models.CharField("作用域", max_length=32, default="全局")
    is_secret = models.BooleanField("加密", default=False)
    value = models.TextField("变量值", blank=True)
    value_encrypted = models.TextField("加密值", blank=True)
    description = models.CharField("说明", max_length=255, blank=True)

    class Meta:
        db_table = "environment_variable"
        verbose_name = "环境变量"
        verbose_name_plural = verbose_name
        unique_together = [("environment", "key")]
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.key}"

    def set_plain_value(self, raw: str) -> None:
        raw = "" if raw is None else str(raw)
        if self.is_secret:
            self.value = ""
            self.value_encrypted = encrypt_text(raw)
        else:
            self.value = raw
            self.value_encrypted = ""

    def get_plain_value(self) -> str:
        if self.is_secret:
            try:
                return decrypt_text(self.value_encrypted)
            except Exception:
                return ""
        return self.value

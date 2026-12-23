"""接口定义（支持手工维护与 Swagger 导入）。"""
from django.db import models

from apps.common.models import TimeStampedModel


class ApiDefinition(TimeStampedModel):
    class Method(models.TextChoices):
        GET = "GET", "GET"
        POST = "POST", "POST"
        PUT = "PUT", "PUT"
        PATCH = "PATCH", "PATCH"
        DELETE = "DELETE", "DELETE"
        HEAD = "HEAD", "HEAD"
        OPTIONS = "OPTIONS", "OPTIONS"

    class Status(models.TextChoices):
        ACTIVE = "active", "启用"
        DEPRECATED = "deprecated", "已废弃"

    class Source(models.TextChoices):
        MANUAL = "manual", "手工创建"
        SWAGGER = "swagger", "Swagger 导入"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="apis",
    )
    name = models.CharField("接口名称", max_length=128)
    method = models.CharField("请求方法", max_length=8, choices=Method.choices)
    path = models.CharField("请求路径", max_length=512)
    group = models.CharField("所属分组", max_length=64, default="默认分组")
    tags = models.JSONField("标签", default=list, blank=True)
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    description = models.CharField("描述", max_length=255, blank=True)
    headers = models.JSONField("默认请求头", default=dict, blank=True)
    query_params = models.JSONField("默认查询参数", default=dict, blank=True)
    body_template = models.JSONField("请求体模板", default=dict, blank=True)
    auth_type = models.CharField("鉴权方式", max_length=32, default="inherit")
    source = models.CharField(
        "来源", max_length=16, choices=Source.choices, default=Source.MANUAL
    )

    class Meta:
        db_table = "api_definition"
        verbose_name = "接口定义"
        verbose_name_plural = verbose_name
        unique_together = [("project", "method", "path")]
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["project", "group"])]

    def __str__(self) -> str:
        return f"{self.method} {self.path}"


class MockRule(TimeStampedModel):
    """项目级 Mock 规则：供测试期替代未就绪的依赖服务。"""

    class Match(models.TextChoices):
        EXACT = "exact", "精确匹配"
        PREFIX = "prefix", "前缀匹配"
        REGEX = "regex", "正则匹配"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="mock_rules",
    )
    name = models.CharField("规则名称", max_length=128)
    method = models.CharField(
        "请求方法",
        max_length=8,
        choices=ApiDefinition.Method.choices,
        default=ApiDefinition.Method.GET,
    )
    path = models.CharField("匹配路径", max_length=512)
    match_type = models.CharField(
        "匹配方式", max_length=16, choices=Match.choices, default=Match.EXACT
    )
    status_code = models.PositiveIntegerField("响应状态码", default=200)
    headers = models.JSONField("响应头", default=dict, blank=True)
    body = models.JSONField("响应体", default=dict, blank=True)
    delay_ms = models.PositiveIntegerField("延迟(ms)", default=0)
    priority = models.PositiveIntegerField("优先级", default=100)
    enabled = models.BooleanField("启用", default=True)
    description = models.CharField("说明", max_length=255, blank=True)

    class Meta:
        db_table = "mock_rule"
        verbose_name = "Mock 规则"
        verbose_name_plural = verbose_name
        ordering = ["-priority", "id"]
        indexes = [models.Index(fields=["project", "enabled"])]

    def __str__(self) -> str:
        return f"{self.method} {self.path}"

    def matches(self, method: str, path: str) -> bool:
        if (self.method or "").upper() != (method or "").upper():
            return False
        if self.match_type == self.Match.PREFIX:
            return path.startswith(self.path)
        if self.match_type == self.Match.REGEX:
            import re

            try:
                return bool(re.fullmatch(self.path, path))
            except re.error:
                return False
        return path == self.path

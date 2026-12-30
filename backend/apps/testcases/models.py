"""测试用例：JSON AST 零代码编排 + 可选代码模式。"""
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class TestCase(TimeStampedModel):
    """steps 为 JSON AST（接口请求 + 提取 + 断言），code 为可选代码模式。"""

    class Priority(models.TextChoices):
        P0 = "P0", "P0"
        P1 = "P1", "P1"
        P2 = "P2", "P2"
        P3 = "P3", "P3"

    class Status(models.TextChoices):
        ACTIVE = "active", "启用"
        DISABLED = "disabled", "禁用"

    class Kind(models.TextChoices):
        API = "api", "接口用例"
        UI = "ui", "UI 用例"

    class Mode(models.TextChoices):
        AST = "ast", "可视化编排"
        CODE = "code", "代码模式"

    class ReviewStatus(models.TextChoices):
        PENDING = "pending", "待评审"
        APPROVED = "approved", "已通过"
        REJECTED = "rejected", "需修改"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="testcases",
    )
    name = models.CharField("用例名称", max_length=128)
    module = models.CharField("所属模块", max_length=64, default="默认模块")
    priority = models.CharField(
        "优先级", max_length=4, choices=Priority.choices, default=Priority.P1
    )
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.ACTIVE
    )
    tags = models.JSONField("标签", default=list, blank=True)
    description = models.CharField("描述", max_length=255, blank=True)
    kind = models.CharField(
        "用例类型", max_length=8, choices=Kind.choices, default=Kind.API, db_index=True
    )
    mode = models.CharField("模式", max_length=8, choices=Mode.choices, default=Mode.AST)
    # UI 用例执行参数：browsers/viewport/headless/base_url 等，接口用例留空
    ui_config = models.JSONField("UI 配置", default=dict, blank=True)
    steps = models.JSONField("步骤 AST", default=list, blank=True)
    setup_steps = models.JSONField("前置步骤", default=list, blank=True)
    teardown_steps = models.JSONField("后置步骤", default=list, blank=True)
    variables = models.JSONField("用例变量", default=dict, blank=True)
    code = models.TextField("代码", blank=True)
    data_set = models.ForeignKey(
        "datasets.DataSet",
        verbose_name="绑定数据集",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="testcases",
    )
    data_driven = models.BooleanField("数据驱动", default=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="维护人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_cases",
    )
    version = models.PositiveIntegerField("版本", default=1)
    review_status = models.CharField(
        "评审状态",
        max_length=16,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="评审人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="reviewed_cases",
    )
    reviewed_at = models.DateTimeField("评审时间", null=True, blank=True)
    review_remark = models.CharField("评审意见", max_length=255, blank=True)
    last_run_at = models.DateTimeField("最近执行", null=True, blank=True)
    last_status = models.CharField("最近结果", max_length=16, blank=True)
    last_pass_rate = models.FloatField("最近通过率", null=True, blank=True)

    class Meta:
        db_table = "test_case"
        verbose_name = "测试用例"
        verbose_name_plural = verbose_name
        unique_together = [("project", "name")]
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["project", "module"])]

    def __str__(self) -> str:
        return self.name

    @property
    def step_count(self) -> int:
        return len(self.steps or [])

"""测试套件：用例集合、执行策略与定时调度。"""
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class TestSuite(TimeStampedModel):
    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="suites",
    )
    name = models.CharField("套件名称", max_length=128)
    description = models.CharField("描述", max_length=255, blank=True)
    environment = models.ForeignKey(
        "environments.Environment",
        verbose_name="默认环境",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="suites",
    )
    schedule_cron = models.CharField("定时表达式", max_length=64, blank=True)
    enabled = models.BooleanField("启用", default=True)
    is_parallel = models.BooleanField("并行执行", default=True)
    max_parallel = models.PositiveIntegerField("并行数", default=2)
    stop_on_failure = models.BooleanField("失败即停", default=False)
    rerun_failures = models.PositiveIntegerField("失败重跑次数", default=0)
    tags = models.JSONField("标签", default=list, blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="负责人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="owned_suites",
    )
    last_run_at = models.DateTimeField("最近执行", null=True, blank=True)
    last_status = models.CharField("最近结果", max_length=16, blank=True)

    class Meta:
        db_table = "test_suite"
        verbose_name = "测试套件"
        verbose_name_plural = verbose_name
        unique_together = [("project", "name")]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name


class SuiteCase(models.Model):
    suite = models.ForeignKey(
        TestSuite, verbose_name="套件", on_delete=models.CASCADE, related_name="suite_cases"
    )
    case = models.ForeignKey(
        "testcases.TestCase",
        verbose_name="用例",
        on_delete=models.CASCADE,
        related_name="suite_cases",
    )
    order = models.PositiveIntegerField("排序", default=0)

    class Meta:
        db_table = "suite_case"
        verbose_name = "套件用例"
        verbose_name_plural = verbose_name
        unique_together = [("suite", "case")]
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return f"{self.suite.name} - {self.case.name}"

"""报告元数据：测试结果对象存储 + 元数据落库。"""
from django.db import models

from apps.common.models import TimeStampedModel


class Report(TimeStampedModel):
    class Format(models.TextChoices):
        ALLURE = "allure", "Allure"
        JUNIT = "junit", "JUnit XML"

    class Storage(models.TextChoices):
        S3 = "s3", "对象存储"
        LOCAL = "local", "本地兜底"

    run = models.OneToOneField(
        "executions.TestRun",
        verbose_name="执行记录",
        on_delete=models.CASCADE,
        related_name="report",
    )
    format = models.CharField(
        "报告格式", max_length=16, choices=Format.choices, default=Format.ALLURE
    )
    storage = models.CharField(
        "存储方式", max_length=16, choices=Storage.choices, default=Storage.S3
    )
    object_key = models.CharField("对象键", max_length=512)
    size = models.BigIntegerField("大小(字节)", default=0)
    content_type = models.CharField("内容类型", max_length=64, default="application/zip")
    expires_at = models.DateTimeField("过期时间", null=True, blank=True)

    class Meta:
        db_table = "test_report"
        verbose_name = "测试报告"
        verbose_name_plural = verbose_name

    def __str__(self) -> str:
        return f"{self.run_id} - {self.format}"

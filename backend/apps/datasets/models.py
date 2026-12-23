"""测试数据集：数据与用例逻辑解耦。"""
from django.db import models

from apps.common.models import TimeStampedModel


class DataSet(TimeStampedModel):
    class Source(models.TextChoices):
        YAML = "yaml", "YAML"
        JSON = "json", "JSON"
        EXCEL = "excel", "Excel"
        CSV = "csv", "CSV"
        DATABASE = "database", "数据库"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="datasets",
    )
    name = models.CharField("数据集名称", max_length=128)
    source = models.CharField(
        "数据来源", max_length=16, choices=Source.choices, default=Source.JSON
    )
    description = models.CharField("描述", max_length=255, blank=True)
    version = models.PositiveIntegerField("版本", default=1)
    columns = models.JSONField("列定义", default=list, blank=True)
    rows_count = models.PositiveIntegerField("行数", default=0)
    columns_count = models.PositiveIntegerField("列数", default=0)

    class Meta:
        db_table = "dataset"
        verbose_name = "数据集"
        verbose_name_plural = verbose_name
        unique_together = [("project", "name")]
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return self.name


class DataSetRow(models.Model):
    dataset = models.ForeignKey(
        DataSet, verbose_name="数据集", on_delete=models.CASCADE, related_name="rows"
    )
    row_index = models.PositiveIntegerField("行号")
    data = models.JSONField("数据", default=dict)

    class Meta:
        db_table = "dataset_row"
        verbose_name = "数据行"
        verbose_name_plural = verbose_name
        ordering = ["row_index"]
        unique_together = [("dataset", "row_index")]

    def __str__(self) -> str:
        return f"{self.dataset.name}#{self.row_index}"

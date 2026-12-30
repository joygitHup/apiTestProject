"""UI 元素库：一个页面元素可维护多个候选定位器，用例步骤按顺序回退匹配。"""
from django.db import models

from apps.common.models import TimeStampedModel


class UiElement(TimeStampedModel):
    """locators 为候选定位器数组，执行时按顺序尝试，首个命中者生效。

    候选项结构：{"type": "css|xpath|text|role|placeholder|label|testid|title|alt",
                 "value": "...", "name": "..."（role 类型的可访问名称）}
    """

    class HealthStatus(models.TextChoices):
        UNKNOWN = "unknown", "未巡检"
        HEALTHY = "healthy", "正常"
        BROKEN = "broken", "失效"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="ui_elements",
    )
    name = models.CharField("元素名称", max_length=128)
    page = models.CharField("所属页面", max_length=128, default="默认页面")
    locators = models.JSONField("定位器候选", default=list, blank=True)
    description = models.CharField("描述", max_length=255, blank=True)
    tags = models.JSONField("标签", default=list, blank=True)
    # 巡检入口地址：元素所在页面，定时巡检与「巡检」按钮默认用它
    health_url = models.CharField("巡检地址", max_length=1024, blank=True)
    # 候选命中统计：{"total": n, "fallback": m, "by_index": {...}}，用于发现主定位器失效
    hit_stats = models.JSONField("命中统计", default=dict, blank=True)
    health_status = models.CharField(
        "健康状态",
        max_length=16,
        choices=HealthStatus.choices,
        default=HealthStatus.UNKNOWN,
    )
    health_checked_at = models.DateTimeField("最近巡检时间", null=True, blank=True)
    # 巡检明细：{"url","browser","matched_index","count","message"}
    health_detail = models.JSONField("巡检明细", default=dict, blank=True)

    class Meta:
        db_table = "ui_element"
        verbose_name = "UI 元素"
        verbose_name_plural = verbose_name
        unique_together = [("project", "name")]
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["project", "page"])]

    def __str__(self) -> str:
        return self.name

    @property
    def locator_count(self) -> int:
        return len(self.locators or [])

    @property
    def fallback_rate(self) -> float:
        """备用候选命中占比，越高说明主定位器越不可靠。"""
        stats = self.hit_stats or {}
        total = int(stats.get("total") or 0)
        fallback = int(stats.get("fallback") or 0)
        return round(fallback / total * 100, 1) if total else 0.0

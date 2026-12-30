"""执行记录与用例结果。"""
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedModel


class TestRun(TimeStampedModel):
    class Trigger(models.TextChoices):
        MANUAL = "manual", "手动"
        CRON = "cron", "定时"
        CI = "ci", "CI"

    class Status(models.TextChoices):
        PENDING = "pending", "排队中"
        RUNNING = "running", "执行中"
        PASSED = "passed", "通过"
        FAILED = "failed", "失败"
        CANCELLED = "cancelled", "已取消"
        ERROR = "error", "异常"

    project = models.ForeignKey(
        "projects.Project",
        verbose_name="项目",
        on_delete=models.CASCADE,
        related_name="runs",
    )
    suite = models.ForeignKey(
        "suites.TestSuite",
        verbose_name="测试套件",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="runs",
    )
    environment = models.ForeignKey(
        "environments.Environment",
        verbose_name="执行环境",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="runs",
    )
    name = models.CharField("执行名称", max_length=128)
    trigger = models.CharField(
        "触发方式", max_length=16, choices=Trigger.choices, default=Trigger.MANUAL
    )
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.PENDING
    )
    total = models.PositiveIntegerField("总数", default=0)
    passed = models.PositiveIntegerField("通过", default=0)
    failed = models.PositiveIntegerField("失败", default=0)
    skipped = models.PositiveIntegerField("跳过", default=0)
    error_count = models.PositiveIntegerField("异常", default=0)
    pass_rate = models.FloatField("通过率", default=0)
    duration_ms = models.PositiveIntegerField("耗时(ms)", default=0)
    started_at = models.DateTimeField("开始时间", null=True, blank=True)
    finished_at = models.DateTimeField("结束时间", null=True, blank=True)
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="触发人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="runs",
    )
    celery_task_id = models.CharField("任务ID", max_length=64, blank=True)
    options = models.JSONField("执行参数", default=dict, blank=True)
    error_message = models.TextField("异常信息", blank=True)
    remark = models.CharField("备注", max_length=255, blank=True)
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="处理人",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_runs",
    )

    class Meta:
        db_table = "test_run"
        verbose_name = "执行记录"
        verbose_name_plural = verbose_name
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self) -> str:
        return self.code

    @property
    def code(self) -> str:
        return f"RUN-{self.id:04d}"

    def recalculate(self) -> None:
        """根据用例结果重算统计值。"""
        results = self.case_results.all()
        self.total = results.count()
        self.passed = results.filter(status=CaseResult.Status.PASSED).count()
        self.failed = results.filter(status=CaseResult.Status.FAILED).count()
        self.skipped = results.filter(status=CaseResult.Status.SKIPPED).count()
        self.error_count = results.filter(status=CaseResult.Status.ERROR).count()
        executed = self.passed + self.failed + self.error_count
        self.pass_rate = round(self.passed / executed * 100, 1) if executed else 0


class CaseResult(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "待执行"
        PASSED = "passed", "通过"
        FAILED = "failed", "失败"
        SKIPPED = "skipped", "跳过"
        ERROR = "error", "异常"

    class FailureType(models.TextChoices):
        UNKNOWN = "", "未分类"
        CODE_DEFECT = "code_defect", "代码缺陷"
        ENV_ISSUE = "env_issue", "环境不可达"
        DATA_ISSUE = "data_issue", "数据问题"
        API_CHANGE = "api_change", "接口变更"
        LOCATOR_FAILED = "locator_failed", "定位失败"
        ELEMENT_TIMEOUT = "element_timeout", "元素超时"
        ASSERT_MISMATCH = "assert_mismatch", "断言不符"
        PAGE_ERROR = "page_error", "页面异常"

    run = models.ForeignKey(
        TestRun, verbose_name="执行记录", on_delete=models.CASCADE, related_name="case_results"
    )
    case = models.ForeignKey(
        "testcases.TestCase",
        verbose_name="用例",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="results",
    )
    case_name = models.CharField("用例名称", max_length=128)
    module = models.CharField("模块", max_length=64, blank=True)
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.PENDING
    )
    duration_ms = models.PositiveIntegerField("耗时(ms)", default=0)
    error_message = models.TextField("错误信息", blank=True)
    failure_type = models.CharField(
        "失败分类",
        max_length=16,
        choices=FailureType.choices,
        default=FailureType.UNKNOWN,
        blank=True,
    )
    steps = models.JSONField("步骤结果", default=list, blank=True)
    # 跨浏览器矩阵：{"chromium": "passed", "webkit": "failed"}，仅在 UI 执行时有值
    browser_results = models.JSONField("浏览器结果矩阵", default=dict, blank=True)
    # 偶发失败：首轮失败、自动重跑通过，不计入失败统计
    flaky = models.BooleanField("偶发失败", default=False)
    order = models.PositiveIntegerField("排序", default=0)

    class Meta:
        db_table = "case_result"
        verbose_name = "用例结果"
        verbose_name_plural = verbose_name
        ordering = ["order", "id"]
        indexes = [models.Index(fields=["run", "status"])]

    def __str__(self) -> str:
        return f"{self.run_id} - {self.case_name}"


class CaseArtifact(models.Model):
    """UI 用例失败产物：失败截图 / Playwright trace / 录屏，按浏览器区分。"""

    class Kind(models.TextChoices):
        SCREENSHOT = "screenshot", "失败截图"
        TRACE = "trace", "Trace"
        VIDEO = "video", "录屏"

    run = models.ForeignKey(
        TestRun,
        verbose_name="执行记录",
        on_delete=models.CASCADE,
        related_name="artifacts",
    )
    case_result = models.ForeignKey(
        CaseResult,
        verbose_name="用例结果",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="artifacts",
    )
    case_id = models.IntegerField("用例ID", null=True, blank=True)
    case_name = models.CharField("用例名称", max_length=128, blank=True)
    browser = models.CharField("浏览器", max_length=16, blank=True)
    kind = models.CharField("产物类型", max_length=16, choices=Kind.choices)
    file_path = models.CharField("文件路径", max_length=500)
    size = models.PositiveIntegerField("大小(字节)", default=0)
    created_at = models.DateTimeField("创建时间", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "case_artifact"
        verbose_name = "用例产物"
        verbose_name_plural = verbose_name
        ordering = ["id"]
        indexes = [models.Index(fields=["run", "case_result"])]

    def __str__(self) -> str:
        return f"{self.run_id} - {self.case_name} - {self.browser}/{self.kind}"

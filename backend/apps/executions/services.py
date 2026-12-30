"""执行记录创建与入队。"""
from __future__ import annotations

import json
import shutil
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.executions.models import CaseArtifact, CaseResult, TestRun
from apps.executions.status import update_run_status
from apps.suites.models import SuiteCase

DEFAULT_OPTIONS = {
    "is_parallel": True,
    "max_parallel": 2,
    "stop_on_failure": False,
    "rerun_failures": 0,
}

# 引擎写入的产物文件名 → 产物类型；文件名统一由 engine.ui_runtime.ARTIFACT_FILENAMES 定义
ARTIFACT_KINDS = tuple(CaseArtifact.Kind.values)


def artifact_kind(filename: str) -> str | None:
    """把引擎产物文件名映射为 CaseArtifact 类型，未识别返回 None。"""
    from engine.ui_runtime import ARTIFACT_FILENAMES

    for kind in ARTIFACT_KINDS:
        if ARTIFACT_FILENAMES.get(kind) == filename:
            return kind
    return None


def ui_artifact_root(run_id: int):
    """本次执行的 UI 产物根目录。"""
    return settings.UI_ARTIFACT_DIR / f"run_{run_id}"


def collect_ui_artifacts(run: TestRun) -> int:
    """扫描 UI 产物目录，登记为可在平台内预览的产物记录。

    成功用例不保留产物（trace/录屏只对失败排查有价值），登记时直接清理其目录；
    登记采用「先清空本次执行的旧记录 + 批量写入」，避免逐条 upsert 的数据库往返。
    """
    root = ui_artifact_root(run.id)
    if not root.is_dir():
        return 0
    results = {item.case_id: item for item in run.case_results.all() if item.case_id}
    entries: list[CaseArtifact] = []
    for case_dir in sorted(root.iterdir()):
        if not case_dir.is_dir():
            continue
        try:
            case_id = int(case_dir.name)
        except ValueError:
            continue
        case_result = results.get(case_id)
        if case_result is None or case_result.status == CaseResult.Status.PASSED:
            shutil.rmtree(case_dir, ignore_errors=True)
            continue
        for browser_dir in sorted(case_dir.iterdir()):
            if not browser_dir.is_dir():
                continue
            for file in sorted(browser_dir.iterdir()):
                kind = artifact_kind(file.name)
                if kind is None or not file.is_file():
                    continue
                entries.append(
                    CaseArtifact(
                        run=run,
                        case_result=case_result,
                        case_id=case_id,
                        case_name=case_result.case_name if case_result else "",
                        browser=browser_dir.name[:16],
                        kind=kind,
                        file_path=str(file),
                        size=file.stat().st_size,
                    )
                )
    if not entries:
        return 0
    CaseArtifact.objects.filter(run=run).delete()
    CaseArtifact.objects.bulk_create(entries)
    return len(entries)


def collect_locator_hits(run: TestRun) -> int:
    """汇总执行期间命中的候选定位器，累加到元素库命中统计。

    主定位器（index=0）命中率下降、备用候选兜底次数上升，说明页面已改版，
    元素需要及时维护 —— 这是元素库腐化的早期信号。
    """
    root = ui_artifact_root(run.id)
    if not root.is_dir():
        return 0
    from apps.uiauto.models import UiElement

    stats: dict[int, dict] = {}
    for file in sorted(root.glob("*/*/locator_hits.json")):
        try:
            items = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(items, list):
            continue
        for item in items:
            try:
                element_id = int(item.get("element_id"))
            except (TypeError, ValueError):
                continue
            entry = stats.setdefault(
                element_id, {"total": 0, "fallback": 0, "by_index": {}}
            )
            entry["total"] += 1
            if item.get("fallback"):
                entry["fallback"] += 1
            index_key = str(int(item.get("index") or 0) + 1)
            entry["by_index"][index_key] = entry["by_index"].get(index_key, 0) + 1
    if not stats:
        return 0
    now = timezone.now().isoformat()
    updated = 0
    for element in UiElement.objects.filter(id__in=list(stats)):
        delta = stats[element.id]
        current = dict(element.hit_stats or {})
        current["total"] = int(current.get("total") or 0) + delta["total"]
        current["fallback"] = int(current.get("fallback") or 0) + delta["fallback"]
        by_index = dict(current.get("by_index") or {})
        for key, value in delta["by_index"].items():
            by_index[key] = int(by_index.get(key) or 0) + value
        current["by_index"] = by_index
        current["last_hit_at"] = now
        element.hit_stats = current
        element.save(update_fields=["hit_stats", "updated_at"])
        updated += 1
    return updated


def remove_ui_artifacts(run_id: int) -> None:
    """删除执行记录时同步清理产物目录。"""
    shutil.rmtree(ui_artifact_root(run_id), ignore_errors=True)


def cleanup_expired_ui_artifacts(days: int | None = None) -> dict:
    """按保留期清理 UI 产物文件与记录（成功用例的产物已在登记时清理）。"""
    retention = settings.UI_ARTIFACT_RETENTION_DAYS if days is None else days
    if retention <= 0:
        return {"deleted": 0, "skipped": "retention disabled"}
    cutoff = timezone.now() - timedelta(days=retention)
    queryset = CaseArtifact.objects.filter(created_at__lt=cutoff)
    deleted = 0
    for artifact in queryset.iterator():
        try:
            Path(artifact.file_path).unlink(missing_ok=True)
        except OSError:
            pass
        artifact.delete()
        deleted += 1
    # 清理没有对应记录的残留目录
    root = settings.UI_ARTIFACT_DIR
    if root.is_dir():
        for run_dir in root.iterdir():
            if not run_dir.is_dir():
                continue
            try:
                mtime = timezone.datetime.fromtimestamp(
                    run_dir.stat().st_mtime, tz=timezone.get_current_timezone()
                )
            except (OSError, ValueError):
                continue
            if mtime < cutoff:
                shutil.rmtree(run_dir, ignore_errors=True)
    return {"deleted": deleted, "retention_days": retention, "cutoff": cutoff.isoformat()}



def _build_options(suite=None, overrides: dict | None = None) -> dict:
    options = dict(DEFAULT_OPTIONS)
    if suite is not None:
        options.update(
            {
                "is_parallel": suite.is_parallel,
                "max_parallel": suite.max_parallel,
                "stop_on_failure": suite.stop_on_failure,
                "rerun_failures": suite.rerun_failures,
            }
        )
    if overrides:
        options.update({key: value for key, value in overrides.items() if value is not None})
    return options


UI_BROWSER_CHOICES = ("chromium", "firefox", "webkit")


def normalize_ui_browsers(value) -> list[str]:
    """校验运行选项里的临时浏览器裁剪列表。"""
    if value in (None, ""):
        return []
    if not isinstance(value, (list, tuple)):
        raise ValueError("ui_browsers 需为数组")
    items = [str(item).strip().lower() for item in value]
    invalid = [item for item in items if item not in UI_BROWSER_CHOICES]
    if invalid:
        raise ValueError(f"ui_browsers 仅支持 {list(UI_BROWSER_CHOICES)}")
    return [name for name in UI_BROWSER_CHOICES if name in items]


def build_run_options(overrides: dict | None = None) -> dict:
    """未绑定套件时的执行参数（默认值 + 覆盖项）。"""
    return _build_options(None, overrides)


def create_run(
    *,
    project,
    environment,
    cases: list,
    suite=None,
    user=None,
    trigger: str = TestRun.Trigger.MANUAL,
    name: str = "",
    options: dict | None = None,
) -> TestRun:
    """创建执行记录，并预生成待执行用例结果，便于前端展示进度。"""
    if options is None:
        options = _build_options(suite)
    run = TestRun.objects.create(
        project=project,
        suite=suite,
        environment=environment,
        name=name or (suite.name if suite else "单用例执行"),
        trigger=trigger,
        triggered_by=user,
        options=options,
        total=len(cases),
    )
    CaseResult.objects.bulk_create(
        [
            CaseResult(
                run=run,
                case=case,
                case_name=case.name,
                module=case.module,
                status=CaseResult.Status.PENDING,
                order=index,
            )
            for index, case in enumerate(cases)
        ]
    )
    update_run_status(run.id, run.status, progress=0, message="已创建执行任务")
    return run


def create_suite_run(
    *,
    suite,
    environment_id: int,
    user=None,
    trigger: str = "manual",
    overrides: dict | None = None,
) -> TestRun:
    from apps.environments.models import Environment

    environment = Environment.objects.filter(
        id=environment_id, project=suite.project
    ).first()
    if environment is None:
        raise ValueError("执行环境不存在或不属于当前项目")

    case_ids = list(
        SuiteCase.objects.filter(suite=suite).order_by("order", "id").values_list(
            "case_id", flat=True
        )
    )
    from apps.testcases.models import TestCase

    case_map = {case.id: case for case in TestCase.objects.filter(id__in=case_ids)}
    cases = [case_map[case_id] for case_id in case_ids if case_id in case_map]

    run = create_run(
        project=suite.project,
        environment=environment,
        cases=cases,
        suite=suite,
        user=user,
        trigger=trigger,
        name=suite.name,
        options=_build_options(suite, overrides),
    )
    suite.last_run_at = timezone.now()
    suite.last_status = TestRun.Status.PENDING
    suite.save(update_fields=["last_run_at", "last_status"])
    return run


def create_single_case_run(
    *,
    case,
    environment_id: int,
    user=None,
    trigger: str = "manual",
) -> TestRun:
    from apps.environments.models import Environment

    environment = Environment.objects.filter(
        id=environment_id, project=case.project
    ).first()
    if environment is None:
        raise ValueError("执行环境不存在或不属于当前项目")
    return create_run(
        project=case.project,
        environment=environment,
        cases=[case],
        user=user,
        trigger=trigger,
        name=case.name,
        options=_build_options(),
    )


def build_junit_xml(run: TestRun) -> bytes:
    """生成 JUnit XML 内容，供下载导出与邮件附件复用。"""
    results = list(run.case_results.all().order_by("order", "id"))
    failures = sum(1 for item in results if item.status == CaseResult.Status.FAILED)
    errors = sum(1 for item in results if item.status == CaseResult.Status.ERROR)
    skipped = sum(1 for item in results if item.status == CaseResult.Status.SKIPPED)

    suite = ET.Element(
        "testsuite",
        {
            "name": run.code,
            "tests": str(len(results)),
            "failures": str(failures),
            "errors": str(errors),
            "skipped": str(skipped),
            "time": f"{run.duration_ms / 1000:.3f}",
            "timestamp": (run.started_at or run.created_at).isoformat(),
        },
    )
    for item in results:
        node = ET.SubElement(
            suite,
            "testcase",
            {
                "classname": item.module or "未分组",
                "name": item.case_name,
                "time": f"{item.duration_ms / 1000:.3f}",
            },
        )
        if item.status == CaseResult.Status.FAILED:
            child = ET.SubElement(
                node, "failure", {"message": (item.error_message or "")[:500]}
            )
            child.text = item.error_message or ""
        elif item.status == CaseResult.Status.ERROR:
            child = ET.SubElement(
                node, "error", {"message": (item.error_message or "")[:500]}
            )
            child.text = item.error_message or ""
        elif item.status == CaseResult.Status.SKIPPED:
            ET.SubElement(node, "skipped")
    root = ET.Element("testsuites")
    root.append(suite)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def cleanup_expired_ui_sessions(days: int | None = None) -> dict:
    """清理过期登录态文件：会话文件含账号凭据，过期后继续保留既无用也有风险。"""
    retention = settings.UI_SESSION_RETENTION_DAYS if days is None else days
    if retention <= 0:
        return {"deleted": 0, "skipped": "retention disabled"}
    root = settings.UI_SESSION_DIR
    if not root.is_dir():
        return {"deleted": 0, "retention_days": retention}
    cutoff = timezone.now().timestamp() - retention * 86400
    deleted = 0
    for file in root.glob("*/session_state.json"):
        try:
            if file.stat().st_mtime < cutoff:
                file.unlink()
                deleted += 1
        except OSError:
            continue
    return {"deleted": deleted, "retention_days": retention}


def resolve_run_queue(run: TestRun) -> str:
    """按 run 内用例类型选择队列：全 UI 用例进 UI 专用队列，避免挤占接口执行。"""
    kinds = set(
        run.case_results.exclude(case__isnull=True)
        .values_list("case__kind", flat=True)
        .distinct()
    )
    if kinds == {"ui"} and settings.UI_QUEUE:
        return settings.UI_QUEUE
    return ""


def enqueue_run(run: TestRun) -> TestRun:
    from apps.executions.tasks import run_test_run

    queue = resolve_run_queue(run)
    if queue:
        result = run_test_run.apply_async(args=[run.id], queue=queue)
        options = dict(run.options or {})
        options["queue"] = queue
        run.options = options
    else:
        result = run_test_run.delay(run.id)
    task_id = getattr(result, "id", None)
    update_fields = ["celery_task_id"]
    if task_id:
        run.celery_task_id = task_id
    if queue:
        update_fields.append("options")
    run.save(update_fields=update_fields)
    update_run_status(run.id, run.status, progress=0, message="任务已进入队列")
    return run

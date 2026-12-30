"""Celery 任务：执行测试、定时调度套件、清理过期报告。"""
from __future__ import annotations

import logging
import shutil
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.utils import timezone

from apps.common.redis_store import RedisLock, get_client
from apps.executions.models import CaseResult, TestRun
from apps.executions.status import (
    clear_cancel,
    is_cancel_requested,
    update_run_status,
)

logger = logging.getLogger(__name__)


def _finish(run: TestRun, *, error: str = "") -> None:
    now = timezone.now()
    run.finished_at = now
    if run.started_at:
        run.duration_ms = int((now - run.started_at).total_seconds() * 1000)
    if error:
        run.error_message = error
    run.save(
        update_fields=[
            "status",
            "total",
            "passed",
            "failed",
            "skipped",
            "error_count",
            "pass_rate",
            "finished_at",
            "duration_ms",
            "error_message",
        ]
    )
    if run.suite_id:
        run.suite.last_run_at = now
        run.suite.last_status = run.status
        run.suite.save(update_fields=["last_run_at", "last_status"])

    from apps.testcases.models import TestCase

    for result in run.case_results.all():
        if result.case_id:
            TestCase.objects.filter(id=result.case_id).update(
                last_run_at=now,
                last_status=result.status,
                last_pass_rate=100.0 if result.status == CaseResult.Status.PASSED else 0.0,
            )
    update_run_status(
        run.id,
        run.status,
        progress=100,
        message="执行完成",
        extra={"pass_rate": run.pass_rate},
    )
    try:
        from apps.common.caching import invalidate_dashboard_cache

        invalidate_dashboard_cache()
    except Exception:
        logger.warning("失效仪表盘缓存失败", exc_info=True)
    try:
        from apps.notifications.services import dispatch_run_notifications

        dispatch_run_notifications(run)
    except Exception:
        logger.exception("发送执行通知失败")


@shared_task(bind=True)
def run_test_run(self, run_id: int):
    """单次执行任务：加分布式锁，串行化同一 run 的执行。"""
    run = (
        TestRun.objects.select_related("project", "environment", "suite", "triggered_by")
        .filter(id=run_id)
        .first()
    )
    if run is None:
        logger.warning("执行记录不存在: %s", run_id)
        return {"run_id": run_id, "status": "missing"}

    if run.status in {TestRun.Status.CANCELLED, TestRun.Status.PASSED, TestRun.Status.FAILED}:
        return {"run_id": run_id, "status": run.status}

    lock = RedisLock(
        f"run:{run_id}",
        timeout=settings.ENGINE_TIMEOUT + 600,
        blocking=False,
    )
    if not lock.acquire():
        update_run_status(run_id, run.status, message="任务已在其他 Worker 执行")
        return {"run_id": run_id, "status": "locked"}

    try:
        if is_cancel_requested(run_id):
            run.status = TestRun.Status.CANCELLED
            _finish(run, error="任务被取消")
            return {"run_id": run_id, "status": run.status}

        run.status = TestRun.Status.RUNNING
        run.started_at = timezone.now()
        if getattr(self.request, "id", None):
            run.celery_task_id = self.request.id
        run.save(update_fields=["status", "started_at", "celery_task_id"])
        update_run_status(run_id, run.status, progress=0, message="执行中")

        from engine.runner import execute_run

        fatal_error = execute_run(
            run,
            progress_callback=lambda passed, total: update_run_status(
                run_id,
                TestRun.Status.RUNNING,
                progress=int(passed / total * 100) if total else 0,
                message=f"已完成 {passed}/{total}",
            ),
        )

        run.recalculate()
        if is_cancel_requested(run_id):
            run.status = TestRun.Status.CANCELLED
        elif run.failed == 0 and run.error_count == 0:
            run.status = TestRun.Status.PASSED
        else:
            run.status = TestRun.Status.FAILED
        _finish(run, error=fatal_error or "")
        return {
            "run_id": run_id,
            "status": run.status,
            "passed": run.passed,
            "failed": run.failed,
        }
    except Exception as exc:  # noqa: BLE001
        logger.exception("执行任务失败 run=%s", run_id)
        run.case_results.filter(status=CaseResult.Status.PENDING).update(
            status=CaseResult.Status.ERROR, error_message=str(exc)
        )
        run.recalculate()
        run.status = TestRun.Status.ERROR
        _finish(run, error=str(exc))
        return {"run_id": run_id, "status": run.status, "error": str(exc)}
    finally:
        lock.release()
        clear_cancel(run_id)


@shared_task
def dispatch_scheduled_suites():
    """每分钟扫描 Cron 套件，命中当前分钟则触发执行。"""
    from croniter import croniter

    from apps.executions.services import create_suite_run, enqueue_run
    from apps.suites.models import TestSuite

    now = timezone.localtime()
    minute = now.replace(second=0, microsecond=0)
    lock = RedisLock("scheduler:suites", timeout=55, blocking=False)
    if not lock.acquire():
        return {"skipped": True}

    triggered: list[int] = []
    try:
        suites = TestSuite.objects.select_related("project", "environment").filter(
            enabled=True,
            schedule_cron__gt="",
            environment__isnull=False,
        )
        for suite in suites:
            try:
                # croniter.get_prev 在基准时间恰好命中时会返回上一次时间，导致永不触发，
                # 这里改用 match 判断当前分钟是否命中表达式（按本地墙钟时间比较）
                is_due = croniter.match(
                    suite.schedule_cron, minute.replace(tzinfo=None)
                )
            except Exception:
                logger.warning("套件 %s Cron 表达式非法: %s", suite.id, suite.schedule_cron)
                continue
            if not is_due:
                continue
            # 去重，避免 beat 抖动导致同一分钟重复触发
            dedupe_key = f"cron:fired:{suite.id}:{minute.strftime('%Y%m%d%H%M')}"
            if not get_client().set(dedupe_key, "1", nx=True, ex=120):
                continue
            try:
                run = create_suite_run(
                    suite=suite,
                    environment_id=suite.environment_id,
                    user=None,
                    trigger=TestRun.Trigger.CRON,
                )
                enqueue_run(run)
                triggered.append(run.id)
            except Exception:
                logger.exception("定时触发套件失败: %s", suite.id)
    finally:
        lock.release()
    return {"triggered": triggered, "minute": minute.isoformat()}


@shared_task
def cleanup_ui_artifacts():
    """按保留期清理 UI 失败产物（截图/trace/录屏），控制磁盘占用。"""
    from apps.executions.services import cleanup_expired_ui_artifacts

    result = cleanup_expired_ui_artifacts()
    logger.info("UI 产物清理完成: %s", result)
    return result


@shared_task
def cleanup_ui_sessions():
    """按保留期清理过期的 UI 登录态文件（含账号凭据）。"""
    from apps.executions.services import cleanup_expired_ui_sessions

    result = cleanup_expired_ui_sessions()
    logger.info("UI 登录态清理完成: %s", result)
    return result


@shared_task
def cleanup_expired_runs():
    """按报告保留天数清理过期执行记录及其报告文件。"""
    from apps.common.models import SystemSetting
    from apps.reports.models import Report
    from apps.reports.services import allure_html_dir

    days = 90
    setting = SystemSetting.objects.filter(key="execution").first()
    if setting and isinstance(setting.value, dict):
        try:
            days = int(setting.value.get("report_retention_days", days))
        except (TypeError, ValueError):
            pass
    if days <= 0:
        return {"deleted": 0, "retention_days": days, "skipped": "retention disabled"}

    cutoff = timezone.now() - timedelta(days=days)
    runs = TestRun.objects.filter(created_at__lt=cutoff).exclude(
        status__in=[TestRun.Status.PENDING, TestRun.Status.RUNNING]
    )
    deleted = 0
    for run in runs.iterator():
        for report in Report.objects.filter(run=run):
            if report.storage == Report.Storage.S3:
                try:
                    from apps.reports import storage as object_storage

                    object_storage.delete_object(report.object_key)
                except Exception:
                    logger.warning(
                        "删除对象存储报告失败 run=%s key=%s",
                        run.id,
                        report.object_key,
                    )
            shutil.rmtree(allure_html_dir(run.id), ignore_errors=True)
        run.delete()
        deleted += 1
    if deleted:
        logger.info("已清理 %s 条过期执行记录（保留 %s 天）", deleted, days)
    return {"deleted": deleted, "retention_days": days, "cutoff": cutoff.isoformat()}

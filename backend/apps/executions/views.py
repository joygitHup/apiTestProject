"""执行报告查询、取消、重跑、删除、导出与 Allure 在线报告。"""
import csv
import io
import mimetypes
from datetime import timedelta
from hmac import compare_digest
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.http import FileResponse, HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagination
from apps.common.permissions import CapabilityPermission
from apps.common.viewset import AuditMixin
from apps.executions.models import CaseResult, TestRun
from apps.executions.serializers import (
    CaseResultSerializer,
    TestRunDetailSerializer,
    TestRunSerializer,
)
from apps.executions.services import build_junit_xml, create_run, enqueue_run
from apps.executions.status import (
    get_run_status,
    request_cancel,
    update_run_status,
)
from apps.reports.models import Report
from apps.reports.serializers import ReportSerializer
from apps.reports.services import allure_html_dir, ensure_allure_html, report_local_file


class TestRunViewSet(AuditMixin, viewsets.ReadOnlyModelViewSet):
    queryset = TestRun.objects.select_related(
        "project", "suite", "environment", "triggered_by"
    )
    serializer_class = TestRunSerializer
    permission_classes = [IsAuthenticated, CapabilityPermission]
    pagination_class = StandardPagination
    search_fields = ["name"]
    filterset_fields = ["project", "suite", "environment", "status", "trigger"]
    ordering_fields = ["created_at", "started_at", "duration_ms", "pass_rate"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return TestRunDetailSerializer
        return TestRunSerializer

    def get_required_capability(self) -> str:
        if self.action in {
            "cancel",
            "rerun",
            "destroy",
            "bulk_delete",
            "partial_update",
            "set_failure_type",
        }:
            return "run:execute"
        return "run:read"

    def get_queryset(self):
        queryset = TestRun.objects.select_related(
            "project", "suite", "environment", "triggered_by"
        ).prefetch_related("case_results")
        user = self.request.user
        if user.is_platform_admin:
            return queryset
        from apps.projects.models import ProjectMember

        project_ids = ProjectMember.objects.filter(user=user).values_list(
            "project_id", flat=True
        )
        return queryset.filter(project_id__in=project_ids)

    def filter_queryset(self, queryset):
        """搜索与筛选仅作用于列表，避免用例结果等子资源被 run 查询参数过滤后 404。"""
        if self.action == "list":
            return super().filter_queryset(queryset)
        return queryset

    @action(detail=True, methods=["get"], url_path="cases")
    def cases(self, request, pk=None):
        run = self.get_object()
        rows = run.case_results.select_related("case").all()
        status_filter = request.query_params.get("status")
        if status_filter:
            rows = rows.filter(status=status_filter)
        return Response(CaseResultSerializer(rows, many=True).data)

    @action(detail=True, methods=["get"], url_path="cases/export")
    def export_cases(self, request, pk=None):
        """导出用例执行结果为 CSV。"""
        run = self.get_object()
        rows = run.case_results.all().order_by("order")
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["用例名称", "模块", "状态", "耗时(ms)", "失败类型", "错误信息"])
        for item in rows:
            writer.writerow(
                [
                    item.case_name,
                    item.module,
                    item.status,
                    item.duration_ms,
                    item.failure_type,
                    (item.error_message or "").replace("\n", " ")[:1000],
                ]
            )
        return HttpResponse(
            buffer.getvalue().encode("utf-8-sig"),
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{run.code}_cases.csv"'
            },
        )

    def destroy(self, request, *args, **kwargs):
        """删除执行记录及其报告元数据（执行中任务不可删除）。"""
        run = self.get_object()
        if run.status in {TestRun.Status.PENDING, TestRun.Status.RUNNING}:
            return Response(
                {"message": "排队中或执行中的任务不可删除"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self.log_action(
            action="删除执行记录",
            action_code="delete",
            target_type="test_run",
            target_name=run.code,
            detail={"run_id": run.id},
        )
        from apps.executions.services import remove_ui_artifacts

        run_id = run.id
        run.delete()
        remove_ui_artifacts(run_id)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        """批量删除执行记录，排队中/执行中的记录自动跳过。"""
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return Response(
                {"message": "请选择要删除的执行记录"}, status=status.HTTP_400_BAD_REQUEST
            )
        queryset = self.get_queryset().filter(id__in=ids).exclude(
            status__in=[TestRun.Status.PENDING, TestRun.Status.RUNNING]
        )
        deleted = 0
        from apps.executions.services import remove_ui_artifacts

        for run in queryset:
            run_id = run.id
            run.delete()
            remove_ui_artifacts(run_id)
            deleted += 1
        self.log_action(
            action="批量删除执行记录",
            action_code="delete",
            target_type="test_run",
            target_name=f"{deleted} 条记录",
            detail={"ids": ids, "deleted": deleted},
        )
        return Response({"deleted": deleted, "skipped": len(ids) - deleted})

    @action(detail=True, methods=["get"], url_path="progress")
    def progress(self, request, pk=None):
        run = self.get_object()
        cached = get_run_status(run.id) or {}
        payload = {
            "run_id": run.id,
            "run_no": run.code,
            "status": run.status,
            "total": run.total,
            "passed": run.passed,
            "failed": run.failed,
            "skipped": run.skipped,
            "error_count": run.error_count,
            "pass_rate": run.pass_rate,
            "duration_ms": run.duration_ms,
            "cached": cached,
        }
        return Response(payload)

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        run = self.get_object()
        if run.status not in {TestRun.Status.PENDING, TestRun.Status.RUNNING}:
            return Response(
                {"message": "仅排队中或执行中的任务可取消"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request_cancel(run.id)
        if run.celery_task_id:
            try:
                from config.celery import app as celery_app

                celery_app.control.revoke(run.celery_task_id, terminate=True)
            except Exception:
                pass
        if run.status == TestRun.Status.PENDING:
            run.status = TestRun.Status.CANCELLED
            run.finished_at = timezone.now()
            run.save(update_fields=["status", "finished_at"])
            update_run_status(run.id, run.status, message="任务已取消")
        self.log_action(
            action="取消执行任务",
            action_code="cancel",
            target_type="test_run",
            target_name=run.code,
            detail={"run_id": run.id},
        )
        return Response({"run_id": run.id, "status": run.status})

    def partial_update(self, request, pk=None):
        """更新执行记录的备注与处理人（失败归因协作）。"""
        from apps.accounts.models import User

        run = self.get_object()
        payload = request.data or {}
        fields: list[str] = []
        if "remark" in payload:
            run.remark = str(payload.get("remark") or "")[:255]
            fields.append("remark")
        if "assignee" in payload:
            value = payload.get("assignee")
            if value in (None, "", 0):
                run.assignee = None
            else:
                user = User.objects.filter(id=value, is_active=True).first()
                if user is None:
                    return Response(
                        {"message": "处理人不存在"}, status=status.HTTP_400_BAD_REQUEST
                    )
                run.assignee = user
            fields.append("assignee")
        if not fields:
            return Response(
                {"message": "仅支持更新 remark 与 assignee"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        run.save(update_fields=fields + ["updated_at"])
        self.log_action(
            action="更新执行记录协作信息",
            action_code="update",
            instance=run,
            detail={key: payload.get(key) for key in fields},
        )
        return Response(TestRunSerializer(run).data)

    @action(detail=True, methods=["post"], url_path="rerun")
    def rerun(self, request, pk=None):
        """重跑执行记录：mode=failed（默认）仅失败用例，mode=all 重跑整条执行。"""
        run = self.get_object()
        mode = (request.data or {}).get("mode") or request.query_params.get("mode") or "failed"
        if mode not in {"failed", "all"}:
            return Response(
                {"message": "mode 仅支持 failed 或 all"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        results = run.case_results.all()
        if mode == "failed":
            results = results.filter(
                status__in=[CaseResult.Status.FAILED, CaseResult.Status.ERROR]
            )
        cases = [item.case for item in results.select_related("case") if item.case_id]
        if not cases:
            message = "没有可重跑的失败用例" if mode == "failed" else "没有可重跑的用例"
            return Response({"message": message}, status=status.HTTP_400_BAD_REQUEST)
        suffix = "失败重跑" if mode == "failed" else "全量重跑"
        new_run = create_run(
            project=run.project,
            environment=run.environment,
            cases=cases,
            suite=run.suite,
            user=request.user,
            trigger=TestRun.Trigger.MANUAL,
            name=f"{run.name} - {suffix}",
            options=run.options,
        )
        enqueue_run(new_run)
        self.log_action(
            action="重跑执行记录",
            action_code="execute",
            target_type="test_run",
            target_name=new_run.code,
            detail={"source_run_id": run.id, "count": len(cases), "mode": mode},
        )
        return Response(
            {"run_id": new_run.id, "run_no": new_run.code, "total": new_run.total},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], url_path="junit")
    def junit(self, request, pk=None):
        """导出 JUnit XML，供 Jenkins 等 CI 平台解析测试结果。"""
        run = self.get_object()
        return HttpResponse(
            build_junit_xml(run),
            content_type="application/xml; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{run.code}_junit.xml"'
            },
        )

    @action(detail=True, methods=["post"], url_path="notify")
    def notify(self, request, pk=None):
        """手动把本次执行结果发送到指定邮箱，不触发自动派发逻辑。"""
        from apps.notifications.models import NotificationChannel
        from apps.notifications.services import send_run_notification

        run = self.get_object()
        payload = request.data or {}
        channel = None
        channel_id = payload.get("channel_id")
        if channel_id:
            channel = NotificationChannel.objects.filter(id=channel_id).first()
            if channel is None:
                return Response(
                    {"message": "通知渠道不存在"}, status=status.HTTP_404_NOT_FOUND
                )
        try:
            result = send_run_notification(
                run,
                payload.get("recipients"),
                channel=channel,
                failed_only=bool(payload.get("failed_only")),
                attach_junit=bool(payload.get("attach_junit")),
                subject=str(payload.get("subject") or ""),
                user=request.user,
            )
        except ValueError as exc:
            return Response({"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except Exception as exc:  # noqa: BLE001
            return Response(
                {"message": f"邮件发送失败: {exc}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self.log_action(
            action="手动发送执行结果邮件",
            action_code="notify",
            target_type="test_run",
            target_name=run.code,
            detail={
                "recipients": result["recipients"],
                "attachment": result["attachment"],
            },
        )
        return Response(
            {
                "ok": True,
                "message": f"已发送至 {len(result['recipients'])} 个邮箱",
                "recipients": result["recipients"],
                "subject": result["subject"],
                "attachment": result["attachment"],
            }
        )

    @action(detail=True, methods=["get"], url_path="notifications")
    def notifications(self, request, pk=None):
        """本次执行的邮件发送记录（含手动发送与自动派发）。"""
        from apps.notifications.models import NotificationLog
        from apps.notifications.serializers import NotificationLogSerializer

        run = self.get_object()
        rows = NotificationLog.objects.filter(run=run).order_by("-created_at")[:50]
        return Response(NotificationLogSerializer(rows, many=True).data)

    @action(detail=True, methods=["get"], url_path="compare")
    def compare(self, request, pk=None):
        """与基线执行对比：统计差值 + 用例状态变化与回归用例。"""
        run = self.get_object()
        baseline_id = request.query_params.get("baseline")
        if not baseline_id:
            return Response(
                {"message": "请通过 baseline 指定基线执行记录"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        baseline = self.get_queryset().filter(id=baseline_id).first()
        if baseline is None:
            return Response(
                {"message": "基线执行记录不存在"}, status=status.HTTP_404_NOT_FOUND
            )
        if baseline.project_id != run.project_id:
            return Response(
                {"message": "仅支持同项目执行记录对比"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        base_map = {
            item.case_id: item
            for item in baseline.case_results.all()
            if item.case_id
        }
        changes = []
        for item in run.case_results.all().order_by("order", "id"):
            if not item.case_id:
                continue
            base_item = base_map.get(item.case_id)
            base_status = base_item.status if base_item else ""
            if base_status == item.status:
                continue
            changes.append(
                {
                    "case_id": item.case_id,
                    "case_name": item.case_name,
                    "module": item.module,
                    "baseline_status": base_status,
                    "target_status": item.status,
                    "regression": item.status
                    in (CaseResult.Status.FAILED, CaseResult.Status.ERROR)
                    and base_status == CaseResult.Status.PASSED,
                    "fixed": base_status
                    in (CaseResult.Status.FAILED, CaseResult.Status.ERROR)
                    and item.status == CaseResult.Status.PASSED,
                }
            )

        def _summary(target):
            return {
                "run_id": target.id,
                "code": target.code,
                "name": target.name,
                "status": target.status,
                "total": target.total,
                "passed": target.passed,
                "failed": target.failed,
                "error_count": target.error_count,
                "skipped": target.skipped,
                "pass_rate": target.pass_rate,
                "duration_ms": target.duration_ms,
                "created_at": target.created_at,
            }

        return Response(
            {
                "baseline": _summary(baseline),
                "target": _summary(run),
                "delta": {
                    "passed": run.passed - baseline.passed,
                    "failed": run.failed - baseline.failed,
                    "error_count": run.error_count - baseline.error_count,
                    "skipped": run.skipped - baseline.skipped,
                    "pass_rate": round(run.pass_rate - baseline.pass_rate, 1),
                    "duration_ms": run.duration_ms - baseline.duration_ms,
                },
                "changes": changes,
                "regressions": [item["case_name"] for item in changes if item["regression"]],
            }
        )

    @action(detail=False, methods=["get"], url_path="trend")
    def trend(self, request):
        """执行趋势：按天聚合执行次数、通过/失败数与通过率。"""
        try:
            days = min(max(int(request.query_params.get("days", 14)), 1), 90)
        except (TypeError, ValueError):
            days = 14
        now = timezone.localtime()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
            days=days - 1
        )
        queryset = self.get_queryset().filter(created_at__gte=start)
        project_id = request.query_params.get("project")
        if project_id:
            queryset = queryset.filter(project_id=project_id)
        suite_id = request.query_params.get("suite")
        if suite_id:
            queryset = queryset.filter(suite_id=suite_id)

        rows = (
            queryset.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(
                runs=Count("id"),
                passed=Sum("passed"),
                failed=Sum("failed"),
                error_count=Sum("error_count"),
                total=Sum("total"),
            )
            .order_by("day")
        )
        row_map = {row["day"]: row for row in rows if row["day"]}
        points = []
        for offset in range(days):
            day = (start + timedelta(days=offset)).date()
            row = row_map.get(day)
            if row:
                total = row["total"] or 0
                points.append(
                    {
                        "date": day.strftime("%m-%d"),
                        "runs": row["runs"],
                        "passed": row["passed"] or 0,
                        "failed": row["failed"] or 0,
                        "error_count": row["error_count"] or 0,
                        "pass_rate": round((row["passed"] or 0) / total * 100, 1)
                        if total
                        else 0.0,
                    }
                )
            else:
                points.append(
                    {
                        "date": day.strftime("%m-%d"),
                        "runs": 0,
                        "passed": 0,
                        "failed": 0,
                        "error_count": 0,
                        "pass_rate": 0.0,
                    }
                )
        return Response({"days": days, "points": points})

    @action(detail=False, methods=["get"], url_path="flaky")
    def flaky(self, request):
        """不稳定用例排行：近 N 天内既通过又失败的用例，按不稳定度排序。"""
        try:
            days = min(max(int(request.query_params.get("days", 14)), 1), 90)
        except (TypeError, ValueError):
            days = 14
        try:
            limit = min(max(int(request.query_params.get("limit", 10)), 1), 50)
        except (TypeError, ValueError):
            limit = 10

        start = timezone.now() - timedelta(days=days)
        queryset = self.get_queryset().filter(created_at__gte=start)
        project_id = request.query_params.get("project")
        if project_id:
            queryset = queryset.filter(project_id=project_id)

        rows = (
            CaseResult.objects.filter(run__in=queryset.values("id"), case__isnull=False)
            .values("case_id")
            .annotate(
                case_name=Max("case_name"),
                module=Max("module"),
                runs=Count("id"),
                # 偶发通过（自动重跑成功）单独统计，避免把「抖动」算成干净通过
                passed=Count(
                    "id",
                    filter=Q(status=CaseResult.Status.PASSED, flaky=False),
                ),
                flaky=Count("id", filter=Q(flaky=True)),
                failed=Count(
                    "id",
                    filter=Q(
                        status__in=[CaseResult.Status.FAILED, CaseResult.Status.ERROR]
                    ),
                ),
                skipped=Count("id", filter=Q(status=CaseResult.Status.SKIPPED)),
            )
            .filter(runs__gte=2)
            # 偶发通过（首轮失败重跑成功）同样属于不稳定信号，不能漏掉
            .filter(Q(failed__gt=0) | Q(flaky__gt=0))
        )

        items = []
        for row in rows:
            executed = row["passed"] + row["flaky"] + row["failed"]
            items.append(
                {
                    "case_id": row["case_id"],
                    "case_name": row["case_name"],
                    "module": row["module"],
                    "runs": row["runs"],
                    "passed": row["passed"],
                    "flaky": row["flaky"],
                    "failed": row["failed"],
                    "skipped": row["skipped"],
                    "pass_rate": round(
                        (row["passed"] + row["flaky"]) / executed * 100, 1
                    )
                    if executed
                    else 0.0,
                    # 不稳定度：失败与偶发各算一次抖动，50% 通过 50% 失败为 100；
                    # 偶发通过（重跑成功）计入「通过向」，否则自动重跑的抖动会被漏掉
                    "flaky_score": round(
                        min(
                            row["passed"] + row["flaky"],
                            row["failed"] + row["flaky"],
                        )
                        * 2
                        / row["runs"]
                        * 100,
                        1,
                    )
                    if row["runs"]
                    else 0.0,
                }
            )

        items.sort(key=lambda item: (-item["flaky_score"], -item["runs"]))
        items = items[:limit]

        latest: dict[int, CaseResult] = {}
        if items:
            for result in (
                CaseResult.objects.filter(
                    run__in=queryset.values("id"),
                    case_id__in=[item["case_id"] for item in items],
                )
                .select_related("run")
                .order_by("case_id", "-run__created_at", "-id")
            ):
                latest.setdefault(result.case_id, result)

        for item in items:
            result = latest.get(item["case_id"])
            item["last_status"] = result.status if result else ""
            item["last_run_id"] = result.run_id if result else None
            item["last_run_at"] = result.run.created_at if result else None

        return Response({"days": days, "limit": limit, "results": items})

    @action(
        detail=True,
        methods=["patch"],
        url_path=r"cases/(?P<result_id>\d+)/failure-type",
    )
    def set_failure_type(self, request, pk=None, result_id=None):
        """人工修正失败分类，弥补自动判定偏差。"""
        run = self.get_object()
        result = run.case_results.filter(id=result_id).first()
        if result is None:
            return Response(
                {"message": "用例结果不存在"}, status=status.HTTP_404_NOT_FOUND
            )
        payload = request.data or {}
        if "failure_type" not in payload:
            return Response(
                {"message": "请提供 failure_type"}, status=status.HTTP_400_BAD_REQUEST
            )
        value = str(payload.get("failure_type") or "")
        valid = [choice for choice, _ in CaseResult.FailureType.choices]
        if value not in valid:
            return Response(
                {"message": "失败分类不合法", "choices": [item for item in valid if item]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        previous = result.failure_type
        result.failure_type = value
        result.save(update_fields=["failure_type"])
        self.log_action(
            action="修正失败分类",
            action_code="update",
            target_type="case_result",
            target_name=result.case_name,
            detail={
                "run_id": run.id,
                "result_id": result.id,
                "from": previous,
                "to": value,
            },
        )
        return Response(CaseResultSerializer(result).data)

    @action(detail=True, methods=["get"], url_path="artifacts")
    def artifacts(self, request, pk=None):
        """UI 用例失败产物（截图/trace/录屏），按浏览器维度返回。"""
        from apps.executions.models import CaseArtifact
        from apps.executions.serializers import CaseArtifactSerializer

        run = self.get_object()
        rows = CaseArtifact.objects.filter(run=run).order_by("case_id", "browser", "kind")
        browser = request.query_params.get("browser")
        if browser:
            rows = rows.filter(browser=browser)
        case_id = request.query_params.get("case")
        if case_id:
            rows = rows.filter(case_id=case_id)
        kind = request.query_params.get("kind")
        if kind:
            rows = rows.filter(kind=kind)
        serializer = CaseArtifactSerializer(rows, many=True, context={"request": request})
        browsers = sorted(
            {item.browser for item in CaseArtifact.objects.filter(run=run) if item.browser}
        )
        return Response({"browsers": browsers, "results": serializer.data})

    @action(
        detail=True,
        methods=["get"],
        url_path=r"artifacts/(?P<artifact_id>\d+)/download",
    )
    def artifact_download(self, request, pk=None, artifact_id=None):
        """按需返回产物文件：截图/录屏内联预览，trace 作为附件下载。"""
        from apps.executions.models import CaseArtifact

        run = self.get_object()
        artifact = CaseArtifact.objects.filter(run=run, id=artifact_id).first()
        if artifact is None:
            return Response(
                {"message": "产物不存在"}, status=status.HTTP_404_NOT_FOUND
            )
        root = settings.UI_ARTIFACT_DIR.resolve()
        try:
            target = Path(artifact.file_path).resolve()
        except OSError:
            target = None
        if target is None or not target.is_relative_to(root) or not target.is_file():
            return Response(
                {"message": "产物文件不可用"}, status=status.HTTP_404_NOT_FOUND
            )
        inline = artifact.kind in {
            CaseArtifact.Kind.SCREENSHOT,
            CaseArtifact.Kind.VIDEO,
        }
        content_type = (
            "image/png"
            if artifact.kind == CaseArtifact.Kind.SCREENSHOT
            else "video/webm"
            if artifact.kind == CaseArtifact.Kind.VIDEO
            else "application/zip"
        )
        return FileResponse(
            open(target, "rb"),
            content_type=content_type,
            as_attachment=not inline,
            filename=target.name if not inline else None,
        )

    @action(detail=True, methods=["get"], url_path="report")
    def report(self, request, pk=None):
        run = self.get_object()
        report = Report.objects.filter(run=run).first()
        if not report:
            return Response({"message": "报告尚未生成"}, status=status.HTTP_404_NOT_FOUND)
        return Response(ReportSerializer(report).data)

    @action(detail=True, methods=["post"], url_path="report-ticket")
    def report_ticket(self, request, pk=None):
        """签发短期有效的 Allure HTML 报告访问链接。"""
        run = self.get_object()
        report_dir = ensure_allure_html(run)
        if not report_dir or not (report_dir / "index.html").exists():
            if getattr(run, "report", None) is None:
                message = "该执行没有归档的 Allure 结果，无法生成在线报告"
            else:
                message = "Allure HTML 报告生成失败，请检查服务端 allure 命令与 Java 环境"
            return Response(
                {"message": message},
                status=status.HTTP_409_CONFLICT,
            )
        ticket = signing.dumps({"run_id": run.id}, salt="allure-report")
        relative = f"/api/v1/runs/{run.id}/report/{ticket}/index.html"
        return Response(
            {
                "url": request.build_absolute_uri(relative),
                "expires_in": settings.ALLURE_TICKET_MAX_AGE,
            }
        )

    @action(detail=True, methods=["get"], url_path="report/download")
    def download_report(self, request, pk=None):
        """以附件流式返回 Allure 报告，前端携带 JWT 直接下载。"""
        run = self.get_object()
        report = Report.objects.filter(run=run).first()
        if not report:
            return Response({"message": "报告尚未生成"}, status=status.HTTP_404_NOT_FOUND)
        local_file = report_local_file(report)
        if not local_file or not local_file.exists():
            return Response({"message": "报告文件不可用"}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(
            open(local_file, "rb"),
            as_attachment=True,
            filename=f"{run.code}_allure.zip",
        )


class SchedulerStatusView(APIView):
    """定时调度与执行队列状态，用于排查定时任务是否生效。"""

    permission_classes = [IsAuthenticated, CapabilityPermission]

    def get_required_capability(self) -> str:
        return "setting:read"

    def get(self, request):
        from celery import current_app
        from croniter import croniter
        from datetime import datetime

        from apps.common.redis_store import get_client
        from apps.suites.models import TestSuite

        workers = []
        try:
            # 超时放宽：worker 正忙于执行长任务时 ping 响应可能偏慢
            for item in current_app.control.ping(timeout=3.0) or []:
                for name in item:
                    workers.append({"name": name, "status": "online"})
        except Exception:
            workers = []

        try:
            queue_length = int(get_client().llen("celery"))
        except Exception:
            queue_length = 0

        active_runs = TestRun.objects.filter(
            status__in=[TestRun.Status.PENDING, TestRun.Status.RUNNING]
        ).count()

        suites = TestSuite.objects.select_related("project", "environment").filter(
            enabled=True, schedule_cron__gt=""
        ).order_by("id")
        scheduled = []
        for suite in suites[:50]:
            try:
                next_at = croniter(
                    suite.schedule_cron, timezone.localtime()
                ).get_next(datetime)
            except Exception:
                next_at = None
            scheduled.append(
                {
                    "id": suite.id,
                    "name": suite.name,
                    "project": suite.project.name if suite.project else "",
                    "environment": suite.environment.name if suite.environment else None,
                    "schedule_cron": suite.schedule_cron,
                    "next_run_at": next_at,
                    "last_run_at": suite.last_run_at,
                    "last_status": suite.last_status,
                }
            )

        return Response(
            {
                "workers": workers,
                "worker_online": bool(workers),
                "queue_length": queue_length,
                "active_runs": active_runs,
                "beat_tasks": [
                    {
                        "name": key,
                        "task": value.get("task", ""),
                        "schedule": value.get("schedule"),
                    }
                    for key, value in settings.CELERY_BEAT_SCHEDULE.items()
                ],
                "scheduled_suites": scheduled,
            }
        )


class CiTriggerView(APIView):
    """CI 触发执行：使用系统设置中的 CI 令牌，不依赖登录态。"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        from apps.common.models import SystemSetting

        expected = (
            SystemSetting.objects.filter(key="ci_token").first()
            or SystemSetting.objects.create(key="ci_token", value={})
        )
        token = (expected.value or {}).get("token", "")
        provided = request.headers.get("X-API-Token", "")
        if not token or not provided or not compare_digest(token, provided):
            return Response(
                {"message": "CI 令牌无效，请在系统设置 - CI 集成中获取"},
                status=status.HTTP_403_FORBIDDEN,
            )

        from apps.environments.models import Environment
        from apps.executions.services import create_run, create_suite_run, enqueue_run
        from apps.suites.models import TestSuite
        from apps.testcases.models import TestCase

        payload = request.data or {}
        suite_id = payload.get("suite")
        case_ids = payload.get("cases") or []
        environment_id = payload.get("environment")

        if suite_id:
            suite = TestSuite.objects.filter(id=suite_id).first()
            if not suite:
                return Response({"message": "套件不存在"}, status=status.HTTP_404_NOT_FOUND)
            environment_id = environment_id or suite.environment_id
            if not environment_id:
                return Response(
                    {"message": "套件未绑定执行环境，请在套件中指定或在请求中传 environment"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            run = create_suite_run(
                suite=suite,
                environment_id=environment_id,
                user=None,
                trigger=TestRun.Trigger.CI,
            )
            enqueue_run(run)
            return Response(
                {"run_id": run.id, "run_no": run.code, "total": run.total},
                status=status.HTTP_201_CREATED,
            )

        if case_ids:
            environment = (
                Environment.objects.filter(id=environment_id).first()
                if environment_id
                else None
            )
            if not environment:
                return Response(
                    {"message": "请提供有效的执行环境 environment"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            cases = list(
                TestCase.objects.filter(id__in=case_ids, project=environment.project)
            )
            if not cases:
                return Response(
                    {"message": "用例不存在或不属于该环境所在项目"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            run = create_run(
                project=environment.project,
                environment=environment,
                cases=cases,
                user=None,
                trigger=TestRun.Trigger.CI,
                name="CI 触发执行",
            )
            enqueue_run(run)
            return Response(
                {"run_id": run.id, "run_no": run.code, "total": run.total},
                status=status.HTTP_201_CREATED,
            )

        return Response(
            {"message": "请提供 suite（套件ID）或 cases（用例ID数组）"},
            status=status.HTTP_400_BAD_REQUEST,
        )


def allure_report_view(request, run_id: int, ticket: str, asset: str = "index.html"):
    """通过签名链接访问 Allure 静态报告，无需在浏览器携带 JWT。"""
    try:
        payload = signing.loads(
            ticket, salt="allure-report", max_age=settings.ALLURE_TICKET_MAX_AGE
        )
    except signing.SignatureExpired:
        return HttpResponse(
            "报告链接已过期，请回到平台重新打开",
            status=403,
            content_type="text/plain; charset=utf-8",
        )
    except signing.BadSignature:
        return HttpResponse(
            "报告链接无效", status=403, content_type="text/plain; charset=utf-8"
        )
    if int(payload.get("run_id") or 0) != int(run_id):
        return HttpResponse(
            "报告链接无效", status=403, content_type="text/plain; charset=utf-8"
        )

    root = allure_html_dir(run_id).resolve()
    target = (root / asset).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        return HttpResponse(
            "报告文件不存在", status=404, content_type="text/plain; charset=utf-8"
        )
    content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    response = FileResponse(open(target, "rb"), content_type=content_type)
    response["Cache-Control"] = "private, max-age=300"
    response["X-Content-Type-Options"] = "nosniff"
    return response

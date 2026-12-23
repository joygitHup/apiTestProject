"""仪表盘与平台设置接口。"""
from __future__ import annotations

from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.models import AuditLog, SystemSetting
from apps.common.pagination import StandardPagination
from apps.common.permissions import CapabilityPermission
from apps.common.serializers import AuditLogSerializer
from apps.common.settings_defaults import DEFAULT_SETTINGS


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """审计日志查询。"""

    queryset = AuditLog.objects.select_related("user")
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated, CapabilityPermission]
    pagination_class = StandardPagination
    search_fields = ["username", "action", "target_name"]
    filterset_fields = ["action_code", "target_type"]

    def get_required_capability(self) -> str:
        return "audit:read"



class HealthView(APIView):
    """健康检查，供部署探活使用。"""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        from apps.common.redis_store import get_client

        redis_ok = False
        try:
            redis_ok = bool(get_client().ping())
        except Exception:
            redis_ok = False
        return Response({"status": "ok", "redis": redis_ok})


class SystemSettingsView(APIView):
    """平台配置读写：执行参数、安全策略等。"""

    permission_classes = [IsAuthenticated, CapabilityPermission]

    def get_required_capability(self):
        return "setting:read" if self.request.method in ("GET", "HEAD", "OPTIONS") else "setting:manage"

    def get(self, request):
        settings_map = {
            item.key: item.value for item in SystemSetting.objects.all()
        }
        for key, value in DEFAULT_SETTINGS.items():
            settings_map.setdefault(key, value)
        return Response(settings_map)

    def put(self, request):
        payload = request.data or {}
        if not isinstance(payload, dict):
            return Response({"message": "请求体必须为对象"}, status=400)
        updated = []
        for key, value in payload.items():
            if key not in DEFAULT_SETTINGS:
                continue
            item, _ = SystemSetting.objects.update_or_create(
                key=key,
                defaults={"value": value, "updated_by": request.user},
            )
            updated.append(item.key)
        return Response(
            {
                "message": "配置已更新",
                "updated": updated,
                "settings": {
                    item.key: item.value for item in SystemSetting.objects.all()
                },
            }
        )


class CiTokenView(APIView):
    """CI 触发令牌的查看与重置，仅平台配置管理员可访问。"""

    permission_classes = [IsAuthenticated, CapabilityPermission]

    def get_required_capability(self):
        return "setting:manage"

    def _get_or_create(self, reset: bool = False):
        import secrets

        setting, _ = SystemSetting.objects.get_or_create(
            key="ci_token",
            defaults={"value": {}, "description": "CI 触发令牌"},
        )
        value = dict(setting.value or {})
        if reset or not value.get("token"):
            value["token"] = secrets.token_urlsafe(32)
            setting.value = value
            setting.save(update_fields=["value", "updated_at"])
        return setting

    def get(self, request):
        setting = self._get_or_create()
        return Response(
            {
                "token": setting.value.get("token"),
                "updated_at": setting.updated_at,
            }
        )

    def post(self, request):
        setting = self._get_or_create(reset=True)
        return Response(
            {
                "token": setting.value.get("token"),
                "updated_at": setting.updated_at,
            }
        )


class DashboardView(APIView):
    """仪表盘概览：统计卡片、执行趋势、模块分布、最近执行（60 秒缓存）。"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.conf import settings
        from django.core.cache import cache

        from apps.common.caching import dashboard_version

        user = request.user
        cache_key = f"dashboard:summary:{user.id}:{dashboard_version()}"
        cached = cache.get(cache_key)
        if cached is not None:
            return Response(cached)

        payload = self._build(user)
        cache.set(cache_key, payload, int(getattr(settings, "DASHBOARD_CACHE_TTL", 60)))
        return Response(payload)

    def _build(self, user) -> dict:
        from apps.apis.models import ApiDefinition
        from apps.executions.models import TestRun
        from apps.projects.models import ProjectMember
        from apps.testcases.models import TestCase

        now = timezone.localtime()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=6)

        project_ids = None
        if not user.is_platform_admin:
            project_ids = list(
                ProjectMember.objects.filter(user=user).values_list("project_id", flat=True)
            )

        api_qs = ApiDefinition.objects.all()
        case_qs = TestCase.objects.all()
        run_qs = TestRun.objects.all()
        if project_ids is not None:
            api_qs = api_qs.filter(project_id__in=project_ids)
            case_qs = case_qs.filter(project_id__in=project_ids)
            run_qs = run_qs.filter(project_id__in=project_ids)

        recent_run_qs = run_qs.filter(created_at__gte=week_start)
        totals = recent_run_qs.aggregate(
            passed=Sum("passed"), total=Sum("total"), failed=Sum("failed")
        )
        total = totals["total"] or 0
        passed = totals["passed"] or 0
        pass_rate = round(passed / total * 100, 1) if total else 0.0

        trend = (
            recent_run_qs.annotate(day=TruncDate("created_at"))
            .values("day")
            .annotate(passed=Sum("passed"), failed=Sum("failed"))
            .order_by("day")
        )
        trend_map = {
            row["day"].strftime("%m-%d"): {
                "date": row["day"].strftime("%m-%d"),
                "passed": row["passed"] or 0,
                "failed": row["failed"] or 0,
            }
            for row in trend
            if row["day"]
        }
        trend_list = []
        for offset in range(7):
            day = (week_start + timedelta(days=offset)).date()
            key = day.strftime("%m-%d")
            trend_list.append(trend_map.get(key, {"date": key, "passed": 0, "failed": 0}))

        from apps.executions.models import CaseResult

        module_qs = CaseResult.objects.filter(
            run__created_at__gte=week_start,
            status__in=["passed", "failed", "error"],
        )
        if project_ids is not None:
            module_qs = module_qs.filter(run__project_id__in=project_ids)
        module_rows = (
            module_qs.values("module")
            .annotate(
                passed=Count("id", filter=Q(status="passed")),
                failed=Count("id", filter=Q(status__in=["failed", "error"])),
            )
            .order_by("-passed")[:8]
        )

        recent_runs = run_qs.select_related("environment").order_by("-created_at")[:6]

        return {
            "stats": {
                "api_total": api_qs.count(),
                "case_total": case_qs.count(),
                "today_runs": run_qs.filter(created_at__gte=today_start).count(),
                "pass_rate": pass_rate,
            },
            "trend": trend_list,
            "module_distribution": [
                {
                    "module": row["module"] or "未分组",
                    "passed": row["passed"],
                    "failed": row["failed"],
                }
                for row in module_rows
            ],
            "recent_runs": [
                {
                    "id": run.code,
                    "run_id": run.id,
                    "suite": run.name,
                    "environment": run.environment.name if run.environment else "",
                    "status": run.status,
                    "pass_rate": run.pass_rate,
                    "duration_ms": run.duration_ms,
                    "created_at": run.created_at,
                }
                for run in recent_runs
            ],
        }


class MetricsView(APIView):
    """轻量运行指标：默认 JSON，?prometheus=1 输出 Prometheus 文本格式。"""

    permission_classes = [IsAuthenticated, CapabilityPermission]

    def get_required_capability(self) -> str:
        return "setting:read"

    def get(self, request):
        from apps.common.redis_store import get_client
        from apps.executions.models import TestRun

        now = timezone.localtime()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        status_rows = {
            row["status"]: row["count"]
            for row in TestRun.objects.values("status").annotate(count=Count("id"))
        }
        today_runs = TestRun.objects.filter(created_at__gte=today_start)
        today_total = today_runs.count()
        today_passed = today_runs.filter(status=TestRun.Status.PASSED).count()
        try:
            queue_length = int(get_client().llen("celery"))
        except Exception:
            queue_length = 0
        active_runs = TestRun.objects.filter(
            status__in=[TestRun.Status.PENDING, TestRun.Status.RUNNING]
        ).count()

        data = {
            "timestamp": now.isoformat(),
            "runs_by_status": status_rows,
            "runs_today": today_total,
            "runs_today_passed": today_passed,
            "pass_rate_today": round(today_passed / today_total * 100, 1)
            if today_total
            else 0.0,
            "active_runs": active_runs,
            "queue_length": queue_length,
        }

        if (request.query_params.get("prometheus") or "").lower() in {"1", "true", "yes"}:
            lines = [
                "# HELP apitest_runs_total 执行记录总数（按状态）",
                "# TYPE apitest_runs_total gauge",
            ]
            for status_name, count in status_rows.items():
                lines.append(f'apitest_runs_total{{status="{status_name}"}} {count}')
            lines.extend(
                [
                    "# HELP apitest_runs_today 今日执行数",
                    "# TYPE apitest_runs_today gauge",
                    f"apitest_runs_today {today_total}",
                    "# HELP apitest_active_runs 进行中执行数",
                    "# TYPE apitest_active_runs gauge",
                    f"apitest_active_runs {active_runs}",
                    "# HELP apitest_queue_length 任务队列长度",
                    "# TYPE apitest_queue_length gauge",
                    f"apitest_queue_length {queue_length}",
                ]
            )
            return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")

        return Response(data)

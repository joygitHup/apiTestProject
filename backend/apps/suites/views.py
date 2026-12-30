"""套件接口与批量执行。"""
from django.db import transaction
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.viewset import BaseModelViewSet
from apps.suites.models import SuiteCase, TestSuite
from apps.suites.serializers import TestSuiteSerializer


class TestSuiteViewSet(BaseModelViewSet):
    queryset = TestSuite.objects.select_related(
        "project", "environment", "owner"
    ).prefetch_related("suite_cases__case")
    serializer_class = TestSuiteSerializer
    capability_namespace = "suite"
    project_field = "project"
    search_fields = ["name", "description"]
    filterset_fields = ["project", "environment", "enabled"]
    ordering_fields = ["created_at", "updated_at", "name", "last_run_at"]

    def get_required_capability(self) -> str:
        if self.action == "run":
            return "run:execute"
        if self.action == "duplicate":
            return "suite:write"
        return super().get_required_capability()

    @action(detail=True, methods=["post"], url_path="duplicate")
    def duplicate(self, request, pk=None):
        """复制套件与其用例集合，副本默认关闭定时任务。"""
        source = self.get_object()
        base_name = (request.data.get("name") or f"{source.name} 副本").strip()
        name = base_name
        index = 2
        while TestSuite.objects.filter(project=source.project, name=name).exists():
            name = f"{base_name}{index}"
            index += 1
        with transaction.atomic():
            clone = TestSuite.objects.create(
                project=source.project,
                name=name,
                description=source.description,
                environment=source.environment,
                schedule_cron=source.schedule_cron,
                enabled=False,
                is_parallel=source.is_parallel,
                max_parallel=source.max_parallel,
                stop_on_failure=source.stop_on_failure,
                rerun_failures=source.rerun_failures,
                tags=source.tags,
                owner=request.user,
            )
            for item in source.suite_cases.all():
                SuiteCase.objects.create(
                    suite=clone, case_id=item.case_id, order=item.order
                )
        self.log_action(
            action="复制测试套件",
            action_code="create",
            instance=clone,
            detail={"source_suite_id": source.id},
        )
        return Response(
            TestSuiteSerializer(clone).data, status=status.HTTP_201_CREATED
        )

    def perform_create(self, serializer):
        self.assert_project_writable(serializer.validated_data.get(self.project_field))
        suite = serializer.save(owner=self.request.user)
        self.log_action(
            action="创建测试套件",
            action_code="create",
            instance=suite,
        )

    @action(detail=True, methods=["post"], url_path="run")
    def run(self, request, pk=None):
        """按套件批量执行，Worker 级并行 + pytest-xdist 用例级并行。"""
        from apps.executions.services import (
            create_suite_run,
            enqueue_run,
            normalize_ui_browsers,
        )

        suite = self.get_object()
        if not suite.suite_cases.exists():
            return Response(
                {"message": "套件内暂无用例"}, status=status.HTTP_400_BAD_REQUEST
            )
        environment_id = request.data.get("environment") or suite.environment_id
        if not environment_id:
            return Response(
                {"message": "请指定执行环境"}, status=status.HTTP_400_BAD_REQUEST
            )
        overrides = {
            key: request.data[key]
            for key in ("is_parallel", "max_parallel", "stop_on_failure", "rerun_failures")
            if key in request.data
        }
        try:
            browsers = normalize_ui_browsers(request.data.get("ui_browsers"))
        except ValueError as exc:
            return Response(
                {"message": str(exc)}, status=status.HTTP_400_BAD_REQUEST
            )
        if browsers:
            overrides["ui_browsers"] = browsers
        run = create_suite_run(
            suite=suite,
            environment_id=environment_id,
            user=request.user,
            trigger=request.data.get("trigger", "manual"),
            overrides=overrides,
        )
        enqueue_run(run)
        self.log_action(
            action="执行测试套件",
            action_code="execute",
            target_type="test_run",
            target_name=suite.name,
            detail={"run_id": run.id, "environment_id": environment_id},
        )
        return Response(
            {
                "run_id": run.id,
                "run_no": run.code,
                "status": run.status,
                "total": run.total,
            },
            status=status.HTTP_201_CREATED,
        )

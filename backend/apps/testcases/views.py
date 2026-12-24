"""用例接口。"""
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.viewset import BaseModelViewSet
from apps.testcases.models import TestCase
from apps.testcases.serializers import TestCaseSerializer


class TestCaseViewSet(BaseModelViewSet):
    queryset = TestCase.objects.select_related("project", "data_set", "owner")
    serializer_class = TestCaseSerializer
    capability_namespace = "case"
    project_field = "project"
    search_fields = ["name", "module", "description"]
    filterset_fields = [
        "project",
        "module",
        "priority",
        "status",
        "mode",
        "data_driven",
        "review_status",
    ]
    ordering_fields = ["created_at", "updated_at", "name", "priority", "last_run_at"]

    def get_queryset(self):
        queryset = super().get_queryset()
        # 按接口筛选：匹配首个步骤引用的接口
        api_id = self.request.query_params.get("api_id")
        if api_id and str(api_id).isdigit():
            queryset = queryset.filter(steps__0__api_id=int(api_id))
        return queryset

    def get_required_capability(self) -> str:
        if self.action in {"run", "bulk_run"}:
            return "run:execute"
        if self.action in {"duplicate", "bulk_delete", "bulk_review"}:
            return "case:write"
        return super().get_required_capability()

    def perform_create(self, serializer):
        self.assert_project_writable(serializer.validated_data.get(self.project_field))
        instance = serializer.save(owner=self.request.user)
        self.log_action(
            action=f"创建{instance._meta.verbose_name}",
            action_code="create",
            instance=instance,
        )

    def perform_update(self, serializer):
        self.assert_project_writable(
            getattr(serializer.instance, self.project_field, None)
        )
        instance = serializer.save(version=serializer.instance.version + 1)
        self.log_action(
            action=f"修改{instance._meta.verbose_name}",
            action_code="update",
            instance=instance,
        )

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        """批量删除用例，返回成功与跳过的数量。"""
        ids = request.data.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return Response(
                {"message": "请选择要删除的用例"}, status=status.HTTP_400_BAD_REQUEST
            )
        queryset = self.get_queryset().filter(id__in=ids)
        deleted = 0
        for case in queryset:
            case.delete()
            deleted += 1
        self.log_action(
            action="批量删除测试用例",
            action_code="delete",
            target_type="test_case",
            target_name=f"{deleted} 个用例",
            detail={"ids": ids, "deleted": deleted},
        )
        return Response({"deleted": deleted, "skipped": len(ids) - deleted})

    @action(detail=False, methods=["post"], url_path="bulk-run")
    def bulk_run(self, request):
        """选中多个用例批量执行（同一项目、指定环境）。"""
        from apps.environments.models import Environment
        from apps.executions.services import create_run, enqueue_run

        payload = request.data or {}
        ids = payload.get("ids") or []
        environment_id = payload.get("environment")
        if not isinstance(ids, list) or not ids:
            return Response(
                {"message": "请选择要执行的用例"}, status=status.HTTP_400_BAD_REQUEST
            )
        if not environment_id:
            return Response(
                {"message": "请指定执行环境"}, status=status.HTTP_400_BAD_REQUEST
            )
        cases = list(self.get_queryset().filter(id__in=ids).select_related("project"))
        if not cases:
            return Response(
                {"message": "用例不存在或无权访问"}, status=status.HTTP_400_BAD_REQUEST
            )
        project_ids = {case.project_id for case in cases}
        if len(project_ids) > 1:
            return Response(
                {"message": "请选择同一项目下的用例"}, status=status.HTTP_400_BAD_REQUEST
            )
        project = cases[0].project
        environment = Environment.objects.filter(
            id=environment_id, project=project
        ).first()
        if environment is None:
            return Response(
                {"message": "执行环境不存在或不属于当前项目"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        run = create_run(
            project=project,
            environment=environment,
            cases=cases,
            user=request.user,
            trigger="manual",
            name=payload.get("name") or f"批量执行 {len(cases)} 个用例",
        )
        enqueue_run(run)
        self.log_action(
            action="批量执行用例",
            action_code="execute",
            target_type="test_run",
            target_name=run.code,
            detail={"run_id": run.id, "case_ids": [case.id for case in cases]},
        )
        return Response(
            {"run_id": run.id, "run_no": run.code, "total": run.total},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="bulk-review")
    def bulk_review(self, request):
        """批量审核用例：通过 / 需修改 / 重置待评审。"""
        payload = request.data or {}
        ids = payload.get("ids") or []
        review_status = payload.get("review_status") or ""
        allowed = {choice for choice, _ in TestCase.ReviewStatus.choices}
        if not isinstance(ids, list) or not ids:
            return Response(
                {"message": "请选择要审核的用例"}, status=status.HTTP_400_BAD_REQUEST
            )
        if review_status not in allowed:
            return Response(
                {"message": f"评审状态需为 {sorted(allowed)}"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        queryset = self.get_queryset().filter(id__in=ids)
        updated = queryset.update(
            review_status=review_status,
            reviewed_by=request.user,
            reviewed_at=timezone.now(),
            review_remark=str(payload.get("remark") or "")[:255],
        )
        self.log_action(
            action="批量审核用例",
            action_code="review",
            target_type="test_case",
            target_name=f"{updated} 个用例",
            detail={"ids": ids, "review_status": review_status},
        )
        return Response({"updated": updated, "review_status": review_status})

    @action(detail=True, methods=["post"], url_path="duplicate")
    def duplicate(self, request, pk=None):
        """复制用例，自动生成不重复的副本名称。"""
        source = self.get_object()
        base_name = (request.data.get("name") or f"{source.name} 副本").strip()
        name = base_name
        index = 2
        while TestCase.objects.filter(project=source.project, name=name).exists():
            name = f"{base_name}{index}"
            index += 1
        clone = TestCase.objects.create(
            project=source.project,
            name=name,
            module=source.module,
            priority=source.priority,
            status=source.status,
            tags=source.tags,
            description=source.description,
            mode=source.mode,
            steps=source.steps,
            setup_steps=source.setup_steps,
            teardown_steps=source.teardown_steps,
            variables=source.variables,
            code=source.code,
            data_set=source.data_set,
            data_driven=source.data_driven,
            owner=request.user,
        )
        self.log_action(
            action="复制测试用例",
            action_code="create",
            instance=clone,
            detail={"source_case_id": source.id},
        )
        return Response(
            TestCaseSerializer(clone).data, status=status.HTTP_201_CREATED
        )

    @action(detail=True, methods=["post"], url_path="run")
    def run(self, request, pk=None):
        """单用例快捷执行，创建一次性执行记录并进入队列。"""
        from apps.executions.services import create_single_case_run, enqueue_run

        case = self.get_object()
        environment_id = request.data.get("environment")
        if not environment_id:
            return Response(
                {"message": "请指定执行环境"}, status=status.HTTP_400_BAD_REQUEST
            )
        run = create_single_case_run(
            case=case,
            environment_id=environment_id,
            user=request.user,
            trigger="manual",
        )
        enqueue_run(run)
        self.log_action(
            action="执行用例",
            action_code="execute",
            target_type="test_run",
            target_name=case.name,
            detail={"run_id": run.id, "environment_id": environment_id},
        )
        return Response(
            {"run_id": run.id, "run_no": run.code, "status": run.status},
            status=status.HTTP_201_CREATED,
        )

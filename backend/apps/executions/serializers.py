"""执行记录序列化。"""
from rest_framework import serializers

from apps.executions.models import CaseArtifact, CaseResult, TestRun
from apps.reports.serializers import ReportSerializer


class CaseArtifactSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = CaseArtifact
        fields = [
            "id",
            "run",
            "case_result",
            "case_id",
            "case_name",
            "browser",
            "kind",
            "size",
            "created_at",
            "url",
        ]

    def get_url(self, obj) -> str:
        path = f"/api/v1/runs/{obj.run_id}/artifacts/{obj.id}/download/"
        request = self.context.get("request")
        return request.build_absolute_uri(path) if request else path


class CaseResultSerializer(serializers.ModelSerializer):
    case_priority = serializers.SerializerMethodField()
    case_kind = serializers.SerializerMethodField()

    class Meta:
        model = CaseResult
        fields = [
            "id",
            "run",
            "case",
            "case_name",
            "module",
            "case_priority",
            "case_kind",
            "status",
            "duration_ms",
            "error_message",
            "failure_type",
            "steps",
            "browser_results",
            "flaky",
            "order",
        ]

    def get_case_priority(self, obj) -> str:
        case = obj.case
        return case.priority if case else ""

    def get_case_kind(self, obj) -> str:
        case = obj.case
        return case.kind if case else ""


class TestRunSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)
    case_kinds = serializers.SerializerMethodField()
    project_name = serializers.CharField(source="project.name", read_only=True)
    suite_name = serializers.CharField(source="suite.name", read_only=True)
    environment_name = serializers.CharField(source="environment.name", read_only=True)
    triggered_by_name = serializers.CharField(
        source="triggered_by.display_name", read_only=True, default=""
    )
    assignee_name = serializers.CharField(
        source="assignee.display_name", read_only=True, default=""
    )

    class Meta:
        model = TestRun
        fields = [
            "id",
            "code",
            "case_kinds",
            "project",
            "project_name",
            "suite",
            "suite_name",
            "environment",
            "environment_name",
            "name",
            "trigger",
            "status",
            "total",
            "passed",
            "failed",
            "skipped",
            "error_count",
            "pass_rate",
            "duration_ms",
            "started_at",
            "finished_at",
            "triggered_by",
            "triggered_by_name",
            "assignee",
            "assignee_name",
            "options",
            "error_message",
            "remark",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_case_kinds(self, obj) -> list[str]:
        """本次执行涉及的用例类型（api/ui），便于报告列表区分接口执行与 UI 执行。"""
        kinds = set(
            obj.case_results.exclude(case__isnull=True)
            .values_list("case__kind", flat=True)
            .distinct()
        )
        return [kind for kind in ("api", "ui") if kind in kinds]


class TestRunDetailSerializer(TestRunSerializer):
    case_results = CaseResultSerializer(many=True, read_only=True)
    report = ReportSerializer(read_only=True)

    class Meta(TestRunSerializer.Meta):
        fields = TestRunSerializer.Meta.fields + ["case_results", "report"]

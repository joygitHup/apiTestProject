"""执行记录序列化。"""
from rest_framework import serializers

from apps.executions.models import CaseResult, TestRun
from apps.reports.serializers import ReportSerializer


class CaseResultSerializer(serializers.ModelSerializer):
    case_priority = serializers.SerializerMethodField()

    class Meta:
        model = CaseResult
        fields = [
            "id",
            "run",
            "case",
            "case_name",
            "module",
            "case_priority",
            "status",
            "duration_ms",
            "error_message",
            "failure_type",
            "steps",
            "order",
        ]

    def get_case_priority(self, obj) -> str:
        case = obj.case
        return case.priority if case else ""


class TestRunSerializer(serializers.ModelSerializer):
    code = serializers.CharField(read_only=True)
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


class TestRunDetailSerializer(TestRunSerializer):
    case_results = CaseResultSerializer(many=True, read_only=True)
    report = ReportSerializer(read_only=True)

    class Meta(TestRunSerializer.Meta):
        fields = TestRunSerializer.Meta.fields + ["case_results", "report"]

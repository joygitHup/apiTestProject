"""套件序列化，支持 case_ids 批量维护用例。"""
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from apps.suites.models import SuiteCase, TestSuite
from apps.testcases.models import TestCase


class SuiteCaseSerializer(serializers.ModelSerializer):
    case_name = serializers.CharField(source="case.name", read_only=True)
    module = serializers.CharField(source="case.module", read_only=True)
    priority = serializers.CharField(source="case.priority", read_only=True)
    case_kind = serializers.CharField(source="case.kind", read_only=True)

    class Meta:
        model = SuiteCase
        fields = ["id", "case", "case_name", "module", "priority", "case_kind", "order"]
        read_only_fields = ["order"]


class TestSuiteSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    environment_name = serializers.CharField(source="environment.name", read_only=True)
    case_items = SuiteCaseSerializer(source="suite_cases", many=True, read_only=True)
    case_count = serializers.SerializerMethodField()
    case_kinds = serializers.SerializerMethodField()
    next_run_at = serializers.SerializerMethodField()
    case_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = TestSuite
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "description",
            "environment",
            "environment_name",
            "schedule_cron",
            "enabled",
            "is_parallel",
            "max_parallel",
            "stop_on_failure",
            "rerun_failures",
            "tags",
            "owner",
            "last_run_at",
            "last_status",
            "next_run_at",
            "case_count",
            "case_kinds",
            "case_items",
            "case_ids",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "owner",
            "last_run_at",
            "last_status",
            "created_at",
            "updated_at",
        ]

    def get_case_count(self, obj) -> int:
        return obj.suite_cases.count()

    def get_case_kinds(self, obj) -> list[str]:
        """套件内用例类型（api/ui），便于列表区分接口套件与 UI 套件。"""
        kinds = set(
            obj.suite_cases.exclude(case__isnull=True)
            .values_list("case__kind", flat=True)
            .distinct()
        )
        return [kind for kind in ("api", "ui") if kind in kinds]

    def get_next_run_at(self, obj):
        """启用定时且表达式合法时，返回下一次执行时间。"""
        if not obj.enabled or not obj.schedule_cron:
            return None
        from croniter import croniter

        try:
            return croniter(obj.schedule_cron, timezone.localtime()).get_next(datetime)
        except Exception:
            return None

    def validate_schedule_cron(self, value):
        value = (value or "").strip()
        if not value:
            return ""
        from croniter import croniter

        if not croniter.is_valid(value):
            raise serializers.ValidationError(
                "Cron 表达式不合法，格式为「分 时 日 月 周」，例如 0 8 * * *"
            )
        return value

    def validate_case_ids(self, value):
        if value is None:
            return value
        project = self.initial_data.get("project") or getattr(
            self.instance, "project_id", None
        )
        valid_ids = set(
            TestCase.objects.filter(project_id=project, id__in=value).values_list(
                "id", flat=True
            )
        )
        missing = [item for item in value if item not in valid_ids]
        if missing:
            raise serializers.ValidationError(f"用例不存在或不属于当前项目: {missing}")
        return value

    def _sync_cases(self, suite: TestSuite, case_ids) -> None:
        if case_ids is None:
            return
        suite.suite_cases.exclude(case_id__in=case_ids).delete()
        existing = {
            item.case_id: item for item in suite.suite_cases.filter(case_id__in=case_ids)
        }
        for index, case_id in enumerate(case_ids):
            if case_id in existing:
                if existing[case_id].order != index:
                    existing[case_id].order = index
                    existing[case_id].save(update_fields=["order"])
            else:
                SuiteCase.objects.create(suite=suite, case_id=case_id, order=index)

    @transaction.atomic
    def create(self, validated_data):
        case_ids = validated_data.pop("case_ids", None)
        suite = TestSuite.objects.create(**validated_data)
        self._sync_cases(suite, case_ids)
        return suite

    @transaction.atomic
    def update(self, instance, validated_data):
        case_ids = validated_data.pop("case_ids", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        self._sync_cases(instance, case_ids)
        return instance

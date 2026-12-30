"""用例序列化与 AST 校验。"""
from rest_framework import serializers

from apps.accounts.serializers import UserBriefSerializer
from apps.testcases.models import TestCase
from apps.uiauto.schema import validate_ui_config, validate_ui_step_list

HTTP_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
ASSERTION_TYPES = {
    "status_code",
    "jsonpath",
    "header",
    "response_time",
    "contains",
    "json_schema",
    "regex",
    "xpath",
}


def validate_step_list(value, label: str = "步骤"):
    """校验步骤数组结构；前置/后置步骤与主步骤共用同一套规则。"""
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise serializers.ValidationError(f"{label}必须为数组")
    for index, step in enumerate(value, start=1):
        if not isinstance(step, dict):
            raise serializers.ValidationError(f"第 {index} 步必须为对象")
        if not step.get("api_id") and not step.get("path"):
            raise serializers.ValidationError(f"第 {index} 步缺少接口或路径")
        method = step.get("method")
        if method and str(method).upper() not in HTTP_METHODS:
            raise serializers.ValidationError(f"第 {index} 步请求方法非法")
        assertions = step.get("assertions") or []
        if not isinstance(assertions, list):
            raise serializers.ValidationError(f"第 {index} 步断言必须为数组")
        for assertion in assertions:
            if not isinstance(assertion, dict):
                raise serializers.ValidationError(f"第 {index} 步断言格式错误")
            if assertion.get("type") not in ASSERTION_TYPES:
                raise serializers.ValidationError(
                    f"第 {index} 步断言类型需为 {sorted(ASSERTION_TYPES)}"
                )
        for numeric in ("wait_before", "retry", "repeat"):
            if numeric in step and step[numeric] is not None:
                try:
                    if int(step[numeric]) < 0:
                        raise ValueError
                except (TypeError, ValueError):
                    raise serializers.ValidationError(
                        f"第 {index} 步 {numeric} 需为非负整数"
                    )
    return value


class TestCaseSerializer(serializers.ModelSerializer):
    owner_detail = UserBriefSerializer(source="owner", read_only=True)
    reviewed_by_name = serializers.CharField(
        source="reviewed_by.display_name", read_only=True, default=""
    )
    project_name = serializers.CharField(source="project.name", read_only=True)
    data_set_name = serializers.CharField(source="data_set.name", read_only=True)
    step_count = serializers.IntegerField(read_only=True)
    primary_api = serializers.SerializerMethodField()

    class Meta:
        model = TestCase
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "module",
            "priority",
            "status",
            "tags",
            "description",
            "kind",
            "mode",
            "ui_config",
            "steps",
            "setup_steps",
            "teardown_steps",
            "variables",
            "code",
            "data_set",
            "data_set_name",
            "data_driven",
            "owner",
            "owner_detail",
            "version",
            "step_count",
            "primary_api",
            "review_status",
            "reviewed_by",
            "reviewed_by_name",
            "reviewed_at",
            "review_remark",
            "last_run_at",
            "last_status",
            "last_pass_rate",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "owner",
            "version",
            "reviewed_by",
            "reviewed_at",
            "last_run_at",
            "last_status",
            "last_pass_rate",
            "created_at",
            "updated_at",
        ]

    def validate_steps(self, value):
        # 具体规则依赖用例类型（接口/UI），在 validate() 中按 kind 校验
        if value in (None, ""):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("步骤必须为数组")
        return value

    def get_primary_api(self, obj):
        """首个引用接口的步骤对应的接口信息，用于列表区分同接口下的多条用例。"""
        from apps.apis.models import ApiDefinition

        cache = self.context.setdefault("_primary_api_cache", {})
        for step in obj.steps or []:
            api_id = step.get("api_id") if isinstance(step, dict) else None
            if not api_id:
                continue
            key = int(api_id)
            if key not in cache:
                cache[key] = (
                    ApiDefinition.objects.filter(pk=key)
                    .values("id", "name", "method", "path")
                    .first()
                )
            return cache[key]
        return None

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", TestCase.Kind.API))
        mode = attrs.get("mode", getattr(self.instance, "mode", TestCase.Mode.AST))
        code = attrs.get("code", getattr(self.instance, "code", ""))

        if kind == TestCase.Kind.UI:
            try:
                attrs["ui_config"] = validate_ui_config(
                    attrs.get("ui_config", getattr(self.instance, "ui_config", {}))
                )
            except ValueError as exc:
                raise serializers.ValidationError({"ui_config": str(exc)})

        for field, label in (
            ("steps", "步骤"),
            ("setup_steps", "前置步骤"),
            ("teardown_steps", "后置步骤"),
        ):
            if field not in attrs:
                continue
            if kind == TestCase.Kind.UI:
                try:
                    attrs[field] = validate_ui_step_list(attrs[field], label)
                except ValueError as exc:
                    raise serializers.ValidationError({field: str(exc)})
            else:
                try:
                    attrs[field] = validate_step_list(attrs[field], label)
                except serializers.ValidationError as exc:
                    raise serializers.ValidationError({field: exc.detail})

        if mode == TestCase.Mode.CODE and not (code or "").strip():
            raise serializers.ValidationError({"code": "代码模式下必须提供测试代码"})
        data_driven = attrs.get(
            "data_driven", getattr(self.instance, "data_driven", False)
        )
        data_set = attrs.get("data_set", getattr(self.instance, "data_set", None))
        if data_driven and not data_set:
            raise serializers.ValidationError({"data_set": "数据驱动用例需绑定数据集"})
        project = attrs.get("project", getattr(self.instance, "project", None))
        if data_set and project and data_set.project_id != project.id:
            raise serializers.ValidationError(
                {"data_set": "数据集必须属于当前项目"}
            )
        return attrs

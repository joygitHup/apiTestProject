"""UI 元素库序列化与定位器校验。"""
from rest_framework import serializers

from apps.uiauto.models import UiElement
from apps.uiauto.schema import LOCATOR_TYPES, validate_locators


class UiElementSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    locator_count = serializers.IntegerField(read_only=True)
    locator_types = serializers.SerializerMethodField()
    fallback_rate = serializers.FloatField(read_only=True)
    health_status_label = serializers.SerializerMethodField()

    class Meta:
        model = UiElement
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "page",
            "locators",
            "locator_count",
            "locator_types",
            "description",
            "tags",
            "health_url",
            "hit_stats",
            "fallback_rate",
            "health_status",
            "health_status_label",
            "health_checked_at",
            "health_detail",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "hit_stats",
            "health_status",
            "health_checked_at",
            "health_detail",
            "created_at",
            "updated_at",
        ]

    def get_locator_types(self, obj) -> list[str]:
        return sorted({item.get("type") for item in obj.locators or [] if item.get("type")})

    def get_health_status_label(self, obj) -> str:
        return obj.get_health_status_display()

    def validate_locators(self, value):
        try:
            return validate_locators(value)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))

    def validate_name(self, value):
        text = (value or "").strip()
        if not text:
            raise serializers.ValidationError("元素名称不能为空")
        return text

    def validate(self, attrs):
        project = attrs.get("project", getattr(self.instance, "project", None))
        name = attrs.get("name", getattr(self.instance, "name", "")).strip()
        if project and name:
            duplicated = UiElement.objects.filter(project=project, name=name)
            if self.instance is not None:
                duplicated = duplicated.exclude(id=self.instance.id)
            if duplicated.exists():
                raise serializers.ValidationError(
                    {"name": "同一项目下元素名称不能重复"}
                )
        return attrs


def locator_type_choices() -> list[dict]:
    """供前端渲染定位器类型下拉。"""
    return [{"code": code, "label": label} for code, label in LOCATOR_TYPES.items()]

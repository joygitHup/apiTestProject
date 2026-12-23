"""数据集序列化。"""
from rest_framework import serializers

from apps.datasets.models import DataSet, DataSetRow


class DataSetSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    version_label = serializers.SerializerMethodField()
    bound_cases = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = DataSet
        fields = [
            "id",
            "project",
            "project_name",
            "name",
            "source",
            "description",
            "version",
            "version_label",
            "columns",
            "rows_count",
            "columns_count",
            "bound_cases",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "version",
            "columns",
            "rows_count",
            "columns_count",
            "created_at",
            "updated_at",
        ]

    def get_version_label(self, obj) -> str:
        return f"v{obj.version}"


class DataSetRowSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataSetRow
        fields = ["id", "row_index", "data"]

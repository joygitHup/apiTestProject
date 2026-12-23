"""报告序列化。"""
from rest_framework import serializers

from apps.reports.models import Report
from apps.reports.services import report_download_url


class ReportSerializer(serializers.ModelSerializer):
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = Report
        fields = [
            "id",
            "run",
            "format",
            "storage",
            "object_key",
            "size",
            "content_type",
            "download_url",
            "created_at",
        ]

    def get_download_url(self, obj) -> str | None:
        return report_download_url(obj)

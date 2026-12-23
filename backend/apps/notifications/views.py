"""通知渠道接口。"""
from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.common.viewset import BaseModelViewSet
from apps.notifications.models import NotificationChannel
from apps.notifications.serializers import NotificationChannelSerializer
from apps.notifications.services import _send


class NotificationChannelViewSet(BaseModelViewSet):
    queryset = NotificationChannel.objects.select_related("project")
    serializer_class = NotificationChannelSerializer
    capability_namespace = "notification"
    project_field = None
    search_fields = ["name", "target"]
    filterset_fields = ["project", "type", "enabled"]

    def get_queryset(self):
        queryset = NotificationChannel.objects.select_related("project")
        user = self.request.user
        if user.is_platform_admin:
            return queryset
        from apps.projects.models import ProjectMember

        project_ids = ProjectMember.objects.filter(user=user).values_list(
            "project_id", flat=True
        )
        return queryset.filter(
            Q(project__isnull=True) | Q(project_id__in=project_ids)
        )

    @action(detail=True, methods=["post"], url_path="test")
    def test(self, request, pk=None):
        """发送测试消息，验证渠道配置可用。"""
        channel = self.get_object()
        try:
            _send(channel, "APITest 通知渠道测试消息", "[APITest] 渠道测试")
        except Exception as exc:  # noqa: BLE001
            return Response({"ok": False, "message": str(exc)}, status=400)
        return Response({"ok": True, "message": "测试消息已发送"})

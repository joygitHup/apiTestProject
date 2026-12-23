"""通知渠道序列化。"""
from rest_framework import serializers

from apps.notifications.models import NotificationChannel
from apps.notifications.services import EVENT_CHOICES


class NotificationChannelSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True, default="")
    event_choices = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = NotificationChannel
        fields = [
            "id",
            "project",
            "project_name",
            "type",
            "name",
            "target",
            "webhook_url",
            "enabled",
            "events",
            "event_choices",
            "template",
            "mention_owner",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_event_choices(self, obj) -> list[str]:
        return list(EVENT_CHOICES)

    def validate_events(self, value):
        if value in (None, ""):
            return []
        if not isinstance(value, list):
            raise serializers.ValidationError("触发事件需为数组")
        invalid = [str(item) for item in value if str(item) not in EVENT_CHOICES]
        if invalid:
            raise serializers.ValidationError(
                f"未知事件 {', '.join(invalid)}，可选 {list(EVENT_CHOICES)}"
            )
        return value

    def validate(self, attrs):
        channel_type = attrs.get("type", getattr(self.instance, "type", None))
        if channel_type == NotificationChannel.Type.EMAIL:
            target = attrs.get("target", getattr(self.instance, "target", ""))
            if not target:
                raise serializers.ValidationError({"target": "邮件渠道需填写收件邮箱"})
        elif channel_type in (
            NotificationChannel.Type.WEBHOOK,
            NotificationChannel.Type.WECHAT_WORK,
            NotificationChannel.Type.DINGTALK,
        ):
            url = attrs.get(
                "webhook_url", getattr(self.instance, "webhook_url", "")
            )
            if not url:
                raise serializers.ValidationError(
                    {"webhook_url": "该渠道需填写 Webhook 地址"}
                )
        return attrs

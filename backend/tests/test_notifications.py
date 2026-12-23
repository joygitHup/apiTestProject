"""通知渠道接口测试：渠道校验、测试发送与数据范围。"""
from unittest import mock

from django.core import mail

from apps.notifications.models import NotificationChannel

from tests.base import BaseAPITestCase


class NotificationChannelTests(BaseAPITestCase):
    def test_email_channel_requires_target(self):
        response = self.client.post(
            "/api/v1/notifications/",
            {"type": "email", "name": "邮件通知"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("收件邮箱", response.json()["message"])

    def test_webhook_channel_requires_url(self):
        response = self.client.post(
            "/api/v1/notifications/",
            {"type": "wechat_work", "name": "企微群"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Webhook", response.json()["message"])

    def test_create_update_delete_email_channel(self):
        response = self.client.post(
            "/api/v1/notifications/",
            {
                "project": self.project.id,
                "type": "email",
                "name": "项目邮件通知",
                "target": "qa@example.com",
                "events": ["执行完成", "执行失败"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        channel_id = response.json()["id"]
        self.assertEqual(response.json()["project_name"], self.project.name)

        response = self.client.patch(
            f"/api/v1/notifications/{channel_id}/", {"enabled": False}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(response.json()["enabled"])

        response = self.client.delete(f"/api/v1/notifications/{channel_id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(NotificationChannel.objects.filter(id=channel_id).exists())

    def test_send_email_test_message(self):
        channel = NotificationChannel.objects.create(
            project=self.project,
            type=NotificationChannel.Type.EMAIL,
            name="邮件通道",
            target="qa@example.com",
        )
        before = len(mail.outbox)
        response = self.client.post(f"/api/v1/notifications/{channel.id}/test/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(len(mail.outbox), before + 1)
        message = mail.outbox[-1]
        self.assertEqual(message.to, ["qa@example.com"])
        self.assertIn("渠道测试", message.subject)

    def test_send_wechat_webhook_test_message(self):
        channel = NotificationChannel.objects.create(
            project=self.project,
            type=NotificationChannel.Type.WECHAT_WORK,
            name="企微通道",
            webhook_url="https://qyapi.example.com/hook",
        )
        with mock.patch("apps.notifications.services.requests.post") as post:
            post.return_value.raise_for_status.return_value = None
            response = self.client.post(f"/api/v1/notifications/{channel.id}/test/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["ok"])
        _, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["msgtype"], "markdown")

    def test_send_failure_is_reported(self):
        channel = NotificationChannel.objects.create(
            project=self.project,
            type=NotificationChannel.Type.WEBHOOK,
            name="自建回调",
            webhook_url="https://example.com/hook",
        )
        with mock.patch(
            "apps.notifications.services.requests.post",
            side_effect=RuntimeError("connection refused"),
        ):
            response = self.client.post(f"/api/v1/notifications/{channel.id}/test/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertIn("connection refused", response.json()["message"])

    def test_non_admin_only_sees_own_project_channels(self):
        NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="平台全局通知",
            target="ops@example.com",
        )
        NotificationChannel.objects.create(
            project=self.project,
            type=NotificationChannel.Type.WEBHOOK,
            name="项目通知",
            webhook_url="https://example.com/project",
        )
        NotificationChannel.objects.create(
            project=self.isolated_project,
            type=NotificationChannel.Type.WEBHOOK,
            name="外部项目通知",
            webhook_url="https://example.com/external",
        )

        admin_names = {
            item["name"]
            for item in self.client.get("/api/v1/notifications/").json()["results"]
        }
        self.assertEqual(
            admin_names, {"平台全局通知", "项目通知", "外部项目通知"}
        )

        viewer_names = {
            item["name"]
            for item in self.viewer_client.get("/api/v1/notifications/").json()["results"]
        }
        self.assertEqual(viewer_names, {"平台全局通知", "项目通知"})

    def test_viewer_cannot_create_channel(self):
        response = self.viewer_client.post(
            "/api/v1/notifications/",
            {"type": "email", "name": "越权渠道", "target": "qa@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

"""通知渠道接口测试：渠道校验、测试发送、手动发送与降频策略。"""
from unittest import mock

from django.core import mail

from apps.common.models import SystemSetting
from apps.executions.models import CaseResult, TestRun
from apps.executions.services import create_run
from apps.notifications.models import NotificationChannel, NotificationLog
from apps.notifications.services import dispatch_run_notifications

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


class RunNotifyTests(BaseAPITestCase):
    """手动发送执行结果、发送记录与自动通知降频策略。"""

    def _run(self, status=TestRun.Status.FAILED, trigger=TestRun.Trigger.MANUAL):
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
            trigger=trigger,
            name="通知执行",
        )
        run.status = status
        run.total = 1
        run.passed = 1 if status == TestRun.Status.PASSED else 0
        run.failed = 0 if run.passed else 1
        run.pass_rate = 100.0 if run.passed else 0.0
        run.duration_ms = 1200
        run.save()
        return run

    def _fail_result(self, run):
        run.case_results.update(
            status=CaseResult.Status.FAILED, error_message="断言失败: 期望 200 实际 500"
        )

    def test_manual_notify_multiple_recipients(self):
        run = self._run()
        mail.outbox.clear()
        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {"recipients": ["qa@example.com", "lead@example.com"]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["recipients"], ["qa@example.com", "lead@example.com"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["qa@example.com", "lead@example.com"])
        log = NotificationLog.objects.get(run=run)
        self.assertEqual(log.trigger, NotificationLog.Trigger.MANUAL)
        self.assertEqual(log.status, NotificationLog.Status.SUCCESS)
        self.assertIn("qa@example.com", log.recipients)

    def test_manual_notify_accepts_separator_string(self):
        run = self._run()
        mail.outbox.clear()
        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {"recipients": "qa@example.com; lead@example.com\nops@example.com"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(response.json()["recipients"]), 3)

    def test_manual_notify_rejects_empty_and_invalid(self):
        run = self._run()
        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/", {"recipients": []}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("至少一个", response.json()["message"])

        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {"recipients": ["not-an-email"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("邮箱格式", response.json()["message"])

    def test_manual_notify_failed_only_and_junit_attachment(self):
        run = self._run()
        self._fail_result(run)
        mail.outbox.clear()
        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {
                "recipients": ["qa@example.com"],
                "failed_only": True,
                "attach_junit": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        message = mail.outbox[0]
        self.assertIn("失败用例", message.body)
        self.assertIn(self.case.name, message.body)
        self.assertEqual(len(message.attachments), 1)
        filename, payload, mimetype = message.attachments[0]
        self.assertEqual(filename, f"{run.code}_junit.xml")
        text = payload.decode() if isinstance(payload, bytes) else payload
        self.assertIn("<testsuites", text)
        self.assertEqual(mimetype, "application/xml")

    def test_manual_notify_ignores_auto_switches(self):
        SystemSetting.objects.create(
            key="notification",
            value={"notify_on_success": False, "notify_on_failure": False},
        )
        run = self._run()
        mail.outbox.clear()
        response = self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {"recipients": ["qa@example.com"]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(len(mail.outbox), 1)

    def test_notification_logs_listed(self):
        run = self._run()
        self.client.post(
            f"/api/v1/runs/{run.id}/notify/",
            {"recipients": ["qa@example.com"]},
            format="json",
        )
        response = self.client.get(f"/api/v1/runs/{run.id}/notifications/")
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["trigger"], "manual")
        self.assertEqual(rows[0]["created_by_name"], self.admin.display_name)

    def test_auto_dispatch_default_off(self):
        NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="默认关闭",
            target="qa@example.com",
        )
        mail.outbox.clear()
        self.assertEqual(dispatch_run_notifications(self._run()), [])
        self.assertEqual(len(mail.outbox), 0)

    def test_auto_dispatch_throttled_by_interval(self):
        NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="限频渠道",
            target="qa@example.com",
            min_interval_minutes=30,
        )
        SystemSetting.objects.create(
            key="notification",
            value={"notify_on_success": False, "notify_on_failure": True},
        )
        run = self._run()
        mail.outbox.clear()
        self.assertEqual(dispatch_run_notifications(run), ["限频渠道"])
        self.assertEqual(dispatch_run_notifications(run), [])
        self.assertEqual(len(mail.outbox), 1)

    def test_auto_dispatch_filters_trigger(self):
        NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="仅定时",
            target="qa@example.com",
            trigger_filter=["cron"],
        )
        SystemSetting.objects.create(
            key="notification",
            value={"notify_on_success": False, "notify_on_failure": True},
        )
        mail.outbox.clear()
        manual_run = self._run(trigger=TestRun.Trigger.MANUAL)
        self.assertEqual(dispatch_run_notifications(manual_run), [])
        cron_run = self._run(trigger=TestRun.Trigger.CRON)
        self.assertEqual(dispatch_run_notifications(cron_run), ["仅定时"])
        self.assertEqual(len(mail.outbox), 1)

    def test_channel_trigger_filter_validation(self):
        response = self.client.post(
            "/api/v1/notifications/",
            {
                "type": "email",
                "name": "非法触发方式",
                "target": "qa@example.com",
                "trigger_filter": ["unknown"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_viewer_can_read_logs_but_cannot_notify_other_project(self):
        run = self._run()
        response = self.viewer_client.get(f"/api/v1/runs/{run.id}/notifications/")
        self.assertEqual(response.status_code, 200, response.content)

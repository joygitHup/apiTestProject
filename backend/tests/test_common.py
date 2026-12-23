"""公共接口测试：健康检查、仪表盘、平台设置、CI 触发、审计日志与调度状态。"""
from rest_framework.test import APIClient

from apps.common.models import AuditLog, SystemSetting
from apps.executions.models import TestRun

from tests.base import BaseAPITestCase


class PlatformCommonTests(BaseAPITestCase):
    def test_health_check(self):
        response = APIClient().get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], "ok")
        self.assertIn("redis", payload)

    def test_dashboard_summary(self):
        response = self.client.get("/api/v1/dashboard/summary/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["stats"]["api_total"], 3)
        self.assertEqual(payload["stats"]["case_total"], 1)
        self.assertEqual(len(payload["trend"]), 7)
        self.assertIsInstance(payload["recent_runs"], list)

    def test_system_settings_read_and_update(self):
        response = self.client.get("/api/v1/system-settings/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("execution", payload)
        self.assertIn("security", payload)
        self.assertEqual(payload["execution"]["default_timeout"], 30)

        response = self.client.put(
            "/api/v1/system-settings/",
            {
                "execution": {
                    "default_timeout": 45,
                    "default_retries": 2,
                    "parallel_workers": 8,
                    "report_retention_days": 30,
                },
                "unknown_key": {"foo": "bar"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["updated"], ["execution"])
        self.assertFalse(SystemSetting.objects.filter(key="unknown_key").exists())

        response = self.client.get("/api/v1/system-settings/")
        self.assertEqual(response.json()["execution"]["default_timeout"], 45)

    def test_viewer_can_read_but_not_write_settings(self):
        self.assertEqual(
            self.viewer_client.get("/api/v1/system-settings/").status_code, 200
        )
        response = self.viewer_client.put(
            "/api/v1/system-settings/", {"execution": {"default_timeout": 5}}, format="json"
        )
        self.assertEqual(response.status_code, 403)

    def test_audit_log_records_create_action(self):
        response = self.client.post(
            "/api/v1/projects/",
            {"name": "审计项目", "code": "audit-demo"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(
            AuditLog.objects.filter(username="admin", action="创建项目").exists()
        )

        response = self.client.get("/api/v1/audit-logs/?search=创建项目")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["username"], "admin")

        response = self.client.get("/api/v1/audit-logs/?action_code=create")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(response.json()["count"], 1)

    def test_scheduler_status(self):
        response = self.client.get("/api/v1/scheduler/status/")
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        for key in ("workers", "queue_length", "active_runs", "beat_tasks", "scheduled_suites"):
            self.assertIn(key, payload)
        self.assertIsInstance(payload["beat_tasks"], list)


class CiTokenTests(BaseAPITestCase):
    def test_view_and_reset_token(self):
        response = self.client.get("/api/v1/system-settings/ci-token/")
        self.assertEqual(response.status_code, 200)
        token = response.json()["token"]
        self.assertGreaterEqual(len(token), 20)

        response = self.client.post("/api/v1/system-settings/ci-token/")
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.json()["token"], token)

    def test_viewer_cannot_access_token(self):
        response = self.viewer_client.get("/api/v1/system-settings/ci-token/")
        self.assertEqual(response.status_code, 403)


class CiTriggerTests(BaseAPITestCase):
    def setUp(self):
        super().setUp()
        response = self.client.get("/api/v1/system-settings/ci-token/")
        self.token = response.json()["token"]
        self.anon = APIClient()

    def _trigger(self, payload, token=None):
        headers = {"HTTP_X_API_TOKEN": token} if token is not None else {}
        return self.anon.post(
            "/api/v1/runs/ci-trigger/", payload, format="json", **headers
        )

    def test_requires_valid_token(self):
        self.assertEqual(self._trigger({"suite": self.suite.id}).status_code, 403)
        self.assertEqual(
            self._trigger({"suite": self.suite.id}, token="invalid").status_code, 403
        )

    def test_trigger_suite(self):
        response = self._trigger(
            {"suite": self.suite.id, "environment": self.environment.id},
            token=self.token,
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        run = TestRun.objects.get(id=payload["run_id"])
        self.assertEqual(run.trigger, TestRun.Trigger.CI)
        self.assertIsNone(run.triggered_by_id)

    def test_trigger_cases(self):
        response = self._trigger(
            {"cases": [self.case.id], "environment": self.environment.id},
            token=self.token,
        )
        self.assertEqual(response.status_code, 201, response.content)
        run = TestRun.objects.get(id=response.json()["run_id"])
        self.assertEqual(run.trigger, TestRun.Trigger.CI)
        self.assertEqual(run.total, 1)

    def test_trigger_without_target(self):
        response = self._trigger({}, token=self.token)
        self.assertEqual(response.status_code, 400)

    def test_trigger_unknown_suite(self):
        response = self._trigger({"suite": 999999}, token=self.token)
        self.assertEqual(response.status_code, 404)

    def test_trigger_cases_without_environment(self):
        response = self._trigger({"cases": [self.case.id]}, token=self.token)
        self.assertEqual(response.status_code, 400)

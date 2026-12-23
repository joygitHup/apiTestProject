"""测试套件接口测试：用例编排、Cron 校验、复制与批量执行。"""
from apps.executions.models import TestRun
from apps.suites.models import SuiteCase, TestSuite
from apps.testcases.models import TestCase

from tests.base import BaseAPITestCase


class TestSuiteCrdTests(BaseAPITestCase):
    def test_list_and_create_with_cases(self):
        response = self.client.get("/api/v1/suites/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        response = self.client.post(
            "/api/v1/suites/",
            {
                "project": self.project.id,
                "name": "回归套件",
                "environment": self.environment.id,
                "case_ids": [self.case.id],
                "is_parallel": True,
                "max_parallel": 3,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["case_count"], 1)
        self.assertEqual(data["case_items"][0]["case"], self.case.id)
        self.assertIsNone(data["next_run_at"])

    def test_invalid_cron_rejected(self):
        response = self.client.post(
            "/api/v1/suites/",
            {
                "project": self.project.id,
                "name": "非法定时套件",
                "schedule_cron": "every minute",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("Cron", response.json()["message"])

    def test_valid_cron_returns_next_run(self):
        response = self.client.post(
            "/api/v1/suites/",
            {
                "project": self.project.id,
                "name": "每日定时套件",
                "environment": self.environment.id,
                "schedule_cron": "0 8 * * *",
                "enabled": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIsNotNone(response.json()["next_run_at"])

    def test_case_ids_must_belong_to_project(self):
        foreign_case = TestCase.objects.create(
            project=self.isolated_project, name="外部用例", steps=[]
        )
        response = self.client.post(
            "/api/v1/suites/",
            {
                "project": self.project.id,
                "name": "跨项目套件",
                "case_ids": [foreign_case.id],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("用例不存在", response.json()["message"])

    def test_update_case_ids(self):
        response = self.client.patch(
            f"/api/v1/suites/{self.suite.id}/", {"case_ids": []}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["case_count"], 0)
        self.assertFalse(SuiteCase.objects.filter(suite=self.suite).exists())

    def test_duplicate_suite_disables_schedule(self):
        self.suite.schedule_cron = "0 9 * * *"
        self.suite.save(update_fields=["schedule_cron"])
        response = self.client.post(
            f"/api/v1/suites/{self.suite.id}/duplicate/", {}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertIn("副本", data["name"])
        self.assertFalse(data["enabled"])
        self.assertEqual(data["case_count"], 1)

    def test_viewer_cannot_manage_suite(self):
        response = self.viewer_client.post(
            "/api/v1/suites/",
            {"project": self.project.id, "name": "越权套件"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.viewer_client.get("/api/v1/suites/").status_code, 200)


class TestSuiteRunTests(BaseAPITestCase):
    def test_run_requires_cases(self):
        empty_suite = TestSuite.objects.create(
            project=self.project, name="空套件", environment=self.environment
        )
        response = self.client.post(
            f"/api/v1/suites/{empty_suite.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("用例", response.json()["message"])

    def test_run_requires_environment(self):
        suite = TestSuite.objects.create(project=self.project, name="无环境套件")
        SuiteCase.objects.create(suite=suite, case=self.case, order=0)
        response = self.client.post(
            f"/api/v1/suites/{suite.id}/run/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("环境", response.json()["message"])

    def test_run_creates_execution_record(self):
        response = self.client.post(
            f"/api/v1/suites/{self.suite.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        run = TestRun.objects.get(id=payload["run_id"])
        self.assertEqual(run.suite_id, self.suite.id)
        self.assertEqual(run.triggered_by_id, self.admin.id)
        self.suite.refresh_from_db()
        self.assertIsNotNone(self.suite.last_run_at)

    def test_run_with_overrides(self):
        response = self.client.post(
            f"/api/v1/suites/{self.suite.id}/run/",
            {
                "environment": self.environment.id,
                "is_parallel": True,
                "max_parallel": 4,
                "stop_on_failure": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        run = TestRun.objects.get(id=response.json()["run_id"])
        self.assertEqual(run.options["max_parallel"], 4)
        self.assertTrue(run.options["stop_on_failure"])

    def test_viewer_cannot_run_suite(self):
        response = self.viewer_client.post(
            f"/api/v1/suites/{self.suite.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

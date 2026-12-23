"""执行记录接口测试：列表、结果、取消、重跑、删除与导出。"""
from django.utils import timezone

from apps.executions.models import CaseResult, TestRun

from tests.base import BaseAPITestCase


class ExecutionQueryTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        now = timezone.now()
        cls.passed_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            suite=cls.suite,
            name="通过执行",
            status=TestRun.Status.PASSED,
            total=1,
            passed=1,
            pass_rate=100,
            started_at=now,
            finished_at=now,
            triggered_by=cls.admin,
        )
        CaseResult.objects.create(
            run=cls.passed_run,
            case=cls.case,
            case_name=cls.case.name,
            module=cls.case.module,
            status=CaseResult.Status.PASSED,
            duration_ms=120,
            order=0,
        )
        cls.failed_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            name="失败执行",
            status=TestRun.Status.FAILED,
            total=1,
            failed=1,
            pass_rate=0,
            started_at=now,
            finished_at=now,
            triggered_by=cls.admin,
        )
        CaseResult.objects.create(
            run=cls.failed_run,
            case=cls.case,
            case_name=cls.case.name,
            module=cls.case.module,
            status=CaseResult.Status.FAILED,
            error_message="断言失败: 期望 200 实际 500",
            failure_type=CaseResult.FailureType.CODE_DEFECT,
            order=0,
        )
        cls.pending_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            name="排队执行",
            status=TestRun.Status.PENDING,
        )
        cls.isolated_run = TestRun.objects.create(
            project=cls.isolated_project,
            name="外部执行",
            status=TestRun.Status.PASSED,
            total=0,
        )

    def test_list_is_scoped_and_filterable(self):
        response = self.client.get("/api/v1/runs/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 4)

        response = self.client.get("/api/v1/runs/?status=passed")
        self.assertEqual(response.json()["count"], 2)

        viewer_payload = self.viewer_client.get("/api/v1/runs/").json()
        self.assertEqual(viewer_payload["count"], 3)
        self.assertNotIn(
            "外部执行", [item["name"] for item in viewer_payload["results"]]
        )

    def test_detail_contains_case_results(self):
        response = self.client.get(f"/api/v1/runs/{self.passed_run.id}/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["status"], TestRun.Status.PASSED)
        self.assertEqual(len(payload["case_results"]), 1)
        self.assertEqual(payload["case_results"][0]["case_priority"], "P0")
        self.assertIsNone(payload["report"])

    def test_case_result_list_and_filter(self):
        response = self.client.get(f"/api/v1/runs/{self.passed_run.id}/cases/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

        response = self.client.get(
            f"/api/v1/runs/{self.passed_run.id}/cases/?status=failed"
        )
        self.assertEqual(response.json(), [])

    def test_export_case_results_csv(self):
        response = self.client.get(f"/api/v1/runs/{self.failed_run.id}/cases/export/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        content = response.content.decode("utf-8-sig")
        self.assertIn("用例名称", content)
        self.assertIn("断言失败", content)

    def test_progress_payload(self):
        response = self.client.get(f"/api/v1/runs/{self.passed_run.id}/progress/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["run_id"], self.passed_run.id)
        self.assertEqual(payload["status"], TestRun.Status.PASSED)
        self.assertEqual(payload["pass_rate"], 100)

    def test_report_missing_returns_404(self):
        response = self.client.get(f"/api/v1/runs/{self.passed_run.id}/report/")
        self.assertEqual(response.status_code, 404)

    def test_missing_run_returns_404(self):
        response = self.client.get("/api/v1/runs/999999/")
        self.assertEqual(response.status_code, 404)


class ExecutionActionTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        now = timezone.now()
        cls.passed_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            suite=cls.suite,
            name="通过执行",
            status=TestRun.Status.PASSED,
            total=1,
            passed=1,
            pass_rate=100,
            started_at=now,
            finished_at=now,
            triggered_by=cls.admin,
        )
        CaseResult.objects.create(
            run=cls.passed_run,
            case=cls.case,
            case_name=cls.case.name,
            status=CaseResult.Status.PASSED,
            order=0,
        )
        cls.failed_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            name="失败执行",
            status=TestRun.Status.FAILED,
            total=1,
            failed=1,
            started_at=now,
            finished_at=now,
            triggered_by=cls.admin,
        )
        CaseResult.objects.create(
            run=cls.failed_run,
            case=cls.case,
            case_name=cls.case.name,
            status=CaseResult.Status.FAILED,
            error_message="断言失败",
            order=0,
        )
        cls.pending_run = TestRun.objects.create(
            project=cls.project,
            environment=cls.environment,
            name="排队执行",
            status=TestRun.Status.PENDING,
        )

    def test_delete_protects_pending_run(self):
        response = self.client.delete(f"/api/v1/runs/{self.pending_run.id}/")
        self.assertEqual(response.status_code, 400)
        self.assertTrue(TestRun.objects.filter(id=self.pending_run.id).exists())

    def test_delete_finished_run(self):
        response = self.client.delete(f"/api/v1/runs/{self.passed_run.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(TestRun.objects.filter(id=self.passed_run.id).exists())

    def test_bulk_delete_skips_pending(self):
        response = self.client.post(
            "/api/v1/runs/bulk-delete/",
            {"ids": [self.passed_run.id, self.pending_run.id]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["deleted"], 1)
        self.assertEqual(payload["skipped"], 1)
        self.assertTrue(TestRun.objects.filter(id=self.pending_run.id).exists())

    def test_bulk_delete_requires_ids(self):
        response = self.client.post("/api/v1/runs/bulk-delete/", {}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_cancel_pending_run(self):
        response = self.client.post(f"/api/v1/runs/{self.pending_run.id}/cancel/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["status"], TestRun.Status.CANCELLED)
        self.pending_run.refresh_from_db()
        self.assertEqual(self.pending_run.status, TestRun.Status.CANCELLED)

    def test_cancel_finished_run_rejected(self):
        response = self.client.post(f"/api/v1/runs/{self.passed_run.id}/cancel/")
        self.assertEqual(response.status_code, 400)

    def test_rerun_failed_cases(self):
        response = self.client.post(f"/api/v1/runs/{self.failed_run.id}/rerun/")
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["total"], 1)
        new_run = TestRun.objects.get(id=payload["run_id"])
        self.assertIn("失败重跑", new_run.name)
        self.assertNotEqual(new_run.id, self.failed_run.id)

    def test_rerun_without_failures_rejected(self):
        response = self.client.post(f"/api/v1/runs/{self.passed_run.id}/rerun/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("失败", response.json()["message"])

    def test_viewer_cannot_operate_runs(self):
        cancel = self.viewer_client.post(
            f"/api/v1/runs/{self.pending_run.id}/cancel/"
        )
        self.assertEqual(cancel.status_code, 403)
        export = self.viewer_client.get(
            f"/api/v1/runs/{self.failed_run.id}/cases/export/"
        )
        self.assertEqual(export.status_code, 200)

"""测试用例接口测试：AST 校验、复制、批量删除与快捷执行。"""
import requests
from django.test import SimpleTestCase

from apps.datasets.models import DataSet
from apps.executions.models import TestRun
from apps.testcases.models import TestCase
from engine.runtime import evaluate_assertion

from tests.base import BaseAPITestCase

VALID_STEP = {
    "name": "查询订单",
    "method": "GET",
    "path": "/api/v1/orders",
    "assertions": [{"type": "status_code", "op": "eq", "expected": 200}],
}


class TestCaseCrdTests(BaseAPITestCase):
    def test_list_and_retrieve(self):
        response = self.client.get("/api/v1/testcases/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        response = self.client.get(f"/api/v1/testcases/{self.case.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["step_count"], 2)

    def test_list_exposes_primary_api(self):
        response = self.client.get("/api/v1/testcases/")
        self.assertEqual(response.status_code, 200)
        primary = response.json()["results"][0]["primary_api"]
        self.assertEqual(primary["id"], self.login_api.id)
        self.assertEqual(primary["path"], self.login_api.path)
        self.assertEqual(primary["method"], "POST")

    def test_filter_by_api_id(self):
        """同一接口下的多条用例可以按接口筛选区分。"""
        TestCase.objects.create(
            project=self.project,
            name="用户登录-密码错误",
            module="认证模块",
            steps=[{"name": "用户登录", "api_id": self.login_api.id, "path": "/api/v1/auth/login/"}],
        )
        TestCase.objects.create(
            project=self.project,
            name="查询订单-列表",
            module="订单模块",
            steps=[{"name": "查询订单", "api_id": self.orders_api.id, "path": "/api/v1/orders"}],
        )
        response = self.client.get(f"/api/v1/testcases/?api_id={self.login_api.id}")
        self.assertEqual(response.status_code, 200)
        names = {item["name"] for item in response.json()["results"]}
        self.assertEqual(names, {"用户登录-正常流程", "用户登录-密码错误"})

        response = self.client.get(f"/api/v1/testcases/?api_id={self.orders_api.id}")
        names = {item["name"] for item in response.json()["results"]}
        self.assertEqual(names, {"查询订单-列表"})

    def test_create_case_with_steps(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "查询订单-正常流程",
                "module": "订单模块",
                "priority": "P1",
                "steps": [VALID_STEP],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["step_count"], 1)
        self.assertEqual(data["owner"], self.admin.id)
        self.assertEqual(data["version"], 1)

    def test_steps_validation(self):
        cases = [
            [{"name": "缺路径", "method": "GET"}],
            [{"name": "非法方法", "path": "/x", "method": "FETCH"}],
            [
                {
                    "name": "非法断言",
                    "path": "/x",
                    "assertions": [{"type": "unknown_type"}],
                }
            ],
            {"name": "非数组"},
        ]
        for index, steps in enumerate(cases):
            response = self.client.post(
                "/api/v1/testcases/",
                {
                    "project": self.project.id,
                    "name": f"非法用例{index}",
                    "steps": steps,
                },
                format="json",
            )
            self.assertEqual(response.status_code, 400, steps)

    def test_code_mode_requires_code(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "代码用例-空",
                "mode": "code",
                "code": "  ",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "代码用例",
                "mode": "code",
                "code": "def test_ok():\n    assert True\n",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_data_driven_requires_same_project_dataset(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "数据驱动-缺数据集",
                "data_driven": True,
                "steps": [VALID_STEP],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

        foreign_dataset = DataSet.objects.create(
            project=self.isolated_project, name="外部数据"
        )
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "数据驱动-跨项目",
                "data_driven": True,
                "data_set": foreign_dataset.id,
                "steps": [VALID_STEP],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "数据驱动-正常",
                "data_driven": True,
                "data_set": self.dataset.id,
                "steps": [VALID_STEP],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_update_bumps_version(self):
        response = self.client.patch(
            f"/api/v1/testcases/{self.case.id}/",
            {"description": "补充说明"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["version"], 2)
        self.case.refresh_from_db()
        self.assertEqual(self.case.description, "补充说明")

    def test_delete_case(self):
        case = TestCase.objects.create(
            project=self.project, name="待删除用例", steps=[]
        )
        response = self.client.delete(f"/api/v1/testcases/{case.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(TestCase.objects.filter(id=case.id).exists())

    def test_viewer_cannot_create_case(self):
        response = self.viewer_client.post(
            "/api/v1/testcases/",
            {"project": self.project.id, "name": "越权用例", "steps": []},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.viewer_client.get("/api/v1/testcases/").status_code, 200)


class TestCaseActionTests(BaseAPITestCase):
    def test_duplicate_generates_unique_names(self):
        response = self.client.post(
            f"/api/v1/testcases/{self.case.id}/duplicate/", {}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.content)
        first = response.json()
        self.assertIn("副本", first["name"])
        self.assertEqual(first["step_count"], 2)

        response = self.client.post(
            f"/api/v1/testcases/{self.case.id}/duplicate/", {}, format="json"
        )
        second = response.json()
        self.assertNotEqual(first["name"], second["name"])
        self.assertTrue(second["name"].endswith("副本2"))

    def test_bulk_delete(self):
        keep = TestCase.objects.create(project=self.project, name="保留用例", steps=[])
        drop = TestCase.objects.create(project=self.project, name="批量删除用例", steps=[])
        response = self.client.post(
            "/api/v1/testcases/bulk-delete/",
            {"ids": [drop.id, 999999]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["deleted"], 1)
        self.assertEqual(payload["skipped"], 1)
        self.assertTrue(TestCase.objects.filter(id=keep.id).exists())
        self.assertFalse(TestCase.objects.filter(id=drop.id).exists())

    def test_bulk_delete_requires_ids(self):
        response = self.client.post(
            "/api/v1/testcases/bulk-delete/", {"ids": []}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_run_requires_environment(self):
        response = self.client.post(
            f"/api/v1/testcases/{self.case.id}/run/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("环境", response.json()["message"])

    def test_run_creates_execution_record(self):
        response = self.client.post(
            f"/api/v1/testcases/{self.case.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        run_id = response.json()["run_id"]
        run = TestRun.objects.get(id=run_id)
        self.assertEqual(run.project_id, self.project.id)
        self.assertEqual(run.total, 1)
        self.assertEqual(run.case_results.count(), 1)

    def test_viewer_cannot_run_case(self):
        response = self.viewer_client.post(
            f"/api/v1/testcases/{self.case.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

class OptionalAssertionTests(SimpleTestCase):
    """skip_if_empty 断言：正向行跳过、异常行按各自文案校验。"""

    def _response(self, status_code: int, body: str):
        response = requests.Response()
        response.status_code = status_code
        response._content = body.encode("utf-8")
        response.headers["Content-Type"] = "application/json"
        return response

    def test_skips_when_row_value_empty(self):
        response = self._response(200, '{"access": "token"}')
        assertion = {
            "type": "jsonpath",
            "expr": "$.message",
            "op": "contains",
            "expected": "{{expect_message}}",
            "skip_if_empty": True,
        }
        passed, detail = evaluate_assertion(
            assertion, response, 10, {"expect_message": ""}, {"expect_message": ""}
        )
        self.assertTrue(passed, detail)

    def test_skips_when_row_field_missing(self):
        response = self._response(200, '{"access": "token"}')
        assertion = {
            "type": "jsonpath",
            "expr": "$.message",
            "op": "contains",
            "expected": "{{expect_message}}",
            "skip_if_empty": True,
        }
        passed, detail = evaluate_assertion(assertion, response, 10, {}, {"username": "admin"})
        self.assertTrue(passed, detail)

    def test_checks_message_when_row_value_present(self):
        body = '{"code": 401, "message": "No active account found with the given credentials"}'
        assertion = {
            "type": "jsonpath",
            "expr": "$.message",
            "op": "contains",
            "expected": "{{expect_message}}",
            "skip_if_empty": True,
        }
        passed, _ = evaluate_assertion(
            assertion,
            self._response(401, body),
            10,
            {},
            {"expect_message": "No active account"},
        )
        self.assertTrue(passed)

        passed, detail = evaluate_assertion(
            assertion,
            self._response(401, body),
            10,
            {},
            {"expect_message": "密码错误"},
        )
        self.assertFalse(passed)
        self.assertIn("期望", detail)

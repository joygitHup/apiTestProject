"""后端端到端冒烟测试：鉴权、环境密钥脱敏、Swagger 导入、用例执行与报告。"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.apis.models import ApiDefinition
from apps.environments.models import Environment, EnvironmentVariable
from apps.executions.models import TestRun
from apps.projects.models import Project, ProjectMember
from apps.suites.models import SuiteCase, TestSuite
from apps.testcases.models import TestCase as CaseModel


class StubApiHandler(BaseHTTPRequestHandler):
    """模拟被测服务：登录与用户信息接口。"""

    def log_message(self, *args):  # 静默访问日志
        return

    def _send(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        payload = json.loads(raw or b"{}")
        if self.path == "/api/v1/auth/login":
            if payload.get("username") == "tester" and payload.get("password") == "Pass@123":
                self._send(200, {"code": 0, "data": {"token": "stub-token"}})
            else:
                self._send(401, {"code": 401, "message": "用户名或密码错误"})
            return
        self._send(404, {"code": 404})

    def do_GET(self):
        if self.path == "/api/v1/profile":
            if self.headers.get("Authorization") == "Bearer stub-token":
                self._send(200, {"code": 0, "data": {"name": "tester"}})
            else:
                self._send(401, {"code": 401})
            return
        self._send(404, {"code": 404})


class BackendSmokeTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stub_server = ThreadingHTTPServer(("127.0.0.1", 0), StubApiHandler)
        cls.stub_port = cls.stub_server.server_address[1]
        cls.stub_thread = threading.Thread(
            target=cls.stub_server.serve_forever, daemon=True
        )
        cls.stub_thread.start()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.stub_server.shutdown()
        cls.stub_server.server_close()
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        cls.role = Role.objects.create(
            code="admin", name="管理员", permissions=["*"], is_system=True
        )
        cls.user = get_user_model().objects.create_user(
            username="admin",
            password="Admin@123456",
            name="平台管理员",
            role=cls.role,
            is_superuser=True,
        )
        cls.project = Project.objects.create(
            name="电商交易系统", code="demo", owner=cls.user
        )
        ProjectMember.objects.create(
            project=cls.project, user=cls.user, role=ProjectMember.Role.OWNER
        )
        cls.environment = Environment.objects.create(
            project=cls.project,
            name="test",
            label="测试环境",
            base_url=f"http://127.0.0.1:{cls.stub_port}",
            timeout=10,
            auth_type=Environment.AuthType.BEARER,
        )
        EnvironmentVariable.objects.create(
            environment=cls.environment, key="username", value="tester"
        )
        password_var = EnvironmentVariable(
            environment=cls.environment, key="password", is_secret=True
        )
        password_var.set_plain_value("Pass@123")
        password_var.save()

        cls.api = ApiDefinition.objects.create(
            project=cls.project,
            name="用户登录",
            method=ApiDefinition.Method.POST,
            path="/api/v1/auth/login",
            group="认证模块",
        )
        cls.case = CaseModel.objects.create(
            project=cls.project,
            name="用户登录-正常流程",
            module="认证模块",
            priority="P0",
            mode=CaseModel.Mode.AST,
            variables={"username": "tester", "password": "Pass@123"},
            steps=[
                {
                    "name": "用户登录",
                    "api_id": cls.api.id,
                    "headers": {"Content-Type": "application/json"},
                    "json": {"username": "{{username}}", "password": "{{password}}"},
                    "assertions": [
                        {"type": "status_code", "op": "eq", "expected": 200},
                        {"type": "jsonpath", "expr": "$.code", "op": "eq", "expected": 0},
                    ],
                    "extract": [
                        {"name": "token", "source": "body", "expr": "$.data.token"}
                    ],
                },
                {
                    "name": "获取用户信息",
                    "method": "GET",
                    "path": "/api/v1/profile",
                    "headers": {"Authorization": "Bearer {{token}}"},
                    "assertions": [
                        {"type": "status_code", "op": "eq", "expected": 200},
                        {
                            "type": "jsonpath",
                            "expr": "$.data.name",
                            "op": "eq",
                            "expected": "tester",
                        },
                    ],
                },
            ],
        )
        cls.suite = TestSuite.objects.create(
            project=cls.project,
            name="冒烟测试套件",
            environment=cls.environment,
            owner=cls.user,
            is_parallel=False,
        )
        SuiteCase.objects.create(suite=cls.suite, case=cls.case, order=0)

    def _client(self) -> APIClient:
        client = APIClient()
        response = client.post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": "Admin@123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        token = response.json()["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    def test_login_and_profile(self):
        client = self._client()
        response = client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "admin")
        self.assertIn("*", response.json()["permissions"])

    def test_project_and_dashboard(self):
        client = self._client()
        response = client.get("/api/v1/projects/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)
        response = client.get("/api/v1/dashboard/summary/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["stats"]["case_total"], 1)

    def test_environment_secret_is_masked_and_revealable(self):
        client = self._client()
        response = client.get(f"/api/v1/environments/{self.environment.id}/variables/")
        self.assertEqual(response.status_code, 200)
        variables = {item["key"]: item for item in response.json()}
        self.assertEqual(variables["password"]["display_value"], "••••••••")
        self.assertEqual(variables["username"]["display_value"], "tester")

        variable_id = variables["password"]["id"]
        response = client.post(
            f"/api/v1/environments/{self.environment.id}/variables/{variable_id}/reveal/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["value"], "Pass@123")

    def test_duplicate_environment_and_case(self):
        client = self._client()
        response = client.post(
            f"/api/v1/environments/{self.environment.id}/duplicate/",
            {"name": "uat"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        duplicated = response.json()
        self.assertEqual(duplicated["name"], "uat")
        self.assertEqual(duplicated["variable_count"], 2)

        response = client.post(
            f"/api/v1/testcases/{self.case.id}/duplicate/", {}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.content)
        cloned = response.json()
        self.assertIn("副本", cloned["name"])
        self.assertEqual(cloned["step_count"], 2)

    def test_swagger_import(self):
        client = self._client()
        spec = {
            "paths": {
                "/api/v1/orders": {
                    "get": {"summary": "查询订单列表", "tags": ["订单模块"]},
                    "post": {"summary": "创建订单", "tags": ["订单模块"]},
                }
            }
        }
        response = client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": spec},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["created"], 2)
        self.assertEqual(
            ApiDefinition.objects.filter(project=self.project, source="swagger").count(), 2
        )

    def test_suite_run_produces_report(self):
        client = self._client()
        response = client.post(
            f"/api/v1/suites/{self.suite.id}/run/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        run_id = response.json()["run_id"]

        run = TestRun.objects.get(id=run_id)
        self.assertEqual(run.status, TestRun.Status.PASSED, run.error_message)
        self.assertEqual(run.total, 1)
        self.assertEqual(run.passed, 1)
        result = run.case_results.get()
        self.assertEqual(result.status, "passed", result.error_message)

        report = getattr(run, "report", None)
        self.assertIsNotNone(report)
        self.assertGreater(report.size, 0)

        download = client.get(f"/api/v1/runs/{run_id}/report/download/")
        self.assertEqual(download.status_code, 200)
        self.assertGreater(int(download["Content-Length"]), 0)

        progress = client.get(f"/api/v1/runs/{run_id}/progress/")
        self.assertEqual(progress.status_code, 200)
        self.assertEqual(progress.json()["status"], "passed")

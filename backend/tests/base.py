"""后端测试基类：统一初始化账号、项目、环境、接口、数据、用例与套件。

测试使用独立测试库（config.settings_test，默认 apitest_platform_test），
由 Django 测试运行器自动建库/销毁，不写入开发库。
本地 Stub 服务用于模拟被测业务系统，覆盖在线调试、连通性探测与用例执行。
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlparse

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.apis.models import ApiDefinition
from apps.datasets.models import DataSet, DataSetRow
from apps.environments.models import Environment, EnvironmentVariable
from apps.projects.models import Project, ProjectMember
from apps.suites.models import SuiteCase, TestSuite
from apps.testcases.models import TestCase as CaseModel

ADMIN_PASSWORD = "Admin@123456"
VIEWER_PASSWORD = "Viewer@123456"
STUB_USERNAME = "tester"
STUB_PASSWORD = "Pass@123"

READ_ONLY_PERMISSIONS = [
    "project:read",
    "environment:read",
    "api:read",
    "case:read",
    "uielement:read",
    "dataset:read",
    "suite:read",
    "run:read",
    "notification:read",
    "user:read",
    "role:read",
    "setting:read",
    "audit:read",
]


class StubApiHandler(BaseHTTPRequestHandler):
    """模拟被测服务：登录、用户信息、订单查询与首页探活。"""

    def log_message(self, *args):  # 静默访问日志
        return

    def _send(self, status_code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_POST(self):  # noqa: N802
        payload = self._read_json()
        if self.path == "/api/v1/auth/login":
            if (
                payload.get("username") == STUB_USERNAME
                and payload.get("password") == STUB_PASSWORD
            ):
                self._send(200, {"code": 0, "data": {"token": "stub-token"}})
            else:
                self._send(401, {"code": 401, "message": "用户名或密码错误"})
            return
        self._send(404, {"code": 404})

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send(200, {"status": "ok"})
            return
        if parsed.path == "/api/v1/profile":
            if self.headers.get("Authorization") == "Bearer stub-token":
                self._send(200, {"code": 0, "data": {"name": STUB_USERNAME}})
            else:
                self._send(401, {"code": 401})
            return
        if parsed.path == "/api/v1/orders":
            self._send(
                200,
                {"code": 0, "data": {"query": dict(parse_qsl(parsed.query)), "items": []}},
            )
            return
        self._send(404, {"code": 404})


class BaseAPITestCase(TestCase):
    """所有接口测试的公共初始化。"""

    @classmethod
    def setUpClass(cls):
        cls.stub_server = ThreadingHTTPServer(("127.0.0.1", 0), StubApiHandler)
        cls.stub_port = cls.stub_server.server_address[1]
        cls.stub_base_url = f"http://127.0.0.1:{cls.stub_port}"
        cls.stub_thread = threading.Thread(
            target=cls.stub_server.serve_forever, daemon=True
        )
        cls.stub_thread.start()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.stub_server.shutdown()
        cls.stub_server.server_close()

    @classmethod
    def setUpTestData(cls):
        cls.admin_role = Role.objects.create(
            code="admin", name="管理员", permissions=["*"], is_system=True
        )
        cls.viewer_role = Role.objects.create(
            code="viewer",
            name="只读",
            permissions=list(READ_ONLY_PERMISSIONS),
            is_system=True,
        )
        user_model = get_user_model()
        cls.admin = user_model.objects.create_user(
            username="admin",
            password=ADMIN_PASSWORD,
            name="平台管理员",
            email="admin@example.com",
            role=cls.admin_role,
            is_superuser=True,
        )
        cls.viewer = user_model.objects.create_user(
            username="viewer",
            password=VIEWER_PASSWORD,
            name="只读用户",
            email="viewer@example.com",
            role=cls.viewer_role,
        )

        cls.project = Project.objects.create(
            name="电商交易系统", code="demo", owner=cls.admin, description="主项目"
        )
        ProjectMember.objects.create(
            project=cls.project, user=cls.admin, role=ProjectMember.Role.OWNER
        )
        ProjectMember.objects.create(
            project=cls.project, user=cls.viewer, role=ProjectMember.Role.VIEWER
        )
        # 只读用户不是该项目成员，用于验证项目级数据隔离
        cls.isolated_project = Project.objects.create(
            name="外部项目", code="external", owner=cls.admin
        )
        ProjectMember.objects.create(
            project=cls.isolated_project, user=cls.admin, role=ProjectMember.Role.OWNER
        )

        cls.environment = Environment.objects.create(
            project=cls.project,
            name="test",
            label="测试环境",
            base_url=cls.stub_base_url,
            timeout=10,
            auth_type=Environment.AuthType.BEARER,
        )
        EnvironmentVariable.objects.create(
            environment=cls.environment, key="username", value=STUB_USERNAME
        )
        secret = EnvironmentVariable(
            environment=cls.environment, key="password", is_secret=True
        )
        secret.set_plain_value(STUB_PASSWORD)
        secret.save()

        cls.login_api = ApiDefinition.objects.create(
            project=cls.project,
            name="用户登录",
            method=ApiDefinition.Method.POST,
            path="/api/v1/auth/login",
            group="认证模块",
            headers={"Content-Type": "application/json"},
            body_template={"username": "{{username}}", "password": "{{password}}"},
        )
        cls.orders_api = ApiDefinition.objects.create(
            project=cls.project,
            name="查询订单列表",
            method=ApiDefinition.Method.GET,
            path="/api/v1/orders",
            group="订单模块",
        )
        cls.isolated_api = ApiDefinition.objects.create(
            project=cls.isolated_project,
            name="外部接口",
            method=ApiDefinition.Method.GET,
            path="/api/v1/external",
            group="外部模块",
        )

        cls.dataset = DataSet.objects.create(
            project=cls.project,
            name="登录数据",
            source=DataSet.Source.JSON,
            columns=["username", "password"],
            rows_count=2,
            columns_count=2,
        )
        DataSetRow.objects.create(
            dataset=cls.dataset,
            row_index=0,
            data={"username": STUB_USERNAME, "password": STUB_PASSWORD},
        )
        DataSetRow.objects.create(
            dataset=cls.dataset,
            row_index=1,
            data={"username": "tester2", "password": "Pass@456"},
        )

        cls.case = CaseModel.objects.create(
            project=cls.project,
            name="用户登录-正常流程",
            module="认证模块",
            priority="P0",
            mode=CaseModel.Mode.AST,
            variables={"username": STUB_USERNAME, "password": STUB_PASSWORD},
            owner=cls.admin,
            steps=[
                {
                    "name": "用户登录",
                    "api_id": cls.login_api.id,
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
                            "expected": STUB_USERNAME,
                        },
                    ],
                },
            ],
        )
        cls.suite = TestSuite.objects.create(
            project=cls.project,
            name="冒烟测试套件",
            environment=cls.environment,
            owner=cls.admin,
            is_parallel=False,
        )
        SuiteCase.objects.create(suite=cls.suite, case=cls.case, order=0)

    def setUp(self):
        # 清空缓存，避免登录失败计数/仪表盘聚合缓存跨用例互相影响
        from django.core.cache import cache

        cache.clear()
        self.client = self.login_client("admin", ADMIN_PASSWORD)
        self.viewer_client = self.login_client("viewer", VIEWER_PASSWORD)

    # ------------------------------------------------------------------
    # 辅助方法
    # ------------------------------------------------------------------
    def login_client(self, username: str, password: str) -> APIClient:
        client = APIClient()
        response = client.post(
            "/api/v1/auth/login/",
            {"username": username, "password": password},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        token = response.json()["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        return client

    def create_user(self, username: str, password: str = "User@123456", **extra):
        role = extra.pop("role", self.viewer_role)
        if not isinstance(role, Role):
            role = Role.objects.get(id=role)
        payload = {
            "username": username,
            "name": extra.pop("name", username),
            "password": password,
            "is_active": True,
            "role": role,
        }
        payload.update(extra)
        return get_user_model().objects.create_user(**payload)

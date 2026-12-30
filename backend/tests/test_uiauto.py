"""UI 自动化：元素库接口、UI 用例校验、Playwright 执行链路。

执行用例需要本机安装 Playwright 浏览器（playwright install），
未安装时相关端到端用例自动跳过，其余校验用例照常运行。
"""
import shutil
import tempfile
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.test import override_settings

from apps.executions.models import CaseArtifact, CaseResult
from apps.executions.services import create_run
from apps.testcases.models import TestCase as CaseModel
from apps.uiauto.models import UiElement
from engine.generator import build_ui_module, write_workspace
from engine.runner import build_case_payload

from tests.base import BaseAPITestCase

LOGIN_PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>登录页</title></head>
<body>
  <h1 id="title">演示登录</h1>
  <form>
    <input id="username" placeholder="用户名">
    <input id="password" type="password" placeholder="密码">
    <select id="role">
      <option value="user">普通用户</option>
      <option value="admin">管理员</option>
    </select>
    <button id="submit" type="button">登录</button>
    <p id="message">等待登录</p>
  </form>
  <script>
    document.getElementById('submit').addEventListener('click', function () {
      var user = document.getElementById('username').value;
      document.getElementById('message').textContent = '欢迎 ' + user;
    });
  </script>
</body></html>
"""

UI_CODE = """from playwright.sync_api import sync_playwright


def test_ui_code_case():
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        page = browser.new_page()
        page.set_content("<button id='ok'>确定</button>")
        page.click("#ok")
        browser.close()
"""


class UiStubHandler(BaseHTTPRequestHandler):
    """模拟被测站点：返回一个可交互的登录页面。"""

    def log_message(self, *args):
        return

    def do_GET(self):  # noqa: N802
        if self.path.startswith("/login"):
            body = LOGIN_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()


@lru_cache(maxsize=1)
def browser_ready() -> bool:
    """探测本机是否可直接启动 Chromium。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            browser.close()
        return True
    except Exception:  # noqa: BLE001 - 缺少浏览器内核时跳过执行类用例
        return False


class UiElementApiTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.element = UiElement.objects.create(
            project=cls.project,
            name="登录按钮",
            page="登录页",
            locators=[
                {"type": "css", "value": "#submit"},
                {"type": "text", "value": "登录"},
            ],
            description="登录页主按钮",
        )
        cls.isolated_element = UiElement.objects.create(
            project=cls.isolated_project,
            name="外部元素",
            page="外部页面",
            locators=[{"type": "css", "value": "#external"}],
        )

    def test_list_is_scoped_by_project(self):
        payload = self.client.get("/api/v1/ui-elements/").json()
        # 平台管理员可见全部项目
        self.assertEqual(payload["count"], 2)
        viewer_payload = self.viewer_client.get("/api/v1/ui-elements/").json()
        self.assertEqual(viewer_payload["count"], 1)
        self.assertEqual(viewer_payload["results"][0]["name"], "登录按钮")
        self.assertEqual(viewer_payload["results"][0]["locator_count"], 2)

    def test_list_with_pagination_params_returns_elements(self):
        """分页参数 page 不能与元素页面筛选冲突，否则列表永远为空。"""
        payload = self.client.get(
            f"/api/v1/ui-elements/?project={self.project.id}&page=1&page_size=10"
        ).json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["name"], "登录按钮")
        # 页面筛选改用 page_name，按页面关键字仍可命中
        filtered = self.client.get(
            "/api/v1/ui-elements/?page_name=登录&page=1&page_size=10"
        ).json()
        self.assertEqual(filtered["count"], 1)

    def test_create_element_normalizes_locators(self):
        response = self.client.post(
            "/api/v1/ui-elements/",
            {
                "project": self.project.id,
                "name": "用户名输入框",
                "page": "登录页",
                "locators": [
                    {"type": "css", "value": " #username "},
                    {"type": "placeholder", "value": "用户名"},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["locators"][0]["value"], "#username")
        self.assertEqual(payload["locator_types"], ["css", "placeholder"])
        self.assertTrue(
            UiElement.objects.filter(project=self.project, name="用户名输入框").exists()
        )

    def test_invalid_locator_rejected(self):
        response = self.client.post(
            "/api/v1/ui-elements/",
            {
                "project": self.project.id,
                "name": "非法定位器",
                "locators": [{"type": "magic", "value": "#x"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("locators", response.json()["detail"])

    def test_duplicate_name_rejected(self):
        response = self.client.post(
            "/api/v1/ui-elements/",
            {
                "project": self.project.id,
                "name": "登录按钮",
                "locators": [{"type": "css", "value": "#submit"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_viewer_cannot_write(self):
        response = self.viewer_client.post(
            "/api/v1/ui-elements/",
            {
                "project": self.project.id,
                "name": "只读越权",
                "locators": [{"type": "css", "value": "#x"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_locator_types(self):
        response = self.client.get("/api/v1/ui-elements/locator-types/")
        self.assertEqual(response.status_code, 200)
        codes = {item["code"] for item in response.json()}
        self.assertIn("css", codes)
        self.assertIn("role", codes)


class UiCaseValidationTests(BaseAPITestCase):
    def _ui_steps(self):
        return [
            {"name": "打开登录页", "action": "goto", "path": "/login"},
            {
                "name": "点击登录",
                "action": "click",
                "target": {"element_id": 1},
            },
            {
                "name": "校验欢迎语",
                "action": "expect",
                "target": {"locator": {"type": "css", "value": "#message"}},
                "assert": {"type": "text_contains", "expected": "欢迎"},
            },
        ]

    def test_create_ui_case(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "登录页冒烟",
                "kind": "ui",
                "steps": self._ui_steps(),
                "ui_config": {"browsers": ["chromium"], "viewport": {"width": 1280}},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["kind"], "ui")
        self.assertEqual(payload["ui_config"]["browsers"], ["chromium"])

    def test_ui_case_rejects_api_steps(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "错误的 UI 步骤",
                "kind": "ui",
                "steps": [{"name": "请求接口", "path": "/api/v1/orders"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("steps", response.json()["detail"])

    def test_ui_config_browser_validated(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "非法浏览器",
                "kind": "ui",
                "steps": self._ui_steps(),
                "ui_config": {"browsers": ["opera"]},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("ui_config", response.json()["detail"])

    def test_api_case_requires_path(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "接口用例非法步骤",
                "kind": "api",
                "steps": [{"action": "click"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("steps", response.json()["detail"])

    def test_ui_code_mode_requires_code(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "UI 代码用例",
                "kind": "ui",
                "mode": "code",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("code", response.json()["detail"])

    def test_filter_cases_by_kind(self):
        CaseModel.objects.create(
            project=self.project,
            name="UI 用例筛选",
            kind=CaseModel.Kind.UI,
            steps=self._ui_steps(),
        )
        payload = self.client.get("/api/v1/testcases/?kind=ui").json()
        self.assertEqual(payload["count"], 1)
        payload = self.client.get("/api/v1/testcases/?kind=api").json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["name"], self.case.name)


class UiGeneratorTests(BaseAPITestCase):
    def test_ui_module_parametrizes_browsers(self):
        case = CaseModel.objects.create(
            project=self.project,
            name="三浏览器用例",
            kind=CaseModel.Kind.UI,
            steps=[{"action": "goto", "path": "/login"}],
        )
        payload = build_case_payload(case)
        module = build_ui_module([payload])
        self.assertIn(f"def test_ui_case_{case.id}(", module)
        self.assertIn(f'BROWSERS_{case.id} = UI_BROWSERS.get("{case.id}")', module)
        self.assertIn('"firefox"', module)
        self.assertIn('"webkit"', module)
        compile(module, "test_ui_generated.py", "exec")

    def test_workspace_splits_api_ui_and_code_cases(self):
        ui_case = CaseModel.objects.create(
            project=self.project,
            name="UI 编排用例",
            kind=CaseModel.Kind.UI,
            steps=[{"action": "goto", "path": "/login"}],
        )
        ui_code_case = CaseModel.objects.create(
            project=self.project,
            name="UI 代码用例",
            kind=CaseModel.Kind.UI,
            mode=CaseModel.Mode.CODE,
            code=UI_CODE,
        )
        api_code_case = CaseModel.objects.create(
            project=self.project,
            name="接口代码用例",
            mode=CaseModel.Mode.CODE,
            code="def test_code_api_case():\n    assert True\n",
        )
        workspace = write_workspace(
            self._temp_workspace(),
            [build_case_payload(case) for case in (ui_case, ui_code_case, api_code_case)],
            {"base_url": "http://127.0.0.1:8000", "variables": {}},
        )
        self.assertTrue((workspace / "test_ui_generated.py").exists())
        self.assertFalse((workspace / "test_generated.py").exists())
        self.assertTrue((workspace / f"ui_code_case_{ui_code_case.id}.py").exists())
        self.assertTrue((workspace / f"code_case_{api_code_case.id}.py").exists())
        self.assertFalse((workspace / f"code_case_{ui_code_case.id}.py").exists())

    def _temp_workspace(self):
        import tempfile
        from pathlib import Path

        return Path(tempfile.mkdtemp(prefix="ui_workspace_"))


class UiExecutionTests(BaseAPITestCase):
    """端到端：生成 pytest 工作区 → 子进程执行 → JUnit 结果回填。"""

    @classmethod
    def setUpClass(cls):
        cls.ui_server = ThreadingHTTPServer(("127.0.0.1", 0), UiStubHandler)
        cls.ui_port = cls.ui_server.server_address[1]
        cls.ui_base_url = f"http://127.0.0.1:{cls.ui_port}"
        cls.ui_thread = threading.Thread(target=cls.ui_server.serve_forever, daemon=True)
        cls.ui_thread.start()
        super().setUpClass()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cls.ui_server.shutdown()
        cls.ui_server.server_close()

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.environment.base_url = cls.ui_base_url
        cls.environment.save(update_fields=["base_url"])
        cls.username_element = UiElement.objects.create(
            project=cls.project,
            name="用户名输入框",
            page="登录页",
            locators=[
                {"type": "css", "value": "#missing-username"},
                {"type": "placeholder", "value": "用户名"},
            ],
        )
        cls.ui_case = CaseModel.objects.create(
            project=cls.project,
            name="登录页交互",
            module="登录页",
            kind=CaseModel.Kind.UI,
            priority="P0",
            variables={"username": "tester"},
            ui_config={"browsers": ["chromium"]},
            steps=[
                {"name": "打开登录页", "action": "goto", "path": "/login"},
                {
                    "name": "输入用户名",
                    "action": "fill",
                    "target": {"element_id": cls.username_element.id},
                    "value": "{{username}}",
                },
                {
                    "name": "输入密码",
                    "action": "fill",
                    "target": {"locator": {"type": "css", "value": "#password"}},
                    "value": "Pass@123",
                },
                {
                    "name": "选择角色",
                    "action": "select",
                    "target": {"locator": {"type": "css", "value": "#role"}},
                    "value": "admin",
                },
                {
                    "name": "点击登录",
                    "action": "click",
                    "target": {
                        "locators": [
                            {"type": "css", "value": "#not-exist"},
                            {"type": "role", "value": "button", "name": "登录"},
                        ]
                    },
                },
                {
                    "name": "校验欢迎语",
                    "action": "expect",
                    "target": {"locator": {"type": "css", "value": "#message"}},
                    "assert": {"type": "text_contains", "expected": "欢迎 tester"},
                },
                {
                    "name": "提取欢迎语",
                    "action": "extract",
                    "target": {"locator": {"type": "css", "value": "#message"}},
                    "source": "text",
                    "name": "welcome",
                },
            ],
        )
        cls.ui_code_case = CaseModel.objects.create(
            project=cls.project,
            name="UI 代码模式用例",
            kind=CaseModel.Kind.UI,
            mode=CaseModel.Mode.CODE,
            code=UI_CODE,
            ui_config={"browsers": ["chromium"]},
        )

    def setUp(self):
        super().setUp()
        from apps.environments.services import invalidate_environment_cache

        invalidate_environment_cache(self.environment.id)

    def test_run_ui_case_extracts_context(self):
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        from engine.ui_runtime import run_ui_case

        payload = build_case_payload(self.ui_case)
        context = run_ui_case(
            payload,
            {"base_url": self.ui_base_url, "variables": {}, "ui": {"browsers": ["chromium"]}},
            browser="chromium",
        )
        self.assertEqual(context["welcome"], "欢迎 tester")
        # 候选定位器回退后命中的是占位文本定位器
        self.assertEqual(payload["steps"][1]["target"]["element_name"], "用户名输入框")

    def test_execute_run_updates_case_results(self):
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        from engine.runner import execute_run

        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.ui_case, self.ui_code_case],
            user=self.admin,
            name="UI 用例执行",
            options={
                "is_parallel": False,
                "max_parallel": 1,
                "stop_on_failure": False,
                "rerun_failures": 0,
            },
        )
        fatal = execute_run(run)
        self.assertIsNone(fatal)
        results = {
            item.case_id: item
            for item in CaseResult.objects.filter(run=run).select_related("case")
        }
        self.assertEqual(
            results[self.ui_case.id].status,
            CaseResult.Status.PASSED,
            results[self.ui_case.id].error_message,
        )
        # 正式执行也要落步骤级结果，报告才能看到失败停在第几步
        self.assertTrue(results[self.ui_case.id].steps)
        self.assertEqual(results[self.ui_case.id].steps[0]["browser"], "chromium")
        self.assertTrue(results[self.ui_case.id].steps[0]["steps"])
        self.assertEqual(
            results[self.ui_code_case.id].status,
            CaseResult.Status.PASSED,
            results[self.ui_code_case.id].error_message,
        )

    def test_three_browser_matrix(self):
        """三浏览器矩阵：同一用例在 chromium/firefox/webkit 各执行一次。"""
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        from engine.runner import execute_run

        matrix_case = CaseModel.objects.create(
            project=self.project,
            name="三浏览器打开登录页",
            kind=CaseModel.Kind.UI,
            ui_config={"browsers": ["chromium", "firefox", "webkit"]},
            steps=[
                {"action": "goto", "path": "/login"},
                {
                    "name": "校验地址",
                    "action": "expect",
                    "assert": {"type": "url", "op": "contains", "expected": "/login"},
                },
            ],
        )
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[matrix_case],
            user=self.admin,
            name="UI 三浏览器矩阵",
            options={"is_parallel": True, "max_parallel": 3},
        )
        execute_run(run)
        result = CaseResult.objects.get(run=run, case=matrix_case)
        self.assertEqual(result.status, CaseResult.Status.PASSED, result.error_message)

    def test_probe_locators_marks_matched(self):
        """试定位接口：逐候选返回命中数量、标签与文本。"""
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        response = self.client.post(
            "/api/v1/ui-elements/probe/",
            {
                "url": f"{self.ui_base_url}/login",
                "browser": "chromium",
                "locators": [
                    {"type": "css", "value": "#submit"},
                    {"type": "text", "value": "登录"},
                    {"type": "css", "value": "#not-exist"},
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["browser"], "chromium")
        self.assertEqual(payload["title"], "登录页")
        first = payload["results"][0]
        self.assertTrue(first["matched"])
        self.assertGreaterEqual(first["count"], 1)
        self.assertEqual(first["tag"], "button")
        self.assertIn("登录", first["text"])
        self.assertFalse(payload["results"][2]["matched"])
        self.assertEqual(payload["results"][2]["count"], 0)

    def test_probe_uses_element_locators(self):
        """不传 locators 时按 element_id 取元素库候选定位器验证。"""
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        response = self.client.post(
            "/api/v1/ui-elements/probe/",
            {
                "url": f"{self.ui_base_url}/login",
                "element_id": self.username_element.id,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        results = response.json()["results"]
        self.assertEqual(len(results), 2)
        self.assertFalse(results[0]["matched"])
        self.assertTrue(results[1]["matched"])

    def test_probe_rejects_non_http_url(self):
        response = self.client.post(
            "/api/v1/ui-elements/probe/",
            {
                "url": "file:///etc/passwd",
                "locators": [{"type": "css", "value": "#submit"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_probe_requires_locators(self):
        response = self.client.post(
            "/api/v1/ui-elements/probe/",
            {"url": f"{self.ui_base_url}/login", "locators": []},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_failed_case_collects_ui_artifacts(self):
        """失败用例的截图/trace 落盘并可通过平台接口预览。"""
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        from engine.runner import execute_run

        broken = CaseModel.objects.create(
            project=self.project,
            name="产物采集用例",
            kind=CaseModel.Kind.UI,
            ui_config={"browsers": ["chromium"]},
            steps=[
                {"action": "goto", "path": "/login"},
                {
                    "name": "错误断言",
                    "action": "expect",
                    "target": {"locator": {"type": "css", "value": "#message"}},
                    "assert": {"type": "text_contains", "expected": "不存在"},
                    "timeout": 1500,
                },
            ],
        )
        artifact_dir = Path(tempfile.mkdtemp(prefix="ui_artifact_"))
        self.addCleanup(shutil.rmtree, artifact_dir, True)
        with override_settings(UI_ARTIFACT_DIR=artifact_dir):
            run = create_run(
                project=self.project,
                environment=self.environment,
                cases=[broken],
                user=self.admin,
                name="UI 产物执行",
                options={"is_parallel": False, "max_parallel": 1},
            )
            execute_run(run)

            rows = CaseArtifact.objects.filter(run=run)
            self.assertTrue(rows.filter(kind=CaseArtifact.Kind.SCREENSHOT).exists())
            self.assertTrue(rows.filter(kind=CaseArtifact.Kind.TRACE).exists())
            self.assertTrue((artifact_dir / f"run_{run.id}").is_dir())

            response = self.client.get(f"/api/v1/runs/{run.id}/artifacts/")
            self.assertEqual(response.status_code, 200, response.content)
            payload = response.json()
            self.assertEqual(payload["browsers"], ["chromium"])
            self.assertTrue(payload["results"])

            screenshot = rows.filter(kind=CaseArtifact.Kind.SCREENSHOT).first()
            download = self.client.get(
                f"/api/v1/runs/{run.id}/artifacts/{screenshot.id}/download/"
            )
            self.assertEqual(download.status_code, 200)
            self.assertEqual(download["Content-Type"], "image/png")

    def test_artifacts_endpoint_returns_empty_without_ui(self):
        response = self.client.get("/api/v1/runs/999999/artifacts/")
        self.assertEqual(response.status_code, 404)

    def test_failed_expectation_marks_failed(self):
        if not browser_ready():
            self.skipTest("未安装 Playwright 浏览器内核")
        from engine.runner import execute_run

        broken = CaseModel.objects.create(
            project=self.project,
            name="登录页断言失败",
            kind=CaseModel.Kind.UI,
            ui_config={"browsers": ["chromium"]},
            steps=[
                {"action": "goto", "path": "/login"},
                {
                    "name": "错误断言",
                    "action": "expect",
                    "target": {"locator": {"type": "css", "value": "#message"}},
                    "assert": {"type": "text_contains", "expected": "不存在的文案"},
                    "timeout": 2000,
                },
            ],
        )
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[broken],
            user=self.admin,
            name="UI 失败用例",
            options={"is_parallel": False, "max_parallel": 1},
        )
        execute_run(run)
        result = CaseResult.objects.get(run=run, case=broken)
        self.assertEqual(result.status, CaseResult.Status.FAILED)
        self.assertTrue(result.error_message)


class UiRunOptionsTests(BaseAPITestCase):
    """执行侧：UI 独立并发上限与运行选项里的浏览器矩阵裁剪。"""

    def test_resolve_ui_browsers_filters_invalid(self):
        from engine.runner import _resolve_ui_browsers

        self.assertEqual(_resolve_ui_browsers(None), [])
        self.assertEqual(
            _resolve_ui_browsers(["webkit", "opera", "chromium"]),
            ["chromium", "webkit"],
        )

    def test_trim_case_browsers_uses_run_selection(self):
        from engine.runner import _trim_case_browsers

        self.assertEqual(
            _trim_case_browsers(["firefox", "chromium"], ["chromium"]), ["chromium"]
        )
        self.assertEqual(_trim_case_browsers(["firefox"], ["chromium"]), ["chromium"])
        self.assertEqual(_trim_case_browsers(["webkit"], []), ["webkit"])

    def test_ui_group_caps_workers(self):
        from engine.runner import _split_groups

        targets = [SimpleNamespace(case_id=index) for index in range(1, 11)]
        payloads = {
            index: {"kind": "ui" if index % 2 == 0 else "api"}
            for index in range(1, 11)
        }
        groups = {
            name: (group_targets, workers)
            for name, group_targets, workers in _split_groups(targets, payloads, 10)
        }
        self.assertEqual(len(groups["api"][0]), 5)
        self.assertEqual(groups["api"][1], 5)
        self.assertEqual(len(groups["ui"][0]), 5)
        self.assertEqual(groups["ui"][1], min(5, settings.UI_MAX_WORKERS))

    def test_ui_module_adds_browser_tag(self):
        case = CaseModel.objects.create(
            project=self.project,
            name="浏览器维度标记",
            kind=CaseModel.Kind.UI,
            steps=[{"action": "goto", "path": "/login"}],
        )
        module = build_ui_module([build_case_payload(case)])
        self.assertIn('allure.dynamic.tag("browser:" + browser_name)', module)
        self.assertIn('allure.dynamic.parameter("browser", browser_name)', module)

    def test_bulk_run_rejects_invalid_browsers(self):
        response = self.client.post(
            "/api/v1/testcases/bulk-run/",
            {
                "ids": [self.case.id],
                "environment": self.environment.id,
                "ui_browsers": ["opera"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("ui_browsers", response.json()["message"])

    def test_bulk_run_passes_ui_browsers_to_run_options(self):
        from apps.executions.models import TestRun

        response = self.client.post(
            "/api/v1/testcases/bulk-run/",
            {
                "ids": [self.case.id],
                "environment": self.environment.id,
                "ui_browsers": ["chromium"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        run = TestRun.objects.get(id=response.json()["run_id"])
        self.assertEqual(run.options.get("ui_browsers"), ["chromium"])

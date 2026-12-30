"""UI 自动化优化项：代码导入、命中率统计、引用保护、失败分类、浏览器矩阵。"""
import json
import tempfile
from pathlib import Path

from django.test import SimpleTestCase, override_settings

from apps.executions.models import CaseResult
from apps.executions.services import collect_locator_hits, create_run
from apps.testcases.models import TestCase as CaseModel
from apps.uiauto.models import UiElement
from apps.uiauto.playwright_import import parse_playwright_code
from engine.runner import infer_failure_type, parse_junit

from tests.base import BaseAPITestCase


class PlaywrightImportTests(SimpleTestCase):
    def test_parse_common_actions(self):
        code = """
await page.goto("https://example.com/login");
await page.get_by_label("用户名").fill("admin");
await page.get_by_role("button", name="登录").click();
await page.wait_for_timeout(500);
await page.locator("#submit").press("Enter");
await expect(page.get_by_text("欢迎 admin")).to_be_visible();
await expect(page).to_have_url("/dashboard");
"""
        result = parse_playwright_code(code)
        actions = [step["action"] for step in result["steps"]]
        self.assertEqual(
            actions, ["goto", "fill", "click", "wait", "press", "expect", "expect"]
        )
        self.assertEqual(
            result["steps"][1]["target"]["locators"][0],
            {"type": "label", "value": "用户名"},
        )
        self.assertEqual(result["steps"][2]["target"]["locators"][0]["name"], "登录")
        self.assertEqual(result["steps"][3]["ms"], 500)
        self.assertEqual(result["steps"][4]["key"], "Enter")
        self.assertEqual(result["steps"][5]["assert"]["type"], "visible")
        self.assertEqual(result["steps"][6]["assert"]["type"], "url")

    def test_unknown_statement_reported(self):
        result = parse_playwright_code('const token = await doSomething("x");')
        self.assertEqual(result["steps"], [])
        self.assertTrue(result["warnings"])

    def test_xpath_locator_detected(self):
        result = parse_playwright_code('await page.locator("//button[@id=\'ok\']").click();')
        self.assertEqual(
            result["steps"][0]["target"]["locators"][0], {"type": "xpath", "value": "//button[@id='ok']"}
        )


class JunitBrowserMatrixTests(SimpleTestCase):
    def test_parse_junit_collects_browser_matrix(self):
        xml = """<testsuites><testsuite>
        <testcase classname="test_ui_generated" name="test_ui_case_12[chromium-row0]" time="1.0"/>
        <testcase classname="test_ui_generated" name="test_ui_case_12[webkit-row0]" time="2.0">
            <failure message="boom">trace</failure>
        </testcase>
        </testsuite></testsuites>"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "junit.xml"
            path.write_text(xml, encoding="utf-8")
            results = parse_junit(path)
        entry = results[12]
        self.assertEqual(entry["status"], "failed")
        self.assertEqual(entry["browsers"], {"chromium": "passed", "webkit": "failed"})

    def test_infer_failure_type(self):
        self.assertEqual(
            infer_failure_type("定位元素失败，候选定位器均未命中：css=#a"),
            "locator_failed",
        )
        self.assertEqual(
            infer_failure_type('Locator.click: Timeout 10000ms exceeded. waiting for locator("#x")'),
            "element_timeout",
        )
        self.assertEqual(infer_failure_type("断言失败：期望 1 实际 2"), "assert_mismatch")
        self.assertEqual(infer_failure_type("net::ERR_CONNECTION_REFUSED"), "env_issue")
        self.assertEqual(infer_failure_type(""), "")


class LocatorHitStatsTests(BaseAPITestCase):
    def test_collect_locator_hits_accumulates(self):
        element = UiElement.objects.create(
            project=self.project,
            name="命中统计元素",
            locators=[{"type": "css", "value": "#submit"}, {"type": "text", "value": "登录"}],
        )
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
        )
        with tempfile.TemporaryDirectory() as tmp:
            hits_dir = Path(tmp) / f"run_{run.id}" / "101" / "chromium"
            hits_dir.mkdir(parents=True)
            (hits_dir / "locator_hits.json").write_text(
                json.dumps(
                    [
                        {"element_id": element.id, "index": 1, "fallback": True, "total": 2},
                        {"element_id": element.id, "index": 0, "fallback": False, "total": 2},
                    ]
                ),
                encoding="utf-8",
            )
            with override_settings(UI_ARTIFACT_DIR=Path(tmp)):
                updated = collect_locator_hits(run)
        self.assertEqual(updated, 1)
        element.refresh_from_db()
        self.assertEqual(element.hit_stats["total"], 2)
        self.assertEqual(element.hit_stats["fallback"], 1)
        self.assertEqual(element.hit_stats["by_index"], {"1": 1, "2": 1})
        self.assertEqual(element.fallback_rate, 50.0)


class ElementUsageGuardTests(BaseAPITestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.element = UiElement.objects.create(
            project=cls.project,
            name="登录按钮",
            page="登录页",
            locators=[{"type": "css", "value": "#submit"}],
        )
        cls.ui_case = CaseModel.objects.create(
            project=cls.project,
            name="UI-登录流程",
            kind=CaseModel.Kind.UI,
            steps=[
                {"action": "goto", "url": "/login"},
                {"action": "click", "target": {"element_id": cls.element.id}},
            ],
        )

    def test_usages_lists_referencing_steps(self):
        payload = self.client.get(
            f"/api/v1/ui-elements/{self.element.id}/usages/"
        ).json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["items"][0]["case_name"], "UI-登录流程")
        self.assertEqual(payload["items"][0]["field"], "steps")
        self.assertEqual(payload["items"][0]["index"], 2)

    def test_delete_rejected_when_referenced(self):
        response = self.client.delete(f"/api/v1/ui-elements/{self.element.id}/")
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("引用", response.json()["message"])
        self.assertTrue(UiElement.objects.filter(id=self.element.id).exists())

    def test_delete_allowed_without_reference(self):
        element = UiElement.objects.create(
            project=self.project,
            name="未被引用元素",
            locators=[{"type": "css", "value": "#free"}],
        )
        response = self.client.delete(f"/api/v1/ui-elements/{element.id}/")
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(UiElement.objects.filter(id=element.id).exists())


class UiCodeImportApiTests(BaseAPITestCase):
    def test_import_ui_code_returns_steps(self):
        response = self.client.post(
            "/api/v1/testcases/import-ui-code/",
            {
                "code": (
                    'await page.goto("/login");\n'
                    'await page.get_by_role("button", name="登录").click();'
                )
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["total"], 2)
        self.assertEqual(payload["steps"][0]["action"], "goto")

    def test_import_ui_code_requires_content(self):
        response = self.client.post(
            "/api/v1/testcases/import-ui-code/", {"code": "   "}, format="json"
        )
        self.assertEqual(response.status_code, 400)


class UiDryRunValidationTests(BaseAPITestCase):
    def test_dry_run_rejects_api_case(self):
        response = self.client.post(
            f"/api/v1/testcases/{self.case.id}/dry-run/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("仅 UI 用例", response.json()["message"])

    def test_dry_run_rejects_invalid_steps(self):
        ui_case = CaseModel.objects.create(
            project=self.project,
            name="UI-步骤校验",
            kind=CaseModel.Kind.UI,
            steps=[{"action": "goto", "url": "/login"}],
        )
        response = self.client.post(
            f"/api/v1/testcases/{ui_case.id}/dry-run/",
            {"steps": [{"action": "magic"}]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_dry_run_rejects_unknown_browser(self):
        ui_case = CaseModel.objects.create(
            project=self.project,
            name="UI-浏览器校验",
            kind=CaseModel.Kind.UI,
            steps=[{"action": "goto", "url": "/login"}],
        )
        response = self.client.post(
            f"/api/v1/testcases/{ui_case.id}/dry-run/",
            {"browser": "edge"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class LoginStateHintTests(SimpleTestCase):
    """登录态过期提示：页面停在登录页时给出可操作提示，避免误判成元素失效。"""

    class _FakePage:
        def __init__(self, url: str):
            self.url = url

    def test_hint_when_redirected_to_login(self):
        from engine.ui_runtime import _login_state_hint

        hint = _login_state_hint(self._FakePage("http://x/login?next=/home"), "/tmp/state.json")
        self.assertIn("登录态可能已过期", hint)

    def test_no_hint_without_storage_state(self):
        from engine.ui_runtime import _login_state_hint

        self.assertEqual(
            _login_state_hint(self._FakePage("http://x/login"), ""),
            "",
        )

    def test_no_hint_on_normal_page(self):
        from engine.ui_runtime import _login_state_hint

        self.assertEqual(
            _login_state_hint(self._FakePage("http://x/dashboard"), "/tmp/state.json"),
            "",
        )


class UiSessionCleanupTests(SimpleTestCase):
    def test_cleanup_expired_session_files(self):
        import os
        import time as time_module

        from apps.executions.services import cleanup_expired_ui_sessions

        with tempfile.TemporaryDirectory() as tmp:
            session_dir = Path(tmp)
            expired = session_dir / "project_1" / "session_state.json"
            fresh = session_dir / "project_2" / "session_state.json"
            for file in (expired, fresh):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text("{}", encoding="utf-8")
            old = time_module.time() - 10 * 86400
            os.utime(expired, (old, old))
            with override_settings(UI_SESSION_DIR=session_dir):
                result = cleanup_expired_ui_sessions(days=7)
            self.assertEqual(result["deleted"], 1)
            self.assertFalse(expired.exists())
            self.assertTrue(fresh.exists())


class FlakyRankingTests(BaseAPITestCase):
    """不稳定用例排行要把「首轮失败、重跑通过」计入通过向，否则抖动会被漏掉。"""

    def test_flaky_run_counted_in_ranking(self):
        passing = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
        )
        failing = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
        )
        CaseResult.objects.filter(id=self.case_result(passing).id).update(
            status=CaseResult.Status.PASSED, flaky=True
        )
        CaseResult.objects.filter(id=self.case_result(failing).id).update(
            status=CaseResult.Status.FAILED, error_message="boom"
        )
        payload = self.client.get("/api/v1/runs/flaky/?days=30").json()
        items = payload["results"] if isinstance(payload, dict) else payload
        row = next(item for item in items if item["case_id"] == self.case.id)
        self.assertEqual(row["flaky"], 1)
        self.assertEqual(row["failed"], 1)
        self.assertEqual(row["pass_rate"], 50.0)
        self.assertGreater(row["flaky_score"], 0)

    def case_result(self, run):
        return CaseResult.objects.get(run=run, case_id=self.case.id)

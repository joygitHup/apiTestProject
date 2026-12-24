"""P0-P5 新增能力回归测试：安全加固、用例能力、执行增强、数据导入、协作治理与性能。"""
import json
from datetime import timedelta

import requests
from django.core import mail
from django.core.cache import cache
from django.utils import timezone

from apps.accounts.models import Role
from apps.apis.models import MockRule
from apps.common.caching import invalidate_dashboard_cache
from apps.common.models import AuditLog, SystemSetting
from apps.common.security import revoke_user_tokens
from apps.environments.services import build_environment_context
from apps.executions.models import CaseResult, TestRun
from apps.executions.services import create_run
from apps.notifications.models import NotificationChannel
from apps.notifications.services import dispatch_run_notifications
from apps.testcases.models import TestCase
from engine.runtime import EnvContext, evaluate_assertion, render, run_ast_case
from tests.base import ADMIN_PASSWORD, STUB_PASSWORD, STUB_USERNAME, BaseAPITestCase


def _response(payload=None, status_code=200, text=None, headers=None) -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    body = text if text is not None else json.dumps(payload, ensure_ascii=False)
    response._content = (body or "").encode("utf-8")
    response.headers.update(headers or {"Content-Type": "application/json"})
    return response


class SecurityHardeningTests(BaseAPITestCase):
    """P0：角色越权、登出拉黑、登录防爆破、项目只读约束。"""

    def test_viewer_cannot_escalate_role_permissions(self):
        response = self.viewer_client.patch(
            f"/api/v1/auth/roles/{self.viewer_role.id}/",
            {"permissions": ["*"]},
            format="json",
        )
        self.assertEqual(response.status_code, 403, response.content)

    def test_logout_blacklists_refresh_token(self):
        login = self.client.post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": ADMIN_PASSWORD},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        refresh = login.json()["refresh"]
        response = self.client.post(
            "/api/v1/auth/logout/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        from rest_framework.test import APIClient

        anonymous = APIClient()
        blocked = anonymous.post(
            "/api/v1/auth/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(blocked.status_code, 401, blocked.content)

    def test_change_password_revokes_existing_tokens(self):
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        user = get_user_model().objects.create_user(
            username="token-user", password="Token@123456", role=self.viewer_role
        )
        refresh = str(RefreshToken.for_user(user))
        revoke_user_tokens(user)
        anonymous = APIClient()
        blocked = anonymous.post(
            "/api/v1/auth/refresh/", {"refresh": refresh}, format="json"
        )
        self.assertEqual(blocked.status_code, 401, blocked.content)

    def test_login_lockout_after_repeated_failures(self):
        from django.contrib.auth import get_user_model

        get_user_model().objects.create_user(
            username="lock-target", password="Lock@123456", role=self.viewer_role
        )
        for _ in range(5):
            response = self.client.post(
                "/api/v1/auth/login/",
                {"username": "lock-target", "password": "wrong-pass"},
                format="json",
            )
        self.assertEqual(response.status_code, 423, response.content)
        blocked = self.client.post(
            "/api/v1/auth/login/",
            {"username": "lock-target", "password": "Lock@123456"},
            format="json",
        )
        self.assertEqual(blocked.status_code, 423, blocked.content)

    def test_project_viewer_cannot_write_even_with_capability(self):
        from django.contrib.auth import get_user_model
        from apps.projects.models import ProjectMember

        editor_role = Role.objects.create(
            code="editor",
            name="编辑",
            permissions=["project:read", "case:read", "case:write"],
        )
        editor = get_user_model().objects.create_user(
            username="editor", password="Editor@123456", role=editor_role
        )
        ProjectMember.objects.create(
            project=self.project, user=editor, role=ProjectMember.Role.VIEWER
        )
        client = self.login_client("editor", "Editor@123456")
        blocked = client.post(
            "/api/v1/testcases/",
            {"project": self.project.id, "name": "越权用例", "steps": []},
            format="json",
        )
        self.assertEqual(blocked.status_code, 403, blocked.content)

    def test_password_min_length_from_settings(self):
        SystemSetting.objects.create(
            key="security",
            value={"mask_secrets": True, "password_min_length": 12, "session_hours": 8},
        )
        response = self.client.post(
            "/api/v1/auth/users/",
            {
                "username": "short-pass",
                "name": "短密码",
                "password": "Abc@1234",
                "role": self.viewer_role.id,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)


class CaseEngineTests(BaseAPITestCase):
    """P1：断言扩展、动态变量、步骤控制与前置/后置步骤。"""

    def test_extended_assertions(self):
        response = _response({"code": 0, "data": {"token": "x", "items": [1, 2]}})
        schema = {
            "type": "object",
            "required": ["code", "data"],
            "properties": {
                "code": {"type": "integer"},
                "data": {
                    "type": "object",
                    "properties": {"items": {"type": "array"}},
                },
            },
        }
        passed, detail = evaluate_assertion(
            {"type": "json_schema", "schema": schema}, response, 10
        )
        self.assertTrue(passed, detail)

        bad, _ = evaluate_assertion(
            {"type": "json_schema", "schema": {"type": "array"}}, response, 10
        )
        self.assertFalse(bad)

        matched, _ = evaluate_assertion(
            {"type": "regex", "pattern": r'"token"\s*:\s*"x"'}, response, 10
        )
        self.assertTrue(matched)

        xml_response = _response(
            text="<root><user><name>tester</name></user></root>",
            headers={"Content-Type": "application/xml"},
        )
        xpath_ok, _ = evaluate_assertion(
            {"type": "xpath", "expr": "./user/name", "expected": "tester"},
            xml_response,
            10,
        )
        self.assertTrue(xpath_ok)

    def test_dynamic_variables_and_row_reference(self):
        self.assertTrue(render("{{$timestamp}}", {}).isdigit())
        self.assertEqual(len(render("{{$uuid}}", {})), 36)
        self.assertTrue(render("{{$randomInt}}", {}).isdigit())
        self.assertEqual(len(render("{{$randomString}}", {})), 10)
        self.assertEqual(
            render("{{row.sku}}", {}, {"sku": "A-1"}),
            "A-1",
        )

    def test_setup_teardown_and_step_controls(self):
        env = EnvContext(base_url=self.stub_base_url, timeout=5)
        case = {
            "variables": {"username": STUB_USERNAME, "password": STUB_PASSWORD},
            "setup_steps": [
                {
                    "name": "登录取 token",
                    "method": "POST",
                    "path": "/api/v1/auth/login",
                    "json": {"username": "{{username}}", "password": "{{password}}"},
                    "assertions": [{"type": "status_code", "expected": 200}],
                    "extract": [{"name": "token", "source": "body", "expr": "$.data.token"}],
                }
            ],
            "steps": [
                {
                    "name": "跳过步骤",
                    "method": "GET",
                    "path": "/api/v1/not-exist",
                    "when": "{{missing_flag}} != yes",
                },
                {
                    "name": "条件执行",
                    "method": "GET",
                    "path": "/api/v1/profile",
                    "headers": {"Authorization": "Bearer {{token}}"},
                    "wait_before": 10,
                    "retry": 1,
                    "repeat": 2,
                    "when": "{{token}} == stub-token",
                    "assertions": [
                        {"type": "status_code", "expected": 200},
                        {"type": "jsonpath", "expr": "$.data.name", "expected": STUB_USERNAME},
                    ],
                },
            ],
            "teardown_steps": [
                {
                    "name": "后置探活",
                    "method": "GET",
                    "path": "/",
                    "assertions": [{"type": "status_code", "expected": 200}],
                }
            ],
        }
        context = run_ast_case(case, env)
        self.assertEqual(context.get("token"), "stub-token")

    def test_create_case_with_new_assertion_and_setup_steps(self):
        payload = {
            "project": self.project.id,
            "name": "新断言用例",
            "mode": "ast",
            "setup_steps": [
                {
                    "name": "前置",
                    "method": "GET",
                    "path": "/api/v1/orders",
                    "assertions": [{"type": "status_code", "expected": 200}],
                }
            ],
            "steps": [
                {
                    "name": "订单",
                    "method": "GET",
                    "path": "/api/v1/orders",
                    "wait_before": 100,
                    "retry": 2,
                    "repeat": 1,
                    "when": "1 == 1",
                    "assertions": [
                        {"type": "json_schema", "schema": {"type": "object"}},
                        {"type": "regex", "pattern": "code"},
                        {"type": "xpath", "expr": "./root", "expected": "x"},
                    ],
                }
            ],
        }
        response = self.client.post("/api/v1/testcases/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(len(body["setup_steps"]), 1)
        self.assertEqual(body["review_status"], "pending")

    def test_invalid_assertion_type_rejected(self):
        response = self.client.post(
            "/api/v1/testcases/",
            {
                "project": self.project.id,
                "name": "非法断言",
                "steps": [
                    {
                        "name": "s1",
                        "path": "/x",
                        "assertions": [{"type": "unknown_assert"}],
                    }
                ],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)


class ExecutionEnhancementTests(BaseAPITestCase):
    """P2：批量执行、整条重跑、JUnit、基线对比、趋势与 SSE。"""

    def _run_with_results(self, name: str, statuses: list[str]) -> TestRun:
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
            name=name,
        )
        result = run.case_results.first()
        if result:
            result.status = statuses[0]
            result.error_message = "断言失败" if statuses[0] != "passed" else ""
            result.save(update_fields=["status", "error_message"])
        run.recalculate()
        run.status = TestRun.Status.FAILED if statuses[0] != "passed" else TestRun.Status.PASSED
        run.save(update_fields=["status", "pass_rate", "total", "passed", "failed"])
        return run

    def test_bulk_run_creates_run(self):
        response = self.client.post(
            "/api/v1/testcases/bulk-run/",
            {"ids": [self.case.id], "environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["total"], 1)

    def test_bulk_run_requires_same_project(self):
        TestCase.objects.create(
            project=self.isolated_project, name="外部用例", module="外部"
        )
        external = TestCase.objects.filter(project=self.isolated_project).first()
        response = self.client.post(
            "/api/v1/testcases/bulk-run/",
            {"ids": [self.case.id, external.id], "environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_rerun_all_mode(self):
        run = self._run_with_results("整条重跑", ["failed"])
        response = self.client.post(
            f"/api/v1/runs/{run.id}/rerun/", {"mode": "all"}, format="json"
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["total"], 1)

    def test_junit_export(self):
        run = self._run_with_results("JUnit 导出", ["failed"])
        response = self.client.get(f"/api/v1/runs/{run.id}/junit/")
        self.assertEqual(response.status_code, 200)
        content = response.content.decode("utf-8")
        self.assertIn("<testsuite", content)
        self.assertIn("<failure", content)

    def test_compare_with_baseline(self):
        baseline = self._run_with_results("基线", ["passed"])
        target = self._run_with_results("本次", ["failed"])
        response = self.client.get(
            f"/api/v1/runs/{target.id}/compare/", {"baseline": baseline.id}
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["delta"]["failed"], 1)
        self.assertTrue(payload["regressions"])

    def test_compare_requires_baseline(self):
        run = self._run_with_results("缺基线", ["passed"])
        response = self.client.get(f"/api/v1/runs/{run.id}/compare/")
        self.assertEqual(response.status_code, 400)

    def test_run_trend(self):
        self._run_with_results("趋势", ["passed"])
        response = self.client.get("/api/v1/runs/trend/", {"days": 7})
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(len(payload["points"]), 7)

    def test_flaky_ranking(self):
        self._run_with_results("不稳定-1", ["passed"])
        self._run_with_results("不稳定-2", ["failed"])
        self._run_with_results("不稳定-3", ["failed"])
        response = self.client.get("/api/v1/runs/flaky/", {"days": 14})
        self.assertEqual(response.status_code, 200, response.content)
        results = response.json()["results"]
        self.assertEqual(len(results), 1, results)
        first = results[0]
        self.assertEqual(first["case_id"], self.case.id)
        self.assertEqual(first["runs"], 3)
        self.assertEqual(first["passed"], 1)
        self.assertEqual(first["failed"], 2)
        self.assertGreater(first["flaky_score"], 0)
        self.assertIn(first["last_status"], {"passed", "failed"})

    def test_flaky_skips_single_run_cases(self):
        self._run_with_results("单次执行", ["passed"])
        response = self.client.get("/api/v1/runs/flaky/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["results"], [])

    def test_set_failure_type(self):
        run = self._run_with_results("失败分类", ["failed"])
        result = run.case_results.first()
        response = self.client.patch(
            f"/api/v1/runs/{run.id}/cases/{result.id}/failure-type/",
            {"failure_type": "env_issue"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["failure_type"], "env_issue")
        result.refresh_from_db()
        self.assertEqual(result.failure_type, "env_issue")

    def test_set_failure_type_rejects_invalid(self):
        run = self._run_with_results("失败分类非法", ["failed"])
        result = run.case_results.first()
        response = self.client.patch(
            f"/api/v1/runs/{run.id}/cases/{result.id}/failure-type/",
            {"failure_type": "unknown_type"},
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_events_stream_snapshot(self):
        run = self._run_with_results("实时日志", ["passed"])
        response = self.client.get(f"/api/v1/runs/{run.id}/events/", {"once": 1})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response["Content-Type"])
        body = b"".join(response.streaming_content).decode("utf-8")
        self.assertIn("data:", body)
        self.assertIn(str(run.id), body)

    def test_patch_run_remark_and_assignee(self):
        run = self._run_with_results("协作信息", ["failed"])
        response = self.client.patch(
            f"/api/v1/runs/{run.id}/",
            {"remark": "环境抖动", "assignee": self.admin.id},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["remark"], "环境抖动")
        self.assertEqual(payload["assignee"], self.admin.id)

    def test_bulk_review_cases(self):
        response = self.client.post(
            "/api/v1/testcases/bulk-review/",
            {"ids": [self.case.id], "review_status": "approved", "remark": "覆盖充分"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.case.refresh_from_db()
        self.assertEqual(self.case.review_status, "approved")
        self.assertEqual(self.case.review_remark, "覆盖充分")

    def test_bulk_review_rejects_unknown_status(self):
        response = self.client.post(
            "/api/v1/testcases/bulk-review/",
            {"ids": [self.case.id], "review_status": "done"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class DataAndMockTests(BaseAPITestCase):
    """P3：数据行分页、导入模式、XLSX 导出、Swagger 预演与 Mock。"""

    def test_rows_pagination(self):
        response = self.client.get(
            f"/api/v1/datasets/{self.dataset.id}/rows/",
            {"page": 1, "page_size": 1},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 2)
        self.assertEqual(len(payload["results"]), 1)

    def test_import_append_and_merge(self):
        append = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"rows": [{"username": "tester3", "password": "Pass@789"}], "mode": "append"},
            format="json",
        )
        self.assertEqual(append.status_code, 200, append.content)
        self.assertEqual(append.json()["rows_count"], 3)

        merge = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {
                "rows": [{"username": STUB_USERNAME, "nickname": "主账号"}],
                "mode": "merge",
                "key": "username",
            },
            format="json",
        )
        self.assertEqual(merge.status_code, 200, merge.content)
        self.assertEqual(merge.json()["rows_count"], 3)
        row = self.dataset.rows.order_by("row_index").first()
        self.assertEqual(row.data.get("nickname"), "主账号")
        self.assertEqual(row.data.get("password"), STUB_PASSWORD)

    def test_import_rejects_unknown_mode(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"rows": [{"a": 1}], "mode": "upsert"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_export_xlsx(self):
        response = self.client.get(
            f"/api/v1/datasets/{self.dataset.id}/export/", {"fmt": "xlsx"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("spreadsheetml", response["Content-Type"])
        self.assertTrue(response.content.startswith(b"PK"))

    def test_swagger_import_dry_run(self):
        before = self.project.apis.count()
        spec = {
            "swagger": "2.0",
            "paths": {
                "/api/v1/new-order": {
                    "post": {"summary": "新建订单", "tags": ["订单模块"]},
                }
            },
        }
        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": spec, "dry_run": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertTrue(payload["dry_run"])
        self.assertEqual(payload["created"], 1)
        self.assertEqual(self.project.apis.count(), before)

    def test_mock_rule_dispatch(self):
        MockRule.objects.create(
            project=self.project,
            name="订单 Mock",
            method="GET",
            path="/api/v1/orders",
            body={"code": 0, "data": {"mock": True}},
        )
        from rest_framework.test import APIClient

        anonymous = APIClient()
        response = anonymous.get("/api/mock/api/v1/orders")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["data"]["mock"], True)
        self.assertTrue(response["X-Mock-Rule"])

        missing = anonymous.get("/api/mock/api/v1/unknown")
        self.assertEqual(missing.status_code, 404)

    def test_mock_rule_validation(self):
        response = self.client.post(
            "/api/v1/mock-rules/",
            {
                "project": self.project.id,
                "name": "非法状态码",
                "method": "GET",
                "path": "/mock/x",
                "status_code": 999,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)


class CollaborationTests(BaseAPITestCase):
    """P4：通知模板与事件校验、负责人提醒、审计清理。"""

    def _run(self, status=TestRun.Status.FAILED) -> TestRun:
        run = create_run(
            project=self.project,
            environment=self.environment,
            cases=[self.case],
            user=self.admin,
            name="通知执行",
        )
        run.status = status
        run.passed = 1 if status == TestRun.Status.PASSED else 0
        run.failed = 0 if status == TestRun.Status.PASSED else 1
        run.total = 1
        run.pass_rate = 100.0 if run.passed else 0.0
        run.save()
        return run

    def test_notification_template_and_owner_mention(self):
        SystemSetting.objects.create(
            key="notification",
            value={"notify_on_success": False, "notify_on_failure": True},
        )
        channel = NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="邮件通知",
            target="qa@example.com",
            template="执行 {name} 结束，状态 {status}，通过率 {pass_rate}%",
            mention_owner=True,
        )
        run = self._run()
        mail.outbox.clear()
        sent = dispatch_run_notifications(run)
        self.assertIn(channel.name, sent)
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn(run.name, body)
        self.assertIn("通过率", body)
        self.assertIn(self.admin.display_name, body)

    def test_notification_respects_system_switch(self):
        channel = NotificationChannel.objects.create(
            type=NotificationChannel.Type.EMAIL,
            name="成功通知",
            target="qa@example.com",
        )
        SystemSetting.objects.create(
            key="notification",
            value={"notify_on_success": False, "notify_on_failure": True},
        )
        run = self._run(TestRun.Status.PASSED)
        mail.outbox.clear()
        sent = dispatch_run_notifications(run)
        self.assertEqual(sent, [])
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(channel.events)

    def test_notification_event_validation(self):
        response = self.client.post(
            "/api/v1/notifications/",
            {
                "type": "email",
                "name": "非法事件",
                "target": "qa@example.com",
                "events": ["未知事件"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400, response.content)

    def test_audit_log_cleanup(self):
        from apps.common.tasks import cleanup_audit_logs

        log = AuditLog.objects.create(username="admin", action="测试操作")
        AuditLog.objects.filter(id=log.id).update(
            created_at=timezone.now() - timedelta(days=400)
        )
        result = cleanup_audit_logs()
        self.assertGreaterEqual(result["deleted"], 1)
        self.assertFalse(AuditLog.objects.filter(id=log.id).exists())


class PerformanceTests(BaseAPITestCase):
    """P5：仪表盘缓存、指标端点与环境变量缓存失效。"""

    def test_dashboard_cache_and_invalidation(self):
        first = self.client.get("/api/v1/dashboard/summary/")
        self.assertEqual(first.status_code, 200)
        from django.core.cache import cache as django_cache

        version_key_found = any(
            "dashboard:summary:" in key for key in django_cache._cache
        )
        self.assertTrue(version_key_found)
        invalidate_dashboard_cache()
        second = self.client.get("/api/v1/dashboard/summary/")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(first.json()["stats"], second.json()["stats"])

    def test_metrics_json_and_prometheus(self):
        response = self.client.get("/api/v1/metrics/")
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        for key in ("runs_by_status", "runs_today", "queue_length", "active_runs"):
            self.assertIn(key, payload)

        prometheus = self.client.get("/api/v1/metrics/", {"prometheus": 1})
        self.assertEqual(prometheus.status_code, 200)
        self.assertIn("apitest_runs_today", prometheus.content.decode())

    def test_environment_variable_cache_invalidation(self):
        cache.clear()
        context = build_environment_context(self.environment)
        self.assertEqual(context["variables"]["username"], STUB_USERNAME)
        variable = self.environment.variables.get(key="username")
        response = self.client.patch(
            f"/api/v1/environments/{self.environment.id}/variables/{variable.id}/",
            {"value": "tester-updated"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        refreshed = build_environment_context(self.environment)
        self.assertEqual(refreshed["variables"]["username"], "tester-updated")

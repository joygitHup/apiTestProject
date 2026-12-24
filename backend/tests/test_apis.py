"""接口定义、分组统计、Swagger 导入与在线调试测试。"""
from apps.apis.models import ApiDefinition

from tests.base import BaseAPITestCase


class ApiDefinitionTests(BaseAPITestCase):
    def test_list_filter_and_search(self):
        response = self.client.get("/api/v1/apis/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 3)

        viewer_payload = self.viewer_client.get("/api/v1/apis/").json()
        self.assertEqual(viewer_payload["count"], 2)
        self.assertNotIn(
            "外部接口", [item["name"] for item in viewer_payload["results"]]
        )

        response = self.client.get("/api/v1/apis/?group=订单模块")
        payload = response.json()
        self.assertEqual(payload["count"], 1)
        self.assertEqual(payload["results"][0]["name"], "查询订单列表")

        response = self.client.get("/api/v1/apis/?search=登录")
        self.assertEqual(response.json()["count"], 1)

    def test_create_requires_leading_slash(self):
        response = self.client.post(
            "/api/v1/apis/",
            {
                "project": self.project.id,
                "name": "创建订单",
                "method": "POST",
                "path": "api/v1/orders",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("/", response.json()["message"])

    def test_create_update_delete(self):
        response = self.client.post(
            "/api/v1/apis/",
            {
                "project": self.project.id,
                "name": "创建订单",
                "method": "POST",
                "path": "/api/v1/orders",
                "group": "订单模块",
                "body_template": {"sku": "A-1"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        api_id = response.json()["id"]
        self.assertEqual(response.json()["source"], ApiDefinition.Source.MANUAL)

        response = self.client.patch(
            f"/api/v1/apis/{api_id}/", {"description": "下单接口"}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["description"], "下单接口")

        response = self.client.delete(f"/api/v1/apis/{api_id}/")
        self.assertEqual(response.status_code, 204)

    def test_duplicate_method_and_path_rejected(self):
        response = self.client.post(
            "/api/v1/apis/",
            {
                "project": self.project.id,
                "name": "重复登录",
                "method": "POST",
                "path": "/api/v1/auth/login",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_groups_statistics(self):
        response = self.client.get(
            f"/api/v1/apis/groups/?project={self.project.id}"
        )
        self.assertEqual(response.status_code, 200)
        groups = {item["name"]: item["count"] for item in response.json()}
        self.assertEqual(groups["认证模块"], 1)
        self.assertEqual(groups["订单模块"], 1)

    def test_viewer_cannot_create_api(self):
        response = self.viewer_client.post(
            "/api/v1/apis/",
            {
                "project": self.project.id,
                "name": "越权接口",
                "method": "GET",
                "path": "/api/v1/forbidden",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class SwaggerImportTests(BaseAPITestCase):
    def _spec(self):
        return {
            "paths": {
                "/api/v1/refunds": {
                    "get": {"summary": "查询退款", "tags": ["售后模块"]},
                    "post": {"summary": "发起退款", "tags": ["售后模块"]},
                }
            }
        }

    def test_import_creates_then_updates(self):
        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": self._spec()},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["created"], 2)
        self.assertEqual(payload["updated"], 0)
        self.assertEqual(
            ApiDefinition.objects.filter(
                project=self.project, source=ApiDefinition.Source.SWAGGER
            ).count(),
            2,
        )

        spec = self._spec()
        spec["paths"]["/api/v1/refunds"]["get"]["summary"] = "查询退款列表"
        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": spec},
            format="json",
        )
        self.assertEqual(response.json()["created"], 0)
        self.assertEqual(response.json()["updated"], 2)
        self.assertTrue(
            ApiDefinition.objects.filter(name="查询退款列表").exists()
        )

    def test_import_requires_project_and_valid_spec(self):
        response = self.client.post(
            "/api/v1/apis/import-swagger/", {"spec": self._spec()}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("项目", response.json()["message"])

        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": {"info": {}}},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("paths", response.json()["message"])

    def test_import_groups_by_tag_by_default(self):
        self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": self._spec()},
            format="json",
        )
        self.assertEqual(
            ApiDefinition.objects.filter(
                project=self.project, group="售后模块"
            ).count(),
            2,
        )

    def test_import_groups_by_path_when_tag_missing(self):
        spec = {
            "paths": {
                "/api/v1/users/{id}/": {"get": {"summary": "用户详情"}},
                "/api/v1/orders/": {"get": {"summary": "订单列表"}},
                "/health": {"get": {"summary": "健康检查"}},
            }
        }
        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": spec, "group_by": "auto"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        groups = dict(
            ApiDefinition.objects.filter(project=self.project).values_list(
                "path", "group"
            )
        )
        self.assertEqual(groups["/api/v1/users/{id}/"], "users")
        self.assertEqual(groups["/api/v1/orders/"], "orders")
        self.assertEqual(groups["/health"], "health")

    def test_import_group_by_path_ignores_noisy_tags(self):
        spec = {
            "paths": {
                "/api/v1/refunds/": {
                    "get": {"summary": "退款列表", "tags": ["v1"]},
                }
            }
        }
        self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": spec, "group_by": "auto"},
            format="json",
        )
        self.assertEqual(
            ApiDefinition.objects.get(project=self.project, path="/api/v1/refunds/").group,
            "refunds",
        )

    def test_import_group_by_none_falls_into_default(self):
        self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.project.id, "spec": self._spec(), "group_by": "none"},
            format="json",
        )
        self.assertEqual(
            ApiDefinition.objects.filter(
                project=self.project, group="默认分组"
            ).count(),
            2,
        )

    def test_reclassify_updates_existing_groups(self):
        ApiDefinition.objects.create(
            project=self.project,
            name="用户列表",
            method="GET",
            path="/api/v1/users/",
            group="默认分组",
            tags=[],
        )
        ApiDefinition.objects.create(
            project=self.project,
            name="退款列表",
            method="GET",
            path="/api/v1/refunds/",
            group="默认分组",
            tags=["售后模块"],
        )
        response = self.client.post(
            "/api/v1/apis/reclassify/",
            {"project": self.project.id, "group_by": "auto"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        # 基线用例数据里也可能有需要归类的接口，这里只要求至少覆盖本次新建的两条
        self.assertGreaterEqual(response.json()["updated"], 2)
        self.assertEqual(
            ApiDefinition.objects.get(path="/api/v1/users/").group, "users"
        )
        self.assertEqual(
            ApiDefinition.objects.get(path="/api/v1/refunds/").group, "售后模块"
        )

    def test_import_into_missing_project(self):
        response = self.client.post(
            "/api/v1/apis/import-swagger/",
            {"project": 999999, "spec": self._spec()},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_non_member_cannot_import(self):
        response = self.viewer_client.post(
            "/api/v1/apis/import-swagger/",
            {"project": self.isolated_project.id, "spec": self._spec()},
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class ApiDebugTests(BaseAPITestCase):
    def test_debug_uses_environment_and_body_template(self):
        response = self.client.post(
            f"/api/v1/apis/{self.login_api.id}/debug/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status_code"], 200)
        self.assertEqual(payload["json"]["code"], 0)
        self.assertGreater(payload["size"], 0)
        self.assertIn(str(self.stub_port), payload["url"])
        self.assertEqual(payload["request"]["method"], "POST")
        self.assertEqual(
            payload["request"]["body"]["username"], "tester"
        )

    def test_debug_override_body_returns_business_error(self):
        response = self.client.post(
            f"/api/v1/apis/{self.login_api.id}/debug/",
            {
                "environment": self.environment.id,
                "body": {"username": "tester", "password": "bad-password"},
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["status_code"], 401)
        self.assertEqual(payload["json"]["message"], "用户名或密码错误")

    def test_debug_renders_query_params(self):
        response = self.client.post(
            f"/api/v1/apis/{self.orders_api.id}/debug/",
            {"environment": self.environment.id, "params": {"keyword": "{{username}}"}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["json"]["data"]["query"]["keyword"], "tester")

    def test_debug_requires_environment_or_base_url(self):
        response = self.client.post(
            f"/api/v1/apis/{self.orders_api.id}/debug/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("环境", response.json()["message"])

    def test_debug_rejects_foreign_environment(self):
        response = self.client.post(
            f"/api/v1/apis/{self.orders_api.id}/debug/",
            {"environment": 999999},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("环境不存在", response.json()["message"])

    def test_debug_undefined_variable(self):
        response = self.client.post(
            f"/api/v1/apis/{self.login_api.id}/debug/",
            {"environment": self.environment.id, "body": {"username": "{{missing}}"}},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("变量未定义", response.json()["message"])

    def test_debug_connection_error_is_reported(self):
        response = self.client.post(
            f"/api/v1/apis/{self.orders_api.id}/debug/",
            {"base_url": "http://127.0.0.1:1"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["error"])
        self.assertIn("request", payload)

    def test_viewer_can_debug_but_not_write(self):
        response = self.viewer_client.post(
            f"/api/v1/apis/{self.orders_api.id}/debug/",
            {"environment": self.environment.id},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        response = self.viewer_client.patch(
            f"/api/v1/apis/{self.orders_api.id}/", {"name": "改名"}, format="json"
        )
        self.assertEqual(response.status_code, 403)

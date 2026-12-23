"""环境与变量接口测试（含密钥脱敏、复制与连通性探测）。"""
from apps.environments.models import Environment, EnvironmentVariable

from tests.base import BaseAPITestCase, STUB_PASSWORD


class EnvironmentTests(BaseAPITestCase):
    def test_list_and_retrieve(self):
        response = self.client.get("/api/v1/environments/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        response = self.client.get(f"/api/v1/environments/{self.environment.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["variable_count"], 2)

    def test_create_update_delete(self):
        response = self.client.post(
            "/api/v1/environments/",
            {
                "project": self.project.id,
                "name": "uat",
                "label": "预发环境",
                "base_url": self.stub_base_url,
                "timeout": 15,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        environment_id = response.json()["id"]

        response = self.client.patch(
            f"/api/v1/environments/{environment_id}/",
            {"label": "预发环境-2", "timeout": 20},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["timeout"], 20)

        response = self.client.delete(f"/api/v1/environments/{environment_id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Environment.objects.filter(id=environment_id).exists())

    def test_environment_name_unique_in_project(self):
        response = self.client.post(
            "/api/v1/environments/",
            {"project": self.project.id, "name": "test", "base_url": self.stub_base_url},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_duplicate_environment_copies_variables(self):
        response = self.client.post(
            f"/api/v1/environments/{self.environment.id}/duplicate/",
            {"name": "pre"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["name"], "pre")
        self.assertEqual(data["variable_count"], 2)
        clone = Environment.objects.get(id=data["id"])
        secret = clone.variables.get(key="password")
        self.assertTrue(secret.is_secret)
        self.assertEqual(secret.get_plain_value(), STUB_PASSWORD)

    def test_duplicate_environment_rejects_existing_name(self):
        response = self.client.post(
            f"/api/v1/environments/{self.environment.id}/duplicate/",
            {"name": "test"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_test_connection_success_and_failure(self):
        response = self.client.post(
            f"/api/v1/environments/{self.environment.id}/test-connection/"
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status_code"], 200)
        self.assertGreaterEqual(payload["elapsed_ms"], 0)

        broken = Environment.objects.create(
            project=self.project, name="broken", base_url="http://127.0.0.1:1"
        )
        response = self.client.post(
            f"/api/v1/environments/{broken.id}/test-connection/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["ok"])
        self.assertTrue(response.json()["error"])


class EnvironmentVariableTests(BaseAPITestCase):
    def test_secret_variable_is_masked_and_revealable(self):
        response = self.client.get(
            f"/api/v1/environments/{self.environment.id}/variables/"
        )
        self.assertEqual(response.status_code, 200)
        variables = {item["key"]: item for item in response.json()}
        self.assertEqual(variables["password"]["display_value"], "••••••••")
        self.assertEqual(variables["username"]["display_value"], "tester")
        self.assertNotIn("value", variables["password"])

        response = self.client.post(
            f"/api/v1/environments/{self.environment.id}/variables/"
            f"{variables['password']['id']}/reveal/"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["value"], STUB_PASSWORD)

    def test_create_secret_variable_is_encrypted(self):
        response = self.client.post(
            f"/api/v1/environments/{self.environment.id}/variables/",
            {"key": "api_token", "value": "token-value", "is_secret": True},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        payload = response.json()
        self.assertEqual(payload["display_value"], "••••••••")
        variable = EnvironmentVariable.objects.get(id=payload["id"])
        self.assertEqual(variable.value, "")
        self.assertTrue(variable.value_encrypted)
        self.assertEqual(variable.get_plain_value(), "token-value")

    def test_update_variable_and_switch_secret_flag(self):
        variable = EnvironmentVariable.objects.get(
            environment=self.environment, key="username"
        )
        response = self.client.patch(
            f"/api/v1/environments/{self.environment.id}/variables/{variable.id}/",
            {"is_secret": True},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        variable.refresh_from_db()
        self.assertTrue(variable.is_secret)
        self.assertEqual(variable.get_plain_value(), "tester")
        self.assertEqual(variable.value, "")

    def test_delete_variable(self):
        variable = EnvironmentVariable.objects.get(
            environment=self.environment, key="username"
        )
        response = self.client.delete(
            f"/api/v1/environments/{self.environment.id}/variables/{variable.id}/"
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(EnvironmentVariable.objects.filter(id=variable.id).exists())

    def test_missing_variable_returns_404(self):
        response = self.client.get(
            f"/api/v1/environments/{self.environment.id}/variables/999999/"
        )
        self.assertEqual(response.status_code, 404)

    def test_viewer_cannot_write_or_reveal(self):
        create = self.viewer_client.post(
            f"/api/v1/environments/{self.environment.id}/variables/",
            {"key": "blocked", "value": "x"},
            format="json",
        )
        self.assertEqual(create.status_code, 403)

        variable = EnvironmentVariable.objects.get(
            environment=self.environment, key="password"
        )
        reveal = self.viewer_client.post(
            f"/api/v1/environments/{self.environment.id}/variables/{variable.id}/reveal/"
        )
        self.assertEqual(reveal.status_code, 403)

        readable = self.viewer_client.get(
            f"/api/v1/environments/{self.environment.id}/variables/"
        )
        self.assertEqual(readable.status_code, 200)

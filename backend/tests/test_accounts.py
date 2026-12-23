"""账号、角色与权限相关接口测试。"""
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.accounts.models import Role
from tests.base import ADMIN_PASSWORD, BaseAPITestCase


class AuthTests(BaseAPITestCase):
    def test_login_returns_tokens_and_profile(self):
        response = APIClient().post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": ADMIN_PASSWORD},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertIn("access", data)
        self.assertIn("refresh", data)
        self.assertEqual(data["user"]["username"], "admin")
        self.assertTrue(data["user"]["is_platform_admin"])
        self.assertIn("*", data["user"]["permissions"])

    def test_login_with_wrong_password(self):
        response = APIClient().post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": "wrong-password"},
            format="json",
        )
        self.assertEqual(response.status_code, 401)

    def test_me_returns_capabilities(self):
        response = self.client.get("/api/v1/auth/me/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["username"], "admin")
        self.assertTrue(data["is_platform_admin"])
        self.assertIsNotNone(data["last_active_at"])

    def test_me_patch_only_updates_profile_fields(self):
        response = self.viewer_client.patch(
            "/api/v1/auth/me/",
            {
                "name": "只读改名",
                "phone": "13800000000",
                "is_superuser": True,
                "is_staff": True,
                "role": self.admin_role.id,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.viewer.refresh_from_db()
        self.assertEqual(self.viewer.name, "只读改名")
        self.assertEqual(self.viewer.phone, "13800000000")
        self.assertFalse(self.viewer.is_superuser)
        self.assertFalse(self.viewer.is_staff)
        self.assertEqual(self.viewer.role_id, self.viewer_role.id)

    def test_change_password_requires_correct_old_password(self):
        response = self.client.post(
            "/api/v1/auth/change-password/",
            {"old_password": "not-the-password", "new_password": "NewPass@2024"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "原密码不正确")

    def test_change_password_rejects_mismatched_confirm(self):
        response = self.client.post(
            "/api/v1/auth/change-password/",
            {
                "old_password": ADMIN_PASSWORD,
                "new_password": "NewPass@2024",
                "confirm_password": "NewPass@2025",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["message"], "两次输入的新密码不一致")

    def test_change_password_rejects_weak_password(self):
        response = self.client.post(
            "/api/v1/auth/change-password/",
            {"old_password": ADMIN_PASSWORD, "new_password": "123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_change_password_success_and_relogin(self):
        response = self.client.post(
            "/api/v1/auth/change-password/",
            {
                "old_password": ADMIN_PASSWORD,
                "new_password": "BrandNew@2024",
                "confirm_password": "BrandNew@2024",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        old_login = APIClient().post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": ADMIN_PASSWORD},
            format="json",
        )
        self.assertEqual(old_login.status_code, 401)
        new_login = APIClient().post(
            "/api/v1/auth/login/",
            {"username": "admin", "password": "BrandNew@2024"},
            format="json",
        )
        self.assertEqual(new_login.status_code, 200)


class UserManagementTests(BaseAPITestCase):
    def test_create_user_with_role(self):
        response = self.client.post(
            "/api/v1/auth/users/",
            {
                "username": "newmember",
                "name": "新成员",
                "email": "newmember@example.com",
                "password": "Member@123456",
                "role": self.viewer_role.id,
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["role_code"], "viewer")
        user = get_user_model().objects.get(username="newmember")
        self.assertTrue(user.check_password("Member@123456"))

    def test_create_user_with_weak_password_rejected(self):
        response = self.client.post(
            "/api/v1/auth/users/",
            {"username": "weakuser", "password": "123456", "role": self.viewer_role.id},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_update_user_and_reset_password(self):
        user = self.create_user("member1")
        response = self.client.patch(
            f"/api/v1/auth/users/{user.id}/",
            {"name": "改名成员", "is_active": False},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        user.refresh_from_db()
        self.assertEqual(user.name, "改名成员")
        self.assertFalse(user.is_active)

        response = self.client.post(
            f"/api/v1/auth/users/{user.id}/reset-password/",
            {"password": "Reset@2024"},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password("Reset@2024"))

    def test_reset_password_requires_password(self):
        user = self.create_user("member2")
        response = self.client.post(
            f"/api/v1/auth/users/{user.id}/reset-password/", {}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_deactivate_or_delete_self(self):
        deactivate = self.client.patch(
            f"/api/v1/auth/users/{self.admin.id}/", {"is_active": False}, format="json"
        )
        self.assertEqual(deactivate.status_code, 400)
        delete = self.client.delete(f"/api/v1/auth/users/{self.admin.id}/")
        self.assertEqual(delete.status_code, 400)

    def test_delete_user(self):
        user = self.create_user("member3")
        response = self.client.delete(f"/api/v1/auth/users/{user.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(get_user_model().objects.filter(id=user.id).exists())

    def test_user_list_supports_search_and_pagination(self):
        for index in range(3):
            self.create_user(f"pageuser{index}")
        response = self.client.get("/api/v1/auth/users/?page=1&page_size=2")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 5)
        self.assertEqual(len(payload["results"]), 2)
        self.assertEqual(payload["total_pages"], 3)

        response = self.client.get("/api/v1/auth/users/?search=pageuser1")
        self.assertEqual(response.json()["count"], 1)

    def test_viewer_cannot_manage_users(self):
        response = self.viewer_client.post(
            "/api/v1/auth/users/",
            {"username": "blocked", "password": "Blocked@123456"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        response = self.viewer_client.get("/api/v1/auth/users/")
        self.assertEqual(response.status_code, 200)


class RoleTests(BaseAPITestCase):
    def test_capability_matrix(self):
        response = self.client.get("/api/v1/auth/roles/capabilities/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["groups"])
        self.assertEqual(data["wildcard"], "*")
        codes = {
            item["code"] for group in data["groups"] for item in group["items"]
        }
        self.assertIn("case:write", codes)

    def test_create_role_with_valid_permissions(self):
        response = self.client.post(
            "/api/v1/auth/roles/",
            {
                "code": "test_dev",
                "name": "测试开发",
                "permissions": ["case:read", "case:write", "run:read"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["code"], "test_dev")

    def test_create_role_with_unknown_permission_rejected(self):
        response = self.client.post(
            "/api/v1/auth/roles/",
            {"code": "bad_role", "name": "非法角色", "permissions": ["case:hack"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("未知权限码", response.json()["message"])

    def test_admin_role_permissions_immutable(self):
        response = self.client.patch(
            f"/api/v1/auth/roles/{self.admin_role.id}/",
            {"permissions": ["case:read"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_role_accepts_resource_wildcards(self):
        response = self.client.post(
            "/api/v1/auth/roles/",
            {
                "code": "wildcard_role",
                "name": "通配角色",
                "permissions": ["project:*", "case:*", "report:read"],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIn("project:*", response.json()["permissions"])
        self.assertIn("case:*", response.json()["permissions"])

    def test_unknown_wildcard_namespace_rejected(self):
        response = self.client.post(
            "/api/v1/auth/roles/",
            {"code": "bad_wildcard", "name": "非法通配", "permissions": ["unknown:*"]},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("未知权限码", response.json()["message"])

    def test_builtin_role_permissions_can_be_saved(self):
        """内置角色的通配能力码重新保存时不应被判为非法。"""
        role = Role.objects.create(
            code="test_dev_local",
            name="测试开发（本地）",
            permissions=["project:*", "case:*", "report:read", "secret:reveal"],
        )
        response = self.client.patch(
            f"/api/v1/auth/roles/{role.id}/",
            {"permissions": role.permissions},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(set(response.json()["permissions"]), set(role.permissions))
        self.admin_role.refresh_from_db()
        self.assertEqual(self.admin_role.permissions, ["*"])

    def test_system_role_cannot_be_deleted(self):
        response = self.client.delete(f"/api/v1/auth/roles/{self.viewer_role.id}/")
        self.assertEqual(response.status_code, 400)

    def test_role_in_use_cannot_be_deleted(self):
        role = self.client.post(
            "/api/v1/auth/roles/",
            {"code": "in_use", "name": "占用角色", "permissions": ["case:read"]},
            format="json",
        ).json()
        self.create_user("roleuser", role=role["id"])
        response = self.client.delete(f"/api/v1/auth/roles/{role['id']}/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("成员", response.json()["message"])

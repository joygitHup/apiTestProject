"""项目与项目成员接口测试。"""
from apps.projects.models import Project, ProjectMember

from tests.base import BaseAPITestCase


class ProjectTests(BaseAPITestCase):
    def test_list_is_scoped_by_membership(self):
        admin_payload = self.client.get("/api/v1/projects/").json()
        self.assertEqual(admin_payload["count"], 2)

        viewer_payload = self.viewer_client.get("/api/v1/projects/").json()
        self.assertEqual(viewer_payload["count"], 1)
        self.assertEqual(viewer_payload["results"][0]["code"], "demo")

    def test_retrieve_returns_counts(self):
        response = self.client.get(f"/api/v1/projects/{self.project.id}/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["api_count"], 2)
        self.assertEqual(data["case_count"], 1)
        self.assertEqual(data["environment_count"], 1)
        self.assertEqual(data["member_count"], 2)
        self.assertEqual(data["owner"], self.admin.id)

    def test_create_project_adds_owner_member(self):
        response = self.client.post(
            "/api/v1/projects/",
            {"name": "支付中心", "code": "pay-center", "description": "支付相关"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        project = Project.objects.get(code="pay-center")
        self.assertEqual(project.owner_id, self.admin.id)
        self.assertTrue(
            ProjectMember.objects.filter(
                project=project, user=self.admin, role=ProjectMember.Role.OWNER
            ).exists()
        )

    def test_code_must_be_unique(self):
        response = self.client.post(
            "/api/v1/projects/", {"name": "重复编码", "code": "demo"}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_update_and_delete_project(self):
        project = Project.objects.create(name="临时项目", code="temp", owner=self.admin)
        response = self.client.patch(
            f"/api/v1/projects/{project.id}/",
            {"name": "临时项目-改名", "status": Project.Status.ARCHIVED},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        project.refresh_from_db()
        self.assertEqual(project.name, "临时项目-改名")
        self.assertEqual(project.status, Project.Status.ARCHIVED)

        response = self.client.delete(f"/api/v1/projects/{project.id}/")
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Project.objects.filter(id=project.id).exists())

    def test_viewer_cannot_create_project(self):
        response = self.viewer_client.post(
            "/api/v1/projects/", {"name": "越权项目", "code": "forbidden"}, format="json"
        )
        self.assertEqual(response.status_code, 403)


class ProjectMemberTests(BaseAPITestCase):
    def test_members_are_paginated(self):
        response = self.client.get(
            f"/api/v1/projects/{self.project.id}/members/?page=1&page_size=1"
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["count"], 2)
        self.assertEqual(len(payload["results"]), 1)
        self.assertEqual(payload["total_pages"], 2)

    def test_members_support_search(self):
        response = self.client.get(
            f"/api/v1/projects/{self.project.id}/members/?search=viewer"
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["count"], 1)

    def test_add_and_update_member(self):
        user = self.create_user("projectuser")
        response = self.client.post(
            f"/api/v1/projects/{self.project.id}/members/",
            {"user": user.id, "role": ProjectMember.Role.MAINTAINER},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["role"], ProjectMember.Role.MAINTAINER)

        response = self.client.post(
            f"/api/v1/projects/{self.project.id}/members/",
            {"user": user.id, "role": ProjectMember.Role.MEMBER},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["role"], ProjectMember.Role.MEMBER)
        self.assertEqual(
            ProjectMember.objects.filter(project=self.project, user=user).count(), 1
        )

    def test_remove_member_and_owner_protection(self):
        user = self.create_user("removable")
        ProjectMember.objects.create(project=self.project, user=user)

        response = self.client.delete(
            f"/api/v1/projects/{self.project.id}/members/{user.id}/"
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            ProjectMember.objects.filter(project=self.project, user=user).exists()
        )

        response = self.client.delete(
            f"/api/v1/projects/{self.project.id}/members/{self.admin.id}/"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("负责人", response.json()["message"])

        response = self.client.delete(
            f"/api/v1/projects/{self.project.id}/members/999999/"
        )
        self.assertEqual(response.status_code, 400)

    def test_candidate_users_excludes_existing_members(self):
        new_user = self.create_user("candidate")
        response = self.client.get(
            f"/api/v1/projects/{self.project.id}/candidate-users/"
        )
        self.assertEqual(response.status_code, 200)
        ids = {item["id"] for item in response.json()}
        self.assertIn(new_user.id, ids)
        self.assertNotIn(self.admin.id, ids)
        self.assertNotIn(self.viewer.id, ids)

    def test_viewer_cannot_manage_members(self):
        response = self.viewer_client.post(
            f"/api/v1/projects/{self.project.id}/members/",
            {"user": self.viewer.id, "role": ProjectMember.Role.OWNER},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

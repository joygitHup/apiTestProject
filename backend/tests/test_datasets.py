"""数据集接口测试：预览、行级增改删、导入导出。"""
import json

from django.core.files.uploadedfile import SimpleUploadedFile

from apps.datasets.models import DataSet, DataSetRow

from tests.base import BaseAPITestCase


class DataSetCrdTests(BaseAPITestCase):
    def test_list_and_create(self):
        response = self.client.get("/api/v1/datasets/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 1)

        response = self.client.post(
            "/api/v1/datasets/",
            {"project": self.project.id, "name": "下单数据", "source": "json"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        data = response.json()
        self.assertEqual(data["version_label"], "v1")
        self.assertEqual(data["rows_count"], 0)

    def test_name_unique_in_project(self):
        response = self.client.post(
            "/api/v1/datasets/",
            {"project": self.project.id, "name": "登录数据"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_preview_returns_rows_with_ids(self):
        response = self.client.get(f"/api/v1/datasets/{self.dataset.id}/preview/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total"], 2)
        self.assertEqual(len(payload["rows"]), 2)
        first = payload["rows"][0]
        self.assertIn("id", first)
        self.assertEqual(first["row_index"], 0)
        self.assertEqual(first["data"]["username"], "tester")

    def test_viewer_cannot_write(self):
        response = self.viewer_client.post(
            "/api/v1/datasets/",
            {"project": self.project.id, "name": "越权数据"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.viewer_client.get(f"/api/v1/datasets/{self.dataset.id}/preview/").status_code,
            200,
        )


class DataSetRowTests(BaseAPITestCase):
    def test_list_rows(self):
        response = self.client.get(f"/api/v1/datasets/{self.dataset.id}/rows/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)

    def test_append_row_syncs_meta(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/rows/",
            {"data": {"username": "tester3", "password": "Pass@789", "role": "admin"}},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        row = response.json()
        self.assertEqual(row["row_index"], 2)

        self.dataset.refresh_from_db()
        self.assertEqual(self.dataset.rows_count, 3)
        self.assertEqual(self.dataset.columns_count, 3)
        self.assertIn("role", self.dataset.columns)
        self.assertEqual(self.dataset.version, 2)

    def test_append_row_accepts_plain_fields(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/rows/",
            {"username": "tester4"},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()["data"], {"username": "tester4"})

    def test_append_row_rejects_non_object(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/rows/",
            [1, 2, 3],
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_update_row_merges_fields(self):
        row = DataSetRow.objects.get(dataset=self.dataset, row_index=0)
        response = self.client.patch(
            f"/api/v1/datasets/{self.dataset.id}/rows/{row.id}/",
            {"data": {"password": "Pass@000"}},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        row.refresh_from_db()
        self.assertEqual(row.data["password"], "Pass@000")
        self.assertEqual(row.data["username"], "tester")

    def test_update_missing_row_returns_404(self):
        response = self.client.patch(
            f"/api/v1/datasets/{self.dataset.id}/rows/999999/",
            {"data": {"username": "x"}},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_delete_row_reindexes(self):
        row = DataSetRow.objects.get(dataset=self.dataset, row_index=0)
        response = self.client.delete(
            f"/api/v1/datasets/{self.dataset.id}/rows/{row.id}/"
        )
        self.assertEqual(response.status_code, 204)
        remaining = DataSetRow.objects.get(dataset=self.dataset)
        self.assertEqual(remaining.row_index, 0)
        self.assertEqual(remaining.data["username"], "tester2")
        self.dataset.refresh_from_db()
        self.assertEqual(self.dataset.rows_count, 1)

    def test_viewer_cannot_change_rows(self):
        response = self.viewer_client.post(
            f"/api/v1/datasets/{self.dataset.id}/rows/",
            {"data": {"username": "blocked"}},
            format="json",
        )
        self.assertEqual(response.status_code, 403)


class DataSetImportExportTests(BaseAPITestCase):
    def test_export_csv_and_json(self):
        response = self.client.get(f"/api/v1/datasets/{self.dataset.id}/export/?fmt=csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        content = response.content.decode("utf-8-sig")
        self.assertIn("username,password", content)
        self.assertIn("tester", content)

        response = self.client.get(
            f"/api/v1/datasets/{self.dataset.id}/export/?fmt=json"
        )
        self.assertEqual(response.status_code, 200)
        rows = json.loads(response.content.decode("utf-8"))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["username"], "tester")

    def test_import_rows_overwrites_dataset(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"rows": [{"sku": "A-1"}, {"sku": "A-2", "qty": 3}]},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["rows_count"], 2)
        self.assertEqual(payload["columns"], ["sku", "qty"])
        self.assertEqual(payload["version"], 2)
        self.assertEqual(
            DataSetRow.objects.filter(dataset=self.dataset).count(), 2
        )

    def test_import_csv_file(self):
        upload = SimpleUploadedFile(
            "data.csv",
            "username,password\nalpha,Pass@1\nbeta,Pass@2\n".encode("utf-8-sig"),
            content_type="text/csv",
        )
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["rows_count"], 2)
        rows = DataSetRow.objects.filter(dataset=self.dataset).order_by("row_index")
        self.assertEqual(rows[0].data["username"], "alpha")

    def test_import_requires_rows(self):
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"foo": "bar"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_import_unsupported_file(self):
        upload = SimpleUploadedFile("data.txt", b"username", content_type="text/plain")
        response = self.client.post(
            f"/api/v1/datasets/{self.dataset.id}/import/",
            {"file": upload},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)

    def test_dataset_used_by_case_counts_bound_cases(self):
        dataset = DataSet.objects.create(project=self.project, name="被引用数据")
        response = self.client.get(f"/api/v1/datasets/{dataset.id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["bound_cases"], 0)

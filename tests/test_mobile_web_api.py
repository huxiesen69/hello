from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient

from mobile_web.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class MobileWebApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="derm-web-"))
        shutil.copy(PROJECT_ROOT / "seed_data.json", self.temp_dir / "seed_data.json")
        shutil.copy(PROJECT_ROOT / "review_data.json", self.temp_dir / "review_data.json")
        app = create_app(resource_dir=PROJECT_ROOT, data_dir=self.temp_dir)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_index_page_loads(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("皮肤科复习提醒器", response.text)

    def test_bootstrap_returns_categories(self) -> None:
        response = self.client.get("/api/bootstrap")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertGreaterEqual(len(payload["categories"]), 4)
        self.assertIn("dashboard", payload)

    def test_review_master_restore_cycle(self) -> None:
        review_response = self.client.post("/api/items/hf-psoriasis/review")
        self.assertEqual(review_response.status_code, 200)

        master_response = self.client.post("/api/items/hf-psoriasis/master")
        self.assertEqual(master_response.status_code, 200)
        mastered_items = master_response.json()["snapshot"]["mastered"]["items"]
        self.assertTrue(any(item["id"] == "hf-psoriasis" for item in mastered_items))

        restore_response = self.client.post("/api/items/hf-psoriasis/restore")
        self.assertEqual(restore_response.status_code, 200)
        active_categories = restore_response.json()["snapshot"]["categories"]
        psoriasis = None
        for category in active_categories:
            for item in category["items"]:
                if item["id"] == "hf-psoriasis":
                    psoriasis = item
        self.assertIsNotNone(psoriasis)
        self.assertFalse(psoriasis["is_mastered"])

    def test_create_and_delete_item(self) -> None:
        create_response = self.client.post(
            "/api/items",
            json={
                "name": "移动端测试词条",
                "category": "高频疾病",
                "interval_days": 9,
                "notes": "用于 API 测试",
            },
        )
        self.assertEqual(create_response.status_code, 200)
        created_snapshot = create_response.json()["snapshot"]
        created_item = None
        for category in created_snapshot["categories"]:
            for item in category["items"]:
                if item["name"] == "移动端测试词条":
                    created_item = item
        self.assertIsNotNone(created_item)

        delete_response = self.client.delete(f'/api/items/{created_item["id"]}')
        self.assertEqual(delete_response.status_code, 200)

    def test_export_endpoint_returns_excel(self) -> None:
        response = self.client.get("/api/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            response.headers["content-type"],
        )

    def test_protected_api_requires_sync_token(self) -> None:
        protected_app = create_app(
            resource_dir=PROJECT_ROOT,
            data_dir=self.temp_dir,
            sync_token="demo-token",
        )
        protected_client = TestClient(protected_app)

        unauthorized = protected_client.get("/api/bootstrap")
        self.assertEqual(unauthorized.status_code, 401)

        authorized = protected_client.get(
            "/api/bootstrap",
            headers={"Authorization": "Bearer demo-token"},
        )
        self.assertEqual(authorized.status_code, 200)
        self.assertIn("dashboard", authorized.json())


if __name__ == "__main__":
    unittest.main()

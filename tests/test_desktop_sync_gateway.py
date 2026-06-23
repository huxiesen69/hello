from __future__ import annotations

from pathlib import Path
import shutil
import tempfile
import unittest

import httpx
from fastapi.testclient import TestClient

from desktop_sync import DesktopReviewGateway, SyncConfigurationError
from mobile_web.main import create_app


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class DesktopSyncGatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_root = Path(tempfile.mkdtemp(prefix="desktop-sync-"))
        self.resource_dir = self.temp_root / "resource"
        self.data_dir = self.temp_root / "data"
        self.config_dir = self.temp_root / "config"
        self.resource_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(PROJECT_ROOT / "seed_data.json", self.resource_dir / "seed_data.json")
        shutil.copy(PROJECT_ROOT / "review_data.json", self.resource_dir / "review_data.json")

        app = create_app(resource_dir=self.resource_dir, data_dir=self.data_dir)
        self.test_client = TestClient(app)
        transport = httpx.MockTransport(self._handle_request)
        http_client = httpx.Client(transport=transport, follow_redirects=True)
        self.gateway = DesktopReviewGateway(
            self.resource_dir,
            config_dir=self.config_dir,
            http_client=http_client,
            auto_discover_local=False,
        )
        self.gateway.set_sync_url("http://sync.test")

    def tearDown(self) -> None:
        self.gateway.close()
        self.test_client.close()
        shutil.rmtree(self.temp_root, ignore_errors=True)

    def _handle_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url.path
        query = request.url.query.decode() if isinstance(request.url.query, bytes) else str(request.url.query)
        if query:
            url = f"{url}?{query}"

        response = self.test_client.request(
            request.method,
            url,
            content=request.content,
            headers=dict(request.headers),
        )
        return httpx.Response(
            status_code=response.status_code,
            headers=response.headers,
            content=response.content,
            request=request,
        )

    def test_connects_to_remote_snapshot(self) -> None:
        self.assertTrue(self.gateway.is_remote_mode())
        self.assertGreaterEqual(len(self.gateway.available_categories()), 4)
        self.assertEqual(self.gateway.connection_status()["mode"], "remote")

    def test_create_and_delete_item_in_remote_mode(self) -> None:
        created = self.gateway.create_item(
            name="桌面同步测试条目",
            category="高频疾病",
            interval_days=9,
            notes="用于桌面同步测试",
        )
        self.assertEqual(created["name"], "桌面同步测试条目")
        created_item = None
        for item in self.gateway.list_items(category="高频疾病"):
            if item["name"] == "桌面同步测试条目":
                created_item = item
        self.assertIsNotNone(created_item)

        self.gateway.delete_item(created_item["id"])
        remaining_names = [item["name"] for item in self.gateway.list_items(category="高频疾病")]
        self.assertNotIn("桌面同步测试条目", remaining_names)

    def test_review_master_restore_cycle_works_remotely(self) -> None:
        reviewed = self.gateway.mark_reviewed("hf-psoriasis")
        self.assertIsNotNone(reviewed["next_due_at"])

        mastered = self.gateway.mark_mastered("hf-psoriasis")
        self.assertTrue(mastered["is_mastered"])

        restored = self.gateway.restore_to_review("hf-psoriasis")
        self.assertFalse(restored["is_mastered"])
        self.assertIsNotNone(restored["next_due_at"])

    def test_remote_export_downloads_excel(self) -> None:
        export_path = self.temp_root / "desktop-sync-export.xlsx"
        saved_path = self.gateway.export_review_report(export_path)
        self.assertTrue(saved_path.exists())
        self.assertGreater(saved_path.stat().st_size, 0)

    def test_rejects_invalid_sync_url(self) -> None:
        with self.assertRaises(SyncConfigurationError):
            self.gateway.set_sync_url("not a url")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

from datetime import date
from pathlib import Path
import shutil
import tempfile
import unittest

from openpyxl import load_workbook

from review_store import ReviewStore, parse_iso_date, status_for_item


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ReviewStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = Path(tempfile.mkdtemp(prefix="derm-review-"))
        shutil.copy(PROJECT_ROOT / "seed_data.json", self.temp_dir / "seed_data.json")
        self.store = ReviewStore(self.temp_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_seed_is_initialized(self) -> None:
        self.assertTrue((self.temp_dir / "review_data.json").exists())
        self.assertGreaterEqual(len(self.store.data["items"]), 30)

    def test_mark_reviewed_moves_due_date_forward(self) -> None:
        item = self.store.get_item("hf-psoriasis")
        self.assertIsNotNone(item)

        updated = self.store.mark_reviewed("hf-psoriasis", reviewed_on=date(2026, 6, 22))
        self.assertEqual(updated["last_reviewed_at"], "2026-06-22")
        self.assertEqual(updated["next_due_at"], "2026-06-29")

    def test_create_item_without_history_is_due_today(self) -> None:
        created = self.store.create_item(
            name="测试条目",
            category="高频疾病",
            interval_days=7,
            notes="",
        )
        self.assertEqual(parse_iso_date(created["next_due_at"]), date.today())

    def test_dashboard_counts_overdue_items(self) -> None:
        summary = self.store.dashboard(today=date(2026, 6, 22))
        self.assertGreater(summary["overdue"], 0)
        self.assertGreater(summary["due_now"], 0)

    def test_status_helper_marks_due_today(self) -> None:
        status = status_for_item({"next_due_at": "2026-06-22"}, today=date(2026, 6, 22))
        self.assertEqual(status["code"], "due_today")

    def test_mark_mastered_moves_item_out_of_active_queue(self) -> None:
        updated = self.store.mark_mastered("hf-psoriasis", mastered_on=date(2026, 6, 22))
        self.assertTrue(updated["is_mastered"])
        self.assertEqual(updated["mastered_at"], "2026-06-22")
        self.assertIsNone(updated["next_due_at"])

        active_ids = {item["id"] for item in self.store.list_items()}
        mastered_ids = {item["id"] for item in self.store.list_items(mastered_only=True)}
        self.assertNotIn("hf-psoriasis", active_ids)
        self.assertIn("hf-psoriasis", mastered_ids)

    def test_restore_to_review_restarts_cycle(self) -> None:
        self.store.mark_mastered("hf-psoriasis", mastered_on=date(2026, 6, 22))
        restored = self.store.restore_to_review("hf-psoriasis", restarted_on=date(2026, 6, 25))
        self.assertFalse(restored["is_mastered"])
        self.assertEqual(restored["last_reviewed_at"], "2026-06-25")
        self.assertEqual(restored["next_due_at"], "2026-07-02")

    def test_export_review_report_creates_excel_workbook(self) -> None:
        export_path = self.temp_dir / "report.xlsx"
        saved_path = self.store.export_review_report(export_path, today=date(2026, 6, 22))
        self.assertTrue(saved_path.exists())

        workbook = load_workbook(saved_path)
        self.assertEqual(
            workbook.sheetnames,
            ["导出总览", "分类进度", "全部词条", "复习历史"],
        )


if __name__ == "__main__":
    unittest.main()

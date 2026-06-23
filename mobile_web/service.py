from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import tempfile
from threading import RLock

from review_store import DEFAULT_CATEGORY_INTERVALS, ReviewStore


CATEGORY_DESCRIPTIONS = {
    "高频疾病": "建议每 7 天复习一次",
    "中频疾病": "建议每 14 天复习一次",
    "低频疾病": "建议每 30 天复习一次",
    "其它知识点": "当前默认每 30 天复习一次",
}


@dataclass
class ReviewWebService:
    resource_dir: Path
    data_dir: Path

    def __post_init__(self) -> None:
        self.resource_dir = Path(self.resource_dir)
        self.data_dir = Path(self.data_dir)
        self._lock = RLock()

    def _fresh_store(self) -> ReviewStore:
        return ReviewStore(self.resource_dir, self.data_dir)

    def _serialize_item(self, item: dict) -> dict:
        history = list(item.get("history", []))
        history.sort(key=lambda event: event.get("date") or "", reverse=True)
        return {
            "id": item["id"],
            "name": item["name"],
            "category": item["category"],
            "interval_days": item["interval_days"],
            "notes": item.get("notes", ""),
            "last_reviewed_at": item.get("last_reviewed_at"),
            "next_due_at": item.get("next_due_at"),
            "is_mastered": bool(item.get("is_mastered")),
            "mastered_at": item.get("mastered_at"),
            "status": item.get("status", {}),
            "history_count": len(history),
            "history_preview": history[:5],
        }

    def snapshot(self, access_info: dict | None = None) -> dict:
        with self._lock:
            store = self._fresh_store()
            dashboard = store.dashboard()
            stats_by_category = {
                stat["category"]: stat for stat in dashboard["category_stats"]
            }

            categories = []
            for category in store.available_categories():
                items = [
                    self._serialize_item(item)
                    for item in store.list_items(category=category)
                ]
                category_stat = stats_by_category.get(
                    category,
                    {
                        "category": category,
                        "total": len(items),
                        "due_now": 0,
                        "overdue": 0,
                        "progress_percent": 0,
                        "mastered": 0,
                    },
                )
                categories.append(
                    {
                        "name": category,
                        "description": CATEGORY_DESCRIPTIONS.get(
                            category,
                            f'默认频率 {DEFAULT_CATEGORY_INTERVALS.get(category, 30)} 天',
                        ),
                        "stats": {
                            "total": category_stat["total"],
                            "due_now": category_stat["due_now"],
                            "overdue": category_stat["overdue"],
                            "progress_percent": category_stat["progress_percent"],
                            "mastered": category_stat.get("mastered", 0),
                        },
                        "items": items,
                    }
                )

            mastered_items = [
                self._serialize_item(item)
                for item in store.list_items(mastered_only=True)
            ]
            mastered_categories = len({item["category"] for item in mastered_items})
            mastered_recent = dashboard["mastered_last_7_days"]

            return {
                "generated_at": date.today().isoformat(),
                "data_path": str(store.data_path),
                "dashboard": dashboard,
                "categories": categories,
                "mastered": {
                    "stats": {
                        "total": len(mastered_items),
                        "last_7_days": mastered_recent,
                        "categories": mastered_categories,
                    },
                    "items": mastered_items,
                },
                "recent_history": dashboard["recent_history"],
                "access": access_info or {},
            }

    def create_item(
        self,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str = "",
    ) -> str:
        with self._lock:
            store = self._fresh_store()
            created = store.create_item(
                name=name,
                category=category,
                interval_days=interval_days,
                notes=notes,
            )
            return f'已新增词条：{created["name"]}'

    def update_item(
        self,
        item_id: str,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str = "",
    ) -> str:
        with self._lock:
            store = self._fresh_store()
            updated = store.update_item(
                item_id,
                name=name,
                category=category,
                interval_days=interval_days,
                notes=notes,
            )
            return f'已更新词条：{updated["name"]}'

    def delete_item(self, item_id: str) -> str:
        with self._lock:
            store = self._fresh_store()
            item = store.get_item(item_id)
            item_name = item["name"] if item else "该词条"
            store.delete_item(item_id)
            return f"已删除词条：{item_name}"

    def mark_reviewed(self, item_id: str) -> str:
        with self._lock:
            store = self._fresh_store()
            updated = store.mark_reviewed(item_id, reviewed_on=date.today(), note="手机网页：已复习")
            return f'{updated["name"]} 已复习，下次提醒：{updated["next_due_at"]}'

    def mark_mastered(self, item_id: str) -> str:
        with self._lock:
            store = self._fresh_store()
            updated = store.mark_mastered(item_id, mastered_on=date.today(), note="手机网页：已熟练")
            return f'{updated["name"]} 已移入“已熟练”栏目'

    def restore_item(self, item_id: str) -> str:
        with self._lock:
            store = self._fresh_store()
            updated = store.restore_to_review(
                item_id,
                restarted_on=date.today(),
                note="手机网页：恢复复习",
            )
            return f'{updated["name"]} 已恢复复习，下次提醒：{updated["next_due_at"]}'

    def export_report(self) -> Path:
        with self._lock:
            store = self._fresh_store()
            temp_dir = Path(tempfile.mkdtemp(prefix="skin-review-export-"))
            export_path = temp_dir / f"皮肤科复习记录_{date.today().isoformat()}.xlsx"
            store.export_review_report(export_path)
            return export_path

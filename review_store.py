from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

import pandas as pd
from openpyxl.utils import get_column_letter


DATE_FORMAT = "%Y-%m-%d"
APP_DATA_FOLDER_NAME = "SkinReviewReminder"
DEFAULT_CATEGORY_INTERVALS = {
    "高频疾病": 7,
    "中频疾病": 14,
    "低频疾病": 30,
    "其它知识点": 30,
}
DEFAULT_CATEGORY_ORDER = list(DEFAULT_CATEGORY_INTERVALS)
STATUS_ORDER = {
    "overdue": 0,
    "due_today": 1,
    "upcoming": 2,
    "current": 3,
    "unplanned": 4,
    "mastered": 5,
}
EVENT_TYPE_LABELS = {
    "record": "记录",
    "reviewed": "已复习",
    "mastered": "已熟练",
    "restored": "恢复复习",
}


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value, DATE_FORMAT).date()


def format_iso_date(value: date | None) -> str | None:
    if value is None:
        return None
    return value.strftime(DATE_FORMAT)


def status_for_item(item: dict, today: date | None = None) -> dict:
    today = today or date.today()

    if item.get("is_mastered"):
        return {
            "code": "mastered",
            "label": "已熟练",
            "days_until_due": None,
            "sort_rank": STATUS_ORDER["mastered"],
        }

    next_due = parse_iso_date(item.get("next_due_at"))
    if next_due is None:
        return {
            "code": "unplanned",
            "label": "未安排",
            "days_until_due": None,
            "sort_rank": STATUS_ORDER["unplanned"],
        }

    days_until_due = (next_due - today).days
    if days_until_due < 0:
        label = f"逾期 {abs(days_until_due)} 天"
        code = "overdue"
    elif days_until_due == 0:
        label = "今天到期"
        code = "due_today"
    elif days_until_due <= 7:
        label = f"{days_until_due} 天内到期"
        code = "upcoming"
    else:
        label = f"{days_until_due} 天后到期"
        code = "current"

    return {
        "code": code,
        "label": label,
        "days_until_due": days_until_due,
        "sort_rank": STATUS_ORDER[code],
    }


@dataclass
class ReviewStore:
    resource_dir: Path
    data_dir: Path | None = None

    def __post_init__(self) -> None:
        self.resource_dir = Path(self.resource_dir)
        if self.data_dir is None:
            self.data_dir = self._resolve_default_data_dir()
        else:
            self.data_dir = Path(self.data_dir)

        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.seed_path = self.resource_dir / "seed_data.json"
        self.initial_review_data_path = self.resource_dir / "review_data.json"
        self.data_path = self.data_dir / "review_data.json"
        self._ensure_data_file()
        self.data = self._load_file(self.data_path)
        self._normalize_and_save()

    def _resolve_default_data_dir(self) -> Path:
        if getattr(sys, "frozen", False):
            local_app_data = os.environ.get("LOCALAPPDATA")
            if local_app_data:
                return Path(local_app_data) / APP_DATA_FOLDER_NAME
            return Path.home() / "AppData" / "Local" / APP_DATA_FOLDER_NAME
        return self.resource_dir

    def _ensure_data_file(self) -> None:
        if self.data_path.exists():
            return

        source_path = self.initial_review_data_path if self.initial_review_data_path.exists() else self.seed_path
        if source_path.exists():
            shutil.copy2(source_path, self.data_path)
            payload = self._load_file(self.data_path)
            payload.setdefault("meta", {})
            payload["meta"]["initialized_at"] = datetime.now().isoformat(timespec="seconds")
            payload["meta"]["initialized_from"] = source_path.name
            self._save_file(self.data_path, payload)
            return

        raise FileNotFoundError("未找到初始数据文件。")

    def _normalize_and_save(self) -> None:
        self.data.setdefault("meta", {})
        self.data.setdefault("items", [])

        normalized_items = []
        for raw_item in self.data["items"]:
            normalized_items.append(self._normalize_item(raw_item))

        self.data["items"] = normalized_items
        self.data["meta"]["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save_file(self.data_path, self.data)

    def _normalize_item(self, item: dict) -> dict:
        normalized = dict(item)
        normalized.setdefault("id", uuid.uuid4().hex)
        normalized.setdefault("notes", "")
        normalized.setdefault("history", [])
        normalized.setdefault("category", "高频疾病")
        normalized.setdefault(
            "interval_days",
            DEFAULT_CATEGORY_INTERVALS.get(normalized["category"], 30),
        )
        normalized.setdefault("is_mastered", False)
        normalized.setdefault("mastered_at", None)

        normalized["interval_days"] = int(normalized["interval_days"])
        normalized["is_mastered"] = bool(normalized["is_mastered"])

        normalized_history = []
        for event in normalized["history"]:
            normalized_history.append(
                {
                    "date": event.get("date"),
                    "note": event.get("note", "复习记录"),
                    "event_type": event.get("event_type", "record"),
                }
            )
        normalized_history.sort(key=lambda event: event["date"] or "")
        normalized["history"] = normalized_history

        last_reviewed = parse_iso_date(normalized.get("last_reviewed_at"))
        if last_reviewed is None and normalized_history:
            review_dates = [
                parse_iso_date(event["date"])
                for event in normalized_history
                if parse_iso_date(event["date"]) is not None
                and event.get("event_type") in {"record", "reviewed", "restored"}
            ]
            if review_dates:
                last_reviewed = max(review_dates)
        normalized["last_reviewed_at"] = format_iso_date(last_reviewed)

        mastered_at = parse_iso_date(normalized.get("mastered_at"))
        if normalized["is_mastered"] and mastered_at is None:
            for event in reversed(normalized_history):
                if event.get("event_type") == "mastered" and parse_iso_date(event.get("date")) is not None:
                    mastered_at = parse_iso_date(event["date"])
                    break
        normalized["mastered_at"] = format_iso_date(mastered_at)

        if normalized["is_mastered"]:
            normalized["next_due_at"] = None
        else:
            next_due = parse_iso_date(normalized.get("next_due_at"))
            if last_reviewed is not None:
                next_due = last_reviewed + timedelta(days=normalized["interval_days"])
            elif next_due is None:
                next_due = date.today()
            normalized["next_due_at"] = format_iso_date(next_due)

        return normalized

    def _load_file(self, path: Path) -> dict:
        with path.open("r", encoding="utf-8") as file:
            return json.load(file)

    def _save_file(self, path: Path, payload: dict) -> None:
        with path.open("w", encoding="utf-8") as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)

    def save(self) -> None:
        self.data["meta"]["updated_at"] = datetime.now().isoformat(timespec="seconds")
        self._save_file(self.data_path, self.data)

    def available_categories(self) -> list[str]:
        seen = set()
        categories = []
        for category in DEFAULT_CATEGORY_ORDER:
            categories.append(category)
            seen.add(category)

        for item in self.data["items"]:
            category = item.get("category", "未分类")
            if category not in seen:
                categories.append(category)
                seen.add(category)

        return categories

    def get_item(self, item_id: str) -> dict | None:
        for item in self.data["items"]:
            if item["id"] == item_id:
                return item
        return None

    def list_items(
        self,
        search: str = "",
        category: str = "全部",
        status: str = "全部",
        today: date | None = None,
        include_mastered: bool = False,
        mastered_only: bool = False,
    ) -> list[dict]:
        today = today or date.today()
        keyword = search.strip().lower()
        items = []

        for item in self.data["items"]:
            mastered = bool(item.get("is_mastered"))
            if mastered_only and not mastered:
                continue
            if not mastered_only and not include_mastered and mastered:
                continue

            item_status = status_for_item(item, today=today)
            if keyword and keyword not in item["name"].lower():
                if keyword not in item.get("notes", "").lower():
                    continue
            if category != "全部" and item["category"] != category:
                continue
            if status != "全部" and item_status["code"] != status:
                continue

            items.append(
                {
                    **item,
                    "status": item_status,
                }
            )

        if mastered_only:
            items.sort(
                key=lambda item: (
                    parse_iso_date(item.get("mastered_at")) or date.min,
                    item["name"],
                ),
                reverse=True,
            )
        else:
            items.sort(
                key=lambda item: (
                    item["status"]["sort_rank"],
                    parse_iso_date(item.get("next_due_at")) or date.max,
                    item["name"],
                )
            )
        return items

    def dashboard(self, today: date | None = None) -> dict:
        today = today or date.today()
        active_items = self.list_items(today=today)
        mastered_items = self.list_items(today=today, mastered_only=True)

        total = len(active_items)
        overdue = [item for item in active_items if item["status"]["code"] == "overdue"]
        due_today = [item for item in active_items if item["status"]["code"] == "due_today"]
        upcoming = [item for item in active_items if item["status"]["code"] == "upcoming"]
        current = [item for item in active_items if item["status"]["code"] == "current"]
        due_now = overdue + due_today

        completed_last_7_days = 0
        mastered_last_7_days = 0
        start_date = today - timedelta(days=6)
        recent_history = []
        for item in self.data["items"]:
            for event in item.get("history", []):
                event_date = parse_iso_date(event.get("date"))
                if event_date is None:
                    continue
                recent_history.append(
                    {
                        "item_name": item["name"],
                        "category": item["category"],
                        "date": event["date"],
                        "note": event.get("note", ""),
                        "event_type": event.get("event_type", "record"),
                    }
                )
                if start_date <= event_date <= today:
                    completed_last_7_days += 1
                    if event.get("event_type") == "mastered":
                        mastered_last_7_days += 1

        recent_history.sort(
            key=lambda event: (event["date"], event["item_name"], event["event_type"]),
            reverse=True,
        )

        category_stats = []
        for category in self.available_categories():
            category_items = [item for item in active_items if item["category"] == category]
            if not category_items:
                continue
            category_due = [
                item for item in category_items if item["status"]["code"] in {"overdue", "due_today"}
            ]
            category_overdue = [
                item for item in category_items if item["status"]["code"] == "overdue"
            ]
            compliant = len(category_items) - len(category_due)
            progress = round((compliant / len(category_items)) * 100)
            mastered_count = len(
                [item for item in mastered_items if item["category"] == category]
            )
            category_stats.append(
                {
                    "category": category,
                    "total": len(category_items),
                    "due_now": len(category_due),
                    "overdue": len(category_overdue),
                    "compliant": compliant,
                    "progress_percent": progress,
                    "mastered": mastered_count,
                }
            )

        due_soon = [
            item for item in active_items if item["status"]["code"] in {"overdue", "due_today", "upcoming"}
        ][:8]

        return {
            "total_items": total,
            "due_now": len(due_now),
            "overdue": len(overdue),
            "upcoming": len(upcoming),
            "current": len(current),
            "completion_rate": round(((total - len(due_now)) / total) * 100) if total else 0,
            "completed_last_7_days": completed_last_7_days,
            "mastered_total": len(mastered_items),
            "mastered_last_7_days": mastered_last_7_days,
            "category_stats": category_stats,
            "due_soon": due_soon,
            "recent_history": recent_history[:20],
        }

    def mark_reviewed(self, item_id: str, reviewed_on: date | None = None, note: str = "") -> dict:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError("未找到对应条目。")

        reviewed_on = reviewed_on or date.today()
        was_mastered = bool(item.get("is_mastered"))
        item["is_mastered"] = False
        item["mastered_at"] = None
        item["last_reviewed_at"] = format_iso_date(reviewed_on)
        item["next_due_at"] = format_iso_date(reviewed_on + timedelta(days=int(item["interval_days"])))

        history_note = note.strip()
        if not history_note:
            history_note = "从已熟练恢复并完成复习" if was_mastered else "手动完成复习"
        item.setdefault("history", []).append(
            {
                "date": format_iso_date(reviewed_on),
                "note": history_note,
                "event_type": "reviewed",
            }
        )
        item["history"].sort(key=lambda event: event["date"] or "")
        normalized = self._normalize_item(item)
        item.update(normalized)
        self.save()
        return item

    def mark_mastered(self, item_id: str, mastered_on: date | None = None, note: str = "") -> dict:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError("未找到对应条目。")

        mastered_on = mastered_on or date.today()
        item["is_mastered"] = True
        item["mastered_at"] = format_iso_date(mastered_on)
        item["next_due_at"] = None

        history_note = note.strip() or "标记为已熟练"
        item.setdefault("history", []).append(
            {
                "date": format_iso_date(mastered_on),
                "note": history_note,
                "event_type": "mastered",
            }
        )
        item["history"].sort(key=lambda event: event["date"] or "")
        normalized = self._normalize_item(item)
        item.update(normalized)
        self.save()
        return item

    def restore_to_review(self, item_id: str, restarted_on: date | None = None, note: str = "") -> dict:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError("未找到对应条目。")

        restarted_on = restarted_on or date.today()
        item["is_mastered"] = False
        item["mastered_at"] = None
        item["last_reviewed_at"] = format_iso_date(restarted_on)
        item["next_due_at"] = format_iso_date(restarted_on + timedelta(days=int(item["interval_days"])))

        history_note = note.strip() or "从已熟练恢复到复习队列"
        item.setdefault("history", []).append(
            {
                "date": format_iso_date(restarted_on),
                "note": history_note,
                "event_type": "restored",
            }
        )
        item["history"].sort(key=lambda event: event["date"] or "")
        normalized = self._normalize_item(item)
        item.update(normalized)
        self.save()
        return item

    def update_item(
        self,
        item_id: str,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str,
    ) -> dict:
        item = self.get_item(item_id)
        if item is None:
            raise KeyError("未找到对应条目。")

        item["name"] = name.strip()
        item["category"] = category.strip()
        item["interval_days"] = int(interval_days)
        item["notes"] = notes.strip()

        normalized = self._normalize_item(item)
        item.update(normalized)
        self.save()
        return item

    def create_item(
        self,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str = "",
        last_reviewed_at: date | None = None,
    ) -> dict:
        new_item = {
            "id": uuid.uuid4().hex,
            "name": name.strip(),
            "category": category.strip(),
            "interval_days": int(interval_days),
            "notes": notes.strip(),
            "last_reviewed_at": format_iso_date(last_reviewed_at),
            "is_mastered": False,
            "mastered_at": None,
            "history": [],
        }
        if last_reviewed_at is not None:
            new_item["history"].append(
                {
                    "date": format_iso_date(last_reviewed_at),
                    "note": "创建条目时导入的最近复习日期",
                    "event_type": "record",
                }
            )
        normalized = self._normalize_item(new_item)
        self.data["items"].append(normalized)
        self.save()
        return normalized

    def delete_item(self, item_id: str) -> None:
        before = len(self.data["items"])
        self.data["items"] = [item for item in self.data["items"] if item["id"] != item_id]
        if len(self.data["items"]) == before:
            raise KeyError("未找到要删除的条目。")
        self.save()

    def export_review_report(self, export_path: Path, today: date | None = None) -> Path:
        today = today or date.today()
        export_path = Path(export_path)
        dashboard = self.dashboard(today=today)
        all_items = self.list_items(today=today, include_mastered=True)
        mastered_items = self.list_items(today=today, mastered_only=True)

        summary_rows = [
            {"指标": "导出日期", "数值": today.isoformat()},
            {"指标": "活跃词条总数", "数值": dashboard["total_items"]},
            {"指标": "当前待复习", "数值": dashboard["due_now"]},
            {"指标": "已逾期", "数值": dashboard["overdue"]},
            {"指标": "当前完成进度", "数值": f'{dashboard["completion_rate"]}%'},
            {"指标": "已熟练总数", "数值": dashboard["mastered_total"]},
            {"指标": "近 7 天记录次数", "数值": dashboard["completed_last_7_days"]},
            {"指标": "近 7 天新增已熟练", "数值": dashboard["mastered_last_7_days"]},
        ]

        category_rows = []
        for stat in dashboard["category_stats"]:
            category_rows.append(
                {
                    "分类": stat["category"],
                    "活跃词条": stat["total"],
                    "待复习": stat["due_now"],
                    "已逾期": stat["overdue"],
                    "完成进度": f'{stat["progress_percent"]}%',
                    "已熟练": stat["mastered"],
                }
            )
        for category in self.available_categories():
            if not any(row["分类"] == category for row in category_rows):
                mastered_count = len([item for item in mastered_items if item["category"] == category])
                if mastered_count:
                    category_rows.append(
                        {
                            "分类": category,
                            "活跃词条": 0,
                            "待复习": 0,
                            "已逾期": 0,
                            "完成进度": "0%",
                            "已熟练": mastered_count,
                        }
                    )

        overview_rows = []
        for item in all_items:
            status_label = "已熟练" if item.get("is_mastered") else item["status"]["label"]
            overview_rows.append(
                {
                    "词条": item["name"],
                    "分类": item["category"],
                    "当前状态": status_label,
                    "是否已熟练": "是" if item.get("is_mastered") else "否",
                    "已熟练日期": item.get("mastered_at") or "",
                    "复习频率(天)": item["interval_days"],
                    "最近复习": item.get("last_reviewed_at") or "",
                    "下次提醒": item.get("next_due_at") or "",
                    "累计记录数": len(item.get("history", [])),
                    "备注": item.get("notes", ""),
                }
            )

        history_rows = []
        for item in self.data["items"]:
            for event in item.get("history", []):
                history_rows.append(
                    {
                        "日期": event.get("date", ""),
                        "词条": item["name"],
                        "分类": item["category"],
                        "动作": EVENT_TYPE_LABELS.get(event.get("event_type", "record"), "记录"),
                        "说明": event.get("note", ""),
                    }
                )
        history_rows.sort(key=lambda row: (row["日期"], row["词条"], row["动作"]), reverse=True)

        with pd.ExcelWriter(export_path, engine="openpyxl") as writer:
            pd.DataFrame(summary_rows).to_excel(writer, sheet_name="导出总览", index=False)
            pd.DataFrame(category_rows).to_excel(writer, sheet_name="分类进度", index=False)
            pd.DataFrame(overview_rows).to_excel(writer, sheet_name="全部词条", index=False)
            pd.DataFrame(history_rows).to_excel(writer, sheet_name="复习历史", index=False)

            for sheet_name in writer.book.sheetnames:
                worksheet = writer.book[sheet_name]
                worksheet.freeze_panes = "A2"
                for column_cells in worksheet.columns:
                    max_length = 0
                    for cell in column_cells:
                        value = "" if cell.value is None else str(cell.value)
                        max_length = max(max_length, len(value))
                    column_letter = get_column_letter(column_cells[0].column)
                    worksheet.column_dimensions[column_letter].width = min(max_length + 2, 28)

        return export_path

    def reset_to_seed(self) -> None:
        seed_data = self._load_file(self.seed_path)
        self.data = seed_data
        self._normalize_and_save()

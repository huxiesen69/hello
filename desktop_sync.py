from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import json
import os
import sys

import httpx

from review_store import APP_DATA_FOLDER_NAME, STATUS_ORDER, ReviewStore, parse_iso_date


SYNC_CONFIG_NAME = "desktop_sync_settings.json"
DEFAULT_LOCAL_SYNC_URL = "http://127.0.0.1:8008"


class SyncConfigurationError(ValueError):
    pass


class SyncRequestError(RuntimeError):
    pass


def resolve_desktop_config_dir(resource_dir: Path) -> Path:
    resource_dir = Path(resource_dir)
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APP_DATA_FOLDER_NAME
        return Path.home() / "AppData" / "Local" / APP_DATA_FOLDER_NAME
    return resource_dir


def normalize_sync_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        raise SyncConfigurationError("请输入同步服务地址。")
    if any(character.isspace() for character in cleaned):
        raise SyncConfigurationError("同步地址里不能包含空格，请检查后重试。")

    if "://" not in cleaned:
        cleaned = f"http://{cleaned}"

    parts = urlsplit(cleaned)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise SyncConfigurationError("同步地址格式不正确，请填写类似 http://192.168.3.15:8008 的地址。")
    if any(character.isspace() for character in parts.netloc):
        raise SyncConfigurationError("同步地址格式不正确，请检查主机名和端口。")

    if parts.path not in {"", "/"}:
        raise SyncConfigurationError("只需要填写服务主地址，不要加 /api/... 这样的路径。")

    return urlunsplit((parts.scheme, parts.netloc, "", "", "")).rstrip("/")


def normalize_access_token(raw_token: str) -> str:
    return raw_token.strip()


class DesktopReviewGateway:
    def __init__(
        self,
        resource_dir: Path,
        *,
        config_dir: Path | None = None,
        http_client: httpx.Client | None = None,
        auto_discover_local: bool = True,
    ) -> None:
        self.resource_dir = Path(resource_dir)
        self.config_dir = Path(config_dir) if config_dir is not None else resolve_desktop_config_dir(self.resource_dir)
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.config_dir / SYNC_CONFIG_NAME
        self.http_client = http_client or httpx.Client(
            timeout=httpx.Timeout(15.0, connect=3.0),
            follow_redirects=True,
            trust_env=False,
        )
        self.auto_discover_local = auto_discover_local

        self.local_store: ReviewStore | None = None
        self.remote_snapshot: dict | None = None
        self.active_sync_url = ""
        self.configured_sync_url = self._load_configured_sync_url()
        self.configured_sync_token = self._load_configured_sync_token()
        self.last_sync_error = ""

        self.refresh()

    @property
    def data_dir(self) -> Path:
        if self.local_store is not None:
            return Path(self.local_store.data_dir)
        return self.config_dir

    def close(self) -> None:
        self.http_client.close()

    def is_remote_mode(self) -> bool:
        return self.remote_snapshot is not None and bool(self.active_sync_url)

    def connection_status(self) -> dict[str, str | list[str]]:
        if self.is_remote_mode():
            access = self.remote_snapshot.get("access", {}) if self.remote_snapshot else {}
            lan_urls = list(access.get("lan_urls", []))
            detail_parts = [f"已连接共享同步服务：{self.active_sync_url}"]
            if lan_urls:
                preview = "，".join(lan_urls[:2])
                detail_parts.append(f"手机/其他电脑可访问：{preview}")
            if self.configured_sync_token:
                detail_parts.append("当前已启用访问口令保护")
            return {
                "mode": "remote",
                "title": "当前正在使用共享同步数据",
                "detail": "；".join(detail_parts),
                "server_url": self.active_sync_url,
                "lan_urls": lan_urls,
            }

        if self.configured_sync_url and self.last_sync_error:
            return {
                "mode": "warning",
                "title": "同步服务暂时未连上，当前先回退到本地数据",
                "detail": f"{self.configured_sync_url}；原因：{self.last_sync_error}",
                "server_url": self.configured_sync_url,
                "lan_urls": [],
            }

        return {
            "mode": "local",
            "title": "当前使用本机本地数据",
            "detail": "如果希望和手机版共用同一份数据，可以在“同步设置”里连接网页同步服务。",
            "server_url": "",
            "lan_urls": [],
        }

    def current_sync_url(self) -> str:
        if self.active_sync_url:
            return self.active_sync_url
        return self.configured_sync_url

    def current_sync_token(self) -> str:
        return self.configured_sync_token

    def set_sync_url(self, raw_url: str, *, sync_token: str = "") -> None:
        sync_url = normalize_sync_url(raw_url)
        sync_token = normalize_access_token(sync_token)
        snapshot = self._fetch_snapshot(sync_url, access_token=sync_token)
        self.configured_sync_url = sync_url
        self.configured_sync_token = sync_token
        self.active_sync_url = sync_url
        self.remote_snapshot = snapshot
        self.last_sync_error = ""
        self._save_config(sync_url, sync_token)

    def clear_sync_url(self) -> None:
        self.configured_sync_url = ""
        self.configured_sync_token = ""
        self.active_sync_url = ""
        self.remote_snapshot = None
        self.last_sync_error = ""
        self._save_config("", "")
        self._refresh_local_store()

    def refresh(self) -> None:
        self.last_sync_error = ""
        candidate_url = self.configured_sync_url.strip()
        if candidate_url:
            try:
                self.remote_snapshot = self._fetch_snapshot(
                    candidate_url,
                    access_token=self.configured_sync_token,
                )
                self.active_sync_url = candidate_url
                return
            except Exception as error:  # pragma: no cover - exercised via status and fallback
                self.remote_snapshot = None
                self.active_sync_url = ""
                self.last_sync_error = str(error)

        if not candidate_url and self.auto_discover_local:
            try:
                self.remote_snapshot = self._fetch_snapshot(DEFAULT_LOCAL_SYNC_URL)
                self.active_sync_url = DEFAULT_LOCAL_SYNC_URL
                return
            except Exception:
                self.remote_snapshot = None
                self.active_sync_url = ""

        self._refresh_local_store()

    def available_categories(self) -> list[str]:
        if self.is_remote_mode():
            return [category["name"] for category in self.remote_snapshot.get("categories", [])]
        return self._require_local_store().available_categories()

    def dashboard(self) -> dict:
        if self.is_remote_mode():
            return dict(self.remote_snapshot.get("dashboard", {}))
        return self._require_local_store().dashboard()

    def get_item(self, item_id: str | None) -> dict | None:
        if not item_id:
            return None

        if self.is_remote_mode():
            for item in self._iter_remote_items(include_mastered=True):
                if item["id"] == item_id:
                    return dict(item)
            return None

        return self._require_local_store().get_item(item_id)

    def list_items(
        self,
        search: str = "",
        category: str = "全部",
        status: str = "全部",
        include_mastered: bool = False,
        mastered_only: bool = False,
    ) -> list[dict]:
        if not self.is_remote_mode():
            return self._require_local_store().list_items(
                search=search,
                category=category,
                status=status,
                include_mastered=include_mastered,
                mastered_only=mastered_only,
            )

        keyword = search.strip().lower()
        items = []
        for item in self._iter_remote_items(include_mastered=include_mastered, mastered_only=mastered_only):
            if keyword:
                haystacks = [item.get("name", "").lower(), item.get("notes", "").lower()]
                if not any(keyword in value for value in haystacks):
                    continue
            if category != "全部" and item.get("category") != category:
                continue
            if status != "全部" and item.get("status", {}).get("code") != status:
                continue
            items.append(dict(item))

        if mastered_only:
            items.sort(
                key=lambda item: (
                    parse_iso_date(item.get("mastered_at")) or parse_iso_date("0001-01-01"),
                    item.get("name", ""),
                ),
                reverse=True,
            )
        else:
            items.sort(
                key=lambda item: (
                    STATUS_ORDER.get(item.get("status", {}).get("code", "current"), 99),
                    parse_iso_date(item.get("next_due_at")) or parse_iso_date("9999-12-31"),
                    item.get("name", ""),
                )
            )
        return items

    def create_item(
        self,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str = "",
    ) -> dict:
        if not self.is_remote_mode():
            return self._require_local_store().create_item(
                name=name,
                category=category,
                interval_days=interval_days,
                notes=notes,
            )

        payload = {
            "name": name,
            "category": category,
            "interval_days": interval_days,
            "notes": notes,
        }
        response = self._request_json("POST", "/api/items", json=payload)
        self._apply_remote_snapshot(response.get("snapshot"))
        matched_item = self._find_created_remote_item(payload)
        return matched_item or payload

    def update_item(
        self,
        item_id: str,
        *,
        name: str,
        category: str,
        interval_days: int,
        notes: str,
    ) -> dict:
        if not self.is_remote_mode():
            return self._require_local_store().update_item(
                item_id,
                name=name,
                category=category,
                interval_days=interval_days,
                notes=notes,
            )

        payload = {
            "name": name,
            "category": category,
            "interval_days": interval_days,
            "notes": notes,
        }
        response = self._request_json("PUT", f"/api/items/{item_id}", json=payload)
        self._apply_remote_snapshot(response.get("snapshot"))
        return self.get_item(item_id) or {"id": item_id, **payload}

    def delete_item(self, item_id: str) -> None:
        if not self.is_remote_mode():
            self._require_local_store().delete_item(item_id)
            return

        response = self._request_json("DELETE", f"/api/items/{item_id}")
        self._apply_remote_snapshot(response.get("snapshot"))

    def mark_reviewed(self, item_id: str, **_ignored: object) -> dict:
        if not self.is_remote_mode():
            return self._require_local_store().mark_reviewed(item_id)

        response = self._request_json("POST", f"/api/items/{item_id}/review")
        self._apply_remote_snapshot(response.get("snapshot"))
        return self.get_item(item_id) or {"id": item_id}

    def mark_mastered(self, item_id: str, **_ignored: object) -> dict:
        if not self.is_remote_mode():
            return self._require_local_store().mark_mastered(item_id)

        response = self._request_json("POST", f"/api/items/{item_id}/master")
        self._apply_remote_snapshot(response.get("snapshot"))
        return self.get_item(item_id) or {"id": item_id}

    def restore_to_review(self, item_id: str, **_ignored: object) -> dict:
        if not self.is_remote_mode():
            return self._require_local_store().restore_to_review(item_id)

        response = self._request_json("POST", f"/api/items/{item_id}/restore")
        self._apply_remote_snapshot(response.get("snapshot"))
        return self.get_item(item_id) or {"id": item_id}

    def export_review_report(self, export_path: Path) -> Path:
        if not self.is_remote_mode():
            return self._require_local_store().export_review_report(export_path)

        response = self.http_client.get(
            f"{self.active_sync_url}/api/export",
            headers=self._auth_headers(),
        )
        if response.status_code >= 400:
            raise SyncRequestError(f"导出失败：{self._response_error_message(response)}")

        export_path = Path(export_path)
        export_path.write_bytes(response.content)
        return export_path

    def _refresh_local_store(self) -> None:
        data_dir = self.local_store.data_dir if self.local_store is not None else None
        if data_dir is None:
            self.local_store = ReviewStore(self.resource_dir)
        else:
            self.local_store = ReviewStore(self.resource_dir, data_dir=data_dir)

    def _require_local_store(self) -> ReviewStore:
        if self.local_store is None:
            self._refresh_local_store()
        return self.local_store

    def _load_configured_sync_url(self) -> str:
        if not self.config_path.exists():
            return ""

        try:
            payload = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ""

        raw_url = str(payload.get("sync_url", "")).strip()
        if not raw_url:
            return ""

        try:
            return normalize_sync_url(raw_url)
        except SyncConfigurationError:
            return ""

    def _load_configured_sync_token(self) -> str:
        if not self.config_path.exists():
            return ""

        try:
            payload = json.loads(self.config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ""

        return normalize_access_token(str(payload.get("sync_token", "")))

    def _save_config(self, sync_url: str, sync_token: str) -> None:
        payload = {
            "sync_url": sync_url,
            "sync_token": sync_token,
        }
        self.config_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _auth_headers(self, access_token: str | None = None) -> dict[str, str]:
        token = self.configured_sync_token if access_token is None else normalize_access_token(access_token)
        if not token:
            return {}
        return {"Authorization": f"Bearer {token}"}

    def _fetch_snapshot(self, base_url: str, *, access_token: str | None = None) -> dict:
        response = self.http_client.get(
            f"{base_url}/api/bootstrap",
            headers=self._auth_headers(access_token),
        )
        if response.status_code >= 400:
            raise SyncRequestError(f"连接失败：{self._response_error_message(response)}")
        return response.json()

    def _request_json(self, method: str, path: str, json: dict | None = None) -> dict:
        base_url = self.active_sync_url or self.configured_sync_url
        if not base_url:
            raise SyncRequestError("当前没有可用的同步服务地址。")

        response = self.http_client.request(
            method,
            f"{base_url}{path}",
            json=json,
            headers=self._auth_headers(),
        )
        if response.status_code >= 400:
            raise SyncRequestError(self._response_error_message(response))
        return response.json()

    def _response_error_message(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
        except ValueError:
            return f"HTTP {response.status_code}"
        return str(payload.get("detail") or payload.get("message") or f"HTTP {response.status_code}")

    def _apply_remote_snapshot(self, snapshot: dict | None) -> None:
        if not snapshot:
            self.remote_snapshot = self._fetch_snapshot(self.active_sync_url or self.configured_sync_url)
            return
        self.remote_snapshot = snapshot

    def _iter_remote_items(
        self,
        *,
        include_mastered: bool = False,
        mastered_only: bool = False,
    ):
        if not self.remote_snapshot:
            return []

        items = []
        if not mastered_only:
            for category in self.remote_snapshot.get("categories", []):
                items.extend(category.get("items", []))
        if mastered_only or include_mastered:
            items.extend(self.remote_snapshot.get("mastered", {}).get("items", []))
        return items

    def _find_created_remote_item(self, payload: dict) -> dict | None:
        for item in self._iter_remote_items():
            if (
                item.get("name") == payload["name"]
                and item.get("category") == payload["category"]
                and int(item.get("interval_days", 0)) == int(payload["interval_days"])
                and item.get("notes", "") == payload["notes"]
            ):
                return dict(item)
        return None

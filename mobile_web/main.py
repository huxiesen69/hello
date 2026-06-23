from __future__ import annotations

from pathlib import Path
import os
import secrets
import socket
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from .service import ReviewWebService


PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = Path(__file__).resolve().parent / "static"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


class ItemPayload(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=40)
    interval_days: int = Field(ge=1, le=365)
    notes: str = Field(default="", max_length=500)


def cleanup_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
        path.parent.rmdir()
    except OSError:
        pass


def guess_local_ips() -> list[str]:
    addresses: set[str] = set()

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            addresses.add(sock.getsockname()[0])
    except OSError:
        pass

    try:
        hostname = socket.gethostname()
        for result in socket.getaddrinfo(hostname, None, family=socket.AF_INET):
            ip = result[4][0]
            if not ip.startswith("127."):
                addresses.add(ip)
    except OSError:
        pass

    return sorted(addresses)


def resolve_sync_token(explicit_token: str | None = None) -> str:
    if explicit_token is not None:
        return explicit_token.strip()
    return os.environ.get("SKIN_REVIEW_SYNC_TOKEN", "").strip()


def parse_bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, value = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return ""
    return value.strip()


def require_sync_token(
    request: Request,
    authorization: str | None = Header(default=None),
    x_skin_review_token: str | None = Header(default=None, alias="X-Skin-Review-Token"),
) -> None:
    expected_token = str(getattr(request.app.state, "sync_token", "")).strip()
    if not expected_token:
        return

    candidates = [
        parse_bearer_token(authorization),
        (x_skin_review_token or "").strip(),
    ]
    for candidate in candidates:
        if candidate and secrets.compare_digest(candidate, expected_token):
            return

    raise HTTPException(status_code=401, detail="需要访问口令，请先输入同步口令。")


def build_access_info(request: Request) -> dict[str, Any]:
    current_url = str(request.base_url).rstrip("/")
    port = request.url.port or (443 if request.url.scheme == "https" else 80)
    host = request.url.hostname or ""
    local_hosts = {"127.0.0.1", "localhost", "::1"}

    lan_urls = []
    if host in local_hosts:
        for ip in guess_local_ips():
            lan_urls.append(f"http://{ip}:{port}")

    sync_token = str(getattr(request.app.state, "sync_token", "")).strip()
    return {
        "current_url": current_url,
        "lan_urls": lan_urls,
        "auth_required": bool(sync_token),
        "same_wifi_tip": "让手机和电脑连接同一个 Wi-Fi，然后在手机浏览器打开下面的地址即可同步使用。",
        "remote_tip": "如果以后要在外网也能用，可以把这个服务部署到云端，再用同一个公网地址访问。",
    }


def create_app(
    resource_dir: Path | None = None,
    data_dir: Path | None = None,
    *,
    sync_token: str | None = None,
) -> FastAPI:
    resource_dir = Path(resource_dir or PROJECT_ROOT)
    data_dir = Path(data_dir or os.environ.get("SKIN_REVIEW_WEB_DATA_DIR", resource_dir))
    sync_token = resolve_sync_token(sync_token)

    app = FastAPI(title="皮肤科复习提醒器 Web", version="1.1.0")
    app.state.review_service = ReviewWebService(resource_dir=resource_dir, data_dir=data_dir)
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
    app.state.sync_token = sync_token
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return app.state.templates.TemplateResponse(
            request,
            "index.html",
            {
                "app_name": "皮肤科复习提醒器",
                "app_config": {
                    "auth_required": bool(sync_token),
                },
            },
        )

    @app.get("/manifest.webmanifest")
    async def manifest() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "manifest.webmanifest",
            media_type="application/manifest+json",
        )

    @app.get("/service-worker.js")
    async def service_worker() -> FileResponse:
        return FileResponse(
            STATIC_DIR / "service-worker.js",
            media_type="application/javascript",
        )

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/bootstrap", dependencies=[Depends(require_sync_token)])
    async def bootstrap(request: Request) -> JSONResponse:
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse(snapshot)

    @app.post("/api/items", dependencies=[Depends(require_sync_token)])
    async def create_item(payload: ItemPayload, request: Request) -> JSONResponse:
        message = app.state.review_service.create_item(**payload.model_dump())
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.put("/api/items/{item_id}", dependencies=[Depends(require_sync_token)])
    async def update_item(item_id: str, payload: ItemPayload, request: Request) -> JSONResponse:
        try:
            message = app.state.review_service.update_item(item_id, **payload.model_dump())
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.delete("/api/items/{item_id}", dependencies=[Depends(require_sync_token)])
    async def delete_item(item_id: str, request: Request) -> JSONResponse:
        try:
            message = app.state.review_service.delete_item(item_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.post("/api/items/{item_id}/review", dependencies=[Depends(require_sync_token)])
    async def mark_reviewed(item_id: str, request: Request) -> JSONResponse:
        try:
            message = app.state.review_service.mark_reviewed(item_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.post("/api/items/{item_id}/master", dependencies=[Depends(require_sync_token)])
    async def mark_mastered(item_id: str, request: Request) -> JSONResponse:
        try:
            message = app.state.review_service.mark_mastered(item_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.post("/api/items/{item_id}/restore", dependencies=[Depends(require_sync_token)])
    async def restore_item(item_id: str, request: Request) -> JSONResponse:
        try:
            message = app.state.review_service.restore_item(item_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        snapshot = app.state.review_service.snapshot(access_info=build_access_info(request))
        return JSONResponse({"message": message, "snapshot": snapshot})

    @app.get("/api/export", dependencies=[Depends(require_sync_token)])
    async def export_report() -> FileResponse:
        export_path = app.state.review_service.export_report()
        return FileResponse(
            export_path,
            filename=export_path.name,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            background=BackgroundTask(cleanup_file, export_path),
        )

    return app


app = create_app()

from __future__ import annotations

from pathlib import Path
import os
import socket

import uvicorn


PROJECT_ROOT = Path(__file__).resolve().parent


def local_ips() -> list[str]:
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


def main() -> None:
    port = int(os.environ.get("SKIN_REVIEW_WEB_PORT", "8008"))
    data_dir = os.environ.get("SKIN_REVIEW_WEB_DATA_DIR", str(PROJECT_ROOT))
    sync_token = os.environ.get("SKIN_REVIEW_SYNC_TOKEN", "").strip()
    print("手机网页/PWA 已准备启动")
    print(f"本机打开: http://127.0.0.1:{port}")
    for ip in local_ips():
        print(f"同一 Wi-Fi 手机访问: http://{ip}:{port}")
    print("提示: 手机和电脑连接同一个 Wi-Fi，就能自动同步同一份数据。")
    print(f"数据目录: {data_dir}")
    if sync_token:
        print("访问口令: 已启用")
    else:
        print("访问口令: 未启用（仅建议在局域网环境使用）")

    uvicorn.run(
        "mobile_web.main:app",
        host="0.0.0.0",
        port=port,
        reload=False,
        app_dir=str(PROJECT_ROOT),
    )


if __name__ == "__main__":
    main()

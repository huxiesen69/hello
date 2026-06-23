from __future__ import annotations

from base64 import b64encode
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import textwrap


PROJECT_ROOT = Path(__file__).resolve().parent
VENV_PYTHON = PROJECT_ROOT / ".build-venv" / "Scripts" / "python.exe"
RUNTIME_SITE_PACKAGES = Path(
    r"C:\Users\xs_29\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\Lib\site-packages"
)
DIST_DIR = PROJECT_ROOT / "dist"
BUILD_DIR = PROJECT_ROOT / "build"
RELEASE_DIR = PROJECT_ROOT / "release"
APP_EXE_NAME = "SkinReviewReminder.exe"
INSTALLER_NAME = "皮肤科复习提醒器_一键安装.cmd"
APP_DISPLAY_NAME = "皮肤科复习提醒器"
APP_FOLDER_NAME = "SkinReviewReminder"
SHORTCUT_NAME = "Skin Review Reminder"


def run(command: list[str]) -> None:
    subprocess.run(command, check=True, cwd=PROJECT_ROOT)


def clean_previous_builds() -> None:
    for path in [DIST_DIR, BUILD_DIR, RELEASE_DIR]:
        if path.exists():
            shutil.rmtree(path)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)


def build_executable() -> Path:
    if not VENV_PYTHON.exists():
        raise FileNotFoundError("未找到打包环境，请先创建 .build-venv。")

    command = [
        str(VENV_PYTHON),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onefile",
        "--name",
        "SkinReviewReminder",
        "--paths",
        str(RUNTIME_SITE_PACKAGES),
        "--collect-all",
        "pandas",
        "--collect-all",
        "openpyxl",
        "--collect-all",
        "httpx",
        "--add-data",
        "seed_data.json;.",
        "--add-data",
        "review_data.json;.",
        "app.py",
    ]
    run(command)

    exe_path = DIST_DIR / APP_EXE_NAME
    if not exe_path.exists():
        raise FileNotFoundError("PyInstaller 未生成目标 EXE。")
    return exe_path


def chunk_base64(text: str, width: int = 120) -> str:
    return "\n".join(text[i : i + width] for i in range(0, len(text), width))


def build_installer_script(exe_path: Path) -> Path:
    payload = b64encode(exe_path.read_bytes()).decode("ascii")
    payload_block = chunk_base64(payload)
    created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    header_lines = [
        "@echo off",
        "setlocal",
        "title Skin Review Reminder Installer",
        'set "SELF=%~f0"',
        f'set "SHORTCUT_NAME={SHORTCUT_NAME}"',
        f'set "APP_FOLDER={APP_FOLDER_NAME}"',
        f'set "APP_EXE={APP_EXE_NAME}"',
        "",
        "powershell -NoProfile -ExecutionPolicy Bypass -Command ^",
        '  "$self=$env:SELF; " ^',
        '  "$shortcutName=$env:SHORTCUT_NAME; " ^',
        '  "$appFolder=$env:APP_FOLDER; " ^',
        '  "$appExe=$env:APP_EXE; " ^',
        '  "$lines=[System.IO.File]::ReadAllLines($self); " ^',
        '  "$marker=\'__PAYLOAD_BELOW__\'; " ^',
        '  "$trimmed=$lines | ForEach-Object { $_.Trim() }; " ^',
        '  "$index=[Array]::IndexOf($trimmed,$marker); " ^',
        '  "if($index -lt 0){throw \'Installer payload marker not found.\'}; " ^',
        '  "$payload=[string]::Concat($trimmed[($index+1)..($trimmed.Length-1)]); " ^',
        '  "$installDir=Join-Path $env:LOCALAPPDATA $appFolder; " ^',
        '  "New-Item -ItemType Directory -Force -Path $installDir | Out-Null; " ^',
        '  "$exePath=Join-Path $installDir $appExe; " ^',
        '  "[System.IO.File]::WriteAllBytes($exePath,[Convert]::FromBase64String($payload)); " ^',
        '  "$desktop=[Environment]::GetFolderPath(\'Desktop\'); " ^',
        '  "$shortcutPath=Join-Path $desktop ($shortcutName + \'.lnk\'); " ^',
        '  "$startMenuDir=Join-Path $env:APPDATA \'Microsoft\\Windows\\Start Menu\\Programs\'; " ^',
        '  "$startMenuShortcut=Join-Path $startMenuDir ($shortcutName + \'.lnk\'); " ^',
        '  "$shell=New-Object -ComObject WScript.Shell; " ^',
        '  "$desktopShortcut=$shell.CreateShortcut($shortcutPath); " ^',
        '  "$desktopShortcut.TargetPath=$exePath; " ^',
        '  "$desktopShortcut.WorkingDirectory=$installDir; " ^',
        '  "$desktopShortcut.IconLocation=$exePath; " ^',
        '  "$desktopShortcut.Save(); " ^',
        '  "$menuShortcut=$shell.CreateShortcut($startMenuShortcut); " ^',
        '  "$menuShortcut.TargetPath=$exePath; " ^',
        '  "$menuShortcut.WorkingDirectory=$installDir; " ^',
        '  "$menuShortcut.IconLocation=$exePath; " ^',
        '  "$menuShortcut.Save(); " ^',
        '  "Start-Process -FilePath $exePath; " ^',
        '  "Write-Host \'Installed to\' $exePath;"',
        "",
        "if errorlevel 1 (",
        "  echo.",
        "  echo Installation failed. Please copy this installer to a local disk and try again.",
        "  pause",
        "  exit /b 1",
        ")",
        "",
        "echo.",
        "echo Installation finished. The app has been opened automatically.",
        f"echo Install location: %%LOCALAPPDATA%%\\{APP_FOLDER_NAME}",
        "timeout /t 3 >nul",
        "exit /b 0",
        "__PAYLOAD_BELOW__",
        payload_block,
        "",
    ]
    script = "\r\n".join(header_lines)

    installer_path = RELEASE_DIR / INSTALLER_NAME
    installer_path.write_text(script, encoding="ascii", newline="\r\n")
    return installer_path


def write_release_notes(exe_path: Path, installer_path: Path) -> None:
    notes = textwrap.dedent(
        f"""\
        {APP_DISPLAY_NAME} 安装包
        生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

        产物：
        - 单文件安装器：{installer_path.name}
        - 独立运行 EXE：{exe_path.name}

        使用方法：
        1. 把 {installer_path.name} 复制到其他 Windows 电脑。
        2. 双击运行。
        3. 安装器会自动把程序放到 %LOCALAPPDATA%\\{APP_FOLDER_NAME}。
        4. 桌面和开始菜单会自动生成“{APP_DISPLAY_NAME}”快捷方式。
        4. 桌面和开始菜单会自动生成“{SHORTCUT_NAME}”快捷方式。

        说明：
        - 安装后目标电脑不需要额外安装 Python。
        - 本次安装包默认携带了当前项目目录里的 review_data.json，首次安装会从这份数据开始。
        - 这版桌面软件已经支持在“同步设置”里连接手机版网页同步服务，连接后会和手机共用同一份数据。
        - 如果没有连接同步服务，桌面版仍然会继续使用本机本地数据。
        """
    )
    (RELEASE_DIR / "安装说明.txt").write_text(notes, encoding="utf-8")


def main() -> None:
    clean_previous_builds()
    exe_path = build_executable()
    installer_path = build_installer_script(exe_path)
    write_release_notes(exe_path, installer_path)
    print(f"Installer created: {installer_path}")


if __name__ == "__main__":
    main()

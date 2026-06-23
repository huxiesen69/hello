@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0"

if not exist ".web-venv\Scripts\python.exe" (
  echo Creating mobile web environment...
  where py >nul 2>nul
  if not errorlevel 1 (
    py -3 -m venv --system-site-packages ".web-venv"
    if errorlevel 1 goto venv_failed
    goto ensure_dependencies
  )

  where python >nul 2>nul
  if not errorlevel 1 (
    python -m venv --system-site-packages ".web-venv"
    if errorlevel 1 goto venv_failed
    goto ensure_dependencies
  )

  if exist "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" (
    "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" -m venv --system-site-packages ".web-venv"
    if errorlevel 1 goto venv_failed
    goto ensure_dependencies
  )

  echo Python 3 was not found, so the mobile web app cannot start.
  echo Please install Python 3, then run this file again.
  pause
  exit /b 1
)

:ensure_dependencies
".web-venv\Scripts\python.exe" -c "import fastapi, uvicorn, jinja2, httpx" >nul 2>nul
if errorlevel 1 (
  echo Installing web dependencies...
  ".web-venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements-web.txt"
  if errorlevel 1 (
    echo Dependency installation failed. Please check the network and try again.
    pause
    exit /b 1
  )
)

echo Starting mobile web app...
".web-venv\Scripts\python.exe" "run_mobile_web.py"
exit /b %errorlevel%

:venv_failed
echo Virtual environment creation failed. Please make sure Python 3 works, then try again.
pause
exit /b 1

@echo off
setlocal
pushd "%~dp0service" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing Python environment. In service run: uv sync --frozen
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',18766)); s.close()" >nul 2>&1
if errorlevel 1 (
  echo Port 18766 is in use. The owner page may already be running.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m scripts.deal_desk_seed
echo Owner page opens in the browser. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m deal_desk_app %*
if errorlevel 1 pause

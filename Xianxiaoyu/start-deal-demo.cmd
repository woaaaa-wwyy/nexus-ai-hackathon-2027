@echo off
setlocal
pushd "%~dp0service" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo Missing Python environment. In service run: uv sync --frozen --extra xianyu
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import socket; s=socket.socket(); s.bind(('127.0.0.1',18765)); s.close()" >nul 2>&1
if errorlevel 1 (
  echo Port 18765 unavailable or Python cannot start. Leave existing services running.
  echo Use start-desktop-demo.cmd instead. It needs no TCP port.
  pause
  exit /b 1
)
echo Open http://127.0.0.1:18765 after startup. Press Ctrl+C to stop.
".venv\Scripts\python.exe" -m scripts.deal_demo %*
if errorlevel 1 pause

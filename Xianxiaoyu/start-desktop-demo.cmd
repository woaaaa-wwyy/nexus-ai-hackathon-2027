@echo off
setlocal
pushd "%~dp0desktop" || goto layout
set "ELECTRON_RUN_AS_NODE="
set "NODE_OPTIONS="
if not exist "..\service\.venv\Scripts\python.exe" goto python
"..\service\.venv\Scripts\python.exe" -I -c "import fastapi, httpx, sqlite3" >nul 2>&1
if errorlevel 1 goto python
if not exist "node_modules\electron\dist\electron.exe" goto electron
if not exist "out\renderer\index.html" goto renderer
if not exist "scripts\offline.cjs" goto layout
echo Offline desktop uses a local pipe. No TCP port is required. Close the window to stop.
"node_modules\electron\dist\electron.exe" scripts\offline.cjs
if errorlevel 1 goto electron
popd
exit /b 0
:python
echo Missing Python environment or packages. In service run: uv sync --frozen --extra xianyu
echo Alternatively extract the portable ZIP and run Start.cmd without Python.
goto failed
:electron
echo Electron could not start. In desktop run: pnpm install --frozen-lockfile
echo Then run: node node_modules/electron/install.js
goto failed
:renderer
echo Desktop build missing. In desktop run: pnpm build
goto failed
:layout
echo Source folder incomplete. Keep this script beside desktop and service.
:failed
pause
exit /b 1

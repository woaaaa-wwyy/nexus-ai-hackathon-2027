@echo off
setlocal
set "ELECTRON_RUN_AS_NODE="
set "NODE_OPTIONS="
pushd "%~dp0desktop" || goto missing
if not exist "..\runtime\electron.exe" goto missing
if not exist "worker\deal-worker.exe" goto missing
if not exist "worker\_internal\python312.dll" goto missing
if not exist "scripts\offline.cjs" goto missing
if not exist "out\renderer\index.html" goto missing
if not exist "out\renderer\assets\offline.js" goto missing
if not exist "out\renderer\assets\offline.css" goto missing
if not defined LOCALAPPDATA goto missing
if not exist "%LOCALAPPDATA%\" goto missing
rem Start detached so that no console window stays open behind the demo.
start "" "..\runtime\electron.exe" scripts\offline.cjs --portable
if errorlevel 1 goto missing
popd
exit /b 0
:missing
echo Unable to start. Extract the entire Windows x64 ZIP to a writable folder.
echo Keep Start.cmd, desktop and runtime together. Check that LOCALAPPDATA is writable.
pause
exit /b 1

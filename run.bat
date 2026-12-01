@echo off
rem FACE Data Modeler - Windows launcher (offline)
chcp 65001 >nul
cd /d "%~dp0"
where uv >nul 2>nul
if %errorlevel%==0 (
  uv run --no-dev python -m facemodeler %*
) else (
  set "PYTHONPATH=%~dp0src"
  python -m facemodeler %*
)

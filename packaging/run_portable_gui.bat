@echo off
setlocal
cd /d "%~dp0"
set "MUZIKALNIY_VORISHKA_DATA_DIR=%~dp0data"
if not exist "%~dp0muzikalniy_vorishka-gui\muzikalniy_vorishka-gui.exe" (
  echo [ERROR] muzikalniy_vorishka-gui.exe not found.
  pause
  exit /b 1
)
start "" "%~dp0muzikalniy_vorishka-gui\muzikalniy_vorishka-gui.exe"
endlocal

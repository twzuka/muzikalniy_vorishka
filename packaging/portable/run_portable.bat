@echo off
setlocal
cd /d "%~dp0"
set "MUZIKALNIY_VORISHKA_DATA_DIR=%~dp0data"
if not exist "%~dp0muzikalniy_vorishka\muzikalniy_vorishka.exe" (
  echo [ERROR] muzikalniy_vorishka.exe not found.
  pause
  exit /b 1
)
"%~dp0muzikalniy_vorishka\muzikalniy_vorishka.exe"
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" pause
endlocal & exit /b %ERR%

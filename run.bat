@echo off
setlocal EnableExtensions
cd /d "%~dp0" 2>nul
if errorlevel 1 (
  echo [ERROR] Cannot open project folder:
  echo   %~dp0
  pause
  exit /b 1
)

REM Prefer project venv
if exist "%~dp0.venv\Scripts\python.exe" (
  "%~dp0.venv\Scripts\python.exe" "%~dp0main.py"
  goto :after
)

REM System Python (several common launchers)
set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY if exist "%LocalAppData%\Python\bin\python.exe" set "PY=%LocalAppData%\Python\bin\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"
if not defined PY if exist "C:\Python314\python.exe" set "PY=C:\Python314\python.exe"
if not defined PY if exist "C:\Python313\python.exe" set "PY=C:\Python313\python.exe"

if not defined PY (
  echo [ERROR] Python not found.
  echo Install Python 3.10+ with "Add to PATH", then run install.bat
  echo https://www.python.org/downloads/
  pause
  exit /b 1
)

echo [i] No .venv — using: %PY%
echo     Recommended: install.bat
echo.
%PY% "%~dp0main.py"

:after
set "ERR=%ERRORLEVEL%"
if not "%ERR%"=="0" (
  echo.
  echo [ERROR] Exit code %ERR%
  pause
)
endlocal & exit /b %ERR%
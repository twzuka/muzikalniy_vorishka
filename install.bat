@echo off
setlocal EnableExtensions
cd /d "%~dp0" 2>nul
if errorlevel 1 (
  echo [ERROR] Cannot open project folder:
  echo   %~dp0
  pause
  exit /b 1
)

echo.
echo  === muzikalniy_vorishka — install ===
echo.

REM Clear proxy env for this session (VPN/SOCKS breaks pip without PySocks)
set "HTTP_PROXY="
set "HTTPS_PROXY="
set "ALL_PROXY="
set "http_proxy="
set "https_proxy="
set "all_proxy="
set "SOCKS_PROXY="
set "socks_proxy="
set "NO_PROXY=*"
set "no_proxy=*"

set "PY="
where python >nul 2>&1 && set "PY=python"
if not defined PY where py >nul 2>&1 && set "PY=py -3"
if not defined PY if exist "%LocalAppData%\Python\bin\python.exe" set "PY=%LocalAppData%\Python\bin\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"

if not defined PY (
  echo [ERROR] Python not found. Install Python 3.10+ and check "Add to PATH"
  echo         https://www.python.org/downloads/
  pause
  exit /b 1
)

echo Using: %PY%
%PY% -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)"
if errorlevel 1 (
  echo [ERROR] Need Python 3.10+
  %PY% --version
  pause
  exit /b 1
)

if not exist "%~dp0.venv\Scripts\python.exe" (
  echo [1/3] Creating .venv ...
  if exist "%~dp0.venv" rmdir /s /q "%~dp0.venv" 2>nul
  %PY% -m venv "%~dp0.venv"
  if errorlevel 1 (
    echo [ERROR] venv failed
    pause
    exit /b 1
  )
) else (
  echo [1/3] .venv already exists
)

if not exist "%~dp0.venv\Scripts\python.exe" (
  echo [ERROR] .venv\Scripts\python.exe missing after create
  pause
  exit /b 1
)

echo [2/3] Installing packages (proxy auto-disabled for pip) ...
"%~dp0.venv\Scripts\python.exe" "%~dp0scripts\install_deps.py" --python "%~dp0.venv\Scripts\python.exe" install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo.
  echo [ERROR] pip install failed even with proxy bypass.
  echo  Temporarily turn off VPN, then run install.bat again.
  pause
  exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
  if exist "%LocalAppData%\Microsoft\WinGet\Links\ffmpeg.exe" (
    echo [ok] ffmpeg found via WinGet Links
  ) else (
    echo.
    echo [WARN] ffmpeg not in PATH — needed for Spotify/SoundCloud
    echo        winget install Gyan.FFmpeg
  )
) else (
  echo [ok] ffmpeg found
)

echo.
echo  Done. Start with:  run.bat
echo.
pause
endlocal

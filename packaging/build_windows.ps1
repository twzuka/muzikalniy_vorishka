param(
    [switch]$SkipInstaller,
    [switch]$IncludeFfmpeg
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

python -m pip install -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw "Build dependencies could not be installed." }
if (Test-Path requirements-lock.txt) {
    python -m pip install -r requirements-lock.txt
    if ($LASTEXITCODE -ne 0) { throw "Runtime dependencies could not be installed." }
}

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

$common = @(
    "--noconfirm", "--clean", "--onedir",
    "--collect-all", "yandex_music",
    "--collect-all", "spotdl",
    "--collect-all", "yt_dlp",
    "--hidden-import", "tkinter"
)

python -m PyInstaller @common --name muzikalniy_vorishka main.py
if ($LASTEXITCODE -ne 0) { throw "CLI build failed." }

python -m PyInstaller @common --windowed --name muzikalniy_vorishka-gui gui_entry.py
if ($LASTEXITCODE -ne 0) { throw "GUI build failed." }

if ($IncludeFfmpeg) {
    $ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
    if (-not $ffmpeg) {
        Write-Warning "ffmpeg was requested but was not found in PATH."
    } else {
        Copy-Item $ffmpeg dist\muzikalniy_vorishka\ffmpeg.exe
        Copy-Item $ffmpeg dist\muzikalniy_vorishka-gui\ffmpeg.exe
    }
}

Copy-Item README.md dist\README.md
Copy-Item LICENSE dist\LICENSE
Copy-Item THIRD_PARTY_NOTICES.md dist\THIRD_PARTY_NOTICES.md
Copy-Item run_portable.bat dist\run_portable.bat
Copy-Item run_portable_gui.bat dist\run_portable_gui.bat
Compress-Archive -Path dist\muzikalniy_vorishka, dist\muzikalniy_vorishka-gui,
    dist\README.md, dist\LICENSE, dist\THIRD_PARTY_NOTICES.md,
    dist\run_portable.bat, dist\run_portable_gui.bat `
    -DestinationPath dist\muzikalniy_vorishka-portable.zip -Force

if (-not $SkipInstaller) {
    $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if (-not $iscc) {
        $localIscc = Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
        if (Test-Path $localIscc) {
            $iscc = Get-Item $localIscc
        }
    }
    if ($iscc) {
        $version = (python -c "from muzikalniy_vorishka import __version__; print(__version__)").Trim()
        & $iscc.FullName "/DAppVersion=$version" packaging\muzikalniy_vorishka.iss
        if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }
    } else {
        Write-Warning "ISCC.exe not found. Portable build is ready; install Inno Setup to build the installer."
    }
}

Write-Host "Build complete. Artifacts are in dist\."

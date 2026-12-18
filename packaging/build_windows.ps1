param(
    [switch]$SkipInstaller,
    [switch]$IncludeFfmpeg
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

python -m pip install -r requirements/build.txt
if ($LASTEXITCODE -ne 0) { throw "Build dependencies could not be installed." }
python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Runtime dependencies could not be installed." }

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

$common = @(
    "--noconfirm", "--clean", "--onedir", "--paths", $Root,
    "--collect-all", "yandex_music",
    "--collect-all", "spotdl",
    "--collect-all", "yt_dlp",
    "--collect-all", "yt_dlp_ejs",
    "--collect-data", "pykakasi"
)

$pythonExe = (Get-Command python -CommandType Application -ErrorAction Stop).Source
$originalPath = $env:PATH
try {
    # Avoid collecting unrelated ICU/Qt DLLs from tools installed elsewhere on PATH.
    $env:PATH = @((Split-Path -Parent $pythonExe), "$env:SystemRoot\System32", $env:SystemRoot) -join ";"
    & $pythonExe -m PyInstaller @common --name muzikalniy_vorishka main.py
    if ($LASTEXITCODE -ne 0) { throw "CLI build failed." }

    & $pythonExe -m PyInstaller @common --windowed --icon assets/logo/cat.ico `
        --add-data "assets/logo/cat-256.png;assets/logo" --name muzikalniy_vorishka-gui scripts/gui_entry.py
    if ($LASTEXITCODE -ne 0) { throw "GUI build failed." }
} finally {
    $env:PATH = $originalPath
}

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
Copy-Item packaging\portable\run_portable.bat dist\run_portable.bat
Copy-Item packaging\portable\run_portable_gui.bat dist\run_portable_gui.bat
Compress-Archive -Path dist\muzikalniy_vorishka, dist\muzikalniy_vorishka-gui,
    dist\README.md, dist\run_portable.bat, dist\run_portable_gui.bat `
    -DestinationPath dist\muzikalniy_vorishka-portable.zip -Force

if (-not $SkipInstaller) {
    $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($iscc) {
        $version = (python -c "from muzikalniy_vorishka import __version__; print(__version__)").Trim()
        & $iscc.Source "/DAppVersion=$version" packaging\muzikalniy_vorishka.iss
        if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }
    } else {
        Write-Warning "ISCC.exe not found. Portable build is ready; install Inno Setup to build the installer."
    }
}

Write-Host "Build complete. Artifacts are in dist\."

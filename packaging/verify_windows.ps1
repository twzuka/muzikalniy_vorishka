param(
    [string]$Root = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = "Stop"
$required = @(
    (Join-Path $Root "dist\muzikalniy_vorishka\muzikalniy_vorishka.exe"),
    (Join-Path $Root "dist\muzikalniy_vorishka-gui\muzikalniy_vorishka-gui.exe"),
    (Join-Path $Root "dist\muzikalniy_vorishka-portable.zip")
)
foreach ($path in $required) {
    if (-not (Test-Path $path)) {
        throw "Missing release artifact: $path"
    }
}

$version = & (Join-Path $Root "dist\muzikalniy_vorishka\muzikalniy_vorishka.exe") --version
if (-not $version.Trim().StartsWith("0.")) {
    throw "Unexpected application version: $version"
}
Write-Host "Windows artifact verification passed."

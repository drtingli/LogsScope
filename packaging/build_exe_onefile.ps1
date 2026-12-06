# Builds dist\LogScope.exe (single file, no console window).   Run from anywhere:  .\packaging\build_exe_onefile.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

$version = (Select-String -Path "src\logscope\_version.py" -Pattern '^__version__ = "([^"]+)"').Matches[0].Groups[1].Value
$expectedTag = "v$version"
$tag = (git describe --tags --exact-match HEAD 2>$null)
if ($LASTEXITCODE -eq 0 -and $tag -and "$tag".Trim() -ne $expectedTag) {
    throw "HEAD tag '$tag' does not match src\logscope\_version.py version '$version' (expected '$expectedTag')."
}
$safeTag = $expectedTag -replace '[\\/:*?"<>|]', '-'

uv sync                                                    # .venv with PySide6, numpy and the project itself
uv run python packaging/release_version.py check
uv run python packaging/release_version.py write-resource
uv run python -m unittest discover -s tests                # stop here if the core tests fail
uv run --with pyinstaller pyinstaller packaging/logscope_onefile.spec --noconfirm --clean

$zip = "dist\LogScope-$safeTag-win64-onefile.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path "dist\LogScope.exe" -DestinationPath $zip -CompressionLevel Optimal

Write-Host ""
Write-Host "Done: $(Resolve-Path dist\LogScope.exe)"
Write-Host "Zip:   $(Resolve-Path $zip)"
Write-Host "Single-file build: keep the .exe anywhere; runtime unpacks to a temp folder."
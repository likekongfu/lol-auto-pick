$ErrorActionPreference = "Stop"

# Switch to this script's directory so relative paths are stable.
Set-Location -LiteralPath $PSScriptRoot

# Prefer an existing pyinstaller.exe from PATH.
$pyinstaller = Get-Command pyinstaller -ErrorAction SilentlyContinue
if (-not $pyinstaller) {
    Write-Host "PyInstaller not found. Run: python -m pip install pyinstaller" -ForegroundColor Yellow
    exit 1
}

# Build a single-windowed executable.
& $pyinstaller.Source `
    --onefile `
    --windowed `
    --name "LOL_Lock_Client" `
    ".\lol_lock_client.py"

Write-Host ""
Write-Host "Build done: dist\LOL_Lock_Client.exe" -ForegroundColor Green

# One-click start for DEVFACTORY: sets up on first use, builds the UI if needed, starts the server and opens the browser.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$port = 8000
$url = "http://127.0.0.1:$port"

function Test-Health {
    try { (Invoke-RestMethod "$url/api/system/health" -TimeoutSec 2).status -eq "ok" } catch { $false }
}

if (Test-Health) {
    Write-Host "DEVFACTORY is already running at $url"
    Start-Process $url
    exit 0
}

$py = Join-Path $root ".venv\Scripts\python.exe"
$ok = $false
if (Test-Path $py) { & $py -c "import devfactory" 2>$null; $ok = ($LASTEXITCODE -eq 0) }
if (-not $ok) {
    Write-Host "==> First run: setting up Python environment (a few minutes)"
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "setup.ps1")
    if ($LASTEXITCODE) { throw "setup failed" }
}

if (-not (Test-Path (Join-Path $root "frontend\dist\index.html"))) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw "frontend\dist is missing and npm (Node.js) is not installed" }
    Write-Host "==> Building the web UI"
    Push-Location (Join-Path $root "frontend")
    npm install --no-audit --no-fund; npm run build
    Pop-Location
}

Write-Host "==> Starting DEVFACTORY at $url (close this window or press Ctrl+C to stop)"
Start-Job -ScriptBlock { param($u, $h) for ($i = 0; $i -lt 60; $i++) { try { if ((Invoke-RestMethod "$u/api/system/health" -TimeoutSec 2).status -eq "ok") { Start-Process $u; break } } catch {}; Start-Sleep 1 } } -ArgumentList $url | Out-Null
& (Join-Path $root ".venv\Scripts\devfactory.exe") serve --port $port

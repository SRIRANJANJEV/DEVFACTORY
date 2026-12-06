# DEVFACTORY setup for Windows PowerShell 5.1+.
# Installs Python 3.12 INSIDE the project (.python\) rather than under AppData, then (re)builds .venv.
# Reason: packaged apps (e.g. a desktop IDE/agent) can get a private, virtualised view of AppData,
# so a Python installed there from such an app is invisible to a normal terminal - and vice versa.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not on PATH. Install it: powershell -ExecutionPolicy ByPass -c `"irm https://astral.sh/uv/install.ps1 | iex`""
}

$env:UV_PYTHON_INSTALL_DIR = Join-Path $root ".python"
Write-Host "==> Installing Python 3.12 into $env:UV_PYTHON_INSTALL_DIR"
uv python install 3.12
if ($LASTEXITCODE) { throw "uv python install failed" }

Write-Host "==> Rebuilding .venv"
uv venv --clear --python 3.12 .venv
if ($LASTEXITCODE) { throw "uv venv failed (close any running devfactory/uvicorn process and retry)" }

Write-Host "==> Installing DEVFACTORY + Harbor + dev tools"
uv pip install --python .venv\Scripts\python.exe -e ".[harbor]" --group dev
if ($LASTEXITCODE) { throw "dependency install failed" }

$envs = Join-Path $root "workspace\envs"
if (Test-Path $envs) {
    Write-Host "==> Removing stale test environments (rebuilt automatically on the next run)"
    Remove-Item -Recurse -Force $envs
}

Write-Host "==> Doctor"
& .\.venv\Scripts\devfactory.exe doctor

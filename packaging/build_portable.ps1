# Portable build script for DEVFACTORY
# Creates a single folder with DEVFACTORY.exe and all dependencies

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$OutputDir = Join-Path $ScriptDir "dist_portable"

Write-Host "=== Building portable DEVFACTORY ==="

# Clean previous build
if (Test-Path $OutputDir) { Remove-Item -Recurse -Force $OutputDir }
New-Item -ItemType Directory -Path $OutputDir | Out-Null

# Use existing venv
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Error "Venv not found at $VenvPython. Run .\scripts\setup.ps1 first."
    exit 1
}

# Install PyInstaller and dependencies
Write-Host "Installing PyInstaller..."
& $VenvPython -m pip install pyinstaller pystray pillow httpx -q

# Create a simple launcher spec that bundles devfactory
$SpecContent = @"
# PyInstaller spec for portable DEVFACTORY
import sys
from pathlib import Path

block_cipher = None

# Project root
project_root = Path(r'$ProjectRoot')

# Data files to include
datas = [
    (str(project_root / 'backend' / 'devfactory'), 'devfactory'),
    (str(project_root / 'prompts'), 'prompts'),
    (str(project_root / 'golden'), 'golden'),
    (str(project_root / 'frontend' / 'dist'), 'frontend/dist'),
]

a = Analysis(
    ['launcher_portable.py'],
    pathex=[str(Path(r'$ScriptDir'))],
    binaries=[],
    datas=datas,
    hiddenimports=[
        'uvicorn.loops.auto',
        'uvicorn.loops.asyncio',
        'uvicorn.protocols.http.auto',
        'uvicorn.protocols.http.h11_impl',
        'uvicorn.protocols.websockets.auto',
        'uvicorn.lifespan.on',
        'uvicorn.lifespan.off',
        'anthropic',
        'pydantic',
        'pydantic_settings',
        'fastapi',
        'starlette',
        'httpx',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'matplotlib',
        'numpy',
        'pandas',
        'scipy',
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='DEVFACTORY',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    onedir=True,
)
"@

$SpecContent | Out-File -FilePath (Join-Path $ScriptDir "portable.spec") -Encoding UTF8

# Build with PyInstaller
Write-Host "Building with PyInstaller..."
Push-Location $ScriptDir
try {
    & $VenvPython -m PyInstaller portable.spec --clean --workpath build_temp --distpath $OutputDir
    if ($LASTEXITCODE -ne 0) {
        Write-Error "PyInstaller build failed"
        exit 1
    }
} finally {
    Pop-Location
}

# The output is in $OutputDir\DEVFACTORY
$ExeDir = Join-Path $OutputDir "DEVFACTORY"
Write-Host "Built executable in: $ExeDir"
Write-Host "Main exe: $ExeDir\DEVFACTORY.exe"

# Run security check
Write-Host "Running security check..."
$SecretsScanScript = @"
import sys
from pathlib import Path
sys.path.insert(0, r'$($ProjectRoot)\backend')
from devfactory.utils.secrets_scan import scan_tree
findings = scan_tree(Path(r'$ExeDir'))
for f in findings:
    print(f'{f.path}:{f.kind}:{f.line}')
sys.exit(1 if findings else 0)
"@
$SecretsScanScript | Out-File -FilePath (Join-Path $ScriptDir "check_secrets.py") -Encoding UTF8
& $VenvPython (Join-Path $ScriptDir "check_secrets.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Security check failed"
    exit 1
}

Write-Host "=== Build complete ==="
Write-Host "Portable DEVFACTORY is at: $ExeDir"
Write-Host "Run: $ExeDir\DEVFACTORY.exe"

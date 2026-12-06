# Build script for DEVFACTORY Windows installer
# Downloads runtimes, stages the install, builds the installer

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$StageDir = Join-Path $ScriptDir "stage"
$DistDir = Join-Path $ScriptDir "dist"

# Clean previous builds
if (Test-Path $StageDir) { Remove-Item -Recurse -Force $StageDir }
if (Test-Path $DistDir) { Remove-Item -Recurse -Force $DistDir }
New-Item -ItemType Directory -Path $StageDir | Out-Null
New-Item -ItemType Directory -Path $DistDir | Out-Null

Write-Host "=== Stage 1: Download and verify runtimes ==="

# Runtime versions and checksums (SHA256)
# TODO: Get actual checksums and uncomment verification
$PythonVersion = "3.12.8"
$PythonUrl = "https://github.com/indygreg/python-build-standalone/releases/download/20241030/cpython-3.12.8+20241030-x86_64-pc-windows-msvc-shared-install_only.tar.gz"
$PythonSha256 = ""  # TODO: Get actual checksum

$GitVersion = "2.47.0"
$GitUrl = "https://github.com/git-for-windows/git/releases/download/v2.47.0.windows.1/PortableGit-2.47.0-64-bit.7z.exe"
$GitSha256 = ""  # TODO: Get actual checksum

$UvVersion = "0.5.0"
$UvUrl = "https://github.com/astral-sh/uv/releases/download/0.5.0/uv-x86_64-pc-windows-msvc.zip"
$UvSha256 = ""  # TODO: Get actual checksum

function Download-Verify($Url, $Sha256, $OutputPath) {
    Write-Host "Downloading $Url..."
    Invoke-WebRequest -Uri $Url -OutFile $OutputPath -UseBasicParsing

    if ($Sha256) {
        Write-Host "Verifying SHA256..."
        $actualHash = (Get-FileHash -Path $OutputPath -Algorithm SHA256).Hash.ToLower()
        if ($actualHash -ne $Sha256.ToLower()) {
            Write-Error "Checksum mismatch: expected $Sha256, got $actualHash"
            exit 1
        }
        Write-Host "Checksum OK"
    } else {
        Write-Host "Computing SHA256 (not configured for verification)..."
        $actualHash = (Get-FileHash -Path $OutputPath -Algorithm SHA256).Hash.ToLower()
        Write-Host "SHA256: $actualHash"
        Write-Host "Add this to the build script as: $Sha256 = `"$actualHash`""
    }
}

# Download runtimes
$DownloadsDir = Join-Path $ScriptDir "downloads"
New-Item -ItemType Directory -Path $DownloadsDir | Out-Null

$PythonTar = Join-Path $DownloadsDir "python.tar.gz"
Download-Verify $PythonUrl $PythonSha256 $PythonTar

$GitExe = Join-Path $DownloadsDir "git.7z.exe"
Download-Verify $GitUrl $GitSha256 $GitExe

$UvZip = Join-Path $DownloadsDir "uv.zip"
Download-Verify $UvUrl $UvSha256 $UvZip

Write-Host "=== Stage 2: Extract runtimes ==="

$RuntimeDir = Join-Path $StageDir "runtime"
New-Item -ItemType Directory -Path $RuntimeDir | Out-Null

# Extract Python
Write-Host "Extracting Python..."
$PythonExtractDir = Join-Path $DownloadsDir "python_extract"
New-Item -ItemType Directory -Path $PythonExtractDir | Out-Null
& tar -xzf $PythonTar -C $PythonExtractDir
# The extracted directory should be python/ or similar
$PythonSrc = Get-ChildItem -Path $PythonExtractDir -Directory | Select-Object -First 1
Move-Item -Path $PythonSrc.FullName -Destination (Join-Path $RuntimeDir "python")
Remove-Item -Recurse -Force $PythonExtractDir

# Extract Git
Write-Host "Extracting Git..."
$GitExtractDir = Join-Path $DownloadsDir "git_extract"
New-Item -ItemType Directory -Path $GitExtractDir | Out-Null
& $GitExe -y -o"$GitExtractDir"
# Move to runtime/git
Move-Item -Path (Join-Path $GitExtractDir "*") -Destination (Join-Path $RuntimeDir "git")
Remove-Item -Recurse -Force $GitExtractDir

# Extract uv
Write-Host "Extracting uv..."
$UvExtractDir = Join-Path $DownloadsDir "uv_extract"
New-Item -ItemType Directory -Path $UvExtractDir | Out-Null
Expand-Archive -Path $UvZip -DestinationPath $UvExtractDir
Move-Item -Path (Join-Path $UvExtractDir "uv.exe") -Destination (Join-Path $RuntimeDir "uv" "uv.exe")
Remove-Item -Recurse -Force $UvExtractDir

Write-Host "=== Stage 3: Set up Python environment ==="

$PythonExe = Join-Path $RuntimeDir "python\python.exe"
$VenvDir = Join-Path $RuntimeDir "venv"

Write-Host "Creating venv..."
& $PythonExe -m venv $VenvDir

$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$VenvPip = Join-Path $VenvDir "Scripts\pip.exe"

Write-Host "Installing devfactory with harbor..."
& $VenvPip install -e $ProjectRoot[harbor]
& $VenvPip install pystray pillow httpx

Write-Host "=== Stage 4: Build launcher with PyInstaller ==="

$LauncherSpec = Join-Path $ScriptDir "launcher.spec"
& $VenvPython -m PyInstaller --clean $LauncherSpec --workpath (Join-Path $ScriptDir "build_pyinstaller") --distpath $StageDir

Write-Host "=== Stage 5: Stage application files ==="

$AppDir = Join-Path $StageDir "app"
New-Item -ItemType Directory -Path $AppDir | Out-Null

# Copy backend package
Copy-Item -Path (Join-Path $ProjectRoot "backend\devfactory") -Destination (Join-Path $AppDir "backend\devfactory") -Recurse

# Copy prompts
Copy-Item -Path (Join-Path $ProjectRoot "prompts") -Destination (Join-Path $AppDir "prompts") -Recurse

# Copy golden
Copy-Item -Path (Join-Path $ProjectRoot "golden") -Destination (Join-Path $AppDir "golden") -Recurse

# Copy frontend dist
Copy-Item -Path (Join-Path $ProjectRoot "frontend\dist") -Destination (Join-Path $AppDir "frontend\dist") -Recurse

Write-Host "=== Stage 6: Security checks ==="

# Run secrets scan by copying the utils module to a temp location
$TempUtilsDir = Join-Path $DownloadsDir "devfactory_utils"
New-Item -ItemType Directory -Path $TempUtilsDir | Out-Null
Copy-Item -Path (Join-Path $ProjectRoot "backend\devfactory\utils") -Destination $TempUtilsDir -Recurse

$SecretsScanScript = @"
import sys
sys.path.insert(0, '$TempUtilsDir')
from utils.secrets_scan import scan_tree
findings = scan_tree('$StageDir')
for f in findings:
    print(f'{f.path}:{f.kind}:{f.line}')
sys.exit(1 if findings else 0)
"@
$SecretsScanScript | Out-File -FilePath (Join-Path $DownloadsDir "secrets_scan.py") -Encoding UTF8

Write-Host "Running secrets scan..."
& $VenvPython (Join-Path $DownloadsDir "secrets_scan.py")
if ($LASTEXITCODE -ne 0) {
    Write-Error "Secrets scan failed"
    exit 1
}

Write-Host "Checking for .env files..."
$envFiles = Get-ChildItem -Path $StageDir -Filter ".env" -Recurse -ErrorAction SilentlyContinue
if ($envFiles) {
    Write-Error "Found .env files in staged tree:"
    $envFiles | ForEach-Object { Write-Host "  $($_.FullName)" }
    exit 1
}
Write-Host "No .env files found"

Write-Host "=== Stage 7: Build installer with Inno Setup ==="

$InnoScript = Join-Path $ScriptDir "installer.iss"
$InnoSetupExe = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $InnoSetupExe)) {
    $InnoSetupExe = "C:\Program Files\Inno Setup 6\ISCC.exe"
}

if (-not (Test-Path $InnoSetupExe)) {
    Write-Error "Inno Setup not found. Please install from https://jrsoftware.org/isdl.php"
    exit 1
}

& $InnoSetupExe $InnoScript
if ($LASTEXITCODE -ne 0) {
    Write-Error "Inno Setup build failed"
    exit 1
}

Write-Host "=== Stage 8: Print checksums ==="

$InstallerPath = Join-Path $DistDir "DEVFACTORY-Setup.exe"
if (Test-Path $InstallerPath) {
    $checksum = (Get-FileHash -Path $InstallerPath -Algorithm SHA256).Hash
    $size = (Get-Item $InstallerPath).Length / 1MB
    Write-Host "Installer: $InstallerPath"
    Write-Host "SHA256: $checksum"
    Write-Host "Size: $([math]::Round($size, 2)) MB"
} else {
    Write-Error "Installer not found at $InstallerPath"
    exit 1
}

Write-Host "=== Build complete ==="

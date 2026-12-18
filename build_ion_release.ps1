# Build Ion installers: Windows MSI (Advanced Installer) + Android APK.
# Same pipeline as Hesabix Arc, scoped to the ion/ Flutter app.
#
# Examples:
#   .\build_ion_release.ps1
#   .\build_ion_release.ps1 -SkipWindows
#   .\build_ion_release.ps1 -SkipAndroid
#   .\build_ion_release.ps1 -Publish

param(
    [string]$ApiBaseUrl = "https://hsxn.hesabix.ir",
    [switch]$SkipWindows,
    [switch]$SkipAndroid,
    [switch]$SkipInstaller,
    [switch]$Clean,
    [switch]$Publish,
    [switch]$ForceAsset,
    [switch]$Help
)

$ErrorActionPreference = "Stop"

$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$REPO_ROOT = $SCRIPT_DIR
$ION_DIR = Join-Path $REPO_ROOT "ion"

function Write-Usage {
    Write-Host @"
Usage: .\build_ion_release.ps1 [options]

Builds Ion Windows MSI and Android APK from ion/pubspec.yaml.

Options:
  -ApiBaseUrl URL   API base URL (default: https://hsxn.hesabix.ir)
  -SkipWindows      Skip Flutter Windows + MSI
  -SkipAndroid      Skip Flutter Android APK
  -SkipInstaller    Build Flutter Windows only; skip Advanced Installer MSI
  -Clean            Clean Flutter build dirs first
  -Publish          Upload both artifacts to Forgejo after build
  -ForceAsset       Replace existing Forgejo assets on the same tag
  -Help             Show help
"@
}

if ($Help) {
    Write-Usage
    exit 0
}

if (-not (Test-Path -LiteralPath (Join-Path $ION_DIR "pubspec.yaml"))) {
    throw "Ion project not found: $ION_DIR"
}

function Get-PubspecVersionName {
    param([string]$Path)
    $line = Get-Content -LiteralPath $Path -ErrorAction Stop |
        Where-Object { $_ -match '^\s*version:\s*' } |
        Select-Object -First 1
    if (-not $line) { throw "No version: line in $Path" }
    if ($line -match '^\s*version:\s*([^\s#]+)') {
        $full = $Matches[1].Trim().Trim(([char[]]@(34, 39)))
        return ($full -split '\+', 2)[0].Trim()
    }
    throw "Could not parse version from $Path"
}

$VERSION = Get-PubspecVersionName -Path (Join-Path $ION_DIR "pubspec.yaml")
$MsiOutDir = Join-Path $REPO_ROOT "installer\windows\dist"
$ApkOutDir = Join-Path $REPO_ROOT "installer\android\dist"
$MsiPath = Join-Path $MsiOutDir "ion-windows.$VERSION.msi"
$ApkPath = Join-Path $ApkOutDir "ion-android.$VERSION.apk"

Write-Host ""
Write-Host "Ion release build $VERSION"
Write-Host "Project: $ION_DIR"
Write-Host ""

if (-not $SkipWindows) {
    $winArgs = @{
        Project    = "ion"
        Mode       = "release"
        ApiBaseUrl = $ApiBaseUrl
    }
    if ($Clean) { $winArgs["Clean"] = $true }
    Write-Host "[step] Building Ion Windows..." -ForegroundColor Cyan
    & (Join-Path $REPO_ROOT "build_windows.ps1") @winArgs
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        throw "Windows Flutter build failed (exit $LASTEXITCODE)"
    }

    if (-not $SkipInstaller) {
        Write-Host "[step] Building Ion Windows MSI..." -ForegroundColor Cyan
        & (Join-Path $REPO_ROOT "build_windows_installer.ps1") `
            -ProjectRoot $ION_DIR `
            -ProductName "Ion" `
            -Manufacturer "Hesabix" `
            -ExeName "ion.exe" `
            -AipPath (Join-Path $REPO_ROOT "installer\windows\ion.aip") `
            -OutDir $MsiOutDir `
            -AssetPrefix "ion-windows"
        if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
            throw "Windows MSI build failed (exit $LASTEXITCODE)"
        }
    }
}

if (-not $SkipAndroid) {
    Write-Host "[step] Building Ion Android APK..." -ForegroundColor Cyan
    Push-Location -LiteralPath $ION_DIR
    try {
        if ($Clean) {
            & flutter clean
        }
        & flutter pub get
        if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
            throw "flutter pub get failed (exit $LASTEXITCODE)"
        }
        & flutter build apk --release --dart-define="API_BASE_URL=$ApiBaseUrl"
        if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
            throw "Android APK build failed (exit $LASTEXITCODE)"
        }
    } finally {
        Pop-Location
    }

    $builtApk = Join-Path $ION_DIR "build\app\outputs\flutter-apk\app-release.apk"
    if (-not (Test-Path -LiteralPath $builtApk)) {
        throw "APK not found: $builtApk"
    }
    New-Item -ItemType Directory -Force -Path $ApkOutDir | Out-Null
    Copy-Item -LiteralPath $builtApk -Destination $ApkPath -Force
    $apkMb = [math]::Round(((Get-Item -LiteralPath $ApkPath).Length / 1MB), 1)
    Write-Host "[ok] APK ready: $ApkPath ($apkMb MB)" -ForegroundColor Green
}

Write-Host ""
Write-Host "Artifacts:"
if (-not $SkipWindows -and -not $SkipInstaller -and (Test-Path -LiteralPath $MsiPath)) {
    Write-Host "  MSI: $MsiPath"
}
if (-not $SkipAndroid -and (Test-Path -LiteralPath $ApkPath)) {
    Write-Host "  APK: $ApkPath"
}

if ($Publish) {
    Write-Host "[step] Publishing Ion release to Forgejo..." -ForegroundColor Cyan
    $pubArgs = @{
        Version = $VERSION
    }
    if ($ForceAsset) { $pubArgs["ForceAsset"] = $true }
    if (Test-Path -LiteralPath $MsiPath) { $pubArgs["MsiPath"] = $MsiPath }
    if (Test-Path -LiteralPath $ApkPath) { $pubArgs["ApkPath"] = $ApkPath }
    & (Join-Path $REPO_ROOT "release_ion_forgejo.ps1") @pubArgs
    if ($null -ne $LASTEXITCODE -and $LASTEXITCODE -ne 0) {
        throw "Forgejo publish failed (exit $LASTEXITCODE)"
    }
}

Write-Host "[ok] Ion release build done." -ForegroundColor Green

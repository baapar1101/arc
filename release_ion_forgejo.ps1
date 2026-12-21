# Publish Ion Windows MSI + Android APK as a Forgejo release.
#
# Ion releases live on hesabix/ion so they do not replace hesabix/arc
# /releases/latest (Hesabix auto-update). Source stays in the Arc git repo.
#
# Tag:  <version> from ion/pubspec.yaml  (e.g. 0.1.0)
# Assets:
#   ion-windows.<version>.msi
#   ion-android.<version>.apk
#
# Auth:
#   $env:FORGEJO_TOKEN = '...'
#   or $env:FORGEJO_USER / $env:FORGEJO_PASSWORD
#
# Examples:
#   .\release_ion_forgejo.ps1
#   .\release_ion_forgejo.ps1 -ForceAsset
#   .\release_ion_forgejo.ps1 -DryRun

param(
    [string]$MsiPath = "",
    [string]$ApkPath = "",
    [string]$PubspecPath = "",
    [string]$Version = "",
    [string]$Body = "",
    [string]$BodyFile = "",
    [string]$User = $env:FORGEJO_USER,
    [string]$Password = $env:FORGEJO_PASSWORD,
    [string]$Token = $env:FORGEJO_TOKEN,
    [string]$ApiBase = $(if ($env:FORGEJO_API_BASE) { $env:FORGEJO_API_BASE } else { "https://source.hesabix.ir/api/v1" }),
    [string]$Owner = $(if ($env:ION_FORGEJO_OWNER) { $env:ION_FORGEJO_OWNER } elseif ($env:FORGEJO_OWNER) { $env:FORGEJO_OWNER } else { "hesabix" }),
    [string]$Repo = $(if ($env:ION_FORGEJO_REPO) { $env:ION_FORGEJO_REPO } else { "ion" }),
    [string]$Target = $(if ($env:FORGEJO_TARGET) { $env:FORGEJO_TARGET } else { "master" }),
    [switch]$CreateRepo,
    [switch]$ForceAsset,
    [switch]$DryRun,
    [switch]$Help
)

$ErrorActionPreference = "Stop"
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
} catch {
}

$SCRIPT_DIR = Split-Path -Parent $MyInvocation.MyCommand.Path
$REPO_ROOT = $SCRIPT_DIR
$DEFAULT_PUBSPEC = Join-Path $REPO_ROOT "ion\pubspec.yaml"
$DEFAULT_MSI_DIR = Join-Path $REPO_ROOT "installer\windows\dist"
$DEFAULT_APK_DIR = Join-Path $REPO_ROOT "installer\android\dist"

function Write-Usage {
    Write-Host @"
Usage: .\release_ion_forgejo.ps1 [options]

Creates/updates the Ion Forgejo release and uploads Windows MSI + Android APK.

Options:
  -MsiPath PATH       MSI file (default: installer\windows\dist\ion-windows.<ver>.msi)
  -ApkPath PATH       APK file (default: installer\android\dist\ion-android.<ver>.apk)
  -PubspecPath PATH   ion/pubspec.yaml
  -Version VER        Override version/tag
  -Body TEXT          Release notes (used only when creating a new release)
  -BodyFile PATH      Read release notes from file
  -CreateRepo         Create hesabix/ion if it does not exist
  -ForceAsset         Replace existing Ion assets on the same tag
  -DryRun             Print actions only
  -Help               Show help
"@
}

if ($Help) {
    Write-Usage
    exit 0
}

function Get-PubspecVersionName {
    param([string]$Path)
    $line = Get-Content -LiteralPath $Path -ErrorAction Stop |
        Where-Object { $_ -match '^\s*version:\s*' } |
        Select-Object -First 1
    if (-not $line) { throw "No version: line in $Path" }
    if ($line -match '^\s*version:\s*([^\s#]+)') {
        $full = $Matches[1].Trim().Trim(([char[]]@(34, 39)))
        $name = ($full -split '\+', 2)[0].Trim()
        $parts = $name -split '\.'
        if ($parts.Count -ne 3 -or ($parts | Where-Object { $_ -notmatch '^\d+$' })) {
            throw "versionName must be MAJOR.MINOR.PATCH, got: $name"
        }
        return $name
    }
    throw "Could not parse version from $Path"
}

function Get-AuthHeaders {
    if ($User -and $Password) {
        $pair = "{0}:{1}" -f $User, $Password
        $bytes = [System.Text.Encoding]::ASCII.GetBytes($pair)
        $b64 = [Convert]::ToBase64String($bytes)
        return @{ Authorization = "Basic $b64" }
    }
    if ($Token) {
        return @{ Authorization = "token $Token" }
    }
    throw "Auth required: set FORGEJO_TOKEN or FORGEJO_USER+FORGEJO_PASSWORD"
}

if (-not $PubspecPath) { $PubspecPath = $DEFAULT_PUBSPEC }
if (-not $Version) {
    if (-not (Test-Path -LiteralPath $PubspecPath)) {
        throw "pubspec not found: $PubspecPath"
    }
    $Version = Get-PubspecVersionName -Path $PubspecPath
}

$MsiAsset = "ion-windows.$Version.msi"
$ApkAsset = "ion-android.$Version.apk"

if (-not $MsiPath) { $MsiPath = Join-Path $DEFAULT_MSI_DIR $MsiAsset }
if (-not $ApkPath) { $ApkPath = Join-Path $DEFAULT_APK_DIR $ApkAsset }

$uploads = @()
if (Test-Path -LiteralPath $MsiPath) {
    $uploads += @{ Name = $MsiAsset; Path = (Resolve-Path -LiteralPath $MsiPath).Path }
} else {
    Write-Host "WARN: MSI not found: $MsiPath"
}
if (Test-Path -LiteralPath $ApkPath) {
    $uploads += @{ Name = $ApkAsset; Path = (Resolve-Path -LiteralPath $ApkPath).Path }
} else {
    Write-Host "WARN: APK not found: $ApkPath"
}
if ($uploads.Count -eq 0) {
    throw "No Ion artifacts to upload. Run .\build_ion_release.ps1 first."
}

if ($BodyFile) {
    if (-not (Test-Path -LiteralPath $BodyFile)) { throw "body file not found: $BodyFile" }
    $Body = Get-Content -LiteralPath $BodyFile -Raw -Encoding UTF8
}
if (-not $Body) {
    $Body = @"
- انتشار نسخه Ion $Version
- بسته نصب ویندوز (MSI) و اندروید (APK)
"@
}

$headers = Get-AuthHeaders
$headers["Accept"] = "application/json"

Write-Host "INFO: Version (tag): $Version"
Write-Host "INFO: Repo:          $Owner/$Repo @ $Target"
Write-Host "INFO: API:           $ApiBase"
foreach ($u in $uploads) {
    Write-Host ("INFO: Asset:         {0} ({1})" -f $u.Name, $u.Path)
}

if ($DryRun) {
    Write-Host "INFO: Dry-run only - no release will be created/updated."
    exit 0
}

function Invoke-ForgejoJson {
    param(
        [string]$Method,
        [string]$Url,
        [hashtable]$ExtraHeaders = @{},
        [string]$BodyJson = $null,
        [int]$TimeoutSec = 60
    )
    $h = @{}
    foreach ($k in $headers.Keys) { $h[$k] = $headers[$k] }
    foreach ($k in $ExtraHeaders.Keys) { $h[$k] = $ExtraHeaders[$k] }

    $params = @{
        Method     = $Method
        Uri        = $Url
        Headers    = $h
        TimeoutSec = $TimeoutSec
    }
    if ($BodyJson) {
        # Windows PowerShell otherwise posts JSON as the console code page and
        # Persian release notes land in Forgejo as "????".
        $utf8 = New-Object System.Text.UTF8Encoding $false
        $params["Body"] = $utf8.GetBytes($BodyJson)
        $h["Content-Type"] = "application/json; charset=utf-8"
    }

    try {
        return Invoke-RestMethod @params
    } catch {
        $resp = $_.Exception.Response
        if ($resp -and [int]$resp.StatusCode -eq 404) {
            return $null
        }
        throw
    }
}

$repoInfo = Invoke-ForgejoJson -Method GET -Url "$ApiBase/repos/$Owner/$Repo"
if ($null -eq $repoInfo) {
    if (-not $CreateRepo) {
        throw "Repo $Owner/$Repo not found. Re-run with -CreateRepo to create it, or set ION_FORGEJO_REPO."
    }
    Write-Host "INFO: Creating repository $Owner/$Repo ..."
    $repoPayload = @{
        name        = $Repo
        description = "Ion, the next Hesabix app on Arc. Source lives in hesabix/arc (ion/)."
        private     = $false
        auto_init   = $true
        readme      = "Default"
    } | ConvertTo-Json -Compress
    $createdRepo = $null
    foreach ($createUrl in @(
            "$ApiBase/orgs/$Owner/repos",
            "$ApiBase/user/repos"
        )) {
        try {
            $createdRepo = Invoke-RestMethod -Method POST -Uri $createUrl -Headers $headers `
                -Body $repoPayload -ContentType "application/json; charset=utf-8"
            break
        } catch {
            Write-Host ("WARN: Create via {0} failed: {1}" -f $createUrl, $_.Exception.Message)
        }
    }
    if (-not $createdRepo) {
        throw "Failed to create $Owner/$Repo"
    }
    Write-Host ("INFO: Created {0}" -f $createdRepo.html_url)
}

$tagUrl = "$ApiBase/repos/$Owner/$Repo/releases/tags/$Version"
$existing = Invoke-ForgejoJson -Method GET -Url $tagUrl
$releaseId = $null
if ($null -ne $existing -and $null -ne $existing.id -and "$($existing.id)" -ne "") {
    $releaseId = $existing.id
    Write-Host ("INFO: Release {0} already exists (id={1}) - attaching assets." -f $Version, $releaseId)
} else {
    Write-Host "INFO: Creating release $Version..."
    $payload = @{
        tag_name         = $Version
        target_commitish = $Target
        name             = "Ion $Version"
        body             = $Body
        draft            = $false
        prerelease       = $false
    } | ConvertTo-Json -Compress -Depth 5
    $created = Invoke-ForgejoJson -Method POST -Url "$ApiBase/repos/$Owner/$Repo/releases" -BodyJson $payload
    if (-not $created -or -not $created.id) {
        # hesabix/ion may be an empty independent repo without the Arc master branch.
        Write-Host "WARN: Create with target $Target failed; retrying without target_commitish."
        $payload2 = @{
            tag_name   = $Version
            name       = "Ion $Version"
            body       = $Body
            draft      = $false
            prerelease = $false
        } | ConvertTo-Json -Compress -Depth 5
        $created = Invoke-ForgejoJson -Method POST -Url "$ApiBase/repos/$Owner/$Repo/releases" -BodyJson $payload2
    }
    if (-not $created.id) { throw "Failed to create release: $($created | ConvertTo-Json -Compress)" }
    $releaseId = $created.id
    Write-Host ("INFO: Release id={0} {1}" -f $releaseId, $created.html_url)
}

if ($Body -and $releaseId) {
    $notesPayload = @{
        name = "Ion $Version"
        body = $Body
    } | ConvertTo-Json -Compress -Depth 5
    $updated = Invoke-ForgejoJson -Method PATCH -Url "$ApiBase/repos/$Owner/$Repo/releases/$releaseId" -BodyJson $notesPayload
    if ($updated) {
        Write-Host "INFO: Release notes updated."
    }
}

foreach ($u in $uploads) {
    $existing = Invoke-ForgejoJson -Method GET -Url $tagUrl
    $dups = @($existing.assets | Where-Object { $_.name -eq $u.Name })
    if ($dups.Count -gt 0) {
        if (-not $ForceAsset) {
            throw "Asset $($u.Name) already exists on release $Version. Use -ForceAsset to replace."
        }
        foreach ($a in $dups) {
            Write-Host "WARN: Deleting existing asset $($a.name) (id=$($a.id))"
            foreach ($delUri in @(
                    "$ApiBase/repos/$Owner/$Repo/releases/$releaseId/assets/$($a.id)",
                    "$ApiBase/repos/$Owner/$Repo/releases/assets/$($a.id)"
                )) {
                try {
                    $null = Invoke-WebRequest -Method DELETE -Uri $delUri -Headers $headers -UseBasicParsing
                    break
                } catch {
                    Write-Host ("WARN: Delete via {0} failed." -f $delUri)
                }
            }
        }
    }

    Write-Host "INFO: Uploading $($u.Name)..."
    $uploadUrl = "$ApiBase/repos/$Owner/$Repo/releases/$releaseId/assets?name=$($u.Name)"
    $uploaded = $null
    $curl = Get-Command curl.exe -ErrorAction SilentlyContinue
    if ($curl) {
        $tmpOut = Join-Path $env:TEMP ("ion-release-upload-" + [guid]::NewGuid().ToString("N") + ".json")
        $curlArgs = @(
            "-sS", "-X", "POST",
            "-H", "Content-Type: application/octet-stream",
            "--data-binary", "@$($u.Path)",
            "-o", $tmpOut,
            "-w", "%{http_code}",
            "--max-time", "900",
            $uploadUrl
        )
        if ($Token) {
            $curlArgs = @("-H", "Authorization: token $Token") + $curlArgs
        } elseif ($User -and $Password) {
            $curlArgs = @("-u", "${User}:${Password}") + $curlArgs
        }
        $httpCode = & $curl.Source @curlArgs
        if ($httpCode -notmatch '^20\d$') {
            $bodyPreview = ""
            if (Test-Path -LiteralPath $tmpOut) {
                $bodyPreview = (Get-Content -LiteralPath $tmpOut -Raw -ErrorAction SilentlyContinue)
                if ($bodyPreview.Length -gt 400) { $bodyPreview = $bodyPreview.Substring(0, 400) }
            }
            throw "Upload failed for $($u.Name) HTTP $httpCode $bodyPreview"
        }
        $uploaded = Get-Content -LiteralPath $tmpOut -Raw | ConvertFrom-Json
        Remove-Item -LiteralPath $tmpOut -ErrorAction SilentlyContinue
    } else {
        $uploadHeaders = @{
            Authorization  = $headers.Authorization
            "Content-Type" = "application/octet-stream"
        }
        $uploaded = Invoke-RestMethod -Method POST -Uri $uploadUrl -Headers $uploadHeaders -InFile $u.Path -TimeoutSec 900
    }
    if (-not $uploaded.id) {
        throw "Upload failed for $($u.Name): $($uploaded | ConvertTo-Json -Compress)"
    }
    Write-Host "INFO: Asset uploaded: $($uploaded.name) size=$($uploaded.size)"
    Write-Host "INFO: Download: $($uploaded.browser_download_url)"
}

$latest = Invoke-RestMethod -Method GET -Uri "$ApiBase/repos/$Owner/$Repo/releases/latest" -Headers $headers
Write-Host "INFO: Latest Ion release is now: $($latest.tag_name)"
foreach ($a in @($latest.assets)) {
    Write-Host "INFO:  - $($a.name) $($a.browser_download_url)"
}
Write-Host "INFO: Done."

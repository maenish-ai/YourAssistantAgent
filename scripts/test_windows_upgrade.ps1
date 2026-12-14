# Build the pinned 5.2.0 checkout and upgrade its installation to the verified 6.0.0 artifact.
#requires -Version 7.0
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if (-not $IsWindows -or $env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_OS -ne 'Windows' -or
    $env:YAA_RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    ($env:RUNNER_ENVIRONMENT -and $env:RUNNER_ENVIRONMENT -ne 'github-hosted') -or
    -not [IO.Path]::IsPathFullyQualified($env:RUNNER_TEMP)) {
    throw 'Installation checks require an ephemeral GitHub-hosted Windows runner.'
}

function Invoke-CheckedProcess {
    param([string]$File, [string]$Arguments, [int]$TimeoutSeconds, [string]$ProbeSource,
          [string]$WorkingDirectory = $env:RUNNER_TEMP)
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $File
    $start.Arguments = $Arguments
    $start.UseShellExecute = $false
    $start.WorkingDirectory = $WorkingDirectory
    if ($ProbeSource) {
        # Keep source imports out of the packaged application and profile data out of CI logs.
        $start.Environment['PYTHONPATH'] = (Resolve-Path -LiteralPath $ProbeSource).Path
        $start.RedirectStandardOutput = $true
        $start.RedirectStandardError = $true
    }
    $process = [Diagnostics.Process]::Start($start)
    try {
        if ($ProbeSource) {
            $outDrain = $process.StandardOutput.BaseStream.CopyToAsync([IO.Stream]::Null)
            $errDrain = $process.StandardError.BaseStream.CopyToAsync([IO.Stream]::Null)
        }
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            $process.Kill($true)
            throw "Timeout after $TimeoutSeconds seconds running $File $Arguments"
        }
        if ($process.ExitCode -ne 0) {
            throw "Exit code $($process.ExitCode) running $File $Arguments"
        }
        Write-Host "Passed $(Split-Path -Leaf $File) $Arguments"
    } finally {
        $process.Dispose()
    }
}

$download = Join-Path $env:RUNNER_TEMP 'verify-installer'
$setups = @(Get-ChildItem -LiteralPath $download -Recurse -File -Filter '*.exe')
if ($setups.Count -ne 1 -or $setups[0].Name -ne 'YourAssistantAgent-Windows-Setup-v6.0.0.exe') {
    throw 'Expected exactly one downloaded Windows Setup executable.'
}
$expected = $env:YAA_APP_SHA
$setupHash = $env:YAA_SETUP_SHA
if ($expected -notmatch '^[0-9a-f]{64}$' -or $setupHash -notmatch '^[0-9a-f]{64}$') {
    throw 'Missing or invalid build digests.'
}
$installDir = Join-Path $env:RUNNER_TEMP ("YAA upgrade " + [guid]::NewGuid().ToString('N'))
$installed = Join-Path $installDir 'YourAssistantAgent.exe'
$uninstaller = Join-Path $installDir 'unins000.exe'
$desktopIcon = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Your Assistant Agent.lnk'
if ((Test-Path -LiteralPath $installDir) -or (Test-Path -LiteralPath $desktopIcon)) {
    throw 'Expected a clean runner with a fresh installation path and no desktop shortcut.'
}
$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RESTARTEXITCODE=3010'
$installArgs = $silent + ' /SP- /NOICONS /MERGETASKS="!desktopicon" /DIR="' + $installDir + '"'
$python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source
$probe = (Get-Item -LiteralPath (Join-Path $PSScriptRoot 'windows_upgrade_probe.py')).FullName

$legacy = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\legacy')).Path
$pin = '001415df844579bb4a8e5e4365745ae475480396'
$head = git -C $legacy rev-parse HEAD
if ($LASTEXITCODE -ne 0 -or $head -ne $pin) {
    throw 'Unexpected legacy checkout revision.'
}
$changes = git -C $legacy status --porcelain --untracked-files=all
if ($LASTEXITCODE -ne 0 -or $changes) {
    throw 'Legacy checkout must be clean before building.'
}
$legacySetup = Join-Path $legacy 'output\YourAssistantAgent-Windows-Setup-v5.2.0.exe'
$legacyApp = Join-Path $legacy 'dist\YourAssistantAgent\YourAssistantAgent.exe'
if ((Test-Path -LiteralPath $legacySetup) -or (Test-Path -LiteralPath $legacyApp)) {
    throw 'Expected a clean legacy build directory.'
}
$iscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
Invoke-CheckedProcess $python '-m PyInstaller --noconfirm --clean build_app.spec' 540 -WorkingDirectory $legacy
Invoke-CheckedProcess $iscc 'installer\YourAssistantAgent.iss' 180 -WorkingDirectory $legacy
$legacyHash = (Get-FileHash -LiteralPath $legacyApp -Algorithm SHA256).Hash
if ($legacyHash -eq $expected) {
    throw 'Expected distinct legacy and current application binaries.'
}

function Invoke-VerifiedInstall {
    param([string]$Setup, [string]$AppHash)
    # PrepareToInstall calls taskkill by image name even for a silent installation.
    if (Get-Process | Where-Object { $_.ProcessName -eq 'YourAssistantAgent' }) {
        throw 'Refusing to install while YourAssistantAgent is running.'
    }
    Invoke-CheckedProcess $Setup $installArgs 150
    if ((Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash -ne $AppHash) {
        throw 'Installed executable SHA-256 differs from the packaged build.'
    }
    Write-Host "Installed executable SHA-256 $AppHash"
    if (Test-Path -LiteralPath $desktopIcon) {
        throw 'Silent install unexpectedly created a desktop shortcut.'
    }
}

try {
    Write-Host "Testing legacy 5.2.0 from $pin"
    Invoke-VerifiedInstall $legacySetup $legacyHash
    Invoke-CheckedProcess $python ('"' + $probe + '" seed') 60 -ProbeSource (Join-Path $legacy 'src')

    Write-Host 'Upgrading the same installation to 6.0.0.'
    $currentSetup = $setups[0].FullName
    if ((Get-FileHash -LiteralPath $currentSetup -Algorithm SHA256).Hash -ne $setupHash) {
        throw 'Downloaded setup digest differs from the verified build.'
    }
    Invoke-VerifiedInstall $currentSetup $expected
    Invoke-CheckedProcess $installed '--self-test' 60
    Invoke-CheckedProcess $python ('"' + $probe + '" verify') 60 -ProbeSource (Join-Path $PSScriptRoot '..\src')
    Write-Host 'Verified profile migration from 5.2.0 to 6.0.0.'
} finally {
    if (Test-Path -LiteralPath $uninstaller -PathType Leaf) {
        Invoke-CheckedProcess $uninstaller $silent 120
    }
}
# Inno Setup may finish deleting its bootstrap executable after the process exits.
for ($i = 0; $i -lt 30 -and (Test-Path -LiteralPath $installDir); $i++) {
    Start-Sleep -Seconds 1
}
if (Test-Path -LiteralPath $installDir) {
    throw 'Silent uninstall left the application directory behind.'
}
Write-Host 'Verified removal of the installed application.'

# Run only after verify_uploaded_artifact.py on a fresh GitHub-hosted Windows runner.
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
    param([string]$File, [string]$Arguments, [int]$TimeoutSeconds)
    $start = [Diagnostics.ProcessStartInfo]::new()
    $start.FileName = $File
    $start.Arguments = $Arguments
    $start.UseShellExecute = $false
    $start.WorkingDirectory = $env:RUNNER_TEMP
    $process = [Diagnostics.Process]::Start($start)
    try {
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
if ($setups.Count -ne 1 -or $setups[0].Name -notlike 'YourAssistantAgent-Windows-Setup-v*.exe') {
    throw 'Expected exactly one downloaded Windows Setup executable.'
}
$dist = Join-Path $PSScriptRoot '..\dist\YourAssistantAgent\YourAssistantAgent.exe'
$expected = (Get-FileHash -LiteralPath $dist -Algorithm SHA256).Hash
$installDir = Join-Path $env:RUNNER_TEMP ("YAA installed " + [guid]::NewGuid().ToString('N'))
$installed = Join-Path $installDir 'YourAssistantAgent.exe'
$uninstaller = Join-Path $installDir 'unins000.exe'
$desktopIcon = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Your Assistant Agent.lnk'
if ((Test-Path -LiteralPath $installDir) -or (Test-Path -LiteralPath $desktopIcon)) {
    throw 'Expected a clean runner with a fresh installation path and no desktop shortcut.'
}
# PrepareToInstall calls taskkill by image name even for a silent installation.
if (Get-Process | Where-Object { $_.ProcessName -eq 'YourAssistantAgent' }) {
    throw 'Refusing to install while YourAssistantAgent is running.'
}

$silent = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /RESTARTEXITCODE=3010'
$installArgs = $silent + ' /SP- /NOICONS /MERGETASKS="!desktopicon" /DIR="' + $installDir + '"'
try {
    Invoke-CheckedProcess ($setups[0].FullName) $installArgs 150
    if ((Get-FileHash -LiteralPath $installed -Algorithm SHA256).Hash -ne $expected) {
        throw 'Installed executable SHA-256 differs from the packaged build.'
    }
    Write-Host "Installed executable SHA-256 $expected"
    if (Test-Path -LiteralPath $desktopIcon) {
        throw 'Silent install unexpectedly created a desktop shortcut.'
    }
    Invoke-CheckedProcess $installed '--self-test' 60
    Invoke-CheckedProcess $installed '--self-test-reminder-recovery' 90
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

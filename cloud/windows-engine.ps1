param(
    [ValidateSet("setup","create","owner","resume","receive","recover","local","offline-ad","test-ad")]
    [string]$Mode = "create",
    [string]$Address = "127.0.0.1",
    [string]$Job,
    [switch]$ShowQR
)
$ErrorActionPreference = "Stop"
$pairOptions = @()
if ($ShowQR) { $pairOptions += "--qr" }
Set-Location -LiteralPath $PSScriptRoot
$root = Join-Path $env:LOCALAPPDATA "MaenishDemand"
$python = Join-Path $root "runtime\Scripts\python.exe"
$tools = Join-Path $root "tools"
$env:CONTENT_MODEL = Join-Path $tools "safety.onnx"
$env:SCENE_MODEL = Join-Path $tools "scene.onnx"
$env:MAENISH_FONT = Join-Path $tools "NotoNaskhArabic-Bold.ttf"
$env:PYTHONUTF8 = "1"

function Get-CheckedDependency([string]$Url,[string]$Path,[string]$Expected) {
    if ((Test-Path -LiteralPath $Path) -and (Get-FileHash -LiteralPath $Path).Hash -eq $Expected) { return }
    $pending = "$Path.$([guid]::NewGuid()).part"
    try {
        curl.exe --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 600 -o $pending $Url
        if ($LASTEXITCODE -or (Get-FileHash -LiteralPath $pending).Hash -ne $Expected) { throw "Dependency checksum failed for $Path" }
        Move-Item -LiteralPath $pending -Destination $Path -Force
    } finally {
        if (Test-Path -LiteralPath $pending) { Remove-Item -LiteralPath $pending }
    }
}

if ($Mode -eq "setup") {
    py -3.12 -c "import owner_runtime; owner_runtime.directory()"
    if ($LASTEXITCODE) { throw "Python 3.12 and a private local profile are required." }
    New-Item -ItemType Directory -Path $tools -Force | Out-Null
    py -3.12 -m venv "$root\runtime"
    if ($LASTEXITCODE) { throw "Could not create the personal environment." }
    & $python -m pip install --only-binary=:all: -r requirements-images.txt -r requirements-calculator.txt
    if ($LASTEXITCODE) { throw "Could not install the engine packages." }
    Get-CheckedDependency 'https://huggingface.co/AdamCodd/vit-base-nsfw-detector/resolve/8587de998f441aac03fdd57a85d2e4cb808c7d64/onnx/model_int8.onnx' $env:CONTENT_MODEL 'd25aa73fe1eec78459e35ff911e2af98f652ee919b48d9c54316c86d5ff435fa'
    Get-CheckedDependency 'https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/6b7c523703ae26e39be4b03774966f8571c7f523/onnx/model_quantized.onnx' $env:SCENE_MODEL '0898a3facfdb27f0a041e57649b4989cfd094e4a0040d6ae75ed69917dfc7328'
    Get-CheckedDependency 'https://raw.githubusercontent.com/notofonts/noto-fonts/main/hinted/ttf/NotoNaskhArabic/NotoNaskhArabic-Bold.ttf' $env:MAENISH_FONT '7432f2350487d9f784b47a24526d9fc48f2712bb6c2ff602898b104b0c26ee80'
    Get-CheckedDependency 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' "$tools\ffmpeg.zip" 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
    Expand-Archive -LiteralPath "$tools\ffmpeg.zip" -DestinationPath $tools -Force
}
if (!(Test-Path -LiteralPath $python)) { throw "Run setup first." }
$env:Path = "$tools\ffmpeg-9.1-essentials_build\bin;$env:Path"
if (!(Get-Command openssl.exe -ErrorAction SilentlyContinue)) {
    $env:Path += ";$env:ProgramFiles\Git\usr\bin"
}
if ($Mode -eq "setup") {
    foreach ($app in @("openssl.exe","java.exe","ffmpeg.exe","ffprobe.exe")) { Get-Command $app | Select-Object Source }
    & $python -c "import content_filter,scene_check; content_filter.session(); scene_check.session()"
    if ($LASTEXITCODE) { throw "Model self-test failed." }
    & $python -c "import image_service as media; error = media.preflight(True); raise SystemExit(media.failure_message(error) if error else 0)"
    if ($LASTEXITCODE) { throw "Media preflight failed." }
    & $python -m unittest test_owner_runtime
} elseif ($Mode -eq "offline-ad") {
    & $python on_demand.py --offline-ad
} elseif ($Mode -eq "local") {
    & $python on_demand.py
} elseif ($Mode -eq "owner") {
    & $python owner_session.py --bind $Address @pairOptions
} elseif ($Mode -eq "resume") {
    if (!$Job) { throw "Supply -Job with the pending UUID." }
    & $python create_once.py --resume $Job --bind $Address @pairOptions
} elseif ($Mode -in @("receive","recover")) {
    if ($Mode -eq "recover") { $pairOptions += "--recover" }
    if (!$Job) { throw "Supply -Job with the UUID of a completed result." }
    & $python receive_once.py $Job --bind $Address @pairOptions
} elseif ($Mode -eq "test-ad") {
    if ($env:GITHUB_ACTIONS -ne "true") { throw "CI only" }
    & $python ci_live_images.py windows-campaign
} else {
    & $python create_once.py --bind $Address @pairOptions
}
if ($LASTEXITCODE) { throw "Engine exited with code $LASTEXITCODE" }

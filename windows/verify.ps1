$ErrorActionPreference = 'Stop'
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /define:CI_TEST /codepage:65001 /target:winexe /out:Verify.exe /reference:System.Net.Http.dll /reference:System.Web.Extensions.dll /reference:System.Security.dll /reference:System.IO.Compression.dll /resource:../cloud/app/src/main/assets/index.html,index.html /resource:../cloud/app/src/main/assets/tests.csv,tests.csv /resource:../cloud/app/src/main/assets/calculator.wat,calculator.wat Assistant.cs
if ($LASTEXITCODE) { throw "Test compilation failed" }
if (!$env:RELAY) {
$probe = Start-Process .\Verify.exe -ArgumentList '--public-probe' -PassThru
if (!$probe.WaitForExit(45000)) { $probe.Kill(); throw "Public probe timed out" }
if ($probe.ExitCode) { throw "Public probe parsing failed" }
Get-Content probe.log
}
$env:AGENT_TOKEN = [Guid]::NewGuid().ToString('N')
$env:AGENT_CERT = "$env:RUNNER_TEMP\loop.crt"
$env:AGENT_KEY = "$env:RUNNER_TEMP\loop.key"
$env:AGENT_DB = "$env:RUNNER_TEMP\loop.sqlite"
openssl req -x509 -newkey rsa:2048 -nodes -keyout $env:AGENT_KEY -out $env:AGENT_CERT -days 1 -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost'
if ($LASTEXITCODE) { throw "TLS setup failed" }
$env:TEST_CERT_HASH = python -c "import os,ssl,hashlib; print(hashlib.sha256(ssl.PEM_cert_to_DER_cert(open(os.environ['AGENT_CERT']).read())).hexdigest())"
if ($LASTEXITCODE) { throw "Certificate fingerprint failed" }
python -m pip install --only-binary=:all: -r ../cloud/requirements-calculator.txt
if ($LASTEXITCODE) { throw "Calculator runtime installation failed" }
try {
    Write-Host "Starting private HTTPS worker"
    $server = Start-Process python -ArgumentList '../cloud/agent.py' -PassThru
    Start-Sleep 3
    if ($server.HasExited) { throw "Worker exited" }
    if ($env:RELAY) {
        if ($env:RELAY -eq 'receive') {
            python -m pip install --only-binary=:all: imageio-ffmpeg==0.6.0
            if ($LASTEXITCODE) { throw "Test media generator installation failed" }
            python ../cloud/ci_relay.py import android
            if ($LASTEXITCODE) { throw "Android fixture rejected" }
            $receiver = Start-Process python -ArgumentList '../cloud/ci_relay.py receive android' -PassThru
            Start-Sleep 2
            if ($receiver.HasExited) { throw "Private delivery exited" }
        }
        $relay = Start-Process .\Verify.exe -ArgumentList "--relay-$env:RELAY" -PassThru
        if (!$relay.WaitForExit(45000)) { $relay.Kill(); throw "Relay timeout" }
        if ($relay.ExitCode) { throw "Client relay failed" }
        if ($env:RELAY -eq 'receive') {
            $memory = Get-Content "$env:RUNNER_TEMP/client-memory.log"
            $memory
            if ($memory.Count -lt 7) { throw "Incomplete memory observations" }
            Write-Host "Runner RAM KiB" (Get-CimInstance Win32_OperatingSystem).TotalVisibleMemorySize
        }
        if ($env:RELAY -eq 'send') {
            python ../cloud/ci_relay.py export windows
            if ($LASTEXITCODE) { throw "Windows fixture unavailable" }
        }
        return
    }
    Write-Host "Submitting checklist from another client"
    python -c "import os,ssl,urllib.request as u; r=u.Request('https://localhost:8787/jobs/12345678-1234-1234-1234-123456789abb','قائمة خبز'.encode(),{'Authorization':'Bearer '+os.environ['AGENT_TOKEN']},method='PUT'); print(u.urlopen(r,context=ssl.create_default_context(cafile=os.environ['AGENT_CERT']),timeout=10).status)"
    if ($LASTEXITCODE) { throw "First submit failed" }
    python -c "import os,ssl,urllib.request as u; r=u.Request('https://localhost:8787/jobs/12345678-1234-1234-1234-123456789abc','قائمة حليب'.encode(),{'Authorization':'Bearer '+os.environ['AGENT_TOKEN']},method='PUT'); print(u.urlopen(r,context=ssl.create_default_context(cafile=os.environ['AGENT_CERT']),timeout=10).status)"
    if ($LASTEXITCODE) { throw "Submit failed" }
    Write-Host "Opening Windows client"
    $test = Start-Process .\Verify.exe -ArgumentList '--verify-sync' -PassThru
    if (!$test.WaitForExit(60000)) { $test.Kill(); throw "Sync timed out" }
    if ($test.ExitCode) { throw "Sync test failed" }
    Write-Host "Restore the encrypted job in a fresh process"
    $next = Start-Process .\Verify.exe -ArgumentList '--verify-restart' -PassThru
    if (!$next.WaitForExit(40000)) { $next.Kill(); throw "Restore timed out" }
    if ($next.ExitCode) { throw "Restore failed" }
    python -c "import os,sqlite3; assert sqlite3.connect(os.environ['AGENT_DB']).execute('select count(*) from jobs').fetchone() == (4,)"
    if ($LASTEXITCODE) { throw "Unexpected job count" }
} finally {
    if ($receiver -and !$receiver.HasExited) { Stop-Process -Id $receiver.Id }
    if ($server -and !$server.HasExited) { Stop-Process -Id $server.Id }
}

$ErrorActionPreference = 'Stop'
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /define:CI_TEST /codepage:65001 /target:winexe /out:Verify.exe /reference:System.Net.Http.dll /reference:System.Web.Extensions.dll /reference:System.Security.dll Assistant.cs
if ($LASTEXITCODE) { throw "Test compilation failed" }
$env:AGENT_TOKEN = [Guid]::NewGuid().ToString('N')
$env:AGENT_CERT = "$env:RUNNER_TEMP\loop.crt"
$env:AGENT_KEY = "$env:RUNNER_TEMP\loop.key"
$env:AGENT_DB = "$env:RUNNER_TEMP\loop.sqlite"
openssl req -x509 -newkey rsa:2048 -nodes -keyout $env:AGENT_KEY -out $env:AGENT_CERT -days 1 -subj '/CN=localhost' -addext 'subjectAltName=DNS:localhost'
if ($LASTEXITCODE) { throw "TLS setup failed" }
$cert = Import-Certificate -FilePath $env:AGENT_CERT -CertStoreLocation Cert:\CurrentUser\Root
try {
    $server = Start-Process python -ArgumentList '../cloud/agent.py' -PassThru
    Start-Sleep 3
    if ($server.HasExited) { throw "Worker exited" }
    $body = [Text.Encoding]::UTF8.GetBytes("قائمة حليب")
    Invoke-RestMethod -Method Put -Uri 'https://localhost:8787/jobs/12345678-1234-1234-1234-123456789abc' -Headers @{Authorization="Bearer $env:AGENT_TOKEN"} -ContentType 'text/plain; charset=utf-8' -Body $body
    if ((Start-Process .\Verify.exe -ArgumentList '--verify-sync' -Wait -PassThru).ExitCode) { throw "Sync test failed" }
} finally {
    if ($server -and !$server.HasExited) { Stop-Process -Id $server.Id }
    Remove-Item -LiteralPath $cert.PSPath
}

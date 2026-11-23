# Run from PowerShell: .\start-https.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$cert = Join-Path $PSScriptRoot 'certs\localhost.pem'
$key = Join-Path $PSScriptRoot 'certs\localhost-key.pem'
if (!(Test-Path $cert) -or !(Test-Path $key)) {
    throw 'Missing local certificate. Follow HTTPS_SETUP_README.md to generate it using mkcert.'
}
$env:AH_TLS_CERT = $cert
$env:AH_TLS_KEY = $key
$env:AH_LOCAL_HTTP = '0'
$env:AH_HTTP_REDIRECT_PORT = '8741'
$env:PORT = '8740'
$env:AH_DEMO_ACCOUNTS = '0'
Write-Host 'HTTPS: https://localhost:8740 (certificate must cover localhost and 127.0.0.1)'
Write-Host 'HTTP redirect: http://127.0.0.1:8741'
py app.py

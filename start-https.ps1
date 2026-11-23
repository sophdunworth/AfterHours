# Run from PowerShell: .\start-https.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.env') -and !$env:AH_MFA_KEY) {
    throw 'Missing private configuration: copy .env.example to .env and set a persistent AH_MFA_KEY.'
}
python app.py

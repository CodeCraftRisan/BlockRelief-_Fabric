# Starts BlockRelief with real Gmail OTP delivery.
# The Google App Password is held only in this PowerShell process and is not
# written to the repository or printed to the terminal.

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$PythonExe = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) { $PythonExe = "python" }

$SenderEmail = Read-Host "Sender Gmail address"
if ($SenderEmail -notmatch '^[A-Za-z0-9._%+-]+@gmail\.com$') {
    throw "Enter a valid Gmail address."
}

$SecurePassword = Read-Host "Google 16-character App Password" -AsSecureString
$PasswordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecurePassword)
try {
    $AppPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($PasswordPointer)
    $AppPassword = $AppPassword.Replace(" ", "")
    if ($AppPassword.Length -ne 16) {
        throw "Google App Password must contain 16 characters."
    }

    $env:SMS_SENDER_EMAIL = $SenderEmail
    $env:SMS_SENDER_PASSWORD = $AppPassword
    $env:BLOCKRELIEF_DEMO_MODE = "0"

    $ExistingListener = Get-NetTCPConnection -LocalPort 5001 -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($ExistingListener) {
        Write-Host "Stopping the existing BlockRelief server..." -ForegroundColor Yellow
        Stop-Process -Id $ExistingListener.OwningProcess -Force
        Start-Sleep -Milliseconds 500
    }

    Write-Host "Starting BlockRelief with real Gmail OTP delivery..." -ForegroundColor Green
    Set-Location $ProjectDir
    & $PythonExe "backend\fabric_api_v2.py"
}
finally {
    $env:SMS_SENDER_PASSWORD = $null
    $AppPassword = $null
    if ($PasswordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($PasswordPointer)
    }
}

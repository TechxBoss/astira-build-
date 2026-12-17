@echo off
setlocal
set "REPOSITORY=FatihMakes/Mark-LVIII"
set "RELEASE=https://github.com/%REPOSITORY%/releases/latest/download"
set "ASTIRA_BOOTSTRAP_SCRIPT=%TEMP%\astira-setup-%RANDOM%-%RANDOM%.ps1"
set "ASTIRA_BOOTSTRAP_SUMS=%TEMP%\astira-setup-%RANDOM%-%RANDOM%.txt"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; try { Invoke-WebRequest -UseBasicParsing -Uri '%RELEASE%/Install-Astira-Windows.ps1' -OutFile $env:ASTIRA_BOOTSTRAP_SCRIPT; Invoke-WebRequest -UseBasicParsing -Uri '%RELEASE%/SHA256SUMS' -OutFile $env:ASTIRA_BOOTSTRAP_SUMS; $line = Get-Content -LiteralPath $env:ASTIRA_BOOTSTRAP_SUMS | Where-Object { ($_ -split '\s+', 2)[1].TrimStart('*') -eq 'Install-Astira-Windows.ps1' } | Select-Object -First 1; if (-not $line) { throw 'The Windows installer checksum is missing.' }; $expected = ($line -split '\s+', 2)[0]; $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $env:ASTIRA_BOOTSTRAP_SCRIPT).Hash; if ($actual -ne $expected) { throw 'The downloaded installer failed its SHA-256 check.' } } catch { [Console]::Error.WriteLine('Astira setup failed: ' + $_.Exception.Message); exit 1 }"
if errorlevel 1 goto failed

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%ASTIRA_BOOTSTRAP_SCRIPT%"
set "RESULT=%ERRORLEVEL%"
if exist "%ASTIRA_BOOTSTRAP_SCRIPT%" del /f /q "%ASTIRA_BOOTSTRAP_SCRIPT%"
if exist "%ASTIRA_BOOTSTRAP_SUMS%" del /f /q "%ASTIRA_BOOTSTRAP_SUMS%"
if not "%RESULT%"=="0" (
    echo.
    echo Astira setup did not complete. See the message above.
    pause
    exit /b %RESULT%
)
exit /b 0

:failed
if exist "%ASTIRA_BOOTSTRAP_SCRIPT%" del /f /q "%ASTIRA_BOOTSTRAP_SCRIPT%"
if exist "%ASTIRA_BOOTSTRAP_SUMS%" del /f /q "%ASTIRA_BOOTSTRAP_SUMS%"
echo.
echo Astira setup could not download or verify the installer.
pause
exit /b 1

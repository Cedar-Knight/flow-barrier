@echo off
setlocal
rem Use Windows PowerShell's own modules when called from a PowerShell 7 terminal.
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
powershell.exe -NoLogo -NoProfile -File "%~dp0regional\sight\Launch.ps1" %*
if errorlevel 1 (
  echo Tidal Sight could not launch. See the message above.
  pause
  exit /b 1
)
endlocal

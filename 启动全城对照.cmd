@echo off
setlocal
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
powershell.exe -NoLogo -NoProfile -File "%~dp0regional\city\Play.ps1" %*
if errorlevel 1 (
  echo Tidal City replay could not start. Review the message above.
  pause
  exit /b 1
)
endlocal

@echo off
setlocal
powershell.exe -NoLogo -NoProfile -File "%~dp0demo\Launch.ps1" %*
if errorlevel 1 (
  echo Tidal could not start. See the message above.
  pause
  exit /b 1
)
endlocal

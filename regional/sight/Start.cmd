@echo off
setlocal
powershell.exe -NoLogo -NoProfile -File "%~dp0Launch.ps1" %*
if errorlevel 1 (
  echo Tidal Sight could not launch. See the message above.
  pause
  exit /b 1
)
endlocal

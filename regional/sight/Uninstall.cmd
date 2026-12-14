@echo off
setlocal
powershell.exe -NoLogo -NoProfile -File "%~dp0Install.ps1" -Remove
if errorlevel 1 (
  pause
  exit /b 1
)
endlocal

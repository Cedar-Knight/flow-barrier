@echo off
setlocal
rem Use Windows PowerShell's own modules when called from a PowerShell 7 terminal.
set "PSModulePath=%SystemRoot%\System32\WindowsPowerShell\v1.0\Modules"
powershell.exe -NoLogo -NoProfile -NonInteractive -File "%~dp0output\Check-Tidal.ps1" %*
set "checkstatus=%ERRORLEVEL%"
if not "%checkstatus%"=="0" echo Tidal verification failed. See above.
pause
exit /b %checkstatus%

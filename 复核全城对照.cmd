@echo off
setlocal
set "s=%~dp0regional\city\checks\recompute.py"
set "p=%~dp0.venv-tidal-vision\Scripts\python.exe"
if not exist "%p%" set "p=python.exe"
"%p%" -I -B "%s%" --media
set "rc=%errorlevel%"
if not "%rc%"=="0" echo City evidence check failed. Review the line above.
if /i not "%~1"=="--no-pause" pause
exit /b %rc%

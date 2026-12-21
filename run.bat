@echo off
rem Convenient Silver Palace (CSP) v0.1 Beta - CLI daily routine.
rem The game runs as administrator, so mouse injection only works from an
rem elevated process. This launches the daily routine with a UAC prompt.
rem   run.bat            -> daily (real clicks)
rem   run.bat --dry      -> analyze only, no clicks
rem   run.bat selftest   -> environment self test
setlocal
cd /d "%~dp0"
set ARGS=%*
if "%ARGS%"=="" set ARGS=daily
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Start-Process -FilePath 'python' -ArgumentList 'main.py %ARGS%' -WorkingDirectory '%~dp0' -Verb RunAs"

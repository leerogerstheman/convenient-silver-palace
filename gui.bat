@echo off
rem Convenient Silver Palace (CSP) v0.1 Beta - Qt GUI (requests admin; the game runs elevated).
setlocal
cd /d "%~dp0"
python -c "import PySide6" 2>nul
if errorlevel 1 (
  echo [X] PySide6 is missing. Run:  python -m pip install PySide6-Essentials
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "Start-Process -FilePath 'pythonw' -ArgumentList 'gui\qt_app.py' -WorkingDirectory '%~dp0' -Verb RunAs"

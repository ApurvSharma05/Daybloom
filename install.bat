@echo off
cd /d "%~dp0"
py -3 -m venv .venv || goto :fail
.venv\Scripts\python -m pip install -r requirements.txt || goto :fail
start "" .venv\Scripts\pythonw.exe run.pyw
echo Running. Look for the ring icon in the system tray.
pause
exit /b 0
:fail
echo Setup failed. Check that Python 3.10+ is installed.
pause
exit /b 1

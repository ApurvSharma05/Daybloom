@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m wellbeing --enable-startup
if errorlevel 1 goto failed
start "" ".venv\Scripts\pythonw.exe" run.pyw --silent
exit /b 0
:failed
echo Could not enable startup. Check the message above.
pause
exit /b 1

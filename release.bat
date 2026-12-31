@echo off
setlocal
cd /d "%~dp0"
call test.bat || exit /b 1
where node >nul 2>&1 || exit /b 1
python -m tests.ui_smoke || exit /b 1
python -m tests.popup_smoke || exit /b 1
.venv\Scripts\python.exe -m tests.load_smoke || exit /b 1
.venv\Scripts\python.exe packaging\build.py || exit /b 1
.venv\Scripts\python.exe packaging\verify.py || exit /b 1
echo All automated release checks passed.

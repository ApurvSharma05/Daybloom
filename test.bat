@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe -m unittest discover -s tests -t . || exit /b 1
.venv\Scripts\python.exe -m tests.windows_smoke || exit /b 1
where node >nul 2>&1 || exit /b 0
for %%f in (wellbeing\web\app.js extension\popup.js extension\background.js) do node --check %%f || exit /b 1
node tests\extension_test.js

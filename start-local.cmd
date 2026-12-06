@echo off
setlocal
cd /d "%~dp0backend" || goto end
call prepare-venv.cmd
if errorlevel 1 goto end
if not exist .env copy .env.example .env >nul
if errorlevel 1 goto end
.venv\Scripts\python.exe -m pip install -r requirements-tested.txt
if errorlevel 1 goto end
echo Open http://127.0.0.1:8000 after startup. Keep this window open.
.venv\Scripts\python.exe run.py
:end
pause

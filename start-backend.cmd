@echo off
setlocal
cd /d "%~dp0backend" || goto end
call prepare-venv.cmd
if errorlevel 1 goto end
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto end
.venv\Scripts\python.exe run.py
:end
pause

@echo off
cd /d "%~dp0"
if not exist .env copy .env.example .env
if not exist node_modules\vite\package.json call npm ci
if errorlevel 1 goto end
call npm run dev -- --host 127.0.0.1
:end
pause

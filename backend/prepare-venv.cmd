@echo off
setlocal
cd /d "%~dp0" || exit /b 1

set "TRADEPILOT_VENV_PYTHON=.venv\Scripts\python.exe"
set "TRADEPILOT_PYTHON_PROBE=import sys, venv, ensurepip; assert (3,11) <= sys.version_info[:2] <= (3,14)"

if exist "%TRADEPILOT_VENV_PYTHON%" (
    "%TRADEPILOT_VENV_PYTHON%" -I -c "%TRADEPILOT_PYTHON_PROBE%" >nul 2>&1
    if not errorlevel 1 exit /b 0
    echo The existing backend\.venv cannot start. Rename it and run the launcher again.
    exit /b 1
)

set "TRADEPILOT_BASE_PYTHON="
python -I -c "%TRADEPILOT_PYTHON_PROBE%" >nul 2>&1 && set "TRADEPILOT_BASE_PYTHON=python"
if not defined TRADEPILOT_BASE_PYTHON for %%V in (3.14 3.13 3.12 3.11) do if not defined TRADEPILOT_BASE_PYTHON (
    py -%%V -I -c "%TRADEPILOT_PYTHON_PROBE%" >nul 2>&1 && set "TRADEPILOT_BASE_PYTHON=py -%%V"
)
if not defined TRADEPILOT_BASE_PYTHON (
    echo Python 3.11 through 3.14 is required. Install Python from python.org and add it to PATH.
    exit /b 1
)

%TRADEPILOT_BASE_PYTHON% -I -m venv .venv
exit /b %errorlevel%

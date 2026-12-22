@echo off
setlocal
cd /d "%~dp0"

if not exist "vf_cli.py" (
    echo [ERROR] Could not find vf_cli.py in "%CD%".
    pause
    exit /b 1
)

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else if exist ".venv\Scripts\activate.bat" (
    call .venv\Scripts\activate.bat
)

python vf_cli.py --url http://127.0.0.1:8000
pause

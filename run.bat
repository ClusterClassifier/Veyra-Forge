@echo off
setlocal
cd /d "%~dp0"

if not exist "api_server.py" (
    echo [ERROR] Could not find api_server.py in "%CD%".
    echo Place this file in your main Veyra-Forge folder.
    pause
    exit /b 1
)

if not exist "frontend\package.json" (
    echo [ERROR] Could not find frontend\package.json in "%CD%".
    echo Place this file in your main Veyra-Forge folder.
    pause
    exit /b 1
)

set "VENV_ACTIVATE="
if exist "venv\Scripts\activate.bat" (
    set "VENV_ACTIVATE=venv\Scripts\activate.bat"
) else if exist ".venv\Scripts\activate.bat" (
    set "VENV_ACTIVATE=.venv\Scripts\activate.bat"
)

if "%VENV_ACTIVATE%"=="" (
    echo [ERROR] Could not find venv\Scripts\activate.bat or .venv\Scripts\activate.bat in "%CD%".
    pause
    exit /b 1
)

echo Starting Veyra Forge Backend ^(FastAPI via api_server.py on port 8000^)...
start "Veyra Forge - Backend" cmd /k "call %VENV_ACTIVATE% && python api_server.py --host 127.0.0.1 --port 8000"

timeout /t 2 /nobreak >nul

echo Starting Veyra Forge Frontend ^(Vite on port 5173^)...
start "Veyra Forge - Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo Both services are running with live logs in separate terminal windows:
echo   Frontend : http://localhost:5173
echo   API Docs : http://localhost:8000/docs
echo.
echo Press Ctrl+C in each window ^(or close it^) to stop that service.
pause

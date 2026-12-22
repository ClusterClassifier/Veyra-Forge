@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo Stopping Veyra Forge services...
echo.

call :stop_port 8000 "Backend - FastAPI"
call :stop_port 5173 "Frontend - Vite"

echo.
echo Done. Both ports have been checked.
pause
exit /b 0

:stop_port
set "PORT=%~1"
set "LABEL=%~2"
set "FOUND=0"

for /f "tokens=5" %%P in ('netstat -ano -p tcp ^| findstr /R /C:":%PORT% .*LISTENING"') do (
    if not "%%P"=="0" (
        set "FOUND=1"
        echo [STOPPING] !LABEL! on port !PORT! - PID %%P...
        taskkill /PID %%P /T /F >nul 2>&1
        if !errorlevel! equ 0 (
            echo [OK] Stopped PID %%P.
        ) else (
            echo [WARN] Could not stop PID %%P. Try running as administrator.
        )
    )
)

if "!FOUND!"=="0" (
    echo [OK] !LABEL! is not running on port !PORT!.
)
exit /b 0

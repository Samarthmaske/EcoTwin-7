@echo off
setlocal EnableExtensions
title EcoTwin Launcher

REM Always run relative to the repository root where this script lives.
cd /d "%~dp0"

echo ========================================================
echo   EcoTwin - Urban Traffic ^& Carbon Monitoring Launcher
echo ========================================================
echo.

REM 1. Verify Python is available
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python is not installed or not on PATH.
    echo Please install Python 3.10+ and try again.
    pause
    exit /b 1
)

REM 2. Verify Node.js / npm is available
where npm >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js / npm is not installed or not on PATH.
    echo Please install Node.js 18+ and try again.
    pause
    exit /b 1
)

REM 3. Prepare Backend virtual environment and dependencies
if not exist "Backend\.venv\Scripts\python.exe" (
    echo [Backend] Creating virtual environment at Backend\.venv ...
    python -m venv "Backend\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create Backend virtual environment.
        pause
        exit /b 1
    )
)

"Backend\.venv\Scripts\python.exe" -c "import fastapi, uvicorn" >nul 2>nul
if errorlevel 1 (
    echo [Backend] Installing dependencies from Backend\requirements.txt ...
    "Backend\.venv\Scripts\python.exe" -m pip install -r "Backend\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Failed to install Backend dependencies.
        pause
        exit /b 1
    )
)

REM 4. Expose SUMO Python tools (traci, sumolib) when SUMO_HOME is configured
if defined SUMO_HOME (
    echo [SUMO] Found SUMO_HOME=%SUMO_HOME%
    set "PYTHONPATH=%SUMO_HOME%\tools;%PYTHONPATH%"
) else (
    echo [SUMO] SUMO_HOME not set ^(Backend API and UI will still start; simulation requires SUMO^).
)

REM 5. Prepare Frontend dependencies
if not exist "frontend\node_modules" (
    echo [Frontend] Installing npm packages in frontend\ ...
    pushd "frontend"
    call npm install
    if errorlevel 1 (
        popd
        echo [ERROR] Failed to install Frontend dependencies.
        pause
        exit /b 1
    )
    popd
)

REM 6. Launch Backend (FastAPI + WebSocket) in its own console window
echo [Backend] Starting FastAPI server on http://127.0.0.1:8000 ...
start "EcoTwin Backend (FastAPI)" /D "%~dp0Backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --reload --workers 1 --host 127.0.0.1 --port 8000"

REM 7. Launch Frontend (Vite React Dashboard) in its own console window
echo [Frontend] Starting Vite dev server on http://localhost:5173 ...
start "EcoTwin Frontend (Vite)" /D "%~dp0frontend" cmd /k "npm run dev -- --port 5173"

REM 8. Wait briefly and open the dashboard in the default browser
timeout /t 4 /nobreak >nul
start "" "http://localhost:5173"

echo.
echo EcoTwin is starting!
echo   Dashboard : http://localhost:5173
echo   API Docs  : http://127.0.0.1:8000/docs
echo.
echo Close the two EcoTwin server windows to stop the project.
pause
endlocal

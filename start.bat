@echo off
title DirectorAI — Starting...
color 0A

echo.
echo  ==========================================
echo    DirectorAI — Documentary B-Roll AI
echo  ==========================================
echo.

REM ── Check for Python ─────────────────────────────────────────
py --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python not found. Install Python 3.11+ from python.org
    echo  Then re-run this file.
    pause
    exit /b 1
)

echo  [OK] Python found.

REM ── Move to the script's own directory ───────────────────────
cd /d "%~dp0"

REM ── Install / upgrade dependencies ───────────────────────────
echo.
echo  [INFO] Installing dependencies (only runs if something is missing)...
py -m pip install -e . --quiet --disable-pip-version-check
if errorlevel 1 (
    echo  [WARN] pip install had warnings — continuing anyway.
)

REM ── Make sure uvicorn is present (it's not in pyproject.toml) ─
py -m pip install uvicorn[standard] --quiet --disable-pip-version-check

echo  [OK] Dependencies ready.
echo.
echo  [INFO] Starting DirectorAI Backend on http://127.0.0.1:8000
echo  [INFO] Starting React Video Editor on http://localhost:3000
echo  [INFO] Close this window (or press Ctrl+C) to stop the servers.
echo.

REM ── Open browser after a short delay ─────────────────────────
start "" /B cmd /C "timeout /t 4 >nul && start http://localhost:3000"

REM ── Launch React Frontend in background ───────────────────────
start "DirectorAI Editor" cmd /C "cd frontend && npm run dev"

REM ── Launch Python Backend ─────────────────────────────────────
py run_ui.py

echo.
echo  [INFO] Server stopped.
pause

@echo off
setlocal
cd /d "%~dp0"
title Elleson Remote - Orbit

if not exist "runtime-x64\python.exe" (
    echo The bundled runtime is missing. Extract the entire ZIP first.
    pause
    exit /b 1
)

"runtime-x64\python.exe" -B -X utf8 -u "host.py" --orbit --port 0 %*
if errorlevel 1 (
    echo.
    echo Elleson Remote stopped. See the message above.
    pause
    exit /b 1
)

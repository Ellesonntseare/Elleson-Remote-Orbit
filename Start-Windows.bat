@echo off
setlocal
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto check
where py >nul 2>nul
if errorlevel 1 (
  echo Install Python 3.11 or newer from https://www.python.org/downloads/windows/
  echo Include the Python launcher during installation, then run this file again.
  pause
  exit /b 1
)
py -3 -m venv .venv
if errorlevel 1 goto fail
:check
.venv\Scripts\python.exe -c "import mss; import PIL" >nul 2>nul
if not errorlevel 1 goto run
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
:run
.venv\Scripts\python.exe host.py
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo.
echo Could not start. Check the error above. First setup needs internet.
pause
exit /b 1

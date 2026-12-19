@echo off
rem Fireline on Windows: makes its own environment the first time, then starts the duty desk.
rem   run.bat            the desk on this machine, in the browser
rem   run.bat --lan      also for the crews' phones on the same Wi-Fi or hotspot
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/ and run this again.
  exit /b 1
)

if not exist ".venv-run\Scripts\python.exe" (
  echo First run: making the environment in .venv-run and installing what Fireline needs. A few minutes.
  python -m venv .venv-run
  if errorlevel 1 exit /b 1
  ".venv-run\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements-run.txt
  if errorlevel 1 (
    echo The install did not finish. Check the connection and run this again.
    rmdir /s /q .venv-run
    exit /b 1
  )
)

".venv-run\Scripts\python.exe" -m fireline %*

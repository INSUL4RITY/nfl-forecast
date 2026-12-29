@echo off
rem Double-click for a menu, or run from any folder, e.g.  get-data.cmd export pbp --season 2026 --team DEN
rem In the forecast project this uses the project's Python. A standalone copy (it has price_policy.py) uses its own,
rem which is made here the first time.
setlocal
set "PY=%~dp0..\.venv\Scripts\python.exe"
if not exist "%~dp0price_policy.py" goto run
set "PY=%~dp0packages\python\Scripts\python.exe"
if exist "%PY%" goto run
echo Setting up Python for this folder (first time only)...
py -3 -m venv "%~dp0packages\python"
if errorlevel 1 (echo Python 3 is needed: install it from python.org, then run this again. & pause & exit /b 1)
"%PY%" -m pip install --quiet --disable-pip-version-check -r "%~dp0packages\requirements.txt"
if errorlevel 1 (echo The Python packages could not be installed. Check the connection and run this again. & pause & exit /b 1)
:run
"%PY%" "%~dp0datasets.py" %*
set RC=%ERRORLEVEL%
if "%~1"=="" pause
exit /b %RC%

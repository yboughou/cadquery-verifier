@echo off
setlocal
cd /d "%~dp0"

rem Pick a Python 3.11+ that already has CadQuery: STITCH_PYTHON, then the parent repo's .venv, then our own .venv
set "PY="
if defined STITCH_PYTHON call :try "%STITCH_PYTHON%"
if not defined PY call :try "%~dp0..\.venv\Scripts\python.exe"
if not defined PY call :try "%~dp0.venv\Scripts\python.exe"

if not defined PY (
  if not exist ".venv\Scripts\python.exe" (
    echo First start: setting up CadQuery. This takes a few minutes.
    py -3.12 -m venv .venv 2>nul || py -3.11 -m venv .venv 2>nul || python -m venv .venv
    if errorlevel 1 goto :fail
  )
  ".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 11))" || (
    echo Stitch Bench needs Python 3.11 or newer. Delete the .venv folder and install a newer Python.
    goto :fail
  )
  ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check cadquery==2.8.0 || goto :fail
  set "PY=%~dp0.venv\Scripts\python.exe"
)

echo Using %PY%
"%PY%" -m stitchbench %*
if errorlevel 1 goto :fail
exit /b 0

:try
if not exist "%~1" exit /b 0
"%~1" -c "import sys; assert sys.version_info >= (3, 11); import cadquery" >nul 2>nul && set "PY=%~1"
exit /b 0

:fail
echo.
echo Stitch Bench did not start. See the message above.
pause
exit /b 1

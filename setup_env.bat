@echo off
:: ============================================================
::   AOUSPACT Motor V1 - Environment Check / Install
::   Anti-flash: always pauses before exit
:: ============================================================

:: Force working directory to script location
cd /d "%~dp0"

:: Try UTF-8 codepage (non-fatal if it fails)
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo.
echo ================================================
echo   AOUSPACT Motor V1 - Environment Check
echo ================================================
echo.

:: ---- 1. Find Python ----
set "PY="

:: Try 'python' first
python --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    goto :found_python
)

:: Try 'py' launcher (Windows default)
py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY=py -3"
    goto :found_python
)

:: Try 'python3'
python3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python3"
    goto :found_python
)

:: Try common install paths
for %%P in (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python310\python.exe"
    "C:\Python312\python.exe"
    "C:\Python311\python.exe"
    "C:\Python310\python.exe"
) do (
    if exist %%P (
        set "PY=%%~P"
        goto :found_python
    )
)

echo [ERROR] Python not found.
echo.
echo Please install Python 3.10+ (64-bit):
echo   https://www.python.org/downloads/
echo.
echo Make sure to check "Add Python to PATH" during installation.
echo.
goto :exit_pause

:found_python
echo [OK] Found Python: %PY%

:: Show version
%PY% --version 2>&1
echo.

:: ---- 2. Run check script ----
if not exist "setup_env.py" (
    echo [ERROR] setup_env.py not found in: %cd%
    echo.
    echo Please run this script from the project directory.
    echo.
    goto :exit_pause
)

%PY% setup_env.py %*
set EXIT_CODE=!errorlevel!

if !EXIT_CODE! neq 0 (
    echo.
    echo [ERROR] Environment check failed. See errors above.
    echo.
)

:exit_pause
echo.
echo Press any key to close...
pause >nul
exit /b %EXIT_CODE%

@echo off
:: ============================================================
::   AOUSPACT Motor V1 - Build + Package
::   Anti-flash: always pauses before exit
:: ============================================================

:: Force working directory to script location
cd /d "%~dp0"

:: Try UTF-8 codepage (non-fatal if it fails)
chcp 65001 >nul 2>&1

setlocal enabledelayedexpansion

echo.
echo ================================================
echo   AOUSPACT Motor V1 - Build + Package
echo ================================================
echo.

:: ---- 1. Find Python ----
set "PY="

python --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python"
    goto :found_python
)

py -3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY=py -3"
    goto :found_python
)

python3 --version >nul 2>&1
if not errorlevel 1 (
    set "PY=python3"
    goto :found_python
)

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
goto :exit_pause

:found_python
echo [OK] Found Python: %PY%
%PY% --version 2>&1
echo.

:: ---- 2. Install build dependencies ----
echo [1/4] Checking build dependencies...
for %%p in (PyQt6 numpy PyInstaller) do (
    %PY% -c "import %%p" >nul 2>&1 || (
        echo       Installing %%p ...
        %PY% -m pip install %%p -q
    )
)
echo       Done.
echo.

:: ---- 3. PyInstaller build ----
echo [2/4] PyInstaller building EXE...
if not exist "build.spec" (
    echo [ERROR] build.spec not found in: %cd%
    echo.
    echo Please run this script from the project directory.
    goto :exit_pause
)

%PY% -m PyInstaller build.spec --clean -y
if not exist "dist\AOUSPACT_Motor.exe" (
    echo [ERROR] Build failed! Run manually for details:
    echo         %PY% -m PyInstaller build.spec --clean -y
    goto :exit_pause
)
echo       OK: dist\AOUSPACT_Motor.exe
echo.

:: ---- 4. Find Inno Setup ----
echo [3/4] Looking for Inno Setup...
set "ISCC="
if exist "C:\Program Files (x86)\Inno Setup 6\iscc.exe" (
    set "ISCC=C:\Program Files (x86)\Inno Setup 6\iscc.exe"
)
if exist "C:\Program Files\Inno Setup 6\iscc.exe" (
    set "ISCC=C:\Program Files\Inno Setup 6\iscc.exe"
)
where iscc >nul 2>&1 && set "ISCC=iscc"

if "!ISCC!"=="" (
    echo       [SKIP] Inno Setup 6 not found.
    echo       Single EXE only: dist\AOUSPACT_Motor.exe
    echo.
    echo       To create installer, install Inno Setup 6:
    echo         https://jrsoftware.org/isdl.php
    echo       Then re-run build.bat.
    echo.
    goto :done_no_installer
)
echo       Found: !ISCC!
echo.

:: ---- 5. Inno Setup packaging ----
echo [4/4] Inno Setup creating installer...
"!ISCC!" installer.iss
if errorlevel 1 (
    echo [ERROR] Inno Setup packaging failed!
    goto :exit_pause
)

:: Find output file
for %%f in (installer_output\*.exe) do set "SETUP_EXE=%%f"
echo       OK: !SETUP_EXE!
echo.
echo ================================================
echo   Build complete!
echo   EXE      : dist\AOUSPACT_Motor.exe
echo   Installer: !SETUP_EXE!
echo ================================================
echo.
if exist "!SETUP_EXE!" (
    explorer /select,"!SETUP_EXE!"
) else (
    explorer /select,"dist\AOUSPACT_Motor.exe"
)
goto :exit_pause

:done_no_installer
echo ================================================
echo   Build complete!
echo   EXE: dist\AOUSPACT_Motor.exe
echo ================================================
echo.
explorer /select,"dist\AOUSPACT_Motor.exe"

:exit_pause
echo.
echo Press any key to close...
pause >nul
exit /b 0

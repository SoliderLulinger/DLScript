@echo off
chcp 65001 >nul
title Update
cd /d "%~dp0"

if not exist "update.py" (
    echo FEHLER: update.py wurde nicht im selben Ordner gefunden.
    pause
    exit /b 1
)

rem --- Python der venv bevorzugen, sonst py / python ---
set "PY="
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo FEHLER: Python wurde nicht gefunden.
    pause
    exit /b 1
)

if not exist "update" mkdir "update"

echo ==============================================
echo  Update: Dateien aus dem Ordner "update" einspielen
echo ==============================================
echo.
%PY% update.py
if errorlevel 1 (
    echo.
    echo Das Update ist fehlgeschlagen.
    pause
    exit /b 1
)

echo.
choice /c JN /t 20 /d J /m "Tool jetzt starten"
if errorlevel 2 goto :ende
if exist "start_downloader.bat" call "start_downloader.bat"

:ende
exit /b 0

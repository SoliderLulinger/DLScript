@echo off
chcp 65001 >nul
title TikTok Downloader
cd /d "%~dp0"

if not exist "downloader.py" (
    echo FEHLER: downloader.py wurde nicht im selben Ordner gefunden.
    pause
    exit /b 1
)
if not exist "requirements.txt" (
    echo FEHLER: requirements.txt wurde nicht im selben Ordner gefunden.
    pause
    exit /b 1
)

rem --- Python finden: erst "py -3", dann "python" ---
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto :nopython

%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)" >nul 2>nul
if errorlevel 1 goto :oldpython

rem --- Defekte oder von einem anderen Rechner kopierte venv neu erstellen ---
if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" -c "import sys" >nul 2>nul
    if errorlevel 1 (
        echo Virtuelle Umgebung ist defekt oder stammt von einem anderen Rechner. Erstelle sie neu...
        rmdir /s /q venv
    )
)

if not exist "venv\Scripts\activate.bat" (
    echo Erster Start auf diesem Rechner: Erstelle virtuelle Umgebung. Das dauert einen Moment...
    %PY% -m venv venv
    if errorlevel 1 goto :venvfail
)

call "venv\Scripts\activate.bat"

rem --- Streamlit-Einstellungen: keine Statistik, keine E-Mail-Abfrage beim ersten Start ---
if not exist ".streamlit\config.toml" (
    mkdir ".streamlit" >nul 2>nul
    > ".streamlit\config.toml" echo [browser]
    >> ".streamlit\config.toml" echo gatherUsageStats = false
)
findstr /b /c:"[theme]" ".streamlit\config.toml" >nul 2>nul || (
    >> ".streamlit\config.toml" echo.
    >> ".streamlit\config.toml" echo [theme]
    >> ".streamlit\config.toml" echo base = "dark"
    >> ".streamlit\config.toml" echo primaryColor = "#7c5cff"
    >> ".streamlit\config.toml" echo backgroundColor = "#0b0f1a"
    >> ".streamlit\config.toml" echo secondaryBackgroundColor = "#141a2b"
    >> ".streamlit\config.toml" echo textColor = "#e6e8ef"
    >> ".streamlit\config.toml" echo font = "sans serif"
)
if not exist "%USERPROFILE%\.streamlit\credentials.toml" (
    mkdir "%USERPROFILE%\.streamlit" >nul 2>nul
    > "%USERPROFILE%\.streamlit\credentials.toml" echo [general]
    >> "%USERPROFILE%\.streamlit\credentials.toml" echo email = ""
)

echo Pruefe Pakete...
python -m pip install -q -r requirements.txt
if errorlevel 1 goto :pipfail
python -m pip install -q -U yt-dlp gallery-dl >nul 2>nul

echo.
set "VER=unbekannt"
if exist "version.txt" set /p VER=<"version.txt"
echo Starte TikTok Downloader Version %VER%. Dieses Fenster offen lassen, solange das Tool laeuft.
python -m streamlit run downloader.py

echo.
echo Tool wurde beendet.
pause
exit /b 0

:nopython
echo FEHLER: Python wurde nicht gefunden.
echo Installiere Python 3.9 oder neuer von python.org und setze den Haken bei "Add python.exe to PATH".
pause
exit /b 1

:oldpython
echo FEHLER: Python ist zu alt. Es wird Python 3.9 oder neuer benoetigt.
pause
exit /b 1

:venvfail
echo FEHLER beim Erstellen der virtuellen Umgebung.
pause
exit /b 1

:pipfail
echo FEHLER bei der Installation der Pakete. Ist eine Internetverbindung vorhanden?
pause
exit /b 1

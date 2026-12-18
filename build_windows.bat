@echo off
rem Sestavi dist\Rozpocet.exe a instalator release\Rozpocet-<verze>-setup.exe (NSIS).
rem Potrebuje Python 3 a NSIS (https://nsis.sourceforge.io) - makensis v PATH nebo v Program Files.
setlocal
cd /d "%~dp0"
set "VERSION=1.0.0"

python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt
pyinstaller --noconfirm --onefile --windowed --name Rozpocet --hidden-import PyQt6.QtSvg --add-data "fonts;fonts" --icon icon.ico rozpocet.py
if errorlevel 1 goto chyba

if not exist release mkdir release
copy /y dist\Rozpocet.exe "release\Rozpocet-%VERSION%-windows-x64.exe" >nul

set "MAKENSIS=makensis"
where makensis >nul 2>&1
if not errorlevel 1 goto nsis
set "MAKENSIS=%ProgramFiles(x86)%\NSIS\makensis.exe"
if exist "%MAKENSIS%" goto nsis
set "MAKENSIS=%ProgramFiles%\NSIS\makensis.exe"
if exist "%MAKENSIS%" goto nsis
echo.
echo !! NSIS (makensis) nenalezen - vyrobil se jen release\Rozpocet-%VERSION%-windows-x64.exe
echo    Nainstaluj NSIS a spust tento soubor znovu.
exit /b 1

:nsis
"%MAKENSIS%" /DVERSION=%VERSION% installer.nsi
if errorlevel 1 goto chyba
echo.
echo Hotovo:
dir /b release
exit /b 0

:chyba
echo.
echo !! Sestaveni selhalo.
exit /b 1

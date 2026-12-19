@echo off
rem ============================================================
rem  Rozpocet -> GitHub: commit, tag a release (deb, rpm, tar.gz, exe/NSIS)
rem  Potrebuje: git, GitHub CLI (gh)  https://cli.github.com
rem  Pred spustenim dej hotove soubory do slozky release\ :
rem    *.deb  *.rpm  *.pkg.tar.zst  *-linux-x86_64.tar.gz   (z Linuxu: bash build_linux.sh)
rem    *-setup.exe  *-windows-x64.exe        (z Windows: build_windows.bat)
rem ============================================================
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

rem ----- NASTAVENI -----
set "VERSION=1.0.1"
set "REPO=krovak1/rozpocet"
set "VIDITELNOST=private"
rem  REPO ve tvaru uzivatel/rozpocet (prazdne = zepta se). VIDITELNOST: private nebo public
rem ---------------------

set "TAG=v%VERSION%"
echo.
echo === Rozpocet %VERSION% - vydani na GitHub ===

where git >nul 2>&1
if errorlevel 1 (
  echo CHYBA: git neni nainstalovany.
  exit /b 1
)
where gh >nul 2>&1
if errorlevel 1 (
  echo CHYBA: GitHub CLI "gh" neni nainstalovane - https://cli.github.com
  exit /b 1
)
gh auth status >nul 2>&1
if errorlevel 1 (
  echo Nejsi prihlasen na GitHubu - spoustim prihlaseni...
  gh auth login
  if errorlevel 1 exit /b 1
)

if "%REPO%"=="" set /p "REPO=GitHub repozitar (uzivatel/rozpocet): "
if "%REPO%"=="" (
  echo CHYBA: repozitar nezadan.
  exit /b 1
)

rem ----- kontrola souboru pro release -----
echo.
echo Soubory ve slozce release\:
set "ASSETS="
set "MISSING="
call :najdi "release\rozpocet_%VERSION%*.deb" "deb - Debian, Ubuntu" 1
call :najdi "release\rozpocet-%VERSION%-*.rpm" "rpm - Fedora, openSUSE" 1
call :najdi "release\rozpocet-%VERSION%*.pkg.tar.zst" "pkg.tar.zst - Arch, Manjaro" 1
call :najdi "release\rozpocet-%VERSION%*linux-x86_64.tar.gz" "tar.gz pro Ark" 1
call :najdi "release\Rozpocet-%VERSION%*-setup.exe" "exe instalator NSIS" 1
call :najdi "release\Rozpocet-%VERSION%*windows-x64.exe" "exe prenosna verze" 0
if defined MISSING (
  echo.
  choice /c AN /m "Nekterym souborum chybi. Pokracovat i tak (A/N)"
  if errorlevel 2 exit /b 1
)
if not defined ASSETS (
  echo CHYBA: ve slozce release\ neni zadny soubor.
  exit /b 1
)

rem ----- kontrolni soucty -----
powershell -NoProfile -Command "Get-ChildItem 'release' -File | Where-Object { $_.Name -like '*%VERSION%*' } | ForEach-Object { (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() + '  ' + $_.Name } | Set-Content -Encoding ascii 'release\SHA256SUMS.txt'"
set ASSETS=!ASSETS! "release\SHA256SUMS.txt"

rem ----- git: repozitar a commit -----
if exist ".git" goto gitok
rem slozka rozbalena ze zipu: navazat na to, co uz na GitHubu je
git init -b main >nul
git remote add origin "https://github.com/%REPO%.git"
git fetch -q origin main >nul 2>&1
if not errorlevel 1 git reset -q --soft FETCH_HEAD
:gitok
set "GITMAIL="
for /f "delims=" %%A in ('git config user.email') do set "GITMAIL=%%A"
if not defined GITMAIL (
  set /p "GITMAIL=E-mail pro git commity: "
  set /p "GITNAME=Jmeno pro git commity: "
  git config user.email "!GITMAIL!"
  git config user.name "!GITNAME!"
)
git add -A
git diff --cached --quiet
if errorlevel 1 (
  git commit -m "Rozpocet %VERSION%"
  if errorlevel 1 exit /b 1
)
git branch -M main

rem ----- GitHub repozitar -----
gh repo view "%REPO%" >nul 2>&1
if errorlevel 1 (
  echo Zakladam repozitar %REPO% ^(%VIDITELNOST%^)...
  gh repo create "%REPO%" --%VIDITELNOST%
  if errorlevel 1 exit /b 1
)
git remote get-url origin >nul 2>&1
if errorlevel 1 git remote add origin "https://github.com/%REPO%.git"
git push -u origin main
if errorlevel 1 (
  echo CHYBA: push selhal.
  exit /b 1
)

rem ----- tag -----
git rev-parse -q --verify "refs/tags/%TAG%" >nul 2>&1
if errorlevel 1 git tag -a "%TAG%" -m "Rozpocet %VERSION%"
git push origin "%TAG%"

rem ----- release -----
gh release view "%TAG%" --repo "%REPO%" >nul 2>&1
if errorlevel 1 (
  gh release create "%TAG%" !ASSETS! --repo "%REPO%" --title "Rozpocet %VERSION%" --notes-file RELEASE_NOTES.md --latest
) else (
  echo Release %TAG% uz existuje - nahravam soubory znovu ^(prepis^)...
  gh release upload "%TAG%" !ASSETS! --repo "%REPO%" --clobber
)
if errorlevel 1 (
  echo CHYBA: release se nepodarilo vytvorit.
  exit /b 1
)

echo.
echo HOTOVO: https://github.com/%REPO%/releases/tag/%TAG%
pause
exit /b 0

:najdi
set "FOUND="
for %%F in (%~1) do (
  set "FOUND=1"
  set ASSETS=!ASSETS! "%%F"
)
if defined FOUND (
  echo   OK     %~2
) else (
  echo   CHYBI  %~2
  if "%~3"=="1" set "MISSING=1"
)
exit /b 0

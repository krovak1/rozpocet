; Instalator Rozpocet (NSIS 3). Sestaveni: makensis /DVERSION=1.0.0 installer.nsi  (viz build_windows.bat)
; Instaluje jen pro aktualniho uzivatele (bez administratora) do %LOCALAPPDATA%\Programs\Rozpocet,
; takze databaze rozpocet.db vznika primo vedle Rozpocet.exe a odinstalace ji NEsmaze.
Unicode true
!ifndef VERSION
  !define VERSION "1.0.0"
!endif
!define APPNAME "Rozpočet"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Rozpocet"

!include "MUI2.nsh"

Name "${APPNAME} ${VERSION}"
OutFile "release\Rozpocet-${VERSION}-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Rozpocet"
InstallDirRegKey HKCU "${UNINSTKEY}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "${APPNAME} ${VERSION}"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1029 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=1029 "FileDescription" "Instalátor programu ${APPNAME}"
VIAddVersionKey /LANG=1029 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1029 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1029 "LegalCopyright" "Marek Chromý"

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\Rozpocet.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Spustit ${APPNAME}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Czech"

Section "${APPNAME} (povinné)" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  File "dist\Rozpocet.exe"
  File "icon.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\Rozpocet.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Odinstalovat.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "Publisher" "Marek Chromý"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
SectionEnd

Section /o "Zástupce na ploše" SecDesktop
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\Rozpocet.exe" "" "$INSTDIR\icon.ico"
SectionEnd

LangString DESC_Main ${LANG_CZECH} "Program ${APPNAME}. Databáze rozpocet.db vzniká ve stejné složce."
LangString DESC_Desktop ${LANG_CZECH} "Přidá ikonu na plochu."
!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} $(DESC_Main)
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} $(DESC_Desktop)
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Delete "$INSTDIR\Rozpocet.exe"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\Odinstalovat.lnk"
  RMDir "$SMPROGRAMS\${APPNAME}"
  DeleteRegKey HKCU "${UNINSTKEY}"
  ; složka se smaže jen když je prázdná -> rozpocet.db, zalohy\ a chyby.log zůstanou
  RMDir "$INSTDIR"
SectionEnd

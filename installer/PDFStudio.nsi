; Per-user installer: no administrator rights needed.
Unicode true
!include "MUI2.nsh"
!define APP "PDF Studio"
!define VERSION "1.0.0"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFStudio"
Name "${APP}"
OutFile "..\dist\PDFStudio-Setup-${VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\PDF Studio"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "..\resources\images\app.ico"
!define MUI_UNICON "..\resources\images\app.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\PDFStudio.exe"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Arabic"

Section "Install"
  SetOutPath "$INSTDIR"
  File /r "..\dist\PDFStudio\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\PDF Studio.lnk" "$INSTDIR\PDFStudio.exe"
  CreateShortCut "$DESKTOP\PDF Studio.lnk" "$INSTDIR\PDFStudio.exe"
  WriteRegStr HKCU "${UNKEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNKEY}" "DisplayIcon" "$INSTDIR\PDFStudio.exe"
  WriteRegStr HKCU "${UNKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd

Section "Uninstall"
  ; user documents and settings in %APPDATA%\PDFStudio are kept
  Delete "$SMPROGRAMS\PDF Studio.lnk"
  Delete "$DESKTOP\PDF Studio.lnk"
  Delete "$INSTDIR\PDFStudio.exe"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir /r "$INSTDIR\_internal"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}"
SectionEnd

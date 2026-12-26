; See by Ear installer. SPDX-License-Identifier: GPL-3.0-or-later
Unicode true
!include "MUI2.nsh"
Name "See by Ear"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\See by Ear"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define UKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\SeeByEar"
!define MUI_ICON "${SRC}/icon.ico"
!insertmacro MUI_PAGE_LICENSE "${SRC}/LICENSE.txt"
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\SeeByEar.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Section
  SetOutPath "$INSTDIR"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  File /r "${SRC}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\See by Ear.lnk" "$INSTDIR\SeeByEar.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$DESKTOP\See by Ear.lnk" "$INSTDIR\SeeByEar.exe" "" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UKEY}" "DisplayName" "See by Ear"
  WriteRegStr HKCU "${UKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UKEY}" "Publisher" "Joshua Hildebrand"
  WriteRegStr HKCU "${UKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  Delete "$SMPROGRAMS\See by Ear.lnk"
  Delete "$DESKTOP\See by Ear.lnk"
  RMDir /r "$LOCALAPPDATA\Programs\See by Ear"
  DeleteRegKey HKCU "${UKEY}"
SectionEnd

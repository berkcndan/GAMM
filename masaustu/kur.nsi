; Windows kurulumu:  makensis -DKAYNAK=<hazır klasör> -DCIKTI=<GAMM-Kur.exe> kur.nsi
Unicode true
!include "MUI2.nsh"
!define KAYIT "Software\Microsoft\Windows\CurrentVersion\Uninstall\GAMM"
Name "GAMM"
OutFile "${CIKTI}"
InstallDir "$LOCALAPPDATA\Programs\GAMM"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
BrandingText "GAMM ${SURUM}"
!define MUI_ICON "gamm.ico"
!define MUI_UNICON "gamm.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\GAMM.exe"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Turkish"
VIProductVersion "${SURUM}.0"
VIAddVersionKey "ProductName" "GAMM"
VIAddVersionKey "FileDescription" "GAMM kurulumu"
VIAddVersionKey "FileVersion" "${SURUM}"
VIAddVersionKey "LegalCopyright" "GAMM"

!macro KAPAT
  nsExec::Exec 'taskkill /IM GAMM.exe'
  Sleep 2500
  nsExec::Exec 'taskkill /F /T /IM GAMM.exe'
  Sleep 500
!macroend

Section
  !insertmacro KAPAT
  ; Eski sürümün program dosyaları gider; veriler %APPDATA%\GAMM altında durur.
  RMDir /r "$INSTDIR\resources"
  SetOutPath "$INSTDIR"
  File /r "${KAYNAK}\*.*"
!ifdef KUCUK
  DetailPrint "Büyük parçalar indiriliyor, bağlantına göre birkaç dakika sürer..."
  SetDetailsView show
  nsExec::ExecToLog '"$INSTDIR\resources\python\python.exe" -u "$INSTDIR\resources\kur\tamamla.py"'
  Pop $0
  StrCmp $0 "0" indi
    MessageBox MB_OK|MB_ICONSTOP "Parçalar indirilemedi. İnternet bağlantını kontrol edip kurulumu yeniden çalıştır." /SD IDOK
    SetErrorLevel 2
    Abort
  indi:
  RMDir /r "$INSTDIR\resources\kur"
!endif
  WriteUninstaller "$INSTDIR\Kaldir.exe"
  CreateShortCut "$SMPROGRAMS\GAMM.lnk" "$INSTDIR\GAMM.exe" "" "$INSTDIR\resources\app\gamm.ico"
  CreateShortCut "$DESKTOP\GAMM.lnk" "$INSTDIR\GAMM.exe" "" "$INSTDIR\resources\app\gamm.ico"
  WriteRegStr HKCU "${KAYIT}" "DisplayName" "GAMM"
  WriteRegStr HKCU "${KAYIT}" "DisplayVersion" "${SURUM}"
  WriteRegStr HKCU "${KAYIT}" "DisplayIcon" "$INSTDIR\resources\app\gamm.ico"
  WriteRegStr HKCU "${KAYIT}" "UninstallString" '"$INSTDIR\Kaldir.exe"'
  WriteRegDWORD HKCU "${KAYIT}" "NoModify" 1
  WriteRegDWORD HKCU "${KAYIT}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  !insertmacro KAPAT
  ; Yalnızca kurduğumuz klasör; adı beklenen değilse dokunma.
  IfFileExists "$INSTDIR\GAMM.exe" 0 +2
  RMDir /r "$INSTDIR"
  Delete "$SMPROGRAMS\GAMM.lnk"
  Delete "$DESKTOP\GAMM.lnk"
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "GAMM"
  DeleteRegKey HKCU "${KAYIT}"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Sohbetlerin, notların ve ayarların da silinsin mi?" /SD IDNO IDNO kalsin
  RMDir /r "$APPDATA\GAMM"
  kalsin:
SectionEnd

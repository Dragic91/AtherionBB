; Atherion launcher installer hooks (Tauri NSIS bundler, tauri.conf.json bundle.windows.nsis.installerHooks).
; Clean uninstall (LAUNCHER.md addendum 2 "Safety"): the program folder, shortcuts and the uninstall entry always go;
; game files stay unless the player answers YES to the question below; the launcher's own data
; (%APPDATA%\Bronzebeard\Launcher, %LOCALAPPDATA%\Bronzebeard\Launcher: settings, session, logs, client-art cache; the
; folder names stay "Bronzebeard" since the 2026-11-15 rename so no data has to move) goes only when the "Delete the
; application data" box is ticked. Nothing runs in update mode (/UPDATE, self-update) and the silent default is NO (game
; files are never deleted by a silent uninstall).
;
; Rename migration (2026-11-15, "Bronzebeard Launcher" -> "Atherion Launcher"): productName and the exe name changed, so
; the installer's own folder, registry keys and shortcuts have new names. The Tauri identifier and the data folders did
; not change. When a previous "Bronzebeard Launcher" install exists (first install or self-update of 0.3.x), this hook
; stops it, removes its program files, shortcuts, uninstall entry and product key, and points an existing autostart entry
; at the new exe. Its data folders are shared with the new launcher and are left alone. A portable old install
; (portable.json next to the exe) is not touched, and /NOMIGRATE skips the step (tools/publish/check-installer.ps1 uses it
; so a test install never touches a real one).

!define BB_OLD_PRODUCT "Bronzebeard Launcher"
!define BB_OLD_BINARY "BronzebeardLauncher"
!define BB_OLD_PRODUCTKEY "Software\Bronzebeard\Bronzebeard Launcher"
!define BB_OLD_UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Bronzebeard Launcher"
!define BB_RUNKEY "Software\Microsoft\Windows\CurrentVersion\Run"
Var BbOldDir

!macro NSIS_HOOK_PREINSTALL
  StrCpy $BbOldDir ""
  ReadRegStr $BbOldDir HKCU "${BB_OLD_PRODUCTKEY}" ""
  ClearErrors
  ${GetOptions} $CMDLINE "/NOMIGRATE" $R9
  ${IfNot} ${Errors}
    DetailPrint "/NOMIGRATE: a previous ${BB_OLD_PRODUCT} install is left alone"
    StrCpy $BbOldDir ""
  ${EndIf}
  ${If} $BbOldDir != ""
  ${AndIf} $BbOldDir != $INSTDIR
  ${AndIf} ${FileExists} "$BbOldDir\${BB_OLD_BINARY}.exe"
  ${AndIfNot} ${FileExists} "$BbOldDir\portable.json"
    DetailPrint "Previous ${BB_OLD_PRODUCT} found in $BbOldDir: it is replaced by this install"
    !insertmacro CheckIfAppIsRunning "$BbOldDir\${BB_OLD_BINARY}.exe" "${BB_OLD_PRODUCT}"
  ${Else}
    StrCpy $BbOldDir ""
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ${If} $BbOldDir != ""
    SetShellVarContext current
    Delete "$BbOldDir\${BB_OLD_BINARY}.exe"
    Delete "$BbOldDir\uninstall.exe"
    Delete "$BbOldDir\feed.json"
    Delete "$BbOldDir\tools\mpqcli.exe"
    RmDir "$BbOldDir\tools"
    RmDir "$BbOldDir"
    ${If} ${FileExists} "$SMPROGRAMS\${BB_OLD_PRODUCT}.lnk"
      Delete "$SMPROGRAMS\${BB_OLD_PRODUCT}.lnk"
    ${EndIf}
    ${If} ${FileExists} "$DESKTOP\${BB_OLD_PRODUCT}.lnk"
      Delete "$DESKTOP\${BB_OLD_PRODUCT}.lnk"
    ${EndIf}
    DeleteRegKey HKCU "${BB_OLD_UNINSTKEY}"
    DeleteRegKey HKCU "${BB_OLD_PRODUCTKEY}"
    DeleteRegKey /ifempty HKCU "Software\Bronzebeard"
    ; autostart (bb_client::system::RUN_VALUE, value name unchanged): re-point it at the new exe, keep its arguments
    ReadRegStr $R0 HKCU "${BB_RUNKEY}" "Bronzebeard"
    ${If} $R0 != ""
      ${WordReplace} $R0 "$BbOldDir\${BB_OLD_BINARY}.exe" "$INSTDIR\${MAINBINARYNAME}.exe" "+" $R0
      WriteRegStr HKCU "${BB_RUNKEY}" "Bronzebeard" $R0
    ${EndIf}
    DetailPrint "Removed the previous ${BB_OLD_PRODUCT} install (settings, sign-in and game folders kept)"
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  ${If} $UpdateMode <> 1
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete the Atherion game files the launcher installed?$\r$\n$\r$\nYour settings, macros, screenshots and add-ons (WTF, Screenshots, Interface) are kept either way. Your original client copy is never touched." /SD IDNO IDNO bb_keep_game_files
      ExecWait '"$INSTDIR\${MAINBINARYNAME}.exe" --uninstall-game-files' $0
      DetailPrint "Game files removed (exit code $0)"
    bb_keep_game_files:
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $DeleteAppDataCheckboxState = 1
  ${AndIf} $UpdateMode <> 1
    SetShellVarContext current
    RmDir /r "$APPDATA\Bronzebeard\Launcher"
    RmDir "$APPDATA\Bronzebeard"
    RmDir /r "$LOCALAPPDATA\Bronzebeard\Launcher"
    RmDir "$LOCALAPPDATA\Bronzebeard"
    RmDir /r "$INSTDIR\data"
  ${EndIf}
  ; a portable install keeps its data next to the exe (portable.json); remove the marker so the folder can go
  ${If} $UpdateMode <> 1
    Delete "$INSTDIR\portable.json"
    RmDir "$INSTDIR"
  ${EndIf}
!macroend

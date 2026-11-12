; Bronzebeard launcher installer hooks (Tauri NSIS bundler, tauri.conf.json bundle.windows.nsis.installerHooks).
; Clean uninstall (LAUNCHER.md addendum 2 "Safety"): the program folder, shortcuts and the uninstall entry always go;
; game files stay unless the player answers YES to the question below; the launcher's own data
; (%APPDATA%\Bronzebeard\Launcher, %LOCALAPPDATA%\Bronzebeard\Launcher: settings, session, logs, client-art cache)
; goes only when the "Delete the application data" box is ticked. Nothing runs in update mode (/UPDATE, self-update)
; and the silent default is NO (game files are never deleted by a silent uninstall).

!macro NSIS_HOOK_PREUNINSTALL
  ${If} $UpdateMode <> 1
    MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete the Bronzebeard game files the launcher installed?$\r$\n$\r$\nYour settings, macros, screenshots and add-ons (WTF, Screenshots, Interface) are kept either way. Your original client copy is never touched." /SD IDNO IDNO bb_keep_game_files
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

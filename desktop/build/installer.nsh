; OMNIS V2.0 — Valorant-Style Obsidian-Black & Brushed-Gold Branded NSIS Installer
; Zero plain white boxes: branded splash card + dark Obsidian surfaces + gold/cyan accents.

!define MUI_BGCOLOR "080B12"
!define MUI_TEXTCOLOR "F2F6FC"
!define MUI_HEADERIMAGE_BITMAP_NOSTRETCH
!define MUI_WELCOMEFINISHPAGE_BITMAP_NOSTRETCH
!define MUI_HEADER_TRANSPARENT_TEXT
!define MUI_CUSTOMFUNCTION_GUIINIT OmnisDarkGuiInit

!ifndef BUILD_UNINSTALLER
  !define MUI_FINISHPAGE_TITLE "OMNIS V2 Is Ready"
  !define MUI_FINISHPAGE_TEXT "OMNIS V2.0 has been installed on your PC.$\r$\n$\r$\nClick Finish to launch OMNIS, activate your Living Core, and choose Local, Free-Tier OmniRoute, or Hybrid AI mode."
!endif

!macro customInstallMode
  ; Streamlined per-user install (zero UAC prompt, skips extra install-mode screen)
  StrCpy $isForceCurrentInstall "1"
!macroend

!macro customInit
  SetRegView 64
  ; Smooth Valorant-style Obsidian-Gold Splash Card on interactive launch (skipped in /S silent mode)
  IfSilent omnis_skip_splash
  InitPluginsDir
  File /oname=$PLUGINSDIR\omnis-splash.bmp "${PROJECT_DIR}\build\installerSplash.bmp"
  advsplash::show 1800 500 400 -1 "$PLUGINSDIR\omnis-splash"
  Pop $0
  omnis_skip_splash:
!macroend

!ifndef BUILD_UNINSTALLER
  !macro customWelcomePage
    !define MUI_WELCOMEPAGE_TITLE "OMNIS V2 — Personal Intelligence OS"
    !define MUI_WELCOMEPAGE_TITLE_3LINES
    !define MUI_WELCOMEPAGE_TEXT "Welcome to OMNIS V2.0 — your local-first AI operating system.$\r$\n$\r$\n  • Living Core AI — Local Ollama, Free-Tier OmniRoute && Hybrid BYOK$\r$\n  • Project Brain && Autonomous Workflow Studio$\r$\n  • Private Encrypted Second Brain && Analytic Intelligence$\r$\n$\r$\nClick Next to install OMNIS on your PC."
    !define MUI_PAGE_CUSTOMFUNCTION_SHOW OmnisDarkWelcomeShow
    !insertmacro MUI_PAGE_WELCOME
  !macroend
!endif

!macro customHeader
  !ifndef BUILD_UNINSTALLER
    Function OmnisDarkWelcomeShow
      SetCtlColors $mui.WelcomePage 0xF2F6FC 0x080B12
      SetCtlColors $mui.WelcomePage.Title 0xF0D68C 0x080B12
      SetCtlColors $mui.WelcomePage.Text 0xF2F6FC 0x080B12
    FunctionEnd
  !endif
!macroend

Function OmnisDarkGuiInit
  ; Paint main NSIS window and header chrome in Obsidian Black (#080B12) + Gold/White text
  SetCtlColors $HWNDPARENT 0xF2F6FC 0x080B12
  GetDlgItem $0 $HWNDPARENT 1034
  SetCtlColors $0 0x080B12 0x080B12
  GetDlgItem $0 $HWNDPARENT 1037
  SetCtlColors $0 0xD8B863 transparent
  GetDlgItem $0 $HWNDPARENT 1038
  SetCtlColors $0 0x9CAABC transparent
  GetDlgItem $0 $HWNDPARENT 1028
  SetCtlColors $0 0x9CAABC 0x080B12
  GetDlgItem $0 $HWNDPARENT 1256
  SetCtlColors $0 0xD8B863 0x080B12
FunctionEnd

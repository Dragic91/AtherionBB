# Z03 — CoA's changes to the Ascension client (baseline for restoring the original Bronzebeard UI)

Method (2026-11-11): `mpqcli 0.13.0 list -d -a` on all 78 archives of the pristine snapshot (E:\Bronzebeard\game\client,
CoA launcher release 2026-11-07-01). Ascension shut down 2026-09-04; every archive member dated **2026-09-05 or later**
is a CoA change. Ascension's own build is dated 2026-02-08 (oldest pre-shutdown member dates per archive are in the
detailed listings at E:\Bronzebeard\game\listings\detailed, outside git).

**Result: 323 post-shutdown members in 4 of 78 archives.** All other 74 archives are Ascension originals.

| Archive | CoA members | What |
|---|---|---|
| patch-B.MPQ | 318 | 272 loading screens, Descension login art/logo, 51 UI code/art files below |
| patch-M.MPQ | 2 | DBFilesClient\CreatureDisplayInfo.dbc (2026-10-02), CreatureModelData.dbc (2026-09-26) |
| patch-T.MPQ | 1 | DBFilesClient\CharBaseInfo.dbc (2026-09-17) — race/class combinations (inventory A04/A08) |
| patch-ZG.MPQ | 2 | DBFilesClient\ItemDisplayInfo.dbc (2026-10-13), Interface\Icons\INV_GrootCoin.blp |

Note: the client's `CLIENT-RELEASE.json`/`README.txt` describe revision 8 and do **not** match this install
(Ascension.exe, Extensions.dll and patch-B.MPQ hashes differ; patch-B is 228.8 MB, not 9.0 MB; none of the 289 loose
`Interface\GLUES` files exist). Treat those two files as stale.

## patch-B.MPQ — CoA UI changes (non-loading-screen)
- 2026-10-23  Interface\AddOns\Ascension_HelpUI\BugReport\BugReport.xml
- 2026-10-23  Interface\AddOns\Ascension_HelpUI\BugReport\BugReportFrameMixin.lua
- 2026-10-17  Interface\AddOns\Ascension_Manastorm\ManastormLoadoutFlyout.lua
- 2026-10-17  Interface\AddOns\Ascension_Manastorm\ManastormQueue.lua
- 2026-10-17  Interface\AddOns\Ascension_Manastorm\ManastormQueue.xml
- 2026-11-05  Interface\ChatFrame\UI-ChatIcon-Admin.blp
- 2026-11-05  Interface\ChatFrame\UI-ChatIcon-CM.blp
- 2026-11-05  Interface\ChatFrame\UI-ChatIcon-Dev.blp
- 2026-11-05  Interface\ChatFrame\UI-ChatIcon-GM.blp
- 2026-11-05  Interface\ChatFrame\UI-ChatIcon-Mod.blp
- 2026-11-05  Interface\FrameXML\ChatFrame.lua
- 2026-09-21  Interface\FrameXML\DressUpFrame.lua
- 2026-09-28  Interface\FrameXML\FrameXML.toc
- 2026-09-28  Interface\FrameXML\ItemRef.lua
- 2026-09-28  Interface\FrameXML\MailFrame.xml
- 2026-09-28  Interface\FrameXML\StaticPopup.lua
- 2026-10-17  Interface\FrameXML\UIParent.lua
- 2026-09-28  Interface\FrameXML\Util\GlobalOverwrites.lua
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseFilledV8.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseFilledV8_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseFilledV9.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseFilledV9_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseIcon.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDatabaseIcon_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDiscordFilledV9.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionDiscordFilledV9_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubFilledV8.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubFilledV8_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubFilledV9.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubFilledV9_h.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubIcon.blp
- 2026-09-21  Interface\GLUES\COMMON\DescensionGithubIcon_h.blp
- 2026-09-20  Interface\GLUES\COMMON\Glues-WoW-WotLKLogo_AS.blp
- 2026-09-20  Interface\GLUES\MainMenu\AscensionLogo.blp
- 2026-09-20  Interface\GLUES\loading.blp
- 2026-09-21  Interface\GlueXML\AccountLogin.lua
- 2026-09-28  Interface\GlueXML\AccountLogin.xml
- 2026-09-28  Interface\GlueXML\CharacterCreate.lua
- 2026-09-28  Interface\GlueXML\CharacterCreate.xml
- 2026-09-28  Interface\GlueXML\CharacterSelect.xml
- 2026-09-28  Interface\GlueXML\GlueDialog.lua
- 2026-09-28  Interface\GlueXML\GlueXML.toc
- 2026-09-28  Interface\GlueXML\RealmData.lua
- 2026-09-28  Interface\Glues\MainMenu\ConquestAzerothCore.tga
- 2026-09-28  Interface\SharedXML\Util\CharacterNames.lua
- 2026-09-28  Interface\SharedXML\Util\NewCharacterSetupUtil.lua

Groups: login/realm screen (AccountLogin.lua/.xml, RealmData.lua, GlueDialog.lua, Glues logo/MainMenu, Descension*
icons), character create/select + two-word names (CharacterCreate.lua/.xml, CharacterSelect.xml, CharacterNames.lua,
NewCharacterSetupUtil.lua, ChatFrame.lua, ItemRef.lua, MailFrame.xml, StaticPopup.lua, GlobalOverwrites.lua, *.toc),
DressUpFrame.lua, Manastorm queue/loadout (AddOns\Ascension_Manastorm), bug report (AddOns\Ascension_HelpUI\BugReport),
UIParent.lua, chat role icons (UI-ChatIcon-*).

## Restoration plan (P10.Z03)
1. For each CoA member, find the Ascension original: the same path in an archive earlier in the load order (patch-B's
   2026-02-08 members, patch-enUS*, locale-enUS) — the original may still be present and simply overridden.
2. DBCs: compare CoA's 4 tables with the next-earlier copy (`client_dbc.py diff`); CharBaseInfo decides A04/A08.
3. Build our own `patch-BB` release (feed, D-011) that restores originals or ships Bronzebeard versions, never editing
   the pristine snapshot. Server `DataDir/dbc` and client must carry the same DBC set (CLAUDE.md §3.3).

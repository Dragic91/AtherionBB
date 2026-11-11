# Client facts

## Origin (read first)
- Project Ascension shut down all WoW realms on 2026-09-04 19:00 PT / 2026-09-05 04:00 CEST after a settlement with Blizzard.
  WoW content was removed from ascension.gg, its socials and the launcher, which were repurposed for a new non-WoW game.
- **Ascension's own download is gone.** This project gets the client from the **Conquest of AzerothCore public bug-test launcher**
  (https://coa-development.org/, account required) or a group member's existing copy. Never point the old Ascension launcher at the snapshot.
- Blizzard's complaint alleges the Ascension client is a modified copy of the WoW client. Treat it as private and local:
  never commit, upload or redistribute it. Our own launcher (P16) never ships it.

## Layout (Ascension Launcher install)
- `C:\Program Files\Ascension Launcher\` holds `Ascension Launcher.exe`, `Repair.exe`, …
- `…\resources\client\` holds `Ascension.exe` (game, ~7.3 MB), `Wow.exe`, `WowError.exe`, `MMgr64.exe`, `Extensions.dll`,
  `Data\` (common.MPQ, common-2.MPQ, expansion.MPQ, lichking.MPQ, patch*.MPQ, `enUS\`…), `Interface\AddOns`, `WTF\`.
- The launcher keeps untouched `NAME.ORIGINAL` copies of archives it patched. `client_dbc.py --original` reads those.
- Build 12340 (3.3.5a). Start with `Ascension.exe`.

## Server connection
- `Data\<locale>\realmlist.wtf` → `set realmlist <server address>` (ASCII, no BOM). Remove stale `SET realmList` from `WTF\Config.wtf`.
- The realm-select screen draws realms from card rows (`refs/REALM_SETUP_GUIDE.txt` §2.4). Without one it shows a hardcoded
  "Conquest of Azeroth" card.
- "Switching Realm Data" + reload is normal.
- Other machines: `CoA.AllowRemoteClients = 1`, REALM_ADDRESS = LAN IP, Windows firewall + WSL port forwarding for 3724 and 8085.

## Two client profiles
| Profile | Folder | Use |
|---|---|---|
| pristine | `E:\Bronzebeard\game\client` | server data extraction, baseline login tests, protocol debugging |
| ultra-HD | `E:\Bronzebeard\game\client-hd` (robocopy of pristine + pack) | everyday play |

## Ultra-HD pack — "Ascension 3.3.5a – Bronzebeard Ultra-HD Mod Pack" v2.0
- Nexus Mods, World of Warcraft mod 886 (author fueryin_001). Two parts, extracted together. Needs a Nexus login, so a human downloads it.
- v2.0 loadout: `Patch-6.MPQ` (Ascension HD, from launcher), `Patch-ZZ10` Reznik's Shaders, `ZZ11` Reznik's Blood Mod,
  `ZZ12` Old World Music Rescore, `ZZ20` texture upscales, `ZZ21` Appletrey's HD models; HD icons (Interface);
  updated DXVK + custom `dxvk.conf`; optional ReShade 6.6.1 (add-on build) on Ascension.exe (Vulkan with DXVK, DX9 without), HOME = menu.
- v2.0 wants Ascension's HD patch present. Older posts said to remove Patch-5/6 first. Our installer keeps them unless `-RemoveAscensionHd`.
- Every added MPQ must have **no `DBFilesClient\` entries** (client and server DBCs must match). `04-install-ultra-hd.ps1 -Mpqcli` enforces this.
- Optional high-DPI fix: Ascension.exe → Properties → Compatibility → high DPI → "Application".
- The pack page may disappear after the shutdown. If it does, record it in docs/BLOCKERS.md and mark P13 `[-]`. Nothing else depends on it.

## CoA launcher (P2.1)

- Installed: `C:UsersDragic91DesktopConquestOfAzerothConquestOfAzeroth.exe`, Electron app, package `conquest-of-azerothcore-launcher` v0.7.6 (resources/app.asar → package.json).
- `launcher.config.json`: clientExecutable `Ascension.exe`, realmlist `logon.coa-development.org`, client manifest `https://launcher-api.coa-development.org/downloads/client/latest.json`, self-update via electron-updater generic provider at `…/downloads/launcher/`.
- User settings `%APPDATA%Conquest of AzerothCoresettings.json`: installPath `E:BronzebeardClient`, hdPatches true, launchBehavior close, clearCacheOnLaunch false.
- Downloads are staged as `<sha256>.part` in `<installPath>.coa-launcherdownloads`.
- Full behaviour study: `refs/coa-launcher-analysis.md`. UNVERIFIED until that file exists and is reviewed.
- Note: `hdPatches = true` means their launcher may add HD patch archives to the client; the pristine snapshot (P2.2) must record exactly which archives are present (UNVERIFIED which ones).

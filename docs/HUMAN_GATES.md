# Human gates — the only things an AI agent cannot do alone

The agent batches these and keeps working on everything else. The human does them in one sitting, then
ticks the box and fills the "Answer" line. The agent checks this file at the start of every session.

- [x] **H1 — The client (required).** Register at https://coa-development.org/ (captcha), download and install their launcher,
      let it download the full client. Write the launcher install path and the client folder (it contains Ascension.exe +
      Extensions.dll + Data\). Fallback: a client folder/archive from the old test rig. Answer: launcher `C:\Users\Dragic91\Desktop\ConquestOfAzeroth\ConquestOfAzeroth.exe` (v0.7.6) client `E:\Bronzebeard\Client` — 2026-11-11: download COMPLETE (release 2026-11-07-01, 199 files, 43.22 GB); snapshot taken in P2.2.
- [x] **H2 — Old rig DataDir (optional, saves hours).** WSL path of the rig's DataDir (dbc/ maps/ vmaps/ mmaps/), if it
      still exists. Answer: none on this machine (D-018)
- [ ] **H3 — Passwords.** Put real values for DB_PASS in `server/bronzebeard.env` (the agent never invents secrets
      that you'd need to remember). Answer: done / not done
- [ ] **H4 — Ultra-HD pack download.** Log in to Nexus Mods, download parts 1 + 2 of "Ascension 3.3.5a – Bronzebeard
      Ultra-HD Mod Pack" (WoW mod 886), extract both into one folder. Answer: folder `__________`
- [ ] **H5 — In-game acceptance session** (only for rows the agent could not auto-verify). Follow
      `docs/feature-inventory.md` rows marked `NEEDS-HUMAN`, save screenshots to `docs/evidence/`.
- [ ] **H6 — Irreversible decisions** the agent prepared but did not execute (listed below by the agent).
- [ ] **H7 — IDA Pro licence (optional).** IDA Pro 8.3+ with idalib, for ida-pro-mcp. If you don't have it, answer "no" and the
      agent uses Ghidra + a Ghidra MCP bridge, or skips P9.3. Answer: `__________`
- [x] **H8 — Install WSL2 + Ubuntu 24.04 (required, admin + reboot).** In an admin PowerShell: `wsl --install -d Ubuntu-24.04`, reboot, create the Linux user. Unblocks B-001. Answer: done 2026-11-11 by the agent at the owner's request (D-016)

### H5.1 — First login smoke test (P8.2) — can be done now, the server is running
1. Start `E:\Bronzebeard\game\client\Ascension.exe` directly (NOT through the CoA launcher — it would rewrite realmlist.wtf
   to logon.coa-development.org).
2. Log in with `BBADMIN` and the password from `E:\Bronzebeard\secrets\game-accounts.txt`.
3. Realm select: expected **one** realm card "Bronzebeard - Warcraft Reborn" with the Bronzebeard art and the text
   "A realm for the Original 9 Classes that goes beyond classic+…". Screenshot → `docs/evidence/H5-realm-select.png`.
4. Character create: expected only the 9 original classes (no Death Knight, no CoA classes), and e.g. Undead → Paladin and
   Hunter available. Screenshot → `docs/evidence/H5-char-create.png`. Note: the login screen still shows CoA's
   "Descension" branding (known, Z03 — replaced by our own patch later).
5. Create one character (any), enter the world, wait 30 s, log out. Tell the agent: what you saw at each step, and any
   error popup / Lua error text.
Answer: `__________`
- [ ] **H9 — Durable remotes for the code (important).** Both repos exist only on this PC (project repo `E:\Bronzebeard\repo` and
      the core with all `bb/*` fixes in `repo\core\azerothcore-wotlk-coa`). Interim safety: verified git bundles in
      `C:\Users\Dragic91\Bronzebeard-backups\<timestamp>\` (2026-11-12 01:30). Owner: create two PRIVATE GitHub repos (e.g.
      `bronzebeard` and `bronzebeard-core`, GPL-2.0 for the core) and tell the agent their URLs + allow pushing; production
      (P17) and P14.4 reproduce-from-scratch clone from them. Answer: `__________`
- [ ] **H10 — Launcher secrets backup + trust (P16.6).** (1) Back up offline (about 5 min, one script, audit L2; tested 2026-11-14 on a
      scratch target, `docs/evidence/P16-L2-signing-key-backup.txt`, details `docs/RUNBOOK.md` §9a):
      a. Plug in a USB stick (say `F:`). Pick a NEW backup passphrase (≥ 12 characters) and write it on paper / in your password
         manager — **not** on the stick.
      b. PowerShell in `E:\Bronzebeard\repo`: `powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish\backup-signing-keys.ps1 -Target F:\`
         → type the passphrase twice (hidden). It exports bb-feed-2026a and bb-updater-2026a (`bb-publish key-export`) and the code-signing
         PFX (re-protected with the same passphrase), re-opens each, signs a probe, and must end with `BACKUP: PASSED -> F:\bronzebeard-signing-backup-<ts>`.
      c. Drill: `... backup-signing-keys.ps1 -Drill -From F:\bronzebeard-signing-backup-<ts>` → passphrase once → must end with
         `RESTORE DRILL: PASSED` (restores into %TEMP% only and deletes it again).
      d. Unplug the stick and store it away from this PC. Repeat b–d after any key rotation; run c once a year.
      (2) On each of your PCs, as admin: `tools\publish\trust-codesign-cert.ps1` (check the thumbprint in launcher\README.md).
      (3) Installer: `launcher\target\installer\Bronzebeard-Launcher_0.3.4_x64-setup.exe`. Answer: `__________`

### H5.2 — In-game checks queued by P10 batches 6 and Z03 (one session, ~20 min)
Update the Standard profile in the launcher from the **test** channel to client **0.2.1** first. Save screenshots to `docs/evidence/private/`.
1. **Z03 login logo:** `Z03-13-login-0.2.1.png` (login screen before typing: silver "BRONZEBEARD" lettering centred above the account box,
   no frame/dwarf art/social icons), `Z03-14-login-0.2.1-hd.png` (same in Ultra-HD, once installed), `Z03-15-charselect-0.2.1.png`
   (Project Ascension logo kept). Then `Logs\MissingFiles.txt` must have no `BronzebeardLoginLogo` / `RealmTitles` line.
   - DONE by the agent 2026-11-21 (superseded branding: Atherion rebrand D-entry 2026-11-15): character select on the current client shows the Atherion WoW logo and realm title "Atherion - Warcraft Reborn" → `docs/evidence/private/Z03-15-charselect-current.png`; login screen on the current client (Ascension.exe started directly, no input): Atherion WoW logo above the account box, realm title "Atherion - Warcraft Reborn", no CoA branding → `Z03-13-login-current.png`. Ultra-HD profile `Logs\MissingFiles.txt` (2026-11-21 19:06): no logo or realm-title line, and all 72 lines also appear in the untouched base client's log.
2. **B03 altar markers:** world map with the purple figurine at the 4 altars (Azshara, Karazhan Crypts, Dalaran crater, Silithus) → `H5-B03-altars-map.png`.
3. **B06 creation choice:** create a character, screenshot the level-scaling choice → `H5-B06-creation.png`.
4. **G02 transmog toggle:** two clients; client B unticks the wardrobe toggle; screenshot A's chest as B sees it and as A sees it → `H5-G02-a.png`, `H5-G02-b.png`.
   - DONE by the agent 2026-11-21: two clients on two throwaway accounts (QAG2A wearer Qagwear, QAG2B viewer Qagview; both accounts deleted afterwards, client Config.wtf restored, their WTF account folders removed, 14 account-scoped rows the account delete left behind removed by hand, 0 orphans after). Qagwear wears Apprentice's Robe 56 with chest appearance 6720 (Neophyte's Robe) and sees the transmog; Qagview chose Disable Transmog at creation (character_appearance_settings 0,0) and sees the real purple robe → `docs/evidence/private/H6-G02-a-wearer-sees-transmog.png`, `H6-G02-b-viewer-transmog-off-sees-real-item.png`, `H6-G02-b-closeup.png`.
5. **G07:** new character, wait 30 s: no mail in the mailbox, no riding in the spellbook, no riding achievement → `H5-G07.png`.
6. **Onyxia (E02/M02, optional):** a level-60 character at the lair entrance enters; Onyxia shows level 63 → `H5-E02-onyxia.png`.
   - DONE by the agent 2026-11-21 (throwaway Qaonyxia, level 60 via console, erased): entered Onyxia's Lair (GM teleport), `.npc info` on Onyxia 10184 (boss_onyxia_coa): Level 63 → `docs/evidence/private/H6-E02-onyxia-*.png`. G03: the level-60 character's Path to Atherion PvE search for 'Onyxia' lists 7 tutorial entries (locked by progression, not hidden) → `H6-G03-onyxia-search-level60.png`.
7. **Inventory batch inv-ab (server side AUTO-VERIFIED 2026-11-14; UI only):**
   A03 tooltips of Frostbolt 1100116, Life Tap 1101454, Crusader Strike 1135395, Quick Shot 1121004, Bladestorm 1146924 → `H5-A03-tooltips-*.png`;
   A04 chargen with Troll Druid / Gnome Priest / Dwarf Shaman / Tauren Paladin selectable → `H5-A04-chargen.png`;
   A06 a class trainer window at level 10 → `H5-A06-trainer.png`; A10 character select shows Classic, talent/CA UI max level 60 → `H5-A10.png`;
   A11 the Prestige window from Chromie's gossip → `H5-A11-prestige.png`; B01 the Mystic Enchanting window with an Artifact slot → `H5-B01.png`;
   B02 the Enchant Collection window after a relog → `H5-B02.png`. (B03 markers and B06 creation choice: items 2 and 3.)

### H5.5 — Visual checks left by the UI-parity table (docs/systems/UI-parity.md, 2026-11-23)
Server side proven for all three; only the window itself has not been captured: the Dungeon Finder queue window (LFG),
the High-Risk toggle, and quest POI markers on the world map → `H6-P12-lfg.png`, `H6-P12-high-risk.png`, `H6-P12-quest-pois.png`.
- DONE by the agent 2026-11-24 (throwaway QAH55A / Qauiview, level 20 via console, account deleted, client config restored): all three captured.

### H5.3 — Done by the agent in game (2026-11-18, client 0.4.13, Kira + a throwaway warrior, erased)
A03 tooltips, A04 chargen combos, A06 trainer window, A10 expansion 0 / cap 60, A11 Prestige window, B01/B02 Mystic Enchants window,
B03 altar markers (both continents), B06 creation choice, F04 Ameer window + deleted-item recovery, G07 new character (no mail, riding,
own achievement). Screenshots in docs/evidence/private/H5-*.png. Still open for a human: G02 (needs two clients), G03 Onyxia page
(needs a level-60 character), Z02 Ultra-HD profile, H5.2 step 6 Onyxia.

### H5.4 — Done by the agent in game (2026-11-19, client 0.4.13, Kira + a throwaway Dwarf Paladin, erased)
A05 Character Advancement window and talent budget, A07 Paladin level-1 kit (Crusader Strike) and automatic Judgements at
4/12/28 with the 3/11/27 boundaries, F05 both owner checks (Prestige title copied to and worn by an alt, friend listed on an alt),
G01 Vanity collection and Wardrobe, G02 visibility choice present at creation and in the Wardrobe, G04 Portable Post Tube + Inbox
and both Scroll of Retreat outcomes. The three vanity items the test gave the throwaway were removed again from the account's
collection (backup 20261118-232455 state restored); no achievement, title or friend change remained. Screenshots in
docs/evidence/private/H6-*.png. Found and fixed: every Classic-account rider read "You have unlearned Wildcard Flying Mount" at each
login (core bb/wildcard-mount-login-notice). Still open for a human: G02 two-client screenshot, G03 Onyxia page, Z02 Ultra-HD.

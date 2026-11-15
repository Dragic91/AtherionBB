# Z03 — Restore plan: original Ascension/Bronzebeard client UI over CoA's changes

2026-11-12. Input: `Z03-coa-client-changes.md` (323 post-shutdown members). Output: **`Data\patch-ZYBB.MPQ`**
(**0.2.1**: 293 members, 231,210,356 bytes, sha256 `0805b222607fdc93ce7ad25d46d6834ef79bc6cb8f191405d87d1460b36ff322`,
**no `DBFilesClient\` entries**), published as client patch **0.2.1** on the private feed, channel `test`, sequence 4
(`tools/publish/releases/0.2.1-z03.toml`). Not promoted to stable. 0.2.1 replaces 0.2.0's invented login logo with the
client's own Bronzebeard realm-title lettering; every other member is byte-identical to 0.2.0 (seq 3, kept for rollback).
All open items of §7 are closed (2026-11-12, `docs/evidence/Z03-open-items.txt`, `docs/evidence/Z03-release-0.2.1.txt`).

Work tree (outside git): `E:\Bronzebeard\work\z03\` — `coa\patch-B` (CoA members), `carved\` (orphans), `orig\`
(reconstructed), `stage\` (archive content), `stage-manifest.tsv` (path, sha256, size, source, origin for all 294),
`out\patch-ZYBB.MPQ`, `client-test\` (scratch client), `logs\`, `shots\`. Scripts (no client content):
`client/patches/z03/` — paths in them point at that work tree.

## 1. Where the originals came from

| Source | What it gives | Evidence |
|---|---|---|
| **Orphaned data inside patch-B.MPQ** | Byte-exact pre-change members. CoA re-added some members with StormLib without compacting; the old data is still in the file but no block entry points to it. | `mpqscan.py`: 1597 blocks all referenced, 2 unreferenced ranges (33,876 B @1289279, 41,371 B @2516875). `mpqcarve.py` decoded 19 members from them; `matchcarved.py`: 16 identical to current members, 3 differ = previous versions of BugReport.xml, BugReportFrameMixin.lua, ChatFrame.lua. |
| **Data\patch-A.MPQ** (Ascension, 2026-02-08 / 06-24) | The 272 loading screens, `AscensionLogo.blp`, `Glues-WoW-WotLKLogo_AS.blp`, `loading.blp`. | Listings: every one of the 272 CoA loading screens has a patch-A copy (also CLIENT-RELEASE.json: "the originals are in patch-A.MPQ and locale-enUS.MPQ"). |
| **CoA's own generators** (`azerothcore-wotlk-coa`) | Exact list of CoA's edits, so they can be reversed. | `356aad0b2:apps/client-compat/patch_character_names.py` (two-word names, 12 members); `ffda863e4:modules/mod-manastorm-endless/client/build_keybind_patch.py` (UIParent hunk); CLIENT-RELEASE.json `descension.how` = "revision 7 member followed by the Descension block". |
| patch-enUS / -2 / -3, locale-enUS | Blizzard stock 3.3.5 only (Ascension replaced these paths in patch-B), so **not** the Ascension original. Used once: the stock `ChatFrame_SendTell` body. | Region `ChatFrame_ReplyTell`…`ChatFrame_DisplayUsageError` of the reconstructed Ascension file is identical to patch-enUS-3, so Ascension kept that area stock. |
| **CoA's old `patch-ZZ.MPQ`** (CoA repo, added `ffda863e4`, deleted `0487265f8`; read in a scratch folder only) | A second, independent CoA derivation of `UIParent.lua` and `StaticPopup.lua` (pre-names), used to check our reconstructions. | `docs/evidence/Z03-open-items.txt` §1–3 |

No other copy exists on this machine: `E:\Bronzebeard\Client\.coa-launcher\{backup,downloads,stage}` are empty, the
profiles share patch-B's hash, `refs-data` has no UI files. Rule kept: no third-party mirror was searched. (The CoA
repo's old patch-ZZ above holds CoA-derived copies, not originals.)

**Limit — resolved 2026-11-12** (`Z03-open-items.txt`):
- UIParent: CoA's `495ecb3b…` is **not** the Ascension original. It is patch-ZZ's UIParent minus the Manastorm hunk
  (brute force over all 2^10 hunk combinations: exactly one matches), i.e. CoA's own earlier state with 9 "local realm"
  hacks that CoA later dropped. Our `8ea7fa9e…` = the shipped member minus the documented hunk = the Ascension file.
- StaticPopup: patch-ZZ differs from ours by one CoA fix (`RESURRECT_NO_TIMER` in the text list) that the client's member
  never had. The "CoA build import" helpers are **Ascension's** (Ascension's own Conquest of Azeroth realm): they predate the
  names rebuild, appear in no commit of CoA's source (`git log -S`), and the same helper is in Ascension's pre-shutdown
  `CharacterAdvancementUtil.lua`. Classes 1–11 take the plain `ImportPendingBuild` path.
- No pristine byte-exact copy of these two files exists anywhere; the conclusion rests on the two independent CoA
  derivations agreeing on every non-documented line.

## 2. Decision per file

R = restored Ascension original · R* = reconstructed (CoA member minus every documented CoA hunk) · K = keep CoA's
version (not shipped) · BB = Bronzebeard version · N/A = left inert, not shipped.

| Member (patch-B, CoA date) | What CoA changed | Original source | Decision |
|---|---|---|---|
| GlueXML\AccountLogin.lua (09-21) | Appended "Descension: Login-Schirm" block: hides Ascension socials/manage-account, adds GitHub/Discord/DB buttons (CoA GitHub, Discord, workers.dev DB), relabels "Username", "Project Descension – Connection Help", moves Options/realm label. 231 lines. | CoA member up to the block (rev-7 bytes per CLIENT-RELEASE) | **R*** (block cut; 1836 → 1605 lines) |
| GlueXML\AccountLogin.xml (09-28) | `AccountLoginConquestLogo` texture (ConquestAzerothCore.tga) under the logo. | CoA member minus that element | **BB** (0.2.1): ConquestLogo removed; the original logo slot `AccountLoginLogo` (was `AscensionLogo`, 512×256 at CENTER+(0,220)) shows the client's own realm-title lettering `Interface\GLUES\RealmList\RealmTitles\Bronzebeard` (patch-A, not shipped; same BLP as the launcher's `realm-title-bronzebeard`), 500×61, TexCoords 0.015625–0.9921875 × 0.234375–0.7109375. No own art (0.2.0's `BronzebeardLoginLogo.tga` frame+wordmark and the realm-card layer behind it were removed). Kept BB deviation: Ascension's dead Facebook/Twitter/YouTube/Discord/Community/Manage-account/Join-Discord buttons `hidden="true"` (ascension.gg and its socials were repurposed). Label text = Ascension's original (§7). |
| GlueXML\RealmData.lua (09-28) | Obfuscated Ascension file; CoA prepended `k.VC[13] = GetCVar("realmList")` so the auth address comes from realmlist.wtf instead of Ascension's forced `51.210.230.10`. | none (obfuscated, no copy) | **K — required by our server**: the original connects to the dead Ascension address; with CoA's version the client reached 127.0.0.1 (screenshot Z03-03). |
| GlueXML\CharacterCreate.lua/.xml, CharacterSelect.xml, GlueDialog.lua, GlueXML.toc, FrameXML.toc, FrameXML\Util\GlobalOverwrites.lua, ItemRef.lua, MailFrame.xml, StaticPopup.lua, SharedXML\Util\NewCharacterSetupUtil.lua (09-28) | Two-word names: CoACharacterNames calls, second-name box, letters 12→25, wider boxes, toc line for CharacterNames.lua. | inverse of `patch_character_names.py` (`unnames.py`; every replacement must match the exact count or it aborts) | **R*** — two-word names **dropped** (see §3). |
| FrameXML\ChatFrame.lua (11-05) | 11-05: CoA staff badges (GM/DEV/MOD/CM/ADMIN, UI-ChatIcon-*.blp). 09-28: two-word whisper/`/friend` parsing, rewritten `ChatFrame_SendTell`. | carved pre-11-05 member (diff = badges only) → names reversed; `ChatFrame_SendTell` from patch-enUS-3 | **R*** |
| FrameXML\UIParent.lua (10-17) | Manastorm group-finder keybind guard (`IsInManastorm() or CanEnter(1)`). | reverse of `build_keybind_patch.py` OLD/NEW; checked against CoA's patch-ZZ copy | **R*** (hash `495ecb3b…` explained in §1: CoA's own earlier state, not the original) |
| FrameXML\DressUpFrame.lua (09-21) | Appended "Descension: Hintergrund" block (atlas backgrounds, OnShow hook). | CoA member up to the block | **R*** (187 → 117 lines) |
| AddOns\Ascension_HelpUI\BugReport\BugReport.xml, BugReportFrameMixin.lua (10-23) | Bug-tracker links `ascension.gg/bugtracker/view/` → `github.com/jealous-sound/azerothcore-wotlk-coa/issues/`; BOM dropped. | **carved originals, byte-exact** (@1308527, @1311010) | **R** |
| AddOns\Ascension_Manastorm\ManastormQueue.lua/.xml, ManastormLoadoutFlyout.lua (10-17) | Queue level guards, reward anchor, empty-flyout guard (= CoA overlay ffda863e4, hashes match). | none | **N/A-BB** (D-020): load-on-demand, loaded only by `Manastorm_LoadUI` on `ACTIVE_MANASTORM_UPDATED`/`IsInManastorm()`; `Manastorm.Enable = 0` on our server, so it never loads. Not shipped; removal stays a D-009 candidate. |
| Glues\MainMenu\AscensionLogo.blp (09-20) | "Project Descension" logo (also shown on character select). | patch-A 2026-02-08 | **R** (character select shows the Project Ascension logo again, Z03-05) |
| GLUES\COMMON\Glues-WoW-WotLKLogo_AS.blp, GLUES\loading.blp (09-20) | Descension logo / loading bar. | patch-A | **R** |
| GLUES\LOADINGSCREENS\* ×272 (09-21) | Descension-bannered loading screens. | patch-A (all 272 present) | **R** (none dropped) |
| GLUES\COMMON\Descension*.blp ×14, Glues\MainMenu\ConquestAzerothCore.tga, ChatFrame\UI-ChatIcon-*.blp ×5, SharedXML\Util\CharacterNames.lua | New CoA files, no original. | — | Left in patch-B, **unreferenced** after the restore (an MPQ cannot delete a lower archive's member). |
| patch-M/T/ZG DBCs (CreatureDisplayInfo, CreatureModelData, CharBaseInfo, ItemDisplayInfo), INV_GrootCoin.blp | DBC data. | — | **Not touched**: no DBC may change (client = server set). CharBaseInfo harmless per A04. |

## 3. Two-word character names — dropped

Live Bronzebeard (Ascension) used single-word names; the feature is CoA's (`356aad0b2`, client release
"descension-names"). The server still accepts both forms (ObjectMgr `CheckPlayerName`/`normalizePlayerName` keep the
space rules at our pin), so a single-word UI needs no server change. `bb_characters.characters` had 0 rows with a
space (0 characters at all on 2026-11-12) before the test, so no existing character becomes unreachable. Restored UI:
one "Name" box (Z03-07); a character `Zthreetest` was created through it (Z03-08). Optional follow-up for the lead:
server-side reject of spaced names, so a modified client cannot create one.

## 4. Archive name and load order

`Ascension.exe` builds the archive list from `Data\patch-*.MPQ` (table at VA 0x405AB0, string `patch-*.MPQ`
@0x9E2710), sorts it with `qsort` + comparator 0x401200 = `-SStrCmpI(a, b)` (case-insensitive). In-game probes with
two archives holding the same texture at `Interface\Glues\MainMenu\BronzebeardLoginLogo.tga`:

| Archives present | Shown | Result |
|---|---|---|
| patch-B + **patch-BB** | ours (Z03-01) | patch-BB beats patch-B |
| patch-BB + patch-ZY (green) | green (Z03-10) | later name wins: patch-BB would **lose** to patch-C…ZG for any shared path |
| patch-ZY (green) + Patch-ZZ10 (red) | red (Z03-11) | case-insensitive; the HD pack's `Patch-ZZ10…21` win over patch-ZY* |

So `patch-BB` does **not** load after patch-T/ZG. Chosen name **`patch-ZYBB.MPQ`**: after `patch-ZG` (last baseline
archive) and before `Patch-ZZ10` (Ultra-HD pack, which should keep its upscaled textures). Today no archive after
patch-B carries our paths, but patch-ZYBB also wins over T/M/ZG for any future override.

## 5. Validation and test

- Lua 5.1 (`luac5.1 -p`, WSL `lua5.1` 5.1.5, UTF-8 BOM stripped first as the client does): 11/11 Lua members OK.
  `xmllint --noout`: 5/5 XML members well-formed. `DBFilesClient` entries: 0.
- `mpqcli verify` only checks digital signatures ("archive has no signature" — same as every baseline archive, which
  are unsigned). Integrity was checked instead by extracting all 294 members back: 0 sha256 mismatches vs the stage
  manifest.
- Client test (`work\z03\client-test`: copy of the standard profile with the 78 MPQs **hard-linked from the
  launcher-managed standard profile** (D-030 allows profile↔profile links; nothing writes into an MPQ), WTF/Logs/Cache
  fresh; 1280×800 window), server 127.0.0.1, account BBPLAYER: login → realm select → character select → create →
  enter world → logout, then the same session without the patch.
- Logs, patched vs baseline: `GlueXML.log` identical, `LUA.txt` identical, `Error.txt` empty in both. `FrameXML.log`
  differs only by first-run `SavedVariables.lua` messages and by the baseline session having loaded
  `Ascension_CharacterAdvancement` (load-on-demand; its warnings are in the baseline). `MissingFiles.txt` (0.2.0): one new
  line, `Interface\Glues\MainMenu\BronzebeardLoginLogo.blp` — the client probes `.blp` before the `.tga`; gone in 0.2.1
  (the TGA is no longer referenced; the realm-title BLP is a baseline member).
- 0.2.1 (`build_mpq.sh 0.2.1`): validate 11 Lua / 5 XML OK, 0 DBC; read-back 293/293, 0 mismatches; member diff vs 0.2.0 =
  AccountLogin.xml changed + BronzebeardLoginLogo.tga removed, nothing else. 0.2.1 has **not** been run in game (H5, §8).

Screenshots (gitignored, `docs/evidence/private/`): Z03-00 before (CoA login, CoA char select), Z03-01 login with the
patch-BB name, Z03-02 login, Z03-03 realm select, Z03-04/05 character select, Z03-06/07 character create (class
picker, name box), Z03-08 character created, Z03-09 in world, Z03-10/11 order probes.

## 6. Release

`tools/publish/releases/0.2.0-z03.toml`: baseline layer (as 0.1.0) + `E:\Bronzebeard\build\client-overlay\0.2.0`
(`Data/patch-ZYBB.MPQ`). **Origin = `client` for the whole archive**: it is one file and 293 of its 294 members are
Ascension-derived; only `BronzebeardLoginLogo.tga` is our own art (`make_logo.py`: Plus Jakarta Sans OFL + the launcher
mark). Published 2026-11-11T23:21:31Z: test seq 3, 200 files, 46,639,485,509 bytes, 1 new object (231,300,529 B),
dbcSet `5608e1d5…d8e1`; `bb-publish verify` → `VERIFY FEED: OK`. Not promoted.

**0.2.1** (`tools/publish/releases/0.2.1-z03.toml`, overlay `E:\Bronzebeard\build\client-overlay\0.2.1`): built with
`client/patches/z03/build_mpq.sh 0.2.1` (stage → validate → mpqcli 0.12.0 create → read-back → overlay). The archive now
has no own art, so origin `client` is exact. Dry run + `diff` against test: only `Data/patch-ZYBB.MPQ` changed, same
dbcSet. Published 2026-11-12T05:09:28Z: test seq 4, 200 files, 46,639,395,336 bytes, 1 new object (231,210,356 B);
`verify --deep` → `VERIFY FEED: OK` (9 manifests, 399 objects). `03-verify-client.ps1` → `CLIENT VERIFY: PASSED`. Not
promoted. Rollback: `publish.ps1 rollback --channel test --to 0.2.0`.

## 7. Open items — all closed 2026-11-12

| Item | Result | Evidence |
|---|---|---|
| Login label "Ascension Account Email or Username" | **Original text, kept.** It is Ascension's own runtime string (no plaintext member assigns `ACCOUNT_NAME`; stock says "Account Name"); CoA's "Username"/"Remember Username" relabel lived in the Descension block we cut. Our authserver accepts the account name typed there. | `Z03-open-items.txt` §4 |
| Undocumented CoA hunks in 09-28 members | **None found.** UIParent hash mystery solved (CoA's expected hash = its own earlier hacked file); StaticPopup import helpers are Ascension's; the one extra CoA StaticPopup fix (patch-ZZ) was never in our client. Keyword scan of all staged members: no CoA project marker. | `Z03-open-items.txt` §2–3 |
| CoA changes kept for our server | Only `RealmData.lua` (`GetCVar("realmList")` instead of the dead Ascension address); left in patch-B, not shipped. | `Z03-open-items.txt` §5 |
| Manastorm addon + CoA-only files in patch-B | **Decision: stay, inert.** 0 references to the 15 CoA-only names in the effective UI; Manastorm never loads (`Manastorm.Enable = 0`, D-020). Removing them would rewrite patch-B, a baseline file (D-030). | `Z03-open-items.txt` §6 |
| Login logo = real Bronzebeard lettering, no invented art | **Done in 0.2.1** (§2 AccountLogin.xml row). Character select and the extension-error screen keep the restored Project Ascension logo, as on live. | `Z03-open-items.txt` §7, `Z03-release-0.2.1.txt` |

## 8. NEEDS-HUMAN (H5) — in-game look of 0.2.1

The agent did not start the client (no driving of the owner's desktop). Owner: update the launcher's Standard profile
from channel `test` (0.2.1), start the game, and save these screenshots to `docs/evidence/private/`:
1. `Z03-13-login-0.2.1.png` — login screen before typing: "BRONZEBEARD" silver lettering centred above the account box,
   not clipped, no orange frame, no dwarf art, no social icons; label "Ascension Account Email or Username".
2. `Z03-14-login-0.2.1-hd.png` — the same in the Ultra-HD profile (Patch-ZZ10…21 present; the lettering must still show).
3. `Z03-15-charselect-0.2.1.png` — character select after login (Project Ascension logo, unchanged from 0.2.0's Z03-05).
Then check `Logs\MissingFiles.txt` has no `BronzebeardLoginLogo` / `RealmTitles` line. Pass → propose Z03 VERIFIED.

## 9. 0.4.0 — Atherion (2026-11-15, D-040)

The owner renamed the server **Atherion**. patch-ZYBB **0.4.0** = 0.3.0 + the P21 auto-login glue + the Atherion client
branding; evidence `docs/evidence/ATHERION-realm-client.txt`, release `tools/publish/releases/0.4.0-atherion.toml`.

| What the player sees | 0.4.0 | How |
|---|---|---|
| Login logo (`AccountLoginLogo`) | owner's Atherion emblem, original slot geometry (512×256 at CENTER+(0,220), no TexCoords) | `Interface\Glues\MainMenu\AtherionLogo.blp`, BLP2 1024×512 raw BGRA + mips from `brand/atherion/client/AtherionLogo.png` (`build_client_art.py`, reproducible) |
| Login account label | "Account Name" (was Ascension's runtime "Ascension Account Email or Username") | literal `text=` in AccountLogin.xml |
| Character select logo | emblem (was Project Ascension) — supersedes §7's "keeps the Project Ascension logo" | CharacterSelect.xml → AtherionLogo |
| Extension-error screen, anything else using `AscensionLogo.blp` | emblem | the `AscensionLogo.blp` member = AtherionLogo bytes |
| `Glues-WoW-WotLKLogo_AS.blp` | emblem on transparent 1024² | `build_client_art.wotlk_logo_image()` |
| Start-up picture `GLUES\loading.blp` | gryphon art kept, Project Ascension plaque filled from the sky, emblem on top | `loadscreens.splash` |
| 293 loading screens (patch-A; 272 CoA had replaced + 21 it had not) | banner logo (Project Ascension / WoW plaques) → emblem in 290; 3 have no logo | `client/patches/z03/loadscreens.py` (below) |
| Realm card (image key `Atherion`) | the client's Bronzebeard card art under `RealmList\Atherion.blp`; title = realm name in the card's realm-title font (no `RealmTitles\Atherion`) | byte copy; needs `RealmCards.Image = "Atherion"` on the authserver |
| Shop addon / Vanity Store tooltip | "Atherion Shop", "... services on Atherion" | `client/addons/Bronzebeard_Shop`, `client/patches/p20/vanitystore.py` |

**loadscreens.py**: the parchment banner is byte-identical on every screen of a size, so the clean banner is rebuilt per
DXT block from the screens whose own logo does not cover that block (two passes); the logo = blocks that differ; its
plaque is fitted with the silhouette of the client's own `AscensionLogo.blp`; the banner goes back to clean parchment, the
plaque part that hangs into the art is refilled from the art below it (mirrored, feathered), and the emblem is drawn on
the plaque with the texture's pixel aspect. Screens whose art reaches into the banner are matched by the logo's own pixels
(Ascension reused a few logo images) or by sliding the standard plaque shapes; 11 screens with their own banners or
one-off logos use measured boxes (`MANUAL`). Only the DXT blocks that changed are re-encoded, in every mip level; all
other blocks stay byte-identical. Output never enters git (D-032).

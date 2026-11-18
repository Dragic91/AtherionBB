# Client UI audit: dead entry points on Atherion (2026-11-17)

Owner request (2026-11-17): check "all buttons everything" and remove UI that leads to systems that are off or absent
on Atherion. Follows the 0.4.9 Manastorm removal in `client/patches/z03/build_stage.py`. Read-only research: no client
file is in git, no MPQ was built, `build_stage.py` was not edited.

**Sources.** UI: the CoA patch-B members (`E:\Bronzebeard\work\z03\coa\patch-B`, byte-identical to the extracted
`msall\Interface` set) and, for files already staged, the current `work\z03\stage` (0.4.9). Server: core
`src/server/coa/AscensionCoAConfig.cpp` (SMSG_COA_CONFIG = rates + every `RegisterAscensionClientConfig` source),
`coa.conf.dist`, `mod-coa-challenges.conf.dist`, `coa_bugreport.conf.dist`, `server/conf/*.overrides.conf`,
`docs/feature-inventory.md`, `docs/systems/A00-core-classification.md`, `docs/systems/P20-shop-spec.md`. Client data
read from the server DataDir: `VanityCollection.dbc`, `GlobalStrings.dbc`, `Achievement_Category.dbc`.

## 1. Effective gates on Atherion

| Gate | Value on Atherion | Why |
|---|---|---|
| Player class | 1-9 only: `IsDefaultClass()` true, `IsCustomClass()` / `C_Player:IsHero()` false | `CoA.ClassModel = "wcr"`; A02/A08 VERIFIED |
| `C_GameMode` mask | 0 at login; Ironman / Survivalist / Nightmare only while a trial turns them on | `CoA.GameModeMask = 0`, `CoAChallenges.GameModes.Realm` empty, `PlayerToggle = 0` |
| `C_Realm.IsLive()` / `IsSeasonal()` / `IsPTR()` / `IsDevelopment()` | true / false / false / false | `CoA.RealmType = "live"` |
| `CONFIG_CHALLENGE_ENABLED` | true | `CoAChallenges.ChallengeEnabled = 1` |
| `CONFIG_CHALLENGE_CREATOR_ENABLED` | **false** | `CoAChallenges.ChallengeCreatorEnabled = 0` (D04 N/A-BB) |
| `CONFIG_<MODE>_HIDDEN` | Draft, Resolute, WildCard, Felforged, BuildDraft, Crusader hidden | `CoAChallenges.GameModes.Hidden` default |
| `CONFIG_MANASTORM_*` | false | `Manastorm.Enable = 0` |
| `CONFIG_ALLOW_TICKETS` | true (stock ticket system) | `CoAPlayerTicket.cpp:605` |
| `CONFIG_WEB_SHOP_ENABLED` | true | `Shop.Enable = 1` (P20) |
| `CONFIG_GROUP_FINDER_ENABLED`, `CONFIG_ABILITY_BROWSER_ENABLED`, `CONFIG_BUILD_DRAFT_ENABLED`, `CONFIG_LEGACY_CHARACTER_ADVANCEMENT_ENABLED`, `CONFIG_CHARACTER_CREATION_ARCHETYPES_ENABLED`, `CONFIG_RANDOM_ENCHANT_DISPLAY_LEGENDARY_ENCHANT_ON_CHARACTER_SHEET_ENABLED` | not sent (false/nil) | no server source registers them |
| Bug-report queue | **off**: a submit is answered `Disabled` | `CoABugReport.Enable = 0`, no override (`CoABugReport.cpp:103-108`) |
| Seasonal Points (item 97397) | not used; spending is refused | P20-shop-spec 5.1 |
| ascension.gg / db.ascension.gg / Ascension wiki | dead (sites repurposed) | CLAUDE.md 1 |

## 2. Dead entry points and action

| # | Entry point (where the player clicks) | Gate | State on Atherion | Action |
|---|---|---|---|---|
| A1 | Character select > Esc > **Manage Account**, **Community Site** | none | open `http://www.ascension.gg/login` and `http://www.ascension.gg` (GlobalStrings `AUTH_NO_TIME_URL`, `COMMUNITY_URL`) | remove both buttons (`EscapeMenu.lua`, already staged) |
| A2 | Trials (micro button / `/challenges`) > tabs **Custom Trials** and **Trial Builder** | `CONFIG_CHALLENGE_CREATOR_ENABLED` | greyed-out tabs (Trial Architect, D04 N/A-BB) | remove both rows from `Tabs` and both tab buttons; Gamemodes becomes tab 4 |
| A3a | Collections > Vanity: **Seasonal Points counter** (orb icon + "0"; click opens the Seasonal category) | none | always 0, currency not used | hide the four SP widgets (the Lua keeps writing to them, so hidden, not deleted) |
| A3b | Collections > Vanity > Filter > **Seasonal** | category flag 0x20000000 | 257 rows, all "Seasonal Reward / Seasonal Achievement Reward" (194 priced only in SP): unobtainable | remove filter row |
| A3c | Collections > Vanity > Filter > **Azzar Faire** | category flag 0x80000000 | 581 rows from the Azzar Faire Lucky Box / Faire vendors; the vendors are missing (`refs/parity/P19-creatures.tsv`) and the items have no source on Atherion (P19 rows "not obtainable ... another Ascension realm's item") | remove filter row |
| A4 | Collections > Character Advancement footer > **Share Build** | none | copies an `ascension.gg/v2/builder/...` link (`CharacterAdvancementUtil.GetBuildWebURL`; tooltip "link to the Ascension.gg Web Builder") | comment the button out (no Lua references it; Import Build stays) |
| A5 | Slash `/db`, `/database`, `/web`, `/wiki` | none | open db.ascension.gg, ascension.gg, the Ascension wiki | remove the handlers (`/shop`, `/store` stay: Bronzebeard_Shop re-binds them to our shop) |
| A5 | Slash `/wcroll` | Wildcard | silent no-op (WildCardUtil returns early); COA-ONLY system | remove handler + `SLASH_WCROLL1` |
| A6 | Esc > Key Bindings > **"CoA Multicast Bindings"** (6 rows) | none | drive `CoAMultiCastActionBarFrame`, the CoA Necromancer summon bar (`Ascension_CoAResources/ClassResources.lua:178-187`) | comment out the 6 bindings |
| B1 | Help (?) > **Bug Report** tab, and `/bug`, `/bugreport`, `/reportbug` | none (server: `CoABugReport.Enable`) | the report form submits into a disabled queue (error "Disabled"); `CoABugReport.Enable = 0` in the installed `etc/modules/coa_bugreport.conf`, no override in `server/conf` (checked 2026-11-18) | **removed in 0.4.10** (decided 2026-11-17, `build_stage.py` B1 block; players report through the launcher Bugs page). Checked 2026-11-18 in the stage: the `BUG_REPORT` tab and `SlashCmdList["BUGREPORT"]` are gone; the untabbed Bug Report panel and `BugReportFrame` stay hidden (no other caller in patch-B). The unused static `ReportBugButton` in `HelpMenu.xml` inherits a template that does not exist (`HelpMenuButtonTemplate`), so it draws nothing. Talk to a GM and Lost Item stay. In game: not yet checked |
| — | Group Finder > The Manastorm; stats panel Manastorm section; vanity Manastorm filter | `CONFIG_MANASTORM_ENABLED` | off | already removed in 0.4.9 |

### In-game look needed

| # | What | Exactly what to open | Decide |
|---|---|---|---|
| C1 | Help (?) > **Submit Feedback** | `FeedbackFrameMixin:SubmitFeedback` calls `SubmitGameFeedback(rating, text)`, a C function in `Extensions.dll` (Lua table entry at VA 0x105ea3ac -> 0x1025bb00). Disassembly (objdump, read-only): it builds a packet with **opcode 0x735** (`push 0x735` at 0x1025bcaf), writes the rating (uint32), a has-text flag and the text, and sends it. The core has no handler, opcode name or constant for 0x735 (no `0x0735`/`0x735` anywhere in `src/` or `modules/`), so the packet ends in the generic "Consumed Ascension extension packet" path and `SUBMIT_GAME_FEEDBACK_RESULT` is never sent: the feedback is dropped and the window never confirms | **removed in 0.4.11** (2026-11-18): the tab is gone from `HelpMenuMixin.lua` (`OnTabSelected` compares against a nil id, safe); `FeedbackFrame` stays loaded but has no other opener. Poll moves to tab index 4 under the second divider, and that divider now shows only together with the Poll tab |
| C2 | Trials > **Challenges** tab | Open it on a level-1 and on a level-60 character | empty on both = dead (remove like A2); otherwise fine |
| C3 | Achievements > top-level categories Azzar Faire (2001), Nightmare Mode (12000), Brawler's Guild (15141), Atherion Seasonal (16135), Horizontal Tier Token Progression (20000), Horizontal PvP Progression (20001), Felforged (80000) | listed in game on 0.4.10 (results below; Felforged was not reported) | checked 2026-11-18 per category against the server DataDir DBCs (Achievement, Achievement_Category, Achievement_Criteria) and `bb_world` / `bb_characters` (table 5) | **0.4.11 hides 2001, 15141 and 80000 with their subcategories** in our own `client/framexml/Atherion_AchievementCategories.lua` (`hooksecurefunc` on `AchievementFrameCategories_GetCategoryList`, installed on `ADDON_LOADED` of Blizzard_AchievementUI). `Achievement_Category.dbc` and the signed addon are unchanged. **Kept**: 12000, 16135, 20000, 20001 (they hold achievements a player can earn on Atherion) |

## 3. Edits (ready to paste after the 0.4.9 block)

Dry-run on 2026-11-17 against `work\z03\stage` (0.4.9) and `coa\patch-B` with a copy of `reword()`: every `old`
matched its count; every touched Lua file passes `luac -p` before and after; every XML file is well-formed (xmllint)
before and after. The B1 calls are last so they can be left out. Staged files (old strings taken from the stage):
`EscapeMenu.lua`, `VanityStore.lua`, `ChatFrame.lua`; all others come from patch-B.

```python
# 0.4.10 (owner 2026-11-17: "check all buttons everything", docs/systems/CLIENT-UI-AUDIT.md): entry points that lead
# to systems that are off or absent on Atherion. XML blocks are commented out (<!-- -->), Lua blocks wrapped in
# --[==[ ]==] or deleted; nothing that other code indexes is renumbered except the Trials tab row (see A2).
# A1 Character select > Esc menu: Manage Account / Community Site opened ascension.gg (AUTH_NO_TIME_URL, COMMUNITY_URL)
reword('Interface\\SharedXML\\EscapeMenu.lua', [(
    '    self:AddButton(MANAGE_ACCOUNT, EscapeMenuSection.Options, function()\n'
    '        LaunchURL(AUTH_NO_TIME_URL)\n'
    '    end)\n'
    '\n'
    '    self:AddButton(COMMUNITY_SITE, EscapeMenuSection.Options, function()\n'
    '        LaunchURL(COMMUNITY_URL)\n'
    '    end)\n',
    '', 1)], 'character-select menu without the ascension.gg Manage Account / Community Site buttons')
# A2 Trials: Custom Trials + Trial Builder tabs are greyed out (CONFIG_CHALLENGE_CREATOR_ENABLED = 0, D04 N/A-BB).
#    Tabs table and tab buttons go together: Gamemodes becomes tab 4 (PanelTemplates finds ChallengesFrameTab1..4).
#    The only OpenTab(4)/(5) callers live in the Custom Trials / Trial Builder frames, which can no longer be shown.
reword('Interface\\AddOns\\Ascension_ChallengesUI\\ChallengesUI.lua', [(
    '\t{ key = "CustomTrialsTab", check = TrialCreatorEnabled },\n'
    '\t{ key = "TrialEditorTab", check = TrialCreatorEnabled },\n',
    '', 1)], 'Trials window without the Trial Architect tabs')
reword('Interface\\AddOns\\Ascension_ChallengesUI\\ChallengesUI.xml', [
    ('            <Button name="$parentTab4" parentKey="Tab4" text="CUSTOM_TRIALS"',
     '            <!-- Atherion: no Trial Architect (CONFIG_CHALLENGE_CREATOR_ENABLED = 0)\n'
     '            <Button name="$parentTab4" parentKey="Tab4" text="CUSTOM_TRIALS"', 1),
    ('            <Button name="$parentTab6" parentKey="Tab6" text="GAMEMODES" inherits="CharacterFrameTabButtonTemplate" id="6">\n'
     '                <Anchors>\n'
     '                    <Anchor point="LEFT" relativeTo="$parentTab5" relativePoint="RIGHT" x="-16"/>\n',
     '            -->\n'
     '            <Button name="$parentTab4" parentKey="Tab4" text="GAMEMODES" inherits="CharacterFrameTabButtonTemplate" id="4">\n'
     '                <Anchors>\n'
     '                    <Anchor point="LEFT" relativeTo="$parentTab3" relativePoint="RIGHT" x="-16"/>\n', 1),
], 'Trials window without the Trial Architect tab buttons; Gamemodes is tab 4')
# A3 Vanity store: Seasonal Points counter (item 97397, not used on Atherion; spending it is refused by the server) and
#    the Seasonal / Azzar Faire filters (VanityCollection.dbc: 257 "Seasonal Reward" rows, 581 Azzar Faire rows; no
#    source for either on Atherion). Filters are matched by flag, not by position.
reword('Interface\\AddOns\\Ascension_VanityCollection\\VanityStore.lua', [
    ('\t{ name = SEASONAL, flag = Enum.VanityCategory.Seasonal },\n', '', 1),
    ('\t{ name = AZZAR_FAIRE, flag = Enum.VanityCategory.AzzarFaire },\n', '', 1),
    ('\tOpenStoreCollectionToCategory(Enum.VanityCategory.Seasonal)\nend)\n',
     '\tOpenStoreCollectionToCategory(Enum.VanityCategory.Seasonal)\nend)\n'
     '-- Atherion: no Seasonal Points\n'
     'Store.SPCounter_BackgroundTexture:Hide()\nStore.SPCounter_Icon:Hide()\nStore.SPCounter_Text:Hide()\n'
     'Store.SPCounterHintButton:Hide()\n', 1),
], 'vanity store without Seasonal Points and the Seasonal / Azzar Faire filters')
# A4 Character Advancement: Share Build copied an ascension.gg/v2/builder link (CharacterAdvancementUtil.GetBuildWebURL)
reword('Interface\\AddOns\\Ascension_CharacterAdvancement\\CharacterAdvancement.xml', [
    ('                            <Button name="$parentShareBuildButton"',
     '                            <!-- Atherion: Share Build copied an ascension.gg build planner link\n'
     '                            <Button name="$parentShareBuildButton"', 1),
    ('                            </Button>\n\n                            <Button name="$parentImportBuildButton"',
     '                            </Button>\n                            -->\n\n                            <Button name="$parentImportBuildButton"', 1),
], 'Character Advancement without the ascension.gg Share Build button')
# A5 Slash commands: /db /database /web /wiki opened db.ascension.gg / ascension.gg; /wcroll is Wildcard (COA-ONLY)
reword('Interface\\FrameXML\\ChatFrame.lua', [
    ('SlashCmdList["ASCENSIONDATABASE"] = function(msg)\n',
     '--[==[ Atherion: /db, /database and /web opened db.ascension.gg and ascension.gg\n'
     'SlashCmdList["ASCENSIONDATABASE"] = function(msg)\n', 1),
    ('SlashCmdList["ASCENSIONWEB"] = function(msg)\n\tOpenAscensionURL("")\nend\n',
     'SlashCmdList["ASCENSIONWEB"] = function(msg)\n\tOpenAscensionURL("")\nend\n]==]\n', 1),
    ('SlashCmdList["ASCENSIONWIKI"] = function(msg)\n'
     '\tif string.isNilOrEmpty(msg) then\n'
     '\t\tOpenAscensionWikiURL("wiki")\n'
     '\t\treturn\n'
     '\tend\n'
     '\tOpenAscensionWikiURL("wiki/Special:Search?query="..msg:gsub("%s", "+").."&scope=internal&navigationSearch=true")\n'
     'end\n\n', '', 1),
    ('SlashCmdList["WCROLL"] = function()\n'
     '\tWildCardUtil.ShowRollDiceFromSlashCommand()\n'
     'end\n'
     'SLASH_WCROLL1 = "/wcroll"\n\n', '', 1),
], 'no /db, /database, /web, /wiki (Ascension websites) and no /wcroll (Wildcard)')
# A6 Key Bindings: "CoA Multicast Bindings" (6 rows) drive CoAMultiCastActionBarFrame, the CoA Necromancer summon bar
reword('Interface\\FrameXML\\Bindings.xml', [
    ('    <!-- CoA function key bindings -->\n',
     '    <!-- CoA function key bindings -->\n    <!-- Atherion: no CoA classes, so no CoA multicast bar\n', 1),
    ('        CoAMultiCastActionBarFrame:ActionButtonDown(6)\n        end\n    </Binding>\n',
     '        CoAMultiCastActionBarFrame:ActionButtonDown(6)\n        end\n    </Binding>\n    -->\n', 1),
], 'Key Bindings without the CoA Multicast section')
# B1 (owner choice, apply only while CoABugReport.Enable = 0): Help > Bug Report and /bug, /bugreport, /reportbug lead
#    to a form whose submit the server answers "disabled" (CoABugReport.cpp Submit without ReportService)
reword('Interface\\AddOns\\Ascension_HelpUI\\HelpMenu\\HelpMenuMixin.lua', [(
    '\ttab = tabSystem:AddTab(BUG_REPORT, panelParent.BugReportPanel)\n\ttab:SetIcon("helpicon-bug")\n', '', 1)],
    'Help menu without Bug Report (server bug-report queue is off)')
reword('Interface\\FrameXML\\ChatFrame.lua', [(
    'SlashCmdList["BUGREPORT"] = function()\n'
    '\tAscensionHelpUI_LoadUI()\n'
    '\tBugReportFrame:SetShown(not BugReportFrame:IsShown())\n'
    'end\n\n', '', 1)], 'no /bug, /bugreport, /reportbug (server bug-report queue is off)')
```

Safety notes:
- **A2**: `ChallengesFrameMixin` indexes `Tabs[i]` and `self["Tab"..i]` together, so the table loses two rows and the
  XML keeps exactly `Tab1..Tab4` (Gamemodes renamed from Tab6). The Custom Trials / Trial Builder frames stay (hidden)
  and their `OpenTab(4)` / `OpenTab(3)` calls are unreachable. No other file refers to `ChallengesFrameTab*`;
  `BuildCreatorTemplates.xml:408` opens tab 2 (Rewards), unchanged.
- **A3**: filters are matched by `flag` / by `name` (`VanityStore.lua:1236-1254`), never by position; the dev-only
  `PURCHASABLE` insert at index 3 is unaffected. `UpdateBalance` still writes to the hidden SP text; nothing re-shows it.
- **A4/A6**: the commented XML blocks contain no `--`, so the comments are well-formed (checked with xmllint).
- **A5**: chat resolves slash commands from `SlashCmdList` keys at use time; a missing key gives "unknown command".
  Bindings saved for a removed command (A6) are ignored by the client.
- **B1**: `HelpMenuPanelTemplate` is `hidden="true"`, so the untabbed Bug Report panel never shows; the tab-layout gap
  is index-based (2 and 4), so Submit Feedback takes Bug Report's place under the second divider.

## 4. Checked and fine (no action)

| Entry point | Gate | State on Atherion |
|---|---|---|
| Micro menu: Character, Spellbook, Collections (Talent), Achievements, Quest Log, Social, Group Finder, Path to Ascension, Trials, Game Menu, Help | level / none | live systems (G03 Path to Ascension, `PathToAscension.RealmProfile = 5`; D01 Trials) |
| Micro menu: Draft / Wildcard dice button | `DraftUtil.HasAnyPicks()` or a Wildcard roll | never shown |
| Micro menu: PvP button | `hidden="true"` | never shown (Group Finder holds PvP) |
| Collections tabs: Character Advancement, Vanity, Mystic Enchants, Wardrobe | class / game mode | shown, live (B01, G01) |
| Collections tabs: Hero Architect, Skill Cards; CoA talent frame | `IsHero()`, WildCard/Draft, `IsCustomClass()` | never shown |
| Character frame tabs (Character, Pets, Reputation, Skills, Currency); side tabs (Stats, Titles, Equipment Manager, Mystic Enchants) | `IsCustomClass()` for the ME side tab | shown, live |
| Stats panel: PvE Power / PvP Power (max level), Prestige level | level | live (PvE Power items in the WCR cache, P19-I2i; A11) |
| Spellbook tabs (Spells, Pet, Trade Skills, side tabs) | server spell tabs | live |
| Group Finder tabs: Dungeons, PvP, Ruleset, Weekly Keystone | level | live (E03, E06, E04, E01) |
| PvP: Quick Match, Rated, skirmish 1v1/2v2/3v3 | level / max level | live (E06) |
| Trials tabs: Trials, Rewards, Gamemodes | `CONFIG_CHALLENGE_ENABLED` | live; Gamemodes lists Ironman, Survivalist, Nightmare (trial-driven, rows locked) |
| Trials > Rewards: Build Master store button | `IsHero()` | hidden |
| Help: Talk to a GM, Stuck, Lost Item, Poll | `CONFIG_ALLOW_TICKETS`, F04, poll count | live; Poll only with questions |
| Game menu (in game): GM Help, Interface, Key Bindings, Quick Keybind, Macros, AddOns | none | live (Discord removed in 0.4.2) |
| Interface Options: Draft panel | Draft/BuildDraft active | never added |
| Unit menus: Artwork (dragon border), Reset Resource Positions, Loot Specialization, PvP risk entries, RAF | saved positions / loot spec / RAF link | client-side or gated |
| Minimap: world map, LFG eye, layer picker, battlefield | CVar, `GetZoneInstanceList() > 1` | stock or self-hiding |
| Slash `/shop`, `/store` | — | Bronzebeard_Shop re-binds to our shop (`Bronzebeard_Shop.lua:329-330`) |
| Slash `/challenges`, `/enchantspec`, `/version`; `/bdraft` | — / `IsDevelopment()` | live / not registered |
| Character select: Enter World, Delete, Change Realm, Inactive toggle, Billing warning, Upgrade Account | stock | stock (billing/upgrade hidden) |
| Character create: class picker, class guide, Switch Classes, archetypes | `wcr`, `IsDevelopment()`, realm name "Area 52 - Free-Pick" | 9 classes (A02 VERIFIED); others hidden |
| Realm list card select (purchase link to ascension.gg/shop) | `purchaseRequired` | card is unlocked (A01 VERIFIED) |
| Inspect frame tabs (Character, PvP, Build; side Stats / ME) | `CONFIG_CHARACTER_ADVANCEMENT_BUILD_INSPECT_ENABLED` (true) | live; inspect Manastorm stats removed in 0.4.9 |
| Season Collection, Wildcard, Draft, Skill Cards, Hero Architect, PTR Feedback, Rotation Studio addons | no caller / game mode / `IsPTR()` / no `.toc` | unreachable |
| `ToggleLFDParentFrame` low-level branch `C_Manastorm.CanEnter(1)` (staged `UIParent.lua:718`) | C side | at worst opens the PvE frame with Dungeons greyed (level < 15); left as is |
| Text hyperlinks `ascensionweb:` / `db.ascension.gg` (`HyperlinkUtil.lua:294`, `UIPanelTemplates.lua:529`) | only when a text holds such a link | not an entry point; texts are handled by `atherion_strings.py` |

Not touched on purpose: the AddOn list still names the always-loaded but inert `Ascension_WildCard` /
`Ascension_RandomModeShared` (removal needs `.toc`/load changes plus the server's secure-addon list,
`AscensionCompat.cpp:8531`); the Share Build copies in `Ascension_CharacterAdvancementSeason9` and `Ascension_CoATalents`
(loaded only for Hero / CoA classes).

## 5. Achievement categories (C3, checked 2026-11-18)

Per top-level category (subcategories included): achievements, criteria by type, whether a criterion can progress on
Atherion, and character rows. Criteria types 0/28/54/110 progress only with an `achievement_criteria_data` row
(P7-boot-errors §1); 27 needs the quest, 36/41 an item with a source (vendor, loot, quest reward), 68 a spawned object,
43 a reachable area.

| Category | Achs | Evidence | Decision |
|---|---|---|---|
| 2001 Azzar Faire (2002-2008) | 241 | 26 quest criteria: 0 quests exist; 19 item criteria: items exist, 0 with a source; 15 use-object: 0 spawned; 115 kill: 0 creatures spawned, 0 data rows; explore 2000-2009 = Azzar Faire island zones; emote/spell criteria: 0 data rows; 0 earned, 0 progress | **hide** |
| 15141 Brawler's Guild (15142-15151) | 71 | 60 meta (type 8), 4 own-item: items exist, 0 with a source; 1 kill: not spawned, no data; 0 earned, 0 progress | **hide** |
| 80000 Felforged (79999, 80001-80025) | 721 | 625 quest criteria: 0 quests exist; 66 own-item: 0 with a source; 5 reach-level rows need `achievement_coa_game_mode_felforged`, but Felforged is in `CoAChallenges.GameModes.Hidden` and no `coa_challenge_definition` row has its mode (only 0, 2 = trial 50 Ironman, 256 = trial 61 Nightmare); 0 earned | **hide** |
| 12000 Nightmare Mode (12001-12006) | 1025 | 18000 "Nightmare Mode: Level 60" has data `achievement_coa_game_mode_nightmare`, and trial 61 turns Nightmare on (D01): earnable. The 1031 boss kills have no data rows yet (P7 "Remaining"), the level-70 ones are above the cap | keep |
| 16135 Atherion Seasonal (15105, 16133) | 1027 | renamed "Ascension Seasonal"; stock criteria (quests, rares, auctions, Mystic Enchant reforges, reach level), 343 kill criteria with data; Kira and Testiko already earned 16904-16910 (Current Season), 106 progress rows | keep |
| 20000 Horizontal Tier Token / 20001 Horizontal PvP Progression | 204 / 42 | all own-item criteria (type 36, no data needed), minimum 1 criterion; 2,063 of 4,147 and 672 of 1,344 items have a source on Atherion (tier/PvP pieces), so owning one completes the achievement. The vendor unlock they stand for is not built (E02-f, owner) | keep |

Scripts (scratch, not in git): DBC reader and SQL in the session scratchpad; DBC origin `~/bb-runtime/run/data/dbc`
(`Achievement_Category.dbc` sha256 b0294a3c…, 245 rows, from patch-M.MPQ).

## In-game results (2026-11-18, client 0.4.10, Kira level 22)
- Group Finder: only Dungeon Finder (Manastorm tab gone). Mythic+ tab greyed at level 22: correct (needs level 60, Ascension_LFG.lua).
- Stats panel: no Manastorm section.
- Trials: tabs Trials / Rewards / Challenges / Gamemodes (Trial Architect tabs gone). C2: Challenges lists entries (Partner Up!, Solitary Struggle, ...): keep.
- C3 Achievements: top-level Azzar Faire, Nightmare Mode, Brawler's Guild, Atherion Seasonal, Horizontal Tier Token / PvP Progression are listed. They come from Achievement_Category.dbc (shared client+server set); removing them is an owner decision (it hides their achievements too).
- C1 Submit Feedback: not checked in game.

## 6. Client 0.4.12 (2026-11-18, found in game)

| # | Entry point | Evidence | Action |
|---|---|---|---|
| D1 | Path to Atherion > **Mentor System** tab (Find a Mentor list, Become a Mentor toggle, mentor specializations) | the core has no mentor system: no handler or name for the C_Tutorial mentor requests (`git grep -iw mentor` in `src`/`modules` finds only an item name), so `QueryActiveMentors` never answers and `ToggleMentorStatus` never confirms | **removed**: `PathToAscension.lua` no longer adds the tab (Keyword Appendix keeps `categoryID -2`); the hidden `MentorPanel` stays loaded with no opener. `PathObjectiveItemMixin.lua`: no mentor-requirement icon / "required to become a Mentor" tooltip |
| D1b | Other mentor entry points | checked patch-B Lua/XML: no slash command, no unit-menu entry, no LFG entry, no green-flag toggle outside the Path addon (`TutorialUtil.CanChangeMentorStatus` is only called by the removed panel); no Tutorial/TutorialKeywords/TutorialObjectives text mentions mentors; `C_Quest.titles[580177]` ("Speak with a Mentor Recruiter") is a title lookup, no tutorial row or quest giver uses it | nothing else to remove |
| D2 | Path to Atherion page 1 "The Path to Ascension is your guide to Ascension's custom systems" | `atherion_dbc.is_text` skipped pages with inline textures/HTML (fixed 7e5e5f0) | 0.4.12 ships Tutorial (85 fields incl. D4) and TutorialKeywords (99); the same tables were written to the server DataDir with `atherion_dbc.py apply` (the 30-extract-data.sh step): Tutorial.dbc sha256 d10714a4… -> 5a5a1d53…, TutorialKeywords/TutorialObjectives unchanged (already current); `client_dbc.py check`: 113 core tables, 0 problems. mod-path-to-ascension reads the catalog at startup and re-sends rows it patches (SMSG_TUTORIAL_PATCH carries name + pages), so the PTR-bridged pages 273-277 use the new server text after the next worldserver restart |
| D3 | Help > Talk to a GM, first paragraph "The Mentor System" (green flag) | no mentor system; every character joins `Newcomers` (ChatChannels.dbc, in game "Joined Channel: [2. Newcomers]") | `atherion_strings.OVERRIDES`: `HELPFRAME_GMTALK_ISSUE1_HEADER` "The Newcomers Channel", `HELPFRAME_GMTALK_ISSUE1` ask in the Newcomers channel (/2) |
| D4 | Path to Atherion pages that are untrue/unreachable (table 7) | the list comes from C_Tutorial in Extensions.dll; the client lists a row when the column of its realm type (Live) is set and its expansion is 3 or the client's (0 at cap 60); the server patches only realm/expansion visibility | `atherion_dbc.HIDDEN_TUTORIALS`: Tutorial.dbc field 88 (Live) 1 -> 0 for 37 rows, in the client patch and the server DataDir. RealmProfile 5 re-offers a Live-0 row only with class mask exactly 0x5FF (none of these), so client and server drop the same rows |
| D5 | Character creation > "Choose your starting experience": "New to Ascension", "Ascension Veteran" + Project Ascension "A" emblem | GlobalStrings has the keys and `Atherion_Strings.lua` rewords them, but the cards are filled in `OnLoad` while `TutorialExperience.xml` loads before `Atherion_Strings.lua` (last in GlueXML.toc). The emblem is its own atlas region (`ExperienceIconAscension` / `...Highlight`, 440x440 of TutorialAtlas / TutorialAtlas_Icons, transparent), not part of the card art (`ExperienceArtAscension` = lava path painting, kept) | `TutorialExperience.lua` sets "New to Atherion" / "Atherion Veteran" itself and points both atlas names at own textures `Interface\Glues\TutorialExperience\AtherionExperienceIcon[Highlight].blp` (owner crest, `build_client_art.experience_icon_image`) |
| D6 | Character creation > "Customize Your Appearance — You can change these choices at any time!" | appearance changes are paid character services (owner 2026-11-17); XML text read at load | `CharacterCreate.lua` + OVERRIDES: `CHAR_CREATE_CHANGE_ANY_TIME` "Later changes are made at the Barber Shop or through character services.", `CHAR_CREATE_HELP_NEXT_BUTTON` without the "change at any time" line |
| D7 | "Choose your leveling experience! You can change this at any time by speaking with a Guard or Destiny Weaver!" | 16 Destiny Weavers (`npc_destiny_weaver`, 449340-449357) spawned in the starting areas and capitals (maps 0, 1, 530), gossip toggles level scaling (`DestinyWeaver.LevelScaling = 1`). No guard gossip offers it (no `gossip_menu_option` with Destiny/scaling, no other caller of `DestinyWeaver::SetLevelScaling`) | kept as is (coordinator decision); the "Guard" half is not true on Atherion |

### 7. Path to Atherion entries checked (D4)

Visibility computed from the pristine Tutorial.dbc like the client and server do: Live column set, expansion 3 or 0,
not Naxxramas 127/134/141/148 / Mythic+ 17 (server hides them). 149 rows visible before 0.4.12 (112 after); field 18 is the unlock
level (8 = the tab, 60 = max level, 61/91/99 = never at cap 60). Hidden in 0.4.12 (37):

| Rows | Page | Reason |
|---|---|---|
| 104 | Reach Level 70! ("Continue your journey in Outlands ... level 70") | cap 60, Outland closed; unlock level 61 |
| 207 | Gear Up for Naxxramas | Naxxramas not released (its raid pages are already hidden by the server) |
| 219-232 | Manastorm (14 pages) | Manastorm off (`Manastorm.Enable = 0`, tabs removed in 0.4.9); class mask 0xfffffa00 excludes the nine classes |
| 94-100, 238-243 | Wildcard (13 pages) | require game mode 0x40 (Wildcard), hidden on Atherion (COA-ONLY) |
| 6, 50, 59, 66, 75 | Transmogrify Your Appearance, Choose Your Path, Fully Mystic Enchanted x2, Building Your Class Fantasy | class mask 0x200 = Hero only |
| 63, 244 | Worldforged Mystic Enchants, Deliver LP Items | class mask 0xfffffa00 (custom classes only) |
| 7 | End Game Builds | Hero Architect builds (Hero-only window), unlock level 99 |

Kept (checked, true on Atherion): level pages 74/80/84/101 (Reach Level 10/15/20/60), riding 27/90-93/110-119 (ground
mounts; "Flying to Booty Bay" in the raid pages means flight paths), Getting Started basics (56-58, 76, 78, 79/81, 82/83,
89, 105, 120, 193, 233), Mystic Enchant pages 3/4/11/12/26/39/52/60-62/67/273-277, Specialization II 28, raid pages 121-147 without Naxxramas,
Gear Up 200-206, PvE/PvP 8-10, 13-16, 18, 19, 22-24, 32, 36, 64/65, 234/237/249, 2, 5, 29-31, 33, 38, 40, 51, 245-247.
Notes: 29 Bazaar Token lists hidden 6 and 62 Mystic Enchanting Specialization lists hidden 59/66 as previous pages
(Hero-only before 0.4.12 as well, so no change for the nine classes); 38 Complete an Invasion has unlock level 91 (never
available at cap 60, kept: true text, greyed). Not hidden: 64/65 Mark of Triumph (no vendor callback, README "Not restored").

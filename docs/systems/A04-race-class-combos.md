# A04 — Race/class combinations (client side proven 2026-11-11)

Evidence: `docs/evidence/A04-charbaseinfo-diff.txt` (CharBaseInfo.dbc = list of (race, class) pairs, parsed by
scratch tool `charbase.py`; three versions extracted with mpqcli 0.12.0 from the pristine snapshot).

| Version | Archive / date | Pairs | Pairs for races 1–11 × original 9 classes | DK pairs |
|---|---|---|---|---|
| Stock 3.3.5a | enUS/locale-enUS.MPQ | 62 | 52 | 10 |
| **Ascension (Bronzebeard era)** | patch-M.MPQ, 2026-08-19 | 208 | **64** | 10 |
| CoA (effective in client) | patch-T.MPQ, 2026-09-17 | 294 | 64 (identical to Ascension) | 10 |

- **Ascension added exactly 12 original-class combos:** Human Hunter, Orc Mage, Dwarf Shaman, Dwarf Mage, Night Elf Mage,
  Undead Paladin, Undead Hunter, Tauren Paladin, Gnome Priest, Troll Warlock, Troll Druid, Blood Elf Warrior. Matches
  refs/bronzebeard-live/A04.md ("12 new race/class combos"). Combined with stock = 64 combos.
- **CoA's change only adds 86 pairs for its custom classes 12–32**; the 64 original-class combos are unchanged, so the
  effective client table is correct for Bronzebeard. (The Z03 CharBaseInfo change is not a Bronzebeard regression.)
- Death Knight pairs stay in the table (10, stock): blocking DK creation is server-side (D-015) + client UI (Z03).
- Server side still to prove (P10.A04): `playercreateinfo*` rows exist for all 64 combos (A00-wcr-map says the extra combos
  come from pending migration `rev_20260917_02`), and character creation succeeds for each of the 12 new combos.

Final 64 combos (original 9 classes):

| Race | Classes |
|---|---|
| Human | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Orc | Warrior, Hunter, Rogue, Shaman, Mage, Warlock |
| Dwarf | Warrior, Paladin, Hunter, Rogue, Priest, Shaman, Mage |
| Night Elf | Warrior, Hunter, Rogue, Priest, Mage, Druid |
| Undead | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Tauren | Warrior, Paladin, Hunter, Shaman, Druid |
| Gnome | Warrior, Rogue, Priest, Mage, Warlock |
| Troll | Warrior, Hunter, Rogue, Priest, Shaman, Mage, Warlock, Druid |
| Blood Elf | Warrior, Paladin, Hunter, Rogue, Priest, Mage, Warlock |
| Draenei | Warrior, Paladin, Hunter, Priest, Shaman, Mage |

---

# P10 audit (2026-11-11)

Core `bronzebeard/main` = `4c4549305`; paths relative to `core/azerothcore-wotlk-coa/`. Inputs: `refs/bronzebeard-live/A04.md`,
A00-wcr-map §6, `docs/evidence/A04-charbaseinfo-diff.txt`.

## Expected (live)
| # | Behaviour | Source | Confidence |
|---|---|---|---|
| E1 | 12 extra combos: Human Hunter, Dwarf Shaman, Dwarf Mage, Night Elf Mage, Gnome Priest, Troll Druid, Troll Warlock, Tauren Paladin, Blood Elf Warrior, Orc Mage, Undead Hunter, Undead Paladin; selectable at creation, no unlock | gamer-guides bronzebeard (12-combo list); news 497; privateserverhub (Troll Druid) | MED, **confirmed HIGH by the Ascension CharBaseInfo.dbc diff above** |
| E2 | Undead Paladin: own class quests + exclusive Warhorse/Charger mount | news 497 snippet | LOW-MED |
| E3 | Blood Elf and Draenei playable (BE Warrior is in the list) on a Vanilla+ realm | same | MED |

## Actual
- **Server rule:** a pair is creatable iff it has a `playercreateinfo` row (`ObjectMgr::LoadPlayerInfo`, `src/server/game/Globals/ObjectMgr.cpp:5045-5065`);
  BE/Draenei rows are skipped when the server `Expansion < 1` (`:5054`). No class-model check (A00 §6).
- **DB (live bb_world):** `SELECT class, GROUP_CONCAT(race ORDER BY race), COUNT(*) FROM playercreateinfo WHERE class<=11 GROUP BY class` →
  Warrior 1-8,10,11 (10) · Paladin 1,3,5,6,10,11 (6) · Hunter 1-6,8,10,11 (9) · Rogue 1-5,7,8,10 (8) · Priest 1,3,4,5,7,8,10,11 (8) · Shaman 2,3,6,8,11 (5) ·
  Mage 1-5,7,8,10,11 (9) · Warlock 1,2,5,7,8,10 (6) · Druid 4,6,8 (3) = **64, identical to the 64 Ascension CharBaseInfo pairs above**.
  (DK 10 rows, Hero 10 rows and classes 12-32 also present: see A02 gap 1, A08.)
- `SELECT name,state FROM updates WHERE name LIKE '%race_class%'` → `rev_20260917_02_coa_race_class_starts.sql` applied 2026-11-11 18:58:40
  (closes the A00 "UNVERIFIED: updater applies it" note).
- **Start positions of the 12 combos** (`playercreateinfo` map/zone): Human Hunter 0/12 (Northshire), Undead Hunter/Paladin 0/85 (Deathknell),
  Orc Mage / Troll Warlock / Troll Druid 1/14 (Durotar), Dwarf Shaman/Mage, Gnome Priest 0/1 (Coldridge), Night Elf Mage 1/141 (Shadowglen),
  Tauren Paladin 1/215 (Mulgore), Blood Elf Warrior 0/85 (Deathknell).
- **Blood Elves start at Deathknell (0/85), Draenei at Shadowglen (1/141)**, every class (`rev_20261003_30_blood_elf_draenei_start_zones.sql`); ChrRaces.dbc
  gives BE and Draenei `expansion = 0` (evidence `P10-A03-A07-dbc-analysis.txt` §5), so an expansion-0 session may create them.
- **Start outfits:** CharStartOutfit.dbc has male+female rows for all 12 combos (4-8 items each; parsed from DataDir, 981 rows).
- **Undead Paladin mount:** Reborn Warhorse 1113819 / Summon Warhorse 1134769 exist in Spell.dbc + SkillLineAbility (skill 11594/11777), are **not** in
  NPCTrainer.dbc, not in `trainer_spell`, and no `quest_template.RewardSpell` gives 13819/34769/1113819/1134769 (query in evidence §4). Charger 23214 is a
  trainer spell (trainers 3/4, level 40).

## Gaps
1. **No creation proof** for the 12 combos (server rows exist; nothing created yet: `SELECT COUNT(*) FROM bb_characters.characters` = 0).
2. **Warhorse (level 20 Paladin mount) has no visible source** for any Paladin, Undead Paladin included. Impact: Paladins get no level-20 mount.
   Root cause: UNVERIFIED — stock AC teaches it via riding/class data not found in these tables; needs an in-game check at 20.
3. **Undead Paladin class quests / exclusive mount** (E2) not found in DB. Impact: live feature missing. Root cause: no quest rows found (LOW source).
4. **BE/Draenei start zone** (Deathknell/Shadowglen) is a CoA choice; live Bronzebeard BE/Draenei start zone is UNVERIFIED (no source).

## Decision needed
Gap 4: keep the CoA Deathknell/Shadowglen starts (consistent with Outland gated, A10) unless a live source shows Eversong/Azuremyst. Recommendation: keep.

## Test plan
- AUTO (SQL, add to 70-verify): the query above must return exactly the 64 pairs of the table at the top (store the expected list in
  `server/conf/expected-combos.tsv`).
- NEW gameplay scenario `bronzebeard-new-combos-create.json`: security-0 account creates all 12 new combos (both sexes for one), asserts create OK,
  map/zone as listed, and the outfit item count equals CharStartOutfit.
- NEW scenario `paladin-warhorse-level-20.json`: Human and Undead Paladin reach 20, visit the trainer; assert 1113819 (or 13819) is learnable/known.
- NEEDS-HUMAN: chargen screenshot showing Undead Paladin and Troll Druid selectable.

## Fix plan
1. None for the combo set (already correct).
2. After the Warhorse scenario: if missing, SQL on `bb/A04-paladin-warhorse` (`pending_db_world`, a `trainer_spell` row or quest reward) — owner approval
   per `.agents/rules/general.md` because the live value is not sourced.
3. Gap 3: research the Undead Paladin quest chain in `refs-data/hertigservices__ascension-data` questcache (warcraft-reborn) before writing content.

## Status proposal
**PARTIAL** (combo data proven identical to Ascension client + server rows; creation, Warhorse and Undead Paladin quests unproven).

## Fix applied (2026-11-11)
Branch `bb/fix5-a-rows` (worktree `~/bb-runtime/wt/fix5`, base `bronzebeard/main` = `d5c5057e9`, then merged with `9dd0fc6cc`
= batches 3+4), verification build `~/bb-runtime/build-fix5`. Evidence `docs/evidence/P10-A04-fix-verify.txt`.
- **Gap 1 (creation proof):** scenarios `bb-A04-race-class-combos-part-1` / `-part-2`: each of the 12 Ascension pairs is a fixture
  created through the native creation handler on an **expansion-0** session (Bronzebeard accounts, A10), logs in and is on its start map;
  the 52 stock pairs are created with CMSG_CHAR_CREATE (result 47, one female) on those accounts (≤ 9 per account, CharactersPerRealm 10);
  Gnome Paladin, Tauren Mage, Night Elf Paladin and Blood Elf Shaman are refused (48). All 64 combinations proven.
- **Gap 2 (Warhorse) — the audit was wrong about "no source", but there was a real defect:** stock lessons exist (trainer 3 row 13820
  "Summon Warhorse" at 20 → 13819; trainer 4 row 34768 at 20 → 34769; Chargers 23214/34767 at 40). On a Reborn character the trainer still
  sold the **stock** lesson 13820, whose spell 13819 is a **Hero-class** spell in the Ascension data (SkillLineAbility 3563 ClassMask 512),
  while the Charger row was already mapped to Reborn Charger 1123214 and required Reborn Warhorse **1113819**, which no route taught: a
  Reborn paladin could never get the level-40 Charger. The live client data has the Reborn mounts on the Reborn paladin lines
  (SkillLineAbility 81138/84906: 1113819 RaceMask 1029 ClassMask 2; 83144/84907: 1134769 RaceMask 512; 82248/84904: 1123214;
  83143: 1134767) and no Reborn lesson spells (1113820/1134768 do not exist). Fix (`AscensionWarcraftRebornRules.cpp`
  TRAINER_RANK_REPLACEMENTS): the Reborn trainer sells 1113819 for row 13820 and 1134769 for row 34768.
- **Gap 3 (Undead Paladin mount):** data found — Spell.dbc 364435 *Summon Undead Warhorse* (SpellLevel 20, creature 378831 "Undead
  Warhorse", 60 %), 364436 *Summon Undead Charger* (40, creature 378832, 100 %), lessons 364440/364439, SkillLineAbility 50000/50003
  (skill 184, **RaceMask 16 = Undead, ClassMask 2 = Paladin**); items 559202/559203 (Undead only, req. 20/40) are in the **warcraft-reborn**
  item cache (captured 2026-07-20) and creatures 378831/378832 in its creature cache; news 504 has the headings "Undead Paladin / Undead
  Paladin Charger / Justicar Malric Dawnshroud", and creature 4913 *Justicar Malric Dawnshroud <Paladin Trainer>* (type Undead) is in
  the WCR creature cache but not in bb_world and **no cache holds its spawn** (so it was not placed). No quest in the WCR quest cache
  rewards the mounts or the items. Implemented what the data supports: `pending_db_world/rev_20261111_bb_a04_01_undead_paladin_mounts.sql`
  — the Horde paladin trainers (trainer 4, e.g. Champion Cyssa Dawnrose in Undercity) teach 364435 at 20 and 364436 at 40 (ReqAbility
  364435 + Journeyman Riding 33391, stock mount price 3500). **INFERRED delivery** (trainer vs the unplaced Justicar / a quest): owner may
  override. 364435 also has a mask-less "Mounts" row (50001), so the stock race check let every race buy it: new rule in
  `AscensionTrainerProficiency.h` — a Reborn character is never offered a class mount whose class SkillLineAbility rows exclude its race.
- **Not restored (no data):** the Undead Paladin class *quests* (no quest rows in any cache) and a Tauren paladin class mount (no Tauren
  row in the data; Tauren paladins now see neither the Blood Elf nor the Undead mount, ordinary riding mounts only).
- Scenario `bb-A04-paladin-class-mounts`: Undead at 19 sees 364435 unavailable; at 20 Human buys 1113819 (13820 not listed), Blood Elf
  buys 1134769 (no Undead mount listed), Undead buys 364435 (no Thalassian listed), Tauren sees neither; at 40 Human buys Charger
  1123214 and Undead 364436. Harness `warcraft_reborn` asserts the trainer mapping.
- Gap 4 (BE/Draenei start zones) unchanged (kept, as recommended).

## Client evidence (P9.2)
Checked 2026-11-12 against the client data (`refs/client-evidence-P9.2.md`, `docs/evidence/P9.2-items-mounts-vanity.txt`).
- **A04-1 CONTRADICTED.** The INFERRED trainer delivery of the Undead Paladin mounts is not what the client says.
  `VanityCollection.dbc` rows 11125531/11125532 (items 559202 "Undead Warhorse", 559203 "Undead Charger") read *"Can be
  obtained this mount by completing the custom epic quest chain for Undead Paladin!"*. `ItemSpells.dbc` rows 37323/37324
  make them vanity mount items (learn spell 55884, mount spells 364437/364438). WCR itemcache: RequiredLevel 20/40,
  AllowableRace 16. No quest of the chain is in any cache.

Fix list (next fix batch):

| Table | Row | Column | Value |
|---|---|---|---|
| `trainer_spell` (`rev_20261111_bb_a04_01_undead_paladin_mounts.sql`) | TrainerId 4, SpellId 364435 and 364436 | (row) | delete; the trainer route is not live behaviour |
| `quest_template` + `quest_template_addon` (new, `pending_db_world`) | an Undead Paladin quest chain (no data: owner decision) | `RewardItem1` | 559202 at level 20 and 559203 at level 40 |

Until the owner decides on the quest content, the trainer rows can stay as a recorded stand-in (keep the INFERRED note).

## Inventory batch inv-ab (2026-11-14): AUTO-VERIFIED
Core branch `bb/inv-ab` (d643d680a, 462b4ffd6). No new content: the 64 combos and the paladin/Undead Paladin mounts re-pass. The Undead Paladin class quests and a Tauren paladin mount have no data in any source and stay unbuilt (owner-confirmed default A04-q keeps the INFERRED trainer route).
Every live behaviour of this row, its source and its passing scenario: `docs/evidence/A04-inv-ab-verify.txt`;
run `verify_all.py --stages source,build,unit,gameplay` (49 scenarios) → **VERIFY ALL: PASSED** (`docs/evidence/INV-AB-verify-run.txt`).
Owner check (client UI) listed in that file and the inventory row.

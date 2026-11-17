# Vanity collection + wardrobe incarnations audit (G01/G02 follow-up)

2026-11-17. Owner report: in-game problems with "incarnations and vanity" and with "preview".
Core branch `bb/vanity-incarnations` (worktree `E:\Bronzebeard\wt\core-vanity`, base `bronzebeard/main` 41140f2d0),
commit ff2fa6f56. Not built, not verified (`verify_all.py` not run by request), not deployed.

## 1. How the pieces fit (checked in code and client Lua)

| Piece | Where | Fact |
|---|---|---|
| Vanity catalog | `AscensionCompat.cpp` `LoadClientData` | `VanityCollection.dbc` (10,764 rows, 77 dwords): 1 item, 2 category mask, 6 Bazaar price, 7-11 realm types, 12 flags, 13/14 class mask, 15 race mask, **16 preview creature entry**, 18-33 preview content items, 42 description, 76 learned spell. Server and client copies are identical (patch-ZYBB, sha256 `35630941…`). |
| Incarnation categories | `AppearanceCategories.dbc` | 17-23 druid forms, 24 Ghost Wolf (shaman), 25-29 warlock demons (stock + Reborn creature ids), 31 Metamorphosis; 65-68 are CoA-class only. |
| Incarnation appearance | `Appearances.dbc` | 1 token item, 3 **wardrobe preview creature entry**, 5-7 categories, 8 display (or −spell), 9 demon weapon. The server applies field 8 (`GetIncarnationFormDisplay`, `RefreshIncarnationGuardian`). |
| Collect | `CollectItemAppearance` | `ItemAppearances.dbc` token → appearance; all 277 incarnation tokens are mapped and exist in `item_template`. |
| Preview (client) | `SharedXML\TypeExtensions\Model.lua` `SetDisplayInfo` | overridden to `Creature:CreateFromID(id)` + `SetCreature(id)`: the id is a **creature entry** and the model waits for the server's `CMSG_CREATURE_QUERY` answer (`FrameXML\Objects\Creature.lua`). Used by `VanityStore.lua` (field 16), `DressUpFrame.lua`, `Ascension_AppearanceUI` `DisplayCreature`/`SetCreatureDisplay` (Appearances field 3). |
| Server answer | `AscensionCompat.cpp` early packet hook | `creature_template`, else `AscensionCollectionModelData.h` (6,331 entries), else **no answer** (preview spins forever). |

## 2. Defects found

| # | Defect | Count | Examples | Status |
|---|---|---|---|---|
| D1 | Preview creature unknown to the server (no template, no collection model) → store / dress-up / wardrobe preview never loads | 236 creatures (264 vanity rows + 1 wardrobe appearance); 7 of them incarnations | Demon Scroll: Red Succubus 79278 → 1100342; Pale Succubus 101267 → 1100341; Tree of Wrath (Arcane/Nature) 1777237/1777238 → 499643/499642; Metamorphosis of Anger 6300680 → 827036; costumes, back-packs, toys, spell visuals | **Fixed** (SQL) |
| D2 | Costume transform creature has no template → `HandleAuraTransform` shows the pink pig 16358 | 26 | Green/Blue Dragon and Horse Costumes 499600-499607, Pink Dragon 558777-558779, Gravitational Anchoring Suits, Simulated Subject Emulators, Goblin Wonkaphile, Guise of the Dormant Vrykul 97760, Staff of the Sun God 100013, The Mighty Fist 532591 | **Fixed** (SQL) |
| D3 | Vanity summon creature has no template → summon fails (`InitEntry`) | 23 | Sigils of Biggelrott, Jin'do, Mandokir, Venoxis, Renataki, Gahz'ranka, Rajaxx, Fankriss, Ouro, Majordomo, Aku'mai, Vorixus (the 12 CoA #8672 left out), RC racer controllers 558770-558781, Tiny Shadow Eye, Duckmageddon, Pepe, Winter Wondervolt, Spikes | **Fixed** (SQL) |
| D4 | Preview creature missing from every source | 6 | vanity 601102 → 97808, 601664 → 97825; wardrobe appearances 54603, 54726, 54727, 54745 | Not fixable (no data) |
| D5 | 11 Sigil rows: field 16 names an unrelated NPC whose display the client does not have (invisible preview) | 11 | 71188 Biggelrott → 45660 "Ariden Ellis" display 996309 | Client DBC patch (§4) |
| D6 | Incarnations no Bronzebeard class can use, still sold | Tree Form 30 appearances (no Tree of Life form spell ≤ 60 in CharacterAdvancement), Flight Form 7 (CA level 70), Shadowhound 4 (Witch Hunter class 15) | shop_offer: 193608, 239753, 291916, 499401, 1777237, 6300590, 6300593 (Tree), 499380, 499385 (Flight), 80009, 80010 (Shadowhound); Bazaar pool: 16 Tree + 4 Flight | **Owner decision** (not changed) |
| D7 | Incarnation vanity items with no source on this server (not in shop_offer, Bazaar pool, vendors or loot) | 17 | 404, 405, 49095, 49101, 79277, 79278, 198334-198337, 200686, 601017, 601018, 754706, 6300583, 6300653, 6300657 | Owner decision |
| D8 | Preview set pieces that exist nowhere (not in `item_template`, not in client Item.dbc) | 17 items in 8 rows | Primal Garments of the Blooddrinker 213347 (213348-213355), Wildkin Attire 578923 | Not fixable |
| D9 | Client data inconsistencies | 4 | Slatebound Incubus appearance 10413: applied display 99003, preview 99203; Barbed Witherbud 15611: 44650 vs 40971; Incarnation of Nightmare (Green) 6300630 previews "Druid Cat Artifact 5 (Blue)"; Tree of Wrath (Solar) 47651 is display type SPELL but field 3 = 1777239 is no spell (blank wardrobe preview) | Client data, reported only |
| D10 | World creatures used as preview whose DB model differs from the client's Creature.dbc | 35 vanity, 34 wardrobe (tamed-pet cosmetics) | 18880 Nether Ray DB 19416, client 21155 | Not changed (would alter world spawns) |

Checked and fine: every VanityCollection item exists in `item_template`; every learned spell (field 76) and item spell exists;
all 277 incarnation displays exist in CreatureDisplayInfo.dbc and the negative-spell ones exist in Spell.dbc; the Reborn
form ids equal the stock ones (Bear 1105487 = form 5, Cat, Travel, Aquatic, Moonkin 31, Ghost Wolf 16, Metamorphosis
1147241 = form 22 via talent 1159672); Reborn demons 1100416/1101860/1101863/1100417/1117252 are the categories' second
creature ids; 268 wardrobe incarnation preview creatures (field 3) are answered with the applied display. 2 Shadowhound
vanity rows (80009, 80010) are offered to every class (class mask 0).

The existing incarnation scenario `wardrobe-incarnations-forms-and-demons` uses a level-80 Hero and is out of the
Bronzebeard scope, so incarnations had no Bronzebeard coverage before this branch.

## 3. Fix (core ff2fa6f56)

- `data/sql/updates/pending_db_world/rev_20261201_10_bb_vanity_preview_creatures.sql`: 285 `creature_template` rows
  (236 preview, 26 transform, 23 summon), their `creature_template_model` rows and 253 `creature_model_info` rows for
  displays that had none. Source: the client's `Creature.dbc` (field 1 entry, 2 name, 19 display; agrees with the
  warcraft-reborn creature cache on 13,090 of 13,110 shared entries and with AscensionCollectionModelData.h on 6,328 of
  6,331). Column set of `rev_20261023_04`; companions (SummonProperties 41) use the companion scale rule of
  `rev_20261009_60`; model-info radii = CreatureModelData fields 14/15. No entry had a template, spawn, addon,
  equipment or SmartAI row. `codestyle-sql.py`: passed.
- Scenarios (validated with `run.py validate`, not run): `bb-G01-vanity-preview-creatures-answered` (creature queries of
  1100342, 499643, 379413; Green Dragon Tail Costume shows 48969; Sigil of Biggelrott summons 1145660) and
  `bb-G01-incarnations-reborn-forms-and-demons` (Night Elf druid / Human warlock level 60: uncollected refused, token
  6300613 collects Bear appearance 47551 → Reborn Bear Form shows 48844; token 428404 → Reborn imp 1100416 shows 77022;
  warlock refused Bear Form).
- INFERRED values: none. Every name, display and scale is read from client DBCs.

## 4. Client patch needed (not done; z03 owns client DBCs)

No Lua change is needed: the preview code works once the server answers. One DBC change, which must ship to the server
DataDir and the client in the same release:
`VanityCollection.dbc` field 16 (preview creature) → the creature the item's spell summons:
71188 → 1145660, 72555 → 1145981, 72556 → 1145982, 72591 → 46007, 72595 → 1146011, 72619 → 1146018,
72711 → 1146026, 72753 → 1146068, 72757 → 46072, 72775 → 1146090. 354056 (Takan Velor, display 254531) has no
client display at all and stays.

## 5. Owner decisions

1. D6: withdraw the 11 shop SKUs and 20 Bazaar pool items for Tree Form / Flight Form / Shadowhound incarnations
   (no Bronzebeard class can use them), or keep them as cross-realm collectibles.
2. D7: whether the 17 sourceless incarnation items get a source.

## 6. Owner in-game checks (after the branch is deployed)

1. Vanity store (Collections → Store, filter Spells → Incarnations): select **Demon Scroll: Red Succubus**, click the
   preview button. Correct: a red succubus model appears (before: empty/loading frame). Same for **Incarnation: Tree of
   Wrath (Arcane)** (a blue-violet treant).
2. Store → Miscellaneous/Toys: preview **Green Dragon Tail Costume** and **Simulated Subject Emulator: Amber**: a model shows.
3. GM: `.additem 499600`, use it: you become the dragon-tail costume, not a pink pig.
4. GM: `.additem 71188` (Sigil of Biggelrott), use it / summon from the pet tab: a small flesh-golem companion follows you.
5. Druid level 10+: `.additem 6300613`, open the wardrobe (N) → Incarnations → Bear Form; the Stonepaw (Slate) bear
   shows in the preview, apply it, shift into Bear Form: you are the grey stone bear. Warlock: `.additem 428404`,
   Incarnations → Summoned Imp → Dreadful Demon Bat, apply, summon the imp: it is a demon bat.
6. Check `FrameXML.log` stays free of `AppearanceModelMixin` "No DisplayID" errors while browsing incarnations.

Evidence (scratch, not in git): audit scripts and tables in the session scratchpad `vanity\` folder
(`incarnations.tsv`, `unanswered.tsv`, `gen_rows.json`).

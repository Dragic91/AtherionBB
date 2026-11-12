# Owner decisions — defaults taken by the agent (D-025)

Rule used (2026-11-11): **final live Bronzebeard wins; where live is unknown or conflicting, prefer the realm's own data
(client DBCs, Bronzebeard caches) over wiki snippets; where nothing exists, keep the existing reconstruction.**
The owner can override any line: change the "Owner" column and the agent re-applies it. Sources: `docs/systems/<ID>.md`.

| ID | Question | Default taken | Why | Owner |
|---|---|---|---|---|
| A06-a | Trainer level: CA RequiredLevel vs Spell.dbc SpellLevel | **CA RequiredLevel** | what the live client displayed | |
| A06-b | Class quests still teach the stock spell | **remove RewardSpell, keep the item** | news 497 | |
| A08 | GM can still create a Death Knight | **strict: refuse class 6 at login + revoke the GM bypass** | 9 classes only | |
| A09 | XP model | **stock curve restored + all rates 1, no player rate choice** | news 504 "x1 ≈ WotLK 1x"; amends D-021 | |
| A10 | How Outland/Northrend are gated | **server Expansion 2, every account expansion 0** (also the default for new accounts) | BE/Draenei still load; Classic session | |
| A11 | Prestige | **keep CoA mechanics + 300 %, rename item 375250 back to "Rune of Ascension"**, fix the scenario | only CoA-era sources | |
| B01 | Mystic Enchant slots/unlocks | **1 Legendary / 3 Epic / 6 Rare + 1 Artifact, unlocking at levels 10/15/25/30/35** (guide values) | closest documented live model; code opened everything at 1 | |
| B02-a | Enchant collection scope | **realm-wide (account)** | live guide | |
| B02-b | Costs | **keep the code's costs** | sources conflict | |
| B04 | Heirloom gate | **keep the CoA token store, no extra gate** | single LOW source | |
| B05-a | Loot item level | **creature level** | live wording | |
| B05-b | Worldforged scaling ±5 | **keep unscaled** | one player source only | |
| B06 | Scaling offset | **keep 4** | guide "max 4 levels off" | |
| C03 | Creature RPG overhaul | **implement the creature-class stat profiles in Stage 1** (our numbers, documented) **and adopt the Bronzebeard cache's type/HealthModifier** | owner wants every system; cache = real realm data | |
| C04 | Gear drops | **live wording: humanoids only, bosses included**, keep 5 % | live wording | |
| D02 | Failed Hardcore character | **character kept, trial failed** (`BlockAllAfterFailure` stays 1) | news 527/531 = final live | |
| D-037 | Skinpeeler / Apex bosses | **N/A-BB** (module kept, not enabled) | post-shutdown CoA module, absent from every Bronzebeard cache | |
| D04 | Trial Architect | **N/A-BB for Stage 1** (code kept, flag 0) | no live evidence | |
| D05 | Raid Trial values | **the client's own per-level aura spells (470xxx creatures, 475xxx bosses, 480xxx players); 3 levels per raid** — replaces the INFERRED +10 %/−5 % (fix batch 9) | Spell.dbc (refs/client-evidence-P9.2.md) | |
| E02 | Release stage | **5 = ZG + MC + Onyxia** (D-024); BWL after its templates exist | live timeline | |
| F01 | Upgrade steps | **3 (Masterwork)** | Bronzebeard caches contain Masterwork items | |
| F01-b | Thorium Setting kit 135078 has no creating recipe in the client | **add recipe 94267 (1 Thorium Setting → 1 kit), shaped like Bronze 94219, taught by no trainer** (INFERRED) — the kit script matches kits to items through their recipe | without it the kit refuses every item | |
| F05 | Realm Bank access | **granted once per account at first login**; `Social.AccountWideFriends = 1` | private realm, no shop | |
| P17.6 | Operate publicly? | **not decided — nothing public until the owner records it** | legal risk is the owner's call | **owner only** |

## Open questions only the owner can answer (no default possible without inventing content)

| ID | Question | Facts | Interim state | Owner |
|---|---|---|---|---|
| A04-q | Undead Paladin mounts: the client says they come from "the custom epic quest chain for Undead Paladin"; no quest data survives anywhere | items 559202/559203, spells 364435/364436 (refs/client-evidence-P9.2.md) | taught by Horde paladin trainers at 20/40 (INFERRED route, live since 750669df9) | |
| M05-a | Karazhan Crypts (map 1807): only a level-70 Mythic set is cached, no creatures/quests | docs/evidence/P10-batch7-M05-research.txt | closed (no entrance) | |
| C05-k | Kaldros (maps 884/891): no spawn, shrine, entrance or fight data survives | same | maps load, no boss | |

## P19 content parity defaults (2026-11-12, rule above: the realm's own data wins)

| ID | Question | Default taken | Why | Owner |
|---|---|---|---|---|
| P19-Q7 | 770 quests where only the reputation reward amount differs from the Bronzebeard quest cache | **use the cache amounts** | the cache is what live Bronzebeard clients showed | |
| P19-N3 | Creature health/mana multipliers differ from the Bronzebeard creature cache (C03 scope) | **use the cache multipliers for in-scope (stage ≤ 5, Classic) creatures** | same rule; C03 "stats match role" follows live data | |
| P19-I2 | 26,222 other-Ascension items differ | **only fix items obtainable on Bronzebeard** (loot/vendor/quest-reachable at stage ≤ 5) | the rest is never seen by a player here | |
| P10-H | 58 harness scripts need MSVC, CoA workspace tools or datamine folders that a Linux host doesn't have | **excluded as `host-unavailable` in `bronzebeard-harness-scope.json`** (they still run with `--harness NAME`) | they test build tooling, not Bronzebeard behaviour | |
| G01-h | Full heirloom caches 1339065–1339071 are in the Bronzebeard cache but no price/vendor source exists | **not sold** (listed open) | no source; inventing a price breaks the 1:1 rule | |
| C03-w | Open-world creature health scaling: Questie's live health readings for ~150 NPCs imply ≈ ×1.2 flat; ours is `CoA.CreatureScaling.World.Health` 1.17 + 0.013 × level (more health above ≈ level 5) | **live-fitted curve `max(1.207, 0.977 + 0.0115 × level)`** (refs/c03-health-scaling-study.md) (ours is +8 % at 10, +17–18 % from 20 up vs live readings); ** | one source (Questie, 69 usable readings), medium confidence ≤ level 22, low above 25 | **owner: yes (2026-11-12)** |
| P19-N5 | Quest-giver NPCs present in the Bronzebeard cache (name, model) with no level/faction source anywhere | **infer: level = the quest's level band, faction = the town NPCs at the turn-in marker; marked INFERRED** | unblocks quests the client can display; 20 NPCs stay blocked (model missing from our client) | **owner: yes (2026-11-12)** |
| P19-N5b | Inferred quest NPC whose quest marker has no town NPC within 60 yd (Kwexle Niftcoil, Krazzle Sparkplug, Elder Thunderhoof) — no faction reference | **open, low value**: even with a fallback faction only quest 254049 becomes restorable (the others lack objective items/creatures in every source) | P19-N5i report | |
| P19-I1d | Item display ids: live sent different display ids for 1,169 items (1,133 exist in our ItemDisplayInfo.dbc), but `DBC.EnforceItemAttributes = 1` replaces ours with the client Item.dbc value at load | **open**: default = keep enforcement (turning it off also stops enforcing class/subclass/material/inventory type/sheath for every item); the alternative is patching Item.dbc in the client patch to the live ids | P19-I1Q7-report | |

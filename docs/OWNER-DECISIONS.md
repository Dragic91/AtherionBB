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

> **2026-11-14 — owner confirmation:** "everything accepted, continue again". Every row above marked "default applied" / "defaults applied" (P19-*, P20 D/Q rows, P19-ONY, P19-I2a-d, P19-M1a-c, A04-q, M05-a, C05-k, P19-N5b) is now **owner-confirmed** with its default. Also accepted: crash watchdog + health + log rotation on live, and the Windows logon autostart task.

## Open questions only the owner can answer (no default possible without inventing content)

| ID | Question | Facts | Interim state | Owner |
|---|---|---|---|---|
| A04-q | Undead Paladin mounts: the client says they come from "the custom epic quest chain for Undead Paladin"; no quest data survives anywhere | items 559202/559203, spells 364435/364436 (refs/client-evidence-P9.2.md) | taught by Horde paladin trainers at 20/40 (INFERRED route, live since 750669df9) | |
| M05-a | Karazhan Crypts (map 1807): only a level-70 Mythic set is cached, no creatures/quests | docs/evidence/P10-batch7-M05-research.txt | closed (no entrance); re-researched as P19-M1c | |
| C05-k | Kaldros (maps 884/891): no spawn, shrine, entrance or fight data survives | same | built as a reconstruction 2026-11-13 (P19-M1a) | |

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
| P19-G3k | 66 dungeon door locks and 10 consumable chests that live had and CoA removed (keyless doors, shareable chests) | **open**: default = keep CoA (scarlet-monastery-chapel-door-6753 and redridge-chalice-of-tyrenel-shared-9483 depend on it); restoring live means rewriting those scenarios | P19-G13-report | |
| P19-P1q | Worldforged pins: 5 coarse pins (keep our spawns), 8 CoA pickups moved to Bronzebeard pins, 23 pins naming 13xxxxx item ids (keep our pickup items), under-water pins (Spitelash Warbanner placed on the sea bed, Explorer's Last Wish kept on land), 4 dungeon pins given the item's own pickup object | **defaults applied** as listed; owner may override each | P19-G2P1-report | |
| P19-I2a | 2,373 other-Ascension items with CoA-class collectible names (Sigil of …, Beastmaster's Whistle …, Blood Soaked Vellum, Skill Cards) differ from the cache; 866 of them have a source in our DB (e.g. 787 Sigils in ZG/raid boss loot, 76 Beastmaster's Whistles in the Ethereal Bazaar pools) | **defaults applied: N/A-BB, left untouched** (same rule as P19.I1); the alternative is to fix those 866 to the cache too | Sigils/Whistles are Conquest of Azeroth class collectibles; whether their loot rows should even drop on Bronzebeard is a separate question (P19-I2-report) | |
| P19-I2b | Item display ids of 1,466 obtainable Ascension items: live sent another display id than the client Item.dbc holds (same mechanism as P19-I1d) | **open**: default = keep `DBC.EnforceItemAttributes = 1` (decide together with P19-I1d) | turning enforcement off changes every item (P19-I2-report) | |
| P19-I2c | Flight Master's Whistle 10: live sent use-spell cooldown 0/0, ours -1/-1 = Spell.dbc 30 min; written raw, 0/0 would remove the server-side cooldown | **open**: default = keep the 30 min Spell.dbc cooldown (the only such slot) | the cache shows what the client was told, not what the live server enforced (P19-I2-report) | |
| P19-M1a | Kaldros Depthbreaker (C05, maps 891/884): no Bronzebeard source holds his spawn, shrine place, arena layout or fight | **defaults applied (reconstruction, marked INFERRED)**: open-world spawn on map 1 at the db.exil.es (CoA) spawn, Feralas 43.9/49.6 = the sea floor of Depthbreaker's Hollow; shrine 280150 at the hollow's graveyard point (WorldSafeLocs 6084), as every other world boss shrine; arena spot and entrance = the same points turned into map 891 (891 is the hollow turned 90°, proved on the navmesh); loot = the export's creature_loot (12 items + their Heroic 3xxxxx versions, all in the Bronzebeard caches), open-world kills drop the Heroic versions (news 525); health = Azuregos/Kazzak's fixed pool (same HealthModifier 3200); kit = his Spell.dbc block 700120-700181 (Normal tier 1, Heroic tier 2) with reconstructed timers; his adds (crab/siren/naga spells in the block) are not built (no creature ids) | P19-M1-report | |
| P19-M1b | Map 884 "Depthbreaker's Hollow" (open-world type, a copy of the Feralas tiles with graveyard 6084): no source says players were ever sent there | **default: left as is** (loads, graveyard works, GM teleport only); Kaldros' open-world fight is on map 1 where the spawn source puts him. Alternative: move the open-world Kaldros and his shrine into 884 behind a Feralas portal | P19-M1-report | |
| P19-M1c | Karazhan Crypts (map 1807, replaces M05-a): did final live Bronzebeard run it? Only the alpha phase-3 line "60 and 70" says so; every cached Crypts item is the level-70 Mythic set (req 70, ilvl 125) plus the Attuned Crypt Keystone 254076; no creature, quest, spawn or pin anywhere (WCR caches, Questie-X, exiles); the client only has the event spells (Magna's Ward, Cynfael/Kurgoth entry, Takan credit, altars) | **default: N/A-BB for the final live state, map stays closed** (a cap-60 realm cannot use level-70 content; rebuilding it would mean inventing every creature). Alternative: Stage-2 rebuild when Outland opens | P19-M1-report | |
| P19-I2d | Empty Dirgran's Pitcher 558973: live sent spell charges 0, ours -1 (negative = the item is used up); written raw the pitcher is never consumed and quest-1660064-razor-hill-pools-fill-pitcher-7548 fails | **default applied: keep -1** (the only such slot among the obtainable Ascension items) | the cache shows what the client was told; the live quest consumed the pitcher (P19-I2-report) | |
| P19-I2e | Race Change Potion 200001 / Faction Change Potion 910200: live sent required level 60, ours 0; the P20 shop sells them and bb-P20-service-potions uses them at level 10 | **default applied: keep 0 (usable at any level)** until the owner says the shop potions need level 60 | P20 shop spec is the owner's newer decision (P19-I2-report) | |
| P19-I2f | Containers (Dungeon Spoils 2021814, Cache of the Blood God 1400023, Adventurer's Cache 1397886, 4 more): live clients never saw ITEM_FLAG_HAS_LOOT 0x4 | **default applied: keep 0x4** (AC opens a container only with it; the other flag bits follow the cache) | server-side flag, not a live difference (P19-I2-report) | |
| P19-ONY | Onyxia attunement: (1) gate Onyxia's Lair on the Drakefire Amulet 16309? (2) Lady Prestor respawn 30 min after the Masquerade (classic)? (3) keep the 4 script-placed throne-room guards (3.3.5 keep has none)? | **defaults applied**: (1) no gate, no live source says Bronzebeard had one; (2) 30 min; (3) keep | P19-ONY-report | |

## P20 Shop (2026-11-12; contract docs/systems/P20-shop-spec.md)

| ID | Question | Decision / default taken | Why | Owner |
|---|---|---|---|---|
| P20-O1 | Payments in the shop? | **Full Ascension-style payment flow (DP packs, bonus tiers, checkout, receipts, history, webhooks → wallet credit, refunds/chargebacks reverse credit) behind a provider adapter; the only provider built now is a MOCK (no real money, no SDKs, no keys)**; real providers (e.g. Stripe/PayPal) are added later by the owner | owner: "we add also payment of course, for now only mock till we add real payment options, everything same what Ascension offered before" | **owner: yes (2026-11-12)** |
| P20-O2 | What does the catalog contain? | **Everything Ascension offered, as evidenced** (the 1,060 VanityCollection rows the client marks "Webstore", the evidenced store items: service potions, Bazaar-token bundles, Books, Bronzebeard bundles), limited to items that exist on our server and are usable on Bronzebeard | same owner message | **owner: yes (2026-11-12)** |
| P20-O3 | Can the mock run in a public build? | **No**: bb-api refuses `mock` with a production config or without `mock_ack`; public website/launcher builds have no mock route; every surface labels TEST | part of P20-O1 ("impossible to enable in a public build by accident") | **owner: yes (2026-11-12)** |
| P20-D1 | Pay-to-win items for DP? | **No**: cosmetics, convenience, services and Bazaar-token bundles only; power items never | Bronzebeard identity; G01 cash-shop complaint | |
| P20-D2 | How else are points earned? | **as live: +10 loyalty points (LP/VP) per account-security task (only tasks our account system really has); GM/admin grants; vote sites optional and disabled** (no live voting found); no in-game DP earning | build.b94a3cee.js@20250410010446 (LP security tasks); no archived /vote | |
| P20-D3 | Wallet scope | **one wallet per account, server-authoritative, shared by the three shops** | live DP were account-wide | |
| P20-D5 | Buying an owned collection item again | **refused; the in-game DP button on an owned item delivers it** (the client sends identical bytes for Deliver and DP-buy) | no duplicate purchases | |
| P20-D6 | Refunds and DP expiry | **item lines: refund request within 14 days if unused, GM decides; DP packs: GM only; DP never expire** | live (build.b94a3cee.js@20250410010446): packs non-refundable, refunds at discretion within 30 days, DP "valid for 30 calendar days" — expiry dropped as a QoL change | |
| P20-Q1 | Progression items (Potion/Aura of Experience, Tomes of Specialization, Craftsman's Codex) for DP? | **not for DP**; they stay where live sold them (Bazaar Tokens at Tiraxis, gated) — though live sold Bazaar Tokens for DP | pay-to-win line | |
| P20-Q2 | Sell Blizzard-model transmogs/mounts (the community complaint) or only Ascension-custom ones? | **sell everything evidenced (O2)**, each offer tagged `origin` so it can be filtered or hidden with one switch | O2 wins; tag keeps the option open | |
| P20-Q3 | Live realm-bound items: Vanity Collection Sync (item 1342), Scroll of Legacy name reservation (575), Character Transfer | **not offered** (one realm here, nothing to sync/transfer/reserve against) | N/A on a single realm | |
| P20-Q4 | Spend order when a wallet holds paid and promotional DP | **paid DP first** (refunds can return paid DP 1:1) | simplest to audit | |
| P20-Q5 | DP pack prices and currency | **1 DP = 1 USD with live bonus tiers +3/+5/+7/+10/+25/+55/+145 at $15/25/35/50/100/200/500 (certain); pack sizes = those thresholds (inferred: the price list itself was not archived)** | spec §1.6 | |
| P20-Q6 | Seasonal-Point store items | **hidden** (Bronzebeard was not a seasonal realm) | VanityStore SP path refused with a message | |
| P20-Q7 | Character services (rename/customize/race/faction) — today free through bb-api/launcher | **become shop offers priced as live (DP, via the potions/web services); the existing endpoint routes through the shop; price 0 = free if the owner prefers** | O2 "everything same as Ascension"; one purchase path | |

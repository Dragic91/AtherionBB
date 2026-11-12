# C03 study: live Bronzebeard open-world creature health scaling

Researched 2026-11-12 for OWNER-DECISIONS row **C03-w**. This is analysis only: no config, DB or server was changed.
- Evidence: `docs/evidence/C03-health-fit.txt` (fit tables, residuals, outliers).
- Data: `docs/evidence/C03-health-fit.tsv`, one row per Questie NPC with its pairing, factor and residuals.

## Question
What multiplier did live Bronzebeard put on open-world creature health? Ours is
`CoA.CreatureScaling.World.Health = "1.17 + 0.013 * level"`:
- the core default `WorldDefault` (`src/server/coa/CoACreatureScalingPolicy.h:293`), set the same way in `coa.conf:108`;
- applied in `OnCreatureSelectLevel` (`src/server/coa/CoACreatureScaling.cpp:232-248`) as `round(createHealth × m(level))`, where createHealth = `ceil(basehp × HealthModifier)`.

## Every live health reading found
| Source | Live creature health numbers? | Used |
|---|---|---|
| Questie-X-AscensionDB `Bronzebeard/AscensionNpcDB.lua` | **Yes**: 191 NPCs with `minLevelHealth`/`maxLevelHealth` and levels | **yes, the only source** |
| ascension-data WCR `creaturecache` (13,137) | No. HealthModifier only; FILE-GUIDE says "no level, faction, health" | gives the base multiplier |
| ascension-data `lua/harvest/*` | No. No Bronzebeard realm and no creature health | no |
| ascension-data `lua/MobSpells.lua` | No. Damage and avoidance only, not split by realm, not downloaded | no |
| pfQuest-ascension `units-ascension.lua` | No. Coordinates and level only | no |
| `refs/bronzebeard-live/*`, archived news | No. C03: "no numbers were published"; the July 2025 "difficulty" article is a snippet only | no |
| Forum (FoH, Oct 2025) | Player HP only: a level-30 mage with 1,800 HP was hit for about 800 | context only |
| Videos and screenshots in refs | Titles and descriptions only, no number written down | no |

So the study has **one secondary source**. It is hand-curated, with no capture date and no realm per reading.

## Method
1. Parse all 191 Questie rows.
2. Classify each row (counts below).
3. Pair each reading with **base = ceil(f32(basehp[exp] at the Questie level, unit_class) × f32(cache HealthModifier))**.
   - basehp comes from `creature_classlevelstats`; unit_class and exp come from `creature_template`.
   - All of it was read with SELECT only, through `server/scripts/common.sh` `bb_mysql`.
4. **factor = reading / base.**
5. Fit the models on the **primary set**, then score them on every subset.

| Class | Rows | Why |
|---|---:|---|
| clean | 123 | custom ID, one level, one value, paired (76 friendly, 47 hostile) |
| — primary | 69 | clean **friendly** NPCs whose Questie level equals bb_world's level |
| range | 28 | Questie gives a health or level range; scored as a secondary set |
| stock_copy | 28 | stock IDs: factor median 0.996, so these are **Classic Questie (vanilla) values copied in, not live readings**. Excluded. |
| placeholder | 5 | value 120 (stock level-6 base) on unrelated NPCs at levels 8 and 20 |
| not_paired / no_reading | 5 / 2 | not in bb_world or the cache, or no health |

Hostile creatures stay out of the primary set for two reasons:
- On live, Destiny Weaver showed them at a level that depends on the player.
- The low-level rows repeat a few values (91, 100, 103, 122, 134, 144) across mobs of different level, class and multiplier.

## Findings
1. **A tight flat cluster at ×1.206.**
   - 35 clean readings, levels 4-22, sit at a factor of 1.196-1.208 (median 1.2059; 1.2065 for base ≥ 300).
   - The cluster includes normal and elite creatures, friendly and hostile, with HealthModifier 0.98-2.2.
   - `round(base × 1.2056)` reproduces 24 of the 35 to the exact hit point. A flat ×1.2 reproduces only 5.
   - So live was **≈ ×1.206, not level-dependent, up to about level 22**. No single k fits every row, so live's base or rounding differs slightly from ours.
2. **A second cluster at ×1.322 (17 rows, levels 4-25).** That is exactly 1.2065 × 1.096. The cause is unexplained (an aura, or another realm).
   - Two Sakari rows at the same level and multiplier show both values (254011: 801 = ×1.324; 254013: 731 = ×1.208).
   - So it is a reading condition, not a different curve.
3. **Above level 25 the factor rises** to 1.345-1.630. There are 7 primary readings:

   | NPC | level | factor |
   |---|---:|---:|
   | Alenna | 25 | 1.345 |
   | Adrilia | 27 | 1.391 |
   | Ashara | 29 | 1.537 |
   | Emnil | 35 | 1.439 |
   | Bagamul | 41 | 1.567 |
   | Sister Alma | 55 | 1.552 |
   | Tagnur | 57 | 1.630 |

   - So live was **not flat over the whole range**.
   - Live was still below ours at every level (ours is +1% to +22% here, median +11%).
4. **Rank and elite.** There is no separate term: the clean elites match the normal-mob factor (Balnir ×3 at 1.206, Right Hand of His Majesty 1.205, His Radiant Majesty 1.207). Elite health comes from HealthModifier, as in our core.
5. **Class.** The paladin (n=3) and mage (n=8) medians run higher (1.42/1.43), but the samples are too small and too scattered to fit a class term.

## Fit (primary set, n=69; residual = model / reading − 1)
| Model | Median | RMS | ≤3% | ≤10% |
|---|---:|---:|---:|---:|
| ours `1.17 + 0.013 × L` | **+7.7%** | 14.7% | 13% | 52% |
| flat 1.207 | 0.0% | 12.1% | 45% | 67% |
| linear OLS `1.172 + 0.0069 × L` | +1.9% | 11.1% | 33% | 77% |
| **knee (L1): 1.207 to L20, then +0.0115/level** | **0.0%** | **10.6%** | **46%** | 75% |

By level band (all clean rows):
- **Levels 1-24 (n=112):** ours median +5.3%; flat and knee −0.1%.
- **Levels 25+ (n=11):** ours +8.7%, knee −7.6%, flat −22%.

Two checks support the knee:
- Fitting the slope on the 25+ rows alone, with the knee fixed at 1.207/L20, gives the same 0.0115.
- A saturating curve (cap 1.56) fits the 7 high readings better, but that is 3 parameters on 7 points, so it is not recommended.

RMS stays at about 11% for every model, because of the ×1.32 cluster and the scattered rows; no level curve removes them.

Outliers (full list in the evidence):
- **Below ×0.65:** Wayward Theologian 161713 (0.415), Jun'Kon 254006 (0.429), Icehide 76555 (0.626). bb_world/cache gives these HealthModifier 2-6, and the readings look like normal mobs. Either the live multiplier differed or the reading is wrong.
- **Above ×1.7:** Apothecary Ralden and Warden Kaelthar 764554/5 (1.780), the Tiki Masks 161854/6 (1.887), Aliscar Lend 162806/162943 (1.986, Questie level 32 vs db 12).

## What a player would feel
The multiplier is evaluated at the creature's **own spawn level** (`GetLevel()` in `OnCreatureSelectLevel`). Destiny Weaver then scales the pool by base(view)/base(own) (`destiny_weaver_scaling.cpp:473-478`). So the zone's mob level picks the multiplier, not the player's level.

Example: a normal warrior-class mob with HealthModifier 1.0, killed in its own zone. Kill time scales with health at equal player damage.

| Mob level | Base | Ours | Knee fit | Flat 1.207 | Ours vs fit |
|---:|---:|---:|---:|---:|---:|
| 10 | 198 | 257 | 239 | 239 | **+8%** longer kills |
| 30 | 955 | 1,490 | 1,263 | 1,152 | **+18%** |
| 60 | 3,052 | 5,951 | 5,088 | 3,682 | **+17%** |

- A level-60 player in a level-10 zone (view 56): ours 3,509 vs fit 3,258 (+8%).
- From about level 20 up, every kill takes about a sixth longer than the fit predicts at the same player damage.
- It fits the Oct 2025 "mobs too strong" complaints only in direction. Live had them with its own lower values, and creature damage (`World.Damage 2.16 + 0.013 × L`) was not studied, because no readings exist.

## Recommendation
**Adopt the fitted knee curve:**
```
CoA.CreatureScaling.World.Health = "max(1.207, 0.977 + 0.0115 * level)"
```
- Values: L1-20 = 1.207; L30 = 1.322; L40 = 1.437; L50 = 1.552; L60 = 1.667. Ours at L60 is 1.950.
- The core's formula parser accepts `max(a, b)` with `level` (`CoACreatureScalingPolicy.h`, the Factor/Expression parser).
- The change belongs in `server/conf/coa.overrides.conf`, which 40-configure.sh writes into `etc/modules/coa.conf` (realm.conf is only for temporary per-run overrides).
- Scenarios that assert today's values would need new expected values: `coa-creature-scaling` and `bb-P19-N3-creature-health-with-scaling`, including its Destiny Weaver view check.

The other two options:
- **Keep ours:** it is 1% (L4) to 21% (L22) above the ×1.207 cluster, rising with level, and about 11% above the readings at 25+.
- **Flat ×1.207:** exact below level 22, but about 22% too low above level 25, and 38% below ours at level 60.

**Confidence:**
- **MEDIUM for levels ≤ 22**: 35 readings in a ±0.7% band.
- **LOW for 25+**: 7 readings, ±10% scatter.
- **LOW-MEDIUM overall**, because everything rests on one unattributed source.
  - Questie-X-AscensionDB serves every classless realm.
  - 67 of the 69 primary NPCs also appear in other modes of the cache (53 in CoA), so some readings may not be Bronzebeard.
  - Cluster membership does not follow the cache modes.

The decision stays with the owner (C03-w).

## Side findings (not acted on)
- 7 NPCs have a Questie level that differs from bb_world. Examples: Dulcinea 162800 (Q17 / db 8), Eldor Hammer 162801 (21/8), Aldia Crayon 162802 (30/8), Aliscar Lend 162806 (32/12), Harvend Thorm 162807 (35/10). This is a C01/P19 parity item.
- Wayward Theologian 161713 shows Questie 341 vs ours 996 (HealthModifier 5.76 db / 6.0 cache), a ×2.9 gap. Worth a look under P19-N3: the live multiplier is the main suspect.

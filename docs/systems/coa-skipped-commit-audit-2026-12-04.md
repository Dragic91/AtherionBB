# Skipped CoA commits audit: coa/main vs bb/coa-sync-9

Repo: E:\Bronzebeard\repo\core\azerothcore-wotlk-coa. Read-only. coa/main = 22d7481417, bb/coa-sync-9 = f875c6b900, merge-base 4c45493055.
Audit date: 2026-12-04.

## Method and counts

| Step | Count |
| --- | --- |
| Non-merge commits in `bb/coa-sync-9..coa/main` (not ancestors) | 446 |
| Matched by a `(cherry picked from commit <full sha>)` trailer on bb/coa-sync-9 | 318 |
| Matched by `git cherry` patch-id (`-` lines) | 247 |
| **Not taken by either test** | **128** |
| ...of these, taken under an abbreviated trailer (2f6be1ce8f): ce8aa6a50e (whole, minus Necromancer Abomination Hook) and 24400295af (quest XP preview files only) | 2 |
| ...harness part of 99a80ad355 (16 creatures, dx/dy) ported without a trailer in f875c6b900 | partial |
| Commits with only class, conformance or doc files (no GENERAL file) | 42 |
| **Commits with at least one GENERAL file** | **86** |

How files were classified: class-specific when the path names a custom class (Ascension<Class>*.cpp, class scenarios, class SQL, class docs, conformance `classes/`); CONF for the class conformance tool (apps/coa-gameplay-test/conformance/**, docs/adr/** ADRs: 900+ files, all about the conformance method); GENERAL for everything else. Every GENERAL file was then read hunk by hunk. A path can be general while its content is class-coupled; those rows are marked D.

How presence was checked (step 4): each added line (12+ chars) of each GENERAL file was searched for in the same file on bb/coa-sync-9 (`git show bb/coa-sync-9:<path>`). Key hunks were then confirmed by hand with `git grep` on distinctive identifiers. SQL was searched across all of data/sql, so renamed files count too.

**Key context found during the audit:** Bronzebeard runs `CoA.ClassModel = "wcr"` (repo/server/conf/coa.overrides.conf, D-019): it is a **Warcraft Reborn** realm. Players learn the +1100000 copies of stock talents and spells. This makes some "custom class" commits stock-class fixes for us. Also `CoA.Battleground.WideBrackets.Enable = 1` (the coa.conf.dist default, not overridden), so battleground catch-up is live in the 10-29, 30-49 and 50-59 brackets.

Categories: (A) bug fix for non-class gameplay, should be taken; (B) harness or tooling capability other scenarios may need; (C) shared infrastructure, harmless; (D) class-coupled despite the path, or not used on Bronzebeard.

---

## 1. TOP PRIORITY: A items missing on bb/coa-sync-9

| # | sha | date | subject | general files | what the general change does | status on bb/coa-sync-9 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 7b9a6abe07 | 11-20 | fix(CoA/Guardian): guardian batch 2 (#12896) | Player.cpp/.h, Unit.cpp, SpellAuraEffects.cpp, SpellAuras.cpp, Spell.cpp, SpellEffects.cpp, SpellInfo.cpp, apps/coa-tests/warcraft_reborn/run.py | **Mislabelled: no Guardian code at all.** Core special cases that check a stock talent id now also accept its Warcraft Reborn twin (`GetSpellTwinSource`, `*OrTwin`, new `Player::HasTalentOrTwin`, triggered spells cast via `GetSpellTwinFor`). Covers Epidemic, Divine Plea + Guarded by the Light (Aura of Despair), Improved Barkskin, Feeding Frenzy, Hysteria, Ebon Plaguebringer/Crypt Fever (stops 2 error logs per disease), Guardian Spirit, Bestial Wrath/The Beast Within (cast + immunity), Glyph of Pain Suppression, Improved Felhunter, Divine Storm. Fixes #12022. | **MISSING** (no `HasTalentOrTwin`; Unit.cpp:7057 still `GetAuraEffectOfRankedSpell(49036`; SpellAuraEffects.cpp:1679/1776 still `HasTalent(63410`). Highest priority: on our wcr realm these talents do nothing. |
| 2 | 367847432a | 12-01 | fix(CoA/Primalist): Totemic Smash, Rupturer, pets (#14491) | src/server/coa/AscensionTaming.cpp | `SummonCosmeticPet`: only a classless Hero reuses a stable slot of the same kind. Before this, summoning a wardrobe (cosmetic) pet could **overwrite a hunter pet kept in the stable**. Stock/WR classes reach this path (`CosmeticPetSpells` has a Stock branch, spells 1100883...). | **MISSING** (no `sorted &&` guard). Possible pet loss. |
| 3 | 30ca408bf7 | 11-27 | fix(CoA/Resources): fix class resource generation (#13996) | Player.cpp, StatSystem.cpp, SpellEffects.cpp, AscensionCustomResourceData.h | Player::Regenerate: a negative regen (rage/runic decay) is no longer scaled up by `MOD_POWER_REGEN_PERCENT`. `UpdateEnergyRegen`: flat `SPELL_AURA_MOD_POWER_REGEN` energy is divided by 5 (per 5 s to per s), not by 5000, so such auras actually work. `UpdateAllStats` now calls `UpdateEnergyRegen`. `EffectAscensionRestoreBaseManaPct` uses `CanReceivePowerFromSpell`. The resource-data hunks are class rows (D). | **MISSING** (StatSystem.cpp:1131 still `/ (5 * IN_MILLISECONDS)`; Player.cpp:2064 unchanged). |
| 4 | 1234edf6ea | 11-27 | fix(battlegrounds): keep wide-bracket catch-up faithful across all classes (#13884) | AscensionBattlegroundCatchUp.cpp/.h, AscensionBattlegroundCombat.cpp/.h, AscensionBattlegroundBracketsPolicy.h, SpellMgr.cpp, SpellEffects.cpp, SpellInfo.h, Unit.h, spell_generic.cpp, spell_mage.cpp, spell_priest.cpp, AscensionMysticEnchant*.cpp, BG tests and 4 scenarios | The catch-up lifts health only through `UNIT_MOD_HEALTH`, with no Stamina lift, so Stamina multipliers do not compound and nothing spills over to pets. 241 % max-HP, leech and derived spells skip the catch-up (`AscensionBattlegroundCatchUpSkip`, propagated to WR twins and namesakes at load). Fixes for Mana Shield/Ice Barrier style scripts, Divine Aegis, generic % max-HP heals and Mystic Enchant procs. | **MISSING** (BattlegroundCombat.cpp 0/40 lines, CatchUp.cpp 1/182). Live on our realm because WideBrackets.Enable=1. The base for 1b138d528e and 0af6e6af86 (feature rows below). |
| 5 | 8e5efa38f3 | 11-18 | fix(CoA): mixed batch 4 - Stormbringer, Witch Doctor, Runemaster, items, dummies, Blackrock Caverns (#12729) | data/sql/.../rev_20261118_12694_coa_brc_zealot_borer_corpses.sql; AscensionTravelPermit.cpp; AscensionNativeItemScaling.cpp; mod-destiny-weaver destiny_weaver_scaling.cpp; native_item_stat_query harness; 4 scenarios | (a) Blackrock Caverns decorative corpses 6450097-6450101 and 6450168 get UNIT_FLAG_NON_ATTACKABLE. A cleave on them kept players in combat, unable to leave the dungeon (#12694). (b) Opening the Travel Permit 977028 menu no longer starts its 5-min cooldown (#12684). (c) Native item scaling: a stored key equal to the item level is the authored item. Fixes "Requires Level 12" items that refused to equip with "must reach level 16" (#12700). (d) Destiny Weaver shows an idle `npc_advanced_training_dummy` at the player's level, not 57 (#12681). The AscensionCompat rank-ordering hunk is Runemaster (D). | **MISSING**, all four (BRC rows on bb only in rev_20261104_10 with no flag; no `RemoveSpellCooldown` in TravelPermit; no `level == base->ItemLevel`; no dummy check). |
| 6 | 9d623e9f8b | 12-01 | fix(CoA/Ranger): Woodland Stalker, PvP set proc (#14490) | data/sql/.../rev_20261130_01_gladiators_vestments_damage_only_proc.sql | New `spell_proc` row for Gladiator's Vestments 954150 (leather PvP set): procs only on damaging melee hits, 10 s cooldown. Non-damaging melee abilities had been casting Ravenous Strike and breaking saps and stealth. | **MISSING** (no 954150 anywhere in data/sql). |
| 7 | 292a43edba | 11-12 | fix(CoA): class and item batch 1 - Reaper Tormentor and Scythe Sweep, 14 Worldforged pickups (#12153) | data/sql/.../rev_20261112_91_coa_worldforged_editor_batch_7.sql | Worldforged editor batch 7: 14 pickup gameobjects moved onto the floor or their LootCollector spot (#12075-#12119). Missing Ascension props restored (pick axe, salvage crates, nest/troll props, wrecked boat). Duplicate spawns hidden (6940827, 6940824, 6941036). | **MISSING** (guid 6942088 etc. absent). Check that the guids exist in our world DB first. |
| 8 | 516b38ea73 | 11-13 | fix(CoA/Mercenary): keep FFA PvP after sanctuaries (#12258) | AscensionMercenary.cpp; harness run.py/CoAGameplayTest.cpp/README; 2 scenarios | `OnPlayerUpdateArea`: an active Mercenary gets the FFA PvP flag back once the area settles after leaving a sanctuary (it was lost). | Core **MISSING**. Only the metrics were ported (84f6938035), because the note filed #12258 as "retaliation work". It is a plain Mercenary-mode bug fix; Bronzebeard runs Mercenary (864bd5cda3). |
| 9 | 667949c376 | 12-02 | feat(CoA/Starcaller): conformance pass for class 26 (#14650) | SpellAuraEffects.cpp (mana leech tick); StatSystem.cpp (Starcaller, D) | `HandlePeriodicManaLeechAuraTick` removes TAKE_DAMAGE-interrupt auras only when the spell lacks `SPELL_ATTR4_DAMAGE_DOESNT_BREAK_AURAS`, and never its own aura. Stock code broke any CC/sleep on every drain tick. | **MISSING** (SpellAuraEffects.cpp:7088 unchanged). |
| 10 | 453134b71b | 11-22 | fix(CoA/Cultist): Despoiled Ground self procs and overlapping ground auras (#13206) | SpellAuras.cpp (UpdateTargetMap); harness `dynamic_object_count`, run.py, README | When two ground effects of the same spell and caster overlap and cannot stack, the target keeps the application it holds. Before, each 500 ms refresh swapped them, restarting the tick timer and changing the duration. Applies to every DynObj aura (stock AoE ground effects too). | **MISSING**. Generic core change; test on stock ground spells before taking. |
| 11 | 6005e9cf2b | 11-28 | fix(CoA): PvP batch 2 Fracture and Overcharge (#14183) | Spell.cpp; AscensionCompat.cpp (Tinker 524835, D); 2 Call Board scenarios | `Spell::CheckCast` no longer refuses a POWER_BURN/POWER_DRAIN spell against a target without that power when the spell also deals direct school damage (the burn effect already skips such targets). Also adds Call to Arms: Battleground tests (quest 81260 win credit; same-day repeat on the Call Board). | **MISSING**. bb still uses `HasActivePowerType` at Spell.cpp:6408 (CoA's `CanLosePowerToSpell` came from skipped 86d9ec0f27), so adapt the hunk. |
| 12 | 8ac10dd81b | 12-01 | feat(CoA/Reaper): conformance pass for class 30 (#14528) | Unit.cpp/.h, SpellAuraEffects.cpp, SpellAuras.cpp/.h, Spell.cpp; harness `distracted`, checks.json; scenario resilient-constitution-reflected-damage | Resilience no longer reduces self-inflicted damage (melee, spell, DoT, leech) unless the damage was reflected. New `SpellNonMeleeDamage::reflected` and `Aura::m_isReflected`. The Reaper Spiritual Reflexes dodge removal and the resource tables are class (D). | **MISSING**. |
| 13 | a764eeb104 | 11-20 | fix(CoA/WitchHunter): pet PvP tuning and stealth (#13010) | Unit.cpp `GetAscensionPvpTuningDamageMultiplier` | Pets and guardians also apply their owner's reviewed PvP tuning auras (aura 322 copies, e.g. 1582385) against players. Before, pets dealt untuned PvP damage. Applies to any class with pets. | **MISSING** (3/8 lines, the new owner branch absent). Check that the WR classes carry these auras. |

### A items that need an owner decision (design changes, not plain bug fixes)

| sha | subject | what it does | note |
| --- | --- | --- | --- |
| d6bd8e1104 (+948e20374e, 5437535083) | feat(CoA/WarcraftReborn/Wildcard): crit reduction for stock tank stances (#12455) | Defensive Stance 71/**1100071**, Bear 5487/**1105487**, Dire Bear 9634/**1109634** and Protection-spec Righteous Fury 25780/1125780 grant aura 991293: 6% less melee crit taken and full daze immunity (`Unit::GetMeleeDazeChance`). | MISSING (AscensionTankStanceCritReduction.cpp absent). It targets WR realms, so it applies to us. 948e20374e (the base: CoA stances, aura, `GetMeleeDazeChance` refactor, harness metrics `melee_crit_taken_chance`/`daze_taken_chance`) must come first. |
| 499fccabff | fix(Core/Combat): scale crit damage bonus only and enforce Aura 163 DmgClass (#14653) | Aura 163 (MOD_CRIT_DAMAGE_BONUS), 169 and 203/204 now scale only the crit **bonus**, not the whole hit, and aura 163 respects MiscValueB as a DmgClass mask. Based on Ascension live logs (ADR 1441). | MISSING. Changes stock math: a "+3% critical damage" meta gem gives 203%/151.5% instead of 206%/154.5%. Also touches 33 class conformance expectations. Decide whether we follow Ascension or WotLK. |
| 1b138d528e | feat(CoA/Battleground): defensive gear catch-up (#13989) | Wide-bracket catch-up also lifts defensive gear (armor/stamina from items). New PlayerScript hook, Player/PlayerStorage/Unit.h hooks, config. | MISSING. Needs 1234edf6ea. Feature. |
| 0af6e6af86 | fix(CoA/Battleground): align lifted spell output (#14397) | BG rank catch-up (raise/lower spells to top rank), stat-term parity, class tuning follows the lift level. AscensionClassTuningData.h, about 100 new coa.conf keys, Unit/StatSystem/Spell hooks. Harness options `battleground_rank_catch_up`, `battleground_class_tuning_follow_lift`, `battleground_stat_term_parity`; metrics `spell_damage_min/max`, `spell_heal_min/max`; 46 scenarios. | MISSING. Large; needs 1234edf6ea and 1b138d528e. Covers all classes including WR. |
| 96fd4e78f1, 6fa37970ef | fix(CoA/Mercenary): apply and enforce Criminal (#13652); announce Criminal kills (#14540) | New AscensionMercenaryCriminal.cpp (411 lines): Criminal status for Mercenaries (no trade/queue/travel, capital hostility, durations, self defence) plus kill announcements. | MISSING. A whole PvP-mode feature. |
| e3b28b016d, 4ef6e90d57 | Mercenary retaliation, Crow's Cache gate (#12376); fight back ruleset attackers in cities (#13015) | Crow's Cache now requires the Mercenary aura (`Eligible(level, highRisk, mercenary, alive)`); FFA bytes are resent after a no-PvP area change; Mercenaries can fight back (faction view) against ruleset players who attack them in cities. | Left out on purpose ("retaliation view not on this branch", 864bd5cda3). The FFA-resend hunk in e3b28b016d is a fix that pairs with #8 above. |
| d5735606e4 | feat(CoA/PvP): live Glory and Conquest Points (#14010) | Glory/Conquest granted live during the BG; new AllBattlegroundScript hook; AB hook. | Conflicts with our "one battleground reward path" (CoABattlegroundRewards.cpp does not exist on bb). Review only. |
| 5b22c99199 | fix(DB/CoA): Upper Blackrock Spire bosses get 15-player raid health (#14422) | UBRS bosses' HealthModifier and coa_dungeon_health rows for a 15-player raid. | Skipped on purpose: sync-5 merge 5c76962e67 says "UBRS health kept". |
| d274258d17 | fix(CoA): remove glyph sources (#10867) | Removes glyph sources (468-line SQL); glyphs turn grey. | Left out on purpose (15e0a0ba53). |
| 516f3be365 | feat(CoA/EconomyLog) (#13414) | Optional economy log (67 general files, new PlayerScript/MailScript hooks). | Left out on purpose (a74d0049d6): conflicts with player-script hooks. |
| 6d6c1eb5f4 | feat(CoA/WorldBoss): Kaldros Depthbreaker (#11330) | CoA's Kaldros instance, SpellFix, `boss_world_custom_coa.cpp` changes (world bosses give chest 1615011; a player logs back in at the boss map entrance after it closes), raid release policy. | Bronzebeard has its own Kaldros (P19.M1, boss_kaldros_bb.cpp). The shared `boss_world_custom_coa.cpp` hunks (31/86 lines present) are worth a diff review: the re-login-at-entrance fix may apply to other world bosses. |

---

## 2. B items (harness and tooling) missing or partial on bb/coa-sync-9

Presence was checked by token in bb's apps/coa-gameplay-test and src/server/coa (run.py, CoAGameplayTest.cpp, README).

| sha | capability | present on bb? |
| --- | --- | --- |
| d08ffacfaa | Actions `spell_mod_mutant`, `fall`, `set_aura amount`; metrics `applied_aura_count`, `melee_crit_chance_refreshed`, `item_armor_by_subclass`, `victim_state` filter, `critical`/`glancing`/`blocked` filters on damage metrics, `spell_log_count`, `spell_absorb_total`, `spell_resist_total`, `spell_calc_amount_hooks`, `spell_duration_ms`, **event-time metrics** (`event_first_ms`, `event_interval_min/max/median_ms`, CoAGameplayTimeline), `school_prohibited`, `charmed`; 1-hour accelerated runs; creature limit 8 to 12; verify_all/batch `clock` param; Player::GetExactStatValue, SetRealDodgeParryForTest | Partial: `set_combat_avoidance`, `cast_no_target`, `spell_resist_chance` present. The rest MISSING. |
| 86d9ec0f27 | `move_point` (present), `target_owner`, `pet_melee_hits`/`pet_melee_blocked`, `resisted` filter, `target_entry`/`caster_entry` (present), SMSG_SPELLDAMAGESHIELD recording, about 25 `owned_creature_*` reads (summon_count, distance_2d, health_modifier, stat, aura_max_duration, applied_aura_count, spell_cast_count, attack_time, crit_chance, run_speed, AP/SP, resistance, hit, cast_speed, threat, power, react_state, avoided_count, threat_multiplier, spell crit), `power_type`, `active_power`, `game_time_ms`, `repair_at`, `durability_loss`, `equipped_durability`, `melee_crit_chance_against`, `track_creature_type`, CoAGameplayIsolation, verify_all `conformance_reruns` | Partial (about 20%). The `nearby_creature_count dead` filter was ported in 673109b18a. |
| 6b11dce855 | Creature fixture `min_level_armor` (pins armor of level-range templates, so damage reads are stable) | MISSING |
| 02b99a3701 | Records `SMSG_PLAY_SPELL_VISUAL` (499) packets | MISSING |
| eefb2a1b0b | `client_cooldown_ready`, `client_cooldown_clears`, `client_cooldown_blocked_casts` (the client-side cooldown model) | MISSING |
| e1a335225d | test_runner additions (5/11 present) | partial |
| 453134b71b | `dynamic_object_count` | MISSING |
| b31e502020 | `item_usable` (native `Player::CanUseItem`) | MISSING |
| 6c632bc83d | Fixture `melee_hit_bonus`, `set_aura refusable`, `relocate around_owner`, `skill_bonus`, `cast destination_unit`, `swim_speed_rate`, `healing_power`, creature cast `allowed_refusal`/`triggered:false`, `creature_cast_result`, `owned_creature_combat_reach/position`; **tools/verify_all.py writes the scenario list to an `@file` when the Windows command line is too long** | Partial: `combat_rating_bonus` and `creature_attack` present. The rest MISSING (`fromfile_prefix_chars` absent). |
| b04f369edf | `cast ignore_gcd`, `cast_until_aura`, `set_combat_avoidance block`, `melee_missed_taken`, `spell_damage_with_resist_total`, `dynamic_object_radius`/`_size`; tools/check_comments | MISSING |
| fb9ef696b5 | `melee_attack_taken_last_ms`, `spell_heal_absorb_total` | MISSING |
| b6b099fe35 | Fixture `dx`/`dy` and `face_caster` (present), `attack_until_swings` and `melee_*_dealt` (present), `cast_until_aura stop_target`, `cast_until_owned_creature`, `owned_creature_total_cast_count`, `owned_creature_copy_x/y`, `melee_blocks_taken_count/total` | Partial |
| 99a80ad355 | Creature limit 16 and dx/dy (ported in f875c6b900), `spell_cooldown_modify_count` | Partial: the metric is MISSING |
| 03299ae74f | `weapon_damage_max`, `periodic` filter on resist/absorb totals, apps/coa-gameplay-test/checks.json, tools/check_source; `Spell::SetSpellSchoolMask` (C) | Partial (checks.json 12/36) |
| 948e20374e | `melee_crit_taken_chance`, `daze_taken_chance` (need `Unit::GetMeleeDazeChance`) | MISSING |
| 0af6e6af86 | `spell_damage_min/max`, `spell_heal_min/max`, battleground config case options, batch/test_batch exclusivity | MISSING |
| 8ac10dd81b | `distracted` metric, checks.json | MISSING |
| 22991e6c14, adbe25960c | `owned_creature_remaining_ms`, `ranged_taken_crit_chance`, `periodic` damage filter, `spell_mod_mutant` up to 10000% | Mostly present (80%), except `spell_mod_mutant` |
| 516f3be365 | `economy_log` case option, `money_mail_id`, `auction_id`, `use_nearby_gameobject entries`, `nearby_gameobject_count` (present) | Left out with the economy log; `entries` lists would help other scenarios |
| 6005e9cf2b | Call Board / Call to Arms BG tests (quest 81260) | MISSING (test only) |
| 73a870b2dc | Core hook `UnitScript::OnUnitUpdateRunSpeed` (C infrastructure; its user is Bloodmage Running Wild) | MISSING |
| 170d966376 | `ModifyHealReceived` passes the recipient (UnitScript `ModifyHealReceivedFor`), `SpellInfo::UsesMaxHealthForCost` (C) | MISSING |

---

## 3. Full table: every skipped commit with at least one GENERAL file (86)

Date order. "Present" = already on bb/coa-sync-9.

| sha | date | subject | general files (abridged) | general change | cat | bb status |
| --- | --- | --- | --- | --- | --- | --- |
| 292a43edba | 11-12 | class and item batch 1 - Reaper, 14 Worldforged pickups | rev_20261112_91_coa_worldforged_editor_batch_7.sql | Worldforged pickup positions, props, hidden duplicates | A | MISSING |
| c869657e3e | 11-12 | Bloodmage empowered Sanguine Mend instant | AscensionCompat.cpp, Spells/AscensionPooledVitality.h, coa-tests/pooled_vitality | Client tooltip rewrite for Bloodmage family only | D | missing (skip) |
| d08ffacfaa | 11-12 | Templar: add conformance tool and fixes | harness (run.py, batch.py, test_*, README), CoAGameplayTest.cpp, CoAGameplayTimeline.*, Player.h, StatSystem.cpp, SpellInfo.cpp (Blessed Padding, Templar), blessing_of_eonar SQL (Templar library), tools/check_source, verify_all | See B list; SpellInfo and SQL hunks are Templar | B + D | partial |
| 180093e8ec | 11-13 | Venomancer batch 5 | mod-spellbook/spellbook.cpp | Book lists future-level trainer offers | C | present |
| 516b38ea73 | 11-13 | Mercenary keep FFA after sanctuaries | AscensionMercenary.cpp, harness, 2 scenarios | FFA flag restored after leaving a sanctuary | A | core MISSING, metrics present |
| 1c26dc635f | 11-14 | KoX Claws of Hell | scenario knight-warbringer-...json | Class scenario | D | skip |
| 6b11dce855 | 11-14 | gameplay-test: pin fixture armor, ... | harness, CoAGameplayTest.cpp, scenario | `min_level_armor` | B | MISSING |
| 86d9ec0f27 | 11-14 | Necromancer conformance fixes and tools | harness, CoAGameplayTest, CoAGameplayIsolation.*, Unit.cpp/.h, SpellAuraEffects, Spell.cpp, SpellEffects (CanLosePowerToSpell: Necromancer mana pool), tools | Harness B; core is Necromancer-only | B + D | partial |
| ba6b0484f2 | 11-14 | conformance cycle script | tools/check_source.py | Conformance tool registration | D | skip |
| d3534ccaa6 | 11-14 | Tinker batch 5 | Handlers/CombatHandler.cpp, harness | A mounted player's CMSG_ATTACKSWING gets SMSG_ATTACKSTOP, so the client leaves auto-attack (found via the Mechsuit; harmless for everyone) | C | MISSING (CombatHandler), harness mostly present |
| e3b28b016d | 11-14 | Mercenary retaliation, Crow's Cache gate | AscensionCrowsCache*.{cpp,h}, AscensionMercenary.cpp, CrowsCachePolicyTest, harness, 6 scenarios | Crow's Cache needs Mercenary (design); FFA bytes resent after a no-PvP area change (fix) | A-design | not taken on purpose |
| 07f84867ae | 11-15 | Chronomancer batch 1 | Trainer.cpp/.h, NPCHandler.cpp, custom_intellect_buff_exclusivity.sql, trained_rank_memory | Trainer list republished when a spell is held as a temporary replacement (custom-class talent replacements only); custom-class Intellect buffs exclusive | D | missing (skip) |
| 1a16a6e0eb | 11-15 | Barbarian Body Builder... | AscensionClassMechanics12To17.cpp, AscensionCompat.cpp | Barbarian only | D | skip |
| 5437535083 | 11-15 | refactor: shared tank stance check | AscensionTankStanceCritReduction.cpp | Refactor of 948e20374e | C | MISSING (with 948e20374e) |
| 948e20374e | 11-15 | tank stances cut melee crits and dazes | AscensionTankStanceCritReduction.cpp (new), AscensionTankStances.h, Unit.cpp/.h (`GetMeleeDazeChance`), CoAScriptLoader, harness, 2 scenarios | Aura 991293 for CoA tank stances; daze formula moved to `GetMeleeDazeChance`, 0 with the aura | C (base for d6bd8e1104) | MISSING |
| c88084144b | 11-15 | Barbarian Spear Thrower... | AscensionSummonDamage.cpp, Pet/AscensionLevelDamageSummons.h, StatSystem.cpp | Guardian AP for the listed custom summons | D | skip |
| d274258d17 | 11-15 | remove glyph sources | rev_20261102_95_coa_remove_glyphs.sql, harness, scenario | Glyph removal | design | left out on purpose |
| 1bb56f5b79 | 11-16 | Chronomancer Artificer's Wand ranks | AscensionCompat.cpp, Player.cpp | Temporary replacement rank pairing (used only by custom-class TalentReplacements, class ids 12+) | D | skip |
| d6bd8e1104 | 11-16 | WarcraftReborn/Wildcard stock tank stance crit reduction | AscensionTankStanceCritReduction.cpp, 3 scenarios | Stock and WR Defensive Stance, Bear/Dire Bear, Prot Righteous Fury get 991293 | A-design | MISSING |
| 02b99a3701 | 11-17 | Bloodmage Running Wild blood burst | README, CoAGameplayTest.cpp | Record SMSG_PLAY_SPELL_VISUAL | B | MISSING |
| 73a870b2dc | 11-17 | Bloodmage Running Wild riding speed | AscensionMountSpeed.cpp, Unit.cpp, UnitScript.{cpp,h}, ScriptMgr.h | New `OnUnitUpdateRunSpeed` hook (C); Running Wild 800175 user (D) | C + D | MISSING |
| 8071fe2a37 | 11-17 | Stormbringer class batch 1 | AscensionPvePower/PvpPower.cpp, SpellAuraEffects.cpp, SpellInfo.h | `AscensionInheritsPowerScaling` flag; proc 707615 | D | skip |
| 91ff9c3c7b | 11-17 | Primalist Magma Fissure | CoAScriptLoader.cpp | Registers a class script | D | skip |
| adbe25960c | 11-17 | Witch Hunter conformance pass | harness, AscensionCompat.cpp, Unit.cpp, SpellInfo.cpp, tools | Harness B (mostly present); WH ranged shots and channel defend (D) | B + D | partial |
| 22991e6c14 | 11-18 | Witch Hunter conformance follow-up | harness, CoAGameplayTest.cpp | `owned_creature_remaining_ms` | B | mostly present |
| 6fc072f66f | 11-18 | Necromancer Bonefreeze... | AscensionAuraAmounts.cpp | Aura amount sent for APPLY_AURA_TO_SUMMONS effects | C/D | missing |
| 8e5efa38f3 | 11-18 | mixed batch 4 (BRC, items, dummies) | BRC SQL, AscensionTravelPermit.cpp, AscensionNativeItemScaling.cpp, mod-destiny-weaver, AscensionCompat.cpp, harness | See A #5 | A | MISSING |
| ced81e8073 | 11-18 | Stormbringer Tempest Sovereign relog silent | mod-spellbook spellbook_notify.{cpp,h}, spellbook.cpp, AscensionCompat.cpp | Mute/Unmute of temp-replacement notices | C/D | partial |
| eefb2a1b0b | 11-18 | class abilities batch 1 | harness, CoAGameplayTest.cpp, Player.cpp | Client cooldown model metrics (B); temp replacement notice (present) | B | harness MISSING |
| 7b9a6abe07 | 11-20 | "Guardian batch 2" | Player.cpp/.h, Unit.cpp, SpellAura(Effect)s.cpp, Spell.cpp, SpellEffects.cpp, SpellInfo.cpp, warcraft_reborn harness | WR twin talents in core special cases | **A (high)** | MISSING |
| 90cca54837 | 11-20 | class abilities batch 3 | Player.cpp, Unit.cpp, AscensionPooledVitality.h | Bloodmage Nightmare, Stormbringer Shock SP | D | skip |
| a764eeb104 | 11-20 | WH pet PvP tuning and stealth | Unit.cpp | Pets apply the owner's PvP tuning auras | A | MISSING |
| e1a335225d | 11-20 | class abilities batch 2 | PetAI.cpp/.h, Pet.cpp, voice_of_bwonsamdi SQL, harness | Air Elemental ranged chase (D; ChaseVictim refactor harmless); WD SQL (D); harness B | D + B | partial |
| 4ef6e90d57 | 11-21 | Mercenary fight back in cities | AscensionMercenary.cpp, scenario | Retaliation faction view | A-design | not taken on purpose |
| 5c183799e9 | 11-21 | class abilities batch 4 | AscensionClassMechanics.cpp | Ranger | D | skip |
| c9be83a58f | 11-21 | Venomancer Druid incarnations | AscensionCompat.cpp, AscensionIncarnation.h | Venomancer Sea Serpent incarnation | D | skip |
| d16eea7a9b | 11-21 | ship static client data in the MPQs | 70 files | Reverted by 5accc59caa | n/a | net no-op |
| d40db1682c | 11-21 | stream vanity prices from the server | AscensionCompat.cpp | VanityCollection price rows streamed at login | A/C | present (`SendVanityCollectionRow`, `LoadVanityCollectionPatchRows` on bb) |
| 453134b71b | 11-22 | Cultist Despoiled Ground + overlapping ground auras | SpellAuras.cpp, harness | See A #10 | A/C | MISSING |
| 5d2c53c6e9 | 11-22 | KoX batch 2 | Trainer.cpp, Player.cpp/.h | `GetClientShownSupersededSpell` (temp replacements) | D | skip |
| 6956f5962c | 11-22 | Bloodmage batch 1 | mod-spellbook, AscensionTrainerProficiency.* | Gated on `IsAscensionClass` | D | skip |
| 755b66e049 | 11-22 | Challenges auras off hostile summons | mod-coa-challenges CoA.Challenges.Spells.cpp, scenario | Challenge auras only on friendly summons | A | present |
| b31e502020 | 11-22 | Witch Doctors take quest 7503 | rev_1795357201759000000.sql, harness | Custom class bits on item 18361 and quest 7503 (D); `item_usable` metric (B) | D + B | MISSING |
| 6c632bc83d | 11-23 | Witch Doctor conformance pass | harness, CoAGameplayTest, Unit.cpp, SpellAuras.cpp, SpellMgr.cpp, tools/verify_all.py | Harness and verify_all `@file` (B); core WD-only (D) | B + D | partial |
| f80a6f71f7 | 11-23 | Wildcard batch 1 | AscensionWildcard*.cpp, AscensionSkillcardProcRules.h, AscensionDummyFixGeneric.cpp (rename only), 3 SQL, 14 scenarios | Wildcard skill cards | D (Wildcard mode; we are wcr, not Wildcard) | skip |
| b04f369edf | 11-24 | Sun Cleric conformance pass | harness, coa-mechanics/entries.json, tools/check_comments | See B list | B | MISSING |
| fb9ef696b5 | 11-24 | Felsworn conformance pass | harness, coa-tests/resource_generation, AscensionCustomResourceData.h, tools | B metrics; resource rows (D) | B + D | partial |
| 5accc59caa | 11-25 | restore client data streaming | 70 files | Revert of d16eea7a9b | n/a | present (all added lines on bb) |
| 96fd4e78f1 | 11-25 | Mercenary apply and enforce Criminal | AscensionMercenaryCriminal.cpp (new), AscensionMercenary.*, CoAScriptLoader, 9 scenarios | Criminal system | A-design | MISSING |
| b6b099fe35 | 11-26 | Cultist conformance pass | harness, CoAGameplayTest.cpp | See B list | B | partial |
| 0954ce1d28 | 11-27 | Sun Cleric Eclipse HoT | SpellAuraEffects.cpp | Family 33 spell id | D | skip |
| 1234edf6ea | 11-27 | BG wide-bracket catch-up faithful across classes | 24 files | See A #4 | A | MISSING |
| 170d966376 | 11-27 | Bloodmage conformance pass | UnitScript.{cpp,h}, ScriptMgr.h, Unit.cpp, SpellInfo.{cpp,h}, SpellMgr.cpp, SpellAuraEffects.cpp, class data | Heal hook recipient, `UsesMaxHealthForCost` (C); class DR/pacify (D) | C + D | MISSING |
| 1b138d528e | 11-27 | BG defensive gear catch-up | 22 files | Gear catch-up | A-design | MISSING |
| 30ca408bf7 | 11-27 | fix class resource generation | Player.cpp, StatSystem.cpp, SpellEffects.cpp | See A #3 | A | MISSING |
| 96c1767734 | 11-27 | Cultist extra_spells | CoAGameplayTest.cpp, SpellInfo.cpp | Insanity cost 801153 | D | skip |
| d5735606e4 | 11-27 | live Glory and Conquest Points | AscensionGlory.*, AscensionConquest.h, CoABattlegroundRewards*, BattlegroundAB.cpp, AllBattlegroundScript.* | Live BG currency | D (divergent BG reward path) | review only |
| f2b8382283 | 11-27 | conformance extra_spells audit | SpellMgr.cpp, tools | Class DR id | D | skip |
| 2338c64d56 | 11-28 | Venomancer batch 7 | Spell.cpp | Open-lock keeps Sea Serpent Form | D | skip |
| 3060fd44ff | 11-28 | Sun Cleric extra_spells | AscensionSpellProgressionData.h, SpellMgr.cpp | Class rank and DR | D | skip |
| 4a804f1a6c | 11-28 | Witch Hunter extra_spells | run.py, CoAGameplayTest.cpp | Small harness tweak | B (minor) | missing |
| 516f3be365 | 11-28 | Economy log | 67 files | Optional economy log | design | left out on purpose |
| 6005e9cf2b | 11-28 | PvP batch 2 Fracture and Overcharge | Spell.cpp, AscensionCompat.cpp, 2 scenarios | See A #11 | A | MISSING |
| d35d1bdd4e | 11-28 | tune Templar BG output | AscensionBattlegroundCatchUp.cpp, BracketsPolicy.h, coa.conf.dist, tests | Templar BG tuning | D | skip |
| 06712738f2 | 11-29 | stop cross-class buff stacking | 2 SQL (spell_group 2110001+), tools/coa_class_buffs.py, 15 scenarios | Custom-class buffs only (300857, 561237 ...) | D | skip |
| 24400295af | 11-29 | Venomancer batch 8 | AscensionQuestLog.cpp, mod-dynamic-xp, 2 scenarios | Quest XP preview #4576 | A | **present** (2f6be1ce8f) |
| d51f552412 | 11-29 | Felsworn extra_spells | AscensionCompat.cpp, SpellMgr.cpp | Felsworn rift, DR | D | skip |
| fd0fe7e57a | 11-29 | Necromancer Life For Power cap | Unit.cpp | 707194 | D | skip |
| 03299ae74f | 11-30 | Ranger conformance pass | checks.json, harness, AscensionClassMechanics.cpp, Spell.h, SpellMgr.cpp, tools | B; `SetSpellSchoolMask` (C); class (D) | B + D | partial |
| 45feb99def | 11-30 | Stormbringer Superconductor | AscensionResourceTalents.cpp, resource-talents.json | Stormbringer | D | skip |
| 5b22c99199 | 11-30 | UBRS 15-player raid health | SQL, scenario | UBRS health | design | kept on purpose (5c76962e67) |
| 99a80ad355 | 11-30 | Primalist conformance pass | harness, classic_combat, class data, Unit.cpp (Primalist SP) | Creature limit 16 and dx/dy (ported); `spell_cooldown_modify_count` | B | partial |
| 0af6e6af86 | 12-01 | BG align lifted spell output | 67 files | See owner-decision table | A-design + B | MISSING |
| 367847432a | 12-01 | Primalist ... pets | AscensionTaming.cpp, AscensionClassMechanics26To32.cpp (D) | See A #2 | A | MISSING |
| 6d6c1eb5f4 | 12-01 | Kaldros world boss | SQL x2, mod-coa-raid-difficulty (SpellFix, boss_kaldros_instance_coa, boss_world_custom_coa), AscensionRaidReleasePolicy.h, raid_release test | CoA Kaldros | superseded | BB has its own; review boss_world_custom_coa hunks |
| 6fa37970ef | 12-01 | Mercenary announce Criminal kills | AscensionMercenaryCriminal.cpp, scenario | Needs 96fd4e78f1 | A-design | MISSING |
| 8ac10dd81b | 12-01 | Reaper conformance pass | Unit.cpp/.h, SpellAura(Effect)s, Spell.cpp, harness, checks.json, mountain_and_reflexes | See A #12 | A + B | MISSING |
| 9d623e9f8b | 12-01 | Ranger Woodland Stalker, PvP set proc | gladiators_vestments SQL | See A #6 | A | MISSING |
| 197962d362 | 12-02 | classify CoADungeonSpellDamage.h | tools/coa_file_classes.json | Tool not on bb | D | n/a |
| 3b55f1292b | 12-02 | Pyromancer Dragon Leap BG-only | clock_policy.json, test_batch.py | Class test registration | D | skip |
| 499fccabff | 12-02 | Core/Combat crit bonus only | Unit.cpp/.h, SpellCritDamageBonusOrderTest, scenario | See owner-decision table | A-design | MISSING |
| 63869e1163 | 12-02 | Cultist N'Zoth tentacles | AscensionLevelDamageSummons.h | Adds 500464 | D | skip |
| 667949c376 | 12-02 | Starcaller conformance pass | SpellAuraEffects.cpp, StatSystem.cpp | See A #9 | A + D | MISSING |
| c4c5b38bce | 12-02 | Venomancer conformance pass | CoAGameplayTest.cpp, tools/test_source | Small | B (minor) | missing |
| 36ad7126a8 | 12-03 | KoX conformance pass | Unit.cpp, Spell.cpp | CLASS_FLESHWARDEN, Burning Rage | D | skip |
| ce8aa6a50e | 12-03 | quests-world batch 38 | 3 SQL, Player.cpp/.h, AscensionQuestLog.cpp, 4 scenarios | Quests, RAF XP preview | A | **present** (2f6be1ce8f) |

## 4. Skipped commits with no GENERAL file (42, class or conformance only; correct to skip)

35e4f45afc, 3863f4ed52, e49230ef5a, 3dd4117755, 50ce0214ec, 45f5aa6543, 64cb88b12d, 74f219c2a8, c4e37647fe, d4ed1b9f8d, 055883432f, 0648b8862b, 90b9cc76e6, 580ab5e4df, a941765120, bd70face90, 2d8dded211, 02b4e6146d, cad4fad00c, d65192a8e0, fd4095d4aa, 95ef3c9381, a87e54476b, 3b7091ec58, 50eb844d2e, bcfc75d236 (Necromancer BG catch-up; only relevant if the 1234edf6ea series is taken), 3a22ae0eaf, c090eb19f7, 3b4f4c8629, 101573c2c7, 356b60a15b, 9aaf2608f2, cbe4f38978, e6504c2516, e6590eea9e, 468fd051a0, 8595f75e25, 439eab3dc6, 538faa963f (no file changes), 168e64e0ba, 22d7481417, 45ee28c217.

## Notes for porting

- 6005e9cf2b: bb has `HasActivePowerType` where CoA has `CanLosePowerToSpell` (from skipped 86d9ec0f27); port only the `!m_spellInfo->HasEffect(SPELL_EFFECT_SCHOOL_DAMAGE)` guard.
- 7b9a6abe07: every helper it uses is already on bb (`GetSpellTwinSource`, `GetSpellTwinFor`, `GetAuraEffectOfRankedSpellOrTwin`, `HasAuraOrTwin`, `HasSpellOrTwin`, `GetSpellAndRelatives`, all in src/server/game). Only `Player::HasTalentOrTwin` is new, so it should cherry-pick cleanly.
- 948e20374e must precede 5437535083 and then d6bd8e1104.
- The BG series order: 1234edf6ea, then 1b138d528e, d35d1bdd4e (Templar config, could be dropped), 0af6e6af86, then bcfc75d236 (Necromancer).
- The earlier sync notes mis-filed #12258 (516b38ea73) as retaliation work. It is the sanctuary FFA fix.

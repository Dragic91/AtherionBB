# P10 gameplay scenario scope: the Bronzebeard-applicable set (P10.X1)

## Current state (2026-11-23)

Every scenario is classified (no open-triage or unclassified group left): `bronzebeard_scope.py --summary` on core
`bronzebeard/main` `686df38c4` gives **1,099 included**, excluded class-gate 3,468, level-cap 94, na-bb 113,
config-prerequisite 22, coa-xp-rates 13, creature-scaling-expectation 6, superseded-by-bb-variant 6,
not-bronzebeard-realm 4. Full gameplay run on the set: release gate51 (core `b1649d094`, 2026-11-23) **PASSED**,
1,098/1,099 first pass, the one failure (bazaar-tokens-open-world-max-level, a test that could pick a patrolling mob out
of reach) passed alone and is fixed test-side in `686df38c4`. Each release gate (`server/scripts/95-gate.sh`) runs this set.

## Result (batch 8, 2026-11-12)

Core branch `bb/fix8-triage` (bronzebeard/main `750669df9` + `bb/fix7-content`, then bronzebeard/main `f4d16f911` merged). Evidence
`docs/evidence/P10-batch8-triage.txt`, `docs/evidence/P10-batch8-skinpeeler.txt`, `docs/evidence/P10-batch8-verify-run.txt`.
- **open-triage closed (66 -> 0):** 4 real Bronzebeard bugs fixed in code/SQL (a), 43 test-only problems fixed (b),
  11 pass on the batch-8 base without a change; all 58 are back in scope. 8 moved to exclusion groups (c):
  `superseded-by-bb-variant` 1, `na-bb` 4, `config-prerequisite` 3. The group `open-triage` is removed.
- **Skinpeeler/Apex (109):** mod-skinpeelerquest is a CoA addition first committed 2026-10-28, after the shutdown, and
  none of its ids or names appear in the live Bronzebeard caches or refs: proposed **N/A-BB** (group `na-bb`, owner to
  confirm). The group `unclassified-system` is removed.
- Real bugs fixed: the duplicate SMSG_COA_CONFIG at login (Manastorm bridge resent the config while Manastorm is off),
  the Goldshire quest POIs overwritten by the later-sorting POI restore, and (batch 7) the duplicate
  SMSG_GAME_EVENT_INFO at login. Harness: fill_bags no longer uses items AscensionCompat auto-equips into empty slots.
- Batch 5 history: 755 included then, all passed (`docs/evidence/P10-X1-fix-bb-set.txt`).

Generated 2026-11-12 from the core files `apps/coa-gameplay-test/bronzebeard-scope.json` (rules, groups and
per-scenario exclusions) and `apps/coa-gameplay-test/bronzebeard_scope.py` (the selector), branch `bb/fix8-triage`.
Do not edit the lists below by hand: change the JSON and regenerate (`--excluded` prints id, group, decision, reason).

## Verification/Fix (batch 10, 2026-11-12)

Core branch `bb/fix10-polish` (base bronzebeard/main `c308b7c71`), commits 555dd31dc, 75602f8b2, 58e2e7786, 272155297,
6c63de2f3. Evidence `docs/evidence/P10-batch10-verify-run.txt`, `-harness.txt`, `-branding.txt`, `-tiraxis.txt`,
`-callboard-rewards.txt`.
- Scope 842 -> **847**: new `bb-Z01-no-conquest-of-azeroth-world-texts`, `bb-G01-tiraxis-lists-bronzebeard-cache`,
  `bb-c01-callboard-dailies-cache-rewards`, `bb-c01-callboard-dungeon-diving-cache-rewards`; `callboard-dailies-bazaar-tokens`,
  `hero-call-board-dungeon-diving-caches` and `tiraxis-stones-no-outland-cenarion-refuge-9547` (was `na-bb`) moved to
  `superseded-by-bb-variant`. The lists below were regenerated from the JSON.
- **Harness scope:** `apps/coa-tests/bronzebeard-harness-scope.json` (groups coa-class 5, na-bb 1, fixture-mismatch 1,
  host-unavailable 58) is read by `tools/verify_all.py` for every harness stage without `--harness`; listed scripts are
  reported as `excluded` with group and reason; `--harness NAME` or `--harness-all` runs them.
- Final run `--stages source,unit,harness,gameplay --scenario $(bronzebeard_scope.py)` -> `run/verify-fix10/final-090544`:
  source PASSED (25), unit PASSED, **harness PASSED (163 passed, 0 failed, 0 unavailable, 65 excluded)**, gameplay 841
  passed, 6 failed; the 6 passed alone (`rerun6-112025`, VERIFY ALL: PASSED). Five are the batch-sensitive cases of batch 8;
  `lfg-random-classic-normal-spoils-level-scaled` is new to that list (see the evidence).

## Verification/Fix (batch 8, 2026-11-12)

Final run on `bb/fix8-triage` `63a9c38ff` (scope then 843; one case moved afterwards, see below), build-fix8, live module values:
`python3 -B tools/verify_all.py --stages source,unit,harness,gameplay --gameplay-jobs 1 --gameplay-db-workers 4 --scenario $(bronzebeard_scope.py)`
-> `run/verify-fix8/final2-063426`: source PASSED (25), unit PASSED, **harness FAILED (130 passed, 32 failed, 65 unavailable)**,
gameplay 835 passed, 8 failed -> **VERIFY ALL: FAILED**.
- Gameplay: the 8 failures all use shared phase-1 world spawns, LFG teleports or a 50 % High-Risk roll. Focused rerun
  `rerun8-081041`: 7 passed; `challenge-no-high-risk-loot` failed again (loot_gold 0) and moved to `config-prerequisite`
  (needs 100 % loss chances, Bronzebeard 50; commit `ccedd082d`). Final scope **842 included: 835 passed in the full run +
  7 passed alone** (batch-sensitive under 15 lanes: bazaar-tokens-scaled-while-leveling, eating-rest-buff,
  lfg-leave-dead-resurrects, lfg-shared-final-boss-arugals-rise, mythic-life-steal-6342, quest-6533-realm-first-pair,
  trials-611-614-kill-targets-spawned).
- Harness: the same 32 suites fail identically on the concurrent bronzebeard/main gate (`f4d16f911`, build-verify): stub
  headers out of date for standalone harness compiles, python module `lupa` missing for 7 client tests, and a few CoA
  level-80 expectations. Not caused by batch 8; open (see `docs/evidence/P10-batch8-verify-run.txt`).
- Coordinator cases `dungeon-final-boss-normal-spoils` and `quest-932-lord-melenas-pool-8874`: test fixes, 6 of 6 runs
  each passed (`two-061332`).

## How to run the Bronzebeard set

```bash
cd <core checkout>
python3 -B tools/verify_all.py --settings conf/verify-all.json --stages gameplay \
  --gameplay-jobs 1 --gameplay-db-workers 4 \
  --scenario $(python3 -B apps/coa-gameplay-test/bronzebeard_scope.py)
python3 -B apps/coa-gameplay-test/bronzebeard_scope.py --summary    # counts per exclusion group
python3 -B apps/coa-gameplay-test/bronzebeard_scope.py --excluded   # every excluded id with its reason
```

The run needs the Bronzebeard configuration (`CoA.ClassModel = "wcr"`, `MaxPlayerLevel = 60`, the live module
configs): the scope assumes it. New catalog scenarios are included automatically unless a rule or an explicit
entry excludes them.

## Counts

Catalog: **4572** scenarios. Included (Bronzebeard set): **847**. Excluded: **3725**.

| Group | Decision | Excluded | Reason |
|---|---|---|---|
| `class-gate` | D-009, D-015, A02 | 3468 | A fixture uses a class Bronzebeard cannot create: Death Knight (6), Hero (10) or a CoA class (12-32). The wcr creation gate refuses them, so the case cannot set up. |
| `level-cap` | D-022, D-024 | 95 | A fixture is above level 60 (an omitted level means 80). Bronzebeard runs MaxPlayerLevel = 60, so the fixture level is invalid. |
| `coa-xp-rates` | A09 owner default (amends D-021) | 13 | Pins the CoA PR #4128 XP rates (Rate.XP.Global 0.9295, Kill 1.0909, Elite 1.44, DungeonElite 2.175), the Vanilla 1.12 XP table (23200 XP at level 20) or player-chosen .xp rates. Bronzebeard runs the stock 3.3.5 table with every XP rate 1 (elite 2) and no player rate choice; proven by bb-A09-xp-rates-x1. |
| `config-prerequisite` | verification.md documented prerequisite; Bronzebeard config D-024 | 22 | The contract requires module settings the Bronzebeard configuration does not use (test-only drop rates, 100 % loss chances, an hourly token cap, a feature Bronzebeard turns off). Verify it in a focused run with a configuration that has the documented values. |
| `not-bronzebeard-realm` | D-009, D-020, A02 | 4 | Asserts the behaviour of another realm type (a Conquest of Azeroth class realm, a non-Reborn realm, the Season 10 Wildcard realm). On the wcr realm the opposite is correct. |
| `superseded-by-bb-variant` | P10.X1 | 5 | Superseded by a bb-* scenario that tests the same mechanic on the wcr configuration. |
| `creature-scaling-expectation` | C03 owner default, B06 (CoA.CreatureScaling.Enable = 1) | 6 | Expects an unscaled creature value while the realm runs CoA creature scaling; the observed values are exactly the scaled ones (World health 1.17 + 0.013 x level, Dungeon health 2.5, Dungeon damage 1.5). |
| `na-bb` | P10 batch 8 proposal (N/A-BB), owner to confirm | 112 | Tests content or data that live Bronzebeard did not have: a Conquest of Azeroth addition or CoA-only data, with no trace in the live Bronzebeard client caches, refs/bronzebeard-live or the archived news. Each row names the evidence. |

Rules are evaluated in order: a scenario is counted in the first rule that matches (a class-gate case with a
level-80 fixture is listed under `class-gate` only). Explicit entries apply only to scenarios no rule excluded.

## Rule `class-gate` (3468)

A fixture uses a class Bronzebeard cannot create: Death Knight (6), Hero (10) or a CoA class (12-32). The wcr creation gate refuses them, so the case cannot set up. Decision: D-009, D-015, A02.

```
account-reputation-best-absolute-standing account-reputation-rank-capped-quests account-reputation-shared-at-login
adventurer-containers adventurer-satchel-armor-stats aetherial-reliquary-restore-4755 alchemy-mixology-skill-50-9037
amani-catacombs-ghost-ghostlands-spirit-healer-7648 ancestral-strike-energy apex-stormfang-class-06
apex-stormfang-class-10 apex-stormfang-class-12 apex-stormfang-class-13 apex-stormfang-class-14
apex-stormfang-class-15 apex-stormfang-class-16 apex-stormfang-class-17 apex-stormfang-class-18
apex-stormfang-class-19 apex-stormfang-class-20 apex-stormfang-class-21 apex-stormfang-class-22
apex-stormfang-class-23 apex-stormfang-class-24 apex-stormfang-class-25 apex-stormfang-class-26
apex-stormfang-class-27 apex-stormfang-class-28 apex-stormfang-class-29 apex-stormfang-class-30
apex-stormfang-class-31 apex-stormfang-class-32 apex-vaelthara-class-06 apex-vaelthara-class-10
apex-vaelthara-class-12 apex-vaelthara-class-13 apex-vaelthara-class-14 apex-vaelthara-class-15
apex-vaelthara-class-16 apex-vaelthara-class-17 apex-vaelthara-class-18 apex-vaelthara-class-19
apex-vaelthara-class-20 apex-vaelthara-class-21 apex-vaelthara-class-22 apex-vaelthara-class-23
apex-vaelthara-class-24 apex-vaelthara-class-25 apex-vaelthara-class-26 apex-vaelthara-class-27
apex-vaelthara-class-28 apex-vaelthara-class-29 apex-vaelthara-class-30 apex-vaelthara-class-31
apex-vaelthara-class-32 appearance-set-hexflame-rites-4206 arugal-curse-still-takes-healer ascension-replenishment
ascension-reward-data aura-of-experience-profession-xp-8605
avatar-of-hakkar-cause-insanity-heroic-spares-tank-healer-duo avatar-of-hakkar-cause-insanity-spares-tank-healer-duo
avatar-of-hakkar-cause-insanity-targets-damage-dealer average-item-level-ranged-slot-7776
bag-of-bags-four-jaina-pockets-9861 bank-voucher barbarian-5574-spirit-of-war-exclusivity
barbarian-ancestors-call-summons-honored-ancestor barbarian-ancestral-combat-normal-learn-and-login-6249
barbarian-ancestral-evolution-raid-reflect-3617 barbarian-ancestral-keg-gameobject
barbarian-ancestral-keg-use-grants-aura barbarian-ancestry-grants-ancestral-roar-8857 barbarian-audit-1013-savage
barbarian-audit-1032-smasher barbarian-audit-1051-1069-3730-3904-raid-auras barbarian-audit-1087-bloody-onslaught
barbarian-audit-1104-breaking-morale barbarian-audit-1124-1292-2022-stat-passives barbarian-audit-1144-skull-smash
barbarian-audit-1161-power-swings barbarian-audit-1181-rage-whirling barbarian-audit-1200-1365-shouts
barbarian-audit-1217-plugging-the-hole barbarian-audit-1236-axe-twirling barbarian-audit-1257-crusher
barbarian-audit-1308-one-with-the-ancestors barbarian-audit-1347-no-survivors barbarian-audit-1846-headhunting
barbarian-audit-2008-3305-resource-passives barbarian-audit-2025-first-blood barbarian-audit-2048-bellowing-voice
barbarian-audit-2049-battering-ram barbarian-audit-2227-liquid-courage barbarian-audit-2542-ancestral-spirit
barbarian-audit-2547-ice-cold-bubbles barbarian-audit-2548-ancestors-fury barbarian-audit-2549-unrelenting
barbarian-audit-2550-rapid-recovery barbarian-audit-2564-reckless-movements barbarian-audit-2566-ogres-endurance
barbarian-audit-2567-unified-rage barbarian-audit-2575-payback barbarian-audit-3084-brutal-spirit
barbarian-audit-3113-forward-advance barbarian-audit-3437-symbol-of-the-warspear barbarian-audit-3573-cheers
barbarian-audit-3697-time-to-kill barbarian-audit-650-incredibly-strong barbarian-audit-672-bloodbound
barbarian-audit-693-bloody-fighter barbarian-audit-715-strong-arm barbarian-audit-739-vital-spirit
barbarian-audit-784-unstoppable-rage barbarian-audit-805-fury-of-the-north barbarian-audit-826-mounting-fury
barbarian-audit-850-pure-power barbarian-audit-936-3155-mechanic-resistance barbarian-audit-957-hunting-for-sport
barbarian-audit-963-gruesome barbarian-audit-997-sen-jin-s-guidance barbarian-axe-twirling-cancel-4344
barbarian-barbaric-whirl-off-hand barbarian-berserker-axe-gcd-4327 barbarian-berserker-axe-level-26-3932
barbarian-bloodthirsty-outrage-extension-7605 barbarian-breath-of-the-north-cone-11592
barbarian-carnage-born-in-blood-9402 barbarian-clanlords-totem-frost-damage barbarian-crush-cone-10298
barbarian-crush-wide-cone-11743 barbarian-dauntless-whirling-advance barbarian-energy-percent-cost-7604
barbarian-entire-class-point-budget-4070 barbarian-grisly-meal barbarian-headhunters-spear-energy-4405
barbarian-honored-ancestor-dwarf-5527 barbarian-impaling-spear-missile-4368 barbarian-keg-smash-tankard-tooltip-9919
barbarian-killing-spree-ready-to-kill barbarian-maximum-carnage-7603 barbarian-onehand-positive-casts-5625
barbarian-onslaught-combat barbarian-onslaught barbarian-outrage-buff-5998 barbarian-rapid-recovery-duration-6726
barbarian-senjins-guidance-javelin-toss-6978 barbarian-shout-all-ranks-exclusive-5626
barbarian-smash-lock-level-scaling-6730 barbarian-spirit-self-exclusivity barbarian-spirit-self-marker-positive-7559
barbarian-tankard-ale-full barbarian-tankard-breath-empty barbarian-thanes-grip-leaves-with-ancestry-9946
barbarian-throw-weapon-client-cast-time-5836 barbarian-throw-weapon-no-cooldown-9390
barbarian-weapon-requirement-ranks barbarian-whirling-advance-charge-tooltip-4918
barbarian-whirling-advance-movement-direction-7668 barbarian-whirling-advance-path-7333
barbarian-whirling-advance-root-check barbaric-rage-cooldown barrens-herb-spot-ground-9927 battle-horn-threat
blackrock-caverns-element-warden-corpses-unattackable-11373 blackrock-mountain-pyron-ghost-blackrock-graveyard-10398
blacksmithing-tier-labels-5523 blood-elf-venomancer-thirst-unending-4065 bloodforged-contract-title-6203
bloodmage-acquired-taste bloodmage-adrenaline-boost-instant-cast bloodmage-adrenaline-consumption-6484
bloodmage-adrenaline bloodmage-alacrity bloodmage-aneurysm-interrupt-heal bloodmage-animated-blood-defensive-3998
bloodmage-animated-blood-melee-scaling-7428 bloodmage-aortic-aegis-party-blood-veil
bloodmage-apotheosis-damage-to-healing-7430 bloodmage-appetite-for-blood-creature-types bloodmage-arterial-bind
bloodmage-atheranns-anguish-504 bloodmage-atheranns-wickedness bloodmage-barely-human bloodmage-bite-wound-native-4251
bloodmage-blood-banquet-damage bloodmage-blood-bond-ally-damage bloodmage-blood-bond-out-of-combat-speed
bloodmage-blood-clot bloodmage-blood-constructor-animated-blood bloodmage-blood-covenant-rune-3996
bloodmage-blood-covenant-summons-party-11165 bloodmage-blood-craving-missing-rage bloodmage-blood-curse-4106
bloodmage-blood-curse-worgen-model bloodmage-blood-cursed-armor bloodmage-blood-cursed-weapons bloodmage-blood-howl
bloodmage-blood-moon bloodmage-blood-pact-defend-during-cast bloodmage-blood-pact bloodmage-blood-parasites
bloodmage-blood-plague-diseased-crit bloodmage-blood-princes-command-bloodbolt-only-11444
bloodmage-blood-princes-command-guaranteed-crit bloodmage-blood-redistribution
bloodmage-blood-rituals-bloodmoon-blast-heal bloodmage-blood-runs-cold-blood-pact bloodmage-blood-scent-execute-506
bloodmage-blood-shards-inhumane bloodmage-blood-shards-rules bloodmage-blood-shards
bloodmage-blood-shield-combat-regeneration bloodmage-blood-trails-proc bloodmage-blood-veil-4679 bloodmage-bloodbender
bloodmage-bloodbound-etchings bloodmage-bloodcraft bloodmage-bloodleaper bloodmage-bloodsores-periodic-proc
bloodmage-bloodsurge-bloodchaser bloodmage-bloodthorns-damage-4151 bloodmage-bloodwell-eruption-radius-crit
bloodmage-bloody-dagger-amalgam-9370 bloodmage-bloody-sacrifice bloodmage-cardiac-arrest-3658
bloodmage-clotting-bleeding-bonus bloodmage-coagulation-single-bleed bloodmage-coated-in-blood
bloodmage-coated-in-darkness bloodmage-coefficients bloodmage-consolidation bloodmage-corrupted-blood
bloodmage-council-assembled bloodmage-crimson-curse bloodmage-crimson-etchings
bloodmage-crimson-expedition-bloodbolt-crit bloodmage-crimson-feast-cursed-form bloodmage-crimson-scion-consumes-mend
bloodmage-crimson-scion-instant-mend bloodmage-crimson-terror-transgression
bloodmage-crimson-tide-empowered-forms-level60-5894 bloodmage-cruel-intent-lunge
bloodmage-cunning-of-atherann-stat-damage bloodmage-cup-runneth-over-3680 bloodmage-cursed-blood-bloodbolt-debuff
bloodmage-cursed-blood bloodmage-cursed-form-armor bloodmage-cursed-ground-cast-time-and-bleed
bloodmage-cursed-ground-four-targets bloodmage-cursed-strikes bloodmage-dark-blood bloodmage-dark-curse
bloodmage-dark-essence-blood-rituals bloodmage-dark-frenzy-gcd bloodmage-dark-hunt bloodmage-dark-intent-lunge-heal
bloodmage-dark-mark-hit-chance bloodmage-dark-mending-cast-time bloodmage-dark-pact bloodmage-dark-presence-self-haste
bloodmage-dark-sigil-crit-leech bloodmage-darkcasting-3042 bloodmage-darkfallens-embrace-haste-range
bloodmage-dissipation bloodmage-dominion-of-blood-vampiric-fang bloodmage-easy-prey bloodmage-endure-the-curse
bloodmage-enraging-howls bloodmage-enraging-wounds-leech bloodmage-enthraller-crit-chance
bloodmage-essence-harvester-fang-reset bloodmage-eternal-coefficients-7176 bloodmage-eternal-curse-death
bloodmage-eternal-curse-item-armor-9509 bloodmage-eternal-curse-tank-stance bloodmage-eternal-curse-teaches
bloodmage-eternal-hunt bloodmage-eternal-presence bloodmage-eternal-resolve bloodmage-eternal-spec-rotclaw-paid
bloodmage-everhungry bloodmage-eyes-in-the-night-ally-bats-3247
bloodmage-eyes-in-the-night-threat-redirect-high-health-3247
bloodmage-eyes-in-the-night-threat-redirect-low-health-3247 bloodmage-fang-over-fang-proc-chance
bloodmage-fang-over-fang-reave-reset bloodmage-fearmonger-tick-and-cost bloodmage-female-running-wild
bloodmage-female-worgen-form bloodmage-female-worgen-helm-hidden bloodmage-feral-strength
bloodmage-festering-maw-lunge bloodmage-final-embrace-cursed-form bloodmage-flesh-foundry-cooldown
bloodmage-fleshbending bloodmage-forbidden-power-penetration bloodmage-gore-barrage-cost
bloodmage-gore-tome-crit-window bloodmage-gorge-pooled-vitality bloodmage-grim-omen-howl bloodmage-gruesome-rituals
bloodmage-heart-rupturer bloodmage-heartbreak-tooltip-scaling bloodmage-heightened-reflexes
bloodmage-hemal-excision-reactivation bloodmage-hematoma-bloodbolt-heal bloodmage-hemoglobe-coefficient
bloodmage-howl-prestige-5658 bloodmage-hunter-and-hunted-507 bloodmage-infected-blood-snare
bloodmage-infection-bleeding-target bloodmage-infuse-509 bloodmage-invigorated-flesh bloodmage-iron-claws
bloodmage-keleseth-calamity-coefficient-4175 bloodmage-leeching-tome bloodmage-life-scent
bloodmage-lifedrinker-vampiric-fang-damage bloodmage-lingering-essence-cooldown bloodmage-low-health-damage-contracts
bloodmage-lunge-facing-3959 bloodmage-lunge-rage bloodmage-malediction-charges bloodmage-monstrous-howl-darkwing
bloodmage-mortal-exclusion-patch-reentry bloodmage-mortal-exclusion-patch-relog bloodmage-mortal-exclusion-patch
bloodmage-mortal-wounds-bleed bloodmage-mount-drops-accursed-form-11364 bloodmage-mucking-around
bloodmage-night-feast-rage-scaling bloodmage-night-stalker-day-1275 bloodmage-night-stalker-night-1275
bloodmage-nightmare-periodic-trigger bloodmage-no-mercy-thick-pelt-charges bloodmage-one-mans-curse-accursed-form
bloodmage-organ-orbs bloodmage-packleader-howl-summons bloodmage-petrified-legions-darkwing
bloodmage-pooled-vitality-empowered-glow-8454 bloodmage-pooled-vitality-grant bloodmage-predator
bloodmage-puncturing-fangs bloodmage-purify-blood-shadow-damage bloodmage-rabid-howl-cooldowns
bloodmage-rage-spell-power bloodmage-raging-hunger bloodmage-red-thirst bloodmage-rejuvenating-shadows
bloodmage-relentless-aortic-assault bloodmage-repicked-talent-keeps-ranks-8991 bloodmage-running-wild-4468
bloodmage-running-wild-journeyman-4468 bloodmage-sacrificial-rite-cursed-blood bloodmage-sanguinary-offering-exclusive
bloodmage-sanguine-essence-blast-echo-6653 bloodmage-sanguine-essence-keeps-weapons-7008
bloodmage-sanguine-essence-low-level-blast-6376 bloodmage-sanguine-essence-mend-replication
bloodmage-sanguine-essence-mortal-5813 bloodmage-sanguine-essence-spellbook-duplicate-6721
bloodmage-sanguine-essence-wand-9437 bloodmage-sanguine-mend-cursed-form bloodmage-sanguine-scion-bloodbolt-crit
bloodmage-saturating-sutures-consumed-by-mend-11227 bloodmage-saturating-sutures-cost
bloodmage-screech-of-the-darkwing bloodmage-shadow-bat-cap-10614 bloodmage-shadow-bat-level-damage-9158
bloodmage-shadow-bat-no-random-aggro-10213 bloodmage-shadow-bat-single-bite-and-heal-10614 bloodmage-shadow-howl
bloodmage-shadow-pact bloodmage-shadow-strength-cooldowns bloodmage-shadows-in-the-night-damage-taken
bloodmage-slaughterhouse-offering-cancel-8098 bloodmage-sovereignty-crimson-tide
bloodmage-spec-swap-keeps-purchased-ranks-8991 bloodmage-specialization-resource-switch bloodmage-spice-of-life
bloodmage-swarm-of-flies bloodmage-taldarams-torment-rage bloodmage-taldarams-torment-rank1-rage-8680
bloodmage-thick-pelt-damage-taken bloodmage-thirst-for-blood-tiers bloodmage-thirst-gates bloodmage-thirst-generation
bloodmage-thirst-insatiable bloodmage-thirst-stack-rage bloodmage-torture-transgression-duration
bloodmage-transfusion-swap bloodmage-transgression-mortal-5571 bloodmage-transgression-vampiric-feast-6651
bloodmage-twisted-magic bloodmage-ultra-instinct-crit-stacks bloodmage-uncanny-movement bloodmage-uncanny-speed
bloodmage-universal-donor bloodmage-valanar-thirst-cast-speed-5923 bloodmage-vampyr-bite-resurrect-3994
bloodmage-vampyr-lord-summon-damage bloodmage-veinburst-shard-missiles-10897
bloodmage-veins-of-vengeance-curse-resistance bloodmage-visceral-magic bloodmage-vitality-eternal-curse-stamina
bloodmage-vitality-for-later-spirit-heal bloodmage-waves-of-blood bloodmage-wicked-howl
books-announcements-first-ranks books-announcements-rank-above books-live-repro books-rank-refresh
boss-stun-immunity-7287 brill-beginner-book-and-simmer brill-coa-class-trainers-6552
brother-neals-bell-tower-turn-in-7798 callboard-cache-open-releases-loot-11208 callboard-cache-spec-loot
caught-tracker-searing-gorge-11259 celedorns-bread-four-distinct-npcs-10294 challenges-inn-sane-mana-regeneration-6084
challenges-inn-sane-rest-buff-mana-outdoors-11278 challenges-plains-stalker-minion-kill-credit-10341
challenges-slow-and-steady-half-experience-10588 change-potions-service-flags character-advancement-atomic-upload
character-advancement-masters-tome-4827 character-advancement-native-inspect character-advancement-native-requests
character-advancement-native-signature-switch character-advancement-specialization-slot-class-change
character-advancement-specialization-slot-large-build character-advancement-specialization-slot-refusals
character-advancement-specialization-slots character-advancement-specialization-tomes
character-advancement-venomancer-level12-budget charge-ally-no-auto-attack-11396 chosen-one-mimic-ward
chronomancer-9526-shatter-echo-rank2-consumes-fragments chronomancer-a-ripple-in-time-cooldown
chronomancer-accelerate-decelerate-are-buffs-11558 chronomancer-aeon-rend-restrike-second-cohort
chronomancer-aeon-rend-restrike chronomancer-aeon-stance-exclusivity chronomancer-aether-compression-continuum
chronomancer-anomaly-spikes-periodic-proc chronomancer-anomaly-spikes-rank-two-6249
chronomancer-anomaly-spikes-shard-stacks-6249 chronomancer-archaeology-discovery-bonus
chronomancer-artificer-authored-cast-time-6242 chronomancer-artificer-native-echo-generation-4558
chronomancer-artificer-replacement-rank-spellbook-6245 chronomancer-artificers-empowerment-spirit
chronomancer-artificers-wand-replacement chronomancer-bieko-effect-cooldowns chronomancer-black-hole-slowed-damage
chronomancer-borrowed-time-heal chronomancer-bronze-echoes-cast-time chronomancer-bronze-timeways-endless-sands
chronomancer-buy-time-unmake-removal chronomancer-carbon-dating-sands-of-time-healing
chronomancer-caverns-of-time-echo-fragment chronomancer-chaos-fusion-melt-reality-cooldown
chronomancer-chaos-omen-gravity-bomb chronomancer-chaotic-time-cooldown chronomancer-charm-of-power-gravity-bomb
chronomancer-cheating-time-flux-extension chronomancer-chromatic-shard-level-sixty-6249
chronomancer-chronological-instant-discordance chronomancer-clocked-in-buff chronomancer-clocked-in-consumption
chronomancer-concentrated-fate-echo-fragments chronomancer-conduction-burst-continuum
chronomancer-constant-recovery-recovering chronomancer-continuum-exclusivity chronomancer-continuum-restoration-dispel
chronomancer-converge-the-infinite chronomancer-crown-of-power chronomancer-crystal-cannon-from-discordance
chronomancer-deconstruction chronomancer-destabilize-time-cast-slow chronomancer-discovery-stacks
chronomancer-distorted-time chronomancer-echo-fragment-continuum-distortion-consumption
chronomancer-echo-fragments-artificers-wand chronomancer-echo-fragments-wand-of-time chronomancer-elder-wand-proc
chronomancer-end-of-time chronomancer-endless-sands-reverse-wound-consumption
chronomancer-entropy-overload-snare-resist chronomancer-entropy-reversal-disease-duration
chronomancer-erasion-anomaly-spikes chronomancer-erode-armaments chronomancer-eternal-durations
chronomancer-eternity-clasp-damage chronomancer-excruciating-discord chronomancer-expediting-time-stasis
chronomancer-fate-twister-cooldown chronomancer-fix-7431-decomposition-consumes-fragments
chronomancer-fix-7467-incarnation-resets-shard chronomancer-gift-of-the-infinite-dragonflight-spirit
chronomancer-gift-of-the-timeways-haste chronomancer-gravity-bomb-coefficient
chronomancer-hands-of-time-accelerate-decelerate chronomancer-hourglass-of-eternity-haste
chronomancer-hyperwand-shatter-echo chronomancer-ideal-time-charge chronomancer-ideal-time-consumption
chronomancer-impeccable-timing-periodic-crit chronomancer-improved-reverse-wound-cast-time
chronomancer-incarnation-of-chaos-damage chronomancer-infinite-clone-7628 chronomancer-infinite-guard
chronomancer-infinite-horizon-description-wording-11691 chronomancer-infinite-horizon-raid-and-unmake-scaling
chronomancer-infinite-keeper-timerend-vortex chronomancer-infinite-power-cooldown-reduction
chronomancer-infinite-power-damage-over-time-10806 chronomancer-infinite-power-owned-rank-cooldowns
chronomancer-infinite-power-timerend-rank-10702 chronomancer-infinite-sands-cooldown
chronomancer-infinite-shield-heals-on-damage-11043 chronomancer-infinity-crash
chronomancer-infinity-infinite-shield-cooldown chronomancer-infinity-stone-crit-chance
chronomancer-intuition-crit-damage chronomancer-life-cycles-babify chronomancer-luck-mana-regen-interrupt
chronomancer-magic-erosion-debuff chronomancer-magic-sensitivity-crit-debuff chronomancer-maker-of-realities
chronomancer-mark-of-order-stack-growth chronomancer-mark-of-order chronomancer-mass-babify chronomancer-mind-melt
chronomancer-mind-over-matter-wisdom chronomancer-nozdormus-gaze-mana-per-tick chronomancer-nozdormus-gaze-mana
chronomancer-null-orbs-critical-periodic chronomancer-oblivion-epoch-overhealing
chronomancer-overcorrection-native-3152 chronomancer-paradox-instant-unmake chronomancer-paradox-unmake-consumption
chronomancer-perfect-timing-haste-520164 chronomancer-perfect-timing-haste-520874
chronomancer-procrastination-timeguard-cooldown chronomancer-pulse-driver-shatter-echo-damage
chronomancer-pure-chaos-time-loop chronomancer-rapid-acceleration chronomancer-resonance-crystal-cannon-proc-10371
chronomancer-resonance-hasten-cooldown chronomancer-reverse-engineering-haste
chronomancer-rewind-kept-after-talent-11657 chronomancer-rippling-power-spirit
chronomancer-roll-back-cost-stacks-11531 chronomancer-roll-back-time-skip chronomancer-shield-of-the-ages
chronomancer-shifting-chaos-replication chronomancer-singularity-core-artificers-wand-proc
chronomancer-singularity-core-trigger-range-7563 chronomancer-slipstream-banish
chronomancer-splitting-time-crystal-cannon chronomancer-sporadic-incantations-flux-emitter
chronomancer-tamed-incantations-echo-fragment-duration chronomancer-teleport-caverns-of-time-9755
chronomancer-temporal-anomaly-bank-3627 chronomancer-temporal-convergence-proc chronomancer-temporal-dissonance-slow
chronomancer-temporal-focus-immunity chronomancer-temporal-resilience-strike-6968 chronomancer-the-vast-infinite-share
chronomancer-threads-of-eternity-mark chronomancer-time-beacon-durations
chronomancer-time-is-a-circle-continuum-extension chronomancer-time-is-a-circle-singularity-core-extension-11228
chronomancer-time-means-nothing-erosion chronomancer-time-out-cancel-expediting chronomancer-time-out-cancel-ranks
chronomancer-time-out-natural-expiry chronomancer-time-wizard-crit-chance chronomancer-timeguard-absorb
chronomancer-timekeeper-timeguard-charges chronomancer-timeless-endless-sands-cost chronomancer-timelost-power
chronomancer-timemage-magic-debuff-duration chronomancer-timerend-transform-and-dot chronomancer-timewalking-cooldown
chronomancer-titans-gaze-damage-reduction chronomancer-tripping-the-rift-backtrack
chronomancer-unearthed-pools-cast-and-cost chronomancer-unearthed-power chronomancer-unmaker-of-realities
chronomancer-wand-expert-rap-hit chronomancer-wand-master-damage chronomancer-wand-mastery-proc
chronomancer-wand-of-time-crits-undead-demons-10851 chronomancer-warping-reality-waves-of-time
chronomancer-warpstriker-cost-and-dispel-resist chronomancer-waves-of-time-immediate-knockback
chronomancer-wonders-of-time class-advancement-paid-prerequisites-4924 class-buff-categories-exclusive
class-change-potion-necromancer-to-guardian class-reported-free-starter-nodes-4108
class-smash-melt-lockpicking-6689-6734 class-talent-switch-purchases-batch-4 client-sql-patches-opt-in
coa-blood-elf-draenei-start-zones coa-item-stream-scaled-ownership coa-item-stream-scaled-store
coa-knight-of-xoroth-path-of-defense coa-level-achievement-conditions
coa-owned-creature-damage-metric-honored-ancestor coa-prestige-activation coa-prestige-hearthstone-bindpoint-6147
coa-prestige-leaves-lfg-queue-6445 coa-prestige-level-mail-not-resent coa-prestige-ninth-title-6546
coa-prestige-open-world-daily-dungeon-5584 coa-prestige-open-world-daily-quests-5584
coa-prestige-profession-skill-kept coa-prestige-pve-mode-6014-7107 coa-prestige-racial-start-teleport-6072-6264
coa-prestige-refusals-and-shops coa-prestige-replays-dungeon-and-scaled-quests-5585-6152
coa-prestige-riding-tomes-10262 coa-prestige-skinning-experience-5735 coa-realm-first-race-class-titles-9530-9531
coa-realm-first-titles-all-races coa-summon-aoe-avoidance coa-summon-live-aoe-avoidance coa-talent-learning-cue-4334
coa-tank-ability-threat coa-tier-token-other-spec-sets-7608 coa-tier3-token-vendor-5924-6305
coa-wisdomball-quest-reward-buff-party-radius cold-elements-both-generators-6583 coldhewn-quest-trees-restored-11053
convenience-flight-masters-whistle-goldshire-6636 corrupted-grinning-reaver-sound-4766
cosmetic-pet-server-appearance-mirror-image cosmetic-pets-every-kind crackling-thunder-native-ground-6637
crash-site-proximity-bombs-8727 crossroads-callboard-faces-plaza-11730 crossroads-darsok-faces-plaza-11736
crossroads-wrahk-tent-11735 cultist-10948-dark-infusion-low-level-ally cultist-4261-insanity-decay-rate
cultist-4346-tentacle-free-at-60-insanity cultist-4360-hallucination-clone-duration
cultist-4929-dreadnought-suppresses-madness cultist-5701-total-madness-damage-taken cultist-absolute-horror
cultist-abyssal-cleave cultist-abyssal-destruction-single-reduction cultist-abyssal-edge cultist-adaptive-combatant
cultist-blade-of-yogg-saron-skill-line-11676 cultist-blessing-of-cthun cultist-blessing-of-nzoth
cultist-blessing-of-yogg-saron-display-10521 cultist-blessing-of-yshaarj cultist-book-of-nzoth-stacks
cultist-boon-of-yshaarj cultist-call-of-cthun-darkwither cultist-call-of-nzoth cultist-corrupt-fate
cultist-crushing-dissonance-school-lockout-3722 cultist-crushing-dissonance
cultist-crystalline-reflection-self-shield-10688 cultist-cthun-tentacle-scale-8637 cultist-cunning-nature
cultist-dark-channeler cultist-dark-chants cultist-dark-infusion-native-rank-upgrade-4526 cultist-dark-magician
cultist-dark-protection cultist-darkward cultist-devourer cultist-disdain cultist-dismay
cultist-dread-darkwither-eldritch-shock cultist-eldritch-eye cultist-eldritch-obelisk cultist-eldritch-strength
cultist-embodied-presences cultist-empire-commander cultist-empires-blessing cultist-end-times
cultist-entropic-slam-insanity-gate cultist-eternal-grasp cultist-everpresent cultist-eye-of-nzoth-tentacle-crit
cultist-feeding-darkness-corruption-spells cultist-feeding-darkness cultist-foul-play
cultist-gaze-eyes-of-eternity-full-health-10776 cultist-gaze-eyes-of-eternity cultist-gaze-skips-companion-9875
cultist-gaze-skips-unattackable-npc-11422 cultist-gift-of-cthun cultist-hallucination-attacked-clone-combat-4362
cultist-hallucination-owner-display cultist-herald-display-no-shrink-5707 cultist-improved-sermon-of-dread
cultist-in-and-out-of-insanity-absorb cultist-initial-heretic-signature-4263 cultist-inner-turmoil
cultist-malevolence-black-blood-players-before-pets-5184 cultist-manifestation-of-yshaarj-display-9105
cultist-mind-games-hallucination cultist-moment-of-clarity cultist-netherborne-crit-damage cultist-oblivions-embrace
cultist-occultism cultist-persistent-prayers cultist-presence-of-nzoth-back-tentacle-8638
cultist-protection-from-light cultist-rapid-hunger cultist-residual-energy cultist-sanity-tap-missing-mana
cultist-saronite-mind cultist-seething-void-empires-grasp-cooldown cultist-shadow-fiend-voidborne
cultist-shadow-of-the-void-9528 cultist-shadow-pennant-skill-line-11505 cultist-shadow-training-gaze-heal
cultist-shadow-words cultist-stare-into-the-abyss cultist-strength-black-empire-transform-7632
cultist-strength-of-the-sha cultist-summon-mindbender-missing-template
cultist-summoning-obelisk-two-participants-10961 cultist-tales-of-woe-dark-veil
cultist-teachings-of-mythrax-nzoth-tentacle-duration cultist-teachings-of-mythrax-permanent-presence
cultist-teachings-of-mythrax-yshaarj-curse-duration cultist-tentacle-of-cthun-target-selection
cultist-tentacle-of-cthun-totem-bar-9893 cultist-terror cultist-total-madness cultist-ungodly-blessing cultist-visions
cultist-void-augmentation-tooltip-6713 cultist-void-augmentation cultist-void-blessing cultist-void-enchanted-armor
cultist-void-rage cultist-void-touched-blade-of-yogg-saron-11428 cultist-void-touched-marks-and-gaze-heals-11428
cultist-void-touched-shadow-pennant-11428 cultist-voidwarding cultist-warrior-of-old-gods cultist-wicked-thoughts
cultist-worrysome-idol-missing-mana cultist-yogg-saron-embrace cultist-yshaarj-enforcer
cultist-yshaarj-tentacle-scale-5319 cultist-yshaarj-tentacle-slam-hits-target-11661
custom-class-combat-rating-conversion custom-class-parry-legacy-caster-6775 custom-class-parry-melee-fallback-6775
custom-class-racial-actives custom-class-racial-restored-without-auto-progression custom-class-starting-action-bar
damage-from-caster-school-mask dark-ranger-generals-kit-full-set-11976 darkfallen-lament-bonus-healing-6482
darkmoon-harlequin-bells-set-cache-9444 dashel-stonefist-surrender-7949
deadmines-entrance-ghost-dagger-hills-spirit-healer-7648 defias-tower-spawns-9912
defias-trainee-engages-from-30-yards-11507 depthbreakers-hollow-ghost-feralas-spirit-healer-7648
destructo-bot-keeps-bar-when-pet-dies-10093 destructo-bot-keeps-pet-bar-9991 destructo-bot-manastorm
destructo-bot-owner-death draenei-hero-gift-of-the-naaru-survivor-credit-6235 draenei-shaman-reborn-racials-8457
dream-flowers-falcons-call-cooldown-6632 duel-controlled-creature-nonlethal-306
dungar-longdrink-no-taxi-without-quest-10920 dungeon-heal-level-scaling-10311
dungeon-level-scaling-ironaya-exempt-flags dungeon-loot-scaling-low-level-character-9256
dungeon-normal-wc-serpentis-fierce-blow-damage dungeon-spoils-heroic-mythic-spec-loot dungeon-spoils-spec-loot
dungeon-targorr-loot-7743 durotar-skull-of-kaz-reachable-9619 dusk-blade echo-ridge-mine-copper-floor-10456
echo-ridge-mine-copper-floor-10703 echo-ridge-mine-ghost-northshire-spirit-healer-7648
eliza-narsingway-stable-master-11393 elwynn-gnoll-camp-ghost-spirit-healer-7175 escort-return-chained-pulls-11474
fairbanks-area-sleep-spares-tank-healer-duo fairbanks-area-sleep-spares-tank-healer
fargodeep-mine-ghost-goldshire-spirit-healer-7648 feather-of-ancients
feed-duskhound-description-names-duskbat-meat-10875 felsworn-annihilan-strike-felfury felsworn-armaments-of-the-legion
felsworn-azzinoths-assault-inner-demon felsworn-azzinoths-assault-rank2-inner-demon felsworn-azzinoths-rage
felsworn-betray-inner-demon-damage-6859 felsworn-black-magic felsworn-burning-commander-native-equipment-4655
felsworn-burning-legionnaire felsworn-burning-rage felsworn-chaos-rush-airborne-forward-9874
felsworn-chaos-rush-movement-direction-9397 felsworn-chaos-rush-speed-distance-9404 felsworn-chaos-soldier
felsworn-chaotic-proc-chance felsworn-consumed-by-fel felsworn-dark-teachings felsworn-demonborn
felsworn-demonic-evasion felsworn-dual-wield-single-spellbook-entry-8789 felsworn-embracing-evil
felsworn-eye-of-the-tyrant felsworn-fel-haze felsworn-fel-infusion felsworn-fel-monstrosity felsworn-fel-rift-teleport
felsworn-fel-torpedo-breaks-root-11705 felsworn-fel-torpedo-native-replacement-6156 felsworn-felfire-adept
felsworn-felgorged felsworn-felrend-felfury-no-target-7299 felsworn-felwrath-cast-while-moving felsworn-glaiving
felsworn-guldans-gift felsworn-guldans-prodigy felsworn-hateforged-barrier-cast-4666 felsworn-hulking-demon
felsworn-idle-doomstride-item-procs felsworn-illidans-favor felsworn-illidans-guile-early-exit-9993
felsworn-illidari-intuition-exclusivity felsworn-infernal-armor felsworn-infernal-constitution
felsworn-inner-demon-off-gcd-9450 felsworn-inner-demon-recast-extends-9578 felsworn-legion-march
felsworn-legionfall-proc-chance felsworn-magic-fiend felsworn-mannoroths-rage felsworn-nether-disciple
felsworn-nether-spirit felsworn-noxxion-charm-immunity-4835 felsworn-oppressive-ruin felsworn-outland-slaver
felsworn-pact-hunter felsworn-pit-lords-strength felsworn-quick-carving
felsworn-sargeras-embrace-refunds-felfury-11080 felsworn-sargeron-smite-energy
felsworn-sargeron-smite-inner-demon-critical-5973 felsworn-sargeron-smite-inner-demon-normal-5973
felsworn-sargeron-smite-rank9-inner-demon felsworn-sculptor-of-doom felsworn-shadow-magi felsworn-skull-of-guldan
felsworn-slice-and-dice felsworn-soulsight-crit-exclusive-5977 felsworn-spite felsworn-suffering
felsworn-sunder-inner-demon-attack-power-6859 felsworn-sunder-water-5972 felsworn-theramore-faction-grant-5967
felsworn-theramore-faction-purchase-5967 felsworn-twin-fury-annihilan-strike felsworn-twin-slice-off-hand-weapon
felsworn-tyrants-gaze-chain-healthy-10817 felsworn-unbound felsworn-unholy-endurance
felsworn-unphased-skill-line-packet-order-1509 felsworn-unphased felsworn-wardens-end felsworn-whispers-of-the-pit
felsworn-withering felsworn-wrath-of-sargeras fixture-regeneration flask-of-the-north-coa-classes-6019
fleshwarden-unleash-pestilence-8564 flight-masters-whistle-three-nearest-choice-9460 forsaken-cart-crate-ground-11009
freepick-gm-learn-unlearn-entry freepick-hero-prestige-retrains-ranks-10709 gathermate-elwynn-peacebloom-ground-11257
gathermate-elwynn-trees-ground-11260 gathermate-ground-9736 gathermate-ground-9822
graysky-flight-landing-in-tower-9615 grimepit-trogg-idol-spam-credits-once-10543 guardian-advance-recast
guardian-advance-stomp-client-stances-6475 guardian-advance-stomp-silent-swap-408 guardian-bannerman
guardian-battle-drums-display-6873 guardian-battle-rush-charges-stun-immune-9003
guardian-brace-and-battle-rush-formation-prerequisites-6366-6466 guardian-broad-sweep-stunned-target
guardian-call-to-arms-summons-9794 guardian-call-to-arms-summons-across-maps-9771
guardian-centurion-polearm-extra-strike-10014 guardian-centurion-sword-effect-10014
guardian-deflector-resolve-raise-shield guardian-footmans-call-pulverize-8471 guardian-formation-tooltips-6743
guardian-formations-use-formation-action-bar guardian-gladiator-book-level24-refusal-6034
guardian-gladiator-book-refuses-ballads-4551 guardian-grand-entrance-landing-visual-4165
guardian-hammer-of-the-law-cone-7083 guardian-hold-the-line guardian-inspiring-leader-ballads-survive-ranks-6836
guardian-net-throw-native-purge-6364 guardian-paragon-smash-castable-7148 guardian-poised-reinforcement-block-proc
guardian-recovery-cast-tooltip-6604 guardian-reprisal-consumes-ready guardian-shield-of-denial-silence-8255
guardian-shieldlords-strength-stamina-6632 guardian-spiked-reinforcement-block-damage
guardian-standard-of-valiance-duration-6738 guardian-standard-recovery-buffs-owner
guardian-standard-recovery-strength-scaling-6604 guardian-standard-starter-hearthstone-5667
guardian-standard-tooltips-ext-marker guardian-standards-cross-faction-recovery-4968
guardian-standards-cross-faction-valiance-4968 guardian-tower-formation-visual
guardian-vanguard-formation-physical-threat-10901 guardian-weapon-training guardian-with-honor-ram-crit-8474
guild-bank-tabs-after-personal-bank-7485 harnessed-leylines-nonrefresh-6590
heirloom-cache-of-might-chest-shoulder-8970 heirloom-valor-cache-rings-11942
hero-10945-shadow-siphon-heals-per-disease hero-10949-deathbringer-internal-cooldown hero-architect-activate-build
hero-architect-build-board hero-blood-plague-strike-native-runes-6311 hero-bloodletters-rhythm-free-strike-11479
hero-blooming-shot-full-bloom-6662 hero-call-board-lead-dungeon hero-call-board-lead-raid
hero-cat-form-native-claw-6302 hero-cat-form-non-mana-abilities-6925 hero-cat-form-sweeping-strikes-11978
hero-class-baseline hero-class-creation hero-crit-damage-talents-do-not-stack-7028
hero-dark-apotheosis-threat-and-shield-6246 hero-divine-star-returns-7364 hero-execute-rank2-deals-damage-11622
hero-execution-sentence-9804 hero-fel-infused-weapon-autoattacks-6224 hero-fire-fire-fireball-6789
hero-ghostly-strike-dodge-parry-6572 hero-holy-shock-rank-2-11533 hero-hydromancer-electrocute-8330
hero-imp-native-attack-command-6291 hero-missile-barrage-ranks-6879 hero-mongoose-bite-charges-6568
hero-ranged-without-ammo hero-ravager-twohand-periodic-damage-6658 hero-rock-barrier-charges-11713
hero-shaman-conduit-lightning-shield-9700 hero-slam-variants-deal-damage hero-spite-leaps-back-11611
hero-starburst-barrage-stacks-from-arcane-barrage-10722 hero-starburst-barrage-stacks-from-starfire-10722
hero-starcall-coefficients-6990 hero-templars-slash-charges-6568 hero-valkyrs-calling-holy-damage-7442
high-risk-selection-needs-level-15-9174 high-risk-selection-xp-tooltip-9333
hoax-unclaimed-belongings-decoy-chest-10644 hookfang-corrosive-poison-tooltip-7988 horsemans-seal-required-level-10228
icehide-skinnable-7138 ironman-high-risk-trial-activates-at-level-1-11784 item-chance-on-hit-ppm-from-tooltip
item-chance-on-hit-proc-grants-no-runic-power-10796 item-deadmans-hand-freeze-target-9606
item-emberscale-greatsword-procs-11217 item-explorers-last-wish-procs-11218 item-flamefist-claw-ppm-10351
item-icon-of-khan-maraudos-proc-10583 item-mokrash-circlet-struck-proc-11662 item-party-portals-6240
item-personal-bank-vault-ground-9647 item-ruby-giant-eye-proc-11733 item-scaling-armor-damage-modifier-9342
item-scaling-mapless-loot item-scaling-reborn-armor item-shadowhide-claw-infusion-10585
item-shadowhide-claw-infusion-11221 item-spark-of-infernus-proc-11660 item-stormwitch-staff-thunderstrike-proc-11308
item-time-stream-slasher-blister-chain-procs-10732 jammalan-hex-mythic-targets-damage-dealer
jammalan-hex-skips-lone-player jammalan-hex-targets-damage-dealer jammalan-hex-targets-non-coa-damage-dealer
jasperlode-mine-ghost-tower-of-azora-spirit-healer-7648 jasperlode-spirit-healer-revive-stays-7648
karazhan-malchezaar-enfeeble-stale-health-8319 kleptomanic-demon-loots-kills-8553
knight-brimstone-bludgeon-native-purchase-5589 knight-burning-blade-visible-uses-5602
knight-decimation-pvp-visible-uses-5602 knight-decimation-visible-uses-5602 knight-demonic-blade-visible-uses-5602
knight-gorged-brimstone-cooldown-11157 knight-gorged-native-heal-cooldowns-6348-6349
knight-of-xoroth-absolutism-meatsaw-armor-ignore knight-of-xoroth-black-skull-shield-shieldgore
knight-of-xoroth-boundless-fury-pestilence-of-death-unleash knight-of-xoroth-brimstone-bludgeon-bar-relog
knight-of-xoroth-brimstone-bludgeon-replaces-sever-11004 knight-of-xoroth-brimstone-bludgeon-unleash-pestilence-9988
knight-of-xoroth-brimstones-blood-demons-blood-chance knight-of-xoroth-brute-strength-crit-and-range
knight-of-xoroth-burning-swings-charges knight-of-xoroth-chainwhip-interrupt-refund
knight-of-xoroth-chop-shop-blood-crit knight-of-xoroth-cinderblade-crit-rating-and-hit
knight-of-xoroth-combusting-blade-int-and-cost knight-of-xoroth-consuming-blade-crit-and-expertise
knight-of-xoroth-curse-black-shield-rank-10698 knight-of-xoroth-darkrider-mark-duration
knight-of-xoroth-decimation-warbringer-aoe-guaranteed-crit knight-of-xoroth-demonfire-command-implosion-cooldown
knight-of-xoroth-demonfire-plating-damage-and-stamina knight-of-xoroth-demonfire-plating-rank1-damage-and-stamina
knight-of-xoroth-demonfire-spender-scaling knight-of-xoroth-demonic-power-threat-modifiers
knight-of-xoroth-demonic-rage-extra-rage knight-of-xoroth-dread-annihilation-6534
knight-of-xoroth-dreadriders-stomp-feared-target knight-of-xoroth-dreadsteed-portal-display-5503
knight-of-xoroth-dreadsteed-portal-riding-speed-11970 knight-of-xoroth-fiend-of-forges-bulwark-crit
knight-of-xoroth-fiend-tooltip-5293 knight-of-xoroth-flames-level32-5865
knight-of-xoroth-flames-of-xoroth-breath-visual knight-of-xoroth-flames-of-xoroth-damage
knight-of-xoroth-flames-reported-rank-4111 knight-of-xoroth-gift-from-hell-rage-cost
knight-of-xoroth-greater-imp-pet-with-companion knight-of-xoroth-greater-imp-solo-kill-xp
knight-of-xoroth-grotesque-seeking-flame-gcd-4284 knight-of-xoroth-heart-of-xoroth-demons-blood-cap
knight-of-xoroth-hellbound-charge-bfd-speed knight-of-xoroth-hellbreaker-unleash-pestilence-cleanse
knight-of-xoroth-hellbringer-raid-damage knight-of-xoroth-hellfire-advance-distance-4257
knight-of-xoroth-hellfire-forgemaster-block-value knight-of-xoroth-hellfire-imp-creator-5490
knight-of-xoroth-hellfire-imp-creator-bot-5490 knight-of-xoroth-hellfire-imp-melee
knight-of-xoroth-hellfire-reprimand-firebolt-9057 knight-of-xoroth-hellfire-stirrups-speed-9850
knight-of-xoroth-hellfire-striker-crit-and-hit knight-of-xoroth-hellknight-movement-5599
knight-of-xoroth-hellsmelted-armor-imp-block knight-of-xoroth-hellsmelted-burning-blade-crit-damage
knight-of-xoroth-hellwrath-demons-blood-black-shield knight-of-xoroth-hook-line-and-sinker-cooldown
knight-of-xoroth-imp-gang-boss-extra-imps knight-of-xoroth-imp-pestilence-after-relog
knight-of-xoroth-imp-rush-autocast-toggle-9211 knight-of-xoroth-imp-rush-survives-remount-11553
knight-of-xoroth-impcaller-shieldgore knight-of-xoroth-impish-pestilence-greater-imp
knight-of-xoroth-infernal-pummeling-melt-damage-taken knight-of-xoroth-infernal-pursuit-haste-and-root
knight-of-xoroth-infernal-pursuit-rank2-haste-and-root knight-of-xoroth-jagged-edge-rage-from-damage
knight-of-xoroth-knight-of-pestilence-crit-damage knight-of-xoroth-legion-strength-armor-ignore
knight-of-xoroth-mounted-reaver-cooldown knight-of-xoroth-murderous-might-demonfire-spenders
knight-of-xoroth-mutilation-gore-infernal-sever-damage knight-of-xoroth-prestige-defiance-signature-6630
knight-of-xoroth-prestige-signature-completion-2-6916 knight-of-xoroth-prestige-signature-completion-9-6916
knight-of-xoroth-ragefist-rage-and-disarm knight-of-xoroth-render-haste-rating
knight-of-xoroth-sacrificial-circle-client-row-7607 knight-of-xoroth-screamin-demon-pestilence-cooldown
knight-of-xoroth-shadowflame-forge-hellmaw-duration knight-of-xoroth-shieldgore-higher-rank-scaling-8862
knight-of-xoroth-shieldgore-replaces-infernal-strike knight-of-xoroth-soul-furnace-imp-absorb-shield
knight-of-xoroth-speed-demon-suffuse-movement-speed knight-of-xoroth-suffuse-single-buff-11578
knight-of-xoroth-suffusion-of-essence-suffuse-duration knight-of-xoroth-to-ashes-demonfire-spender-crit
knight-of-xoroth-unbound-inferno-flames-debuff knight-of-xoroth-war-pig-physical-damage
knight-of-xoroth-warbringer-rank6-demonfire-scaling knight-of-xoroth-warden-of-hellfire-damage
knight-of-xoroth-xorothian-empowerment-raid-attack-power knight-of-xoroth-xorothian-finesse-parry
knight-of-xoroth-xorothian-strength-stat knight-shieldgore-bar-relogin-7363 knight-shieldgore-book-parent-gate-5276
knight-skulltaker-known-book-rank-5278 knight-spec-tree-free-nodes knight-warbringer-book-parent-gate-5279
knight-warbringer-demonic-blade-main-trigger-5601 knight-warbringer-native-rank-replacement-4191
knight-warbringer-relogin-7760 krastinov-ghoulish-potion-targets-damage-dealer-splashes-tank
lbrs-one-razmorg-on-bridge-11701 legacy-bear-voidwalker-class-quest-spells-6132 legacy-class-quest-spells
lfg-need-max-armor-8847 lfg-need-shield-witch-doctor-10516 lfg-need-spell-power-armor-felsworn-10711
login-stock-class-advancement-state loot-jewelcrafting-recipe-expansion-7929
lost-riggers-cove-captains-compass-ground-10647 lunar-eclipse-consumption
magtheridon-release-after-channeler-pull-8933 manastorm-arugal-duo-curse-no-evade-10356
manastorm-arugal-solo-curse-no-evade-8345 manastorm-arugal-solo-kit-curse-no-evade manastorm-cogsworth-next-rank
manastorm-companions-between-floors manastorm-jammalan-solo-charm-no-evade-8129 manastorm-leave-starter-items-4471
manastorm-magmus-flame-keeper-torch manastorm-marisa-native-health manastorm-potion-recharge-rate-9702
manastorm-preparation-tools-and-protection mercenary-owner-pet-faction-11783
mercenary-survives-pvp-ruleset-switch-11785 molten-core-geddon-living-bomb-explosion molten-core-gehennas-flame-orb
molten-core-lucifron-encounter monk-armor-of-faith-shield-break-versus-expiry-6429
monk-barrier-of-light-redirect-expires-8885 mount-tear-of-elune-no-transform-11658
mount-x53-and-raging-tempest-stormwind-11927 mulgore-malgorm-trample-damage-7019 mythical-cache-houndmaster-agility
mythical-cache-spec-loot native-fixture-descendant-cleanup-consumer native-fixture-descendant-cleanup-producer
necromancer-1388-disciple-of-kelthuzad-haste necromancer-1456-command-undead-four-ghouls
necromancer-4536-frost-wyrm-no-mage-command necromancer-4966-crypt-fiend-ranged necromancer-abomination-command-8199
necromancer-abomination-disease-cloud-hidden-players necromancer-abomination-disease-cloud-out-of-combat
necromancer-anti-magic-shell necromancer-apothecarys-cauldron-haste-magic-damage necromancer-audit-1002-glacial-tap
necromancer-audit-1020-gravedigger necromancer-audit-1519-dead-man-walking necromancer-audit-1522-curse-of-the-lich
necromancer-audit-1761-chronic-diseases necromancer-audit-1798-game-of-bones
necromancer-audit-1804-withering-crypt-plague-stacks necromancer-audit-1813-frozen-power
necromancer-audit-1814-rotting-flesh necromancer-audit-1823-winds-of-northrend
necromancer-audit-1831-skeletal-artillery necromancer-audit-1832-lichs-prodigy
necromancer-audit-1856-crypt-plague-lichfrost necromancer-audit-1925-master-animator-life-force
necromancer-audit-3107-summoner necromancer-audit-3678-summoning-expert necromancer-audit-812-runic-animation
necromancer-audit-834-frigid-winds necromancer-audit-857-animate-skeletal-archer
necromancer-audit-878-plague-protection necromancer-audit-922-lich-essence necromancer-audit-943-unrelenting
necromancer-audit-968-cycle-of-death necromancer-audit-986-corpse-commander necromancer-banshee-autoattack
necromancer-bone-construct-impact-6693 necromancer-bone-legion-lichfrost necromancer-bone-ward-minion-armor-4006
necromancer-call-of-the-grave-bone-construct-7311 necromancer-champion-buffs necromancer-champion-cooldown-7516
necromancer-commanded-minion-kill-xp-loot necromancer-creeping-plagues-infest
necromancer-crowns-call-intellect-minions necromancer-crypt-keeper-swarm-bounce necromancer-dark-harvester-crit-hit
necromancer-deathly-chill-ice-barrage necromancer-depravity-tooltip-10530
necromancer-diabolical-class-spells-only-11122 necromancer-diabolical-crypt-swarm-buff-4167
necromancer-entomb-physical-immunity-10071 necromancer-expunge-command-undead-4058 necromancer-expunge-disease-damage
necromancer-fix-1435-sacrifice-undead-corpses necromancer-fix-1442-transfer-life-channel
necromancer-fix-6594-corpse-explosion-consumes-corpses necromancer-fix-7911-sacrifice-undead-no-minions
necromancer-forbidden-technique-animate-wrappers-5318 necromancer-forgotten-talent-leaves-bar-10692
necromancer-foul-invocation-mount-10601 necromancer-frigid-death-glacial-impact
necromancer-frigid-power-spell-power-scaling necromancer-frost-wyrm-breath-6667
necromancer-frozen-bodies-max-stacks-10025 necromancer-frozen-bodies-minion-frost-crit-9977
necromancer-frozen-bodies-minion-kill-10035 necromancer-frozen-reliquary-rank-counts-10538
necromancer-gargoyle-autoattack necromancer-gargoyle-ranged-6737 necromancer-ghoul-mastery-native-frenzy-6335
necromancer-glacial-impact-single-target-7197 necromancer-gravebound-champion-buff-4139
necromancer-gravebound-champion-model-4139 necromancer-graverobber-raise-animate necromancer-graveyard-cast
necromancer-graveyard-raises-at-tombstones necromancer-greater-warrior-command-hit-6672
necromancer-greater-warrior-command-range-6672 necromancer-harrowing-winds-soulfreeze-10421
necromancer-harrowing-winds-splash-7197 necromancer-harvest-plague-rank1-level-scaling
necromancer-harvest-plague-rank6 necromancer-hidden-lich-form-keeps-model-8221 necromancer-hoarfrost-hands-lichfrost
necromancer-ice-mastery-spell-power necromancer-icebound-champion-buff-4140 necromancer-icebound-champion-model-4140
necromancer-lesser-warrior-command-control-6672 necromancer-lich-commander-command-cost
necromancer-lich-form-model-after-relog necromancer-life-for-power-cap necromancer-life-force-refusal
necromancer-long-march-march-of-the-dead necromancer-mandate-per-caster-4136
necromancer-march-of-the-dead-keeps-formation-11464 necromancer-march-of-the-dead
necromancer-minion-attack-spells-5692 necromancer-minion-health-level-10 necromancer-minion-health-level-35
necromancer-minion-health-level-60 necromancer-minions-mounted-7457
necromancer-minions-pacified-while-owner-charmed-8284 necromancer-minions-take-less-creature-damage
necromancer-mutation-disease-tick-rate necromancer-naxxramas-prodigy-resistances necromancer-necrosis-disease-duration
necromancer-nerzhuls-blessing-runic-power necromancer-overwhelming-force-9788 necromancer-pandemic-virulency
necromancer-permafrost-class-spells-only-10844 necromancer-permafrost-glacial-impact
necromancer-permafrost-stacks-non-rime-cast-10270 necromancer-petless-command-crypt-explosion-4063
necromancer-raise-replaces-oldest-5889 necromancer-reclaimed-life-raise-cast-time
necromancer-ritual-return-circle-aura-6483 necromancer-rogue-stealth necromancer-rotting-flesh-level-passive
necromancer-runic-reservoir-ranks necromancer-sacrifice-undead-graveyard-cooldown-8367
necromancer-single-greater-buffs-6086 necromancer-skeletal-archer-40-yard-reach necromancer-skeletal-archer-bows-5300
necromancer-skeletal-archer-ranged-sheath-8557 necromancer-skeletal-mage-40-yard-reach
necromancer-skeletal-mage-ranged necromancer-skeletal-rogue-decaying-poison-6515
necromancer-skeletal-smith-interaction-10015 necromancer-skeleton-weapons-5823
necromancer-spellbound-champion-melee-command-6022 necromancer-spellbound-champion-native-redirection-6022
necromancer-summoning-prodigy-skeletal-archers necromancer-talent-removal-dismisses-minion
necromancer-tears-of-lordaeron-crit-mana-10007 necromancer-third-warrior-life-force-level10-5856
necromancer-touch-of-death-expunge-range necromancer-transfer-life-out-of-combat-healing-6427
necromancer-transfer-life-single-upkeep-and-no-combat-6427 necromancer-unstoppable-frenzy-cooldown
necromancer-vampiric-aura-minion-heal necromancer-waking-crypts-4149 new-items-auto-equip-every-class-6233
no-mail-challenge-takes-elite-warchest-10678 no-mail-challenge-takes-system-mail-11186
no-mail-challenge-takes-warchest-overflow-10860 normal-class-tuning northshire-class-chain-spawns-6757
northshire-class-objective-markers-6757-6728 northshire-doctor-is-in-lil-wazoo-loas-brew-9957
northshire-scrap-metal-kobold-camps-7963 npc-diminishing-returns-stun-and-silence
pale-reach-coldmere-kitchen-cooking-11204 pale-reach-crone-cauldron-overlap-9392
pale-reach-ealdmaine-disguise-female-11954 pale-reach-glass-breach-consumed-10528
pale-reach-grim-mercy-cage-credits-once-10437 pale-reach-grimepit-trogg-corpse-pose-9150
pale-reach-horde-supplies-destroy-once-10409 pale-reach-jelena-goret-north-gate-8010
pale-reach-keepsake-consumed-10729 pale-reach-kerebor-guard-blackrock-look-10449
pale-reach-windswept-milk-shear-no-melee-8773 pale-reach-woolly-pride-yak-feed-timer-restore-10028
pale-reach-woolly-pride-yak-refeed-10706 pandaren-phoenix-battleground-ground-mount-9658
path-to-ascension-hero-architect-tutorials path-to-ascension-mystic-enchant-slots
path-to-ascension-mystic-enchant-tutorials path-to-ascension-outfit-tutorial-9029
path-to-ascension-prestige-wildcard-store-tutorials path-to-ascension-westfall-taxi-10103
path-to-ascension-wildcard-tutorials personal-bank-cooldown-packet-9582 personal-bank-scaling-level-round-trip-7468
personal-bank-split-deposit-7018 personal-bank-split-withdraw-7018 pestilence-apocalypse-polarity
placement-metrics-reported-spawns portable-call-board-objects-4186 portable-call-board-quests-9948
potion-of-experience-alt-only prestige-challenge-aura-is-buff-9877 prestigious-cache-witch-hunter-agility-11709
primalist-4357-aftershock-consumed primalist-5037-rock-barrier-geode primalist-5042-shattering-buff
primalist-5043-seismic-smash-scaling-and-buffs primalist-5044-mountain-fury-duration
primalist-5046-grovekeeper-life-choice primalist-5130-pendant-periodic-damage
primalist-7555-seismic-smash-mountain-king-talent primalist-7555-seismic-smash-rank1-trainable
primalist-7692-spirit-of-life-cross-faction primalist-ancient-power primalist-ancient-war
primalist-animal-spirit-mount-resummon-8283 primalist-animal-spirit-visual-5309
primalist-barnabus-whistle-native-tame-5381 primalist-bash primalist-battleweaver primalist-bestial-wrath
primalist-blessed-earth primalist-blessing-neptulon primalist-bloody-claws
primalist-boon-of-the-lion-dispels-dragon-sleep-11620 primalist-boulder-control
primalist-boulder-dash-immune-to-dragon-sleep-11623 primalist-bramblepatch primalist-bring-their-bones
primalist-call-of-the-mountain-cleanup primalist-call-of-the-mountain-level-gate-7209 primalist-cataclysm-earthshaping
primalist-cataclysm-stoneshard primalist-cave-dweller primalist-convergence-talented-boons-4559 primalist-cragforming
primalist-crushing-earth primalist-douse primalist-dream primalist-dreamslip
primalist-dreamway-portal-teleports-party-11514 primalist-druid-training primalist-earth-pummeling
primalist-earthbreaker-stonebound primalist-earthmaker primalist-earthmother-empowerment primalist-earthmother-pendant
primalist-earthmother-precision primalist-earthmother-protection-cost primalist-earthmother-roar
primalist-earthmother-warden primalist-earthmothers-binding primalist-earthmothers-protection
primalist-earths-guidance primalist-earthshaker primalist-elemental-berserker primalist-elemental-cascade
primalist-emerald-will primalist-empowered-boons primalist-environmentalist primalist-eruption
primalist-eternally-chosen-once-per-cast-11938 primalist-eternally-chosen primalist-everlasting-rage
primalist-fae-presence primalist-frenzied-roar primalist-fury-dismount-6495 primalist-fury-elements
primalist-fury-of-earthmother primalist-fury-of-the-wild primalist-gaze-therazane primalist-geode-barrage
primalist-geode-helper primalist-geomolding primalist-golem-form-captured-model-5922 primalist-golem-form
primalist-grove-guardian primalist-grove-tender primalist-grovekeeper-final-specialization-point-9970
primalist-grovekeeper-presence primalist-hammer-life primalist-hammer-time primalist-hand-of-god primalist-heavy-earth
primalist-heavy-handed primalist-infused-power primalist-infusion-neptulon
primalist-instinct-same-caster-exclusive-3955 primalist-journey-core primalist-judgement-three-hammers
primalist-keeper-grove primalist-killers-path primalist-king-mountain primalist-lacerations primalist-legacy-of-rexxar
primalist-lithic-lance-rank-spam primalist-lithic-lance-swap-entries-after-map-change-9965 primalist-lithic-lance
primalist-magmatism primalist-mend-animal-spirit-acquisition-5438 primalist-mineralization primalist-molten-fervor
primalist-mountain-avatar-earthen-avatar-clear-cooldown-9674 primalist-mountain-avatar
primalist-mountain-fury-target-cap primalist-mountain-fury primalist-mountain-giant
primalist-mountain-mover-tooltip-5040 primalist-mountain-mover primalist-natural-efficiency primalist-natures-blessing
primalist-natures-call primalist-natures-fury primalist-natures-will primalist-neptulon-wrath primalist-one-with-earth
primalist-physical-coefficients primalist-physical-crit primalist-power-hammer primalist-primal-awakening
primalist-primal-convergence primalist-primal-focus primalist-primal-fury primalist-primal-power primalist-primal-rage
primalist-primal-resurgence primalist-primal-shaman-mask primalist-primal-shred primalist-primal-strikes
primalist-primal-totem primalist-primal-weapons-disarm-10973 primalist-primal-weapons-survive-disarm-10805
primalist-primordial-earth primalist-protector-grove primalist-protectors-hand primalist-pulverize
primalist-quakeformer primalist-quaking-thane primalist-rage-rolling primalist-raging-earth
primalist-resources-of-the-earth primalist-rexxar-might primalist-ride-wave primalist-ring-life
primalist-rips-and-tears primalist-rips-earthquake-5126 primalist-rock-barrier-stamina primalist-rock-solid
primalist-rockslide-first primalist-rockslide-highest primalist-rolling-momentum primalist-running-instinct
primalist-rupturer primalist-rush-hunt primalist-rush-passing-targets-5032 primalist-rylaks-blessing
primalist-sacred-grove-cap primalist-sacred-grove-companion-9540 primalist-sacred-grove primalist-savage-frenzy
primalist-seismic-wave-higher-level-ally-3991 primalist-seismically-efficient primalist-sharpened-claws
primalist-shattering primalist-son-of-ursoc primalist-specialization-unsummons-spirit-beast-6226
primalist-spinebreaker primalist-spirit-of-life-sent-faction-cross-faction-11266 primalist-spiritbound
primalist-spiritual-frenzy primalist-spiritual-warrior primalist-stone-cold primalist-stone-grip-regen
primalist-stone-grip primalist-stone-skin primalist-stone-tosser primalist-stonefaced
primalist-switch-to-mountain-king-level-60 primalist-tears-earthmother primalist-tectonic-power
primalist-tectonic-resonance primalist-terrasmash primalist-thanes-guidance primalist-therazane-blessing
primalist-therazanes-gift primalist-thorns primalist-torn-shreds primalist-totem-warrior primalist-totemic-echoes
primalist-tranquil-mind primalist-trembling-rage primalist-tremors primalist-untamed primalist-unyielding-form
primalist-verdant-chase primalist-verdant-warrior primalist-vitality-surge primalist-volcanic-blast
primalist-whispers-cave-dweller primalist-wild-at-heart primalist-wild-carnage primalist-wild-rage
primalist-wild-rampage primalist-wildheart primalist-wildwalker-pet-happy-8994
primalist-wildwalker-pet-talent-points-5390 proc-chance-script-rolled-rates-4275 profession-tools-level-one
pve-armor-creature-attacker pvp-armor-arena-10463 pvp-armor-bloodforged-sets-10463 pvp-armor-player-victim-10463
pvp-armor-season-one-sets-10463 pvp-bronze-mark-of-war-runes-11682 pvp-class-tuning
pvp-diminishing-returns-controlled-stun pvp-tin-copper-mark-of-war-runes-11984 pyromancer-4605-infernus-dot
pyromancer-5234-soothing-flames-trigger pyromancer-5418-seal-of-alysrazor-unlearned
pyromancer-5555-echo-of-nozdormu-cooldown pyromancer-agonizing-burns pyromancer-arsonist-crit-damage
pyromancer-blaze-duration pyromancer-blessing-of-the-firelands-heat pyromancer-breath-of-neltharion-disarm
pyromancer-burn-impurities pyromancer-cataclysm-leap-daze pyromancer-cindergrip-chains-of-fire
pyromancer-circle-of-fire-once-per-enemy pyromancer-critical-pressure pyromancer-draconic-aspect-mount-7766
pyromancer-draconic-aspect-relog-5850 pyromancer-echo-803407-cooldowns-5974 pyromancer-echo-at-talent-level-5810
pyromancer-echo-hides-explode-7120 pyromancer-echo-of-nozdormu-single-cut pyromancer-ember-cost-tooltips
pyromancer-ember-touch-crit pyromancer-embrace-the-fire-dot pyromancer-essence-of-malygos-duration
pyromancer-explosive-tick-rate pyromancer-fiery-demeanor-ascension-of-thaurissan-11281
pyromancer-fiery-faith-spirit-crit pyromancer-fiery-intent-cataclysm-cooldown pyromancer-fire-damage-mods
pyromancer-fire-safety pyromancer-fired-up-crit-tooltip-7688 pyromancer-fix-1022-dark-iron-legacy
pyromancer-fix-1040-cataclysmic-power pyromancer-fix-1226-blackflight-resurgence
pyromancer-fix-1337-pit-lords-strength-charges pyromancer-fix-1370-searing-power-flare-bolt
pyromancer-fix-1390-expediting-power pyromancer-fix-1764-bright-flames-retaliation pyromancer-fix-1904-searing-flames
pyromancer-fix-2155-brilliance-flamecasting-cap pyromancer-fix-2221-flames-of-focus-cap
pyromancer-fix-2419-touched-by-fire-rank-2 pyromancer-fix-3511-burning-crescendo-tick
pyromancer-fix-4104-ascension-rank-supersede pyromancer-fix-5830-phoenix-egg-model pyromancer-fix-6312-phoenix-pet
pyromancer-fix-880-gaze-of-ysera-pvp-duration pyromancer-fix-945-flames-of-fate-charges
pyromancer-flame-step-dash-movement pyromancer-flaming-finesse-seals pyromancer-flare-bolt-crit-chance
pyromancer-from-the-ashes pyromancer-fueling-the-fire-heals-allies-11633 pyromancer-gaze-of-ysera-al-dente
pyromancer-grace-of-alexstrasza pyromancer-hasty-incantation-flame-step pyromancer-ignis-ultimatus-cancel-8003
pyromancer-incinerator-spell-penetration pyromancer-inner-flame-party-crit pyromancer-lighting-the-fuse-blaze-crit
pyromancer-lighting-the-fuse pyromancer-magma-guardian-skins pyromancer-molten-fury-eruption
pyromancer-molten-storm-pyromaniac-mods pyromancer-neltharions-resolve pyromancer-nozdormu-incineration-6616
pyromancer-phoenix-dive-returns-on-arrival-10210 pyromancer-phoenix-egg pyromancer-phoenix-pet-no-abilities-5796
pyromancer-pillar-flame-primary-splash-7802 pyromancer-pyroclasm-tab-investment-gate-7996
pyromancer-pyromancy-crit-damage pyromancer-seal-alar-greater-replaces-4883 pyromancer-seals-exclusive-6064
pyromancer-specialization-slot-switch-bar-round-trip-9808 pyromancer-spell-modifier-passives
pyromancer-spirit-and-spell-haste pyromancer-spirit-of-fire-absorb pyromancer-timed-attacks-haste
pyromancer-wild-magic pyromancer-yseras-blessing quest-1660030-three-totems-capped-curve-xp-9218
quest-201-investigate-the-camp-areatrigger-10544 quest-360-elixir-prerequisites quest-5529-warrior-training-class
quest-5756-cleansing-scar-priest-only quest-6118-troes-death-manual quest-6588-runes-of-power-eye
quest-6749-ashen-tablet-icon quest-6783-crossroads-level-10-givers quest-6961-raven-hill-tonic-switch
quest-879-kuz-skull-poi quest-blood-grimoire-whisp-6221 quest-call-of-the-wild-wolfrider-yara-8667
quest-coldridge-a-small-mistake-bot-clue-5913 quest-coldridge-mail-delivery-letters-persist-5742
quest-gilgaen-opaque-display-8352 quest-giver-status-outside-start-area-8050 quest-humble-task-reward-4886
quest-necromancer-call-of-death-ritual-circles-6082 quest-northshire-class-trainers-a-6225
quest-northshire-class-trainers-b-6225 quest-pta-rank-up-after-prestige-6079
quest-rude-awakening-after-travel-permit-6295 quest-runic-inscription-wanda-belezin-6200
quest-travel-permit-vanilla-realm-6174 quest-videre-elixir-keeps-surplus-11731
raf-blazing-hippogryph-mount-speed-10460 raf-shared-address-link-limit ragefire-chasm-retreat-both-factions-6763
raid-bots-rotation-assist raid-bots-tank-healer raid-marker-removal-5845 raid-release-naxxramas-wrath-9579
ranger-10207-maximum-power-elven-tactics ranger-10401-skirmish-crit-display ranger-5479-ravager-min-range
ranger-5745-ravager-min-range-abilities ranger-5988-advantage-bar-spec-then-book-rank
ranger-6424-skullpiercer-rank1-client-known ranger-6433-melee-auto-attack-after-auto-shot
ranger-6510-advantage-bar-level-up-specialization ranger-6911-waterskin-potion-shared-cooldown
ranger-7294-ravager-aura-client-visible ranger-7302-quiver-aura-kept-with-back-bow
ranger-8006-waterskin-cooldown-event ranger-adaptation-exclusive ranger-adaptation-one-per-caster-6113
ranger-audit-2496-ambuscade-polearm-gate ranger-audit-2498-lethal-wounds-tick-rate
ranger-audit-2502-cutthroat-advantage-stun-duration ranger-audit-2506-razorquills-tick-rate
ranger-audit-2508-falcon-charmer-duration ranger-audit-3159-polearm-craft-gate
ranger-audit-3160-improved-serrated-shot-dot ranger-audit-3209-dice-games-crit
ranger-audit-3310-trueshot-lodge-training-polearm ranger-audit-3462-excessive-but-necessary-cooldown
ranger-audit-3630-whipvine-arrow-damage-root ranger-audit-3716-command-aura-stormstrike-proc
ranger-audit-3735-neurotoxin-arrow-silence ranger-barbed-quills-bleed-and-spread-5478
ranger-battle-prowess-hit-chance-6183 ranger-beatdown-consumes-once-10056 ranger-book-snapseed-bushcraft
ranger-brutal-shot-line-armor-skirmish ranger-burning-toxin-ap-coefficient-7189
ranger-bushcraft-crafted-item-subclass-7188 ranger-bushcraft-trade-skill ranger-campsite-rests
ranger-command-aura-stormstrike-damage ranger-coordination-native-falcon-damage-6252 ranger-dead-proc-revival
ranger-deadeye-auto-shot-range ranger-defense-of-the-ancients-armor-6248 ranger-dirty-blades-6714
ranger-dragonhawk-tamer-horns-2174 ranger-elude-stealth-action-bar-7915 ranger-falcon-scout-native-4478
ranger-falconstrike-falcons-call-cooldown-7617 ranger-falconstrike-revert-no-toast-5755
ranger-falconstrike-silent-swap-5755 ranger-falconstrike-silent-swap-saved-rank ranger-falconstrike-spellbook-entry
ranger-falconstrike-summon-defensive-8515 ranger-falconstrike-weapon-percent-5932 ranger-farstrider-legacy-spellmods
ranger-flank-requires-behind-10589 ranger-frenzy-worn-out ranger-guidance-war-falcons
ranger-guile-of-the-ranger-instinct ranger-hawkeye-marked-enemies ranger-headshots-only-precision-shot
ranger-heartwood-key-repeat-purchase-6025 ranger-highlander-counter-tooltip-6239 ranger-highwayman-behind-crit-haste
ranger-horn-of-endurance-heal-proc ranger-incendiary-shot-client-cast-time-10138 ranger-incendiary-shot-explosions
ranger-masterful-archery-elude ranger-nerve-venom-ap-coefficient-7190 ranger-pathfinder-adrenaline-rush-elude
ranger-pathfinder-party-rally ranger-phoenix-plumes-war-falcon ranger-pierced-critical-bleed
ranger-pilfering-dirty-blades-heal ranger-plumes-of-war-falconstrike-crits ranger-quick-demise-extends-serrated-7192
ranger-quills-attack-power-all-ranks-6249 ranger-ravager-level60-ranks-5745 ranger-rusty-shiv-outlasts-hits-10767
ranger-serrations-bleed-and-poison-damage ranger-silent-but-deadly-deadshot ranger-skinning-two-professions-10342
ranger-sly-advantage-cooldown ranger-superb-shot-auto-shot-focus ranger-swiftshot-precision-shot
ranger-to-the-skies-glider-cooldown ranger-war-falcon-buff-tooltip-6220 ranger-war-falcon-focus
ranger-war-falcon-level-damage ranger-waterskin-trainer-ranks ranger-whipvine-advantage-targets-3630
ranger-whipvine-five-stack-boundary-3630 ranger-whipvine-one-stack-boundary-3630 ranger-wild-strike-off-hand
ranger-wingman-war-falcons ranger-woodland-arrow-bounded-horn-cooldowns-1-6180
ranger-woodland-arrow-bounded-horn-cooldowns-5-6180 rank-chain-scripted-ranks-death-knight
rank-chain-scripted-ranks-penance rank-chain-scripted-ranks-starfall rank-chain-scripted-ranks-unstable-affliction
rank-chain-scripted-ranks-warrior realm-bank-soulbound-deposit-7468 reaper-anima-ambusher
reaper-apparition-stealth-1372 reaper-behemoth-stamina-armor-pen reaper-beyond-death-reliquary reaper-beyond-the-veil
reaper-blood-binding reaper-blood-frenzy-trigger reaper-blood-fueled-doomrend reaper-blood-harvester
reaper-blood-wraith-modifiers reaper-bountiful-harvest reaper-chasing-death reaper-class-tab-investment-gate
reaper-cooldown-isolation reaper-crimson-death-chance reaper-crimson-death-retains-slaughter-rank-6249
reaper-crimson-death reaper-crimson-wraith reaper-dark-fate reaper-dark-soldier-hit-chance-8555
reaper-dark-soul-rating-stamina-3095 reaper-death-dealer reaper-deaths-presence reaper-deathwail
reaper-decimate-runic-power-per-hit-7333 reaper-decimate-soul-fragment-9258 reaper-decimation-six-reaps-2257
reaper-dominator reaper-dominion-soul-infusion-armor reaper-doomer reaper-doomrend-runic-power
reaper-dreadknight-armor-subclasses reaper-dreadwake-cone-5353 reaper-eater-of-souls reaper-empyrean-fortitude-parry
reaper-essence-harvest reaper-essence-invigoration reaper-ethereal-guard reaper-executioner reaper-extinction-proc
reaper-fatesealer reaper-final-requiem-health-threshold reaper-fleeting-soul-soulslam-cooldown reaper-ghastly-advance
reaper-ghost-claw-kill-reset reaper-ghost-form-indoor-corpse-reclaim-6437 reaper-ghost
reaper-ghostly-magic-reap-damage reaper-gravesite-critical-hit reaper-gravesite-endbringer
reaper-gravesite-other-reaper reaper-gravesite-outside-area reaper-hard-bargain reaper-harnessed-life
reaper-harvest-time-soul-infusion-chance reaper-harvester-heal reaper-harvesting-grounds-exit-473
reaper-haunt-visage-aggro-9260 reaper-haunt-visage-transmog-9260 reaper-haunt-visage reaper-haunter
reaper-hemorrhage-health-threshold reaper-hungering-scythe reaper-into-the-shadow-realm reaper-jailers-bargain
reaper-jailers-will-strength reaper-lamenting-ghostly-weapon-heal reaper-life-tap-spectral-warden-heal
reaper-lifestealer reaper-limbo-instant-health reaper-masochistic-rage reaper-mind-screech reaper-mortals-end
reaper-mysterious-omen reaper-painbringer reaper-ravenous-thirst reaper-reaver-cooldown-reduction reaper-red-wake
reaper-redshade-thresh reaper-reliquary-of-the-lost reaper-requiem-runic-power-11190 reaper-rites-stack-7733
reaper-ruin-murder reaper-ruin-shudder-scythe reaper-sepulchral-renewal reaper-shade-movement-impair
reaper-siphon-anima reaper-soul-bane-reliquary-cooldown reaper-soul-harvest reaper-soul-harvester
reaper-soul-piercer-refund reaper-soul-protector-passive reaper-soul-shock-diminishing reaper-soul-slip
reaper-soul-tap reaper-soulforged-weaponry-dual-wield-gate reaper-soulforged-weaponry-one-free-murder-7282
reaper-soulrend-consumes-soul-4005 reaper-soulrend-preserves-souls-on-miss-7497
reaper-soulrend-soul-infusion-tooltip-7667 reaper-soulrot-deathchaser reaper-soulrot-dispel reaper-soulrot-no-refresh
reaper-souls-for-slaughter-auto-2671 reaper-soulsight reaper-soulstone-lure reaper-soulstorm-chance
reaper-soulstorm-refund reaper-soulstrider reaper-soultaker-cooldown reaper-spectral-guardian-damage-7697
reaper-spectral-scythe-model-6222 reaper-spectral-scythe-per-soul-10823 reaper-spectral-warden
reaper-spectre-ghost-claw-2038 reaper-spectre-strength-stats reaper-spectres-call reaper-spirit-army-modifiers
reaper-spirit-culling-soul-strike-damage reaper-spirit-culling reaper-spirit-realm-deathwind-rank1
reaper-spirit-realm-deathwind reaper-spirit-render-penetration reaper-the-end-is-near-spectral-reaper-2223
reaper-the-time-has-come-slowed-damage reaper-this-is-my-domain reaper-thrown-proficiency-9303 reaper-tormented-souls
reaper-unbound-guaranteed-crit reaper-underwalk-stealth-abilities-7961 reaper-warden-of-the-lost-cooldown
reaper-weakened-souls reaper-well-of-eternity-duration reaper-withering-touch-2177
recuperate-two-and-five-combo-points-6592 repair-shot-overcharged repair-shot-self-overcharged
reported-passive-modifiers resource-talents reward-caches-skip-unwearable-armor-10868
rose-of-remembrance-heals-only-10660 rotation-assist-profile rotation-assist-target-aura
rulesets-new-character-pve-default-4560 rune-of-descension-pouch-description-4754
runemaster-5269-glyphic-spec-tree-free-node runemaster-advanced-magi runemaster-air-engraving-dual-wield-10466
runemaster-air-engraving-native-spell-copy-6003 runemaster-air-engraving-native-weapon-haste-6003
runemaster-air-engraving-native-weapon-proc-6003 runemaster-air-engraving-native-wind-surge-6003
runemaster-alteration-rank-one runemaster-alteration runemaster-ancient-warrior
runemaster-arcane-engraving-native-activation-6088 runemaster-arcane-engraving-stored-healing
runemaster-arcane-palm-primordial-blast-6087 runemaster-arcane-palm-sigil-805380-5786
runemaster-arcane-palm-sigil-807322-5786 runemaster-arcane-palm-sigil-807323-5786 runemaster-arcane-student
runemaster-audit-2250-harnessing-leylines runemaster-audit-2722-forbidden-engraving runemaster-audit-2725-magic-feeder
runemaster-audit-2727-runeslinger runemaster-audit-2728-terraglyphs runemaster-audit-2730-speedy-attuner
runemaster-audit-2731-primordial-power runemaster-audit-2732-ancient-teachings
runemaster-audit-2734-runic-obliteration runemaster-audit-2736-ley-constitution
runemaster-audit-2738-focusing-crystals runemaster-audit-2742-primordial-echoes runemaster-audit-2743-freezing-codex
runemaster-audit-2745-surging-slash runemaster-audit-2746-runic-omen runemaster-audit-2755-volcanic-etching
runemaster-audit-2758-runic-affinity runemaster-audit-2762-glyph-seeker runemaster-audit-2767-kirin-tor-agent
runemaster-audit-2769-primal-rune runemaster-audit-3067-phaser runemaster-audit-3088-elements-heed-my-call
runemaster-audit-3089-wind-runes runemaster-audit-3090-battle-engravings runemaster-audit-3100-leyline-magician
runemaster-audit-3148-nomads-scroll runemaster-audit-3185-glyphic-destruction runemaster-audit-3195-speed-rune
runemaster-audit-3290-silencing-rune runemaster-audit-3366-warding-rune runemaster-audit-3370-solemn-priest
runemaster-audit-3406-master-of-runes runemaster-audit-3560-glacial-rune runemaster-audit-3562-steam-conjurer
runemaster-audit-3563-wind-surge runemaster-audit-3652-elemental-strikes runemaster-audit-3653-graceful
runemaster-audit-3654-unbound runemaster-audit-3655-elemental-inscription runemaster-audit-3657-mystical-etchings
runemaster-audit-3664-runic-invocation runemaster-audit-3679-expert-elementalist
runemaster-audit-3741-leyline-disturbance runemaster-audit-3907-runic-power runemaster-blade-rift-7780
runemaster-branded-runic-level50-7728 runemaster-burned-etching runemaster-bursting-pulses-dual-wield-10467
runemaster-bursting-pulses runemaster-cinderstorm-runes runemaster-convergence-3193 runemaster-decoder-elemental-burst
runemaster-decoder runemaster-earth-engraving-scaling-6005 runemaster-earth-engraving
runemaster-earth-palm-elements-of-fury-5786 runemaster-earth-palm-ignores-periodic-5786
runemaster-earth-palm-ignores-physical-5786 runemaster-earth-palm-primordial-blast-6087
runemaster-earth-palm-sigil-5786 runemaster-earth-wind-and-fire runemaster-earthen-codex runemaster-elemental-acuity
runemaster-elemental-assassin runemaster-elemental-carvings runemaster-elemental-mastery
runemaster-elemental-secrets-3111 runemaster-elementalist runemaster-elements-of-fury-3128
runemaster-engravings-direct-spells-5607 runemaster-etchings-exclusive runemaster-eternal-magic-elemental-blast-7725
runemaster-eternal-magic-independent-5970 runemaster-expert-elementalist-hit-5609 runemaster-explosive-runes
runemaster-eye-of-the-beholder runemaster-fire-palm-direct-physical-spell-5786
runemaster-fire-palm-elements-of-fury-5786 runemaster-fire-palm-ignores-periodic-5786
runemaster-fire-palm-ignores-physical-5786 runemaster-fire-palm-primordial-blast-6087
runemaster-fire-palm-sigil-534803-5786 runemaster-fire-palm-sigil-534804-5786 runemaster-fire-palm-sigil-534805-5786
runemaster-fire-palm-sigil-534806-5786 runemaster-fire-palm-sigil-534807-5786 runemaster-firebrand-single-detonation
runemaster-fists-of-power-offhand-4429 runemaster-fists-of-power runemaster-fracture runemaster-frigid-fusion-5617
runemaster-frost-glyph-spec-passive runemaster-frost-palm-elements-of-fury-5786
runemaster-frost-palm-ignores-periodic-5786 runemaster-frost-palm-ignores-physical-5786
runemaster-frost-palm-ignores-physical-spell-5786 runemaster-frost-palm-primordial-blast-6087
runemaster-frost-palm-sigil-5786 runemaster-frost-spectre-frozen-crit runemaster-frost-tattoo-retaliation-8720
runemaster-frostburn runemaster-frozen-earth runemaster-genesis runemaster-glyph-of-disappearance
runemaster-glyphic-ruin-killing-hit-5639 runemaster-glyphs-of-power runemaster-granite-shield
runemaster-homebound-runestone-sets-hearthstone-11181 runemaster-homebound-runestone-summon
runemaster-hurricane-fear-immunity-7716 runemaster-hurricane-incline-landing-7825
runemaster-hurricane-native-visual-7717 runemaster-ice-engraving-native-momentum-6354
runemaster-ice-engraving-slow-8306 runemaster-ley-magician runemaster-ley-power-3194 runemaster-ley-walker
runemaster-leyborn runemaster-leyfeed-reflection-field-5628 runemaster-leyfrost runemaster-leystone-springs
runemaster-magebreaker runemaster-magic-etchings runemaster-mana-runes runemaster-manuscription-instant-casts-6699
runemaster-master-engraver runemaster-mind-over-matter runemaster-mind-wrath-ley-lock runemaster-palm-sigil-fire-5695
runemaster-palm-sigil-fire-cast-in-runeshroud-5740 runemaster-palm-sigil-fire-earth-runeshroud
runemaster-palm-sigil-runeshroud runemaster-permafrost-rune runemaster-phase-out-applies-runeshroud
runemaster-power-engraving runemaster-power-overwhelming-runic-level48-7728 runemaster-power-overwhelming
runemaster-primordial-blast-rank-502825-revert-no-toast-7515 runemaster-primordial-blast-revert-no-toast
runemaster-primordial-fury runemaster-primordial-salvos runemaster-primordial-strength runemaster-prismatic-flow
runemaster-protective-warding runemaster-riftblade-spec-passive runemaster-runebound-surge
runemaster-runes-of-quickness runemaster-runic-breakout runemaster-runic-obliteration-native-replacement-6381
runemaster-runic-omen-empower-consume-7456 runemaster-runic-tempest runemaster-scrying-orb-possession-4188
runemaster-shroudwalker-2737 runemaster-sigilist runemaster-specialization-switch-clears-warp-button-6945
runemaster-spellblade runemaster-steam-conjurer runemaster-stone-savant runemaster-surging-slash-transform-11378
runemaster-swift-etching runemaster-symbols-of-power-2754 runemaster-tattoo-exclusivity
runemaster-tattoo-rank-supersede runemaster-turbulence runemaster-unbound-energy
runemaster-unleashed-flame-stack-tooltip-5635 runemaster-warpdagger-swaps-place-no-button-6875
runemaster-water-engraving-frost-drain runemaster-water-engraving-native-activation-6088
runemaster-water-palm-elements-of-fury-5786 runemaster-water-palm-ignores-periodic-5786
runemaster-water-palm-ignores-physical-5786 runemaster-water-palm-primordial-blast-6087
runemaster-water-palm-sigil-5786 runemaster-water-runes runemaster-waveforged-palm-sigil-gate
runemaster-weapon-engraving-ice-5699 runemaster-wind-palm-elements-of-fury-5786
runemaster-wind-palm-ignores-periodic-5786 runemaster-wind-palm-ignores-physical-5786
runemaster-wind-palm-primordial-blast-6087 runemaster-wind-palm-sigil-5786 runemaster-wind-walker-3670
runemaster-windbreaker runemaster-windsage runemaster-wizardry satchel-of-helpful-goods-coa-class
scarlet-monastery-whitemane-deep-sleep-ends scholomance-barov-veil-of-shadows-10061 scroll-of-defense-teleports
scroll-of-retreat-faction-gate set-health-pct shadewell-inquisitorial-tomb-ghost-spirit-healer-7648
shadewell-spring-ghost-spirit-healer-7648 shadow-effigy shadowblast-shadow-rage shadowglen-herb-spots-ground-10693
shadowhound-utility-grants silithus-rock-stalker-elite-11674 skinning-dungeon-scaled-view
skinning-open-world-level-scaling skinning-other-players-kill-6356 skinning-searing-hatchling-never-empty-10191
skinning-searing-whelp-never-empty-10191 skinpeeler-nytharos-class-06 skinpeeler-nytharos-class-10
skinpeeler-nytharos-class-12 skinpeeler-nytharos-class-13 skinpeeler-nytharos-class-14 skinpeeler-nytharos-class-15
skinpeeler-nytharos-class-16 skinpeeler-nytharos-class-17 skinpeeler-nytharos-class-18 skinpeeler-nytharos-class-19
skinpeeler-nytharos-class-20 skinpeeler-nytharos-class-21 skinpeeler-nytharos-class-22 skinpeeler-nytharos-class-23
skinpeeler-nytharos-class-24 skinpeeler-nytharos-class-25 skinpeeler-nytharos-class-26 skinpeeler-nytharos-class-27
skinpeeler-nytharos-class-28 skinpeeler-nytharos-class-29 skinpeeler-nytharos-class-30 skinpeeler-nytharos-class-31
skinpeeler-nytharos-class-32 soulrend-soul-infusion southshore-ghost-lands-on-ground-7848 special-seashell-proc-8192
specialization-switch-keeps-action-bar-8410 specialization-upload-returns-action-bars
spectral-tiger-adaptive-mount-356 spell-ranks-from-client-dbc staff-of-twin-blossoms-proc-10712
starcaller-9538-blade-of-the-moon-switches-celestial-strike starcaller-arcane-protection-greater-exclusivity
starcaller-aspect-mastery-chance starcaller-astral-archer-mana-threat starcaller-astral-archer-ranged-crit-rating
starcaller-astral-finesse-cooldown starcaller-astral-onslaught-duration starcaller-astral-projection-energy-cost
starcaller-blanket-of-stars starcaller-blessed-by-the-stars-full-health-silverstream
starcaller-bright-moon-lunar-phase starcaller-celestial-awakening-instant-resurrect-9998
starcaller-celestial-divination starcaller-celestial-mind-greater-exclusivity starcaller-celestial-mind-lunar-phase
starcaller-celestial-prowess-crit starcaller-celestial-resonance-arcane-damage starcaller-celestial-shot-consume
starcaller-celestial-surge-damage starcaller-chosen-of-the-moon starcaller-constellation-barrier-magic-taken
starcaller-continual-starfall-absorbed-flare starcaller-continual-starfall-haste starcaller-cosmic-shift
starcaller-crystal-shield starcaller-dance-in-the-starlight starcaller-echo-of-aessina-summon-7128
starcaller-eclipsing-arrows-mark-7524 starcaller-elunes-blessing starcaller-elunes-cradle-area-7531
starcaller-elunes-grace-armor-7526 starcaller-elunes-presence-raid starcaller-enchanted-aegis
starcaller-enchanted-water starcaller-enchanted-well-cast-time starcaller-explosive-moonlight-intellect-scaling
starcaller-eye-of-elune-crit starcaller-final-prayer starcaller-flow-of-mana-stats starcaller-full-cycle-moon-phases
starcaller-galaxy-scattered-stars-stacks starcaller-glaive-tossing-range starcaller-goddess-watch-over
starcaller-ground-molten-core starcaller-ground-shadowfang starcaller-guided-blades-cooldown
starcaller-healing-prayers-coefficient-2214 starcaller-highest-order-mandate-chance starcaller-huntress-of-elune-rank2
starcaller-huntress-saber-client-dismount-210 starcaller-huntress-shot-eclipse-tooltip-7527
starcaller-improved-eclipse-of-fury starcaller-ishnu-alah-mana starcaller-losho-amplification-starfire-eclipse
starcaller-lunar-amplification starcaller-lunar-anomaly-lance-damage starcaller-lunar-blessing-rank-two
starcaller-lunar-cascade-eclipsing-arrows-7520 starcaller-lunar-combatant-stats starcaller-lunar-eclipse-threshold
starcaller-lunar-eclipse-two-uses-from-eight-stacks starcaller-lunar-phase-regen-timer-after-eclipse
starcaller-maievs-discipline-ratings starcaller-mending-surge starcaller-moon-priest-huntress-shot-stars
starcaller-moon-runner-aspect-slow starcaller-moonblessed-aspects starcaller-moonlight-ripple-aegis-cost
starcaller-moonlit-impaler-arcane-hit starcaller-moonmancer-starcall-cooldown starcaller-moonstone-hilt-rank-1
starcaller-moonstone-hilt-rank-2 starcaller-moonstone-lunar-lance-damage starcaller-moonwell-acuity-jump-targets
starcaller-moonwell-healing-regen starcaller-musha-resilience-arcane-taken
starcaller-night-hunter-huntress-saber-cooldown starcaller-nightborne-armaments-7600 starcaller-protected-by-the-stars
starcaller-ranged-abilities-45-yards starcaller-ranged-shot-cast-time starcaller-rapid-cycle-ranged-haste
starcaller-scattered-stars-corpse starcaller-shattered-stars-line-range-2391
starcaller-shrouded-stars-stagger-ticks-10652 starcaller-shrouded-stars-sustained-damage-ticks
starcaller-star-charged-aspect-cooldown starcaller-star-citizen-celestial-mind starcaller-starbarian-haste
starcaller-starburst-attack-slow starcaller-starburst-invigoration starcaller-starcovered-night
starcaller-starcrash-scattered-star-damage starcaller-starfire-barrage-absorbed-stars
starcaller-starfire-barrage-flurry-arrows starcaller-starfire-barrage-three-stacks
starcaller-starfire-eclipse-level14-5815 starcaller-starfire-power-drawstring starcaller-starfire-shot-button-swap
starcaller-starfire-shot-survives-star-consumption starcaller-starlit-finesse starcaller-stars-align-max-mana
starcaller-starshatter-line-stun starcaller-starsunder-no-stuck-cooldown-8972 starcaller-stellar-drift-knockback
starcaller-stellar-drift-way-of-the-goddess-10998 starcaller-teachings-of-elune starcaller-tear-drops-healing-taken
starcaller-touch-of-moonlight-lunar-tooltip-7950 starcaller-twinkle-toes-shooting-star-speed
starcaller-tyrandes-guidance-crit-damage starcaller-tyrandes-vigilance-cast-pushback
starcaller-umbral-blade-kill-consume-8952 starcaller-universal-power-cosmos-stacks
starcaller-vigil-of-the-watchers-party-crit starcaller-warden-training-cooldown
starcaller-warrior-of-elune-haste-speed starcaller-will-of-elune starcaller-wrath-of-elune-cooldown
starcaller-wrath-of-the-moon-crit-damage static-decay stockade-retreat-both-factions-5284
stolen-armor-shipment-ground-10925 stoneform-armor storm-slam-native-damage-6634
stormbringer-10238-greater-calls-exclusivity stormbringer-11540-call-of-the-lightning-exclusivity
stormbringer-11544-lightning-cage-static stormbringer-11546-body-of-lightning-proc
stormbringer-4239-call-lightning-static-depletion stormbringer-5218-pressure-exclusivity-level-23
stormbringer-5218-pressure-exclusivity stormbringer-5277-gale-guard-proc stormbringer-5498-calls-exclusivity
stormbringer-aegis-exclusivity stormbringer-aeroblast-book-rank-10-static-cost-5837
stormbringer-aeroblast-static-cost-level-11-5837 stormbringer-aeroblast-static-cost-level-60-5837
stormbringer-aether-current-no-hover-5335 stormbringer-air-elemental-family-lexicon-of-servitude
stormbringer-air-elemental-utility-mods-aviana-blessing stormbringer-air-elemental-utility-mods-power-the-elements
stormbringer-altered-course stormbringer-atmospheric-pressure-10243 stormbringer-barometric-pressure-sent-amount-10787
stormbringer-brine-during-stormflow-4238 stormbringer-call-storm-native-refresh-6303
stormbringer-conductive-brine-stacks-9741 stormbringer-conjure-storm-spell-power-5825
stormbringer-damage-mitigation-family-1 stormbringer-damage-mitigation-family-2 stormbringer-drown-family-1
stormbringer-drown-family-2 stormbringer-electrocute-modifiers stormbringer-electrocutioner-consumed
stormbringer-electrocutioner-reset-keeps-gcd stormbringer-electrocutioner stormbringer-escalating-stack-procs
stormbringer-fast-as-lightning stormbringer-fix-aethermancy stormbringer-fix-air-elemental-family-comforting-winds
stormbringer-fix-air-elemental-family-enveloping-winds stormbringer-fix-air-elemental-family-gift-of-air
stormbringer-fix-air-elemental-family-procs stormbringer-fix-amped-flow stormbringer-fix-blessing-of-lei-shen
stormbringer-fix-conductive-stacking-family-conduit stormbringer-fix-conductive-stacking-family-modifiers
stormbringer-fix-conductor-in-charge stormbringer-fix-damage-mitigation-family-invigorating-winds
stormbringer-fix-damage-mitigation-family-storm-barrier stormbringer-fix-electrified-waters
stormbringer-fix-escalating-stack-procs-critical-circuit stormbringer-fix-escalating-stack-procs
stormbringer-fix-flow-of-wrath stormbringer-fix-fog stormbringer-fix-invigoration-stack-family
stormbringer-fix-ionic-aura stormbringer-fix-lightning-chain-family-thunder-wave
stormbringer-fix-lightning-chain-family stormbringer-fix-mystic-thunder
stormbringer-fix-on-cast-proc-cooldowns-cyclones-recharge stormbringer-fix-on-cast-proc-cooldowns-evergale
stormbringer-fix-on-cast-proc-cooldowns-focal-point stormbringer-fix-on-cast-proc-cooldowns-master-airbender
stormbringer-fix-on-cast-proc-cooldowns-titanstorm stormbringer-fix-random-chance-procs-damage-procs
stormbringer-fix-random-chance-procs-lightning-rod stormbringer-fix-random-chance-procs-never-strikes-twice
stormbringer-fix-random-chance-procs-waterfall stormbringer-fix-shock-modifiers-invoking-storms
stormbringer-fix-shock-modifiers-voltaic-bursts stormbringer-fix-spell-power-scaling-passives
stormbringer-fix-static-electricity stormbringer-fix-storm-ascendance-family-companion
stormbringer-fix-storm-ascendance-family-lord-of-lightning stormbringer-fix-storm-summon-modifiers-conjuration-mastery
stormbringer-fix-storm-summon-modifiers-storm-clouds stormbringer-fix-storm-synergy
stormbringer-fix-stormbreaker-dispel-family stormbringer-fix-stormcloak-family stormbringer-fix-stormcloud
stormbringer-fix-surge-of-might stormbringer-fix-thunder-king stormbringer-fix-thunder-orb-summons-binder
stormbringer-fix-thunder-orb-summons-summon stormbringer-fix-torrential-wrath-family-kinetic-energy
stormbringer-fix-torrential-wrath-family-predictable-weather
stormbringer-fix-torrential-wrath-family-shockingly-powerful stormbringer-fix-unshackle-family-hurricanes
stormbringer-fix-unshackle-family-unbound-elementalist stormbringer-fix-unshackle-family-wrath-of-alakir
stormbringer-fix-unstable stormbringer-fix-utility-passive-mods stormbringer-invigoration-stack-family
stormbringer-lightning-chain-family-fulmination stormbringer-lightning-chain-family-high-voltage
stormbringer-lightning-chain-family-jump-and-damage-mods stormbringer-lightning-chain-family-thundershocker
stormbringer-lightning-five-rank-prestige-5837 stormbringer-lightning-updraft-prestige-5734
stormbringer-maelstrom-rank-resource-controls-5837 stormbringer-pressure-self-buff-cancel-4422
stormbringer-raid-buff-auras-clear-skies stormbringer-raid-buff-auras-electrifying-aura
stormbringer-raid-buff-auras-tempests-call stormbringer-shock-modifiers
stormbringer-spell-power-scaling-passives-aether-mastery stormbringer-spell-power-scaling-passives-crit-damage-bonus
stormbringer-spell-power-scaling-passives-modifiers stormbringer-spell-power-scaling-passives-stat-scaling
stormbringer-spell-power-scaling-passives-tome-of-lightning stormbringer-stabilizing-pressure-native-exclusivity-6398
stormbringer-storm-ability-cross-mods-1 stormbringer-storm-ability-cross-mods-2
stormbringer-storm-ascendance-captured-model-5568 stormbringer-storm-ascendance-family
stormbringer-storm-summon-modifiers stormbringer-stormbreaker-dispel-family stormbringer-stormbringer-signature-spells
stormbringer-stormcloak-family stormbringer-stormflow-channel-mechanics stormbringer-stormflow-tooltip-10287
stormbringer-thunderale-percent-drink-10807 stormbringer-thunderkeg-gameobject stormbringer-thunderkeg-use-10281
stormbringer-tome-of-lightning-interrupt-duration-1678 stormbringer-torrential-wrath-family
stormbringer-unbridled-flow-channel-1195 stormbringer-unshackle-family stormbringer-updraft-modifiers
stormbringer-updraft-static-cost-level-11-5837 stormbringer-updraft-static-cost-level-60-5837
stormbringer-utility-passive-mods-cast-speed-pushback stormbringer-utility-passive-mods-cast-time
stormbringer-utility-passive-mods-cc-duration stormbringer-utility-passive-mods-crit-chance
stormbringer-utility-passive-mods-effect-mods stormbringer-utility-passive-mods-max-stacks
stormbringer-wind-shock-pet-scaling-8386 stormbringer-wind-tempest-calling-automatic-5337
stormbringer-wind-utility-mods-cooldowns stormbringer-wind-utility-mods-windrunner stormbringer-windsurf
stranglethorn-palm-ground-10735 stromgarde-forge-smelting-11771 summon-level-damage-6085-6058
sun-cleric-8865-heavens-appraisal-gavel-avoidance sun-cleric-a-pious-life sun-cleric-ancient-rites
sun-cleric-angelic-light sun-cleric-angelic sun-cleric-anshes-guidance sun-cleric-arbiter-of-grace
sun-cleric-arbiter-of-light sun-cleric-atone-or-else sun-cleric-base-parry-8038 sun-cleric-blazing-chariot
sun-cleric-bless-periodic-mana-4554 sun-cleric-bless-single-ally-7719 sun-cleric-blessed-one
sun-cleric-blightbreaker-mercy sun-cleric-burn-the-heretics-scorch-marks sun-cleric-burn-the-heretics
sun-cleric-burning-cascade sun-cleric-by-the-light sun-cleric-calm sun-cleric-champions-arrival
sun-cleric-chosen-king-anointed-3110 sun-cleric-dawn-cancelable sun-cleric-dawn-client-recast-restrictions
sun-cleric-dawn-keeps-solar-orb-11148 sun-cleric-dawn-refund-cancel sun-cleric-dawn-refund-expire
sun-cleric-dawn-refund-recast sun-cleric-dawn-refund-spent sun-cleric-dawn-shows-as-buff
sun-cleric-dawn-solar-power-error-7899 sun-cleric-dawnbreak-cone-wide-8452 sun-cleric-dawnfall-tooltip-9781
sun-cleric-daybreak-rank-6-chain-9159 sun-cleric-devoted-to-the-sun sun-cleric-divine-right sun-cleric-divine-vision
sun-cleric-enveloped-in-light sun-cleric-everglow sun-cleric-exorcism sun-cleric-faith-overheal-refresh
sun-cleric-fanaticism sun-cleric-fortuitous-above80-stable-6078 sun-cleric-fortuitous-no-flicker
sun-cleric-gavel-not-ready-is-the-gcd sun-cleric-gavel-of-light-self-heal-50pct-9036
sun-cleric-gavel-of-wrath-cleave-9108 sun-cleric-glaring-rays sun-cleric-gleaming-light
sun-cleric-gleaming-vigil-stable-7829 sun-cleric-glorious-defender sun-cleric-glorious-execution-mana-log-9590
sun-cleric-grace sun-cleric-guiding-glow sun-cleric-hammer-of-kings-blocked-by-floor-11376 sun-cleric-harmonious-bells
sun-cleric-heat-death sun-cleric-heavens-appraisal-holy-knight-ally-shield-9095
sun-cleric-hegemony-radiance-client-cooldown-11484 sun-cleric-hegemony-radiance-cooldown-5674
sun-cleric-help-tavara-quest-credit sun-cleric-herald-of-purity-justice-reset-9129 sun-cleric-holy-conquest
sun-cleric-holy-fervor sun-cleric-holy-giant sun-cleric-holy-knight-native-ally-healing-6029
sun-cleric-horusath-blast-frontal-debuff-4052 sun-cleric-impartial sun-cleric-improved-radiant-cascade
sun-cleric-injunction-combat-switch-5538-5766 sun-cleric-injunction-idle-chase-5784
sun-cleric-injunction-idle-combat-5235 sun-cleric-injunction-valkyrie-level34-5766
sun-cleric-judgement-of-the-valkyrie sun-cleric-justice-offhand-damage sun-cleric-last-call
sun-cleric-leap-of-the-valkyrie sun-cleric-lightward sun-cleric-march-of-the-valkyr sun-cleric-mercy
sun-cleric-new-day sun-cleric-nysonis-blessing-seraphim-11431 sun-cleric-paragon-dawn-tooltip-6557
sun-cleric-parry-class-spell-7194 sun-cleric-paying-the-tithe sun-cleric-piety-unpriced-upload-refused-4657
sun-cleric-radiant-flame-talented-range sun-cleric-radiant-marks sun-cleric-radiant-power
sun-cleric-revivify-accept-5744 sun-cleric-solar-champion sun-cleric-solar-concord-stance-checker-8639
sun-cleric-solar-conduit-dawnsear sun-cleric-solar-discernment sun-cleric-solar-guardian sun-cleric-solar-might
sun-cleric-solar-power-resource sun-cleric-soul-of-light sun-cleric-spec-offhand-inventory-6777
sun-cleric-stand-against-darkness-is-buff-9949 sun-cleric-stand-against-darkness-permanent-9519 sun-cleric-sun-disc
sun-cleric-sun-ray-silent-grant-4288 sun-cleric-sun-shield sun-cleric-sun-stride-cooldown
sun-cleric-sun-stride-removes-dazed-9835 sun-cleric-sun-stride-visual-7718 sun-cleric-sun-stride
sun-cleric-sun-touched-armor-strength-7357 sun-cleric-sun-warriors-guidance sun-cleric-sunbeams sun-cleric-sunburn
sun-cleric-sunslam-fulfills-every-tick-9148 sun-cleric-sunstorm sun-cleric-sunwell-visual-1440
sun-cleric-swift-justice sun-cleric-taking-vows sun-cleric-the-redeemer-ally-heal-9415 sun-cleric-unbreakable-focus
sun-cleric-valkyr-grip-dual-polearms sun-cleric-valkyr-grip-no-titan-grip-penalty-9006
sun-cleric-valkyr-grip-physical-penalty-5733 sun-cleric-valkyrs-grip-hit-chance sun-cleric-valkyrs-grip
sun-cleric-valorous-champion sun-cleric-vindicator sun-cleric-vow-of-dawn-bounces-once-per-ability-8764
sun-cleric-vow-of-dawn-chain-overhit-9207 sun-cleric-vow-of-dawn-continues
sun-cleric-vow-of-dawn-ignores-periodic-damage-9784 sun-cleric-vow-of-light-damage-taken sun-cleric-vow-of-light-heal
sun-cleric-vow-of-light-solo-heal-7210 sun-cleric-vow-of-light-taking-vows-9780
sun-cleric-vow-of-radiance-additional-amount-9974 sun-cleric-vow-of-radiance-radiance-heal-9135
sun-cleric-vow-of-valkyr-crit sun-cleric-vow-self-heal-single-proc sun-cleric-warmth-direct-heal-buff-9162
sun-cleric-warmth-full-health-ally-9162 sun-cleric-wrath-of-god sun-cleric-zealous
suncleric-7224-battle-cleric-sun-stride-cooldown sunken-temple-bloodkeeper-health-11440
survivalist-regen-buffs-not-food-or-drink talent-first-spec-chained-automatic-upload
talent-removal-with-legacy-gated-entry tamed-beast-whistle-pet-returns-after-dismount-9186
tamed-beast-whistle-replaces-pet-6924 tamed-non-beast-pet-can-be-abandoned
tanaris-serpentine-strange-zalashji-gossip-10902 tank-threat-audit-bloodmage tank-threat-audit-cultist
tank-threat-audit-felsworn tank-threat-audit-guardian tank-threat-audit-knightofxoroth tank-threat-audit-primalist
tank-threat-audit-reaper tank-threat-audit-starcaller tank-threat-audit-sun-cleric tank-threat-audit-templar
tank-threat-audit-venomancer tank-threat-audit-witchhunter templar-10163-holy-tempest-condemn-spread
templar-4325-tranquil-circle-player-duration templar-4439-divine-strikes templar-4449-zeal-fervor-exclusivity
templar-4783-righteous-tempest-oath-timing templar-4787-warrior-of-dawn-proc-rate
templar-5163-warrior-of-tyr-energy-generation templar-5517-lights-echo-proc-rate
templar-5715-sacred-swing-recently-parried templar-6733-warrior-of-tyr-training-dummy
templar-7309-graceful-fighter-parry templar-8357-sacred-swing-single-use templar-8358-testament-of-hope-copies
templar-8927-disciplined-blows-tooltip templar-8927-uthers-legacy-disciplined-blows templar-absolution
templar-aggramars-rage templar-argent-blade-flat-bonus-additive templar-argent-blade-killing-blow
templar-argent-blade-scourgebane templar-argent-knight templar-battle-hardened templar-bells-of-light
templar-blessed-padding templar-blessed-strikes templar-blessing-of-aggramar-blade-refresh-7806
templar-bursting-impact templar-call-of-the-monastery templar-calm-combatant templar-chivalric templar-combat-training
templar-condemnation templar-courage templar-crusader-passive-switch-4463 templar-deep-meditation templar-deep-secrets
templar-devotion-of-khazgoroth templar-divine-charge-keeps-mount-on-client-dismount-11239 templar-final-prayer
templar-finesse templar-focused templar-fury-of-aggramar templar-glory templar-grace-of-amanthul
templar-graceful-fighter templar-greater-gift-of-fervor-party-11162 templar-harmonic-disposition-flying-4779
templar-harmonic-disposition-single-aura-7331 templar-holy-constitution templar-holy-crusader templar-holy-edge
templar-holy-light templar-holy-upheaval templar-holy-warstaff templar-judgement-of-the-gods templar-judicator-passive
templar-justicar-of-the-light templar-keeping-the-oath-reckoning-keeps-oaths templar-liberty templar-lightkeeper
templar-lights-chosen templar-lights-ward templar-mark-of-aggramar templar-martial-paladin templar-martial-training
templar-martyr templar-might-native-level35-purchase-5513 templar-might-of-aggramar templar-norgannons-wrath
templar-oath-chain-refresh-9506 templar-oath-flow templar-oaths-coexist-rank-one templar-oaths-coexist
templar-oaths-share-chain-duration-9922 templar-one-punch-man templar-paladin-training templar-paragon
templar-pious-sweep templar-pious templar-profound-enlightenment templar-pure-focus templar-radiance
templar-radiant-blade templar-rituals-pulls-enemies-10352 templar-sacred-candle templar-sacred-style
templar-sacred-swing-rank2-6069 templar-scarlet-hammer-replaces-argent-blade templar-scarlet-judicator
templar-scourge-defense-training templar-scourgebane-level-10-damage templar-serendipity templar-solemn-soldier
templar-spiritual templar-sturdy templar-teachings-of-the-cathedral templar-templars-might templar-tenacious-defender
templar-testament-of-strength-charges-9291 templar-titanfall templar-titanstrike-oath-chain-sync
templar-tithe-alliance templar-tithe-horde templar-tithe-no-money templar-tithe-single-aura-7857
templar-transcending-strikes templar-tyrs-blessing templar-tyrs-guard templar-untainted-tooltip-9895
templar-upheaval-zealotry-absorbed-5999 templar-upheaval-zealotry-landed-5999
templar-uthers-legacy-procs-untainted-10273 temporary-replacement-action-button-saved-as-original-5469
temporary-replacement-barbarian-gurubashi-rapid-throw temporary-replacement-bloodmage-hemal-excision
temporary-replacement-bloodmage-hemostasis-blood-burst temporary-replacement-bloodmage-hemostasis-window-ended
temporary-replacement-bloodmage-transgression temporary-replacement-button-survives-relog
temporary-replacement-cultist-horrorbolt-volley temporary-replacement-guardian-ballad-of-the-conqueror
temporary-replacement-knight-of-xoroth-impcaller temporary-replacement-necromancer-virulency-infest
temporary-replacement-primalist-lithic-lance temporary-replacement-pyromancer-echo-of-nozdormu
temporary-replacement-ranger-dirty-fighter temporary-replacement-ranger-falconstrike
temporary-replacement-ranger-hookshot temporary-replacement-ranger-outmaneuver temporary-replacement-reaper-decimation
temporary-replacement-reaper-shudder-scythe temporary-replacement-runemaster-primordial-alteration
temporary-replacement-runemaster-warpdagger temporary-replacement-specialization-slot-active-swap
temporary-replacement-specialization-slot-round-trip temporary-replacement-sun-cleric-sun-ray
temporary-replacement-templar-divine-fury temporary-replacement-templar-scarlet-crusader
temporary-replacement-tinker-gear-grind temporary-replacement-venomancer-tunneler
temporary-replacement-venomancer-widows-kiss temporary-replacement-witch-hunter-purified-bola
temporary-replacement-xoroth-warbringer thermaplugg-can-be-taunted thrown-weapon-appearances-4001
tides-hollow-ghost-azuremyst-spirit-healer-7648 timeline-player-casts tinker-10403-nanobot-swarm-low-level-ally
tinker-7344-scrap-shot-bar-after-mechsuit tinker-aftermath-two-scrap-shots tinker-battle-turret-blowin-off-steam-11302
tinker-beacon-heals-cross-faction-party-9801 tinker-beacons-friendly-targets-4102 tinker-beacons-shared-charge-pool
tinker-blast-mine-detonation-neutral-target tinker-blast-mine-detonation-pushes-party-10513
tinker-blast-mine-explodes-when-destroyed tinker-blast-mine-level-12-damage-knockback-5868
tinker-blast-mine-low-level-damage-knockback-5759 tinker-blast-mine-no-contact-detonation-9155
tinker-blast-mine-remote-detonation-silent-3965 tinker-blast-mine-remote-detonation
tinker-blast-mine-remote-expiry-4029 tinker-bombastic-no-global-cooldown tinker-build-pets-die-at-zero-health
tinker-builds-damage-wailing-caverns-10275 tinker-class-rocket-bombardment-next-attack
tinker-clockwork-assistant-gnome-height tinker-clockwork-assistant-level-eight-4036
tinker-control-mechanical-defensive-4110 tinker-creator-now-summon-proc tinker-creator-now-two-devices-8001
tinker-duobombers-spread-10457 tinker-eureka-crit-proc tinker-explosive-devices-level-21-dungeon-9792
tinker-factory-spider-bomb-5787 tinker-factory-spider-bombs-spread-7079 tinker-firepot-drone-drops-along-path
tinker-firepot-oil-persists-5788 tinker-fix-flak-guns tinker-fix-nano-repair-tech
tinker-fix-pick-lock-lockpicking-skill tinker-fix-war-crimes tinker-gatling-gun-explosive-augmentation-proc-9417
tinker-gatling-gun-mechform-requirement-8109 tinker-gatling-weapon-5874 tinker-gazlowes-wisdom-remote-detonation
tinker-healing-radiator-single-heal-per-ally-11613 tinker-heals-repair-mechanical-pets tinker-heavy-spider-bomb-5787
tinker-incendiary-bullets-native-3121 tinker-mechanics-level10-gatling-gun-9060 tinker-mechano-bear-fights
tinker-mechsuit-4797 tinker-mechsuit-bar-4797 tinker-mechsuit-dungeon-5880 tinker-mechsuit-gatling-4797
tinker-mechsuit-gatling-level28-5743 tinker-mechsuit-laser-beam-explosive-splash-9408 tinker-mechsuit-potion-9293
tinker-mechsuit-scrap-shot-replacement-5777 tinker-normal-spider-bomb-5787 tinker-overcharge-shield-beacon-absorb
tinker-overcharged-not-stuck tinker-parachute-pack-bots-7926 tinker-pet-ability-effects-2 tinker-pet-ability-effects
tinker-pet-family-abilities tinker-pet-health-regeneration-6830 tinker-pet-passive-stance-7475
tinker-pet-spellbook-macro-5791 tinker-ranged-cast-times-4112 tinker-rebuilt-pet-keeps-cooldowns-10669
tinker-repair-shot-overcharges-full-beacon-10018 tinker-replenishment-beacon-buff-10101
tinker-restorative-beacon-cross-faction-party-9567 tinker-rocket-barrage-on-training-dummy-7077
tinker-rocket-boots-leap-8669 tinker-scalingbp-single-curve tinker-scrapmaw-talent-level-gate
tinker-scrapshielding-crit-shield-10800 tinker-self-heals-and-nanobots-no-combat-4083
tinker-sentry-turret-build-deconstruct-6638 tinker-sentry-turret-indicator-deconstruct-4100
tinker-sentry-turret-swaps-place-no-button tinker-sentry-turret-trainer-known-9563 tinker-shield-beacon-armor
tinker-sparked-and-ready-mid-cast-proc tinker-sparked-and-ready-proc-rate
tinker-spider-bomb-and-firepot-drone-reach-target tinker-spider-bomb-firepot-drone-owner-9511
tinker-stim-augmentation-heals-with-gun-only-10720 tinker-technician tinker-tracer-early-stop-7959
tinker-tracer-explodes-at-extended-expiry-7074 tinker-tracer-five-stack-7959 tinker-two-stand-ins-stay-silent
tinker-upgrade-grenade-turret-9951 tinker-w1-beacon-charge-restore tinker-w1-bomb-squad-fire-power
tinker-w1-cooldown-modifiers tinker-w1-duobombers-extra-bomb tinker-w1-firearms-scopes tinker-w1-function-over-form
tinker-w1-kinetic-shield tinker-w1-nanobot-upgrade tinker-w1-slam-the-cogs tinker-w1-sticky-bomb-explosions
tinker-w1-tank-buster-armor tinker-w2-big-guns-attack-power tinker-w2-bomb-toss-crit tinker-w2-field-medic-crit
tinker-w2-kinetic-shield tinker-w2-mechsuit-combustion tinker-w2-med-pack-healing tinker-w2-nanobot-reconstruction
tinker-w2-power-modules tinker-w2-repair-scrap-shot tinker-w2-sticky-bomb-cooldowns tinker-w3-macro-gravity-zone
tinker-w3-mechanical-synergy-damage tinker-w3-mechsuit-effectiveness tinker-w3-refined-gunpowder
tinker-w3-stat-passives tinker-w3-summon-health-aura tinker-w4-bomb-builder tinker-w4-improved-emergency-heal
tinker-w4-mana-capacitors tinker-w4-mechanical-enhancements tinker-w4-medpack-and-beacon-modifiers
tinker-w4-stim-shots tinker-w5-crit-modifiers tinker-w5-efficiency-power-cost tinker-w5-skewer-mark
tinker-zap-full-health-target-11299 tinker-ziggi-revitalise-level-and-spell-power-10819
tiraxis-undercity-open-floor-8351 torch-of-retribution-kalaran-dialogue-9913 training-books
twilights-run-ghost-silithus-spirit-healer-7648 ubrs-emberseer-altar-witch-hunter-5836
ungoro-slithering-scar-ghost-ungoro-graveyard-11977 ungoro-small-thorium-vein-ground-10631
vanity-aura-survives-transform-refresh-9463 venomancer-4022-burrow-uproot-button venomancer-4247-venom-recast-no-stack
venomancer-5321-venom-bolt-repeat-damage venomancer-5350-widows-kiss-trigger-brood-mark
venomancer-5355-fury-of-anub-rekhan-survives-shapeshift venomancer-5374-carapace-crash-scarab-summon
venomancer-5378-carapace-crash-slimy-stingers-multi-target venomancer-5427-sea-serpent-form-exclusivity
venomancer-5546-charm-of-warding-heals venomancer-5548-slimy-stingers-puddle-per-target
venomancer-5902-blight-venom-ticks venomancer-6199-widows-kiss-adds-brood-mark venomancer-6980-rotpriest-crit-damage
venomancer-7280-spindlebind-cone-behind venomancer-7525-fury-of-anub-rekhan-spider-max-energy
venomancer-7591-protraction-weaver-form venomancer-7767-tome-of-ahnkahet-costless-spells
venomancer-9651-hivebreak-slimy-stingers venomancer-acid-bolt-natural-weapons
venomancer-alkahest-extends-shadras-prayer-healing-11095 venomancer-antidote-relentless
venomancer-barbed-stinger-recast venomancer-blight-antidote-curse-dispel venomancer-boding-dread-fury-of-shadra
venomancer-brood-and-dot-modifiers venomancer-brood-trap-egg-display venomancer-burrow-model-hides-weapons
venomancer-celerity-speed-does-not-stack-8723 venomancer-charm-of-warding-hit-stacks-9721
venomancer-chitin-fungal-modifiers venomancer-chitinous-spikes-acquisition-2920 venomancer-cooldown-modifiers
venomancer-cost-and-cast-time-mods venomancer-ealdir-disguise-survives-forms-9383
venomancer-emerald-veil-rank-level-stream-4582 venomancer-envenomed-weapons-proc-chance
venomancer-exposed-flesh-icd-5796 venomancer-fangbinder-potent-expulsion venomancer-fel-cloak
venomancer-fix-book-of-shadra venomancer-fix-empowered-exoskeleton venomancer-fix-fungal-allies
venomancer-fix-pheromones venomancer-fix-rapid-injection venomancer-fix-stinging-chitin venomancer-fix-wasp-form
venomancer-form-excluded-spells venomancer-forms-keep-action-bar venomancer-fortitude-first-spec-save-8793
venomancer-fortitude-switch-chained-expulsion-8716 venomancer-fungal-link-party-haste-rot
venomancer-fungarian-follows-new-target venomancer-fungarian-model venomancer-healing-modifiers
venomancer-mana-passives venomancer-mount-cancels-beetle-and-spider-6281 venomancer-mycelial-ring-45s-cooldown-11933
venomancer-nature-against-nature-rotting-sores venomancer-passive-spell-modifiers venomancer-poison-damage-and-crit
venomancer-poisoning-the-world-credit-5885 venomancer-poisonous-corrosion venomancer-rage-and-stat-auras
venomancer-ritualistic-mana-refund-9349 venomancer-rot-lich-ignores-mushroom-explosions
venomancer-rotpriest-venom-cultist venomancer-seance-widow-ring-modifiers venomancer-shadra-passives
venomancer-shadras-lair-blocks-targeting-8348 venomancer-skitter-three-use-cooldown-4014
venomancer-skulk-ends-with-spider-form venomancer-spider-form-weapon-swap-damage-8864 venomancer-spider-lord-model
venomancer-spiderling-venoms-do-not-reproduce-brood-lord-6249 venomancer-stat-passives venomancer-toxic-stride
venomancer-unbreakable-empowering-pheromones venomancer-venom-fanatic-serpents-fang venomancer-venom-modifiers
venomancer-venomwing-casting-9561-9851 venomancer-venomwing-slow-fall-6498
venomancer-venoshroom-model-and-ring-placement venomancer-versatile-and-deadly venomancer-vile-fury-genesis-chitin
venomancer-weaver-form-polymorph-immunity-11699 venomancer-weaver-form-relog-10514 venomancer-web-wrap-cocoon
venomancer-widows-kiss-brood-gain-level12-5905 venomancer-widows-kiss-stays-learned
venomancer-wilting-away-glory-to-shadra venomancer-withering-venom-acquisition-3190
venture-co-compact-harvest-reaper-summon-11120 verog-necromancer-minion-kills-summon-11155 vigil-moon
voodoo-bonemaker-ground-10926 wardrobe-cosmetic-cancel-5482 wardrobe-cosmetics wardrobe-incarnations-forms-and-demons
wardrobe-unchanged-active-slots-11003 westfall-sally-vernal-sit-pose-9149 who-custom-classes who-hides-bots
who-lists-bots wildcard-ancient-war-display-6778 wildcard-barrage-overload-6882 wildcard-bear-form-retains-rage-6575
wildcard-bloodbath-physical-proc-6814 wildcard-boss-marks wildcard-burst-of-thorns-11497 wildcard-card-drops
wildcard-cat-form-retains-energy-6926 wildcard-character-power-native-rage-control wildcard-consecrated-weapon-7367
wildcard-corrupted-bear-form-6815 wildcard-corrupted-blade-avoided-attacks-6469
wildcard-corrupted-blade-lethal-gloomblade-6469 wildcard-corrupted-blade-lethal-sinister-strike-6469
wildcard-corrupted-blade-native-spread-6469 wildcard-cremation-all-dots-6791 wildcard-cremation-consumption-6791
wildcard-cursed-effigy-summon-7232 wildcard-dark-intent-6280 wildcard-deconstruct-spellpower-7444
wildcard-draconic-aspect-display-11081 wildcard-dreadnaught-slam-variants-9372 wildcard-elemental-blast-secondary-6782
wildcard-energy-bolt-silas-cards-6272 wildcard-enslaved-darkhound-energy-ability-8291
wildcard-explosive-charges-lava-lash-6818 wildcard-feral-charge-mangle-form-abilities-6675-6676
wildcard-firefall-damage-6785 wildcard-firestorm-tornado-11061 wildcard-first-login-state
wildcard-flame-throwing-range-6955 wildcard-form-eligibility-6451 wildcard-frost-spree-damage-7325
wildcard-frostchaser-after-dodge-6327 wildcard-frostfall-stars-11054 wildcard-frozen-slam-damage-8774
wildcard-guardian-of-ancient-kings-cooldowns-10606 wildcard-guardian-of-ancient-kings-model-10606
wildcard-hero-abandon-loaded-6581 wildcard-hero-abandon-loading-6581 wildcard-hero-rank-trainer-dbc-level-6922
wildcard-hero-tames-a-beast wildcard-hero-trains-companion-ranks-6923 wildcard-hero-trains-ranks
wildcard-hero-victorious-needs-victory-rush wildcard-hot-hands-crit-streak-6794
wildcard-imposing-combo-divine-storm-10361 wildcard-improved-consecration-slow-burst-10366
wildcard-judgement-three-hammers-proc-9381 wildcard-level-rolls wildcard-lich-form-model-10609
wildcard-march-of-the-dead-explodes-10616 wildcard-mass-entanglement-no-reroot-7224 wildcard-nether-portal-demons-9806
wildcard-obliterating-aether-spends-runes wildcard-path-of-duality-stats-7029
wildcard-path-of-intelligence-spell-power-6690 wildcard-plaguebringer-diseases-11071 wildcard-power-overwhelming-6881
wildcard-prestige wildcard-rapid-rolling wildcard-relentless-reflexes-finisher-stacks-6956
wildcard-righteous-vengeance-proc-scope wildcard-roll-the-bones-random-enhancement-9145
wildcard-runic-hurricane-five-strikes-6471 wildcard-scroll-rewards wildcard-seal-of-arcane-wrath-10602
wildcard-seal-of-ebon-vengeance-10354 wildcard-seal-of-fervor-6283 wildcard-shadowfall-damage-7231
wildcard-sinister-strike-cost-with-relentless-strikes wildcard-skill-card-packs wildcard-skill-card-rolls
wildcard-skill-card-store wildcard-solar-strike-five-points-6806 wildcard-specialization-cache
wildcard-specializations wildcard-starting-choice wildcard-stat-path wildcard-store-missing-card-items-10498
wildcard-tinker-noise-box-summon-7214 wildcard-titans-grip-staff-shield-6817
wildcard-tools-of-war-martial-crescendo-7059 wildcard-unlearn-action-bars wildcard-unstable-evocation-6269
wildcard-war-golem-summon-absorb-10622 wildcard-zulian-guardian-attack-9374
wildcard-zulian-guardian-joins-spell-target-9374 wisdomball-blackrock-depths-instant wisdomball-gnomeregan-quests
wisdomball-quest-eligibility wisdomball-ragefire-chasm-quests wisdomball-razorfen-kraul-quests
wisdomball-zul-farrak-uldaman-quests witch-doctor-dark-idol-summons-totem-11995
witch-hunter-4697-noctis-blade-heal-ratio witch-hunter-4762-boltslinger-darkslayer-move-cast
witch-hunter-5357-shadow-claw-chain-damage witch-hunter-5807-desecrate-shadowstorm
witch-hunter-9492-desecrate-shadowstorm-on-miss witch-hunter-agility-ap-native-3896 witch-hunter-alchemical-research
witch-hunter-anguish-darkflock witch-hunter-arbalest-mastery-positive-3935 witch-hunter-arbalist
witch-hunter-black-guard-march witch-hunter-black-knight-spec-tree witch-hunter-brooding-hatred
witch-hunter-bulwark-of-darkness witch-hunter-burrow-bolt-pull witch-hunter-calm-under-pressure
witch-hunter-caltrops-cross-faction-party-4968 witch-hunter-chains-of-darkness
witch-hunter-channels-break-on-other-abilities witch-hunter-combat-training witch-hunter-contract-killing
witch-hunter-crossbow-expert witch-hunter-crossbow-frenzy witch-hunter-dark-barrier witch-hunter-dark-chivalry
witch-hunter-dark-mind witch-hunter-dark-power witch-hunter-dark-ranger witch-hunter-dark-souls
witch-hunter-darkflock-not-channeled witch-hunter-darkflock-scaling witch-hunter-darkrider
witch-hunter-darkslayer-client-cast-time-11409 witch-hunter-day-hunter-haste witch-hunter-day-hunter-uptime
witch-hunter-dead-and-gone witch-hunter-deadeye-ranged-rage-scales-7290 witch-hunter-deal-with-devil-quickdraw-2192
witch-hunter-death-trap witch-hunter-decimate-hounds witch-hunter-destroyer-of-evil-raven-hill-variants-11399
witch-hunter-destroyer-of-evil-shadow-brand-4388 witch-hunter-dusk-knight witch-hunter-duskwood-renegade
witch-hunter-edicts-exclusive witch-hunter-enchanted-bolts witch-hunter-evil-never-sleeps-hunt
witch-hunter-feast-talons-darkflock-four witch-hunter-feast-talons-darkflock
witch-hunter-feast-talons-manual-call-3940 witch-hunter-flames-of-sin-auto-attack
witch-hunter-flames-of-sin-copy-contract witch-hunter-flexible-fighter witch-hunter-follow-the-edict
witch-hunter-greater-knights-edict-players-only-4733 witch-hunter-guardbreaker witch-hunter-hail-of-gunfire
witch-hunter-heartless witch-hunter-houndfeeder witch-hunter-houndmasters-call-scaling
witch-hunter-infiltrate-cancel-4777 witch-hunter-inquisition-saber-slash-7194 witch-hunter-inquisitors-trap
witch-hunter-just-a-sip witch-hunter-lesser-shadowhound-call witch-hunter-lesser-shadowhound-damage-scaling
witch-hunter-lethal-pursuit-hound-stacks witch-hunter-lethal-pursuit witch-hunter-lokseys-journal
witch-hunter-low-dawn witch-hunter-march-keeps-shadow-brand-ticking-9865 witch-hunter-mechanized-crossbows
witch-hunter-my-trusty-arbalest witch-hunter-night-hunter-uptime witch-hunter-night-stalker
witch-hunter-nights-watch-stagger-9018 witch-hunter-no-regrets witch-hunter-noctis-blade-heal
witch-hunter-noctis-blade-scaled-heal witch-hunter-one-handed-mace-proficiency-11111 witch-hunter-one-shot
witch-hunter-plagueland-survivalist witch-hunter-protector-of-darkshire witch-hunter-pure-agony
witch-hunter-rampaging-hounds-shadow-rage-6363 witch-hunter-rampaging-owned-hounds-6021 witch-hunter-rapid-reload
witch-hunter-rapid witch-hunter-raven-hill-dawn-knight-variants-6799 witch-hunter-rearmament-resets-traps
witch-hunter-rearmament-spellbook-3936 witch-hunter-refined-combatant witch-hunter-regenerative-elixirs
witch-hunter-relentless witch-hunter-reload witch-hunter-resourceful-pursuit witch-hunter-scarlet-inquisitor
witch-hunter-secret-society witch-hunter-shadow-order witch-hunter-shadow-rage-crit
witch-hunter-shadow-rage-damage-stacks-3939 witch-hunter-shadow-rage-unleashed-hounds
witch-hunter-shadow-trap-radius-3915 witch-hunter-shadow-trap-unattackable-pvp-9947
witch-hunter-shadowhound-ability-scaling witch-hunter-shadowhound-aoe-avoidance-7362
witch-hunter-shadowhound-damage-scaling witch-hunter-shadowhound-display-4962
witch-hunter-shadowhound-family-abilities witch-hunter-shadowhound-incarnations-5809
witch-hunter-shadowhound-native-attribution-6023 witch-hunter-shadowhound-owner-crit
witch-hunter-shadowhound-pve-power witch-hunter-silver-bolts witch-hunter-silver-bullets witch-hunter-sin-eater
witch-hunter-sinner witch-hunter-sixfold-shot-transform witch-hunter-sixfold-spellbook-2912 witch-hunter-slayer
witch-hunter-smoke-grenade-boundary-3943 witch-hunter-smoke-grenade-keeps-threat-online-9837
witch-hunter-smoke-grenade-trickster-3943 witch-hunter-three-sevens witch-hunter-torch-the-wicked-no-refresh
witch-hunter-torchlight-consumes-stacks-3934 witch-hunter-torchlight-grants-flames
witch-hunter-tormenting-the-tormented witch-hunter-trap-card witch-hunter-trap-launcher-native-range-6359
witch-hunter-trap-launcher-silent-6927 witch-hunter-trapper witch-hunter-trickster
witch-hunter-twilight-frenzy-mount-3779 witch-hunter-unbroken-relog-11503 witch-hunter-unleash-hounds-selection-5801
witch-hunter-vampiric-tonic-heal witch-hunter-vault-leap-6929 witch-hunter-vishas-memoir
witch-hunter-whistle-dead-hound-7443 witchdoctor-4101-viper-ward-replacement
witchdoctor-4103-fools-play-clone-combat-stats witchdoctor-4109-cursed-effigy-crit-immunity
witchdoctor-6019-slither-pacify-cancel witchdoctor-amphibimorph-blessings witchdoctor-arcane-brew
witchdoctor-audit-1891-spirit-link-idol-redistribution witchdoctor-berserking-voodoo
witchdoctor-big-bad-voodoo-ally-aura-7400 witchdoctor-big-bad-voodoo-vfx-7788
witchdoctor-bwonsamdis-edge-eclipse-splash witchdoctor-call-of-sseratus-true-spirit
witchdoctor-cauldron-area-aura-raid witchdoctor-cauldron-effectiveness-spellmods
witchdoctor-cauldron-utility-spellmods witchdoctor-dark-incantation-absorbed-target-4169
witchdoctor-dark-incantation-high-rank-4169 witchdoctor-dark-incantation-mixed-targets-4169
witchdoctor-dark-incantation-three-dummies-4169 witchdoctor-dark-incantation-three-mobs-4169
witchdoctor-dark-incantation-two-targets-4169 witchdoctor-dark-incantation-untalented-4169
witchdoctor-death-draught-feign-death witchdoctor-doctor-of-the-jungle-and-jungle-secrets
witchdoctor-eye-kimbul-one-percent-stacks-4093 witchdoctor-eye-kimbul-proc-crit-7388
witchdoctor-eye-kimbul-ranged-auto-crit-6979 witchdoctor-fix-934-amphibimorph-pvp-clauses witchdoctor-fix-jungle-booms
witchdoctor-fix-overflowing-juju-shadowflare witchdoctor-fix-puppeteers-grasp-transform
witchdoctor-fix-spirit-striker-voodoo-fire-proc witchdoctor-flat-percent-self-passives
witchdoctor-fools-play-and-marionette witchdoctor-healing-ward-spirit-idol-ticks
witchdoctor-hex-castable-during-umbral-glaive-7389 witchdoctor-hex-of-malice-periodic-crit
witchdoctor-hexing-effigy-scale-7793 witchdoctor-jinx-family-modifiers witchdoctor-lethargy-jinx-companion-effects
witchdoctor-loas-blessing-full-health-10665 witchdoctor-malice-modifiers
witchdoctor-mass-allcure-forgotten-on-prestige-9931 witchdoctor-mimic-ward-neutral-targets witchdoctor-mirage-likeness
witchdoctor-mirage-pvp-1719 witchdoctor-mojo-cauldron-display-4939 witchdoctor-nuke-damage-cast-speed-spellmods
witchdoctor-percent-effectiveness-passives witchdoctor-potent-mixes-native-known-entries-6371
witchdoctor-raid-buff-secondary-clauses witchdoctor-ranged-slot-cast-time-6973
witchdoctor-reclamation-castable-during-volley-6972 witchdoctor-reclamation-client-cast-time-6973
witchdoctor-seeker-hastened-cost-cooldown witchdoctor-self-stat-percentage witchdoctor-senjin-presence-two-brews-5718
witchdoctor-serpent-ward-totem-bar-10802 witchdoctor-shadowhunting-first-spec-chained-upload-8704
witchdoctor-shadowhunting-first-spec-single-grant witchdoctor-soul-marionette-clone-appearance
witchdoctor-spirit-eclipse-keeps-spirits witchdoctor-spirit-glaive-cone-8914
witchdoctor-spirit-glaive-shadow-resistance witchdoctor-spirit-link-idol-link-visual-7564
witchdoctor-spirit-stack-orbs witchdoctor-spirit-volley-reclamation-rank-spam
witchdoctor-spirit-volley-revert-no-toast witchdoctor-spirit-volley witchdoctor-splash-ingredient-native-routes-6294
witchdoctor-stat-percent-conversions witchdoctor-true-spirit-spirit-gain-6981
witchdoctor-umbral-glaive-rank-guard-5761 witchdoctor-umbral-glaive witchdoctor-voljin-voodoo-amounts
witchdoctor-voodoo-cauldron-display-4457 witchdoctor-voodoo-hunger-and-malefic-arrow-cooldown
witchdoctor-ward-cross-faction-party-1719 witchdoctor-ward-duration-modifiers witchdoctor-wuju-reclamation-spellmods
witchhunter-nights-watch-stagger-10064 witchhunter-raven-hill-replacement-expiry-4391
witchhunter-shadowhound-mount-dismount-hp-9038 woodcutting-no-dun-morogh-tree-in-searing-gorge-10496
world-antonio-perelli-stops-for-vendor-10525 world-creature-fierce-blow-generic
worldforged-abandoned-boots-ground-7650 worldforged-accurate-endeavors-ground-10155
worldforged-anchorfoot-greaves-hinterlands-ground-9596 worldforged-ancient-wagon-wheel-once-9228
worldforged-azure-focusing-staff-box-7699 worldforged-biggs-spare-equipment-ground-11725
worldforged-blaze-runners-ungoro-ground-10545 worldforged-bleakfang-handwraps-browman-mill-floor-10394
worldforged-blight-bomber-marris-stead-floor-10389 worldforged-bloodied-axe-mystic-scroll-9764
worldforged-bloodscorn-kris-floor-1457 worldforged-bloody-wedding-ring-silithus-9496
worldforged-boulder-greaves-ground-11310 worldforged-bramble-shield-ground-9686
worldforged-brambleblade-cave-floor-11395 worldforged-breastplate-current-waterwheel-11333
worldforged-burning-blade-ritual-knife-altar-top-11242 worldforged-butchery-blade-authored-spot-9373
worldforged-catacombs-torch-crypt-floor-8806 worldforged-ceremonial-mace-authored-spot-9989
worldforged-champion-band-durotar-tower-9075 worldforged-charred-signet-burning-steppes-floor-10118
worldforged-chipped-sentinel-blade-cave-8501 worldforged-claw-scarred-mail-cave-9275
worldforged-contraband-magician-rod-ground-7706 worldforged-cord-of-living-vines-ground-10694
worldforged-cracked-bow-floor-10940 worldforged-crater-silk-drape-once-10834
worldforged-crimson-dragonscale-grim-batol-8822 worldforged-cryptfiend-fang-tunnel-8112
worldforged-dalaran-mage-garb-chest-floor-11261 worldforged-damp-ring-pond-10738 worldforged-dark-soul-campfire-10782
worldforged-deadtooth-ground-11276 worldforged-decayed-sharpshot-behind-manor-9200
worldforged-defias-cowl-crystal-lake-8871 worldforged-defias-night-blade-house-10814
worldforged-defias-shanker-once-8545 worldforged-demon-kickers-ground-11652 worldforged-drape-of-the-lost-ground-11358
worldforged-dunemaul-crate-ground-11612 worldforged-dusty-hat-barn-floor-10835
worldforged-dwarven-demolition-kit-stair-tread-10523 worldforged-dwarven-sandals-ground-7875
worldforged-emerald-shard-ground-8761 worldforged-eroded-pit-fighter-knuckles-ground-9671
worldforged-eroded-sigil-stone-mausoleum-10974 worldforged-eroded-sigil-stone-size-9041
worldforged-eye-of-twilight-height-7704 worldforged-fel-infused-band-crater-ground-11356
worldforged-firemane-effigy-den-of-flame-floor-11119 worldforged-fishermans-last-wish-authored-spot-10684
worldforged-fishers-misfortune-ground-11370 worldforged-floodworn-shoulderguards-ground-9706
worldforged-folded-cloak-hinterlands-ground-8721 worldforged-foremans-lightcap-floor-7844
worldforged-forgotten-warrior-pauldrons-ground-10964 worldforged-ghost-thread-shroud-ground-10535
worldforged-gloves-of-patience-ground-11231 worldforged-goblin-cache-tanaris-on-ground-10887
worldforged-goblin-plant-slicer-floor-10947 worldforged-heartwood-cleaver-ground-1462
worldforged-honor-blade-ground-9386 worldforged-hunters-lockbox-ground-10903 worldforged-icon-of-blood-ground-9680
worldforged-idol-valley-of-trials-6485 worldforged-kalai-jewel-ground-7799 worldforged-kixxle-potion-pickup-look-8730
worldforged-kul-tiras-armplates-keep-floor-9365 worldforged-kumisha-supply-chest-floor-10939
worldforged-kurzen-madness-blade-ground-11037 worldforged-lava-hardened-rock-ground-10497
worldforged-lodestone-ground-6061 worldforged-loop-of-the-sly-rogue-house-floor-8603
worldforged-lordamere-cuffs-once-11466 worldforged-lost-adventurers-ring-troll-cave-11419
worldforged-lost-sack-on-shadowglen-bench-8770 worldforged-lost-shipment-freewind-gloves-ground-11607
worldforged-mantle-valley-of-trials-9179 worldforged-maraudine-gloves-ground-6544
worldforged-minds-eye-fragment-cave-10717 worldforged-mokrash-circlet-lair-10536
worldforged-muddy-shoulderpad-loch-modan-ground-9717 worldforged-nethergarde-mining-cap-floor-10943
worldforged-old-defias-gun-schoolhouse-9107 worldforged-old-insignia-crusader-outpost-9185
worldforged-owlbeast-pantaloons-crate-ground-11360 worldforged-patched-verdant-cloak-ground-9102
worldforged-peon-motivator-mine-9085 worldforged-pips-rad-stone-ground-11277
worldforged-plague-fiend-chain-tower-wall-11138 worldforged-precious-ring-no-valley-of-trials-duplicate-8583
worldforged-premium-banana-spirit-den-8601 worldforged-prestige-reset-5738
worldforged-pylon-charged-staff-ground-10983 worldforged-quelthalas-aegis-lodge-floor-11524
worldforged-quilbow-crate-9337 worldforged-ravencrest-signet-ground-7796
worldforged-ravine-sack-no-barrens-duplicate-11727 worldforged-rays-farmhand-floor-7843
worldforged-red-metal-pauldrons-ground-8740 worldforged-regenerating-provisions-stand-cancels-11552
worldforged-reported-floating-pickups-on-ground worldforged-reported-pickups-on-ground
worldforged-resonite-band-boulderslide-rock-11136 worldforged-ring-of-embered-thought-floor-10953
worldforged-ring-of-flame-ungoro-ground-9534 worldforged-ring-of-memorial-not-in-elwynn-8600
worldforged-ring-sunken-courier-hinterlands-ground-9601 worldforged-ringos-star-cave-floor-11226
worldforged-riverheart-crest-stranglethorn-ground-9760 worldforged-rough-weathered-ring-7761
worldforged-runaway-tunic-3238 worldforged-salvaged-cannon-ground-9128 worldforged-scorpionscale-mantle-ground-11255
worldforged-scourge-cloak-ground-8741 worldforged-seamstress-scissors-feralas-tent-11110
worldforged-shadowpounce-cowl-wall-11362 worldforged-shiv-of-warm-greetings-ground-11036
worldforged-shockzips-saw-blade-ground-10976 worldforged-shoulderguards-zin-malor-7794
worldforged-silky-spaulders-mushroom-den-10504 worldforged-skull-ring-durotar-ground-9334
worldforged-slayers-claymore-ground-9151 worldforged-snowpeak-claymore-cave-floor-11141
worldforged-spare-bag-darkshire-fountain-8853 worldforged-special-seashell-lifeboat-10417
worldforged-spellpiercing-cloak-ground-10603 worldforged-steel-helmet-ungoro-ground-10627
worldforged-stoneflow-handwraps-position-4147 worldforged-string-of-ears-hut-floor-9339
worldforged-stuck-sword-skull-rock-floor-6958 worldforged-sturdy-flora-darkshore-ground-10197
worldforged-sturdy-helm-arathi-observed-11112 worldforged-thelsamar-bow-ground-8729
worldforged-thunder-hide-tailspike-ground-4810 worldforged-thunderwalk-breastplate-ground-9166
worldforged-tickler-cave-floor-10816 worldforged-tiki-shield-island-11516 worldforged-travel-sack-items-10029
worldforged-two-handed-axe-ground-11739 worldforged-undying-eye-skull-top-11058 worldforged-venture-boots-tower-9299
worldforged-vintners-wristguards-cellar-floor-10936 worldforged-volkmar-rod-house-floor-10625
worldforged-voodoo-kilt-shore-9322 worldforged-wailing-sash-chapel-9296 worldforged-wailing-talisman-winterspring-6508
worldforged-witchdoctor-mixing-gloves-kurzen-cave-11425 worldforged-withered-trollkin-cache-7708
worldforged-woodpaw-greatblade-ground-11603 xoroth-annihilation-skill-line-tab-7465
xoroth-drag-through-hell-range-9597 xoroth-flay-npc-loot-6537 xoroth-flay-player-body-6536-6537
xoroth-flay-released-corpse-6536-6537 xoroth-shieldgore-client-ranks-6719
zandalar-paragon-quests-coa-gear-families-8082 zevrim-ascension-sacrifice-altar-11764
zevrim-sacrifice-spares-tank-healer-duo
```

## Rule `level-cap` (95)

A fixture is above level 60 (an omitted level means 80). Bronzebeard runs MaxPlayerLevel = 60, so the fixture level is invalid. Decision: D-022, D-024.

```
arena-rated-solo-queue-1v1-7398 arena-rated-solo-queue-2v2-7398 ascension-reward-items
black-temple-najentus-spine-hurl-6667 blackpaw-gnoll-flee-336 blackpaw-scavenger-flee-336
book-of-artisans-reached-ranks challenges-refusal-wording classic-armor-constant clock-cast-remaining-mid-cast
clock-cooldown-long-wait clock-equip-proc-cooldown-long-wait clock-global-cooldown-mid-gcd clock-melee-swings-30s
clock-periodic-ticks-30s clock-proc-cooldown-long-wait coa-tree-of-life-form-amount-owner
construct-globule-health-modifier-8392 convenience-flight-masters-whistle
creature-corpse-falls-after-parabolic-knockback-7345 cross-faction-battleground-1452
elwynn-trees-stand-in-the-treeline ember-blast-radius-6777 ethereal-tool-dispenser-6627 fleeing-low-health-speed
flight-masters-whistle-cooldown-7253 frostbolt gameplay-fixture-npc-spell-hit-bonus groot-coin-exchange-off-by-default
hero-call-board-high-risk hero-call-board-outlaw high-risk-restored-at-login-after-battleground ignis-scorch-slag-pot
item-elizas-pendant-gravechill-proc item-enchanted-straw-appendage-proc-9602 item-frostsaber-halberd-proc-9909
kaelthas-phoenix-burn-6781 landslide-gigantic-boulder-split-damage-7577 learned-mount-riding-speed
lfg-return-mount-stays-grounded liquid-pyrite-expiry lumber-axe-on-taking-the-trade maraudon-noxxion-spawns
mercenary-arena-team-faction mercenary-battleground-team-faction mercenary-war-mode-battleground
mercenary-wintergrasp-team-faction molten-core-pull-knockback-immunity moonstalker-database-matriarch-two-runts-4348
moonstalker-runt-owner-death-4347 moonstalker-two-prespawned-runts-4348 mount-flight-only-where-flying-is-allowed
mulgore-caravan-pack-kodo muru-entropius-summon-8683 paladin-seal-of-vengeance-proc-6166 pale-reach-crow-appearance
pale-reach-keep-corridor path-to-ascension-arena-solo-queue-tutorial portable-gadgets proc-chance-script-rolled-auras
profession-upgrade-kit-recipes quest-everything-will-be-alright-chain-8183 raid-final-boss-lfg-completion-8402
reborn-dark-apotheosis-passives-6246 reborn-mystic-cauterize reborn-mystic-glyph-of-life-tap-dark-pact
reborn-mystic-heavy-thunder reborn-mystic-seed-of-life reborn-mystic-shadow-mastery-crit
reborn-mystic-shield-masters-resolve shared-named-quest-group-change shared-named-quest-targets
shared-named-quest-unmarked-loot skinpeeler-shadra-hunger-group skinpeeler-shadra-hunger-states
stick-on-a-carrot-level-70 swift-flight-form-flying-areas talent-and-items
tier-set-7238-mythical-discharge-in-combat-only twin-emperors-bond-8681 utgarde-pinnacle-stasis-generator
war-games-private-arena warcraft-reborn-improved-revenge-8370 wardrobe-cosmetic-kept-through-shapeshift
wardrobe-incarnation-spell-overlays-8325 warsong-peon-low-health-flee-4364 wildcard-mount-any-known-mount-9109
wildcard-mount-cast-times-4600 wisdomball-dungeon-quests wisdomball-scarlet-monastery-race-gate-8258
wisdomball-thunderbrew-recipe-faction-7940 witch-hill-information-credit wood-trades-recipes-learned-with-the-skill
woodworking-refine-sawmill zf-st-boss-mana-7380
```

## Group `coa-xp-rates` (13)

Pins the CoA PR #4128 XP rates (Rate.XP.Global 0.9295, Kill 1.0909, Elite 1.44, DungeonElite 2.175), the Vanilla 1.12 XP table (23200 XP at level 20) or player-chosen .xp rates. Bronzebeard runs the stock 3.3.5 table with every XP rate 1 (elite 2) and no player rate choice; proven by bb-A09-xp-rates-x1. Decision: A09 owner default (amends D-021).

| Scenario | Why |
|---|---|
| `artisan-guild-xp-control-5264` | index=5 \| action=assert \| label=assert \| metric=next_level_xp \| actual=20800 \| expected_equals=23200 |
| `dynamic-xp-allowed-rates` | index=8 \| action=assert \| label=.xp 3 triples the award \| metric=xp \| actual=1 \| expected_equals=3 |
| `lonely-artisan-craft-xp-5264` | index=6 \| action=assert \| label=assert \| metric=next_level_xp \| actual=20800 \| expected_equals=23200 |
| `profession-xp` | index=1 \| action=assert \| label=assert \| metric=next_level_xp \| actual=20800 \| expected_equals=23200 |
| `profession-xp-global` | index=1 \| action=assert \| label=assert \| metric=next_level_xp \| actual=20800 \| expected_equals=23200 |
| `profession-xp-woodworking-woodcutting-11316` | index=1 \| action=assert \| label=assert \| metric=next_level_xp \| actual=20800 \| expected_equals=23200 |
| `redridge-rare-elite-xp` | index=16 \| action=assert \| label=Boulderheart is a rare elite and awards elite kill experience \| metric=xp \| actual=2 \| expected_min=1.4099999999999999 \| expected_max=1.46 |
| `test-zone-bonus-command` | index=5 \| action=assert \| label=Elwynn Forest before .testzone add \| metric=xp \| actual=145 \| expected_equals=146 |
| `test-zone-bonus-profession-xp` | index=6 \| action=assert \| label=Mining XP outside a test zone \| metric=xp \| actual=184 \| expected_equals=190 |
| `test-zone-bonus-westfall` | index=5 \| action=assert \| label=Westfall is not a test zone by default \| metric=xp \| actual=145 \| expected_equals=146 |
| `westfall-rare-elite-xp` | index=14 \| action=assert \| label=Foe Reaper 4000 is a rare elite and awards elite kill experience \| metric=xp \| actual=2 \| expected_min=1.4099999999999999 \| expected_max=1.46 |
| `xp-ascension-dungeon-elite-rate` | index=13 \| action=assert \| label=Dungeon elite kill uses Rate.XP.DungeonElite \| metric=xp \| actual=290 \| expected_equals=319 |
| `xp-ascension-rates` | index=7 \| action=assert \| label=Normal kill awards the Ascension kill rate \| metric=xp \| actual=145 \| expected_equals=146 |

## Group `config-prerequisite` (22)

The contract requires module settings the Bronzebeard configuration does not use (test-only drop rates, 100 % loss chances, an hourly token cap, a feature Bronzebeard turns off). Verify it in a focused run with a configuration that has the documented values. Decision: verification.md documented prerequisite; Bronzebeard config D-024.

| Scenario | Why |
|---|---|
| `bazaar-tokens-hourly-cap` | needs CoA.BazaarTokens.HourlyCap.Amount = 1250 (Bronzebeard: 0) |
| `bb-c01-callboard-rotation-quests` | needs HeroCallBoard.Rotation.Zone = 361 (Felwood pinned, as the fix3 test config did); the live value 0 rotates the zone daily |
| `bloodforged-elite-mob-no-heroic` | index=9 \| action=assert \| label=assert \| metric=loot_bloodforged \| actual=0 \| expected_equals=2 |
| `bloodforged-high-risk-drop` | index=9 \| action=assert \| label=assert \| metric=loot_bloodforged \| actual=0 \| expected_equals=1 |
| `bloodforged-high-risk-elite-two-keys` | index=9 \| action=assert \| label=Two Ephemeral Keys \| metric=loot_offered_item_count \| actual=0 \| expected_equals=2 |
| `bloodforged-rare-mob-bazaar-tokens-cap` | needs Bloodforged.BazaarTokens.RareMob = 300 and HourlyCap.Amount = 100 |
| `bloodforged-rare-mob-extra-blue` | index=4 \| action=assert \| label=assert \| metric=nearby_creature_count \| actual=0 \| expected_min=1 |
| `bloodforged-rare-mob-normal-and-heroic` | index=4 \| action=assert \| label=assert \| metric=nearby_creature_count \| actual=0 \| expected_min=1 |
| `bloodforged-roll-follows-player-level` | index=9 \| action=assert \| label=assert \| metric=loot_bloodforged \| actual=0 \| expected_equals=1 |
| `callboard-cache-progress` | expects nine released cache tiers; Bronzebeard Ascension.CallboardCache.ReleaseStage = 5 (D-024) |
| `challenge-no-high-risk-loot` | Its contract requires HighRisk.GearChance, ResourceChance and GoldChance = 100; Bronzebeard runs 50 each (live), so whether the dead player's chest holds gear and gold is a coin flip: passed in triage1-035452 and rerun8's predecessor, failed in final2-063426 (loot_count 0) and rerun8-081041 (loot_gold 0). Same prerequisite as high-risk-death-chest. |
| `coa-display-patch-skips-bots` | needs CoALegendaryItems.Enable = 1 and the leveling legendary catalog |
| `hero-call-board-categories` | expects Felwood quest 18017 on the board: needs HeroCallBoard.Rotation.Zone = 361 (live 0 rotates daily) |
| `high-risk-bloodforged-conversion` | needs 100 % High-Risk gear/resource loss chances |
| `high-risk-chest-recovery` | needs HighRisk.GearChance/ResourceChance/GoldChance = 100 |
| `high-risk-death-chest` | needs 100 % High-Risk loss chances; Bronzebeard GearChance/ResourceChance/GoldChance = 50, so the case is a coin flip (failed in the batch-5 full run, passed alone) |
| `high-risk-fel-commutation-fallback-gear` | needs HighRisk.GearChance = 0.00 with the fallback loss |
| `local-crows-cache` | Needs CrowsCache.RandomLocation = 0 (the isolated test configuration, see local-crows-cache-silithus); Bronzebeard runs the default 1, so 'crows schedule 3' picks one of four locations at random (AscensionCrowsCache.cpp) and the Tanaris pin it asserts arrives one time in four. |
| `path-to-ascension-vanilla-tutorials` | contract assumes the test config MaxPlayerLevel 80 (Wrath tutorials); Bronzebeard 60 |
| `profession-xp-disabled` | needs Rate.XP.Profession = 0 |
| `ptr-character-copy` | Needs CoA.DailyLogin.Enable = 1: the source's two login mails are the Elite Warchest and the CoA daily-login mail. Bronzebeard runs 0 (G07, live Bronzebeard had no daily login reward), so the source holds 2 mails, not 3. |
| `rotation-assist` | needs CoA.RotationAssist.Enable = 1; Bronzebeard 0 (D-024, G05 N/A-BB) |

## Group `not-bronzebeard-realm` (4)

Asserts the behaviour of another realm type (a Conquest of Azeroth class realm, a non-Reborn realm, the Season 10 Wildcard realm). On the wcr realm the opposite is correct. Decision: D-009, D-020, A02.

| Scenario | Why |
|---|---|
| `cosmetic-pet-tokens-vendor-realm-gate` | asserts the Conquest of Azeroth (classes 12-32) vendor gate |
| `hero-call-board-s10-quests` | Season 10 Wildcard board quests (N/A-BB) |
| `trainer-mystic-scroll-shop-not-outside-reborn` | asserts a non-Reborn realm; wcr shows the shop (P7.5) |
| `wildcard-season-event` | Season 10 Wildcard content (N/A-BB) |

## Group `superseded-by-bb-variant` (5)

Superseded by a bb-* scenario that tests the same mechanic on the wcr configuration. Decision: P10.X1.

| Scenario | Why |
|---|---|
| `callboard-dailies-bazaar-tokens` | Superseded by bb-c01-callboard-dailies-cache-rewards: same quests and turn-ins with the Bronzebeard quest cache rewards (1.5x the runes, no fixed Bazaar Tokens; rev_20261116_92_bb_callboard_rewards). This original pins the CoA rewards, which its own contract calls a CoA choice. |
| `hero-call-board-dungeon-diving-caches` | Superseded by bb-c01-callboard-dungeon-diving-cache-rewards: same board menu and turn-ins with the Bronzebeard quest cache rewards (2250 runes, no Dungeon Callboard Cache, no fixed tokens; rev_20261116_92). This original pins the CoA caches and tokens, which its own contract calls a CoA choice. |
| `tiraxis-stones-no-outland-cenarion-refuge-9547` | Superseded by bb-G01-tiraxis-lists-bronzebeard-cache, which asserts the same two rows (Cenarion Refuge 1175643 absent, Cenarion Hold 777013 at 3015) on the Bronzebeard list of rev_20261116_91 (cache stones only, Outland hidden); this original depends on the CoA Vanity Store price table. |
| `vanity-heirlooms-realm-level-60` | Superseded by bb-B04-vanity-heirlooms-need-level-60, which tests the same level-60 heirloom rule with the refusal text AscensionCompat sends now and CoA.UnlockAllVanity turned on for the case (Bronzebeard runs 0, D-024); this original expects an older refusal text. |
| `warlock-reborn-drain-soul-shard-per-tick-8858` | replaced by bb-warlock-reborn-drain-soul-shard-per-tick-wcr |

## Group `creature-scaling-expectation` (6)

Expects an unscaled creature value while the realm runs CoA creature scaling; the observed values are exactly the scaled ones (World health 1.17 + 0.013 x level, Dungeon health 2.5, Dungeon damage 1.5). Decision: C03 owner default, B06 (CoA.CreatureScaling.Enable = 1).

| Scenario | Why |
|---|---|
| `duskwood-fenrich-spawn` | observed 19574 = 11672 x (1.17 + 0.013 x 39) |
| `quest-1660037-tiki-masks-credit-8584` | observed 162 = 134 x (1.17 + 0.013 x 3) |
| `road-bats-heroic-mythic-templates` | Mythic bat max health 14885 vs 55000 template (scaling path) |
| `road-normal-melee-level-25` | observed 218 vs 74 expected (scaled Dungeon/World damage) |
| `vanilla-dungeons-health` | observed 153973 = 61589 x 2.5 (Dungeon.Health) |
| `vaults-normal-melee-level-25` | observed 96 vs 32.7 expected (scaled damage) |

## Group `na-bb` (112)

Tests content or data that live Bronzebeard did not have: a Conquest of Azeroth addition or CoA-only data, with no trace in the live Bronzebeard client caches, refs/bronzebeard-live or the archived news. Each row names the evidence. Decision: P10 batch 8 proposal (N/A-BB), owner to confirm.

| Scenario | Why |
|---|---|
| `apex-stormfang-band-50` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-band-55` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-band-60` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-band-65` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-band-70` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-band-75` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-cooldown-pull` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-duo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-healer` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-kill-time` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-leave-return` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-pct-large` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-pct-small` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-size-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-size-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-size-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-size-4` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-size-5` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-solo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-tank-death` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-stormfang-wipe-restore` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-50` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-55` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-60` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-65` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-70` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-band-75` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-cooldown-pull` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-duo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-healer` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-kill-time` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-leave-return` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-pct-large` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-size-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-size-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-size-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-size-4` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-size-5` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-solo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `apex-vaelthara-tank-death` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `no-mail-challenge-takes-store-items-8966` | The store-item exemption of the NO_MAIL rule reads CoA's Vanity Store price list (coa_client_vanity_collection), which the CoA world package does not ship (1 unpriced row on Bronzebeard), and the case needs CoA trial challenge 15 Bloodbath; no Bronzebeard source exempts store items from Hardcore's mail lock (news 527/531). docs/evidence/P10-batch7-triage.txt section 4. |
| `skinpeeler-nytharos-bulwark-cycle` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-burst-pull` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-class-07` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-class-11` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-crush-five` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-duo-bedrock` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-evade-restore` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-gear-full` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-gear-none` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-healed-cycle` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-healer-group` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-kill-time` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-kill-time-duo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-kill-time-five` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-kill-time-solo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-knockback-cycle` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-long-five` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-long-phases` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-loop-order` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-1p-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-1p-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-1p-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-2p-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-2p-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-2p-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-3p-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-3p-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-3p-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-5p-1` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-5p-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-median-5p-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-mixed-group` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-parity-six` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-parity-three` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-party-5` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-pool-share` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-shield-after-probe` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-shield-break` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-shield-maths` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-shield-watch-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-shield-watch-5` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-size-2` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-size-3` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-size-4` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-size-5` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-size-five` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-soaked` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-spec-arms` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-spec-fury` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-spec-protection` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-spout-contact` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-strongest-solo` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-nytharos-tank-death` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-desperate` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-hunger-build` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-rend` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-stalk` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-stalk-probe` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-shadra-whirl` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-complete-group` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-complete-one-nontank` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-complete-target-death` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-full-timeline` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-one-nontank` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-one-nontank-long` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-precombat` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-solo-tank` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-stormcall-root-cycle` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `skinpeeler-stormfang-two-nontanks` | Tests mod-skinpeelerquest (the Skin Peeler quest and the Apex hunts Nytharos, Stormfang, Vaelthara), a Conquest of Azeroth addition first committed on 2026-10-28 (e9a2ad7b1, CoA #9758), after Ascension shut down on 2026-09-04. None of its creatures (9916211-9916224), quests (17839, 17844) or hide items (1009302-1009304) and none of the names Skinpeeler, Nytharos, Vaelthara appear in the live Bronzebeard (warcraft-reborn) client caches or in refs/bronzebeard-live, which summarises the archived Bronzebeard news posts 480-531 (docs/evidence/P10-batch8-skinpeeler.txt). |
| `tiraxis-menu-and-lists` | Pins the Conquest of Azeroth Tiraxis lists (52 Convenience Items), which depend on CoA's priced Vanity Store table: rev_20261023_00 and later files prune or price the lists only where coa_client_vanity_collection has priced rows, and Bronzebeard's table has 1 unpriced row, so its list holds 54. P10 batch 10 (rev_20261116_91) restricted the Heirlooms and Stones of Retreat lists to the Bronzebeard item cache; bb-G01-tiraxis-lists-bronzebeard-cache tests those. |
| `warlock-demon-claws-single-weapon-8389` | Demon Claws 217364 is not a Warcraft Reborn warlock spell (Reborn ids are stock + 1,100,000): it belongs to the Wildcard/CoA kit (AscensionWildcard.cpp maps talent 275585 to 217364 and 275588), and the case teaches it directly. On Bronzebeard the result is unstable (passed in triage1, 0-1 strikes in back60 and in 4 of 6 copies of dcb-050138), which is not Bronzebeard content to fix. |

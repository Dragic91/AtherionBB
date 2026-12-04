# P19 missing Bronzebeard quests (quest-cache audit, regenerated 2026-12-03)

Quests the live Warcraft Reborn quest cache holds that `bb_world` lacks, classified, with the evidence for each.

## Sources

- Quest cache: `E:\Bronzebeard\refs-data\hertigservices__ascension-data\cachedata\by-mode\warcraft-reborn\questcache.tsv.gz` (2,849 quests; the hash-checked download of refs/external-data-sources.md #1).
- `bb_world` on the live realm, read-only (SELECT exports, 2026-12-03): 11,535 `quest_template` rows.
- Client DBCs (`QuestSuperTrack.dbc` / `SuperTrack.dbc` objective and turn-in nodes, `CreatureDisplayInfo.dbc`, `LFGDungeons.dbc`, `Tutorial.dbc`), the client `Data/Content/LFGData.json`, the db.exil.es export (CoA, secondary), Questie-X Bronzebeard, and the earlier per-quest reviews in `refs/parity/P19-*-done.tsv` (P19-REST 2026-11-14), re-checked against today's DB.

## Counts

- Cached quests missing from `bb_world` today: 173 (the 2026-11-29 audit found 187; 14 have been restored since: 18041 18060 254006 254007 254044 254050 254079 254080 255077 500008 500009 1005256 1005300 1006500).
- Out of scope: 62 (MinLevel above 60, or a Burning Crusade / Wrath dungeon-finder reward: the same 62 as the 2026-11-29 audit).
- In scope: 111.
  - restored on `bb/missing-bb-quests-2`: 24
  - (a) giver/ender/objective model missing from the client (P19-N5r-a, waits on the stand-in model decision): 17
  - (b) giver, ender or objective in no source: 56
  - (c) script or credit code missing (incl. N/A-BB systems): 14

Restorable meant: every giver, ender, objective and reward has a template and a client-renderable display, and the only gaps were spawns (placed at the quest's client QuestSuperTrack node, INFERRED), the quest row from the cache, or small wiring with no other source (INFERRED). No quest text, reward or objective was invented.

## In-scope quests

| Quest | Title | Level (quest/min) | Zone or sort | Class | Reason / evidence |
|---|---|---|---|---|---|
| 17929 | Frostfire Sulphur | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_31: board quest; source item 334669 casts dummy 991913; reading 325310 INFERRED at node 7911 (guid 12370018), INFERRED spell target condition + SmartAI credit; scenario bb-missing-quests-frostfire-sulphur |
| 17930 | Wanted: Collune | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Winterspring, rotation); target 354029 (N5r template, client display) INFERRED at objective node 7912, guid 12370001; scenario bb-missing-quests-wanted-* |
| 18011 | Wanted: Icewhomp | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Winterspring, rotation); target 354035 (N5r template, client display) INFERRED at objective node 7937, guid 12370002; scenario bb-missing-quests-wanted-* |
| 18016 | Wanted: Akaariel | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Winterspring, rotation); target 354033 (N5r template, client display) INFERRED at objective node 7952, guid 12370003; scenario bb-missing-quests-wanted-* |
| 18021 | Wanted: Zazzuth’ul | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Felwood, rotation); target 354036 (N5r template, client display) INFERRED at objective node 7977, guid 12370004; scenario bb-missing-quests-wanted-* |
| 18033 | Wanted: Zar'nai | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Eastern Plaguelands, rotation); target 354042 (N5r template, client display) INFERRED at objective node 8006, guid 12370005; scenario bb-missing-quests-wanted-* |
| 18038 | Wanted: Zealot Francena | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Eastern Plaguelands, rotation); target 354045 (N5r template, client display) INFERRED at objective node 8015, guid 12370006; scenario bb-missing-quests-wanted-* |
| 18043 | Wanted: Kasavon the Bleak | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Eastern Plaguelands, rotation); target 354046 (N5r template, client display) INFERRED at objective node 8030, guid 12370007; scenario bb-missing-quests-wanted-* |
| 18052 | Wanted: Akorzal the Cold | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Western Plaguelands, rotation); target 354051 (N5r template, client display) INFERRED at objective node 8054, guid 12370008; scenario bb-missing-quests-wanted-* |
| 18062 | Wanted: Zealot Anselm | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Western Plaguelands, rotation); target 354056 (N5r template, client display) INFERRED at objective node 8079, guid 12370009; scenario bb-missing-quests-wanted-* |
| 18067 | Wanted: Unstable Power Crystal | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Un'Goro Crater, rotation); target 354067 (N5r template, client display) INFERRED at objective node 8094, guid 12370010; scenario bb-missing-quests-wanted-* |
| 18077 | Wanted: King Vashak | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Un'Goro Crater, rotation); target 354070 (N5r template, client display) INFERRED at objective node 8114, guid 12370011; scenario bb-missing-quests-wanted-* |
| 18082 | Wanted: Vel’kash | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Burning Steppes, rotation); target 354061 (N5r template, client display) INFERRED at objective node 8127, guid 12370012; scenario bb-missing-quests-wanted-* |
| 18087 | Wanted: Drahga Shadowburner | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Burning Steppes, rotation); target 354058 (N5r template, client display) INFERRED at objective node 8145, guid 12370013; scenario bb-missing-quests-wanted-* |
| 18098 | Wanted: Val’xas | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Azshara, rotation); target 354026 (N5r template, client display) INFERRED at objective node 8167, guid 12370014; scenario bb-missing-quests-wanted-* |
| 18103 | Wanted: Rexidius | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Silithus, rotation); target 354066 (N5r template, client display) INFERRED at objective node 8180, guid 12370015; scenario bb-missing-quests-wanted-* |
| 18108 | Wanted: High Priestess Azil | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Silithus, rotation); target 354057 (N5r template, client display) INFERRED at objective node 8192, guid 12370016; scenario bb-missing-quests-wanted-* |
| 18114 | Wanted: Sathrivar the Corruptor | 60/60 | Call Board PvE (-380) | restored | zzzzz_rev_20261203_30: board bounty (Eastern Plaguelands, rotation); target 354049 (N5r template, client display) INFERRED at objective node 8043, guid 12370017; scenario bb-missing-quests-wanted-* |
| 90163 | World Event Dungeon - Headless Horseman [The Headless Horseman] | 64/60 | Dungeon Finder reward (0) | restored | zzzzz_rev_20261203_33: LFGDungeons 285 reward rows from client LFGData.json (first 90163, other 90165, tank/healer 90164/90166, max level 80) replace stock 25482; scenario bb-missing-quests-headless-horseman-dungeon-finder (90164/90166 tank/healer variants not exercised in game) |
| 90164 | World Event Dungeon - Headless Horseman [The Headless Horseman] | 64/60 | Dungeon Finder reward (0) | restored | zzzzz_rev_20261203_33: LFGDungeons 285 reward rows from client LFGData.json (first 90163, other 90165, tank/healer 90164/90166, max level 80) replace stock 25482; scenario bb-missing-quests-headless-horseman-dungeon-finder (90164/90166 tank/healer variants not exercised in game) |
| 90165 | World Event Dungeon - Headless Horseman [The Headless Horseman] | 64/60 | Dungeon Finder reward (0) | restored | zzzzz_rev_20261203_33: LFGDungeons 285 reward rows from client LFGData.json (first 90163, other 90165, tank/healer 90164/90166, max level 80) replace stock 25482; scenario bb-missing-quests-headless-horseman-dungeon-finder (90164/90166 tank/healer variants not exercised in game) |
| 90166 | World Event Dungeon - Headless Horseman [The Headless Horseman] | 64/60 | Dungeon Finder reward (0) | restored | zzzzz_rev_20261203_33: LFGDungeons 285 reward rows from client LFGData.json (first 90163, other 90165, tank/healer 90164/90166, max level 80) replace stock 25482; scenario bb-missing-quests-headless-horseman-dungeon-finder (90164/90166 tank/healer variants not exercised in game) |
| 90171 | World Event Dungeon - Hummel [The Crown Chemical Co.] | 64/60 | Dungeon Finder reward (0) | restored | zzzzz_rev_20261203_33: LFGDungeons 288 first/other 90171 from LFGData.json, replaces stock 25485; tank/healer first 90172 is level 80 (out of scope), so tanks/healers fall back to 90171; scenario bb-missing-quests-crown-chemical-co-dungeon-finder |
| 982259 | Return the Fishing Pole | 14/10 | Westfall (40) | restored | zzzzz_rev_20261203_32: rod 5055566 drops 100% from Defias Fisherman 35913 (db.exil.es creature_loot; 35913 spawned by CoA); ender INFERRED Sally Vernal 776782 at client turn-in node 21340 (initials "E. H." would suggest Everard Handor 776783, 260 yd away); scenario bb-missing-quests-return-the-fishing-pole |
| 28476 | Commission for Watcher Dodds | 25/5 | First Aid (-324) | a: model missing from client | giver Brink Spannercrank 46334 (named in cached Objectives): display 996341 not in client CreatureDisplayInfo.dbc; ender Watcher Dodds 888 is ours |
| 28608 | Commission for Gert Leathersunder | 10/5 | Skinning (-403) | a: model missing from client | giver/ender Gert Leathersunder 46622: display 996342 not in client |
| 28658 | Commission for Harant Ironbrace | 10/5 | Mining (-402) | a: model missing from client | giver Achak Emberdream 46952: display 996346 not in client; ender Harant Ironbrace 3080 is ours |
| 254052 | Occupational Hazard | 33/28 | Thousand Needles (400) | a: model missing from client | giver Tibbi Fizzcrank 749263: display 765123 not in client; Lost Scorpid Terror 254997 (visible template) has no position or node |
| 254072 | Once Beautiful | 23/18 | Ashenvale (331) | a: model missing from client | giver/ender Cerius Stagheart 254979: display 119852 not in client (targets 3781/3783 are spawned) |
| 254073 | Last Stardust | 27/18 | Ashenvale (331) | a: model missing from client | giver Cerius Stagheart 254979: display 119852 not in client; ritual target 254984 in no source |
| 254076 | Unfriendly Dragons | 25/18 | Wetlands (11) | a: model missing from client | giver/ender Dorin Embergrip 991508: display 991508 not in client (whelps 1042/1043/1069 are spawned) |
| 254077 | Ram Ranch's Woes | 25/18 | Wetlands (11) | a: model missing from client | giver Dorin Embergrip 991508: display not in client; lost rams 254992-254994 have no position and Ram Wrangling Rope 354663 spell 355221 has no target wiring |
| 254078 | Eggs for Highwind Hold | 23/17 | Stonetalon Mountains (406) | a: model missing from client | giver/ender Brammuk Earthhoof 991592: display 521749 not in client (Wyvern Egg 354664 is a creaturecache quest item of Pridewing Consort 4014) |
| 254085 | Meat for the Hold | 23/17 | Stonetalon Mountains (406) | a: model missing from client | giver/ender Brammuk Earthhoof 991592: display 521749 not in client (Stag Meat 5471 drops here) |
| 255022 | Blood Must Have Blood | 21/18 | The Barrens (17) | a: model missing from client | giver/ender Soslenu Irontusks 255296: display 255296 not in client; Theramore Soldier/Mender 255230/255231 have templates and objective nodes 21208/21209 |
| 255023 | Daelin's Legacy | 21/18 | The Barrens (17) | a: model missing from client | giver/ender Hausisse Irontusks 255297 and target Captain Farran 255233: displays not in client |
| 255025 | Hoarding Knowledge | 16/10 | Silverpine Forest (130) | a: model missing from client | giver/ender Jannik Auron 255284: display not in client (Dalaran Spellbook 355077 is a creaturecache quest item of the Ambermill Dalaran mobs) |
| 255026 | Overdue | 16/10 | Silverpine Forest (130) | a: model missing from client | giver/ender Jannik Auron 255284 and staff holder Archmage Henricus 255285: displays not in client |
| 255147 | Worth a Farthing | 11/9 | Silverpine Forest (130) | a: model missing from client | giver/ender Jenna Bates 360121: display not in client (Ravenclaw 1865/1866 are spawned) |
| 255148 | The Denholms' Rest | 12/9 | Silverpine Forest (130) | a: model missing from client | giver/ender Father Dayton 360117 and spirits 255540/255541: displays not in client |
| 550001 | Purging the Plaguewood | 55/50 | Eastern Plaguelands (139) | a: model missing from client | giver/ender Crusader Spengler 254802: display 800182 not in client (Plaguewood targets are spawned) |
| 14500 | Treasure Hunt #1 | 60/60 | not in AreaTable (4680) | b: no source | enders are treasure objects at the client turn-in nodes (map 0 -7602,-800 / map 1 179,3039 / 7707,-4876): no gameobject cache or db.exil.es object fits |
| 14501 | Treasure Hunt #1 | 60/60 | not in AreaTable (4680) | b: no source | as 14500 |
| 14503 | Treasure Hunt #1 | 60/60 | not in AreaTable (4680) | b: no source | as 14500; objective item 101511 has no loot/vendor/container source |
| 17013 | Defias Collusion | 22/18 | Westfall (40) | b: no source | start item Defias Trade Agreement 157021 has no loot, vendor or spell source (ours, stock, db.exil.es) |
| 18005 | Wanted: Turekkon | 60/60 | Call Board PvE (-380) | b: no source | target 354030 (Turekkon) is in no cache and no db.exil.es table: no template |
| 18035 | Flagging Their Faith in Tyr's Hand | 60/60 | Call Board PvE (-380) | b: no source | Heroes Banner 53820 (spell 991512) summons and credits 305293, which is in no source (no template); 254312 likewise; the defend event has no script |
| 18072 | Wanted: Inceratas | 60/60 | Call Board PvE (-380) | b: no source | target 354069 (Inceratas) is in no source: no template |
| 18075 | Steaming Up in Un'Goro | 60/60 | Call Board PvE (-380) | b: no source | reading 325311 is in no source (no template), unlike 325310 of 17929 |
| 18085 | Stronghold Showdown | 60/60 | Call Board PvE (-380) | b: no source | Heroes Banner 53821 (spell 991517) summons and credits 305295, which is in no source; the defend event has no script |
| 77741 | Bloodsail Captain's Treasure | 0/30 | 11211 (test-map label) | b: no source | Cuergo's Treasure Key 1703119 has no source (not even a db.exil.es item) |
| 90193 | Classic Random Mythic 60 (1st) [Scholomance] | 64/60 | Dungeon Finder reward (0) | b: no source | LFGData.json gives DungeonId 2002 (Scholomance Mythic), which is not in the client LFGDungeons.dbc: nothing to reward |
| 90194 | Classic Random Mythic 60 (1st) [Scholomance] | 64/60 | Dungeon Finder reward (0) | b: no source | as 90193 (tank/healer variant) |
| 254048 | The Inside Man | 36/31 | Stranglethorn Vale (33) | b: no source | giver Fizzlebnub is in no cache, Questie file or db.exil.es table (ender Kwexle Niftcoil 65315 is spawned) |
| 254065 | Night of the Eclipse | 16/12 | Silverpine Forest (130) | b: no source | items 354656/354658 have no loot source (354657: creaturecache quest item of Arkorius 254029, also unspawned); Lilly's Device 254962 has no position |
| 254066 | Night of the Eclipse | 16/12 | Silverpine Forest (130) | b: no source | target 254961 is in no cache, Questie or db.exil.es table |
| 254074 | The Icon of Ironbeard | 28/21 | Wetlands (11) | b: no source | Icon of Ironbeard 354662 has no loot/vendor/container source (giver Krazzle Sparkplug 764586 is spawned at the turn-in node) |
| 254081 | The Ruins of Mathysra | 21/13 | Darkshore (148) | b: no source | giver not named or cached ("We sent one of our own"); ender Sentinel Fadrieth Moonblade 254996 is now spawned (CoA Darkshore restore) |
| 254082 | The Lone Hunter | 31/28 | Stranglethorn Vale (33) | b: no source | ender is an object at Lyonel's Camp (node 8543) with no identity in the gameobject cache or db.exil.es |
| 254083 | The Lone Hunter | 32/28 | Stranglethorn Vale (33) | b: no source | chain after 254082; objective item 354315 has no source |
| 254104 | Elementals of Arathi | 31/30 | Arathi Highlands (45) | b: no source | Circle of Binding bracers 487292-487295 have no source (Dyani Stonehoof 131174 template exists, unspawned) |
| 254105 | Embracing the Elementals | 34/30 | Arathi Highlands (45) | b: no source | objective 131175 (Sapta) is in no source |
| 255027 | The Secret to Endless Labor | 45/40 | Stranglethorn Vale (33) | b: no source | Venture Co. Communications 355081 (db.exil.es item) has no loot source; Kwexle Niftcoil is spawned |
| 255101 | Final Message | 60/60 | Blackwing Lair (2677) | b: no source | objective 255501 (Orb of Subterfuge) and ender Ralestrasza are in no source |
| 255109 | Alestone Estate | 35/32 | Arathi Highlands (45) | b: no source | giver/ender Farmer Sal is in no cache, Questie or db.exil.es table |
| 255110 | Alestone Estate | 35/32 | Arathi Highlands (45) | b: no source | as 255109 |
| 499999 | A Noble Endeavor | -1/20 | Noblegarden (-374) | b: no source | objective 499999 (Mulgore discovery) is in no cache or db.exil.es table |
| 500000 | Winter Veil Emergency: Grumpus! | -1/20 | Alterac Mountains (36) | b: no source | Grumpus 499455 has a visible template but no position and no client objective node; Riko 499450/499453 exist |
| 661104 | Salt Flat Speedster | 30/28 | Thousand Needles (400) | b: no source | Rizz Geargrinder 611005 has no position or node; Race Finish Dummy 840178 and the vehicle race have no template or script |
| 774286 | Operation: Charstone Keep | 55/55 | Burning Steppes (46) | b: no source | no source names the giver/ender (no CompletedText, no turn-in node, no quest_startend row); its four targets are spawned |
| 774287 | Wanted: Zivarstria | 55/55 | Burning Steppes (46) | b: no source | giver unknown as 774286; Zivarstria 254884 has no position or node |
| 775155 | The Felwood Sprint | 51/48 | Felwood (361) | b: no source | Fleetwind Hoofrunner 764717 has no position or node; giver unknown; race script missing |
| 777200 | Preparing For Battle! | -1/1 | 11211 (test-map label) | b: no source | QuestSortID 11211 is the test-map label; Arena Roster 777202 has no source and no giver is named |
| 999931 | The Bloodstained Report | 14/11 | Westfall (40) | b: no source | Bloodstained Report 999921 has no source anywhere (ender Archivist Selnor 776790 is ours) |
| 999934 | The Crumpled Report | 12/9 | Westfall (40) | b: no source | Crumpled Report 999924 has no source anywhere (ender Archivist Selnor 776790 is ours) |
| 1100031 | Druid: Mystic Scrolls | -1/15 | Druid (-263) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100032 | Hunter: Mystic Scrolls | -1/15 | Hunter (-261) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100033 | Mage: Mystic Scrolls | -1/15 | Mage (-161) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100034 | Paladin: Mystic Scrolls | -1/15 | Paladin (-141) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100035 | Priest: Mystic Scrolls | -1/15 | Priest (-262) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100037 | Shaman: Mystic Scrolls | -1/15 | Shaman (-82) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100038 | Warlock: Mystic Scrolls | -1/15 | Warlock (-61) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100039 | Warrior: Mystic Scrolls | -1/15 | Warrior (-81) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100041 | Druid: Mystic Scrolls | -1/10 | Druid (-263) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100042 | Hunter: Mystic Scrolls | -1/10 | Hunter (-261) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100043 | Mage: Mystic Scrolls | -1/10 | Mage (-161) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100044 | Paladin: Mystic Scrolls | -1/10 | Paladin (-141) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100045 | Priest: Mystic Scrolls | -1/10 | Priest (-262) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100047 | Shaman: Mystic Scrolls | -1/10 | Shaman (-82) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100048 | Warlock: Mystic Scrolls | -1/10 | Warlock (-61) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100049 | Warrior: Mystic Scrolls | -1/10 | Warrior (-81) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100051 | Druid: Mystic Scrolls | -1/30 | Druid (-263) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100052 | Hunter: Mystic Scrolls | -1/30 | Hunter (-261) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100053 | Mage: Mystic Scrolls | -1/30 | Mage (-161) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100054 | Paladin: Mystic Scrolls | -1/30 | Paladin (-141) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100057 | Shaman: Mystic Scrolls | -1/30 | Shaman (-82) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 1100058 | Warlock: Mystic Scrolls | -1/30 | Warlock (-61) | b: no source | no giver or ender in the cache text, QuestSuperTrack.dbc, Questie, db.exil.es quest_startend or code |
| 80999 | Path to Ascension: Choose Your Risk | -1/15 | Path to Ascension (-379) | c: script/credit code missing | credit 80124 is in no source; no Tutorial.dbc row names the quest, so mod-path-to-ascension cannot track it |
| 81341 | Mythic+ Dungeon Diving | 60/60 | Call Board PvE (-380) | c: script/credit code missing | N/A-BB: Mythic+ dungeon credit 80878 (no Mythic+ on Bronzebeard) |
| 100079 | Lead a Mythic+ | 60/60 | Call Board PvE (-380) | c: script/credit code missing | N/A-BB: Mythic+ leader credit 101002 (no Mythic+ on Bronzebeard) |
| 100081 | Brawl for Glory | 60/60 | Call Board PvE (-380) | c: script/credit code missing | Brawler's Guild opponent credit 92701: no template, no code |
| 180133 | Mentorship: Help New Players | -1/5 | Path to Ascension (-379) | c: script/credit code missing | Marks of Mentorship credit 80133: no template, no code |
| 580178 | Path to Ascension: Take Down a Faction Leader | -1/60 | Path to Ascension (-379) | c: script/credit code missing | credit 80178 exists and Highlord Bolvar 1748 gives it, but no other faction leader does and no Tutorial.dbc row names the quest (no giver/tracking) |
| 865000 | Proving Grounds: 1v1 Rated | -1/60 | Call Board PvP (-381) | c: script/credit code missing | 1v1 rated arena credit 890002: no template, no code |
| 865003 | Proving Grounds: 3v3 Skirmish | -1/60 | Call Board PvP (-381) | c: script/credit code missing | skirmish credit 80418: no template, no code |
| 865006 | Proving Grounds: Wargame | -1/60 | Call Board PvP (-381) | c: script/credit code missing | War Games completion has no credit in code or data |
| 1903519 | Forging Mystic Power | -1/60 | 11211 (test-map label) | c: script/credit code missing | mystic reforge credit 13513: no template, no code (giver Sylran Azuresign 903519 is spawned at the turn-in node) |
| 1903537 | Path to Ascension: Level Up! | -1/4 | Path to Ascension (-379) | c: script/credit code missing | level-7 credit 80098: no template, no code; not in Tutorial.dbc |
| 1903543 | Path to Ascension: Call Boards | -1/10 | Path to Ascension (-379) | c: script/credit code missing | Call Board interaction credit: no objective, not tracked by mod-path-to-ascension (not in Tutorial.dbc) |
| 1903559 | Path to Ascension: Level Up! | -1/4 | Path to Ascension (-379) | c: script/credit code missing | as 1903537 |
| 1903560 | Path to Ascension: Level Up! | -1/4 | Path to Ascension (-379) | c: script/credit code missing | as 1903537 |

## Out of scope (62)

| Quest | Title | Level (quest/min) |
|---|---|---|
| 90115 | Burning Crusade Random 70 (1st) [Hellfire Ramparts] | 70/70 |
| 90116 | Burning Crusade Random 70 (1st) [Hellfire Ramparts] | 70/70 |
| 90117 | Burning Crusade Random 70 (Nth) [Hellfire Ramparts] | 74/70 |
| 90118 | Burning Crusade Random 70 (Nth) [Hellfire Ramparts] | 74/70 |
| 90127 | Classic Random 60-64 (1st) [Auchenai Crypts] | 64/60 |
| 90128 | Classic Random 60-64 (1st) [Auchenai Crypts] | 64/60 |
| 90129 | Classic Random 60-64 (Nth) [Auchenai Crypts] | 64/60 |
| 90130 | Classic Random 60-64 (Nth) [Auchenai Crypts] | 64/60 |
| 90131 | Classic Random 65-70 (1st) [Auchenai Crypts] | 70/64 |
| 90132 | Classic Random 65-70 (1st) [Auchenai Crypts] | 70/64 |
| 90133 | Classic Random 65-70 (Nth) [Auchenai Crypts] | 68/64 |
| 90134 | Classic Random 65-70 (Nth) [Auchenai Crypts] | 68/64 |
| 90135 | Classic Random Heroic (1st) [Mana-Tombs] | 70/64 |
| 90136 | Classic Random Heroic (1st) [Mana-Tombs] | 70/64 |
| 90137 | Burning Crusade Random Heroic (Nth) [Mana-Tombs] | 68/64 |
| 90138 | Burning Crusade Random Heroic (Nth) [Mana-Tombs] | 68/64 |
| 90139 | Daily Normal Random (1st) [Sethekk Halls] | 70/64 |
| 90140 | Daily Normal Random (1st) [Sethekk Halls] | 70/64 |
| 90141 | Daily Normal Random (Nth) [Sethekk Halls] | 68/64 |
| 90142 | Daily Normal Random (Nth) [Sethekk Halls] | 68/64 |
| 90143 | Daily Heroic Random (1st) [Shadow Labyrinth] | 70/64 |
| 90144 | Daily Heroic Random (1st) [Shadow Labyrinth] | 70/64 |
| 90145 | Daily Heroic Random (Nth) [Shadow Labyrinth] | 68/64 |
| 90146 | Daily Heroic Random (Nth) [Shadow Labyrinth] | 68/64 |
| 90167 | World Event Dungeon - Ahune [The Frost Lord Ahune] | 79/75 |
| 90169 | World Event Dungeon - Coren Direbrew [Coren Direbrew] | 80/75 |
| 90170 | World Event Dungeon - Coren Direbrew [Coren Direbrew] | 80/75 |
| 90172 | World Event Dungeon - Hummel [The Crown Chemical Co.] | 80/75 |
| 90173 | Burning Crusade Random 60-69 (1st) [Random Burning Crusade Dungeon] | 64/58 |
| 90174 | Burning Crusade Random 60-69 (1st) [Random Burning Crusade Dungeon] | 64/58 |
| 90175 | Burning Crusade Random 60-69 (Nth) [Random Burning Crusade Dungeon] | 62/58 |
| 90176 | Burning Crusade Random 60-69 (Nth) [Random Burning Crusade Dungeon] | 62/58 |
| 90177 | Burning Crusade Random 70 (1st) [Random Burning Crusade Dungeon] | 70/70 |
| 90178 | Burning Crusade Random 70 (1st) [Random Burning Crusade Dungeon] | 70/70 |
| 90179 | Burning Crusade Random 70 (Nth) [Random Burning Crusade Dungeon] | 74/70 |
| 90180 | Burning Crusade Random 70 (Nth) [Random Burning Crusade Dungeon] | 74/70 |
| 90181 | Heroic Burning Crusade Random 70 (1st) [Random Burning Crusade Heroic] | 70/70 |
| 90182 | Heroic Burning Crusade Random 70 (1st) [Random Burning Crusade Heroic] | 70/70 |
| 90183 | Heroic Burning Crusade Random 70 (Nth) [Random Burning Crusade Heroic] | 74/70 |
| 90184 | Heroic Burning Crusade Random 70 (Nth) [Random Burning Crusade Heroic] | 74/70 |
| 90185 | Mythic Burning Crusade Random 70 (1st) [Random Burning Crusade Mythic] | 70/70 |
| 90186 | Mythic Burning Crusade Random 70 (1st) [Random Burning Crusade Mythic] | 70/70 |
| 90187 | Mythic Burning Crusade Random 70 (Nth) [Random Burning Crusade Mythic] | 74/70 |
| 90188 | Mythic Burning Crusade Random 70 (Nth) [Random Burning Crusade Mythic] | 74/70 |
| 90231 | Wrath of the Lich King Random 70-79 (1st) [Random Wrath of the Lich King Dungeon] | 74/68 |
| 90232 | Wrath of the Lich King Random 70-79 (1st) [Random Wrath of the Lich King Dungeon] | 74/68 |
| 90233 | Wrath of the Lich King Random 70-79 (Nth) [Random Wrath of the Lich King Dungeon] | 72/68 |
| 90234 | Wrath of the Lich King Random 70-79 (Nth) [Random Wrath of the Lich King Dungeon] | 72/68 |
| 90235 | Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Dungeon] | 80/80 |
| 90236 | Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Dungeon] | 80/80 |
| 90237 | Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Dungeon] | 84/80 |
| 90238 | Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Dungeon] | 84/80 |
| 90239 | Heroic Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Heroic] | 80/80 |
| 90240 | Heroic Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Heroic] | 80/80 |
| 90241 | Heroic Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Heroic] | 84/80 |
| 90242 | Heroic Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Heroic] | 84/80 |
| 90243 | Mythic Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Mythic] | 80/80 |
| 90244 | Mythic Wrath of the Lich King Random 80 (1st) [Random Wrath of the Lich King Mythic] | 80/80 |
| 90245 | Mythic Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Mythic] | 84/80 |
| 90246 | Mythic Wrath of the Lich King Random 80 (Nth) [Random Wrath of the Lich King Mythic] | 84/80 |
| 354000 | Wanted: Overseer Arragoth | 70/70 |
| 980000 | For The Horde: Crushing The Hunters (High-Risk) | 70/67 |

## INFERRED parts of the restores

- 17 bounties: target spawn positions = the quest's client objective node (QuestSuperTrack slot 0), orientation 0, respawn 300 s (guids 12370001-12370017).
- 17929 Frostfire Sulphur: Geyser Reading 325310 position (node 7911, guid 12370018); the conditions row limiting spell 991913 to 325310; the SmartAI SPELLHIT -> quest credit on 325310.
- 982259 Return the Fishing Pole: the ender (Sally Vernal 776782, the NPC at the client turn-in node; Everard Handor 776783 fits the cached initials "E. H." but stands 260 yd from the node) and her quest-giver flag. The rod drop is sourced (db.exil.es creature_loot, CoA secondary).
- Verification: vqq1 (2026-12-04, 29 scenarios: the 21 new bb-missing-quests-* cases, the 2 existing ones and the 6 bb-P19-Q01*): `VERIFY ALL: PASSED .../verify-all/20261204-004153/report.json`; gameplay 29 passed, 0 failed.
- Holiday Dungeon Finder rewards: nothing inferred (quest rows from the cache, reward rows from LFGData.json); deviation: 288 has no tank/healer row because 90172 is out of scope, so tanks and healers get 90171.

## Follow-ups

- (a) rows unblock when the owner decides on stand-in models for P19-N5r-a; 254078, 255022 and 255025 would then need only spawns at their client nodes or loot rows for their creature-cache quest items.
- New spawn guid block 12370001-12379999 (this branch) should be added to `refs/parity/GUID-RANGES.md`: the block 12350001-12359999 named by the first restore is also used by CoA files (12350927, 12353516, 12356160).

# Spawn GUID ranges per batch (creature / gameobject `guid`; keep every value < 16,777,215 — larger crashes the worldserver)

Each batch uses ONLY its own range, for both `creature` and `gameobject`, idempotently (DELETE … BETWEEN range, then INSERT).

| Range | Owner | Status |
|---|---|---|
| 9619001–9619099 | P19.N1 (bb/p19-n16) | used |
| 12191001–12191099 | P19.Q0/Q1 (bb/p19-q01) | used (12191001–003) |
| 12192001–12192999 | P19.Q2/Q3 (bb/p19-q23) | used (12192001–002) |
| 12193001–12193999 | P19.N2/N3 (bb/p19-n23) | assigned |
| 12194001–12194999 | batch 11 battlegrounds (bb/fix11-battlegrounds) | assigned |
| 12195001–12195999 | batch 10 (bb/fix10-polish) | assigned |
| 12196001–12199999 | P19.Q4/Q5/Q6 (bb/p19-q456) | assigned, none used (no spawns in this batch) |
| 12200001–12200999 | P19-N5 inferred quest NPCs (bb/p19-n5i), taken out of the N4/N5 block | used (12200001–002) |
| 12201000–12249999 | P19.N4/N5 (bb/p19-n45) | assigned, none used (no new template has a position source) |
| 12250001–12259999 | P19.G1/G3 (bb/p19-g13), taken out of the G1/G2 block | used (12250001–009, gameobject) |
| 12260000–12299999 | P19.G2 (objects) (bb/p19-g2p1) | assigned, none used (no doodad has a position source) |
| 12300001–12309999 | P19.P1 (Worldforged pins) (bb/p19-g2p1) | used (12300001–017, gameobject) |
| 12310001–12319999 | P19.M1 (maps) (bb/p19-m1) | used: creature 12310001–002 (Kaldros map 1 / 891), gameobject 12310011–012 (his shrines); game_graveyard ID 12310900 (map 891 entrance) |
| 12320001–12320999 | P19-ONY Onyxia attunement chain (bb/p19-ony) | used (12320001, Lady Katrana Prestor) |
| 12340001–12349999 | P19-REST open rows of the deployed P19 batches (bb/p19-rest) | used: `transports` guid 12340001 (Sister Mercy, entry 70); no creature/gameobject spawns (no restored row has a position source) |
| 12321001–12321999 | P19 PvP (bb/p19-pvp) | used (creature 12321001–004, Teri Glozilk in Ironforge/Darnassus/Undercity/Thunder Bluff) |
| 12330001–12339999 | P19.N5r restored creatures (bb/p19-n5r) | used: creature 12330001–12330162 (db.exil.es / quest-marker positions) |
| 13800000–13800618 / 13811000–13811123 | Azzar Faire package, CoA PR #13033 (creature / gameobject) | used |
| 13801000–13809999 (creature), 13812000–13819999 (gameobject) | Azzar Faire Bronzebeard additions (bb/dawnrise-azzar-faire) | used: creature 13801000–13801002 (guardians), 13801050–13801052 (troll dancers); gameobject 13812000–13812001 (return portals), 13812010–13812024 (hidden objects), 13812100–13812101 (brazier, bell); creature 13801100–13801149 reserved (memory scene) |
New batches: take the next free block and add a row here in the same commit as the SQL.
| 9640600 | Willow Wonderwood, Horde Woodcutting trainer, Tor'kren Farm (bb/profession-paths, rev_20261209_01) | used (single creature) |

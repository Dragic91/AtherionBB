#!/usr/bin/env python3
"""P19-REST: SQL for the open rows of the deployed P19 batches that a source can still close (owner rule 2026-11-14
"don't drop anything, restore everything Ascension had"). Read-only on every input; writes SQL text only.

Usage: Q456DB=<SELECT-only export dir>/ p19_rest_gen.py <out sql dir>

Sources (per value in each SQL comment):
  #1 Bronzebeard caches   ascension-data/cachedata/by-mode/warcraft-reborn/{quest,gameobject}cache.tsv.gz
  #9 db.exil.es export    hertigservices__exiles-db-export (SECONDARY: CoA data, used only where #1 has no value)
  client DBCs             TaxiPath.dbc / TaxiPathNode.dbc (server DataDir = the client's DBC set)
Files:
  rev_20261124_10_bb_p19_rest_01_quests.sql      Proof of Treachery chain givers (INFERRED), Dirge Quikcleave's three
                                                 cooking quests + the objective drops of #9 (SECONDARY)
  rev_20261124_10_bb_p19_rest_02_objects.sql     gameobject_template.name widened to 255 (two cached doodad names are
                                                 104/127 characters) + those doodads; transport 70 "Sister Mercy"
  rev_20261124_10_bb_p19_rest_03_after_n5r.sql   quests whose only missing piece is a creature P19-N5r restores: the
                                                 giver/board rows are written only when that creature_template exists
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from p19_q456_restore import insert, esc, qcache  # noqa: E402  (Q456DB = export dir)
import p19_g13_common as C  # noqa: E402

OUT = sys.argv[1]
QC = qcache()
os.makedirs(OUT, exist_ok=True)
PREFIX = 'rev_20261124_10_bb_p19_rest'
GUID0, GUID1 = 12340001, 12349999   # refs/parity/GUID-RANGES.md P19-REST
QSRC = 'ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz'
GSRC = 'ascension-data/cachedata/by-mode/warcraft-reborn/gameobjectcache.tsv.gz'
EXSRC = 'hertigservices__exiles-db-export (db.exil.es, SECONDARY)'


def w(name, lines):
    with open(f'{OUT}/{PREFIX}_{name}.sql', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def quest(q, nextq_ok=lambda x: False):
    lines, notes = insert(QC[q], q, nextq_ok=nextq_ok)
    return [f"-- {q} '{QC[q]['Title']}': {QSRC} row {QC[q]['_row']}" + (f" ({'; '.join(notes)})" if notes else '')] + lines


def link(table, who, q, guard=None):
    out = [f"DELETE FROM `{table}` WHERE `quest` = {q};"]
    for e in who:
        if guard:
            out.append(f"INSERT INTO `{table}` (`id`, `quest`) SELECT {e}, {q} FROM `{guard[0]}` WHERE `entry` = {guard[1]};")
        else:
            out.append(f"INSERT INTO `{table}` (`id`, `quest`) VALUES ({e}, {q});")
    return out


# ---------------------------------------------------------------- 01 quests
s = ["""-- P19-REST (refs/parity/P19-REST-done notes in the batch done TSVs; report docs/evidence/P19-REST-report.txt).
-- (a) Proof of Treachery 11222 / Return to Jaina 11223 (P19-Q23-done.tsv giver_none/ender_none rows): our quest rows had
--     no giver or ender. INFERRED from the cached chain: 11222 is NextQuestInChain-linked to 11223 (questcache rows below)
--     and its PrevQuestID is Survey Alcaz Island 11142, which Lady Jaina Proudmoore 4968 gives and takes; the cached
--     11222 Details speak as her ("convey ... to King Varian"), its Objectives say "Speak to King Varian Wrynn in
--     Stormwind Keep", and 11223's say "Speak to Lady Jaina Proudmoore in Theramore". So: 11222 Jaina -> Varian 29611
--     (our only spawned King Varian, Stormwind Keep), 11223 Varian -> Jaina. Both NPCs carry the quest-giver flag.
-- (b) Dirge Quikcleave's cooking quests 100500 / 100501 / 100503 (P19-Q23-done.tsv missing rows): quest_template from the
--     cache; giver/ender Dirge Quikcleave 8125 (the cached Objectives "Dirge Quikcleave wants you to ...", CompletedText
--     "Return to Dirge Quikcleave in Tanaris"; our only spawned Dirge, Gadgetzan). Their objective drops had no loot
--     source in our DB; SECONDARY #9 creature_loot gives each one, on exactly the creatures the cached text names:
--     Ghost Dust 100584 50% from the Purgation Isle ghosts 7068-7072/7075, Large Hydra Scale 100585 80% from Strashaz
--     Hydra 4374 (Alcaz Island), Shard of Nevermelting Ice 100586 50% from the Frostwhisper Gorge giants 7428/7429.
--     The other items have sources here (vendors; Goblin Spices 100582 / Sugar 100587 from Dirge himself).
-- (c) Contractual Concern 255035 (P19-Q23-done.tsv missing row, "giver unknown"): quest_template from the cache. Giver
--     INFERRED Zebel Shplit 449390 (Steamwheedle Port, Tanaris): the cached Details speaker owns the boats in port and
--     calls Snazzy "my southern operative", the Objectives say "Find Zebel's southernmost operative, Snazzy Boomsprocket";
--     our only Zebel already ends the chain's third quest 255037. Ender Snazzy Boomsprocket 749258 (CompletedText "Find
--     Snazzy Boomsprocket", he stands on the client turn-in node); the cached NextQuestInChain 255036 is his.
-- Idempotent: DELETE + INSERT per (quest) / (loot entry, item)."""]
s.append('-- (a)')
s += link('creature_queststarter', [4968], 11222) + link('creature_questender', [29611], 11222)
s += link('creature_queststarter', [29611], 11223) + link('creature_questender', [4968], 11223)
s.append('-- (b)')
LOOT = {'100584': (['7068', '7069', '7070', '7071', '7072', '7075'], 50), '100585': (['4374'], 80), '100586': (['7428', '7429'], 50)}
for q in ('100500', '100501', '100503'):
    s += quest(q)
    s += link('creature_queststarter', [8125], q) + link('creature_questender', [8125], q)
s.append('-- (c)')
s += quest('255035', nextq_ok=lambda x: x == '255036')
s += link('creature_queststarter', [449390], '255035') + link('creature_questender', [749258], '255035')
for item, (ents, ch) in LOOT.items():
    s.append(f"-- item {item}: {EXSRC} creature_loot (entry, item_id {item}, chance {ch}, count 1-1, group 0, quest_required f)")
    s.append(f"DELETE FROM `creature_loot_template` WHERE `Item` = {item} AND `Entry` IN ({', '.join(ents)});")
    s.append("INSERT INTO `creature_loot_template` (`Entry`, `Item`, `Reference`, `Chance`, `QuestRequired`, `LootMode`, `GroupId`, "
             "`MinCount`, `MaxCount`, `Comment`) VALUES " +
             ', '.join(f"({e}, {item}, 0, {ch}, 0, 1, 0, 1, 1, 'P19-REST exiles creature_loot')" for e in ents) + ';')
w('01_quests', s)

# ---------------------------------------------------------------- 02 objects
GC = C.gocache()
COLS = ['entry', 'type', 'displayId', 'name', 'IconName', 'castBarCaption', 'unk1', 'size'] + [f'Data{i}' for i in range(24)] + \
       ['AIName', 'ScriptName', 'VerifiedBuild']


def sqlnum(col, v):
    v = C.n(v)
    if col == 'size':
        return v
    i = int(float(v))
    if col in ('Data1', 'Data6'):  # signed int columns
        return str(i - 2 ** 32 if i >= 2 ** 31 else i)
    return str(i + 2 ** 32 if i < 0 else i)


def gotmpl(e):
    c = GC[e]
    v = [e, c['type'], c['displayId'], "'" + esc(c['name']) + "'", "'" + esc(c['IconName']) + "'",
         "'" + esc(c['castBarCaption']) + "'", "'" + esc(c['unk1']) + "'", C.n(c['size'])]
    v += [sqlnum(f'Data{i}', c[f'Data{i}']) for i in range(24)] + ["''", "''", '12340']
    return [f"DELETE FROM `gameobject_template` WHERE `entry` = {e};",
            f"INSERT INTO `gameobject_template` ({', '.join(f'`{x}`' for x in COLS)}) VALUES ({', '.join(v)}); -- {GSRC} row {c['_row']}"]


s = ["""-- P19-REST objects.
-- (a) P19-G2P1-done.tsv G2 rows 515526 / 518154: two doodads (type 5) the live Bronzebeard gameobject cache has, with names
--     of 104 and 127 characters; gameobject_template.name was VARCHAR(100), so P19.G2 left them out rather than cut the
--     names. The column is widened to VARCHAR(255) (the core reads it as a string of any length; the client gets it in
--     SMSG_GAMEOBJECT_QUERY_RESPONSE as a C string) and both templates are added from the cache, no spawn (no position
--     source, as every other G2 doodad).
-- (b) P19-G13-done.tsv G1 row 70: "Sister Mercy", type 15 MO_TRANSPORT, Data0 = taxi path 1984 (the cache row). The client's
--     TaxiPath.dbc has path 1984 (TaxiNodes 418 -> 419 "Quest Upon Daarns - Scadeald", 29 TaxiPathNode points on map 0,
--     a loop over Searing Gorge at -7230,430). A continent transport spawns from a `transports` row (TransportMgr::
--     SpawnContinentTransports); live clients cached the object (captured up to 2026-09-04), so live showed it.
--     transports guid 12340001 (refs/parity/GUID-RANGES.md P19-REST).
-- Idempotent: MODIFY is repeatable; DELETE + INSERT per entry/guid."""]
s.append("ALTER TABLE `gameobject_template` MODIFY `name` VARCHAR(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '';")
for e in ('515526', '518154'):
    assert len(GC[e]['name']) > 100 and GC[e]['type'] == '5', e
    s += gotmpl(e)
assert GC['70']['type'] == '15' and GC['70']['Data0'] == '1984'
s += gotmpl('70')
s.append(f"DELETE FROM `transports` WHERE `guid` = {GUID0} OR `entry` = 70;")
s.append(f"INSERT INTO `transports` (`guid`, `entry`, `name`, `ScriptName`) VALUES ({GUID0}, 70, "
         "'Searing Gorge loop, taxi path 1984 (\"Sister Mercy\", P19-REST)', '');")
w('02_objects', s)

# ---------------------------------------------------------------- 03 after P19-N5r
s = ["""-- P19-REST: quests whose only missing piece is a creature that the creature batch P19-N5r restores (template + spawn at
-- a position source; refs/parity/tools/p19_n5r_gen.py). quest_template rows come from the Bronzebeard quest cache now;
-- every giver/ender/board row is INSERT ... SELECT on that creature_template row, so the quest is offered only once the
-- creature exists (this file sorts after the P19-N5r SQL). The two board bounties are guarded as a whole (their objective
-- is the creature itself: ObjectMgr::LoadQuests logs an error and zeroes an objective whose creature does not exist).
-- Without P19-N5r only the 254049 quest_template row is written.
--   254049 Parts and Payback: giver/ender Kwexle Niftcoil 65315 (cached Objectives/CompletedText name him; P19-N5r
--          spawns him at the quest's client turn-in marker); objective Venture Co. Mechanic 1097 is spawned here.
--   18057 Wanted: Kethrevon the Dark / 18113 Wanted: The Speaker Kuuran: Hero's Call Board bounties (QuestSortID -380);
--          objective = the creature itself (Spell.dbc "Callboard Elite Credit - 354053/354062" KILL_CREDIT2); P19-N5r
--          spawns both at their #9 creature_spawn rows (Western Plaguelands area 28 / Silithus area 1377). Board side as
--          every board quest of P19.Q4 (the six boards 402000 402001 412000 412001 422000 1804480 start and end it) and
--          the zone rotation of rev_20261111_311 (zone of the objective's spawn).
-- Idempotent: DELETE + INSERT ... SELECT."""]
s += quest('254049')
s += link('creature_queststarter', [65315], '254049', ('creature_template', 65315))
s += link('creature_questender', [65315], '254049', ('creature_template', 65315))
BOARDS = [402000, 402001, 412000, 412001, 422000, 1804480]
for q, cr, zone in (('18057', 354053, 28), ('18113', 354062, 1377)):
    ql = quest(q)  # the whole quest is guarded: without its objective creature the core logs an error and zeroes the objective
    head, vals = ql[2].split(') VALUES (', 1)
    assert vals.endswith(');')
    ql[2] = head + ') SELECT ' + vals[:-2] + f' FROM `creature_template` WHERE `entry` = {cr};'
    s += ql
    s += link('gameobject_queststarter', BOARDS, q, ('creature_template', cr))
    s += link('gameobject_questender', BOARDS, q, ('creature_template', cr))
    s.append(f"DELETE FROM `hero_call_board_rotation` WHERE `QuestId` = {q};")
    s.append(f"INSERT INTO `hero_call_board_rotation` (`QuestId`, `ZoneId`) SELECT {q}, {zone} FROM `creature_template` WHERE `entry` = {cr};")
w('03_after_n5r', s)
print('written', OUT)

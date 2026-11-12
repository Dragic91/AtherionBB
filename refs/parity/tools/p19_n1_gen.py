#!/usr/bin/env python3
"""P19.N1: creature spawns at the Bronzebeard Questie-X points that have no spawn within 50 yd.

Usage (WSL): python3 -I p19_n1_gen.py <plan.json> <floors.json> <outdir>
plan.json comes from p19_n1_plan.py (TSV rows, 5-yd clusters, Z hints, client QuestSuperTrack nodes); floors.json from
the exploratory ground probe (point_ground_gap at several heights, floor = probe z - gap). Writes the SQL and a TSV of the
spawns (guid, entry, map, x, y, z, o, source) that the scenarios are generated from.
"""
import json
import math
import subprocess
import sys

PLAN, FLOORS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
MYSQL = ['bash', '-c', 'source /mnt/e/Bronzebeard/repo/server/scripts/common.sh; bb_mysql bb_world --raw -e "$1"', 'sql']  # SELECT only
GUID0 = 9619001  # P19.N1 range 9619001-9619099
MOVE_EGS = 9012005  # the Elder Guardian Spirit spawn that was meant for the four Valley of Trials sightings, 117 yd off them
# template defaults copied from each NPC's existing spawn: spawntimesecs, wander_distance, MovementType, equipment_id
COPY = {75118: (300, 0, 0, 0), 161792: (300, 0, 0, 0), 161783: (300, 0, 0, 0), 254000: (300, 0, 0, 0), 161809: (300, 5, 1, 1)}
NAMES = {75118: "Beginner's Book of Ascension", 161792: 'Elder Guardian Spirit', 161783: 'Aberrant Flesh Remnant',
         254000: 'Efry Cogspark', 161809: 'Grimtotem Marauder'}
ZONES = {14: 'Durotar', 17: 'The Barrens', 3430: 'Eversong Woods', 1: 'Dun Morogh', 141: 'Teldrassil', 85: 'Tirisfal Glades',
         3524: 'Azuremyst Isle', 215: 'Mulgore', 148: 'Darkshore', 130: 'Silverpine Forest', 38: 'Loch Modan', 3433: 'Ghostlands',
         3525: 'Bloodmyst Isle', 44: 'Redridge Mountains', 331: 'Ashenvale', 10: 'Duskwood', 40: 'Westfall', 1243: 'Shadowglen',
         1244: 'Valley of Trials', 2030: 'Sinister Lair', 1245: 'Camp Narache'}


def sql(q):
    r = subprocess.run(MYSQL + [q], capture_output=True, text=True, check=True)
    return [l.split('\t') for l in r.stdout.splitlines() if l]


def floor_of(probes):
    """First surface at or below the hint: the +4 probe, else the next higher one, when it hit (0 <= gap <= 50)."""
    by = {o: (f, g) for o, f, g in probes}
    for o in (4, 0, 12, 40):
        if o in by and 0 <= by[o][1] <= 50:
            return by[o][0], o
    raise SystemExit(f'no floor in {probes}')


def facing(e, m, x, y):
    """No source records an orientation. Service NPCs face the nearest other service NPC within 25 yd (they stand by
    trainers and innkeepers); mobs take the orientation of their nearest existing spawn; else 0."""
    if e in (75118, 254000):
        r = sql(f"select c.position_x,c.position_y from creature c join creature_template t on t.entry=c.id where c.map={m} and t.npcflag<>0 "
                f"and c.id<>{e} and c.position_x between {x}-25 and {x}+25 and position_y between {y}-25 and {y}+25 "
                f"order by pow(c.position_x-({x}),2)+pow(c.position_y-({y}),2) limit 1")
        if r:
            return round(math.atan2(float(r[0][1]) - y, float(r[0][0]) - x) % (2 * math.pi), 2), 'faces the nearest service NPC'
        return 0.0, 'no service NPC within 25 yd: orientation 0'
    r = sql(f"select orientation from creature where id={e} and map={m} order by pow(position_x-({x}),2)+pow(position_y-({y}),2) limit 1")
    return (round(float(r[0][0]), 2), 'orientation of its nearest existing spawn') if r else (0.0, 'orientation 0')


plan = json.load(open(PLAN))
floors = json.load(open(FLOORS))
rows, guid, egs_move = [], GUID0, None
for c in plan:
    e, m = c['entry'], c['map']
    if c.get('supertrack'):
        s = c['supertrack']
        x, y, z = s['x'], s['y'], s['z']
        src = f"client QuestSuperTrack node {s['node']} (quest {s['quest']}), {s['d']} yd from the Questie point"
    else:
        x, y = c['x'], c['y']
        z, o_used = floor_of(floors[f"{e} {m} {x} {y}"])
        z = round(z, 2)
        src = (f"Questie point{'s' if c['points'] > 1 else ''} ({c['points']} sighting{'s' if c['points'] > 1 else ''} within 5 yd, mean)"
               f", Z = map ground under it (probe at hint+{o_used}, hint = nearest spawn {c['hints'][0]['kind']}{c['hints'][0]['entry']} "
               f"at {c['hints'][0]['d']} yd)")
    o, osrc = facing(e, m, x, y)
    row = dict(entry=e, map=m, x=x, y=y, z=z, o=o, qzone=c['qzone'], source_row=c['source_row'], src=src, osrc=osrc,
               points=c['points'], qx=c['x'], qy=c['y'])
    if e == 161792 and c['qzone'] == 1244 and egs_move is None:
        row['guid'] = MOVE_EGS
        egs_move = row
    else:
        row['guid'] = guid
        guid += 1
    rows.append(row)

assert guid - GUID0 < 99
with open(f'{OUT}/rev_20261116_19_bb_p19_n1_01_questie_npc_spawns.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.N1 creature spawns at the Bronzebeard Questie-X points that had no spawn within 50 yd\n'
             '-- Fixes refs/parity/P19-creatures.tsv kind no_spawn_50yd for 75118 (26 points), 161792 (30), 161809 (6), 161783 (1),\n'
             '-- 254000 (1). Source: Questie-X-AscensionDB/Bronzebeard/AscensionNpcDB.lua (line per NPC below), map percent converted\n'
             '-- with the Questie uiMap / client WorldMapArea.dbc bounds (refs/parity/tools/parity.py to_world). Where the client has\n'
             "-- its own quest marker for the NPC (QuestSuperTrack.dbc -> SuperTrack.dbc: the book's quest 1903520, Efry Cogspark's\n"
             '-- 254005) that position and its Z are used. Otherwise Z is the map ground (Map::GetHeight from the .map/vmap data, read\n'
             '-- by an exploratory point_ground_gap probe) under the point at the layer of the nearest existing spawn. Repeat\n'
             '-- sightings within 5 yd are one creature. Orientation has no source (rule per row). Generated by\n'
             '-- refs/parity/tools/p19_n1_gen.py; idempotent (DELETE+INSERT of guid range 9619001-9619099, guarded UPDATE).\n'
             '-- Not spawned here (P19-N16-done.tsv): SAI-summoned 161762-161765, 161782, 161850-161852, 161854-161856; patrols whose\n'
             '-- waypoint path passes within 50 yd (161810, 161834); 30719 (template is a WotLK bomber, not the cached NPC);\n'
             '-- 1519, 6780, 162877 (live stream / client SuperTrack evidence or an empty area disagree with the single point).\n')
    fh.write('DELETE FROM `creature` WHERE `guid` BETWEEN 9619001 AND 9619099;\n')
    fh.write('INSERT INTO `creature` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `equipment_id`, `position_x`, '
             '`position_y`, `position_z`, `orientation`, `spawntimesecs`, `wander_distance`, `currentwaypoint`, `curhealth`, `curmana`, '
             '`MovementType`, `npcflag`, `unit_flags`, `dynamicflags`, `ScriptName`, `VerifiedBuild`, `CreateObject`, `Comment`) VALUES\n')
    new = [r for r in rows if r['guid'] != MOVE_EGS]
    for k, r in enumerate(new):
        st, wd, mt, eq = COPY[r['entry']]
        cm = (f"P19.N1 {NAMES[r['entry']]}, Questie {ZONES.get(r['qzone'], r['qzone'])} ({r['qx']}, {r['qy']}), "
              f"AscensionNpcDB.lua:{r['source_row']}; {r['src']}; {r['osrc']}").replace("'", "''")
        fh.write(f"({r['guid']}, {r['entry']}, {r['map']}, 0, 0, 1, 1, {eq}, {r['x']}, {r['y']}, {r['z']}, {r['o']}, {st}, {wd}, 0, 0, 0, {mt}, "
                 f"0, 0, 0, '', 0, 0, '{cm}'){';' if k == len(new) - 1 else ','}\n")
    if egs_move:
        r = egs_move
        cm = (f"P19.N1 Elder Guardian Spirit, Questie Valley of Trials ({r['qx']}, {r['qy']}, {r['points']} sightings), "
              f"AscensionNpcDB.lua:{r['source_row']}; {r['src']}").replace("'", "''")
        fh.write('-- The one existing Elder Guardian Spirit spawn was meant for these four sightings ("just south-west of the circle of\n'
                 '-- power") but stood 117 yd away; it moves onto them instead of a second spawn being added.\n')
        fh.write(f"UPDATE `creature` SET `position_x`={r['x']}, `position_y`={r['y']}, `position_z`={r['z']}, `Comment`='{cm}' "
                 f"WHERE `guid`={MOVE_EGS} AND `id`=161792;\n")
with open(f'{OUT}/n1_spawns.tsv', 'w', encoding='utf-8') as fh:
    fh.write('guid\tentry\tmap\tx\ty\tz\to\tqzone\tsource_row\tpoints\tsource\n')
    for r in rows:
        fh.write(f"{r['guid']}\t{r['entry']}\t{r['map']}\t{r['x']}\t{r['y']}\t{r['z']}\t{r['o']}\t{r['qzone']}\t{r['source_row']}\t{r['points']}\t{r['src']}; {r['osrc']}\n")
print(len(new), 'new spawns,', 1 if egs_move else 0, 'moved')

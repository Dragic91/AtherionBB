"""Manastorm S3 review 3, finding 3: Manastorm's encounters stay out of DungeonEncounter (a part of manastorm_load_checks.py).

Main's decision (MANASTORM_SERVER_PORT.md section 9, 2026-11-08): Manastorm's encounter rows are not appended to
DungeonEncounter. 362 appended rows would join our stock dungeons' encounter lists on 9 dungeons (the dungeon finder's boss
counts, instance info), on three of them sharing bits with ours. They go in a Manastorm table of their own, which only
RunApi reads (C_Manastorm.GetBoss, for the add-on's GetEncounterInfo). Our DungeonEncounter stays as it is, so nothing
moves: the 8 encounters that collide by id with ours keep their ids, and Manastorm.dbc word 3 keeps naming every one.
(The 8 moves of round 4, encounter_moves.tsv, are retired.)

The check:
  - no DungeonEncounter row is appended by any table of the port: agent 2's client and shared rows
    (assets_dbc_collisions.tsv: a row of status absent or collision is appended), the realm's DBC rows
    (native_map_difficulty.tsv, spell_index_rows.tsv);
  - on both sides, the realm's segment table and Manastorm.dbc, every segment's encounter equals its Manastorm.dbc row's
    word 3 (CoA disables a native segment whose encounter differs, ManastormDataStore.cpp:620-642; our realm and client read
    the same Manastorm.dbc, section 9).
--mutate encounters gives one segment another encounter.
Output: encounter_refs_server.tsv, every segment's encounter, its word 3, and what our DungeonEncounter holds at that id.
"""
from __future__ import annotations

import struct


def dbc_ids(path):
    b = path.read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    return {struct.unpack_from('<I', b, 20 + i * rs)[0]: struct.unpack_from(f'<{f}I', b, 20 + i * rs) for i in range(n)}


def regenerate(lc, out):
    """nothing of CoA's is read from the copy for this check any more"""
    return None


def check_encounters(lc, ours, mutate=False):
    D, OUT = lc.DATA, lc.OUT
    fails = []
    # 1. no DungeonEncounter row appended
    appended = [r for r in lc.read_tsv(D / 'assets_dbc_collisions.tsv')
                if r['table'] == 'DungeonEncounter' and r['status'].startswith(('absent', 'collision'))]
    if appended:
        fails.append(f'{len(appended)} DungeonEncounter rows appended by assets_dbc_collisions.tsv (agent 2), e.g. '
                     f'{",".join(r["id"] for r in appended[:5])}: the decision appends none')
    for name in ('native_map_difficulty.tsv', 'spell_index_rows.tsv'):
        for r in lc.read_tsv(D / name):
            t = r.get('dbc') or r.get('table')
            if t == 'DungeonEncounter' and (r.get('row') or r.get('id')):
                fails.append(f'{name}: appends DungeonEncounter {r.get("row") or r.get("id")}')
    # 2. word 3 equal to the segment's encounter, on both sides
    dbc = {int(r['segment_id']): int(r['dungeon_encounter_id'] or 0) for r in lc.read_tsv(D / 'dbc_Manastorm.tsv')}
    segs = [r for r in lc.read_tsv(D / 'custom_manastorm_segment.tsv') if r['final'] == 'module']
    ours_de = dbc_ids(lc.OUR_DBC / 'DungeonEncounter.dbc')
    rows = []
    victim = next(int(s['segment_id']) for s in segs if int(s['segment_id']) in dbc) if mutate else None
    if mutate:
        print(f'mutation: segment {victim} given encounter 6000, not its Manastorm.dbc word 3')
    for s in segs:
        sid = int(s['segment_id'])
        e = 6000 if sid == victim else int(s['dungeon_encounter_id'] or 0)
        w3 = dbc.get(sid)
        if w3 is None:
            st = 'no Manastorm.dbc row (disabled in native mode)' + ('' if s['enabled'] != '1' else ': ENABLED')
            if s['enabled'] == '1':
                fails.append(f'segment {sid}: enabled with no Manastorm.dbc row')
        elif w3 != e:
            st = f'DIFFERS: segment {e}, word 3 {w3}'
            fails.append(f'segment {sid}: encounter {e}, Manastorm.dbc word 3 {w3}')
        else:
            st = 'equal'
        o = ours_de.get(e)
        rows.append([sid, s['enabled'], e, '' if w3 is None else w3, st,
                     f'ours: map {o[1]} (our encounter keeps its id; Manastorm\'s is read from its own table)' if o else 'no row of ours',
                     'unchanged: no DungeonEncounter row appended; RunApi reads Manastorm\'s own encounter table (design section 9)'])
    lc.write_tsv(OUT / 'encounter_refs_server.tsv', ['segment', 'enabled', 'dungeon_encounter_id', 'Manastorm.dbc word 3', 'equal',
                                                      'our DungeonEncounter at that id', 'disposition'], rows)
    print(f'encounters: {len(segs)} segments, {sum(1 for r in rows if r[4] == "equal")} equal to their Manastorm.dbc word 3; '
          f'{len(appended)} DungeonEncounter rows appended by agent 2\'s table')
    for f in fails[:10]:
        print('FAIL encounters', f)
    return not fails

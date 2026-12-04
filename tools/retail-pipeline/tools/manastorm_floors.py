"""Manastorm S3 review 2, finding 1: the enabled native-map floors and their population (a part of manastorm_load_checks.py).

CoA runs its open-world floors on continents 0 and 1, in a private instance that loads the continent's database spawns
(ManastormMgr.cpp:5009, PrepareScriptedPrivateInstance; segment.MapId is the runtime map 0 or 1 when
runtime_map_override_enabled is 1). Main's decision: our floors run on their native maps (1761, 1762, 1767, 1769, 1770), and
the population is copied there as add-only rows. A copied spawn is CoA's continental spawn inside the native map's tile
footprint, with a new GUID, on the native map. Its waypoints, formations, pools, GUID-keyed SmartAI and every GUID-keyed row
come with it. Each map also gets an instance_template row, its graveyards and its DBC rows, and the floors' start teleports
point at it.

A tile's index fixes its world rectangle: adt_x = floor(32 - y / 533.333), adt_y = floor(32 - x / 533.333), WDT MAIN at
[adt_y][adt_x] (manastorm_maps.wdt_info lists (adt_x, adt_y)). A native map whose tiles equal its continent's at the same
indices (maps_coordinates.tsv, agent 2) puts every copied spawn on the same ground. A floor whose native map does not
match stays disabled, with that reason.

Inputs (CoA's side, committed; --live-coa writes them again from the repack copy, CoA's client WDTs and ADTs, and our
server's AreaTable.dbc):
  floor_tiles.tsv        each native map's tiles: continent, adt_x, adt_y, the chunks' area IDs, their zones
  floor_coa_spawns.tsv   CoA's creature and gameobject rows on the continent inside each footprint (whole rows)
  floor_coa_related.tsv  every row keyed by those GUIDs (addon, formations, pools, events, linked respawn, vehicle
                         accessories, spawn groups, GUID SmartAI, ...), the waypoint paths they name, the pools above
                         them, the graveyards in the footprint, and the graveyard links of every zone the tiles hold
Outputs:
  floor_population.tsv    per floor: native map, tile match, counts per table, role rows (segment_spawn rows), objective, teleport, verdict
  floor_spawn_remap.tsv   every copied spawn: CoA's GUID -> our new GUID on the native map; ours at CoA's GUID
  floor_role_remap.tsv    every role GUID of the 15 floors -> its copy
  floor_related_copy.tsv  per map and table: rows copied, how their keys are rewritten
  floor_graveyards.tsv    the engine table: per native map, zone and team, the copy graveyards a release in a run goes to
                          (OnPlayerBeforeChooseGraveyard); graveyard_zone gains no row (S3 review 5, finding 4)
  floor_graveyard_copies.tsv  the game_graveyard rows copied onto each map; floor_graveyard_b13.tsv the zones the old links touched
  floor_map_needs.tsv     everything else a dungeon map needs on our realm, per map, with its source and owner
  floor_teleports.tsv     the start teleports, rewritten to the native map
"""
from __future__ import annotations

import collections
import json
import math
import re
import struct
from pathlib import Path

TILE = 1600.0 / 3.0   # 533.333 yards
CONTINENT_NAME = {0: 'Azeroth', 1: 'Kalimdor'}

# The GUID-keyed tables, per spawn kind: (table, the columns holding a spawn GUID, an extra filter)
REL_CREATURE = [
    ('creature_addon', ('guid',), ''),
    ('creature_formations', ('leaderGUID', 'memberGUID'), ''),
    ('creature_movement_override', ('SpawnId',), ''),
    ('creature_multispawn', ('spawnId',), ''),
    ('creature_sparring', ('GUID',), ''),
    ('game_event_creature', ('guid',), ''),
    ('game_event_model_equip', ('guid',), ''),
    ('game_event_npc_vendor', ('guid',), ''),
    ('game_event_npcflag', ('guid',), ''),
    ('pool_creature', ('guid',), ''),
    ('vehicle_accessory', ('guid',), ''),
    ('custom_emote_marks', ('guid',), ''),
]
REL_GAMEOBJECT = [
    ('gameobject_addon', ('guid',), ''),
    ('game_event_gameobject', ('guid',), ''),
    ('pool_gameobject', ('guid',), ''),
    ('gameobject_scale', ('guid',), ''),
]


# Objectives with no persistent spawn, which CoA summons when the stage starts: entry -> (source, home position)
BOOTSTRAPPED = {
    7664: ('ManastormMgr.cpp:342-356, 553-636, 2714-2718: BootstrapRazelikhEncounter', (-11234.8, -2842.52, 157.92)),
}


def tile_of(x, y):
    return math.floor(32 - float(y) / TILE), math.floor(32 - float(x) / TILE)


def dbc_rows(path):
    b = Path(path).read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    return [struct.unpack_from(f'<{f}I', b, 20 + i * rs) for i in range(n)]


# --------------------------------------------------------------------------------------------
# --live-coa: CoA's side, written as the committed inputs
# --------------------------------------------------------------------------------------------
def regenerate(lc, out):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import manastorm_chain as mc
    import manastorm_maps as mm
    floors = enabled_native_floors(lc)
    coords = {int(r['map']): r for r in lc.read_tsv(lc.DATA / 'maps_coordinates.tsv')}
    coa = mc.chain('coa')
    cmap = mc.dbc('coa', 'Map')
    area_zone = {r[0]: (r[2] or r[0]) for r in dbc_rows(lc.OUR_DBC / 'AreaTable.dbc')}
    tile_rows = []
    for m in sorted({f['map'] for f in floors}):
        d = cmap.str(cmap.row(m), 1)
        cont = int(coords[m]['continent'].split()[0]) if m in coords and coords[m]['continent'][:1].isdigit() else -1
        _, tiles, _ = mm.wdt_info(coa.read('World\\Maps\\%s\\%s.wdt' % (d, d)))
        for (x, y) in sorted(tiles):
            terr = mm.tile_terrain(coa.read('World\\Maps\\%s\\%s_%d_%d.adt' % (d, d, x, y)))
            areas = sorted({c[2] for c in terr}) if terr else []
            zones = sorted({area_zone.get(a, a) for a in areas if a})
            tile_rows.append([m, d, cont, x, y, ','.join(map(str, areas)), ','.join(map(str, zones))])
    lc.write_tsv(out / 'floor_tiles.tsv', ['map', 'directory', 'continent', 'adt_x', 'adt_y', 'area_ids', 'zones'], tile_rows)
    tiles = load_tiles_rows(tile_rows)
    cdb = lc.coa_db()
    ccols = {t: cdb.columns('acore_world', t) for t in ('creature', 'gameobject')}
    spawn_rows, sets = [], {'creature': set(), 'gameobject': set()}
    for m, info in tiles.items():
        cont = info['continent']
        xs = [TILE * (32 - ty - 1) for (_, ty) in info['tiles']] + [TILE * (32 - ty) for (_, ty) in info['tiles']]
        ys = [TILE * (32 - tx - 1) for (tx, _) in info['tiles']] + [TILE * (32 - tx) for (tx, _) in info['tiles']]
        for kind in ('creature', 'gameobject'):
            where = (f'map={cont} AND position_x BETWEEN {min(xs) - 1} AND {max(xs) + 1} '
                     f'AND position_y BETWEEN {min(ys) - 1} AND {max(ys) + 1}')
            for r in cdb.select('acore_world', kind, ccols[kind], where):
                if tile_of(r['position_x'], r['position_y']) in info['tileset']:
                    spawn_rows.append([kind, m, r['guid'], json.dumps(r, separators=(',', ':'))])
                    sets[kind].add(int(r['guid']))
    lc.write_tsv(out / 'floor_coa_spawns.tsv', ['kind', 'native_map', 'guid', 'row'], spawn_rows)
    rel = []

    def grab(table, where):
        cols = cdb.columns('acore_world', table)
        if not cols:
            return []
        got = cdb.select('acore_world', table, cols, where)
        for r in got:
            rel.append([table, json.dumps(r, separators=(',', ':'))])
        return got

    def inlist(ids):
        return ','.join(map(str, sorted(ids))) or '0'
    for kind, rels in (('creature', REL_CREATURE), ('gameobject', REL_GAMEOBJECT)):
        ids = inlist(sets[kind])
        for table, cols, _ in rels:
            grab(table, ' OR '.join(f'`{c}` IN ({ids})' for c in cols))
        grab('spawn_group', f'spawnType={0 if kind == "creature" else 1} AND spawnId IN ({ids})')
        grab('smart_scripts', f'source_type={0 if kind == "creature" else 1} AND entryorguid IN ({inlist(-g for g in sets[kind])})')
    grab('linked_respawn', f'guid IN ({inlist(sets["creature"] | sets["gameobject"])}) OR linkedGuid IN ({inlist(sets["creature"] | sets["gameobject"])})')
    paths = {int(json.loads(r[1])['path_id']) for r in rel if r[0] == 'creature_addon' and json.loads(r[1]).get('path_id') not in (None, '0')}
    grab('waypoint_data', f'id IN ({inlist(paths)})')
    pools = {int(json.loads(r[1])['pool_entry']) for r in rel if r[0] in ('pool_creature', 'pool_gameobject')}
    seen = set()
    while pools - seen:
        new = pools - seen
        seen |= new
        for r in grab('pool_pool', f'pool_id IN ({inlist(new)})'):
            pools.add(int(r['mother_pool']))
    grab('pool_template', f'entry IN ({inlist(seen)})')
    for t in ('pool_creature', 'pool_gameobject'):   # every member of those pools, to see a pool the footprint splits
        cols = cdb.columns('acore_world', t)
        for r in cdb.select('acore_world', t, cols, f'pool_entry IN ({inlist(seen)})'):
            rel.append([t + ' (all members)', json.dumps(r, separators=(',', ':'))])
    grab('pool_pool', f'mother_pool IN ({inlist(seen)}) AND pool_id NOT IN ({inlist(seen)})')   # other children of those pools
    gys = []
    for m, info in tiles.items():
        for r in cdb.select('acore_world', 'game_graveyard', cdb.columns('acore_world', 'game_graveyard'), f'Map={info["continent"]}'):
            if tile_of(r['x'], r['y']) in info['tileset']:
                gys.append(int(r['ID']))
                rel.append(['game_graveyard', json.dumps(dict(r, _native_map=m), separators=(',', ':'))])
    zones = sorted({z for info in tiles.values() for z in info['zones']})
    grab('graveyard_zone', f'ID IN ({inlist(gys)}) OR GhostZone IN ({inlist(zones)})')
    linked_gy = {int(json.loads(r[1])['ID']) for r in rel if r[0] == 'graveyard_zone'} - set(gys)
    for r in cdb.select('acore_world', 'game_graveyard', cdb.columns('acore_world', 'game_graveyard'), f'ID IN ({inlist(linked_gy)})'):
        rel.append(['game_graveyard', json.dumps(dict(r, _native_map=''), separators=(',', ':'))])
    teles = {f['tele'] for f in floors}
    grab('game_tele', f'id IN ({inlist(teles)})')
    grab('instance_template', f'map IN ({inlist({f["map"] for f in floors})})')
    grab('instance_encounters', f'entry IN ({inlist({f["encounter"] for f in floors})})')
    for r in cdb.select('acore_world', 'creature_template', ['entry', 'name'],
                        f'entry IN ({inlist({f["objective"] for f in floors} | {f["runtime_objective"] for f in floors})})'):
        rel.append(['creature_template (objectives)', json.dumps(r, separators=(',', ':'))])
    lc.write_tsv(out / 'floor_coa_related.tsv', ['table', 'row'], rel)
    print(f'floors: --live-coa wrote {len(tile_rows)} tiles, {len(spawn_rows)} spawns, {len(rel)} related rows')


def load_tiles_rows(rows):
    tiles = {}
    for r in rows:
        m = int(r[0])
        t = tiles.setdefault(m, {'continent': int(r[2]), 'directory': r[1], 'tiles': [], 'tileset': set(), 'zones': set(), 'areas': set()})
        t['tiles'].append((int(r[3]), int(r[4])))
        t['tileset'].add((int(r[3]), int(r[4])))
        t['areas'] |= {int(a) for a in str(r[5]).split(',') if a}
        t['zones'] |= {int(z) for z in str(r[6]).split(',') if z}
    return tiles


def enabled_native_floors(lc):
    """The enabled segments whose native map is one of Ascension's zone copies (runtime_map_override_enabled = 1)."""
    out = []
    for r in lc.read_tsv(lc.DATA / 'custom_manastorm_segment.tsv'):
        if r['final'] == 'module' and r['enabled'] == '1' and r['runtime_map_override_enabled'] == '1' and int(r['map_id']) >= 1760:
            out.append({'segment': int(r['segment_id']), 'map': int(r['map_id']), 'runtime_map': int(r['runtime_map_id']),
                        'track': int(r['difficulty']), 'encounter': int(r['dungeon_encounter_id']),
                        'objective': int(r['objective_creature_entry']), 'runtime_objective': int(r['runtime_objective_creature_entry'] or 0),
                        'tele': int(r['start_game_tele_id'])})
    return out


# --------------------------------------------------------------------------------------------
# The check
# --------------------------------------------------------------------------------------------
def check_floors(lc, ours, mutate=False):
    mode, mutate = mutate, mutate in (True, 'floors')
    D, OUT = lc.DATA, lc.OUT
    floors = enabled_native_floors(lc)
    tiles = load_tiles_rows([[r['map'], r['directory'], r['continent'], r['adt_x'], r['adt_y'], r['area_ids'], r['zones']]
                             for r in lc.read_tsv(lc.prior('floor_tiles.tsv'))])
    coords = {int(r['map']): r for r in lc.read_tsv(D / 'maps_coordinates.tsv')}
    spawns = collections.defaultdict(dict)   # kind -> guid -> row
    native_of = {}
    for r in lc.read_tsv(lc.prior('floor_coa_spawns.tsv')):
        spawns[r['kind']][int(r['guid'])] = json.loads(r['row'])
        native_of[(r['kind'], int(r['guid']))] = int(r['native_map'])
    rel = collections.defaultdict(list)
    for r in lc.read_tsv(lc.prior('floor_coa_related.tsv')):
        rel[r['table']].append(json.loads(r['row']))
    fails = []
    if mutate:
        roles = [r for r in lc.read_tsv(D / 'custom_manastorm_segment_spawn.tsv') if r['final'] == 'module' and int(r['segment_id']) == floors[0]['segment']]
        g = int(roles[0]['spawn_guid'])
        row = spawns['creature'].get(g) or spawns['gameobject'].get(g)
        row['position_x'] = str(float(row['position_x']) + 20 * TILE)   # twenty tiles south: outside every footprint
        print(f'mutation: role GUID {g} of segment {floors[0]["segment"]} moved twenty tiles out of map {floors[0]["map"]}\'s footprint')

    # the 26 maps whose tiles equal a continent's (agent 2)
    def matches(m):
        c = coords.get(m)
        return bool(c) and c['continent'][:1] in '01' and c['tiles_compared'] not in ('', '0') and int(c['tiles_equal']) * 2 >= int(c['tiles_compared'])

    # spawns in the footprint, as the map actually holds them (a mutated row leaves it)
    inside = collections.defaultdict(lambda: collections.defaultdict(set))   # map -> kind -> guids
    for kind, rows in spawns.items():
        for g, r in rows.items():
            m = native_of[(kind, g)]
            if tile_of(r['position_x'], r['position_y']) in tiles[m]['tileset']:
                inside[m][kind].add(g)
    # our side at CoA's GUIDs, and the templates the copies need
    ours_at = {}
    for kind, idcol_try in (('creature', 'id'), ('gameobject', 'id')):
        idcol = 'id1' if kind == 'creature' and 'id1' in ours.columns(ours.schema, 'creature') else 'id'
        gl = sorted(spawns[kind])
        for i in range(0, len(gl), 3000):
            for r in ours.select(ours.schema, kind, ['guid', idcol, 'map', 'position_x', 'position_y', 'position_z'],
                                 f'guid IN ({",".join(map(str, gl[i:i + 3000])) or "0"})'):
                ours_at[(kind, int(r['guid']))] = r
                r['id'] = r.pop(idcol)
    entries = {k: sorted({int(r['id']) for r in rows.values()}) for k, rows in spawns.items()}
    our_templates = {}
    for kind, tbl in (('creature', 'creature_template'), ('gameobject', 'gameobject_template')):
        e = entries.get(kind, [])
        our_templates[kind] = {int(r[0]) for i in range(0, len(e), 3000)
                               for r in ours.query(f'SELECT entry FROM {tbl} WHERE entry IN ({",".join(map(str, e[i:i + 3000])) or "0"})', ours.schema)}
    # Manastorm's own templates (the extract's closure): copied with their template, which the S5 migration adds
    ms_templates = {'creature': {int(r['key']) for r in lc.read_tsv(D / 'creatures.tsv') if r['table'] == 'creature_template'},
                    'gameobject': {int(r['key']) for r in lc.read_tsv(D / 'gameobjects.tsv') if r['table'] == 'gameobject_template'}}
    # a footprint spawn of an entry neither ours nor Manastorm's is CoA's own world content (Classic+ and Ascension ports:
    # lumber trees, harvest nodes, CoA's NPCs): section 1b ports Manastorm, not CoA's realm, so it is not copied
    excluded = collections.defaultdict(lambda: collections.defaultdict(set))
    for m in inside:
        for kind in list(inside[m]):
            for g in sorted(inside[m][kind]):
                e = int(spawns[kind][g]['id'])
                if e not in our_templates[kind] and e not in ms_templates[kind]:
                    inside[m][kind].discard(g)
                    excluded[m][kind].add(g)
    # new GUIDs, dense above our top and above every proposed range of world_id_ranges.tsv
    tops = {}
    for kind in ('creature', 'gameobject'):
        top = int(ours.query(f'SELECT MAX(guid) FROM {kind}', ours.schema)[0][0])
        for r in lc.read_tsv(D / 'world_id_ranges.tsv'):
            if r['table'] == kind and '-' in (r['proposed new range for the collisions'] or '') and r['proposed new range for the collisions'][0].isdigit():
                top = max(top, int(r['proposed new range for the collisions'].split('-')[1]))
        tops[kind] = top
    remap, rows_out = {}, []
    for kind in ('creature', 'gameobject'):
        nxt = tops[kind] + 1
        for m in sorted(inside):
            for g in sorted(inside[m][kind]):
                remap[(kind, g)] = nxt
                nxt += 1
        # none of the new GUIDs may exist in ours
        lo, hi = tops[kind] + 1, nxt - 1
        if hi >= lo:
            used = ours.query(f'SELECT COUNT(*) FROM {kind} WHERE guid BETWEEN {lo} AND {hi}', ours.schema)[0][0]
            if int(used):
                fails.append(f'{kind}: {used} of the new GUIDs {lo}-{hi} exist in ours')
    for (kind, g), new in sorted(remap.items(), key=lambda x: x[1]):
        r = spawns[kind][g]
        m = native_of[(kind, g)]
        o = ours_at.get((kind, g))
        if o is None:
            ostat = 'absent in ours (a spawn CoA added or kept)'
        else:
            dist = sum((float(o[k]) - float(r[k])) ** 2 for k in ('position_x', 'position_y', 'position_z')) ** 0.5
            ostat = 'same in ours' if o['id'] == r['id'] and o['map'] == r['map'] and dist <= 1.0 else \
                f'ours differs (entry {o["id"]}, map {o["map"]}, {dist:.1f} yd apart)'
        has_t = int(r['id']) in our_templates[kind]
        mask = int(r.get('spawnMask') or 1)
        rows_out.append([m, kind, g, r['id'], new, r['position_x'], r['position_y'], r['position_z'], '%d,%d' % tile_of(r['position_x'], r['position_y']),
                         mask if mask & 1 else f'{mask} -> {mask | 1} (difficulty 0 must load it)', ostat,
                         'yes' if has_t else "Manastorm's own (the S5 migration adds the template)", 'copied'])
    for m in sorted(excluded):
        for kind in sorted(excluded[m]):
            for g in sorted(excluded[m][kind]):
                r = spawns[kind][g]
                rows_out.append([m, kind, g, r['id'], '', r['position_x'], r['position_y'], r['position_z'],
                                 '%d,%d' % tile_of(r['position_x'], r['position_y']), r.get('spawnMask'), '', 'no',
                                 "excluded: CoA's own world content, neither ours nor Manastorm's (section 1b)"])
    lc.write_tsv(OUT / 'floor_spawn_remap.tsv', ['native_map', 'kind', "CoA's guid (continent)", 'entry', 'our new guid (native map)',
                                                  'x', 'y', 'z', 'adt tile', 'spawnMask', 'ours at that guid (ale_world)', 'template in ours',
                                                  'disposition'], rows_out)

    # role GUIDs
    roles = [r for r in lc.read_tsv(D / 'custom_manastorm_segment_spawn.tsv') if r['final'] == 'module']
    role_rows = []
    by_floor = {f['segment']: f for f in floors}
    role_count = collections.Counter()
    for r in roles:
        s = int(r['segment_id'])
        if s not in by_floor:
            continue
        g = int(r['spawn_guid'])
        kind = 'creature' if g in spawns['creature'] else 'gameobject' if g in spawns['gameobject'] else None
        new = remap.get((kind, g)) if kind else None
        if new is None:
            fails.append(f'segment {s}: role GUID {g} is not a spawn in map {by_floor[s]["map"]}\'s footprint')
        role_count[s] += 1
        e = (spawns.get(kind) or {}).get(g, {}).get('id')
        role_rows.append([s, by_floor[s]['map'], r['flags'], r['enabled'], g, kind or 'none', e, new or 'NONE: not in the footprint'])
    lc.write_tsv(OUT / 'floor_role_remap.tsv', ['segment', 'native_map', 'role flags', 'role enabled', "CoA's role guid (continent)",
                                                 'kind', 'entry', 'our copy on the native map'], role_rows)

    # related rows, copied and rewritten
    gmap = {}
    for (kind, g), new in remap.items():
        gmap.setdefault(kind, {})[g] = new
    cg, og = gmap.get('creature', {}), gmap.get('gameobject', {})
    rel_counts = collections.Counter()
    rule = {}

    def per_map(kind, guid):
        return native_of.get((kind, guid))
    excl = {k: {g for m in excluded for g in excluded[m][k]} for k in ('creature', 'gameobject')}

    def why_not(kind, keys):
        return ('of an excluded spawn (CoA\'s own world content): not copied' if any(k in excl[kind] for k in keys)
                else 'a member outside the footprint: not copied')
    our_events = {int(r[0]) for r in ours.query('SELECT eventEntry FROM game_event', ours.schema)}
    for table, cols, _ in REL_CREATURE + REL_GAMEOBJECT:
        kind = 'creature' if (table, cols, _) in REL_CREATURE else 'gameobject'
        gm = cg if kind == 'creature' else og
        for r in rel.get(table, []):
            keys = [int(r[c]) for c in cols if r.get(c) not in (None, '')]
            if table.startswith('game_event_') and abs(int(r['eventEntry'])) not in our_events and all(k in gm for k in keys):
                # main's S5 decision: a link to an event CoA added (ours has no event of that id) is CoA's own world content
                rel_counts[(None, f"{table} (of an event CoA added, which ours lacks: not copied, CoA's own world content)")] += 1
                continue
            if all(k in gm for k in keys):
                rel_counts[(per_map(kind, keys[0]), table)] += 1
                rule[table] = ', '.join(cols) + ' -> the copies\' GUIDs'
            else:
                rel_counts[(None, f'{table} ({why_not(kind, keys)})')] += 1
    group_maps = collections.defaultdict(set)
    for r in rel.get('spawn_group', []):
        kind = 'creature' if r['spawnType'] == '0' else 'gameobject'
        gm = cg if kind == 'creature' else og
        if int(r['spawnId']) in gm:
            rel_counts[(per_map(kind, int(r['spawnId'])), 'spawn_group')] += 1
            group_maps[int(r['groupId'])].add(per_map(kind, int(r['spawnId'])))
            rule['spawn_group'] = ("spawnId -> the copy's GUID; groupId -> ours for CoA's group (floor_spawn_groups.tsv, "
                                   "pipeline/ledger/spawn_groups.tsv)")
        else:
            rel_counts[(None, f'spawn_group ({why_not(kind, [int(r["spawnId"])])})')] += 1
    for r in rel.get('smart_scripts', []):
        kind = 'creature' if r['source_type'] == '0' else 'gameobject'
        g = -int(r['entryorguid'])
        if g in (cg if kind == 'creature' else og):
            rel_counts[(per_map(kind, g), 'smart_scripts')] += 1
            rule['smart_scripts'] = 'GUID rows: entryorguid -> minus the copy\'s GUID; id and link kept (the key is new)'
        else:
            rel_counts[(None, f'smart_scripts ({why_not(kind, [g])})')] += 1
    for r in rel.get('linked_respawn', []):
        lt = int(r['linkType'])   # 0 creature-creature, 1 creature-go, 2 go-go, 3 go-creature
        a = cg if lt in (0, 1) else og
        b = cg if lt in (0, 3) else og
        ka, kb = ('creature' if lt in (0, 1) else 'gameobject'), ('creature' if lt in (0, 3) else 'gameobject')
        if not ({int(r['guid'])} & (set(a) | excl[ka]) or {int(r['linkedGuid'])} & (set(b) | excl[kb])):
            continue   # fetched for a GUID of the other kind (creature and gameobject GUIDs are separate spaces)
        if int(r['guid']) in a and int(r['linkedGuid']) in b:
            rel_counts[(per_map('creature' if lt in (0, 1) else 'gameobject', int(r['guid'])), 'linked_respawn')] += 1
            rule['linked_respawn'] = 'guid and linkedGuid -> the copies\''
        else:
            rel_counts[(None, 'linked_respawn (one side outside the footprint or excluded: not copied; the copy respawns on its own)')] += 1
    # waypoints: a path whose rows equal ours is shared (its id kept); otherwise copied under the copy's GUID * 10
    paths = collections.defaultdict(list)
    for r in rel.get('waypoint_data', []):
        paths[int(r['id'])].append(r)
    our_paths = collections.defaultdict(list)
    pl = sorted(paths)
    for i in range(0, len(pl), 2000):
        for r in ours.select(ours.schema, 'waypoint_data', ['id', 'point', 'position_x', 'position_y', 'position_z'],
                             f'id IN ({",".join(map(str, pl[i:i + 2000])) or "0"})'):
            our_paths[int(r['id'])].append(r)
    path_owner = {}
    for r in rel.get('creature_addon', []):
        if r.get('path_id') not in (None, '0') and int(r['guid']) in cg:
            path_owner[int(r['path_id'])] = int(r['guid'])

    def same_path(a, b):
        ka = sorted((int(x['point']), round(float(x['position_x']), 1), round(float(x['position_y']), 1)) for x in a)
        kb = sorted((int(x['point']), round(float(x['position_x']), 1), round(float(x['position_y']), 1)) for x in b)
        return ka == kb
    wp_top = int(ours.query('SELECT MAX(id) FROM waypoint_data', ours.schema)[0][0])
    copied_paths = []
    for p, pts in paths.items():
        if p not in path_owner:
            rel_counts[(None, 'waypoint_data paths of excluded spawns: not copied')] += 1
            continue
        m = per_map('creature', path_owner[p])
        if same_path(pts, our_paths.get(p, [])):
            rel_counts[(m, 'waypoint_data paths shared (ours equal: the id is kept)')] += 1
        else:
            new_id = cg[path_owner[p]] * 10
            copied_paths.append(new_id)
            if new_id <= wp_top:
                fails.append(f'path {p}: its new id {new_id} is not above our top waypoint id {wp_top}')
            rel_counts[(m, 'waypoint_data paths copied (CoA\'s points differ from ours or ours lacks the path)')] += 1
            rel_counts[(m, 'waypoint_data points copied')] += len(pts)
    rule['waypoint_data paths copied (CoA\'s points differ from ours or ours lacks the path)'] = \
        f'id -> the copy\'s GUID * 10 (above our top {wp_top}); creature_addon.path_id follows'
    missing_paths = set(path_owner) - set(paths)
    for p in missing_paths:
        fails.append(f'path {p} named by a copied creature_addon has no waypoint_data in CoA')
    # pools: a pool with a copied member, and every pool above it, gets a new entry dense above our top
    members = collections.defaultdict(lambda: [0, 0, 0])   # pool -> [copied, excluded, outside the footprint]
    for t, kind in (('pool_creature (all members)', 'creature'), ('pool_gameobject (all members)', 'gameobject')):
        gm = cg if kind == 'creature' else og
        for r in rel.get(t, []):
            g = int(r['guid'])
            members[int(r['pool_entry'])][0 if g in gm else 1 if g in excl[kind] else 2] += 1
    mother = collections.defaultdict(set)
    for r in rel.get('pool_pool', []):
        mother[int(r['pool_id'])].add(int(r['mother_pool']))
    used = {p for p, c in members.items() if c[0]}
    frontier = set(used)
    while frontier:
        nxt_ = set()
        for p in frontier:
            nxt_ |= mother.get(p, set()) - used
        used |= nxt_
        frontier = nxt_
    pool_top = int(ours.query('SELECT MAX(entry) FROM pool_template', ours.schema)[0][0])
    ms_pools = set()
    for d in lc.rows_of('spawns.tsv', 'pool_creature', {'pool_creature': ['guid', 'pool_entry', 'chance', 'description']}):
        ms_pools.add(int(d['pool_entry']))
    pool_new = {p: pool_top + 1 + i for i, p in enumerate(sorted(used))}
    clash = sorted(set(pool_new.values()) & ms_pools)
    if clash:
        fails.append(f'pools: new entries {clash[:5]} are pools the Manastorm extract names')
    split = [p for p in sorted(used) if members[p][0] and (members[p][1] or members[p][2])]
    rel_counts[(None, f'pool_template (pools with a copied member, and their mothers; new entries '
                      f'{pool_top + 1}-{pool_top + len(used)})')] = len(used)
    rel_counts[(None, 'pool_template (pools whose members are all excluded or outside: not copied)')] = len(members) - len(used & set(members))
    rel_counts[(None, 'pool_template (split: copied members beside excluded or outside ones; the copy keeps max_limit)')] = len(split)
    rule['pool_template'] = f'a new entry per pool, {pool_top + 1} on; pool_pool and pool_creature / pool_gameobject point at it'
    for r in rel.get('pool_pool', []):
        if int(r['pool_id']) in pool_new and int(r['mother_pool']) in pool_new:
            rel_counts[(None, 'pool_pool')] += 1   # main's S5 decision: the links between copied pools (a mother spawns its children)
    rule['pool_pool'] = "pool_id and mother_pool -> the copied pools' new entries"
    # spawn groups (main's S5 decision): a group with a copied member is ported with CoA's flags under an id of ours from the
    # ledger, so a manual-spawn group stays manual. CoA's template row is read from its tree's SQL (the extract holds none).
    groups = {}
    rx_g = re.compile(r"\((\d+),\s*'((?:[^']|'')*)',\s*(\d+)\)")
    for f in sorted((lc.REF / 'data' / 'sql').rglob('*.sql')):
        tx = f.read_text(encoding='utf-8', errors='replace')
        for m_ in re.finditer(r'INSERT INTO `spawn_group_template`[^;]*;', tx):
            for g_ in rx_g.finditer(m_.group(0)):
                if int(g_.group(1)) in group_maps:   # the last file in name order wins, as CoA's updater applies them
                    groups[int(g_.group(1))] = (g_.group(2).replace("''", "'"), int(g_.group(3)),
                                                f'{f.relative_to(lc.REF).as_posix()}:{tx.count(chr(10), 0, m_.start() + g_.start()) + 1}')
    ledger = {}
    lp = lc.REPO / 'pipeline' / 'ledger' / 'spawn_groups.tsv'
    if lp.exists():
        for ln in lp.read_text(encoding='utf-8').splitlines():
            if ln and not ln.startswith('#'):
                k_, v_ = ln.split('\t')
                ledger[k_] = int(v_)
    our_groups = {int(r[0]) for r in ours.query('SELECT groupId FROM spawn_group_template', ours.schema)}
    group_rows = []
    for g, ms in sorted(group_maps.items()):
        if g not in groups:
            fails.append(f"spawn group {g}: a copied spawn names it and no spawn_group_template row of CoA's tree defines it")
            continue
        if len(ms) > 1:
            fails.append(f'spawn group {g}: copied members on {len(ms)} native maps (a group is one map)')
        ours_id = ledger.get(f'manastorm:spawn_group_template:{g}')
        if ours_id is None:
            fails.append(f'spawn group {g}: no id in pipeline/ledger/spawn_groups.tsv (manastorm:spawn_group_template:{g})')
        elif ours_id in our_groups:
            fails.append(f"spawn group {g}: the ledger's id {ours_id} is a group of ours")
        nm, fl, src_ = groups[g]
        group_rows.append([g, ours_id, nm, fl, src_, ','.join(map(str, sorted(ms)))])
        rel_counts[(None, 'spawn_group_template')] += 1
    rule['spawn_group_template'] = "CoA's row (name and flags) under the ledger's id"
    lc.write_tsv(OUT / 'floor_spawn_groups.tsv', ["CoA's group", 'our group (pipeline/ledger/spawn_groups.tsv)', "CoA's groupName",
                                                  "CoA's groupFlags", "CoA's row", 'native maps'], group_rows)
    # graveyards: those in the footprint copied onto the map; each zone of the tiles linked to a copy on its map
    gy_top = int(ours.query('SELECT MAX(ID) FROM game_graveyard', ours.schema)[0][0])
    gyl, gy_new, nxt = [], {}, gy_top + 1
    in_fp = [r for r in rel.get('game_graveyard', []) if r.get('_native_map') not in ('', None)]
    for r in sorted(in_fp, key=lambda r: (int(r['_native_map']), int(r['ID']))):
        gy_new[(int(r['_native_map']), int(r['ID']))] = nxt
        nxt += 1
    links = collections.defaultdict(list)   # zone -> [(graveyard, faction)]
    for r in rel.get('graveyard_zone', []):
        links[int(r['GhostZone'])].append((int(r['ID']), int(r['Faction'])))
    gy_pos = {int(r['ID']): r for r in rel.get('game_graveyard', [])}
    # Main's decision (S3 review 5, finding 4): no graveyard_zone link at all, since a link is realm-wide and would send a
    # stock death to a native map (GameGraveyard.cpp:146-172, 212-221). The copies stay as game_graveyard rows, and inside a
    # run instance on a native floor the engine picks one through PlayerScript::OnPlayerBeforeChooseGraveyard
    # (PlayerScript.h:678, called first in GetClosestGraveyard, GameGraveyard.cpp:96-103) from this table: per native map,
    # zone and team, the copies a release may go to, the nearest to the player (as GetClosestGraveyard's same-map search).
    area_names = {}
    b_ = (lc.OUR_DBC / 'AreaTable.dbc').read_bytes()
    _, n_, f_, rs_, _ = struct.unpack('<4s4I', b_[:20])
    sb_ = b_[20 + n_ * rs_:]
    for row in dbc_rows(lc.OUR_DBC / 'AreaTable.dbc'):
        o_ = row[11]   # AreaName_lang[0] (enUS)
        area_names[row[0]] = sb_[o_:sb_.index(b'\0', o_)].decode('utf-8', 'replace') if o_ < len(sb_) else ''
    copy_rows, eng_rows, touched = [], [], collections.defaultdict(set)
    for m, info in sorted(tiles.items()):
        copies = {g: n for (mm_, g), n in gy_new.items() if mm_ == m}
        if not copies:
            fails.append(f'map {m}: no graveyard in its footprint: a release would leave the map')
        for g, n in sorted(copies.items()):
            p_ = gy_pos[g]
            copy_rows.append([m, g, n, p_['x'], p_['y'], p_['z'], p_.get('Comment')])
        for z in sorted(info['zones']):
            own = [(g, f) for g, f in links.get(z, []) if g in copies]
            touched[z].add(m)
            how = {}
            for team, tname in ((469, 'Alliance'), (67, 'Horde')):
                mine = sorted(copies[g] for g, f in own if f in (0, team))
                orig = sorted(g for g, f in own if f in (0, team))
                if mine:
                    how[team] = (mine, orig, "CoA's link for this zone and team, onto the copy")
                elif own:
                    how[team] = (sorted(copies[g] for g, f in own), sorted(g for g, f in own),
                                 "CoA links this zone for the other team only: its copies (CoA's own release of this team left the "
                                 "map and failed the run)")
                elif copies:
                    zx = [TILE * (32 - ty - 0.5) for (tx, ty) in info['tiles']]
                    zy = [TILE * (32 - tx - 0.5) for (tx, ty) in info['tiles']]
                    cx, cy = sum(zx) / len(zx), sum(zy) / len(zy)
                    g = min(copies, key=lambda g: (float(gy_pos[g]['x']) - cx) ** 2 + (float(gy_pos[g]['y']) - cy) ** 2)
                    how[team] = ([copies[g]], [g], f'CoA links zone {z} to {",".join(str(x) for x, _ in links.get(z, [])) or "no graveyard"}, '
                                 f'none in the footprint: the copy nearest the footprint\'s centre')
                if mode == 'graveyards' and m == 1761 and z == 267 and team == 469:
                    how.pop(team, None)
                    print('mutation: map 1761 zone 267 has no Alliance graveyard in the engine table')
                if team not in how:
                    fails.append(f'map {m} zone {z}: no graveyard copy for the {tname}: a release would leave the map')
                    continue
                c_, o_, h_ = how[team]
                eng_rows.append([m, z, area_names.get(z, ''), tname, ','.join(map(str, c_)), ','.join(map(str, o_)), h_])
    lc.write_tsv(OUT / 'floor_graveyards.tsv', ['native_map', 'zone', 'zone name', 'team', 'graveyard copies (our ids; the nearest '
                                                 'to the player is chosen)', "CoA's graveyards they copy", 'why'], eng_rows)
    lc.write_tsv(OUT / 'floor_graveyard_copies.tsv', ['native_map', "CoA's graveyard", 'our new graveyard (game_graveyard.ID)', 'x', 'y',
                                                      'z', 'Comment'], copy_rows)
    lc.write_tsv(OUT / 'floor_graveyard_b13.tsv', ['zone', 'zone name', 'native maps that hold it', 'B13'],
                 [[z, area_names.get(z, ''), ','.join(map(str, sorted(ms))),
                   'a stock death here, Alliance and Horde, goes where S0 sends it: graveyard_zone gains no row']
                  for z, ms in sorted(touched.items())])
    # teleports
    tele = {int(r['id']): r for r in rel.get('game_tele', [])}
    tele_rows = []
    for t in sorted({f['tele'] for f in floors}):
        r = tele.get(t)
        m = next(f['map'] for f in floors if f['tele'] == t)
        if not r:
            fails.append(f'game_tele {t}: absent in CoA')
            continue
        inside_fp = tile_of(r['position_x'], r['position_y']) in tiles[m]['tileset']
        if not inside_fp:
            fails.append(f'game_tele {t}: not inside map {m}\'s tiles')
        tele_rows.append([t, r['name'], r['map'], m, r['position_x'], r['position_y'], r['position_z'], r['orientation'],
                          'yes' if inside_fp else 'NO', 'added (our realm has no such id; ours stop at 1996): map rewritten to the native map, '
                          'position unchanged (the tiles are the continent\'s)'])
    lc.write_tsv(OUT / 'floor_teleports.tsv', ['game_tele', 'name', "CoA's map", 'our map', 'x', 'y', 'z', 'o', 'inside the native tiles',
                                                'disposition'], tele_rows)
    # what else a dungeon map needs
    it = {int(r['map']): r for r in rel.get('instance_template', [])}
    ie = {int(r['entry']) for r in rel.get('instance_encounters', [])}
    needs = []
    for m in sorted(tiles):
        r = it.get(m)
        needs += [
            [m, 'Map.dbc row (server and client)', 'Ascension\'s row (instance type 1, entrance map -1)', 'main: assets_dbc_rows.tsv lists it', 'listed'],
            [m, 'MapDifficulty.dbc row, difficulty 0', 'CoA\'s server DBC has rows for difficulties 0-2 (5 players); ours has none for this map',
             'main: not in assets_dbc_rows.tsv: MapManager::CanPlayerEnter refuses a dungeon map with no MapDifficulty for the difficulty '
             '(MapMgr.cpp:150, GetDownscaledMapDifficultyData)', "written: native_map_difficulty.tsv, field by field from CoA's server DBC and Ascension's client (they agree); main adds them to the shared DBC rows"],
            [m, 'instance_template', f'CoA: parent {r["parent"]}, script \'{r["script"]}\', allowMount {r["allowMount"]}' if r else 'CoA has none',
             'agent 1, S5 migration: CoA\'s row (MapInstanced.cpp:192 aborts without one; MapMgr.cpp:145 refuses entry)', 'carried' if r else 'OWED'],
            [m, 'instance_encounters', 'CoA has none for the floors\' encounter IDs' if not ie else 'CoA: ' + ','.join(map(str, sorted(ie))),
             'none needed: a floor\'s objective is counted by the run engine, not by an instance script\'s encounter credit', 'not needed'],
            [m, 'AreaTable rows', f'the tiles carry stock area IDs: {len(tiles[m]["areas"])} areas in {len(tiles[m]["zones"])} zones '
             f'({",".join(map(str, sorted(tiles[m]["zones"])))})',
             'none to add: the zone and area come from the tiles; a release in a run takes its graveyard from floor_graveyards.tsv (the engine\'s choice); graveyard_zone gains no row', 'not needed'],
            [m, 'graveyards', f'{sum(1 for (mm_, _) in gy_new if mm_ == m)} copied', 'agent 1, S5 migration (floor_graveyard_copies.tsv)', 'carried'],
            [m, 'server map, vmap and mmap files', 'extracted from Ascension\'s map', 'main / agent 2 (MANASTORM_MPQ_DEPLOYMENT.md "The server")', 'planned'],
            [m, 'spawns', f'{len(inside[m]["creature"])} creatures, {len(inside[m]["gameobject"])} gameobjects copied',
             'agent 1, S5 migration (floor_spawn_remap.tsv)', 'carried'],
        ]
    lc.write_tsv(OUT / 'floor_map_needs.tsv', ['native_map', 'need', 'what CoA has', 'who adds it, and why', 'status'], needs)
    rel_rows = [[m if m is not None else 'all', t, n, '' if 'not copied' in t else rule.get(t, rule.get(t.split(' (')[0], ''))] for (m, t), n in
                sorted(rel_counts.items(), key=lambda x: (str(x[0][0]), x[0][1]))]
    lc.write_tsv(OUT / 'floor_related_copy.tsv', ['native_map', 'table', 'rows', 'keys rewritten'], rel_rows)
    # per floor
    pop = []
    coa_obj = {int(r['entry']): r['name'] for r in rel.get('creature_template (objectives)', [])}
    obj_all = sorted({f['objective'] for f in floors} | {f['runtime_objective'] for f in floors})
    ours_obj = {int(r[0]) for r in ours.query(f'SELECT entry FROM creature_template WHERE entry IN ({",".join(map(str, obj_all))})', ours.schema)}
    for f in floors:
        m = f['map']
        ok_map = matches(m)
        objective_copies = sum(1 for g in inside[m]['creature'] if int(spawns['creature'][g]['id']) == f['runtime_objective'])
        boot = BOOTSTRAPPED.get(f['runtime_objective'])
        if boot and objective_copies == 0:
            at = tile_of(boot[1][0], boot[1][1])
            if at not in tiles[m]['tileset']:
                fails.append(f'segment {f["segment"]}: its objective {f["runtime_objective"]} is summoned at {boot[1]}, outside map {m}\'s tiles')
            objective_copies = f'0 spawns: summoned by CoA\'s bootstrap ({boot[0]}) at {boot[1]}, inside tile {at[0]},{at[1]}; its map test (0) becomes {m}'
        elif ok_map and not objective_copies:
            fails.append(f'segment {f["segment"]}: its objective {f["runtime_objective"]} has no spawn in map {m}\'s footprint')
        if f['runtime_objective'] not in ours_obj:
            fails.append(f'segment {f["segment"]}: its objective {f["runtime_objective"]} has no template in ours')
        obj_text = (f'{f["runtime_objective"]} {coa_obj.get(f["runtime_objective"], "")} (CoA\'s runtime objective, a stock creature); '
                    f'{f["objective"]} (the segment\'s native-map objective) is in ours: {"yes" if f["objective"] in ours_obj else "no"}, '
                    f'in CoA: {"yes " + coa_obj[f["objective"]] if f["objective"] in coa_obj else "no"}')
        verdict = ('enabled: runs on its native map with the copied population' if ok_map else
                   'DISABLED: its native map\'s tiles are not the continent\'s, so the continent\'s spawns would stand on other ground')
        pop.append([f['segment'], m, tiles[m]['directory'], f'{tiles[m]["continent"]} {CONTINENT_NAME.get(tiles[m]["continent"], "")}', f['track'],
                    'yes: ' + coords[m]['tiles_equal'] + ' of ' + coords[m]['tiles_compared'] + ' tiles equal' if ok_map else 'no',
                    len(tiles[m]['tiles']), len(inside[m]['creature']), len(inside[m]['gameobject']),
                    f"{len(excluded[m]['creature'])} creatures, {len(excluded[m]['gameobject'])} gameobjects", role_count[f['segment']],
                    obj_text, objective_copies, f['tele'], f['encounter'], verdict])
    lc.write_tsv(OUT / 'floor_population.tsv', ['segment', 'native map', 'directory', 'continent', 'track', 'tiles equal the continent\'s (agent 2)',
                                                 'tiles', 'creatures copied (map)', 'gameobjects copied (map)',
                                                 "excluded: CoA's own world content (map)", 'role rows (segment_spawn)', 'objective entry',
                                                 'objective spawns copied', 'start game_tele', 'dungeon encounter', 'verdict'], pop)
    print(f'floors: {len(floors)} enabled native floors on maps {sorted(tiles)}; copies: '
          f'{sum(len(v["creature"]) for v in inside.values())} creatures, {sum(len(v["gameobject"]) for v in inside.values())} gameobjects; '
          f"excluded as world content of CoA's own {sum(len(v['creature']) + len(v['gameobject']) for v in excluded.values())}; "
          f'{sum(role_count.values())} role rows (segment_spawn rows of the enabled floors; {len({r[4] for r in role_rows})} distinct role GUIDs); {len(split)} pools split by the footprint; {len(gy_new)} graveyards')
    fails += native_map_dbc(lc, set(tiles), tiles)
    fails += floor_id_ranges(lc, ours, remap, pool_new, gy_new, copied_paths, pool_top, gy_top, wp_top)
    fails += service_npcs(lc, ours, spawns, remap, native_of, rel, mode == 'services')
    for x in fails[:10]:
        print('FAIL floors', x)
    return not fails, remap, native_of


# --------------------------------------------------------------------------------------------
# The DBC rows the native maps need (review 2 follow-up 2): native_map_difficulty.tsv
# --------------------------------------------------------------------------------------------
MAPDIFF_FIELDS = (['ID', 'MapID', 'Difficulty'] + [f'AreaTriggerText_lang[{i}]' for i in range(16)] +
                  ['AreaTriggerText_flags', 'ResetTime', 'MaxPlayers', 'Difficultystring'])
MAPDIFF_STR = set(range(3, 19)) | {22}
MAP_FIELDS = (['ID', 'Directory', 'InstanceType', 'Flags', 'PVP'] + [f'MapName_lang[{i}]' for i in range(16)] +
              ['MapName_flags', 'AreaTableID'] + [f'MapDescription0_lang[{i}]' for i in range(16)] + ['MapDescription0_flags'] +
              [f'MapDescription1_lang[{i}]' for i in range(16)] +
              ['MapDescription1_flags', 'LoadingScreenID', 'MinimapIconScale', 'CorpseMapID', 'CorpseX', 'CorpseY',
               'TimeOfDayOverride', 'ExpansionID', 'RaidOffset', 'MaxPlayers'])
MAP_STR = {1} | set(range(5, 21)) | set(range(23, 39)) | set(range(40, 56))
MAP_FLOAT = {58, 60, 61}
# what our realm reads of each (DBCfmt.h:87-88, DBCStructure.h:1360-1424): the rest is the client's
MAP_SERVER = {0, 2, 3, 5, 22, 57, 59, 60, 61, 63, 65}
MAPDIFF_SERVER = {1, 2, 3, 20, 21}


def native_map_dbc(lc, maps, tiles):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import manastorm_chain as mc
    out, fails = [], []

    def value(d, i, col, strs, floats):
        if col in strs:
            return d.str(i, col)
        if col in floats:
            return '%g' % d.f32(i, col)
        return str(d.i32(i, col))
    srv = {t: mc.Dbc((lc.COA_DBC / f'{t}.dbc').read_bytes(), t) for t in ('Map', 'MapDifficulty')}
    cli = {t: mc.dbc('coa', t) for t in ('Map', 'MapDifficulty')}
    ours_srv = {t: mc.Dbc((lc.OUR_DBC / f'{t}.dbc').read_bytes(), t) for t in ('Map', 'MapDifficulty', 'AreaTable', 'LiquidType')}
    ours_cli = {t: mc.dbc('ours', t) for t in ('Map', 'MapDifficulty')}
    for table, fields, strs, floats, server_reads in (('MapDifficulty', MAPDIFF_FIELDS, MAPDIFF_STR, set(), MAPDIFF_SERVER),
                                                      ('Map', MAP_FIELDS, MAP_STR, MAP_FLOAT, MAP_SERVER)):
        s, c = srv[table], cli[table]
        if table == 'Map':
            rows = [(m, m) for m in maps]
        else:
            rows = sorted((s.u32(i, 0), s.u32(i, 1)) for i in range(s.count) if s.u32(i, 1) in maps)
            if len({(s.u32(s.row(r), 1), s.u32(s.row(r), 2)) for r, _ in rows if s.u32(s.row(r), 2) == 0}) != len(maps):
                fails.append('MapDifficulty: not every native map has a difficulty-0 row in CoA\'s server DBC')
        for rid, m in rows:
            si, ci = s.row(rid), c.row(rid) if c else None
            taken_cli = ours_cli[table].row(rid) is not None
            taken_srv = ours_srv[table].row(rid) is not None
            if table == 'MapDifficulty':
                idnote = ('the row ID is free in our client' if not taken_cli else
                          'the row ID is TAKEN in our client: the client row needs a new ID (our realm indexes MapDifficulty by map and '
                          'difficulty, DBCStores.cpp:426, so the realm keeps CoA\'s)')
            else:
                idnote = 'the map ID is free in our client and realm' if not (taken_cli or taken_srv) else 'the map ID is TAKEN'
            if table == 'MapDifficulty' and taken_cli:
                fails.append(f'MapDifficulty {rid}: the ID is taken in our client')
            if table == 'Map' and (taken_cli or taken_srv):
                fails.append(f'Map {rid}: taken')
            for col, name in enumerate(fields):
                sv = value(s, si, col, strs, floats)
                cv = value(c, ci, col, strs, floats) if ci is not None else None
                if col in strs and not sv and not cv:
                    continue   # an empty locale string
                src = ("CoA's server DBC and Ascension's client agree" if cv == sv else
                       f"CoA's server DBC (Ascension's client: {cv!r})" if cv is not None else "CoA's server DBC (no client row)")
                out.append([table, rid, m, col, name, sv, src, 'realm and client' if col in server_reads else 'client',
                            idnote if col == 0 else ''])
    # AreaTable: the tiles' areas (floor_tiles.tsv); each a stock area of ours, or a row to add
    at = ours_srv['AreaTable']
    for m in sorted(maps):
        for a_ in sorted(tiles[m]['areas']):
            if not a_:
                continue
            have = at.row(a_) is not None
            out.append(['AreaTable', a_, m, '', '(row)', '', "the tiles' MCNK area ID", 'realm and client',
                        'ours has it (a stock 3.3.5 area): no row to add' if have else 'MISSING in ours: a row to add from CoA\'s AreaTable'])
            if not have:
                fails.append(f'AreaTable {a_} (map {m}): absent in ours')
    for m in sorted(maps):
        for lq in (2, 5):
            out.append(['LiquidType', lq, m, '', '(row)', '', "the tiles' MH2O (maps_own.tsv)", 'realm and client',
                        'ours has it: no row to add' if ours_srv['LiquidType'].row(lq) is not None else 'MISSING in ours'])
    for m in sorted(maps):
        out.append(['DungeonEncounter', '', m, '', '(none)', '', '', 'client',
                    "the realm reads none for these maps: no instance_encounters row names the floors' encounters (floor_map_needs.tsv); the "
                    "client's rows are agent 2's (assets_dbc_rows.tsv)"])
        out.append(['WorldMapArea, LoadingScreens, ZoneMusic, minimap', '', m, '', '(client)', '', '', 'client',
                    "client only: agent 2's (assets_dbc_rows.tsv, maps_minimap.tsv)"])
    lc.write_tsv(lc.OUT / 'native_map_difficulty.tsv', ['dbc', 'row', 'map', 'field', 'name', 'value', 'source', 'read by', 'note'], out)
    print(f'native map DBC rows: {sum(1 for r in out if r[0] == "MapDifficulty" and r[3] == 0)} MapDifficulty rows, '
          f'{sum(1 for r in out if r[0] == "Map" and r[3] == 0)} Map rows, {len(out)} lines')
    return fails


# --------------------------------------------------------------------------------------------
# Service NPCs on the native copies (review 3 finding 5): floor_service_npcs.tsv, floor_service_overlay.tsv
# --------------------------------------------------------------------------------------------
NPC_FLAGS = [(0x1, 'gossip'), (0x2, 'quest giver'), (0x10, 'trainer'), (0x20, 'class trainer'), (0x40, 'profession trainer'),
             (0x80, 'vendor'), (0x100, 'ammo vendor'), (0x200, 'food vendor'), (0x400, 'poison vendor'), (0x800, 'reagent vendor'),
             (0x1000, 'repair'), (0x2000, 'flight master'), (0x4000, 'spirit healer'), (0x8000, 'spirit guide'),
             (0x10000, 'innkeeper'), (0x20000, 'banker'), (0x40000, 'petitioner'), (0x80000, 'tabard designer'),
             (0x100000, 'battlemaster'), (0x200000, 'auctioneer'), (0x400000, 'stable master'), (0x800000, 'guild banker'),
             (0x1000000, 'spell click'), (0x2000000, 'player vehicle'), (0x4000000, 'mailbox')]
SERVICE = 0x7FFFFFF & ~0x3   # every flag but gossip and quest giver (UnitDefines.h:321-348)
# Main's decision (review 4): a run instance strips the binding and travel services, never the spirit healer or guide
STRIP = 0x10000 | 0x2000 | 0x100000   # innkeeper, flight master, battlemaster
STRIP_REASON = ("main's decision (S3 review 4): in a run instance the run type's template copy strips innkeeper, flight master and "
                "battlemaster; the spirit healer and spirit guide stay, because Creature::Create shows them to ghosts only through "
                "IsSpiritHealer() / IsSpiritGuide() (Creature.cpp:1240), and a stripped one would end resurrection; the rest stay, "
                "as on CoA's continent")


def names(f):
    return ', '.join(n for b, n in NPC_FLAGS if f & b)


def service_npcs(lc, ours, spawns, remap, native_of, rel, mutate=False):
    """every copied spawn whose effective npcflag (spawn's if non-zero, else the template's, ObjectMgr.cpp:1659-1668; OR the
    game events', Creature.cpp:606) has a service flag; the run's overlay strips the five"""
    entries = sorted({int(spawns['creature'][g]['id']) for (k, g) in remap if k == 'creature'})
    tmpl = {}
    for i in range(0, len(entries), 2000):
        part = ','.join(map(str, entries[i:i + 2000]))
        for r in ours.query(f'SELECT entry, name, npcflag FROM creature_template WHERE entry IN ({part})', ours.schema):
            tmpl[int(r[0])] = (r[1], int(r[2] or 0))
    ev = collections.defaultdict(int)
    for r in rel.get('game_event_npcflag', []):
        ev[int(r['guid'])] |= int(r['npcflag'] or 0)
    rows, over, fails = [], {}, []
    for (k, g), new in sorted(remap.items(), key=lambda x: x[1]):
        if k != 'creature':
            continue
        s = spawns['creature'][g]
        e = int(s['id'])
        nm, tf = tmpl.get(e, ('', 0))
        sf = int(s.get('npcflag') or 0)
        eff = (sf or tf) | ev.get(g, 0)
        if not eff & SERVICE:
            continue
        strip = eff & STRIP
        run = eff & ~STRIP
        rows.append([native_of[(k, g)], g, new, e, nm, tf, sf, ev.get(g, 0), eff, names(eff & SERVICE), names(strip) or '',
                     run, ('stripped in a run: ' + names(strip)) if strip else 'kept: no binding or travel service'])
        if strip:
            if tf & STRIP:
                over[('template', e)] = [e, nm, 'creature_template.npcflag', tf, tf & ~STRIP]
            if sf & STRIP:
                over[('spawn', new)] = [new, nm, 'creature.npcflag (the copy\'s own row)', sf, sf & ~STRIP]
            if ev.get(g, 0) & STRIP:
                over[('event', new)] = [new, nm, 'game_event_npcflag.npcflag (the copy\'s row)', ev[g], ev[g] & ~STRIP]
    if mutate:
        victim = next(k for k in sorted(over) if k[0] == 'template')
        over.pop(victim)
        print(f'mutation: the overlay row stripping {victim[1]} is dropped')
    # a spirit healer or guide keeps its flag in a run (Creature.cpp:1240: ghosts see it only through that flag)
    for v in over.values():
        if (int(v[3]) & 0xC000) != (int(v[4]) & 0xC000):
            fails.append(f'{v[0]} ({v[1]}): {v[2]} loses its spirit healer or spirit guide flag in a run')
    # every stripped service must have its overlay row
    for r in rows:
        if r[10]:
            e, new, g = r[3], r[2], r[1]
            tf, sf, evf = r[5], r[6], r[7]
            need = ([('template', e)] if tf & STRIP and not sf else []) + ([('spawn', new)] if sf & STRIP else []) + \
                   ([('event', new)] if evf & STRIP else [])
            for key in need:
                if key not in over:
                    fails.append(f'copy {new} (entry {e}, {r[4]}): {names(r[8] & STRIP)} stripped with no overlay row ({key[0]})')
    lc.write_tsv(lc.OUT / 'floor_service_npcs.tsv', ['native_map', "CoA's guid", 'our copy', 'entry', 'name', 'template npcflag (ours)',
                                                      'spawn npcflag (CoA\'s row)', 'game event npcflag', 'effective npcflag', 'services',
                                                      'stripped in a run', 'npcflag in a run', 'disposition'], rows)
    lc.write_tsv(lc.OUT / 'floor_service_overlay.tsv', ['key', 'name', 'field', 'ours', 'in a run', 'class', 'reason'],
                 [v + ['kept', STRIP_REASON] for _, v in sorted(over.items(), key=lambda x: (x[0][0], x[0][1]))])
    by = collections.Counter()
    for r in rows:
        for b, n in NPC_FLAGS:
            if r[8] & b & SERVICE:
                by[n] += 1
    print(f'service NPCs: {len(rows)} copied spawns with a service ({", ".join(f"{n} {c}" for n, c in by.most_common())}); '
          f'{sum(1 for r in rows if r[10])} lose a binding or travel service in a run; {len(over)} overlay rows')
    return fails


# --------------------------------------------------------------------------------------------
# The native maps' id ranges (review 3): floor_id_ranges.tsv
# --------------------------------------------------------------------------------------------
TYPE_MAX = {'tinyint': 255, 'smallint': 65535, 'mediumint': 16777215, 'int': 4294967295, 'bigint': 18446744073709551615}


def floor_id_ranges(lc, ours, remap, pool_new, gy_new, copied_paths, pool_top, gy_top, wp_top):
    """every id the copies take, against our top before them and the ceiling the column's type allows"""
    def ceiling(table, col):
        r = ours.query(f"SELECT DATA_TYPE, COLUMN_TYPE FROM information_schema.columns WHERE table_schema=DATABASE() "
                       f"AND table_name='{table}' AND column_name='{col}'", ours.schema)
        if not r:
            return '?', None
        dt, ct = r[0][0].lower(), r[0][1].lower()
        mx = TYPE_MAX.get(dt)
        if mx and 'unsigned' not in ct:
            mx = mx // 2
        return ct, mx
    tops = {}
    for t, c in (('creature', 'guid'), ('gameobject', 'guid')):
        tops[t] = int(ours.query(f'SELECT MAX({c}) FROM {t}', ours.schema)[0][0])
    rows, fails = [], []
    spans = [
        ('creature GUIDs', 'creature', 'guid', sorted(n for (k, _), n in remap.items() if k == 'creature'), tops['creature']),
        ('gameobject GUIDs', 'gameobject', 'guid', sorted(n for (k, _), n in remap.items() if k == 'gameobject'), tops['gameobject']),
        ('pools', 'pool_template', 'entry', sorted(pool_new.values()), pool_top),
        ('graveyards', 'game_graveyard', 'ID', sorted(gy_new.values()), gy_top),
        ('waypoint paths (copied)', 'waypoint_data', 'id', sorted(copied_paths), wp_top),
    ]
    for label, t, c, ids, top in spans:
        ct, mx = ceiling(t, c)
        lo, hi = (ids[0], ids[-1]) if ids else ('', '')
        note = ''
        if ids and mx is not None and hi > mx:
            fails.append(f'{label}: {hi} exceeds {t}.{c} ({ct}, at most {mx})')
            note = 'EXCEEDS the column'
        if ids and lo <= top:
            fails.append(f'{label}: {lo} is not above our top {top}')
        rows.append([label, f'{t}.{c}', len(ids), lo, hi, top, ct, mx if mx is not None else '?',
                     note or (f'{mx - hi} left above the copies' if ids and mx is not None else '')])
    lc.write_tsv(lc.OUT / 'floor_id_ranges.tsv', ['what', 'column', 'ids', 'first', 'last', 'our top before the copies',
                                                   'column type', 'ceiling', 'note'], rows)
    print('floor id ranges: ' + '; '.join(f'{r[0]} {r[3]}-{r[4]} (ceiling {r[7]})' for r in rows))
    return fails

"""Manastorm S5: the data migrations, written from the committed extract and plan tables, and their rollbacks.

Every migration adds rows only (MANASTORM_DATABASE_MIGRATIONS.md "Rules"): no REPLACE, no UPDATE, no DELETE of a row it did
not write. Its rollback deletes exactly the keys it wrote. The order is the S5 order (data/s5_order.tsv, design section 12),
one migration per step, and the IDs are the plan's (the extract's own IDs, the floors' copies of floor_spawn_remap.tsv and
floor_id_ranges.tsv, the display ids assets_dbc_collisions.tsv moves, spell_renumber.tsv).

  python -I manastorm_s5_migrate.py --write    write server/sql/manastorm/{apply,rollback}/NN_*.sql and the tables below
  python -I manastorm_s5_migrate.py --check    build everything in memory and compare with the committed files; fails on a
                                               difference, a key our live realm already holds, a count that differs from
                                               the plan without its reason, or a statement other than INSERT in an apply
                                               file and DELETE by key in a rollback
  --mutate collision | count | replace | ref | script | checklist | dbc | catalogue | catalogue_checklist | width | adjusted_text
           | dbc_needs
                                               one fault each (must fail; refused with --write)

Writes (with --write):
  data/counts.tsv           per migration and table: the rows written, the plan's (s5_order.tsv) and the extract's, and why
                            they differ
  data/s5_columns.tsv       per table: our live columns the migration writes, CoA's columns dropped, ours left to default
  data/s5_pending.tsv       every planned table no migration writes yet, and why
  data/s5_column_types.tsv  our column types of every column a migration writes (live: information_schema, read only; the
                            module's tables: its schema), so the value check also runs offline (manastorm_s5_driver.py check)
  data/s5_dbc_needs.tsv     every DBC id a written row names (display, model, map, map difficulty, faction, vehicle, extended
                            cost, currency, spell) and what has it: our stock store, S5.4's realm-read rows, or step 3's
                            spells; the driver's preflight checks the target realm's own store for each before a run
  data/s5_dbc_rows.tsv      S5.4: every shared DBC row the S5 order brings (the realm's and the client's; main packs them), its
                            source and our id; its counts equal the plan's

Our live world database is read only (SELECT through manastorm_load_checks.OurRealm), for the column lists and the
collision check. Nothing is applied here: server/sql/manastorm/s5_driver.py applies, rolls back and compares (B8, S5.1).
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import manastorm_load_checks as lc  # noqa: E402
import manastorm_catalogue as mcat  # noqa: E402

REPO = HERE.parents[2]
DATA = REPO / 'docs' / 'manastorm' / 'data'
MIG = REPO / 'server' / 'sql' / 'manastorm'
CHUNK = 400
RENUMBER = {int(r['spell']): int(r['new id']) for r in lc.read_tsv(DATA / 'spell_renumber.tsv')} \
    if (DATA / 'spell_renumber.tsv').exists() else {}


class Block:
    """One table's rows in one migration, in our column names, with the key the rollback deletes by."""

    def __init__(self, table, key, rows, source, note=''):
        self.table, self.key, self.rows, self.source, self.note = table, tuple(key), rows, source, note


def esc(v):
    if v is None:
        return 'NULL'
    s = str(v)
    return "'" + s.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace('\r', '\\r').replace('\0', '\\0') + "'"


def moved_ids(table):
    """display / record ids the asset plan moves: CoA's id -> ours."""
    out = {}
    for r in lc.read_tsv(DATA / 'assets_dbc_collisions.tsv'):
        if r['table'] == table and r['proposed_id'] and r['proposed_id'] != r['id']:
            out[int(r['id'])] = int(r['proposed_id'])
    return out


def coa_cols():
    return {r['table'].lower(): r['columns'].split(',') for r in lc.read_tsv(DATA / 'table_columns.tsv')}


def db_rows(kind_file, table, cols, keys=None, keycol=None):
    """the extract's current rows of a table (the repack's, 'db'), optionally only those whose keycol is in keys."""
    rows = lc.rows_of(kind_file, table, cols)
    if keys is not None:
        rows = [r for r in rows if str(r[keycol]) in keys]
    return rows


def strip(row):
    return {k: v for k, v in row.items() if not k.startswith('_')}


# ---------------------------------------------------------------------------------------------------------------- 02
def dbc_blocks(ctx, migration):
    """S5.4: the shared DBC rows our realm reads from its *_dbc world tables (DBCStores.cpp LoadDBC: the file, then the table), built
    by manastorm_dbc.py from s5_dbc_rows.tsv, those of one migration (manastorm_dbc.REALM_MIGRATION). CurrencyTypes is a server DBC
    file instead (s5_pending.tsv; manastorm_dbc.py's text)."""
    import manastorm_dbc as mdbc

    def columns_of(table):
        return [(r[0], r[1]) for r in ctx.ours.query(
            'SELECT column_name, column_type FROM information_schema.columns WHERE table_schema = '
            f"'{ctx.ours.schema}' AND table_name = '{table}' ORDER BY ordinal_position", ctx.ours.schema)]
    return [Block(t, key, rows, src) for t, key, rows, src in mdbc.realm_blocks(columns_of, migration=migration)]


def m02_dbc(ctx):
    return dbc_blocks(ctx, '02')


def m03c_spelldifficulty(ctx):
    return dbc_blocks(ctx, '03c')


# ---------------------------------------------------------------------------------------------------------------- 03
def m03_spells(ctx):
    cols = ctx.cols
    # the appended spells' bindings AzerothCore's base does not hold, and the module's rows CoA's database holds (lc.rows_of keeps
    # those only), each pair once, as manastorm_s5_order.py counts them
    rows = [{'spell_id': r['spell_id'], 'ScriptName': r['ScriptName']} for r in lc.read_tsv(DATA / 'spell_script_bindings.tsv')
            if not r['where it is defined'].startswith('ours binds it already')]
    rows += [{'spell_id': d['spell_id'], 'ScriptName': d['ScriptName']} for d in lc.rows_of('spells.tsv', 'spell_script_names', cols)]
    base = ctx.base('spell_script_names', 2)
    seen, out = set(), []
    for r in rows:
        if (str(r['spell_id']), r['ScriptName']) in base:
            continue
        r['spell_id'] = str(RENUMBER.get(int(r['spell_id']), int(r['spell_id'])))
        k = (r['spell_id'], r['ScriptName'])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return [Block('spell_script_names', ('spell_id', 'ScriptName'), out,
                  'spell_script_bindings.tsv (the appended spells\' bindings) and spells.tsv spell_script_names')]


# ---------------------------------------------------------------------------------------------------------------- 04
def m04_maps(ctx):
    rel = ctx.related()
    rows = [strip(r) for r in rel.get('instance_template', [])]
    return [Block('instance_template', ('map',), rows, 'floor_coa_related.tsv instance_template (the native floors\' maps)')]


# ---------------------------------------------------------------------------------------------------------------- 05
def added_creature_entries(ctx):
    chk = (DATA.parent / 'MANASTORM_PARITY_CHECKLIST.md').read_text(encoding='utf-8')
    return set(re.findall(r'^\| `(\d+)` \| npc \|.*\| kept: CoA/Ascension creature added', chk, re.M))


def m05_templates(ctx):
    cols, blocks = ctx.cols, []
    entries = added_creature_entries(ctx)
    have = {str(d['entry']) for d in lc.rows_of('creatures.tsv', 'creature_template', cols)}
    for e in sorted(entries - have):
        ctx.fails.append(f'creature_template {e}: the checklist keeps it as an added creature, and CoA\'s database has no template for it')
    ents = entries & have
    owed = [r for r in lc.read_tsv(DATA / 'spell_index_coa_rows.tsv') if r.get("CoA's row (owed rows)")]
    ct = [strip(d) for d in lc.rows_of('creatures.tsv', 'creature_template', cols) if str(d['entry']) in ents]
    for r in owed:
        ct.append(json.loads(r["CoA's row (owed rows)"]))
    ents |= {str(r['entry']) for r in owed}
    blocks.append(Block('creature_template', ('entry',), ct, 'creatures.tsv creature_template (the added creatures) and '
                        'spell_index_coa_rows.tsv (the owed summon template)'))
    disp = moved_ids('CreatureDisplayInfo')
    models = [strip(d) for d in lc.rows_of('creatures.tsv', 'creature_template_model', cols) if str(d['CreatureID']) in ents]
    for r in owed:
        if r.get("CoA's creature_template_model rows (owed rows)"):
            models += json.loads(r["CoA's creature_template_model rows (owed rows)"])
    for m in models:
        d = int(m['CreatureDisplayID'])
        if d in disp:
            m['CreatureDisplayID'] = str(disp[d])
    blocks.append(Block('creature_template_model', ('CreatureID', 'Idx'), models,
                        'creatures.tsv creature_template_model, CreatureDisplayID moved by assets_dbc_collisions.tsv'))
    for t, k in (('creature_template_addon', ('entry',)), ('creature_template_spell', ('CreatureID', 'Index')),
                 ('creature_template_resistance', ('CreatureID', 'School')), ('creature_template_movement', ('CreatureId',)),
                 ('creature_equip_template', ('CreatureID', 'ID'))):
        kc = k[0]
        rows = [strip(d) for d in lc.rows_of('creatures.tsv', t, cols) if str(d[kc]) in ents]
        if t == 'creature_template_spell':
            for r in rows:
                r['Spell'] = str(RENUMBER.get(int(r['Spell']), int(r['Spell'])))
        blocks.append(Block(t, k, rows, f'creatures.tsv {t} of the added creatures'))
    mi = []
    coa_mi = {str(d['DisplayID']): strip(d) for d in lc.rows_of('creatures.tsv', 'creature_model_info', cols)}
    for r in lc.read_tsv(DATA / 'model_info_rows.tsv'):
        row = dict(coa_mi[r['CoA display']])
        row['DisplayID'] = r['our key']
        mi.append(row)
    blocks.append(Block('creature_model_info', ('DisplayID',), mi, 'model_info_rows.tsv (CoA\'s rows at the plan\'s display keys)'))
    gdisp = moved_ids('GameObjectDisplayInfo')
    gt = []
    for d in lc.rows_of('gameobjects.tsv', 'gameobject_template', cols):
        if (str(d['entry']),) in ctx.base('gameobject_template', 1):
            continue
        d = strip(d)
        if int(d['displayId']) in gdisp:
            d['displayId'] = str(gdisp[int(d['displayId'])])
        gt.append(d)
    gents = {r['entry'] for r in gt}
    blocks.append(Block('gameobject_template', ('entry',), gt, 'gameobjects.tsv gameobject_template not in AzerothCore\'s base, '
                        'displayId moved by assets_dbc_collisions.tsv'))
    blocks.append(Block('gameobject_template_addon', ('entry',),
                        [strip(d) for d in lc.rows_of('gameobjects.tsv', 'gameobject_template_addon', cols) if str(d['entry']) in gents],
                        'gameobjects.tsv gameobject_template_addon of those templates'))
    idisp = moved_ids('ItemDisplayInfo')
    own = {r['item'] for r in lc.read_tsv(DATA / 'pool_items.tsv') if r['status'].startswith("CoA's own item")}
    items = []
    for d in lc.rows_of('quests_loot_vendors.tsv', 'item_template', cols):
        if str(d['entry']) not in own:
            continue
        d = strip(d)
        if d.get('displayid') not in (None, '') and int(d['displayid']) in idisp:
            d['displayid'] = str(idisp[int(d['displayid'])])
        for i in range(1, 6):
            c = f'spellid_{i}'
            if d.get(c) not in (None, '', '0') and int(d[c]) in RENUMBER:
                d[c] = str(RENUMBER[int(d[c])])
        for col in ('name', 'description'):   # main's decision: a text of ours where CoA's does not fit (s5_adjusted_text.tsv)
            t = adjusted_texts().get(('item_template', str(d['entry']), col))
            if t is None:
                continue
            ctx.adjusted_used.add(('item_template', str(d['entry']), col))
            was, now = int(t["CoA's length"]), len(d.get(col) or '')
            if now != was:
                ctx.fails.append(f"item_template {d['entry']}.{col}: CoA's text is {now} characters, s5_adjusted_text.tsv was "
                                 f"written for {was}: read the new text and write ours again")
            if ctx.mutate != 'adjusted_text':
                d[col] = t['our text']
            elif not ctx.mutated_text:
                ctx.mutated_text = True
                print(f'mutation: item_template {d["entry"]} keeps CoA\'s {col} instead of ours')
        items.append(d)
    blocks.append(Block('item_template', ('entry',), items, 'pool_items.tsv "CoA\'s own item" rows of quests_loot_vendors.tsv, '
                        'displayid moved by assets_dbc_collisions.tsv'))
    return blocks


# ---------------------------------------------------------------------------------------------------------------- 06
def m06_spawns(ctx):
    cols, blocks = ctx.cols, []
    world = {r['table']: r for r in lc.read_tsv(DATA / 'world_id_ranges.tsv')}
    moved_go = {}
    for r in lc.read_tsv(DATA / 'world_id_ranges.tsv'):
        if r['table'] == 'gameobject' and r['colliding first keys']:
            top = int(r['our top (ale_world)'])
            for i, g in enumerate(k for k in r['colliding first keys'].split(';') if k):
                moved_go[int(g)] = top + 1 + i
    # CoA's own spawns (keys not in AzerothCore's base), then the native floors' copies
    cr = [strip(d) for d in lc.rows_of('spawns.tsv', 'creature', cols) if (str(d['guid']),) not in ctx.base('creature', 1)]
    go = []
    for d in lc.rows_of('gameobjects.tsv', 'gameobject', cols):
        if (str(d['guid']),) in ctx.base('gameobject', 1):
            continue
        d = strip(d)
        if int(d['guid']) in moved_go:
            d['guid'] = str(moved_go[int(d['guid'])])
        go.append(d)
    ctx.note('gameobject', f'{len(moved_go)} of CoA\'s gameobject GUIDs moved above our top (world_id_ranges.tsv): '
             + ', '.join(f'{a}->{b}' for a, b in sorted(moved_go.items())))
    remap = {}
    spawns = ctx.floor_spawns()
    for r in lc.read_tsv(DATA / 'floor_spawn_remap.tsv'):
        if r['disposition'] != 'copied':
            continue
        kind, g, new = r['kind'], int(r["CoA's guid (continent)"]), int(r['our new guid (native map)'])
        remap[(kind, g)] = new
        row = dict(spawns[kind][g])
        row['guid'], row['map'] = str(new), r['native_map']
        (cr if kind == 'creature' else go).append(row)
    ctx.remap = remap
    blocks.append(Block('creature', ('guid',), cr, 'spawns.tsv creature not in AzerothCore\'s base, and floor_spawn_remap.tsv\'s '
                        'copies (guid and map rewritten)'))
    blocks.append(Block('gameobject', ('guid',), go, 'gameobjects.tsv gameobject not in AzerothCore\'s base, and floor_spawn_remap.tsv\'s '
                        'copies (guid and map rewritten)'))
    blocks += floor_related(ctx, remap)
    # teleports: the module's own; the floors' start teleports onto their native maps
    ft = {r['game_tele']: r for r in lc.read_tsv(DATA / 'floor_teleports.tsv')}
    tele = []
    for d in lc.rows_of('areatriggers_teleports.tsv', 'game_tele', cols):
        if (d.get('_via') or '') and False:
            pass
    for r in lc.read_tsv(DATA / 'areatriggers_teleports.tsv'):
        if r['table'] != 'game_tele' or r.get('final') != 'module':
            continue
        d = json.loads(r['data'])
        d = dict(zip(cols['game_tele'], d)) if isinstance(d, list) else d
        if str(d['id']) in ft:
            d['map'] = ft[str(d['id'])]['our map']
        tele.append(d)
    blocks.append(Block('game_tele', ('id',), tele, 'areatriggers_teleports.tsv game_tele (the module\'s), the floors\' start '
                        'teleports onto their native maps (floor_teleports.tsv)'))
    return blocks


def floor_related(ctx, remap):
    """the native floors' related rows, their keys rewritten as manastorm_floors.check_floors counts them."""
    rel = ctx.related()
    cg = {g: n for (k, g), n in remap.items() if k == 'creature'}
    og = {g: n for (k, g), n in remap.items() if k == 'gameobject'}
    ranges = {r['what']: r for r in lc.read_tsv(DATA / 'floor_id_ranges.tsv')}
    out = collections.defaultdict(list)
    our_groups = {r[0] for r in ctx.ours.query('SELECT groupId FROM spawn_group_template', ctx.ours.schema)}
    our_events = {r[0] for r in ctx.ours.query('SELECT eventEntry FROM game_event', ctx.ours.schema)}
    # waypoints: a path shared with ours keeps its id; a copied one is the copy's GUID * 10 (floor_id_ranges.tsv's range)
    path_owner = {int(r['path_id']): int(r['guid']) for r in rel.get('creature_addon', [])
                  if r.get('path_id') not in (None, '0') and int(r['guid']) in cg}
    paths = collections.defaultdict(list)
    for r in rel.get('waypoint_data', []):
        paths[int(r['id'])].append(r)
    our_paths = collections.defaultdict(list)
    pl = sorted(paths)
    for i in range(0, len(pl), 2000):
        for r in ctx.ours.select(ctx.ours.schema, 'waypoint_data', ['id', 'point', 'position_x', 'position_y', 'position_z'],
                                 f'id IN ({",".join(map(str, pl[i:i + 2000])) or "0"})'):
            our_paths[int(r['id'])].append(r)

    def same_path(a, b):   # manastorm_floors.check_floors' rule: points and their places to a tenth of a yard
        ka = sorted((int(x['point']), round(float(x['position_x']), 1), round(float(x['position_y']), 1)) for x in a)
        kb = sorted((int(x['point']), round(float(x['position_x']), 1), round(float(x['position_y']), 1)) for x in b)
        return ka == kb
    wp_lo, wp_hi = int(ranges['waypoint paths (copied)']['first']), int(ranges['waypoint paths (copied)']['last'])
    path_new = {}
    for p, owner in path_owner.items():
        if p in paths and not same_path(paths[p], our_paths.get(p, [])):
            path_new[p] = cg[owner] * 10
            if not wp_lo <= path_new[p] <= wp_hi:
                ctx.fails.append(f"waypoint path {p}: the copy id {path_new[p]} is outside the floor_id_ranges.tsv range {wp_lo}-{wp_hi}")
    for p, n in path_new.items():
        for r in paths[p]:
            r = strip(r)
            r['id'] = str(n)
            out['waypoint_data'].append(r)
    for r in rel.get('creature_addon', []):
        if int(r['guid']) in cg:
            r = strip(r)
            r['guid'] = str(cg[int(r['guid'])])
            if r.get('path_id') not in (None, '0') and int(r['path_id']) in path_new:
                r['path_id'] = str(path_new[int(r['path_id'])])
            out['creature_addon'].append(r)
    for table, kcols, gm in (('creature_formations', ('leaderGUID', 'memberGUID'), cg), ('creature_multispawn', ('spawnId',), cg),
                             ('game_event_creature', ('guid',), cg), ('game_event_npc_vendor', ('guid',), cg),
                             ('game_event_npcflag', ('guid',), cg), ('gameobject_addon', ('guid',), og),
                             ('game_event_gameobject', ('guid',), og)):
        for r in rel.get(table, []):
            if table.startswith('game_event_') and str(abs(int(r['eventEntry']))) not in our_events:
                if all(int(r[c]) in gm for c in kcols if r.get(c) not in (None, '')):
                    ctx.set_apart(table, f"event {r['eventEntry']}: CoA's own game_event (ours stop at {max(map(int, our_events))}), not "
                                  "ported: CoA's own world content (design section 1b)" +
                                  (f", with CoA's own item {r['item']}" if r.get('item') else ''))
                continue
            if all(int(r[c]) in gm for c in kcols if r.get(c) not in (None, '')):
                r = strip(r)
                for c in kcols:
                    if r.get(c) not in (None, ''):
                        r[c] = str(gm[int(r[c])])
                out[table].append(r)
    # custom_emote_marks (main's S5 decision): no code reads it; what it records is the emote and stand state the copies'
    # creature_addon rows carry. Each mark of a copy is checked against that row; a copy with no addon row gets one.
    addon = {r['guid']: r for r in out['creature_addon']}
    for m in rel.get('custom_emote_marks', []):
        g = int(m['guid'])
        if g not in cg:
            continue
        a = addon.get(str(cg[g]))
        if a is None:
            out['creature_addon'].append({'guid': str(cg[g]), 'path_id': '0', 'mount': '0', 'bytes1': str(int(m['stand_state'])),
                                          'bytes2': '0', 'emote': str(int(m['emote'])), 'visibilityDistanceType': '0', 'auras': None})
            ctx.note('creature_addon', f'custom_emote_marks {g}: its copy {cg[g]} had no addon row; one written with its emote and stand state')
            ctx.ref('custom_emote_marks', ('table', 'custom_emote_marks'))
        elif int(a['emote']) != int(m['emote']) or int(a['bytes1']) & 0xFF != int(m['stand_state']):
            ctx.fails.append(f'custom_emote_marks {g}: emote {m["emote"]}, stand state {m["stand_state"]}; its copy {cg[g]}\'s creature_addon '
                             f'has emote {a["emote"]}, bytes1 {a["bytes1"]}')
        else:
            ctx.emote_marks.append(g)
    if ctx.emote_marks:
        ctx.note('custom_emote_marks', f"adjusted: custom_emote_marks -> creature_addon: the {len(ctx.emote_marks)} marks of copied spawns "
                 "are carried by the copies' own creature_addon rows (emote and stand state equal, each checked), so no row of the "
                 "table is written")
        ctx.ref('custom_emote_marks', ('table', 'custom_emote_marks'))
    groups = {int(r["CoA's group"]): r for r in lc.read_tsv(DATA / 'floor_spawn_groups.tsv')}
    for r in rel.get('spawn_group', []):
        gm = cg if r['spawnType'] == '0' else og
        if int(r['spawnId']) not in gm:
            continue
        g = groups.get(int(r['groupId']))
        if g is None or not g['our group (pipeline/ledger/spawn_groups.tsv)']:
            ctx.fails.append(f"spawn_group {r['groupId']}: a copied member's group has no id of ours (floor_spawn_groups.tsv)")
            continue
        r = strip(r)
        r['groupId'], r['spawnId'] = g['our group (pipeline/ledger/spawn_groups.tsv)'], str(gm[int(r['spawnId'])])
        out['spawn_group'].append(r)
    for g in groups.values():   # main's S5 decision: CoA's group, its flags kept (4: manual spawn), under the ledger's id
        out['spawn_group_template'].append({'groupId': g['our group (pipeline/ledger/spawn_groups.tsv)'],
                                            'groupName': g["CoA's groupName"], 'groupFlags': g["CoA's groupFlags"]})
    for r in rel.get('smart_scripts', []):
        gm = cg if r['source_type'] == '0' else og
        if -int(r['entryorguid']) in gm:
            r = strip(r)
            r['entryorguid'] = str(-gm[-int(r['entryorguid'])])
            out['smart_scripts'].append(r)
    # pools: every pool with a copied member and every pool above it, a new entry dense from floor_id_ranges.tsv's first
    members = collections.defaultdict(lambda: [0, 0])
    for t, gm in (('pool_creature (all members)', cg), ('pool_gameobject (all members)', og)):
        for r in rel.get(t, []):
            members[int(r['pool_entry'])][0 if int(r['guid']) in gm else 1] += 1
    mother = collections.defaultdict(set)
    for r in rel.get('pool_pool', []):
        mother[int(r['pool_id'])].add(int(r['mother_pool']))
    used = {p for p, c in members.items() if c[0]}
    frontier = set(used)
    while frontier:
        nxt = set()
        for p in frontier:
            nxt |= mother.get(p, set()) - used
        used |= nxt
        frontier = nxt
    first = int(ranges['pools']['first'])
    pool_new = {p: first + i for i, p in enumerate(sorted(used))}
    for r in rel.get('pool_template', []):
        if int(r['entry']) in pool_new:
            r = strip(r)
            r['entry'] = str(pool_new[int(r['entry'])])
            out['pool_template'].append(r)
    for t, src, gm in (('pool_creature', 'pool_creature (all members)', cg), ('pool_gameobject', 'pool_gameobject (all members)', og)):
        for r in rel.get(src, []):
            if int(r['guid']) in gm and int(r['pool_entry']) in pool_new:
                r = strip(r)
                r['guid'], r['pool_entry'] = str(gm[int(r['guid'])]), str(pool_new[int(r['pool_entry'])])
                out[t].append(r)
    for r in rel.get('pool_pool', []):
        if int(r['pool_id']) in pool_new and int(r['mother_pool']) in pool_new:
            r = strip(r)
            r['pool_id'], r['mother_pool'] = str(pool_new[int(r['pool_id'])]), str(pool_new[int(r['mother_pool'])])
            out['pool_pool'].append(r)
    # graveyards: the copies of floor_graveyard_copies.tsv, on their native maps
    for r in lc.read_tsv(DATA / 'floor_graveyard_copies.tsv'):
        out['game_graveyard'].append({'ID': r['our new graveyard (game_graveyard.ID)'], 'Map': r['native_map'], 'x': r['x'], 'y': r['y'],
                                      'z': r['z'], 'Comment': r['Comment']})
    keys = {'waypoint_data': ('id', 'point'), 'creature_addon': ('guid',), 'creature_formations': ('memberGUID',),
            'creature_multispawn': ('spawnId', 'entry'), 'game_event_creature': ('eventEntry', 'guid'),
            'game_event_npc_vendor': ('eventEntry', 'guid', 'item'), 'game_event_npcflag': ('eventEntry', 'guid'),
            'gameobject_addon': ('guid',), 'game_event_gameobject': ('eventEntry', 'guid'), 'custom_emote_marks': ('guid',),
            'spawn_group_template': ('groupId',), 'spawn_group': ('groupId', 'spawnType', 'spawnId'), 'smart_scripts': ('entryorguid', 'source_type', 'id', 'link'),
            'pool_template': ('entry',), 'pool_creature': ('guid',), 'pool_gameobject': ('guid',), 'pool_pool': ('pool_id',),
            'game_graveyard': ('ID',)}
    order = ['waypoint_data', 'creature_addon', 'creature_formations', 'creature_multispawn', 'gameobject_addon', 'pool_template',
             'pool_pool', 'pool_creature', 'pool_gameobject', 'spawn_group_template', 'spawn_group', 'smart_scripts', 'custom_emote_marks', 'game_graveyard',
             'game_event_creature', 'game_event_gameobject', 'game_event_npc_vendor', 'game_event_npcflag']
    blocks = []
    for t in order:
        src = ("floor_spawn_groups.tsv: CoA's row (its tree's SQL), its flags kept, under the ledger's id (pipeline/ledger/spawn_groups.tsv)"
               if t == 'spawn_group_template' else
               f"floor_coa_related.tsv {t}, the native floors' copies (keys rewritten as manastorm_floors.check_floors counts them)")
        blocks.append(Block(t, keys[t], out.get(t, []), src, note='floors'))
    return blocks


# ---------------------------------------------------------------------------------------------------------------- 07
def m07_run_store(ctx):
    cols = [c for c in lc.read_tsv(DATA / 'run_smart_scripts.tsv')[0].keys()] if lc.read_tsv(DATA / 'run_smart_scripts.tsv') else []
    store = [dict(r) for r in lc.read_tsv(DATA / 'run_smart_scripts.tsv')]
    idx = [{'run_type': '1', 'entryorguid': r['entry'], 'source_type': r['source_type']} for r in lc.read_tsv(DATA / 'run_smart_index.tsv')]
    return [Block('atherion_run_smart_scripts', ('run_type', 'entryorguid', 'source_type', 'id', 'link'), store,
                  'run_smart_scripts.tsv (our rows with the kept differences, run type 1)'),
            Block('atherion_run_smart_index', ('run_type', 'entryorguid', 'source_type'), idx,
                  'run_smart_index.tsv (every entry the store answers for, even with no rows)')]


# ---------------------------------------------------------------------------------------------------------------- 08
def m08_vendors(ctx):
    cols, blocks = ctx.cols, []
    final = collections.defaultdict(set)
    for f in ('quests_loot_vendors.tsv', 'scripted.tsv'):
        for r in lc.read_tsv(DATA / f):
            final[(r['table'].lower(), r['key'].split('|')[0])].add(r.get('final') or '')
    stock = ctx.base('npc_vendor', 3)
    nv = [d for d in lc.rows_of('quests_loot_vendors.tsv', 'npc_vendor', cols)
          if stock is None or (str(d['entry']), str(d['item']), str(d['ExtendedCost'])) not in stock]
    port_v = {str(d['entry']) for d in nv if 'module' in final[('npc_vendor', str(d['entry']))]}
    pv = [strip(d) for d in nv if str(d['entry']) in port_v]
    blocks.append(Block('npc_vendor', ('entry', 'item', 'ExtendedCost'), pv, 'quests_loot_vendors.tsv npc_vendor of the module\'s vendors '
                        f'({",".join(sorted(port_v))})'))
    ck = ['SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId', 'ElseGroup', 'ConditionTypeOrReference',
          'ConditionTarget', 'ConditionValue1', 'ConditionValue2', 'ConditionValue3']
    stock = ctx.base('conditions', len(ck))
    store = {(str(r['entry']), str(r['source_type'])) for r in lc.read_tsv(DATA / 'run_smart_index.tsv')}
    spells = {r['spell'] for r in lc.read_tsv(DATA / 'spell_append.tsv')}
    cd = []
    for d in lc.rows_of('scripted.tsv', 'conditions', cols):
        if stock is not None and tuple(str(d.get(c)) for c in ck) in stock:
            continue
        st, g, e, i = (str(d.get(c)) for c in ('SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId'))
        if (st == '23' and g in port_v) or (st == '22' and (e, i) in store) or (st in ('13', '17') and e in spells):
            d = strip(d)
            if st in ('13', '17') and int(d['SourceEntry']) in RENUMBER:
                d['SourceEntry'] = str(RENUMBER[int(d['SourceEntry'])])
            cd.append(d)
    blocks.append(Block('conditions', tuple(ck), cd, 'scripted.tsv conditions: type 23 on a ported vendor list, 22 on a store entry, '
                        '13 / 17 on an appended spell'))
    return blocks


MIGRATIONS = [
    (2, 'dbc', 'the shared DBC rows our realm reads from its *_dbc tables (S5.4: s5_dbc_rows.tsv, built by manastorm_dbc.py; the Map and '
               'MapDifficulty rows of step 4 and the ItemExtendedCost rows of step 8 are here too, so every later step finds them; '
               'SpellDifficulty is 03c, after the spells it names; CurrencyTypes is a server DBC file: s5_pending.tsv)', m02_dbc),
    (3, 'spells', 'the spells: spell_script_names (spell_dbc waits: s5_pending.tsv)', m03_spells),
    ('03c', 'spelldifficulty', "S5.4's SpellDifficulty row (manastorm_dbc.py), after 03b_spell_dbc's spells, which it names: LoadDBCStores "
                               'logs and zeroes a missing spell (DBCStores.cpp:483-487)', m03c_spelldifficulty),
    (4, 'maps', 'the maps: instance_template (the Map and MapDifficulty rows: 02_dbc.sql; the server map files wait: s5_pending.tsv)', m04_maps),
    (5, 'templates', 'creature, gameobject and item templates CoA adds', m05_templates),
    (6, 'spawns', 'spawns, the native floors\' copies with their related rows, graveyard copies, game_tele', m06_spawns),
    (7, 'run_store', 'the run SmartAI store and its index (the overlay waits: s5_pending.tsv)', m07_run_store),
    (8, 'vendors', 'npc_vendor and conditions (their ItemExtendedCost rows: 02_dbc.sql)', m08_vendors),
]

# the plan's tables (s5_order.tsv) and the migration table each one is
PLAN_TABLE = {
    'spell_script_names': 'spell_script_names', 'instance_template': 'instance_template',
    'creature_template (and _model, _addon, _spell, _resistance, equip)': 'creature_template', 'gameobject_template': 'gameobject_template',
    'item_template': 'item_template', 'creature_model_info': 'creature_model_info', 'creature': 'creature', 'gameobject': 'gameobject',
    'creature_addon (floors)': 'creature_addon', 'creature_formations (floors)': 'creature_formations',
    'creature_multispawn (floors)': 'creature_multispawn', 'custom_emote_marks (floors)': 'custom_emote_marks',
    'game_graveyard (floors)': 'game_graveyard', 'game_tele': 'game_tele', 'gameobject_addon (floors)': 'gameobject_addon',
    'pool_creature (floors)': 'pool_creature', 'pool_gameobject (floors)': 'pool_gameobject', 'pool_template (floors)': 'pool_template',
    'smart_scripts (floors)': 'smart_scripts', 'spawn_group (floors)': 'spawn_group', 'waypoint_data (floors)': 'waypoint_data',
    'atherion_run_smart_index': 'atherion_run_smart_index', 'atherion_run_smart_scripts (the run store)': 'atherion_run_smart_scripts',
    'conditions': 'conditions', 'npc_vendor': 'npc_vendor', 'game_event_creature (floors)': 'game_event_creature',
    'game_event_gameobject (floors)': 'game_event_gameobject', 'game_event_npc_vendor (floors)': 'game_event_npc_vendor',
    'game_event_npcflag (floors)': 'game_event_npcflag', 'pool_pool (floors)': 'pool_pool',
    'spawn_group_template (floors)': 'spawn_group_template',
    # S5.4 (manastorm_dbc.py): the stores our realm reads from a *_dbc table, written by 02_dbc.sql
    'CreatureDisplayInfo': 'creaturedisplayinfo_dbc', 'CreatureModelData': 'creaturemodeldata_dbc',
    'GameObjectDisplayInfo': 'gameobjectdisplayinfo_dbc', 'SpellCategory': 'spellcategory_dbc', 'SpellDifficulty': 'spelldifficulty_dbc',
    'SpellDuration': 'spellduration_dbc', 'SpellRadius': 'spellradius_dbc', 'SpellRange': 'spellrange_dbc', 'Map': 'map_dbc',
    'MapDifficulty': 'mapdifficulty_dbc', 'ItemExtendedCost': 'itemextendedcost_dbc',
}
# tables our world database lacks, or whose rows wait on a decision: written to s5_pending.tsv, never to a migration
PENDING_WHY = {}


class Ctx:
    def __init__(self, ours):
        self.ours, self.cols, self.notes = ours, coa_cols(), collections.defaultdict(list)
        self.apart = collections.defaultdict(collections.Counter)
        self.refs = collections.defaultdict(set)   # table -> the checklist rows (kind, id) that record its difference from the plan
        self.emote_marks = []
        self._base, self._rel, self._spawns, self.remap, self.fails, self.rows = {}, None, None, {}, [], {}
        self.apart_rows = collections.defaultdict(list)   # table -> the rows set apart
        self.held_rows = collections.defaultdict(list)    # table -> the rows held for main's decision (HELD)
        self.adjusted_used, self.mutate, self.mutated_text = set(), None, False
        self.used = {}                                      # table -> the columns written, in order
        items = {int(r['key'].split('|')[0]) for r in lc.read_tsv(DATA / 'quests_loot_vendors.tsv') if r['table'] == 'item_template'}
        self.catalogue_rows, f_ = mcat.check(items)
        self.fails += f_
        self.replaced = mcat.replaced_items(items)   # item -> the catalogue rows that replace it (main's S5 decision)
        self.replaced_go = mcat.replaced_objects()   # gameobject -> the catalogue rows that replace it

    def note(self, table, text):
        self.notes[table].append(text)

    def owners(self):
        if not hasattr(self, '_owners'):
            self._owners = {r['ScriptName']: r['owner'] for r in lc.read_tsv(DATA / 'script_owners.tsv')}
        return self._owners

    def set_apart(self, table, why, ref=None):
        self.apart[table][why] += 1
        if ref:
            self.refs[table].add(ref)

    def ref(self, table, ref):
        self.refs[table].add(ref)

    def base(self, table, n):
        if (table, n) not in self._base:
            self._base[(table, n)] = lc.stock_keys(table, n) or set()
        return self._base[(table, n)]

    def related(self):
        if self._rel is None:
            self._rel = collections.defaultdict(list)
            for r in lc.read_tsv(DATA / 'floor_coa_related.tsv'):
                self._rel[r['table']].append(json.loads(r['row']))
        return self._rel

    def floor_spawns(self):
        if self._spawns is None:
            self._spawns = collections.defaultdict(dict)
            for r in lc.read_tsv(DATA / 'floor_coa_spawns.tsv'):
                self._spawns[r['kind']][int(r['guid'])] = json.loads(r['row'])
        return self._spawns


def our_columns(ctx, table):
    if table not in ctx.__dict__.setdefault('_ocols', {}):
        ctx._ocols[table] = ctx.ours.columns(ctx.ours.schema, table)
    return ctx._ocols[table]


def module_columns(table):
    """a module table's columns from mod-atherion-runs' world schema (the scratch realm has it; live does not yet)."""
    text = (REPO / 'server' / 'mod-atherion-runs' / 'data' / 'sql' / 'db-world' / 'atherion_runs.sql').read_text(encoding='utf-8')
    m = re.search(r'CREATE TABLE IF NOT EXISTS `' + re.escape(table) + r'` \((.*?)\n\) ENGINE', text, re.S)
    return [c for c in re.findall(r'^\s*`(\w+)`', m.group(1), re.M)] if m else []


def tag(num):
    """a migration's tag: its step's number (02), or the number and a letter for a step's later migration ('03c')"""
    return num if isinstance(num, str) else f'{num:02d}'


def build(ctx, mutate=None):
    """every migration's text, its rollback, and the tables' rows; plus the failures."""
    fails, files, counts, columns, written = [], {}, [], [], collections.Counter()
    for num, name, what, fn in MIGRATIONS:
        blocks = fn(ctx)
        apply_, back = [f'-- Manastorm S5 migration {tag(num)}: {what}. Adds rows only; its rollback is '
                        f'rollback/{tag(num)}_{name}.sql. Written by pipeline/tools/manastorm_s5_migrate.py from the committed '
                        'data tables; do not edit by hand.', 'SET NAMES utf8mb4;', ''], \
            [f'-- Manastorm S5 rollback {tag(num)}: deletes exactly the keys apply/{tag(num)}_{name}.sql wrote.', 'SET NAMES utf8mb4;', '']
        for b in blocks:
            if b.table in PENDING_WHY:
                counts.append([num, b.table, 0, len(b.rows), b.source, 'pending: ' + PENDING_WHY[b.table]])
                continue
            if not b.rows:
                written[b.table] += 0
                counts.append([num, b.table, 0, None, b.source, '; '.join(ctx.notes.get(b.table, []) + [
                    f'{n} rows set apart: {w}' for w, n in sorted(ctx.apart.get(b.table, {}).items())]) or 'no rows in the source'])
                continue
            ocols = module_columns(b.table) if b.table.startswith('atherion_run_') else our_columns(ctx, b.table)
            if not ocols:
                fails.append(f'{b.table}: our database has no such table')
                continue
            low = {c.lower(): c for c in ocols}
            used = [c for c in ocols if any(c.lower() == k.lower() for r in b.rows[:1] for k in r)]
            dropped = sorted({k for r in b.rows for k in r if k.lower() not in low})
            columns.append([b.table, ','.join(used), ','.join(dropped), ','.join(c for c in ocols if c not in used)])
            for k in b.key:
                if k not in used:
                    fails.append(f'{b.table}: key column {k} is not among the written columns')
            ctx.used[b.table] = used
            KEYS_OF[b.table] = b.key
            rows = []
            for r in b.rows:   # S5.6: a row naming a script nobody owns is not written; one marked not ported is set apart
                rep_ = [i for i in item_refs(b.table, r) if i in ctx.replaced]
                if rep_:   # main's S5 decision: what the reward catalogue replaces is not ported
                    i = rep_[0]
                    ctx.set_apart(b.table, f'item {i}: replaced by MANASTORM_REWARDS.md {", ".join(ctx.replaced[i])}', ('item', str(i)))
                    ctx.apart_rows[b.table].append(r)
                    continue
                go_ = object_ref(b.table, r)
                if go_ in ctx.replaced_go:   # an object a replaced row's item places (manastorm_catalogue.REPLACED_OBJECTS)
                    ctx.set_apart(b.table, f'gameobject {go_}: replaced by MANASTORM_REWARDS.md {", ".join(ctx.replaced_go[go_])}',
                                  ('gameobject', str(go_)))
                    ctx.apart_rows[b.table].append(r)
                    continue
                held_ids = [i for i in item_refs(b.table, r) if i in HELD]
                if held_ids:   # held for main's decision: written by nothing until it is made
                    h = held_ids[0]
                    ctx.set_apart(b.table, f"item {h}: held for main's decision ({HELD[h]})", ('held', str(h)))
                    ctx.held_rows[b.table].append(r)
                    continue
                nm = r.get('ScriptName') or (r.get('script') if b.table == 'instance_template' else None)
                if mutate == 'script' and b.table == 'creature_template' and not rows:
                    nm = 'npc_atherion_mutation_unowned'
                    print('mutation: a creature_template row names ScriptName npc_atherion_mutation_unowned')
                own = ctx.owners().get(nm) if nm else 'none named'
                if own is None:
                    fails.append(f'{b.table}: ScriptName {nm} is not in script_owners.tsv (S5.6: every script the port names is owned)')
                elif own.startswith('NONE'):
                    fails.append(f'{b.table}: ScriptName {nm} has no owner (script_owners.tsv)')
                elif own.startswith('not ported'):
                    entry = r.get('entry') if b.table.endswith('_template') else r.get('id')
                    kind = 'gameobject' if b.table.startswith('gameobject') else 'npc'
                    ctx.set_apart(b.table, f'ScriptName {nm}: {own} (script_owners.tsv; MANASTORM_REFERENCE_ARCHITECTURE.md 31.2)',
                                  (kind, str(entry)))
                    continue
                rows.append(r)
            if mutate == 'collision' and b.table == 'creature':
                rows = [dict(rows[0], guid='1')] + rows   # guid 1 is a stock spawn in every realm, another creature than this
                print('mutation: a creature row at guid 1, which ours holds')
            if not b.table.startswith('atherion_run_'):
                rows, f_ = held(ctx, b, used, rows)
                fails += f_
            if mutate == 'count' and b.table == 'creature':
                rows = rows[1:]
                print('mutation: one creature row left out')
            seen = set()
            for r in rows:
                k = tuple(str(r.get(c)) for c in b.key)
                if k in seen:
                    fails.append(f'{b.table}: key {k} written twice')
                seen.add(k)
            if rows:
                apply_.append(f'-- {b.table}: {len(rows)} rows ({b.source})')
                for i in range(0, len(rows), CHUNK):
                    part = rows[i:i + CHUNK]
                    vals = ',\n'.join('(' + ', '.join(esc(next((v for kk, v in r.items() if kk.lower() == c.lower()), None)) for c in used) + ')'
                                      for r in part)
                    apply_.append(f'INSERT INTO `{b.table}` ({", ".join(f"`{c}`" for c in used)}) VALUES\n{vals};')
                back.append(f'-- {b.table}: {len(rows)} rows')
                for i in range(0, len(rows), CHUNK):
                    part = rows[i:i + CHUNK]
                    tup = ', '.join('(' + ', '.join(esc(r.get(c)) for c in b.key) + ')' for r in part)
                    back.append(f'DELETE FROM `{b.table}` WHERE ({", ".join(f"`{c}`" for c in b.key)}) IN ({tup});')
                apply_.append('')
                back.append('')
            written[b.table] += len(rows)
            ctx.rows[b.table] = ctx.rows.get(b.table, []) + rows
            counts.append([num, b.table, len(rows), None, b.source, '; '.join(ctx.notes.get(b.table, []) + [
                f'{n} rows set apart: {w}' for w, n in sorted(ctx.apart.get(b.table, {}).items())])])
        text = '\n'.join(apply_) + '\n'
        if mutate == 'replace' and num == 8:
            text += 'REPLACE INTO `npc_vendor` (`entry`, `item`) VALUES (179538, 1);\n'
            print('mutation: migration 08 replaces an npc_vendor row')
        files[f'apply/{tag(num)}_{name}.sql'] = text
        files[f'rollback/{tag(num)}_{name}.sql'] = '\n'.join(back) + '\n'
    return files, counts, columns, written, fails


def held(ctx, b, used, rows):
    """the rows whose key our live realm already holds. A migration never writes over a row of ours: one ours holds as the
    migration would write it is left out (counted, with its reason); one ours holds otherwise fails the check."""
    keep, fails, same_n = [], [], 0
    ours = {}
    keys = [tuple(str(r.get(c)) for c in b.key) for r in rows]
    for i in range(0, len(keys), 300):
        part = keys[i:i + 300]
        cond = ' OR '.join('(' + ' AND '.join(f"`{c}` = {esc(v)}" for c, v in zip(b.key, k)) + ')' for k in part)
        for r in ctx.ours.select(ctx.ours.schema, b.table, used, cond):
            ours[tuple(str(r[c]) for c in b.key)] = r
    for k, r in zip(keys, rows):
        o = ours.get(k)
        if o is None:
            keep.append(r)
            continue
        diff = [c for c in used if not lc.same(None if r.get(c) is None else str(r.get(c)), o[c])]
        if diff:
            fails.append(f'{b.table} {dict(zip(b.key, k))}: our live realm holds this key with other values ({", ".join(diff[:6])})')
        else:
            same_n += 1
    if same_n:
        ctx.note(b.table, f'{same_n} rows our live realm already holds exactly as the migration would write them: not written '
                 '(a migration adds rows only)')
    return keep, fails


# (table, column, the table and column it names, skip values) -- what the server's loaders look up at start
REFS = [
    ('creature', 'id', 'creature_template', 'entry', ()), ('gameobject', 'id', 'gameobject_template', 'entry', ()),
    ('creature_template_model', 'CreatureID', 'creature_template', 'entry', ()),
    ('creature_equip_template', 'CreatureID', 'creature_template', 'entry', ()),
    ('creature_addon', 'path_id', 'waypoint_data', 'id', ('0', 'None')),
    ('pool_creature', 'pool_entry', 'pool_template', 'entry', ()), ('pool_gameobject', 'pool_entry', 'pool_template', 'entry', ()),
    ('pool_pool', 'pool_id', 'pool_template', 'entry', ()), ('pool_pool', 'mother_pool', 'pool_template', 'entry', ()),
    ('creature_formations', 'leaderGUID', 'creature', 'guid', ()), ('creature_formations', 'memberGUID', 'creature', 'guid', ()),
    ('creature_multispawn', 'spawnId', 'creature', 'guid', ()), ('gameobject_addon', 'guid', 'gameobject', 'guid', ()),
    ('game_event_creature', 'eventEntry', 'game_event', 'eventEntry', ()), ('game_event_gameobject', 'eventEntry', 'game_event', 'eventEntry', ()),
    ('game_event_npc_vendor', 'eventEntry', 'game_event', 'eventEntry', ()), ('game_event_npcflag', 'eventEntry', 'game_event', 'eventEntry', ()),
    ('npc_vendor', 'entry', 'creature_template', 'entry', ()), ('npc_vendor', 'item', 'item_template', 'entry', ()),
    ('game_event_npc_vendor', 'item', 'item_template', 'entry', ()),
    ('spawn_group', 'groupId', 'spawn_group_template', 'groupId', ()),
]


def item_refs(table, r):
    """the item ids a row names, by our columns' meaning (a negative vendor item is another vendor's list, not an item)."""
    out = []

    def add(v):
        if v not in (None, '') and str(v).lstrip('-').isdigit() and int(v) > 0:
            out.append(int(v))
    if table == 'item_template':
        add(r.get('entry'))
    elif table in ('npc_vendor', 'game_event_npc_vendor'):
        add(r.get('item'))
    elif table == 'conditions' and str(r.get('SourceTypeOrReferenceId')) == '23':   # a vendor's item (CONDITION_SOURCE_TYPE_NPC_VENDOR)
        add(r.get('SourceEntry'))
    elif table == 'creature_equip_template':
        for c in ('ItemID1', 'ItemID2', 'ItemID3'):
            add(r.get(c))
    return out


def object_ref(table, r):
    """the gameobject entry a row is of (its template, its addon, a spawn of it), else None."""
    v = r.get('entry') if table in ('gameobject_template', 'gameobject_template_addon') else r.get('id') if table == 'gameobject' else None
    return int(v) if v not in (None, '') and str(v).isdigit() else None


def check_catalogue(ctx, mutate=None):
    """main's S5 decision: no migration writes a row of an item the reward catalogue replaces, and the checklist's rows of those
    items, and of the rewards that name them, say replaced."""
    fails = []
    if mutate == 'catalogue':
        row = next(r for r in ctx.apart_rows['item_template'])
        ctx.rows['item_template'] = ctx.rows['item_template'] + [row]
        print(f'mutation: item_template {row["entry"]}, which MANASTORM_REWARDS.md replaces, written after all')
    for t, rr in ctx.rows.items():
        for r in rr:
            for i in item_refs(t, r):
                if i in ctx.replaced:
                    fails.append(f'{t}: writes a row of item {i}, which MANASTORM_REWARDS.md {", ".join(ctx.replaced[i])} replaces')
    for t, rr in ctx.rows.items():
        for r in rr:
            g = object_ref(t, r)
            if g in ctx.replaced_go:
                fails.append(f'{t}: writes a row of gameobject {g}, which MANASTORM_REWARDS.md {", ".join(ctx.replaced_go[g])} replaces')
    disp = checklist_dispositions()
    for g, rr_ in sorted(ctx.replaced_go.items()):
        d = disp.get(('gameobject', str(g)))
        if d is not None and not d.startswith('replaced: MANASTORM_REWARDS.md'):
            fails.append(f'checklist gameobject {g}: "{d[:50]}", the catalogue ({", ".join(rr_)}) replaces it')
    if mutate == 'catalogue_checklist':
        disp[('item', '97886')] = 'kept: Manastorm item added to our item_template (S5)'
        print('mutation: the checklist keeps item 97886, which MANASTORM_REWARDS.md K3 replaces')
    for i in sorted(ctx.replaced):
        d = disp.get(('item', str(i)))
        if d is not None and not d.startswith('replaced: MANASTORM_REWARDS.md'):
            fails.append(f'checklist item {i}: "{d[:50]}", the catalogue ({", ".join(ctx.replaced[i])}) replaces it')
    for r in lc.read_tsv(DATA / 'custom_manastorm_potential_reward.tsv'):
        i = int(r['item_entry'])
        d = disp.get(('reward', 'potential:' + r['display_order']), '')
        if i in ctx.replaced and not d.startswith('replaced'):
            fails.append(f'checklist potential:{r["display_order"]}: "{d[:40]}", its item {i} is replaced by the catalogue')
    for r in lc.read_tsv(DATA / 'custom_manastorm_reward_rule.tsv'):
        i = int(r['item_entry'])
        d = disp.get(('reward', 'rule:' + r['reward_key']), '')
        if (i in ctx.replaced or i in mcat.LEGACY) and not d.startswith('replaced'):
            fails.append(f'checklist rule:{r["reward_key"]}: "{d[:40]}", its item {i} is replaced by the catalogue')
    return fails


INT_RANGE = {'tinyint': 8, 'smallint': 16, 'mediumint': 24, 'int': 32, 'bigint': 64}
TEXT_BYTES = {'tinytext': 255, 'text': 65535, 'mediumtext': 16777215, 'longtext': 4294967295,
              'tinyblob': 255, 'blob': 65535, 'mediumblob': 16777215, 'longblob': 4294967295}


def live_types(ctx, table):
    """our live column types (information_schema, read only) as the type check reads them."""
    q = ("SELECT column_name, data_type, column_type, character_maximum_length, character_octet_length, is_nullable, "
         f"numeric_precision, numeric_scale FROM information_schema.columns WHERE table_schema = '{ctx.ours.schema}' "
         f"AND table_name = '{table}' ORDER BY ordinal_position")
    return [dict(zip(TYPE_COLS[1:], r)) for r in ctx.ours.query(q, ctx.ours.schema)]


def module_types(table):
    """a module table's column types from mod-atherion-runs' world schema (the table is created by S5's step 1)."""
    text = (REPO / 'server' / 'mod-atherion-runs' / 'data' / 'sql' / 'db-world' / 'atherion_runs.sql').read_text(encoding='utf-8')
    m = re.search(r'CREATE TABLE IF NOT EXISTS `' + re.escape(table) + r'` \((.*?)\n\) ENGINE', text, re.S)
    out = []
    for c in re.finditer(r'^\s*`(\w+)`\s+([A-Za-z]+)(\(([^)]*)\))?((?:\s+UNSIGNED)?)([^\n]*)', m.group(1) if m else '', re.M):
        dt = c.group(2).lower()
        arg = c.group(4) or ''
        ct = dt + (f'({arg})' if arg else '') + (' unsigned' if c.group(5).strip() else '')
        n = int(arg) if dt in ('char', 'varchar') and arg.isdigit() else None
        prec, scale = (arg.split(',') + ['0'])[:2] if dt == 'decimal' else (None, None)
        out.append({'column': c.group(1), 'data_type': dt, 'column_type': ct.replace('integer', 'int'),
                    'max_chars': n, 'max_bytes': n * 4 if n else TEXT_BYTES.get(dt),
                    'nullable': 'NO' if 'NOT NULL' in c.group(6).upper() else 'YES', 'precision': prec, 'scale': scale})
    return out


TYPE_COLS = ['table', 'column', 'data_type', 'column_type', 'max_chars', 'max_bytes', 'nullable', 'precision', 'scale']


def fits(v, t):
    """why value v does not fit column type t (a TYPE_COLS row), or None. MySQL's strict mode refuses each of these
    (ERROR 1406, 1264, 1265, 1048): lengths in characters as utf8mb4 counts them, TEXT and BLOB in bytes."""
    if v is None:
        return None if t['nullable'] == 'YES' else 'NULL into a NOT NULL column'
    s = str(v)
    dt = t['data_type']
    if dt in ('char', 'varchar'):
        n = int(t['max_chars'])
        return None if len(s) <= n else f'{len(s)} characters into {t["column_type"]}'
    if dt in ('binary', 'varbinary'):
        n = int(t['max_chars'] or t['max_bytes'])
        return None if len(s.encode('utf-8', 'surrogateescape')) <= n else f'{len(s.encode("utf-8", "surrogateescape"))} bytes into {t["column_type"]}'
    if dt in TEXT_BYTES:
        b = len(s.encode('utf-8', 'surrogateescape'))
        return None if b <= TEXT_BYTES[dt] else f'{b} bytes into {dt}'
    if dt in INT_RANGE:
        if not re.fullmatch(r'-?\d+', s.strip()):
            return f'"{s[:20]}" is not an integer ({t["column_type"]})'
        x, bits = int(s), INT_RANGE[dt]
        lo, hi = (0, 2 ** bits - 1) if 'unsigned' in t['column_type'] else (-2 ** (bits - 1), 2 ** (bits - 1) - 1)
        return None if lo <= x <= hi else f'{x} outside {lo}..{hi} ({t["column_type"]})'
    if dt in ('float', 'double'):
        try:
            x = float(s)
        except ValueError:
            return f'"{s[:20]}" is not a number ({dt})'
        if 'unsigned' in t['column_type'] and x < 0:
            return f'{x} into {t["column_type"]}'
        return None if dt == 'double' or abs(x) <= 3.402823466e38 else f'{x} outside float'
    if dt == 'decimal':
        try:
            import decimal
            x = decimal.Decimal(s)
        except Exception:   # noqa: BLE001
            return f'"{s[:20]}" is not a number (decimal)'
        p_, sc = int(t['precision']), int(t['scale'])
        digits = len(str(abs(int(x))).lstrip('0') or '')
        if 'unsigned' in t['column_type'] and x < 0:
            return f'{x} into {t["column_type"]}'
        return None if digits <= p_ - sc else f'{x} has more than {p_ - sc} integer digits ({t["column_type"]})'
    if dt in ('enum', 'set'):
        members = re.findall(r"'((?:[^']|'')*)'", t['column_type'])
        parts = s.split(',') if dt == 'set' and s else [s]
        bad = [x for x in parts if x not in members]
        return None if not bad else f'{bad[0]!r} is not a member of {t["column_type"]}'
    return None


def check_types(ctx, types, mutate=None):
    """every value the migrations write fits our column (main's S5 decision): a value we keep that does not fit stops the
    check; nothing is cut silently."""
    fails = []
    by = collections.defaultdict(dict)
    for t in types:
        by[t['table']][t['column']] = t
    for table, rows in ctx.rows.items():
        cols = ctx.used.get(table, [])
        rows = list(rows)
        if mutate == 'width' and table == 'item_template':
            c = next(c for c in cols if by[table][c]['data_type'] == 'varchar')
            rows[0] = dict(rows[0])
            rows[0][c] = 'x' * (int(by[table][c]['max_chars']) + 1)
            print(f'mutation: item_template {rows[0]["entry"]}.{c} one character past its width')
        key = KEYS_OF.get(table)
        for r in rows:
            for c in cols:
                t = by[table].get(c)
                if t is None:
                    fails.append(f'{table}.{c}: no column type recorded (s5_column_types.tsv)')
                    continue
                v = next((v for k, v in r.items() if k.lower() == c.lower()), None)
                why = fits(v, t)
                if why:
                    k = {kc: r.get(kc) for kc in key} if key else {}
                    fails.append(f'{table} {k}: {c} does not fit: {why}')
    return fails


KEYS_OF = {}

# Items held out for main's decision: a row the port keeps whose value does not fit our column waits here, with every row naming
# it, until main decides (nothing is cut). Empty: main decided the six of agent 5's first S5.1 run (339042 and the five TBC
# caches) as texts of ours, data/s5_adjusted_text.tsv. A value that does not fit and is listed nowhere fails the type check.
HELD = {}


def adjusted_texts():
    """(table, key, column) -> the row of data/s5_adjusted_text.tsv: a text of ours in place of CoA's (main's decision: shorter
    texts as adjusted rows, item_template.description staying AzerothCore's varchar(255))."""
    return {(r['table'], r['key'], r['column']): r for r in lc.read_tsv(DATA / 's5_adjusted_text.tsv')}


# What our server's loaders look up in its DBC store (DBCStores.cpp: each store its .dbc file plus a world *_dbc table) for
# a written row: (table, column, the store, the store's key: the field index in its .dbc file and its *_dbc column).
# Main's S5 decision: every id a migration names here is in our stock store or among S5.4's realm-read rows, or the check fails;
# the driver's preflight then checks the target realm's own store before a run.
DBC_KEY = {'CurrencyTypes': (1, 'ItemID'), 'MapDifficulty': (1, 'MapID')}   # the rest: field 0, ID
DBC_REFS = [
    ('creature_template_model', 'CreatureDisplayID', 'CreatureDisplayInfo'),
    ('creature_model_info', 'DisplayID', 'CreatureDisplayInfo'), ('creature_model_info', 'DisplayID_Other_Gender', 'CreatureDisplayInfo'),
    ('creature_template_addon', 'mount', 'CreatureDisplayInfo'), ('creature_addon', 'mount', 'CreatureDisplayInfo'),
    ('creature_template', 'faction', 'FactionTemplate'), ('creature_template', 'VehicleId', 'Vehicle'),
    ('gameobject_template', 'displayId', 'GameObjectDisplayInfo'),
    ('creature', 'map', 'Map'), ('gameobject', 'map', 'Map'), ('instance_template', 'map', 'Map'), ('game_tele', 'map', 'Map'),
    ('game_graveyard', 'Map', 'Map'), ('item_template', 'Map', 'Map'),
    ('instance_template', 'map', 'MapDifficulty'),   # MapMgr::CanPlayerEnter refuses a dungeon with no row (MapMgr.cpp:150)
    ('npc_vendor', 'ExtendedCost', 'ItemExtendedCost'), ('game_event_npc_vendor', 'ExtendedCost', 'ItemExtendedCost'),
]
# Spells a kept item names that neither our realm nor the port's spell set has (agent 1's set, spell_append.tsv, and the
# client's appendix, which spell_set.py holds equal): owed, for main and agent 2 to add to both, or the items to change.
# Until then our realm loads each item with that spell zeroed and an error line (ObjectMgr::LoadItemTemplates, :3708-3713,
# :3756-3759), no crash. Each is CoA's Spell.dbc row of that id. A spell missing and not listed here fails the check.
OWED_SPELLS = {
    93461: "'Dummy Spell' (effect 3) on Manastorm Cache 97877, spellid_1 (K1)",
    800827: "'Boomer' (summon, effect 28): the pet Boomer 532571, spellid_2 (V1d)",
    900938: "'Manastorm's Duplicator' (aura 56, transform): the toy 509890, spellid_2 (V1a)",
    991514: "'Empty Heart Container' (summon, effect 28): the toy 53834, spellid_2 (V1a)",
    991519: "'Goggles of Impending Millhouse' (aura 233): the toy 427920, spellid_1 (V1a)",
    991522: "'Polymorph' (aura 5 and 56): the toy Tome of Polymorph: Frogduck 222739, spellid_2 (V1a)",
    991523: "'Beastmaster's Whistle: Pink Elekk' (effect 3): the toy 980060, spellid_1 (V1a)",
    991527: "'Manastorm's Mystical Transportation Device' (effects 28, 64): the toy 233223, spellid_2 (V1a)",
    991537: "'Pip' (summon, effect 28): the pet Pip 532570, spellid_2 (V1d)",
    991571: "'Tinkertrot' (aura 78, mount): the mount 439040, spellid_2 (V1c)",
    1110330: "'Celestial Glitterplume' (aura 78, mount): the mount 236415, spellid_2 (V1c)",
    1120804: "'Silvershine Sentinel' (aura 78, mount): the mount 428236, spellid_2 (V1c)",
}
SMART_CASTS = {'11', '75', '85', '86', '134'}   # SMART_ACTION_CAST, ADD_AURA, SELF_CAST, CROSS_CAST, INVOKER_CAST: action_param1


def dbc_needs_of(ctx):
    """(store, key) -> [(table.column, the row's key)] for every written row."""
    out = collections.defaultdict(list)

    def need(store, v, where, r, table):
        try:
            x = int(str(v).strip())
        except (TypeError, ValueError):
            return
        if x > 0:
            out[(store, x)].append((where, {k: r.get(k) for k in KEYS_OF.get(table, ())}))
    for table, col, store in DBC_REFS:
        for r in ctx.rows.get(table, []):
            need(store, r.get(col), f'{table}.{col}', r, table)
    for r in ctx.rows.get('item_template', []):
        if int(r.get('BagFamily') or 0) & 0x2000:   # LoadItemTemplates clears the bit for an item CurrencyTypes does not list
            need('CurrencyTypes', r['entry'], 'item_template.BagFamily 0x2000', r, 'item_template')
        for i in range(1, 6):
            need('Spell', r.get(f'spellid_{i}'), f'item_template.spellid_{i}', r, 'item_template')
    for r in ctx.rows.get('creature_template_spell', []):
        need('Spell', r.get('Spell'), 'creature_template_spell.Spell', r, 'creature_template_spell')
    for t in ('creature_template_addon', 'creature_addon'):
        for r in ctx.rows.get(t, []):
            for a in (r.get('auras') or '').split():
                need('Spell', a, f'{t}.auras', r, t)
    for r in ctx.rows.get('spell_script_names', []):
        need('Spell', abs(int(r['spell_id'])), 'spell_script_names.spell_id', r, 'spell_script_names')
    for t in ('smart_scripts', 'atherion_run_smart_scripts'):
        for r in ctx.rows.get(t, []):
            if str(r.get('action_type')) in SMART_CASTS:
                need('Spell', r.get('action_param1'), f'{t}.action_param1 (a cast)', r, t)
    for r in ctx.rows.get('conditions', []):
        if str(r.get('SourceTypeOrReferenceId')) in ('13', '17'):
            need('Spell', r.get('SourceEntry'), 'conditions.SourceEntry (a spell source)', r, 'conditions')
        if str(r.get('ConditionTypeOrReference')) in ('1', '25'):   # CONDITION_AURA, CONDITION_SPELL
            need('Spell', r.get('ConditionValue1'), 'conditions.ConditionValue1 (a spell)', r, 'conditions')
    return out


def dbc_keys(path, field):
    import struct
    b = Path(path).read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    return {struct.unpack_from('<I', b, 20 + i * rs + 4 * field)[0] for i in range(n)}


def check_dbc_needs(ctx, mutate=None):
    """every DBC id the migrations need, resolved: our stock .dbc file, our live *_dbc table (read only), S5.4's realm-read rows
    (s5_dbc_rows.tsv), or for a spell step 3's spell_dbc rows (spell_append.tsv, renumbered). Returns the table and the fails."""
    needs = dbc_needs_of(ctx)
    if mutate == 'dbc_needs':
        needs[('CreatureDisplayInfo', 99999999)].append(('creature_model_info.DisplayID', {'DisplayID': '99999999'}))
        print('mutation: a creature_model_info row for display 99999999, which no store has')
    stores = sorted({k[0] for k in needs})
    have = {}
    for st in stores:
        field, col = DBC_KEY.get(st, (0, 'ID'))
        ids = {}
        p = lc.OUR_DBC / f'{st}.dbc'
        if p.exists():
            for x in dbc_keys(p, field):
                ids[x] = f'stock: server/dbc/{st}.dbc'
        tbl = st.lower() + '_dbc'
        if ctx.ours.query(f"SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = '{ctx.ours.schema}' AND table_name = '{tbl}'",
                          ctx.ours.schema)[0][0] != '0':
            for (x,) in ctx.ours.query(f'SELECT DISTINCT `{col}` FROM `{tbl}`', ctx.ours.schema):
                ids.setdefault(int(x), f'ours: {tbl}')
        have[st] = ids
    import manastorm_dbc as mdbc
    by_table = {s.lower() + '_dbc': s for s in mdbc.LAYOUT}
    for t, rr in ctx.rows.items():   # S5.4's realm rows as the migrations install them (02_dbc, 03c_spelldifficulty)
        st = by_table.get(t)
        if st is None:
            continue
        col = DBC_KEY.get(st, (0, 'ID'))[1]
        mig = mdbc.REALM_MIGRATION.get(st, '02')
        name = next(f'{tag(n)}_{nm}.sql' for n, nm, _, _ in MIGRATIONS if tag(n) == mig)
        for r in rr:
            have.setdefault(st, {}).setdefault(int(r[col]), f'S5.4: installed by {name} ({t}, ID {r["ID"]})')
    for r in lc.read_tsv(DATA / 's5_dbc_rows.tsv'):   # S5.4's realm rows no migration installs: CurrencyTypes' server DBC file
        if 'realm' not in r['read by'] or r['dbc'] not in mdbc.REALM_FILE:
            continue
        st = r['dbc']
        key = int(next(x for x in lc.read_tsv(DATA / 'realm_currency_types.tsv') if x['id'] == r["CoA's id"])['item'])
        have.setdefault(st, {}).setdefault(key, f"S5.4: server/dbc/{st}.dbc as manastorm_dbc.py server writes it ({st} {r['our id']}; "
                                                 "main deploys it)")
    for r in lc.read_tsv(DATA / 'spell_append.tsv'):
        sid = RENUMBER.get(int(r['spell']), int(r['spell']))
        have.setdefault('Spell', {}).setdefault(sid, 'step 3: spell_append.tsv (spell_dbc, the appended spells)')
    for sid, why in OWED_SPELLS.items():
        if sid in have.get('Spell', {}):
            ctx.fails.append(f'OWED_SPELLS {sid}: {have["Spell"][sid]} has it now: take it off the list')
        else:
            have.setdefault('Spell', {})[sid] = f'OWED (main and agent 2: the spell set and the client appendix): {why}'
    rows, fails = [], []
    for (st, x), users in sorted(needs.items()):
        src = have.get(st, {}).get(x)
        by = collections.Counter(u[0] for u in users)
        first = users[0][1]
        rows.append([st, x, src or 'MISSING', '; '.join(f'{w} {n}' for w, n in sorted(by.items())), json.dumps(first)])
        if src is None:
            fails.append(f'{st} {x}: needed by {", ".join(sorted(by))} (first {first}), and neither our stock store nor S5.4\'s '
                         'realm-read rows have it')
    return rows, fails


def check_refs(ctx, mutate=None):
    """every id a written row names is ours already or written by an earlier step (the S5 order); absent ids fail, since the
    server's loaders drop such a row at start without a word to the migration."""
    fails = []
    if mutate == 'ref':
        ctx.rows['npc_vendor'] = ctx.rows['npc_vendor'] + [dict(ctx.rows['npc_vendor'][0], item='99999999', slot='0')]
        print('mutation: an npc_vendor row naming item 99999999, which no table holds')
    for t, c, rt, rc, skip in REFS:
        vals = {str(r.get(c)) for r in ctx.rows.get(t, [])} - set(skip)
        if not vals:
            continue
        if (t, c) == ('npc_vendor', 'item'):   # a negative item is another vendor's list (ObjectMgr::LoadVendors' reference)
            refs = {v[1:] for v in vals if v.startswith('-')}
            vals -= {v for v in vals if v.startswith('-')}
            refs -= {str(r.get('entry')) for r in ctx.rows.get('npc_vendor', [])}
            if refs and {x[0] for x in ctx.ours.query(f'SELECT DISTINCT entry FROM npc_vendor WHERE entry IN ({",".join(refs)})', ctx.ours.schema)} != refs:
                fails.append(f'npc_vendor.item: a reference to vendor list(s) {sorted(refs)} neither ours nor written')
        vals -= {str(r.get(rc)) for r in ctx.rows.get(rt, [])}
        if t in ('game_event_creature', 'game_event_gameobject'):
            vals = {v for v in vals if not v.startswith('-')} | {v[1:] for v in vals if v.startswith('-')}   # a negative entry despawns
        vl = sorted(vals)
        have = set()
        for i in range(0, len(vl), 1000):
            have |= {r[0] for r in ctx.ours.query(f'SELECT DISTINCT `{rc}` FROM `{rt}` WHERE `{rc}` IN ({",".join(esc(v) for v in vl[i:i + 1000])})',
                                                  ctx.ours.schema)}
        miss = sorted(vals - have, key=lambda x: (len(x), x))
        if miss:
            fails.append(f'{t}.{c}: {len(miss)} values neither ours nor written by a migration in {rt}.{rc}: {", ".join(miss[:8])}')
    return fails


def checklist_dispositions():
    """(kind, id) -> its disposition, from the checklist the walk writes."""
    out = {}
    text = (DATA.parent / 'MANASTORM_PARITY_CHECKLIST.md').read_text(encoding='utf-8')
    for m in re.finditer(r'^\| `([^`]*)` \| (\w+) \|[^|]*\|[^|]*\|[^|]*\| ([^|]*) \|', text, re.M):
        out[(m.group(2), m.group(1))] = m.group(3).strip()
    return out


def display_reason_entry(why):
    """the gameobject entry a walk reason (assets_dbc_rows.tsv) names a display for: '... > gameobject N', or an UPDATE of CoA's
    module SQL ('UPDATE <file>:<line> (displayId)') whose WHERE names the entry; None for any other reason"""
    m = re.search(r'> gameobject (\d+)$', why.strip())
    if m:
        return int(m.group(1))
    m = re.match(r'UPDATE (\S+):(\d+) \(displayId\)', why.strip())
    if m:
        lines = (lc.REF / m.group(1)).read_text(encoding='utf-8', errors='replace').split('\n')
        st = '\n'.join(lines[int(m.group(2)) - 1:]).split(';')[0]
        if re.match(r'\s*UPDATE\s+`?gameobject_template`?', st, re.I):
            e = re.search(r'`?entry`?\s*=\s*(\d+)', st)
            if e:
                return int(e.group(1))
    return None


def s54_rows(plan, ctx, mutate=None):
    """S5.4: the shared DBC rows the S5 order brings, each with its source and our id, from the tables the plan counts them by;
    a count other than the plan's fails. The rows a dropped checklist row alone needs are left out (main's S5 decision: 254087,
    the Worldforged pickup's display)."""
    rows, fails = [], []
    disp = checklist_dispositions()
    dropped_go = {int(i) for (k, i), d in disp.items() if k == 'gameobject' and d.startswith('dropped')}
    gt = {int(d['entry']): int(d['displayId']) for d in lc.rows_of('gameobjects.tsv', 'gameobject_template', ctx.cols)}
    kept_disp = {v for e, v in gt.items() if e not in dropped_go}
    drop_disp = {v for e, v in gt.items() if e in dropped_go} - kept_disp
    # main's S5 decision: a display whose every naming row is a row of a gameobject the reward catalogue replaces (245006, V1f) leaves
    # S5.4 with it; the walk's reasons (assets_dbc_rows.tsv) name the gameobject, or an UPDATE of CoA's module SQL whose WHERE names it
    replaced_disp = {}
    for r in lc.read_tsv(DATA / 'assets_dbc_rows.tsv'):
        if r['table'] != 'GameObjectDisplayInfo':
            continue
        entries = [display_reason_entry(why) for why in r['why'].split(' | ')]
        if entries and all(e in ctx.replaced_go for e in entries):
            replaced_disp[int(r['id'])] = sorted(set(entries))
    ctx.dbc_replaced = replaced_disp
    for r in lc.read_tsv(DATA / 'assets_dbc_collisions.tsv'):
        if r['table'] not in ('CreatureDisplayInfo', 'CreatureModelData', 'GameObjectDisplayInfo'):
            continue
        if not (r['status'] == 'absent' or r['status'].startswith('collision')):
            continue
        if r['table'] == 'GameObjectDisplayInfo' and int(r['id']) in drop_disp:
            continue
        if r['table'] == 'GameObjectDisplayInfo' and int(r['id']) in replaced_disp:
            for e in replaced_disp[int(r['id'])]:
                ctx.ref('gameobjectdisplayinfo_dbc', ('gameobject', str(e)))
            continue
        rows.append([r['table'], r['id'], r['proposed_id'] or r['id'], 'realm and client', f'assets_dbc_collisions.tsv ({r["status"]}): '
                     + r['why'][:160], r['table']])
    for r in lc.read_tsv(DATA / 'spell_index_rows.tsv'):
        if r['table'] in ('SpellCategory', 'SpellDuration', 'SpellRadius', 'SpellRange', 'SpellDifficulty', 'SummonProperties') and \
                r['ours'].startswith(('absent in ours', 'ours has another row', 'NEEDED', 'moves to')):
            m = re.match(r'moves to (\d+)', r['ours'])
            our_id = m.group(1) if m else r['id']
            if 'needs a new id' in r['ours']:   # ours holds another row at CoA's id: an id of ours from the ledger, free on both sides
                key = f'manastorm:{r["table"]}:{r["id"]}'
                our_id = spell_index_ledger().get(key)
                tbl = r['table'].lower() + '_dbc'
                if our_id is None:
                    fails.append(f'S5.4 {r["table"]} {r["id"]}: needs a new id, and pipeline/ledger/spell_index.tsv has no {key}')
                elif our_id in dbc_records(lc.OUR_DBC / f'{r["table"]}.dbc') or \
                        ctx.ours.query(f'SELECT COUNT(*) FROM `{tbl}` WHERE ID = {our_id}', ctx.ours.schema)[0][0] != '0':
                    fails.append(f'S5.4 {r["table"]} {r["id"]}: the ledger\'s id {our_id} is a row of ours ({r["table"]}.dbc or {tbl})')
            # the client reads no SpellDifficulty row (every appended spell names 0; MANASTORM_DATABASE_MIGRATIONS.md "Spell index rows")
            rows.append([r['table'], r['id'], our_id, 'realm' if r['table'] == 'SpellDifficulty' else 'realm and client',
                         f'spell_index_rows.tsv: {r["ours"][:120]}; CoA\'s row {r["CoA\'s row (the fields our realm reads)"][:60]}', r['table']])
    for r in lc.read_tsv(DATA / 'realm_currency_types.tsv'):
        if r['side'].startswith('appended'):
            rows.append(['CurrencyTypes', r['id'], r['id'], 'realm and client', f'realm_currency_types.tsv: item {r["item"]}, bit {r["bit"]}; '
                         + r['why'][:120], 'CurrencyTypes'])
    maps = sorted({r['native_map'] for r in lc.read_tsv(DATA / 'floor_map_needs.tsv') if r['native_map'].isdigit()}, key=int)
    for m_ in maps:
        rows.append(['Map', m_, m_, 'realm and client', "floor_map_needs.tsv: a native floor's map (Ascension's row; assets_dbc_rows.tsv)", 'Map'])
    seen = set()
    for r in lc.read_tsv(DATA / 'native_map_difficulty.tsv'):
        if r['dbc'] == 'MapDifficulty' and r['row'] not in seen:
            seen.add(r['row'])
            rows.append(['MapDifficulty', r['row'], r['row'], 'realm and client', f'native_map_difficulty.tsv: map {r["map"]} ({r["source"]})',
                         'MapDifficulty'])
    used = sorted({int(d['ExtendedCost']) for d in ctx.rows.get('npc_vendor', []) if d.get('ExtendedCost') not in (None, '', '0')})
    ours_ec, coa_ec = dbc_records(lc.OUR_DBC / 'ItemExtendedCost.dbc'), dbc_records(lc.COA_DBC / 'ItemExtendedCost.dbc')
    for i in used:
        if i in ours_ec and ours_ec[i] == coa_ec.get(i):
            continue
        if i not in coa_ec:
            fails.append(f'ItemExtendedCost {i}: a ported vendor row names it and CoA\'s DBC has no such row')
            continue
        rows.append(['ItemExtendedCost', i, i, 'realm and client', f"CoA's ItemExtendedCost.dbc row, named by a ported npc_vendor row; "
                     f"{'ours has another row at this id' if i in ours_ec else 'absent in ours'}", 'ItemExtendedCost'])
    # costs only the set-apart vendor rows (the catalogue's replaced items) named: not brought; the plan counts them
    gone = sorted({int(d['ExtendedCost']) for d in ctx.apart_rows.get('npc_vendor', []) if d.get('ExtendedCost') not in (None, '', '0')}
                  - set(used))
    gone = [i for i in gone if not (i in ours_ec and ours_ec[i] == coa_ec.get(i))]
    if mutate == 'dbc':
        rows = rows[1:]
        print('mutation: the first S5.4 row left out')
    got = collections.Counter(r[5] for r in rows)
    got['ItemExtendedCost'] += len(gone)   # the plan's count, less what only replaced rows named (s5_pending.tsv lists them)
    got['GameObjectDisplayInfo'] += len(replaced_disp)   # the same for the displays only a replaced gameobject named
    ctx.ec_gone = gone
    for t in ('CreatureDisplayInfo', 'CreatureModelData', 'GameObjectDisplayInfo', 'SpellCategory', 'SpellDuration', 'SpellRadius',
              'SpellRange', 'SpellDifficulty', 'SummonProperties', 'CurrencyTypes', 'Map', 'MapDifficulty', 'ItemExtendedCost'):
        if got.get(t, 0) != plan.get(t, 0):
            fails.append(f'S5.4 {t}: {got.get(t, 0)} rows listed, the plan (s5_order.tsv) says {plan.get(t, 0)}')
    seen_ids = collections.Counter((r[0], str(r[2])) for r in rows)
    for k, n in seen_ids.items():
        if n > 1:
            fails.append(f'S5.4 {k[0]} {k[1]}: our id given to {n} rows')
    return rows, fails


def spell_index_ledger():
    out = {}
    p = REPO / 'pipeline' / 'ledger' / 'spell_index.tsv'
    if p.exists():
        for ln in p.read_text(encoding='utf-8').splitlines():
            if ln and not ln.startswith('#'):
                k, v = ln.split('\t')
                out[k] = int(v)
    return out


def dbc_records(p):
    import struct
    b = Path(p).read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    return {struct.unpack_from('<I', b, 20 + i * rs)[0]: b[20 + i * rs:20 + (i + 1) * rs] for i in range(n)}


def plan_rows():
    return {r['table']: int(r['rows']) for r in lc.read_tsv(DATA / 's5_order.tsv')}


def verify_text(files):
    """apply files hold only INSERTs and comments; rollbacks only DELETE ... WHERE (key) IN (...)."""
    fails = []
    for name, text in files.items():
        for st in re.split(r';\s*\n', text):
            st = '\n'.join(ln for ln in st.split('\n') if not ln.startswith('--')).strip()
            if not st or st.startswith('SET NAMES'):
                continue
            if name.startswith('apply/') and not st.startswith('INSERT INTO '):
                fails.append(f'{name}: a statement other than INSERT: {st[:60]}')
            if name.startswith('rollback/') and not re.match(r'DELETE FROM `\w+` WHERE \(', st):
                fails.append(f'{name}: a statement other than DELETE by key: {st[:60]}')
    return fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--write', action='store_true')
    g.add_argument('--check', action='store_true')
    ap.add_argument('--mutate', choices=['collision', 'count', 'replace', 'ref', 'script', 'checklist', 'dbc', 'catalogue',
                                         'catalogue_checklist', 'width', 'adjusted_text', 'dbc_needs'])
    a = ap.parse_args()
    if a.write and a.mutate:
        print('refused: a mutation run writes nothing')
        return 2
    ours = lc.OurRealm()
    try:
        ctx = Ctx(ours)
        ctx.mutate = a.mutate
        files, counts, columns, written, fails = build(ctx, a.mutate)
        fails += check_refs(ctx, a.mutate)
        fails += check_catalogue(ctx, a.mutate)
        types = []
        for t in sorted(ctx.used):
            tt = module_types(t) if t.startswith('atherion_run_') else live_types(ctx, t)
            types += [dict(r, table=t) for r in tt]
        fails += check_types(ctx, types, a.mutate)
        dbc_needs, f_ = check_dbc_needs(ctx, a.mutate)
        fails += f_
        for k in sorted(set(adjusted_texts()) - ctx.adjusted_used):
            fails.append(f's5_adjusted_text.tsv {k}: no written row takes this text (the row is gone or keyed otherwise)')
        plan = plan_rows()
        dbc_rows, f_ = s54_rows(plan, ctx, a.mutate)
        fails += f_
        # S5.2: ItemExtendedCost's rows differ from the plan by the costs only the set-apart vendor rows named; those rows' items are
        # the catalogue's replaced ones, whose checklist rows say so
        for d in ctx.apart_rows.get('npc_vendor', []):
            if str(d.get('ExtendedCost') or '0').isdigit() and int(d.get('ExtendedCost') or 0) in set(getattr(ctx, 'ec_gone', [])):
                ctx.ref('itemextendedcost_dbc', ('item', str(d['item'])))
    finally:
        ours.close()
    fails += ctx.fails + verify_text(files)
    rows = []
    by_table = {t: n for t, n in written.items()}
    for ptable, n in plan.items():
        t = PLAN_TABLE.get(ptable)
        if t is None:
            continue
        got = by_table.get(t, 0) if t not in PENDING_WHY else 0
        rows.append([ptable, t, n, got])
    count_rows = []
    pending = []
    disp = checklist_dispositions()
    if a.mutate == 'checklist':
        ctx.refs['gameobject'] = {('gameobject', '254375')}
        disp[('gameobject', '254375')] = 'kept: CoA gameobject added (S5)'
        print('mutation: the checklist keeps gameobject 254375, which the migrations set apart')
    for num, t, n, _, src, why in counts:
        prow = next((p for p in rows if p[1] == t), None)
        pn = prow[2] if prow else ''
        refs = ''
        if isinstance(n, int) and prow and n != pn and t not in PENDING_WHY:
            # S5.2: a difference from the plan is an adjusted, dropped or replaced checklist row, never a note alone
            rr = sorted(ctx.refs.get(t, ()))
            if not rr:
                fails.append(f'{t}: {n} rows written, the plan (s5_order.tsv) says {pn}, and no checklist row records why')
            for k in rr:
                if k[0] == 'held':   # an owed decision of main's, listed in s5_pending.tsv; S5.2 is not done until it is made
                    continue
                d = disp.get(k)
                if d is None:
                    fails.append(f'{t}: its checklist row {k[0]} {k[1]} is not in the checklist')
                elif not d.startswith(('adjusted', 'dropped', 'replaced')):
                    fails.append(f'{t}: its checklist row {k[0]} {k[1]} says "{d[:40]}", not adjusted, dropped or replaced')
            refs = '; '.join(f'{k[0]} `{k[1]}`: ' + ("held for main's decision (s5_pending.tsv)" if k[0] == 'held'
                                                     else disp.get(k, 'MISSING')[:60]) for k in rr)
            why = f'differs from the plan by {n - pn}: ' + (why or '')
        count_rows.append([tag(num), t, n, pn, src, refs, why])
    planned = {PLAN_TABLE.get(p) for p in plan}
    for ptable, n in plan.items():
        if PLAN_TABLE.get(ptable) is None and n:
            pending.append([ptable, n, 'no migration yet: ' + PENDING.get(ptable, 'waits on its source rows or a decision (below)')])
        elif PLAN_TABLE.get(ptable) in PENDING_WHY:
            pending.append([ptable, n, PENDING_WHY[PLAN_TABLE[ptable]]])
    for t, c in sorted(ctx.apart.items()):
        pending.append([f'{t} (rows the migration sets apart)', sum(c.values()), '; '.join(f'{n}: {w}' for w, n in sorted(c.items()))])
    if getattr(ctx, 'dbc_replaced', None):
        pending.append(['GameObjectDisplayInfo (S5.4 rows not brought)', len(ctx.dbc_replaced),
                        'replaced: only a gameobject MANASTORM_REWARDS.md replaces named them (' + '; '.join(
                            f'{d}: gameobject {", ".join(map(str, e))} ({", ".join(ctx.replaced_go[e[0]])})'
                            for d, e in sorted(ctx.dbc_replaced.items())) + '); the plan (s5_order.tsv) still counts them'])
    if getattr(ctx, 'ec_gone', None):
        pending.append(['ItemExtendedCost (S5.4 rows not brought)', len(ctx.ec_gone),
                        'costs only the set-apart vendor rows named (items MANASTORM_REWARDS.md replaces): '
                        + ', '.join(map(str, ctx.ec_gone)) + '; the plan (s5_order.tsv) still counts them'])
    tbc = sorted({int(r['bracket_id']) for r in lc.read_tsv(DATA / 'custom_manastorm_cache_bracket.tsv')
                  if r['bracket_id'].isdigit() and 100 <= int(r['bracket_id']) < 1000})
    named = sorted({int(r['bracket_id']) for r in lc.read_tsv(DATA / 'custom_manastorm_cache_bracket.tsv')
                    if r['bracket_id'].isdigit() and 100 <= int(r['bracket_id']) < 1000 and re.search(r'Heroic|Mythic', r['comment'] or '')})
    pending.append([f'TBC cache brackets {tbc[0]}-{tbc[-1]} (manastorm_cache_bracket, track 2)', len(tbc),
                    "disabled, as in CoA; the five whose caches' descriptions did not fit have ours (s5_adjusted_text.tsv); names "
                    f"stay CoA's: the {len(named)} brackets (and their caches) naming a Heroic or Mythic tier, Ascension's with no "
                    "counterpart here, are renamed when S8 enables the TBC brackets (MANASTORM_REWARDS.md K2): "
                    + ', '.join(map(str, named))])
    if OWED_SPELLS:
        pending.append(['spells kept items name and no one has (OWED_SPELLS)', len(OWED_SPELLS),
                        'owed to the spell set and the client appendix (main and agent 2); until then our realm loads each item with '
                        'that spell zeroed: ' + '; '.join(f'{k} {v}' for k, v in sorted(OWED_SPELLS.items()))])
    for i, why in sorted(HELD.items()):
        n = sum(1 for t_, rr in ctx.held_rows.items() for r in rr if i in item_refs(t_, r))
        pending.append([f'held for main\'s decision: item {i} and the rows naming it', n,
                        why + '; nothing is cut: widen item_template.description (a core patch), a shorter text of ours as an '
                        'adjusted row, or drop it'])
    # main's S5 decision: each row the catalogue replaces, and what its place needs (the catalogue's own reward: S8's work)
    by_row = collections.defaultdict(list)
    for i, rr in ctx.replaced.items():
        for r_ in rr:
            by_row[r_].append(i)
    for r_, ids in sorted(by_row.items()):
        pending.append([f'MANASTORM_REWARDS.md {r_} (replaced): items {", ".join(map(str, sorted(ids)))}', len(ids),
                        "its place needs the catalogue's own reward, S8's work (not written here): "
                        + re.sub(r'\*\*', '', mcat.ours_text(ctx.catalogue_rows[r_]['status']))[:300]])
    out_tables = {
        'counts.tsv': (['migration', 'table', 'rows written', "the plan's rows (s5_order.tsv)", 'source',
                        'the checklist rows that record a difference (S5.2)', 'why they differ, or notes'], count_rows),
        's5_dbc_rows.tsv': (['dbc', "CoA's id", 'our id', 'read by', 'source', "the plan's table (s5_order.tsv)"], dbc_rows),
        's5_column_types.tsv': (TYPE_COLS, [[t.get(c) for c in TYPE_COLS] for t in types]),
        's5_dbc_needs.tsv': (['store', 'key (its .dbc key field, or its *_dbc key column)', 'what has it', 'needed by (table.column rows)',
                              "the first row's key"], dbc_needs),
        's5_columns.tsv': (['table', 'our columns written', "CoA's columns dropped (ours has none)", 'our columns left to their default'], columns),
        's5_pending.tsv': (['the plan\'s table (s5_order.tsv)', 'rows', 'why it waits'], pending),
    }
    import io
    rendered = {}
    for name, (head, rr) in out_tables.items():
        buf = io.StringIO()
        buf.write('\t'.join(head) + '\n')
        for r in rr:
            buf.write('\t'.join(lc.tsv_cell(v) for v in r) + '\n')
        rendered[name] = buf.getvalue()
    if a.check:
        for name, text in files.items():
            p = MIG / name
            if not p.exists() or p.read_text(encoding='utf-8') != text:
                fails.append(f'server/sql/manastorm/{name} differs from what the data writes: run --write')
        for name, text in rendered.items():
            p = DATA / name
            if not p.exists() or p.read_text(encoding='utf-8').replace('\r\n', '\n') != text:
                fails.append(f'data/{name} differs: run --write')
    for f in fails[:30]:
        print('FAIL', f)
    total = sum(n for _, _, n, *_ in counts if isinstance(n, int))
    print(f's5 migrations: {len(MIGRATIONS)} migrations, {total} rows; {len(pending)} planned tables pending; '
          + ('PASS' if not fails else f'FAIL ({len(fails)})'))
    if a.write and not fails:
        for name, text in files.items():
            p = MIG / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding='utf-8', newline='\n')
        for name, text in rendered.items():
            (DATA / name).write_text(text, encoding='utf-8', newline='\n')
        print(f'wrote {len(files)} files to {MIG} and {", ".join(rendered)}')
    return 1 if fails else 0


PENDING = {
    'the schema: the module\'s atherion_run_* tables and the character tables (_char_pending_xp, _char_pending_money, _char_pending_cosmetic, ...)':
        'mod-atherion-runs\' own schema files (data/sql/db-world, db-characters); s5_driver.py applies them as step 1',
    'CurrencyTypes': 'S5.4: a server DBC file, not currencytypes_dbc (manastorm_dbc.py server <folder>: the live file\'s records and strings unchanged, rows 602 and 603 after them; main deploys it). The store is indexed by ItemID and DBCDatabaseLoader sizes its index from the first row of ORDER BY ID DESC (603, item 1297307), so 602 (item 1297308) would be written one past it',
    'spell_dbc (and our Spell.dbc appendix)': 'spell_dbc rows built from CoA\'s Spell.dbc with the adjusted references '
                                              '(spell_adjusted_refs.tsv): main\'s Spell.dbc appendix and the realm\'s rows together',
    'Manastorm.dbc (the realm\'s copy)': 'a file (server/dbc/Manastorm.dbc), not a table: copied by the driver',
    'the maps\' server files (map, vmap, mmap)': 'files, extracted by main / agent 2 (MANASTORM_MPQ_DEPLOYMENT.md)',
    'run-only spawns (atherion_run_spawn)': 'the module has no atherion_run_spawn table yet: agent 5\'s schema',
    'atherion_run_creature_overlay': "the overlay's columns: agent 1's proposal in s5_mapping_proposal.tsv (five columns the "
                                     "module lacks: name, subname, npcflag, CreatureImmunitiesId, ManaModifier); main settles it "
                                     "with agent 5",
}
PENDING.update({t: "a content table onto atherion_run_* (design section 6): agent 1's proposed column mapping is in "
                   "s5_mapping_proposal.tsv; main settles it with agent 5" for t in (
                    'manastorm_affix_catalog', 'manastorm_affix_policy', 'manastorm_affix_rank_spell', 'manastorm_cache_bracket',
                    'manastorm_cache_unlock_requirement', 'manastorm_chaotic_link_spawn', 'manastorm_endgame_group_scaling',
                    'manastorm_endgame_scaling_curve', 'manastorm_floor_experience', 'manastorm_greedy_demon_loot_pool',
                    'manastorm_greedy_demon_rule', 'manastorm_group_scaling', 'manastorm_hub_return', 'manastorm_material_cache_pool',
                    'manastorm_potential_reward', 'manastorm_private_creature',
                    'manastorm_reward_catalog (into atherion_run_reward_rule and _reward_pool)', 'manastorm_reward_group_multiplier',
                    'manastorm_reward_rule', 'manastorm_scaling_curve', 'manastorm_segment', 'manastorm_segment_spawn',
                    'manastorm_tele_owner', 'manastorm_treasure_keeper_rule', 'manastorm_unlock', 'manastorm_unlock_grant',
                    'manastorm_unlock_message', 'manastorm_unlock_trigger',
                    'the engine\'s graveyard table (floor_graveyards.tsv)')})


if __name__ == '__main__':
    sys.exit(main())

"""Manastorm S3 review 6, finding 4: the S5 migrations in dependency order.

Every table S5 writes, its step, the tables its rows reference and its row count, read from the committed tables of the
extract and the load checks (docs/manastorm/data). A step is booted and counted before the next (the migration plan's
three runs), so a row whose reference arrives in a later step is dropped or mis-loaded by that boot: the check fails on
any reference to a later step. The one kind of reference allowed forward is a value the core reads only when a spell is
cast (a summon's creature or gameobject entry: SpellEffects.cpp reads it at the cast, SpellMgr does not check it at load);
each is listed with its rows and why.

The steps are design section 12's nine (revision 9): the schema; the spell index and shared DBC rows; the spells; the
maps; the templates; spawns and copies; the overlay and the run store; conditions, vendors, ItemExtendedCost and the
game_event rows; content and rewards. item_template sits with the templates (step 5): vendors and content name it.

  python -I manastorm_s5_order.py --write     writes docs/manastorm/data/s5_order.tsv
  python -I manastorm_s5_order.py --check     recomputes and compares; fails on a forward reference or a stale table
  --mutate                                    the run SmartAI store moved before the templates (must fail)
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
REPO = HERE.parents[2]
WORKSPACE = REPO.parent if REPO.parent.name != 'lanes' else REPO.parent.parent
DATA = REPO / 'docs' / 'manastorm' / 'data'
CORE = WORKSPACE / 'azerothcore-wotlk'
COA_DBC = Path('E:/WOW COA COMPILE SOURCE AND GAME/CoA-MOJ-SERVER/Data/dbc')
OUT = DATA / 's5_order.tsv'
csv.field_size_limit(1 << 30)

STEPS = {1: 'the schema',
         2: ("S5.4's shared DBC rows, the realm side first: its own migration, 02_dbc (lane ms-dbc1, manastorm_dbc.py: the realm's "
             "*_dbc rows), before 04 and 05, which read them (main's S5 decision: a creature_model_info row for a display the realm "
             "has not got crashed the start); the client side main packs"),
         3: 'the spells',
         4: "the maps: instance_template, AreaTable, and the realm's map, vmap and mmap files (Map and MapDifficulty come with 02_dbc)",
         5: 'creature and gameobject templates',
         6: "spawns, the native maps' copies, pools, waypoints, formations, graveyard copies, game_tele",
         7: 'the creature overlay and the run SmartAI store with its index', 8: 'conditions, npc_vendor, the game_event rows (ItemExtendedCost comes with 02_dbc)',
         9: "Manastorm's content tables and the rewards from the catalogue"}
# main's step for each table, by name (design section 12, revision 9); the rest follow their old step + 1
# SpellDifficulty: step 3, after the spells it names (main's S5 decision: LoadDBCStores logs each missing spell, DBCStores.cpp:483-487,
# so a row before its spells breaks B1 after step 2): migration 03c_spelldifficulty, after 03b_spell_dbc
MAIN_STEP = {'ItemExtendedCost': 2, 'Map': 2, 'MapDifficulty': 2, 'SpellDifficulty': 3, 'game_event_creature (floors)': 8, 'game_event_gameobject (floors)': 8,
             'game_event_npcflag (floors)': 8}


def read_tsv(p):
    if not p.exists():
        return []
    with open(p, encoding='utf-8', newline='') as f:
        r = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        head = next(r, None)
        return [dict(zip(head, row)) for row in r]


def stock(table):
    p = CORE / 'data' / 'sql' / 'base' / 'db_world' / f'{table}.sql'
    return {int(m.group(1)) for m in re.finditer(r'^\((\d+),', p.read_text(encoding='utf-8', errors='replace'), re.M)} if p.exists() else set()


def count_added(kind_file, table):
    st = stock(table)
    keys = {r['key'].split('|')[0] for r in read_tsv(DATA / kind_file) if r['table'] == table}
    return sum(1 for k in keys if k.lstrip('-').isdigit() and int(k) not in st)


def counts():
    c = {}
    sir = read_tsv(DATA / 'spell_index_rows.tsv')
    need = collections.Counter(r['table'] for r in sir if r['ours'].startswith(('absent in ours', 'ours has another row', 'NEEDED', 'moves to')))
    for t in ('SpellCategory', 'SpellDuration', 'SpellRadius', 'SpellRange', 'SpellDifficulty', 'SummonProperties'):
        c[t] = need.get(t, 0)
    adc = read_tsv(DATA / 'assets_dbc_collisions.tsv')
    # main's S5 decision: a display only a dropped gameobject uses (the checklist's dropped rows: 254375's 254087) is not brought
    chk_ = (REPO / 'docs' / 'manastorm' / 'MANASTORM_PARITY_CHECKLIST.md').read_text(encoding='utf-8')
    dropped_go = {int(x) for x in re.findall(r'^\| `(\d+)` \| gameobject \|[^|]*\|[^|]*\|[^|]*\| dropped', chk_, re.M)}
    gt = {}
    for r in read_tsv(DATA / 'gameobjects.tsv'):
        if r['table'] == 'gameobject_template' and 'db' in (r['sources'] or '').split(';'):
            d = json.loads(r['data'])
            gt[int(d[0])] = int(d[2])
    drop_disp = {v for e, v in gt.items() if e in dropped_go} - {v for e, v in gt.items() if e not in dropped_go}
    for t in ('CreatureDisplayInfo', 'CreatureModelData', 'GameObjectDisplayInfo'):
        c[t] = sum(1 for r in adc if r['table'] == t and (r['status'] == 'absent' or r['status'].startswith('collision'))
                   and not (t == 'GameObjectDisplayInfo' and int(r['id']) in drop_disp))
    s5 = {r['table']: int(r['rows the port carries']) for r in read_tsv(DATA / 's5_world_rows.tsv')}
    c['ItemExtendedCost'] = s5.get('ItemExtendedCost.dbc', 0)
    # main's bc0b791a: the realm's CurrencyTypes rows S5 appends, and the shipped items whose token bag family needs one
    c['CurrencyTypes'] = sum(1 for r in read_tsv(DATA / 'realm_currency_types.tsv') if r['side'].startswith('appended'))
    c['currency token items'] = len(read_tsv(DATA / 'currency_token_items.tsv'))
    c['spell_dbc'] = len(read_tsv(DATA / 'spell_append.tsv'))
    # the bindings to add: those of the appended spells AzerothCore's base does not bind already, and the module's rows CoA's
    # database holds (a module SQL row it no longer holds is not ported), each pair once
    base = (CORE / 'data' / 'sql' / 'base' / 'db_world' / 'spell_script_names.sql')
    base = set(re.findall(r"^\((-?\d+),\s*'([^']*)'\)", base.read_text(encoding='utf-8', errors='replace'), re.M)) if base.exists() else set()
    ssn = {(r['spell_id'], r['ScriptName']) for r in read_tsv(DATA / 'spell_script_bindings.tsv')
           if not r['where it is defined'].startswith('ours binds it already')}
    for r in read_tsv(DATA / 'spells.tsv'):
        if r['table'] == 'spell_script_names' and 'db' in (r['sources'] or '').split(';'):
            d = json.loads(r['data'])
            ssn.add((str(d[0]), d[1]))
    c['spell_script_names'] = len(ssn - base)
    nmd = read_tsv(DATA / 'native_map_difficulty.tsv')
    c['MapDifficulty'] = len({r['row'] for r in nmd if r['dbc'] == 'MapDifficulty'})
    fmn = read_tsv(DATA / 'floor_map_needs.tsv')
    maps = {r['native_map'] for r in fmn if r['native_map'].isdigit()}
    c['Map'] = len(maps)
    c['instance_template'] = sum(1 for r in fmn if r['need'] == 'instance_template')
    c['map files'] = len(maps)
    chk = (REPO / 'docs' / 'manastorm' / 'MANASTORM_PARITY_CHECKLIST.md').read_text(encoding='utf-8')
    c['creature_template'] = len(re.findall(r'^\| `\d+` \| npc \|.*\| kept: CoA/Ascension creature added', chk, re.M)) + sum(
        1 for r in read_tsv(DATA / 'spell_index_coa_rows.tsv') if r.get('ScriptName (owed rows)') or r.get("CoA's row (owed rows)"))
    c['gameobject_template'] = count_added('gameobjects.tsv', 'gameobject_template')
    c['creature_model_info'] = len(read_tsv(DATA / 'model_info_rows.tsv'))
    c['item_template'] = sum(1 for r in read_tsv(DATA / 'pool_items.tsv') if r['status'].startswith("CoA's own item"))
    rel = collections.Counter()
    for r in read_tsv(DATA / 'floor_related_copy.tsv'):
        if r['table'].startswith('waypoint_data points copied'):
            rel['waypoint_data'] += int(r['rows'] or 0)
        elif '(' not in r['table']:
            rel[r['table']] += int(r['rows'] or 0)
        elif False:
            rel['waypoint_data'] += int(r['rows'] or 0)
        elif r['table'].startswith('pool_template (pools with a copied member'):
            rel['pool_template'] += int(r['rows'] or 0)
    wir = {r['table']: r for r in read_tsv(DATA / 'world_id_ranges.tsv')}
    remap = read_tsv(DATA / 'floor_spawn_remap.tsv')
    c['creature'] = int(wir.get('creature', {}).get("CoA adds (keys not in AzerothCore's 3.3.5 base)") or 0) + sum(
        1 for r in remap if r['kind'] == 'creature' and r['disposition'] == 'copied')
    c['gameobject'] = int(wir.get('gameobject', {}).get("CoA adds (keys not in AzerothCore's 3.3.5 base)") or 0) + sum(
        1 for r in remap if r['kind'] == 'gameobject' and r['disposition'] == 'copied')
    for t in ('creature_addon', 'gameobject_addon', 'pool_template', 'pool_creature', 'pool_gameobject', 'creature_formations',
              'creature_multispawn', 'spawn_group', 'waypoint_data', 'game_event_creature', 'game_event_gameobject', 'game_event_npcflag',
              'game_event_npc_vendor', 'custom_emote_marks', 'smart_scripts', 'pool_pool', 'spawn_group_template'):
        c['floor ' + t] = rel.get(t, 0)
    c['game_tele'] = s5.get('game_tele', 0)
    c['game_graveyard'] = len(read_tsv(DATA / 'floor_graveyard_copies.tsv'))
    c['run-only spawns'] = sum(1 for r in read_tsv(DATA / 'spawn_guid_check.tsv') if r['status'].startswith('MISMATCH'))
    od = read_tsv(DATA / 'overlay_diffs.tsv')
    c['overlay'] = sum(1 for r in od if r['class'] in ('kept', 'adjusted') and r['table'] != 'smart_scripts')
    c['run store'] = len(read_tsv(DATA / 'run_smart_scripts.tsv'))
    c['run index'] = len(read_tsv(DATA / 'run_smart_index.tsv'))
    c['conditions'] = s5.get('conditions', 0)
    c['npc_vendor'] = s5.get('npc_vendor', 0)
    c['graveyard table'] = len(read_tsv(DATA / 'floor_graveyards.tsv'))
    content = {}
    for p in sorted(DATA.glob('custom_manastorm_*.tsv')):
        rows = read_tsv(p)
        n = sum(1 for r in rows if r.get('final') == 'module') or len(rows)
        content[p.stem[len('custom_'):]] = n
    c['greedy pool'] = len(read_tsv(DATA / 'greedy_pool_rule.tsv'))
    # the module's DBCs (CoA's server data, the same bytes as Ascension's client) and the reward catalogue's rows
    import struct
    for nm in ('Manastorm.dbc', 'ManastormModifiers.dbc'):
        pth = COA_DBC / nm
        c[nm] = struct.unpack('<4s4I', pth.read_bytes()[:20])[1] if pth.exists() else 0
    rw = (REPO / 'docs' / 'manastorm' / 'MANASTORM_REWARDS.md').read_text(encoding='utf-8')
    c['reward catalog'] = len(re.findall(r'^\| ([A-Z][0-9]+[a-z]?) \|', rw, re.M))
    return c, content


def tables(c, content):
    """(table, step, side, rows, [(referenced table, kind, rows, why)], note). kind: 'load' (the boot reads and checks it) or
    'cast' (read when a spell is cast, never at load)."""
    T = []
    for t in ('SpellCategory', 'SpellDuration', 'SpellRadius', 'SpellRange', 'SpellDifficulty', 'SummonProperties'):
        refs = [('spell_dbc (and our Spell.dbc appendix)', 'load', c[t], 'DifficultySpellID_1..4: LoadDBCStores logs and zeroes a '
                 'missing spell (DBCStores.cpp:483-487)')] if t == 'SpellDifficulty' else []
        T.append((t, 1, 'realm DBC and *_dbc table (client: agent 2)' if t != 'SpellDifficulty' else 'realm: spelldifficulty_dbc '
                  '(03c_spelldifficulty, manastorm_dbc.py); the client reads none', c[t], refs, 'spell index rows the appended spells name'))
    T.append(('CreatureModelData', 1, 'realm DBC (client: agent 2)', c['CreatureModelData'], [], ''))
    T.append(('CreatureDisplayInfo', 1, 'realm DBC (client: agent 2)', c['CreatureDisplayInfo'],
              [('CreatureModelData', 'load', c['CreatureDisplayInfo'], 'ModelID')], ''))
    T.append(('GameObjectDisplayInfo', 1, 'realm DBC (client: agent 2)', c['GameObjectDisplayInfo'], [], ''))
    T.append(('CurrencyTypes', 1, 'realm DBC file, not currencytypes_dbc (manastorm_dbc.py server: DBCDatabaseLoader would write 602 '
              'one entry past the index it sizes from 603); client: the same rows and bits in manastorm-tables.MPQ', c['CurrencyTypes'], [],
              'Bonzo Bolts 602 and Bedlam Bullion 603 (realm_currency_types.tsv); the store is indexed by item id '
              '(CurrencyTypesfmt "xnxi")'))
    T.append(('ItemExtendedCost', 1, 'realm DBC (client: agent 2)', c['ItemExtendedCost'], [],
              'its required items are read when a vendor sells, never at load'))
    T.append(('spell_dbc (and our Spell.dbc appendix)', 2, 'realm and client (main)', c['spell_dbc'],
              [('SpellCategory', 'load', c['SpellCategory'], 'Category'), ('SpellDuration', 'load', c['SpellDuration'], 'DurationIndex'),
               ('SpellRadius', 'load', c['SpellRadius'], 'EffectRadiusIndex'), ('SpellRange', 'load', c['SpellRange'], 'RangeIndex'),
               ('SpellDifficulty', 'load', c['SpellDifficulty'], 'SpellDifficultyId'),
               ('creature_template (and _model, _addon, _spell, _resistance, equip)', 'cast', 15, 'a summon effect\'s MiscValue (spell_index_rows.tsv: 15 entries the port adds); '
                'read by the summon at the cast'), ('gameobject_template', 'cast', 3, 'a gameobject summon\'s MiscValue, at the cast')],
              ''))
    T.append(('spell_script_names', 2, 'realm', c['spell_script_names'], [('spell_dbc (and our Spell.dbc appendix)', 'load', c['spell_script_names'], 'spell_id')],
              'CoA\'s own scripts among them are owed with their code (spell_script_bindings.tsv)'))
    T.append(('Map', 3, 'realm DBC and client (agent 2)', c['Map'], [], 'the native maps'))
    T.append(('Manastorm.dbc (the realm\'s copy)', 3, 'realm file: Manastorm.NativeDBCPath, else <DataDir>/dbc/Manastorm.dbc '
              '(ManastormDataStore.cpp:43-45); our realm\'s DataDir is "." (worldserver.conf:185), so server/dbc/Manastorm.dbc '
              'beside the realm\'s other DBCs; the client\'s copy is agent 2\'s', c['Manastorm.dbc'],
              [('Map', 'load', c['Manastorm.dbc'], 'word 2, the native map, compared with the segment\'s')],
              'a segment without its matching row (segment, native map, difficulty, encounter) is disabled at load '
              '(ManastormDataStore.cpp:622-642), so the content tables come after it'))
    T.append(('ManastormModifiers.dbc', 3, 'client only (agent 2): the realm reads no copy; ManastormMgr.cpp:6482 only cites its '
              'word 11 for the client\'s formula', c['ManastormModifiers.dbc'], [], 'deployed with the client\'s pack'))
    T.append(('MapDifficulty', 3, 'realm DBC and client', c['MapDifficulty'], [('Map', 'load', c['MapDifficulty'], 'MapID')], ''))
    T.append(('AreaTable', 3, 'none to add', 0, [], 'the tiles carry stock area IDs (floor_map_needs.tsv)'))
    T.append(('instance_template', 3, 'realm', c['instance_template'], [('Map', 'load', c['instance_template'], 'map')], ''))
    T.append(("the maps' server files (map, vmap, mmap)", 3, 'realm files', c['map files'], [('Map', 'load', c['map files'], 'the map id')], ''))
    T.append(('creature_template (and _model, _addon, _spell, _resistance, equip)', 4, 'realm', c['creature_template'],
              [('spell_dbc (and our Spell.dbc appendix)', 'load', c['creature_template'], 'creature_template_spell: CheckCreatureTemplate '
                'sets an unknown spell to 0 (ObjectMgr.cpp:1193)'), ('CreatureDisplayInfo', 'load', c['creature_template'],
                                                                      'creature_template_model.CreatureDisplayID')], ''))
    T.append(('creature_model_info', 4, 'realm', c['creature_model_info'],
              [('CreatureDisplayInfo', 'load', c['creature_model_info'], 'DisplayID, keyed to the display the plan gives it '
                '(model_info_rows.tsv)')], "CoA's 11_manastorm_hub_vendors.sql:61-77 (ON DUPLICATE KEY UPDATE): 19942 moves to "
              "9,105,126 with its display; 100722 is CoA's own display, absent in ours"))
    T.append(('gameobject_template', 4, 'realm', c['gameobject_template'], [('GameObjectDisplayInfo', 'load', c['gameobject_template'], 'displayId'),
                                                                           ('spell_dbc (and our Spell.dbc appendix)', 'load', 0, 'data0 of a spell caster')], ''))
    T.append(('item_template', 4, 'realm and client (main)', c['item_template'], [('spell_dbc (and our Spell.dbc appendix)', 'load', c['item_template'],
                                                                                  'spellid_1..5: LoadItemTemplates checks them'),
                                                                                 ('CurrencyTypes', 'load', c['currency token items'],
                                                                                  'BagFamily 0x2000: LoadItemTemplates clears it for an item '
                                                                                  'CurrencyTypes does not list (ObjectMgr.cpp:3821-3828)')], ''))
    sp = ('creature', 5, 'realm', c['creature'], [('creature_template (and _model, _addon, _spell, _resistance, equip)', 'load', c['creature'], 'id1'),
                                                  ('Map', 'load', c['creature'], 'map: LoadCreatures skips a spawn on a non-existing map (ObjectMgr.cpp:2670)')],
          'CoA\'s own spawns and the native floors\' copies')
    T.append(sp)
    T.append(('gameobject', 5, 'realm', c['gameobject'], [('gameobject_template', 'load', c['gameobject'], 'id'), ('Map', 'load', c['gameobject'], 'map')], ''))
    T.append(('run-only spawns (atherion_run_spawn)', 5, 'realm', c['run-only spawns'], [('creature', 'load', c['run-only spawns'], 'the spawn it replaces')], ''))
    for t in ('creature_addon', 'creature_formations', 'creature_multispawn', 'spawn_group', 'smart_scripts', 'custom_emote_marks'):
        refs = [('creature', 'load', c['floor ' + t], 'guid')]
        if t == 'smart_scripts':
            refs.append(('spell_dbc (and our Spell.dbc appendix)', 'load', c['floor ' + t], 'a cast: SmartAIMgr skips a row naming an unknown spell (SmartScriptMgr.cpp:1153)'))
        if t == 'creature_addon':
            refs.append(('waypoint_data (floors)', 'load', c['floor waypoint_data'], 'path_id'))
        T.append((f'{t} (floors)', 5, 'realm', c['floor ' + t], refs, 'the native floors\' copies'))
    T.append(('gameobject_addon (floors)', 5, 'realm', c['floor gameobject_addon'], [('gameobject', 'load', 1, 'guid')], ''))
    T.append(('waypoint_data (floors)', 5, 'realm', c['floor waypoint_data'], [], 'the paths that differ from ours, under the copy\'s GUID x 10'))
    T.append(('pool_template (floors)', 5, 'realm', c['floor pool_template'], [], ''))
    T.append(('pool_pool (floors)', 5, 'realm', c['floor pool_pool'], [('pool_template (floors)', 'load', c['floor pool_pool'], 'pool_id, mother_pool')],
              "main's S5 decision: the links between the copied pools"))
    T.append(('spawn_group_template (floors)', 5, 'realm', c['floor spawn_group_template'], [],
              "main's S5 decision: CoA's group of copied spawns, its flags kept, under our id (floor_spawn_groups.tsv, "
              'pipeline/ledger/spawn_groups.tsv)'))
    T.append(('pool_creature (floors)', 5, 'realm', c['floor pool_creature'], [('creature', 'load', c['floor pool_creature'], 'guid'),
                                                                               ('pool_template (floors)', 'load', c['floor pool_creature'], 'pool_entry')], ''))
    T.append(('pool_gameobject (floors)', 5, 'realm', c['floor pool_gameobject'], [('gameobject', 'load', c['floor pool_gameobject'], 'guid'),
                                                                                   ('pool_template (floors)', 'load', c['floor pool_gameobject'], 'pool_entry')], ''))
    for t in ('game_event_creature', 'game_event_gameobject', 'game_event_npcflag'):
        tgt = 'gameobject' if 'gameobject' in t else 'creature'
        T.append((f'{t} (floors)', 5, 'realm', c['floor ' + t], [(tgt, 'load', c['floor ' + t], 'guid (the event itself is stock)')],
                  'design section 12 step 8, after the spawns they name'))
    T.append(('game_tele', 5, 'realm', c['game_tele'], [('Map', 'load', 8, 'map of the 8 floor starts (2041, 2103-2109): LoadGameTele drops a '
                                                         'position off the map (ObjectMgr.cpp:9820)')], ''))
    T.append(('game_graveyard (floors)', 5, 'realm', c['game_graveyard'], [('Map', 'load', c['game_graveyard'], 'Map')], ''))
    T.append(('atherion_run_creature_overlay', 6, 'realm', c['overlay'],
              [('creature_template (and _model, _addon, _spell, _resistance, equip)', 'load', c['overlay'], 'entry')], 'the kept template fields'))
    T.append(('atherion_run_smart_scripts (the run store)', 6, 'realm', c['run store'],
              [('spell_dbc (and our Spell.dbc appendix)', 'load', c['run store'], 'its casts (run_smart_spells.tsv)'),
               ('creature_template (and _model, _addon, _spell, _resistance, equip)', 'load', c['run store'], 'entryorguid')], ''))
    T.append(('atherion_run_smart_index', 6, 'realm', c['run index'], [('atherion_run_smart_scripts (the run store)', 'load', c['run index'], 'entry')], ''))
    T.append(('npc_vendor', 7, 'realm', c['npc_vendor'], [('item_template', 'load', c['npc_vendor'], 'item: LoadVendors drops an unknown item'),
                                                         ('ItemExtendedCost', 'load', c['npc_vendor'], 'ExtendedCost (IsVendorItemValid)'),
                                                         ('creature_template (and _model, _addon, _spell, _resistance, equip)', 'load', c['npc_vendor'], 'entry')], ''))
    T.append(('conditions', 7, 'realm', c['conditions'], [('npc_vendor', 'load', c['conditions'], 'source type 23: the vendor row'),
                                                         ('spell_dbc (and our Spell.dbc appendix)', 'load', c['conditions'], 'CONDITION_SPELL 25: the rank spell')], ''))
    T.append(('game_event_npc_vendor (floors)', 7, 'realm', c['floor game_event_npc_vendor'], [('npc_vendor', 'load', c['floor game_event_npc_vendor'], 'item'),
                                                                                              ('creature', 'load', c['floor game_event_npc_vendor'], 'guid')],
              'with the vendors it names'))
    T.append(('the engine\'s graveyard table (floor_graveyards.tsv)', 8, 'realm (module table)', c['graveyard table'],
              [('game_graveyard (floors)', 'load', c['graveyard table'], 'the copies')], ''))
    refs_by = {
        'manastorm_segment': [('Map', 'segment map'), ('game_tele', 'start tele'), ('creature_template (and _model, _addon, _spell, _resistance, equip)', 'objective entry'),
                              ("Manastorm.dbc (the realm's copy)", 'its matching row, or the segment is disabled (ManastormDataStore.cpp:622-642)')],
        'manastorm_segment_spawn': [('creature', 'role GUID'), ('gameobject', 'role GUID'), ("Manastorm.dbc (the realm's copy)", 'its segment\'s row')],
        'manastorm_affix_catalog': [('spell_dbc (and our Spell.dbc appendix)', 'root and trigger spells')],
        'manastorm_affix_rank_spell': [('spell_dbc (and our Spell.dbc appendix)', 'rank spell')],
        'manastorm_cache_bracket': [('item_template', 'cache item')], 'manastorm_material_cache_pool': [('item_template', 'material')],
        'manastorm_potential_reward': [('item_template', 'item')], 'manastorm_reward_rule': [('item_template', 'item')],
        'manastorm_greedy_demon_loot_pool': [('item_template', 'item (rebuilt from ours: greedy_pool_rule.tsv)')],
        'manastorm_chaotic_link_spawn': [('creature_template (and _model, _addon, _spell, _resistance, equip)', 'entry')],
        'manastorm_private_creature': [('creature', 'guid')], 'manastorm_hub_return': [('gameobject', 'pad GUID')],
        'manastorm_unlock_grant': [('spell_dbc (and our Spell.dbc appendix)', 'granted spell')],
    }
    T.append(('manastorm_reward_catalog (into atherion_run_reward_rule and _reward_pool)', 8, 'realm (content table)',
              c['reward catalog'], [('item_template', 'load', c['reward catalog'], 'the rewards\' items')],
              'MANASTORM_REWARDS.md\'s rows, keyed source (design section 2)'))
    for name, n in sorted(content.items()):
        if name == 'manastorm_greedy_demon_loot_pool':
            n = c['greedy pool']
        T.append((name, 8, 'realm (content table)', n, [(r, 'load', n, w) for r, w in refs_by.get(name, [])], ''))
    return T


def model_info_fails(mutate_model=False):
    """S3 review 7, finding 7: a creature_model_info row the port writes is keyed to its display's id in the plan; one keyed to
    a display the plan moves fails (--mutate-model), and so does one whose key our realm holds (model_info_rows.tsv)."""
    plan = {int(r['id']): int(r['proposed_id'] or r['id']) for r in read_tsv(DATA / 'assets_dbc_collisions.tsv')
            if r['table'] == 'CreatureDisplayInfo'}
    fails = []
    for r in read_tsv(DATA / 'model_info_rows.tsv'):
        coa, key = int(r['CoA display']), int(r['our key'])
        if mutate_model and coa == 19942:
            key = coa
            print('mutation: model info 19942 keyed to the display the plan moved')
        if coa in plan and key != plan[coa]:
            fails.append(f'creature_model_info {coa}: keyed {key}, a display the plan moves to {plan[coa]}')
        if 'PRESENT' in r['our row at our key']:
            fails.append(f'creature_model_info {coa} -> {key}: our realm holds that key; CoA\'s update would rewrite ours')
    return fails


def build(mutate=False, mutate_model=False, mutate_dbc=False, mutate_currency=False):
    c, content = counts()
    T = [(t[0], MAIN_STEP.get(t[0], t[1] + 1), *t[2:]) for t in tables(c, content)]
    T.insert(0, ('the schema: the module\'s atherion_run_* tables and the character tables (_char_pending_xp, _char_pending_money, '
                 '_char_pending_cosmetic, ...)', 1, 'realm', 0, [], 'design section 2; tables only, no rows'))
    if mutate:
        T = [(t[0], 4 if t[0].startswith('atherion_run_smart_scripts') else t[1], *t[2:]) for t in T]
        print('mutation: the run SmartAI store moved to step 4, before the templates it names')
    if mutate_dbc:
        T = [(t[0], 3 if t[0] == 'manastorm_segment' else t[1], *t[2:]) for t in T]
        print('mutation: manastorm_segment moved to step 3, before the Manastorm.dbc it needs')
    if mutate_currency:
        T = [(t[0], 9 if t[0] == 'CurrencyTypes' else t[1], *t[2:]) for t in T]
        print('mutation: CurrencyTypes moved to step 9, after the item_template rows whose bag family needs it')
    step = {t[0]: t[1] for t in T}
    rows, fails = [], []
    for name, st, side, n, refs, note in T:
        out = []
        for ref, kind, rn, why in refs:
            rs = step.get(ref)
            if rs is None:
                fails.append(f'{name}: references {ref}, which no step writes')
                continue
            if rs > st and kind != 'cast':
                fails.append(f'{name} (step {st}): {rn} rows reference {ref} (step {rs}), a later step ({why})')
            out.append(f'{ref} [step {rs}{"; read at the cast" if kind == "cast" else ""}] {rn} rows: {why}')
        rows.append([st, STEPS[st], name, side, n, '; '.join(out), note])
    fails += model_info_fails(mutate_model)
    rows.sort(key=lambda r: (r[0], r[2]))
    return rows, fails


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--write', action='store_true')
    g.add_argument('--check', action='store_true')
    ap.add_argument('--mutate', action='store_true')
    ap.add_argument('--mutate-model', action='store_true', help='model info 19942 keyed to its moved display (must fail)')
    ap.add_argument('--mutate-dbc', action='store_true', help='the segments before the Manastorm.dbc they need (must fail)')
    ap.add_argument('--mutate-currency', action='store_true', help='CurrencyTypes after the item_template rows that need it (must fail)')
    a = ap.parse_args()
    if a.write and (a.mutate or a.mutate_model or a.mutate_dbc or a.mutate_currency):
        print('refused: a mutation run writes nothing')
        return 2
    rows, fails = build(a.mutate, a.mutate_model, a.mutate_dbc, a.mutate_currency)
    head = ['step', 'what the step is', 'table', 'side', 'rows', 'references (table [its step] rows: column)', 'note']
    text = '\t'.join(head) + '\n' + ''.join('\t'.join(str(x).replace('\t', ' ') for x in r) + '\n' for r in rows)
    print(f's5 order: {len(rows)} tables in {len({r[0] for r in rows})} steps; ' +
          '; '.join(f'step {s} {sum(1 for r in rows if r[0] == s)}' for s in sorted({r[0] for r in rows})))
    if a.check and not a.mutate and not a.mutate_model and not a.mutate_dbc and not a.mutate_currency and (OUT.read_text(encoding='utf-8') if OUT.exists() else '') != text:
        fails.append('s5_order.tsv differs from the data: run --write')
    for f in fails[:20]:
        print('FAIL', f)
    if a.write and not fails:
        OUT.write_text(text, encoding='utf-8', newline='\n')
        print(f'wrote {OUT}')
    print('s5 order: ' + ('PASS' if not fails else 'FAIL'))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())

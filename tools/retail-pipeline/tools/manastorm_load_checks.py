#!/usr/bin/env python3
"""Manastorm S3 load checks: CoA's Manastorm world data against our live realm (read-only).

Reads our realm's world database with SELECT only (the credentials are parsed from server/configs/worldserver.conf
in memory and handed to mysql.exe through a temporary defaults file that is deleted at once; never printed), the
repack database copy (shared memory, as manastorm_extract.py), and the extract's TSVs (docs/manastorm/data/).

Writes, and checks:
  world_data_diffs.tsv      every stock creature_template field, smart_scripts row and condition CoA's data changes
                            for a creature on an enabled floor: table, key, field, ours, CoA's, Ascension's, the
                            commit that made it; world_data_diffs_summary.tsv counts per table and field
  pool_items.tsv            every item a Manastorm reward or loot table names, against our item_template:
                            ours (stock 3.3.5), CoA's own item to add, a collision with our own item, or missing
  greedy_pool_rule.tsv      CoA's Greedy Demon pool rule applied to our own 3.3.5 items
  spawn_guid_check.tsv      every segment spawn GUID against our creature/gameobject by entry and position
  item_id_overlap.tsv       items CoA names that our realm uses for something else (97919, 97921, 97942, ...)
  world_id_ranges.tsv       every world ID kind CoA adds: its range, collisions with ours, our top, a proposed range

  floor_*.tsv               the enabled native-map floors' population, copied from CoA's continents (manastorm_floors.py)
  greedy_pool_levels.tsv    the rebuilt Greedy Demon pool's size at every player level 1-80, per quality tier
  currency_token_items.tsv  every shipped item with the token bag family (0x2000) and the realm CurrencyTypes row that keeps it
  realm_currency_types.tsv  the realm's CurrencyTypes after S5: our DBC's rows and the rows S5 appends
  bullion_costs.tsv         every ItemExtendedCost naming Bedlam Bullion, with what else it asks and the vendor rows using it

  python -I pipeline/tools/manastorm_load_checks.py --check [--only <check>] [--mutate <check>] [--live-coa]
  python -I pipeline/tools/manastorm_load_checks.py --write [--only <check>] [--live-coa]

--check writes nothing anywhere in the repository: it builds every table in a temporary folder and compares each with the
committed one (equal after line endings, or it fails: the committed evidence must reproduce). A gate reviewer runs this.
--write regenerates: a passing run copies its tables into docs/manastorm/data; a failing run writes nothing.
--live-coa reads CoA's side from the repack copy (shared memory) and writes CoA's input tables again (coa_items.tsv,
floor_tiles.tsv, floor_coa_spawns.tsv, floor_coa_related.tsv); without it CoA's side comes from those committed tables.
--mutate <check> corrupts one input row of that check in memory; it is refused with --write (exit 2) and must fail.
A check fails (exit 1) on a pool item outside our 3.3.5 items, a player level 1-80 with an empty Greedy Demon pool, an
unlisted spawn GUID mismatch, an item collision without a disposition, or a floor whose population, role GUIDs,
objective, teleport or graveyard does not hold on the map it runs on.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import manastorm_floors as mf  # noqa: E402
import manastorm_overlay as mo  # noqa: E402
import manastorm_spell_index as msi  # noqa: E402
import manastorm_stage_rewards as msr  # noqa: E402
import manastorm_encounters_server as me  # noqa: E402
REPO = HERE.parents[2]
WORKSPACE = REPO.parent if REPO.parent.name != 'lanes' else REPO.parent.parent
DATA = REPO / 'docs' / 'manastorm' / 'data'
REF = WORKSPACE / 'manastorm-ref' / 'coa-029d5025e'
OUR_CORE = WORKSPACE / 'azerothcore-wotlk'
MYSQL = WORKSPACE / 'manastorm-ref' / 'coa-db' / 'bin' / 'mysql.exe'
CONF = WORKSPACE / 'server' / 'configs' / 'worldserver.conf'
OUR_DBC = WORKSPACE / 'server' / 'dbc'
COA_DBC = Path('E:/WOW COA COMPILE SOURCE AND GAME/CoA-MOJ-SERVER/Data/dbc')
csv.field_size_limit(1 << 30)
OUT = DATA   # main() points this at a temporary folder; a passing run without a mutation copies it into DATA


def prior(name):
    """An earlier output of this run if it wrote one, else the committed table."""
    return OUT / name if (OUT / name).exists() else DATA / name


STOCK_ITEM_MAX = 56806   # the highest item entry of AzerothCore's 3.3.5 base dump (data/sql/base/db_world/item_template.sql)


def unesc(s):
    if s == '\\N':
        return None
    return re.sub(r'\\(.)', lambda m: {'t': '\t', 'n': '\n', 'r': '\r', '\\': '\\'}.get(m.group(1), m.group(1)), s) if '\\' in s else s


def read_tsv(path):
    with open(path, encoding='utf-8', newline='') as f:
        r = csv.reader(f, delimiter='\t', quoting=csv.QUOTE_NONE)
        head = next(r)
        return [dict(zip(head, (unesc(c) for c in row))) for row in r]


def tsv_cell(v):
    if v is None:
        return '\\N'
    return str(v).replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n').replace('\r', '\\r')


def write_tsv(path, header, rows):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\t'.join(header) + '\n')
        n = 0
        for r in rows:
            f.write('\t'.join(tsv_cell(v) for v in r) + '\n')
            n += 1
    return n


def rows_of(kind_file, table, cols):
    out = []
    for r in read_tsv(DATA / kind_file):
        if r['table'].lower() != table:
            continue
        d = json.loads(r['data'])
        if isinstance(d, list):
            d = dict(zip(cols[table], d))
        d['_sources'] = r['sources'] or ''
        d['_via'] = r['via'] or ''
        if 'db' in d['_sources'].split(';'):   # the repack's row is CoA's current state
            out.append(d)
    return out


class Db:
    """mysql.exe batch queries; rows as lists of strings (None for NULL)."""

    def __init__(self, args):
        self.args = args

    def query(self, sql, database=None):
        cmd = [str(MYSQL)] + self.args + ['-N', '-B', '--raw', '--default-character-set=utf8mb4'] + ([database] if database else [])
        p = subprocess.run(cmd, input=(sql + ';\n').encode('utf-8'), capture_output=True)
        if p.returncode:
            raise RuntimeError(p.stderr.decode('utf-8', 'replace')[:300])
        out = []
        for ln in p.stdout.decode('utf-8', 'surrogateescape').replace('\r\n', '\n').split('\n'):
            if ln:
                out.append([None if v == 'NULL' else v for v in ln.split('\t')])
        return out

    def columns(self, schema, table):
        return [r[0] for r in self.query(f"SELECT column_name FROM information_schema.columns WHERE table_schema='{schema}' "
                                         f"AND table_name='{table}' ORDER BY ordinal_position")]

    def select(self, schema, table, cols, where):
        sel = ', '.join(f"REPLACE(REPLACE(IFNULL(CAST(`{c}` AS CHAR), '\\\\N'), '\\t', ' '), '\\n', ' ')" for c in cols)
        res = []
        for r in self.query(f'SELECT {sel} FROM `{schema}`.`{table}` WHERE {where}'):
            res.append({c: (None if v == '\\N' else v) for c, v in zip(cols, r)})
        return res


class OurRealm(Db):
    """Our live world database, read-only; the login lives in a temporary file only while mysql.exe reads it."""

    def __init__(self):
        info = None
        for ln in open(CONF, encoding='utf-8', errors='replace'):
            m = re.match(r'\s*WorldDatabaseInfo\s*=\s*"([^"]*)"', ln)
            if m:
                info = m.group(1)
        host, port, user, pw, self.schema = info.split(';')
        fd, self._path = tempfile.mkstemp(suffix='.cnf')
        with os.fdopen(fd, 'w') as f:
            f.write(f'[client]\nuser={user}\npassword={pw}\nhost={host}\nport={port}\n')
        super().__init__([f'--defaults-extra-file={self._path}', '--protocol=TCP'])

    def close(self):
        if os.path.exists(self._path):
            os.unlink(self._path)


LIVE_COA = False   # --live-coa: read CoA's side from the repack copy (regenerating); else from the committed tables


def coa_db():
    return Db(['--protocol=MEMORY', '--shared-memory-base-name=COAREF3399', '-uroot'])


def same(a, b):
    if a == b:
        return True
    if a is None or b is None:
        return False
    try:
        x, y = float(a), float(b)
        return abs(x - y) <= 1e-5 * max(1.0, abs(x), abs(y)) if re.search(r'[.eE]', a + b) else x == y
    except ValueError:
        return False


def git(*args):
    return subprocess.run(['git', '-C', str(REF), *args], capture_output=True, text=True, encoding='utf-8', errors='replace').stdout


# --------------------------------------------------------------------------------------------
# What is on an enabled floor
# --------------------------------------------------------------------------------------------
def enabled_floor_creatures(cols):
    segs = [r for r in read_tsv(DATA / 'custom_manastorm_segment.tsv') if r['final'] == 'module' and r['enabled'] == '1']
    seg_ids = {r['segment_id'] for r in segs}
    native_maps = {r['map_id'] for r in segs}
    inst_maps = {r['map_id'] for r in segs if r['runtime_map_override_enabled'] != '1'}
    entries = {int(r['objective_creature_entry']) for r in segs} | {int(r['runtime_objective_creature_entry'] or 0) for r in segs}
    route_guids = {int(r['spawn_guid']) for r in read_tsv(DATA / 'custom_manastorm_segment_spawn.tsv')
                   if r['final'] == 'module' and r['enabled'] == '1' and r['segment_id'] in seg_ids}
    for d in rows_of('spawns.tsv', 'creature', cols):
        if d.get('map') in inst_maps or int(d['guid']) in route_guids:
            entries.add(int(d.get('id1') or d.get('id') or 0))
    entries.discard(0)
    return entries, segs, route_guids, native_maps


# --------------------------------------------------------------------------------------------
# 2. Stock world data CoA changed
# --------------------------------------------------------------------------------------------
def sql_file_index():
    """entry -> the CoA SQL files that name it in a creature_template / smart_scripts / conditions statement, with
    the commit that added each file (the evidence for 'which commit made it')."""
    idx = collections.defaultdict(set)
    commit_of = {}
    for top in ('data/sql/updates', 'data/sql/archive', 'modules'):
        root = REF / top
        if not root.exists():
            continue
        for p in root.rglob('*.sql'):
            try:
                t = p.read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            for m in re.finditer(r'(?:UPDATE|INSERT[^;]*?INTO|REPLACE[^;]*?INTO|DELETE\s+FROM)\s+`?(creature_template|smart_scripts|conditions)`?\b([^;]*);', t, re.S | re.I):
                for n in set(re.findall(r'\b(\d{2,7})\b', m.group(2))):
                    idx[(m.group(1).lower(), int(n))].add(p.relative_to(REF).as_posix())
    return idx, commit_of


def file_commit(rel, cache={}):
    if rel not in cache:
        cache[rel] = git('log', '--diff-filter=A', '--format=%h %ad %s', '--date=short', '-1', '--', rel).strip()[:120]
    return cache[rel]


def check_world_diffs(ours, cols, mutate=False):
    entries, segs, route_guids, _ = enabled_floor_creatures(cols)
    idx, _ = sql_file_index()
    out, summary = [], collections.Counter()
    # creature_template, field by field (the fields both schemas have)
    coa_ct = {int(d['entry']): d for d in rows_of('creatures.tsv', 'creature_template', cols) if int(d['entry']) in entries}
    our_cols = ours.columns(ours.schema, 'creature_template')
    common = [c for c in cols['creature_template'] if c in our_cols]
    ours_ct = {int(r['entry']): r for r in ours.select(ours.schema, 'creature_template', common,
                                                       f'entry IN ({",".join(map(str, sorted(coa_ct))) or "0"})')}
    changed_entries = set()
    for e, d in sorted(coa_ct.items()):
        o = ours_ct.get(e)
        if o is None:
            continue   # CoA's own creature: added, not changed (world_id_ranges.tsv)
        for c in common:
            if c in ('VerifiedBuild',):
                continue
            if not same(o.get(c), d.get(c)):
                files = sorted(idx.get(('creature_template', e), []))
                out.append(['creature_template', e, c, o.get(c), d.get(c), '', '; '.join(file_commit(f) + ' ' + f for f in files[:2])])
                summary[('creature_template', c)] += 1
                changed_entries.add(e)
    # smart_scripts of those creatures: by (entryorguid, source_type, id, link)
    key = ('entryorguid', 'source_type', 'id', 'link')
    sc = [c for c in cols['smart_scripts'] if c in ours.columns(ours.schema, 'smart_scripts')]
    coa_ss = {tuple(d[k] for k in key): d for d in rows_of('scripted.tsv', 'smart_scripts', cols)
              if d.get('source_type') == '0' and int(d['entryorguid']) in entries}
    our_ss = {tuple(r[k] for k in key): r for r in ours.select(ours.schema, 'smart_scripts', sc,
              f'source_type=0 AND entryorguid IN ({",".join(map(str, sorted(entries))) or "0"})')}
    for k in sorted(set(coa_ss) | set(our_ss), key=lambda x: [int(v) for v in x]):
        d, o = coa_ss.get(k), our_ss.get(k)
        files = '; '.join(file_commit(f) + ' ' + f for f in sorted(idx.get(('smart_scripts', int(k[0])), []))[:2])
        if d is None:
            out.append(['smart_scripts', '|'.join(k), '(row)', 'present', 'absent in CoA', '', files])
            summary[('smart_scripts', 'row only in ours')] += 1
        elif o is None:
            out.append(['smart_scripts', '|'.join(k), '(row)', 'absent', 'present', '', files])
            summary[('smart_scripts', 'row only in CoA')] += 1
        else:
            for c in sc:
                if c not in ('comment',) and not same(o.get(c), d.get(c)):
                    out.append(['smart_scripts', '|'.join(k), c, o.get(c), d.get(c), '', files])
                    summary[('smart_scripts', c)] += 1
    # conditions on those creatures' SmartAI (SourceTypeOrReferenceId 22)
    ck = ('SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId', 'ElseGroup', 'ConditionTypeOrReference',
          'ConditionTarget', 'ConditionValue1', 'ConditionValue2', 'ConditionValue3')
    coa_c = {tuple(d[k] for k in ck) for d in rows_of('scripted.tsv', 'conditions', cols)
             if d.get('SourceTypeOrReferenceId') == '22' and int(d['SourceEntry']) in entries}
    our_c = {tuple(r[k] for k in ck) for r in ours.select(ours.schema, 'conditions', list(ck),
             f'SourceTypeOrReferenceId=22 AND SourceEntry IN ({",".join(map(str, sorted(entries))) or "0"})')}
    for k in sorted(coa_c - our_c):
        out.append(['conditions', '|'.join(k), '(row)', 'absent', 'present', '', ''])
        summary[('conditions', 'row only in CoA')] += 1
    for k in sorted(our_c - coa_c):
        out.append(['conditions', '|'.join(k), '(row)', 'present', 'absent in CoA', '', ''])
        summary[('conditions', 'row only in ours')] += 1
    n = write_tsv(OUT / 'world_data_diffs.tsv', ['table', 'key', 'field', 'ours (ale_world)', "CoA's (repack)",
                  "Ascension's (no Ascension source holds these server tables)", 'commit that made it (the CoA SQL file naming the key)'], out)
    write_tsv(OUT / 'world_data_diffs_summary.tsv', ['table', 'field', 'rows'],
              sorted(((t, f, v) for (t, f), v in summary.items()), key=lambda x: (x[0], -x[2])))
    print(f'world_data_diffs: {n} differences; {len(changed_entries)} of {len(ours_ct)} stock templates on enabled floors '
          f'changed; {len(entries)} creatures on enabled floors')
    return True


# --------------------------------------------------------------------------------------------
# 3. Items: the Greedy Demon pool and every reward / loot table
# --------------------------------------------------------------------------------------------
def stock_items():
    p = OUR_CORE / 'data' / 'sql' / 'base' / 'db_world' / 'item_template.sql'
    return {int(m.group(1)) for m in re.finditer(r'^\((\d+),', p.read_text(encoding='utf-8', errors='replace'), re.M)}


GREEDY_RULE_COA = ("class IN (2, 4) AND Quality IN (2, 3, 4) AND InventoryType NOT IN (0, 4, 19) "
                   "AND RequiredLevel BETWEEN 1 AND 60 AND bonding <> 4 AND SellPrice > 0")
# Section 1b, main's adjustment (review 2 finding 8): our level cap is 80 (CoA's 60, worldserver.conf.template:2166), so the
# required level runs 1-80; the band max(1, req) .. clamp(req + 15, 15, 80) is CoA's own and already clamps to 80
GREEDY_RULE = GREEDY_RULE_COA.replace('BETWEEN 1 AND 60', 'BETWEEN 1 AND 80')
OUR_LEVEL_CAP = 80
GREEDY_START_LEVEL = 10   # CoA's start gate: a member below 10 can't start a run (ManastormMgr.cpp:5447)
GREEDY_LOWEST_MAX = 40   # main's guard: a rare or epic whose lowest level is above 40 fails (a pool thinning out)
GREEDY_RULE_SOURCE = 'modules/mod-manastorm-endless/data/sql/db-world/base/24_manastorm_greedy_demon.sql:132-158'


def raid_only_items(ours, pool):
    """S3 review 6, suggestion 8 (main's decision): the pool items whose only sources are raid loot.
    - A raid map is InstanceType 2 in our Map.dbc; a raid zone an AreaTable zone of a raid map.
    - A creature or gameobject is raid when it spawns only on raid maps; one with no spawn (summoned by a script) is raid
      when its entry is an NPC_ / GO_ / BOSS_ ... constant in the scripts of a raid instance (the directory of the map's
      instance_template script);
      a difficulty entry is its normal entry's.
    - A loot entry is raid when every user is raid or unknown (no spawn, no raid script) and one is raid; a reference takes
      the kind of what reaches it; a container's loot takes its container item's kind; a quest's reward is raid when the
      quest's QuestSortID is a raid zone. Vendors and every other source are not raid.
    An item is left out when its sources are raid (with unknown ones beside) and none is another kind. Returns the raid-only
    items, the counts by source kinds, and the number of raid maps."""
    import struct
    b = (OUR_DBC / 'Map.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    raid_maps = {struct.unpack_from('<I', b, 20 + i * rs)[0] for i in range(n) if struct.unpack_from('<I', b, 20 + i * rs + 8)[0] == 2}
    # the transport maps (Map.dbc Directory 'Transport<entry>', InstanceType 0): ICC's gunships are 672 and 673, where the
    # Gunship Armory chests spawn. A spawn on a transport map is a raid's when that raid's scripts name its entry
    # (icecrown_citadel.h: GO_GUNSHIP_ARMORY_*), so the Gunship Battle's loot is ICC's (review 7 finding 6)
    sb_ = b[20 + n * rs:]
    transport_maps = set()
    for i in range(n):
        v0, d0 = struct.unpack_from('<II', b, 20 + i * rs)
        if sb_[d0:sb_.index(b'\0', d0)].startswith(b'Transport'):
            transport_maps.add(v0)
    b = (OUR_DBC / 'AreaTable.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    raid_zones = {struct.unpack_from('<I', b, 20 + i * rs)[0] for i in range(n) if struct.unpack_from('<I', b, 20 + i * rs + 4)[0] in raid_maps}
    q_ = lambda s: ours.query(s, ours.schema)
    # the entries named in each raid instance's scripts
    scripts = OUR_CORE / 'src' / 'server' / 'scripts'
    named = set()
    for m, sc in q_('SELECT map, script FROM instance_template'):
        if int(m) not in raid_maps or not sc:
            continue
        for p in scripts.rglob('instance_*.cpp'):
            if f'"{sc}"' in p.read_text(encoding='utf-8', errors='replace') or sc in p.stem:
                for f_ in list(p.parent.glob('*.cpp')) + list(p.parent.glob('*.h')):
                    named |= {int(x) for x in re.findall(r'\b(?:NPC|GO|GOB|GAMEOBJECT|CREATURE|BOSS|ENTRY|CHEST|CACHE)_\w*\s*=\s*(\d{4,7})\b', f_.read_text(encoding='utf-8', errors='replace'))}
                break

    def kinds_of(rows_):
        maps = collections.defaultdict(set)
        for e, m in rows_:
            maps[int(e)].add(int(m))
        return maps
    c_maps = kinds_of(q_('SELECT id, map FROM creature'))
    g_maps = kinds_of(q_('SELECT id, map FROM gameobject'))
    diff_of, c_loot = {}, collections.defaultdict(set)
    for row in q_('SELECT entry, lootid, difficulty_entry_1, difficulty_entry_2, difficulty_entry_3 FROM creature_template'):
        for d in row[2:]:
            if int(d or 0):
                diff_of[int(d)] = int(row[0])
        if int(row[1] or 0):
            c_loot[int(row[1])].add(int(row[0]))

    def spawned_kind(ms, is_named):
        if ms <= raid_maps:
            return 'raid'
        if ms <= raid_maps | transport_maps and is_named:
            return 'raid'
        return 'other'

    def ckind(e):
        e0 = diff_of.get(e, e)
        ms = c_maps.get(e0) or c_maps.get(e)
        if ms:
            return spawned_kind(ms, e in named or e0 in named)
        return 'raid' if (e in named or e0 in named) else 'unknown'

    def gkind(e):
        ms = g_maps.get(e)
        if ms:
            return spawned_kind(ms, e in named)
        return 'raid' if e in named else 'unknown'
    g_loot = collections.defaultdict(set)
    for e, d1 in q_('SELECT entry, data1 FROM gameobject_template WHERE type IN (3, 25)'):
        if int(d1 or 0):
            g_loot[int(d1)].add(int(e))

    def entry_kind(users, fn_):
        ks = {fn_(u) for u in users}
        if 'other' in ks:
            return 'other'
        return 'raid' if 'raid' in ks else 'unknown'
    c_kind = {lid: entry_kind(us, ckind) for lid, us in c_loot.items()}
    g_kind = {lid: entry_kind(us, gkind) for lid, us in g_loot.items()}
    ref = collections.defaultdict(list)
    for e, i, r in q_('SELECT Entry, Item, Reference FROM reference_loot_template'):
        ref[int(e)].append((int(i), int(r or 0)))
    tables_ = {}
    for table in ('creature_loot_template', 'gameobject_loot_template', 'item_loot_template'):
        tables_[table] = [(int(e), int(i), int(r or 0)) for e, i, r in q_(f'SELECT Entry, Item, Reference FROM {table}')]
    vendor = {int(x[0]) for x in q_('SELECT DISTINCT item FROM npc_vendor WHERE item > 0')}
    cols_ = ', '.join(['QuestSortID'] + [f'RewardItem{k}' for k in range(1, 5)] + [f'RewardChoiceItemID{k}' for k in range(1, 7)])
    quests = q_(f'SELECT {cols_} FROM quest_template')

    def sources(container_kind, ev=None):
        src = collections.defaultdict(set)
        src_nv.clear()

        def note(i, k, where):
            src[i].add(k)
            if not where.endswith('npc_vendor'):
                src_nv[i].add(k)
            if ev is not None and len(ev[i]) < 4 and where not in ev[i]:
                ev[i].append(where)

        def walk(entry, kind, seen, top):
            if entry in seen:
                return
            seen.add(entry)
            for i, r in ref.get(entry, []):
                if r:
                    walk(r, kind, seen, top)
                else:
                    note(i, kind, f'{kind}: {top} via reference {entry}')
        for table, kfn in (('creature_loot_template', lambda e: c_kind.get(e, 'unknown')),
                           ('gameobject_loot_template', lambda e: g_kind.get(e, 'unknown')),
                           ('item_loot_template', container_kind)):
            for e, i, r in tables_[table]:
                k = kfn(e)
                if r:
                    walk(r, k, set(), f'{table} {e}')
                else:
                    note(i, k, f'{k}: {table} {e}')
        for i in vendor:
            note(i, 'other', 'other: npc_vendor')
        for row in quests:
            k = 'raid' if int(row[0] or 0) in raid_zones else 'other'
            for i in row[1:]:
                if int(i or 0):
                    note(int(i), k, f'{k}: quest reward (QuestSortID {row[0]})')
        return src
    src_nv = collections.defaultdict(set)   # the kinds without the vendors' (a vendor's currency is judged apart)
    first = sources(lambda e: 'other')
    raid1 = {i for i, k in first.items() if 'raid' in k and 'other' not in k}
    ev = collections.defaultdict(list)
    src = sources(lambda e: 'raid' if e in raid1 else 'other', ev)
    raid_only = {i for i in pool if 'raid' in src.get(i, set()) and 'other' not in src.get(i, set())}
    return (raid_only, collections.Counter(','.join(sorted(src.get(i, set()))) or 'no source' for i in pool), len(raid_maps),
            src, ev, src_nv)


# Emblem of Triumph and Emblem of Frost: main's decision (S3 review 6, after suggestion 8) names them as raid currencies
RAID_CURRENCY_NAMED = {47241: 'Emblem of Triumph', 49426: 'Emblem of Frost'}


def raid_currency_items(ours, pool, src):
    """The raid currencies and the pool items sold for one. A currency is an item an ItemExtendedCost row requires
    (ItemExtendedCost.dbc RequiredItem[5], fields 4-8) on a vendor row of ours. It is a raid currency when main names it
    (Emblem of Triumph, Emblem of Frost) or when its own sources are raid only (raid_only_items' rule: a raid boss's or
    a raid chest's loot, a raid quest's reward). An item one of our vendors sells for a raid currency is left out, whatever
    else sells it."""
    import struct
    b = (OUR_DBC / 'ItemExtendedCost.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    ec = {}
    for i in range(n):
        v = struct.unpack_from(f'<{f}I', b, 20 + i * rs)
        ec[v[0]] = [x for x in v[4:9] if x]
    sells = collections.defaultdict(set)   # item -> extended costs
    for item, cost in ours.query('SELECT item, ExtendedCost FROM npc_vendor WHERE item > 0 AND ExtendedCost > 0', ours.schema):
        sells[int(item)].add(int(cost))
    currencies = {c for costs in sells.values() for x in costs for c in ec.get(x, [])}
    names = {int(e): nm for e, nm in ours.query(f'SELECT entry, name FROM item_template WHERE entry IN '
                                               f'({",".join(map(str, sorted(currencies))) or "0"})', ours.schema)}
    raid_cur = {}
    for c in sorted(currencies):
        if c in RAID_CURRENCY_NAMED:
            raid_cur[c] = f'{RAID_CURRENCY_NAMED[c]}: named by main\'s decision'
        elif 'raid' in src.get(c, set()) and 'other' not in src.get(c, set()):
            raid_cur[c] = f'{names.get(c, "")}: every source is raid loot'
    emblem = {}
    for item in pool:
        hit = sorted({c for x in sells.get(item, ()) for c in ec.get(x, []) if c in raid_cur})
        if hit:
            emblem[item] = ', '.join(f'{c} {raid_cur[c].split(":")[0]}' for c in hit)
    return emblem, raid_cur, names


def raid_crafted_items(ours, pool, src, raid_cur, src_nv):
    """S3 review 8, suggestion 8 (main's decision): an item crafted only from a reagent only raids give is raid-level. Its
    creating spells are those of Spell.dbc whose Effect (71-73) is 24, 66 or 157 with it as EffectItemType (107-109); their
    reagents are Reagent[8] (52-59). A reagent is raid-level when its sources (raid_only_items' src) hold raid and nothing
    else, or when every vendor of ours sells it for a raid currency and nothing else gives it. An item leaves the pool when
    it has no source but those spells and each spell takes a raid-level reagent. Returns {item: why}, and the raid reagents."""
    import struct
    b = (OUR_DBC / 'Spell.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    crafts = collections.defaultdict(list)   # item -> [(spell, reagents)]
    for i in range(n):
        o = 20 + i * rs
        eff = struct.unpack_from('<3I', b, o + 71 * 4)
        itm = struct.unpack_from('<3I', b, o + 107 * 4)
        reag = [x for x in struct.unpack_from('<8i', b, o + 52 * 4) if x > 0]
        for e, it in zip(eff, itm):
            if e in (24, 66, 157) and it in pool:
                crafts[it].append((struct.unpack_from('<I', b, o)[0], reag))
    reagents = sorted({r for v in crafts.values() for _, rg in v for r in rg})
    sells = collections.defaultdict(set)
    if reagents:
        for item, cost in ours.query(f'SELECT item, ExtendedCost FROM npc_vendor WHERE item IN ({",".join(map(str, reagents))})', ours.schema):
            sells[int(item)].add(int(cost))
    b2 = (OUR_DBC / 'ItemExtendedCost.dbc').read_bytes()
    _, n2, f2, rs2, _ = struct.unpack('<4s4I', b2[:20])
    ec = {struct.unpack_from('<I', b2, 20 + i * rs2)[0]: [x for x in struct.unpack_from('<5I', b2, 20 + i * rs2 + 16) if x]
          for i in range(n2)}
    names = {int(e): nm for e, nm in ours.query(f'SELECT entry, name FROM item_template WHERE entry IN ({",".join(map(str, reagents)) or "0"})', ours.schema)}
    raid_reag = {}
    for r in reagents:
        loot = src_nv.get(r, set())   # loot and quests; the vendors are read below
        vend = sells.get(r, set())
        other_loot = loot - {'raid', 'unknown'}
        vend_raid = bool(vend) and all(any(c in raid_cur for c in ec.get(x, [])) for x in vend)
        if 'other' in other_loot or (vend and not vend_raid):
            continue
        if 'raid' in loot or vend_raid:
            raid_reag[r] = f'{names.get(r, "")}: ' + ('raid loot' if 'raid' in loot else '') + (
                (' and ' if 'raid' in loot else '') + 'sold only for a raid currency' if vend_raid else '')
    out = {}
    for it, spells in crafts.items():
        if src.get(it):
            continue   # another source gives it
        if spells and all(any(r in raid_reag for r in rg) for _, rg in spells):
            out[it] = 'raid-level craft: every creating spell takes a raid-level reagent (' + '; '.join(
                f'spell {sp}: ' + ', '.join(f'{r} {raid_reag[r].split(":")[0]}' for r in rg if r in raid_reag) for sp, rg in spells[:3]) + ')'
    return out, raid_reag


def no_source_items(ours, pool, src):
    """Pool items no source of our realm gives: no loot of any table, no vendor, no quest reward, no achievement reward,
    no spell that creates it (Spell.dbc Effect 24, 157 or 66 with that EffectItemType, fields 71-73 and 107-109)."""
    import struct
    have = {i for i in pool if src.get(i)}
    extra = collections.defaultdict(list)
    for t_ in ('disenchant_loot_template', 'pickpocketing_loot_template', 'skinning_loot_template', 'fishing_loot_template',
               'mail_loot_template', 'spell_loot_template', 'prospecting_loot_template', 'milling_loot_template'):
        got = {int(x[0]) for x in ours.query(f'SELECT DISTINCT Item FROM {t_}', ours.schema)} & pool
        for i in got:
            extra[i].append(t_)
        have |= got
    got = {int(x[0]) for x in ours.query('SELECT DISTINCT ItemID FROM achievement_reward', ours.schema)} & pool
    for i in got:
        extra[i].append('achievement_reward')
    have |= got
    b = (OUR_DBC / 'Spell.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    for i in range(n):
        o = 20 + i * rs
        eff = struct.unpack_from('<3I', b, o + 71 * 4)
        itm = struct.unpack_from('<3I', b, o + 107 * 4)
        for e, it in zip(eff, itm):
            if e in (24, 66, 157) and it in pool:
                have.add(it)
                if len(extra[it]) < 4:
                    extra[it].append(f'created by spell {struct.unpack_from("<I", b, o)[0]}')
    return pool - have, extra

def greedy_rule(ours, cols, mutate=False):
    """CoA's pool rule, applied to our own 3.3.5 items: the pool we ship. Checked: every row a stock 3.3.5 item that
    exists in ours and passes the rule (the budget is 3.3.5's own: these are 3.3.5's items unchanged)."""
    stock = stock_items()
    q = (f"SELECT entry, Quality, GREATEST(1, RequiredLevel), LEAST(80, GREATEST(15, RequiredLevel + 15)), ItemLevel, class, "
         f"InventoryType FROM item_template WHERE {GREEDY_RULE} AND entry <= {STOCK_ITEM_MAX}")
    rows = [r for r in ours.query(q, ours.schema) if int(r[0]) in stock]
    # main's decision (S3 review 6): no raid-only loot in the pool, so a solo or duo floor never hands out raid gear
    pool_ids = {int(r[0]) for r in rows}
    raid_only, src_kinds, n_raid_maps, src, ev, src_nv = raid_only_items(ours, pool_ids)
    # main's decision (after review 6): also no item sold for a raid currency, and no item no source of our realm gives
    emblem, raid_cur, cur_names = raid_currency_items(ours, pool_ids, src)
    nosrc, extra_ev = no_source_items(ours, pool_ids, src)
    crafted, raid_reag = raid_crafted_items(ours, pool_ids, src, raid_cur, src_nv)
    why = {}
    for i in pool_ids:
        if i in crafted:
            why[i] = crafted[i]
        elif i in raid_only:
            why[i] = (f'raid loot: every source is raid loot (a creature or gameobject of the {n_raid_maps} raid maps, or a '
                      'reference reached only from them)')
        elif i in emblem:
            why[i] = f'raid currency: sold for {emblem[i]}'
        elif i in nosrc:
            why[i] = 'no source: no loot, vendor, quest or achievement reward, or creating spell on our realm'
    out_rows = [r for r in rows if int(r[0]) in why]
    rows = [r for r in rows if int(r[0]) not in why]
    write_tsv(OUT / 'greedy_pool_raid_only.tsv', ['item_entry', 'quality_tier', 'item_level', 'why left out'],
              [[r[0], r[1], r[4], why[int(r[0])]] for r in sorted(out_rows, key=lambda r: int(r[0]))])
    write_tsv(OUT / 'greedy_raid_reagents.tsv', ['reagent', 'why raid-level'], [[r, w] for r, w in sorted(raid_reag.items())])
    write_tsv(OUT / 'greedy_raid_currencies.tsv', ['item', 'name', 'why a raid currency'],
              [[c, cur_names.get(c, ''), w] for c, w in sorted(raid_cur.items())])
    # (c): the items at raid item level (264 and up) the rule keeps, each with its sources, for review 7
    write_tsv(OUT / 'greedy_pool_high_kept.tsv', ['item_entry', 'quality_tier', 'item_level', 'source kinds', 'sources (first four)'],
              [[r[0], r[1], r[4], ','.join(sorted(src.get(int(r[0]), set())) or ['other: no loot, a craft or other table']),
                '; '.join(ev.get(int(r[0]), []) + extra_ev.get(int(r[0]), []))]
               for r in sorted(rows, key=lambda r: int(r[0])) if int(r[4]) >= 264])
    cnt = collections.Counter(w.split(':')[0] for w in why.values())
    print(f'greedy pool: left out {len(out_rows)}: raid loot {cnt.get("raid loot", 0)}, raid currency {cnt.get("raid currency", 0)} '
          f'({", ".join(f"{c} {cur_names.get(c, "")}" for c in sorted(raid_cur))}), no source {cnt.get("no source", 0)}; sources of the '
          f'pool items: ' + ', '.join(f'{k or "none"} {n}' for k, n in sorted(src_kinds.items())))
    if mutate == 'greedy_raid':
        rows.append(next(r for r in out_rows if why[int(r[0])].startswith('raid loot')))
        print(f'mutation: raid-only item {rows[-1][0]} put back in the pool')
    if mutate == 'greedy_craft':
        rows.append(next(r for r in out_rows if why[int(r[0])].startswith('raid-level craft')))
        print(f'mutation: raid-level craft {rows[-1][0]} put back in the pool')
    if mutate == 'greedy_emblem':
        rows.append(next(r for r in out_rows if why[int(r[0])].startswith('raid currency')))
        print(f'mutation: item {rows[-1][0]}, sold for a raid currency, put back in the pool')
    leaked = [r[0] for r in rows if int(r[0]) in why]
    if mutate == 'greedy':
        rows.append(['999999', '4', '60', '75', '200', '4', '5'])
        print('mutation: the pool names item 999999')
    if mutate == 'greedy_levels':
        rows = [r for r in rows if int(r[3]) < OUR_LEVEL_CAP]
        print(f'mutation: every item whose band reaches level {OUR_LEVEL_CAP} dropped from the pool')
    ours_rule = {r[0] for r in ours.query(f"SELECT entry FROM item_template WHERE {GREEDY_RULE}", ours.schema)}
    bad = [r[0] for r in rows if int(r[0]) not in stock or r[0] not in ours_rule]
    tiers = collections.Counter(r[1] for r in rows)
    write_tsv(OUT / 'greedy_pool_rule.tsv', ['item_entry', 'quality_tier', 'min_player_level', 'max_player_level', 'item_level',
                                              'class', 'inventory_type'], rows)
    # every level 1-80: the pool SelectLootItem draws from (ManastormGreedyDemon.cpp:843-913: the quality's pool, items whose
    # band holds the level). CoA falls back to the whole quality pool at any level when the band is empty (:887-899); ours
    # never does (design section 6), so each quality must hold items at every level a run starts at (10-80: CoA's start
    # gate, ManastormMgr.cpp:5447)
    coa_rows = ours.query(q.replace(GREEDY_RULE, GREEDY_RULE_COA), ours.schema)
    lv_rows, empty = [], []
    for lvl in range(1, OUR_LEVEL_CAP + 1):
        per = collections.Counter(r[1] for r in rows if int(r[2]) <= lvl <= int(r[3]))
        coa_n = sum(1 for r in coa_rows if int(r[0]) in stock and int(r[2]) <= lvl <= int(r[3]))
        tot = sum(per.values())
        if not tot:
            empty.append(lvl)
        gaps = [t for t in ('2', '3', '4') if not per.get(t)]
        lv_rows.append([lvl, tot, per.get('2', 0), per.get('3', 0), per.get('4', 0), coa_n,
                        ('quality ' + ','.join(gaps) + ' empty in the window' + (': below its lowest level, a roll of it pays its gold '
                                                                                'and the best lower quality\'s item in the window (design '
                                                                                'section 6), never an item outside it'
                                                                                if lvl >= GREEDY_START_LEVEL else ', below the start gate')) if gaps else ''])
    write_tsv(OUT / 'greedy_pool_levels.tsv', ['player_level', 'items (ours: required level 1-80)', 'quality 2', 'quality 3', 'quality 4',
                                                "items under CoA's rule (required level 1-60)", 'note'], lv_rows)
    print(f'greedy pool by level: {OUR_LEVEL_CAP - len(empty)} of {OUR_LEVEL_CAP} levels non-empty; smallest '
          f'{min(r[1] for r in lv_rows)} (level {min(lv_rows, key=lambda r: r[1])[0]}); under the 1-60 rule CoA ships, levels '
          f'{",".join(str(r[0]) for r in lv_rows if not r[5]) or "none"} empty')
    if empty:
        print(f'FAIL greedy: levels {",".join(map(str, empty))} have an empty pool')
    # each quality 2, 3 and 4 at every level 10-80, by each item's window max(1, req) .. clamp(req + 15, 15, 80)
    win = {(lvl, qq): r[2 + k] for r in lv_rows for k, qq in enumerate(('2', '3', '4')) for lvl in (r[0],)}
    if mutate == 'greedy_window':
        win[(40, '3')] = 0
        print('mutation: quality 3 emptied at level 40')
    # main's decision (after review 6): uncommon from the start gate; rare and epic each from its own lowest level, the first
    # level of 10-80 whose window holds one, no later than GREEDY_LOWEST_MAX. From its lowest level to 80 a quality may never
    # be empty. Below it a rolled quality pays its gold and the best lower quality's item in the window (design section 6).
    lowest = {'2': GREEDY_START_LEVEL}
    for qq in ('3', '4'):
        lowest[qq] = next((lvl for lvl in range(GREEDY_START_LEVEL, OUR_LEVEL_CAP + 1) if win[(lvl, qq)]), None)
    fails_w = []
    for qq in ('2', '3', '4'):
        if lowest[qq] is None:
            fails_w.append(f'quality {qq} is empty at every level {GREEDY_START_LEVEL}-{OUR_LEVEL_CAP}')
            continue
        if qq != '2' and lowest[qq] > GREEDY_LOWEST_MAX:
            fails_w.append(f'quality {qq} starts at level {lowest[qq]}, above {GREEDY_LOWEST_MAX}: the pool thins out')
        gap = [lvl for lvl in range(lowest[qq], OUR_LEVEL_CAP + 1) if not win[(lvl, qq)]]
        if gap:
            fails_w.append(f'quality {qq} is empty at levels {",".join(map(str, gap))}, between its lowest level {lowest[qq]} and '
                           f'{OUR_LEVEL_CAP}')
    # below a quality's lowest level: what the rule found there before the exclusions, and why each is out
    gap_rows = []
    for qq in ('3', '4'):
        if not lowest[qq] or lowest[qq] == GREEDY_START_LEVEL:
            continue
        lo, hi = GREEDY_START_LEVEL, lowest[qq] - 1
        cand = ours.query(f"SELECT entry, name, RequiredLevel FROM item_template WHERE {GREEDY_RULE} AND Quality = {qq} AND "
                          f"RequiredLevel <= {hi} AND RequiredLevel + 15 >= {lo} AND entry <= {STOCK_ITEM_MAX}", ours.schema)
        cand = [c for c in cand if int(c[0]) in stock]
        req0 = ours.query(f"SELECT COUNT(*) FROM item_template WHERE Quality = {qq} AND class IN (2, 4) AND RequiredLevel = 0 AND "
                          f"InventoryType NOT IN (0, 4, 19) AND bonding <> 4 AND SellPrice > 0 AND entry <= {STOCK_ITEM_MAX}", ours.schema)[0][0]
        gap_rows.append([qq, f'{lo}-{hi}', lowest[qq], len(cand),
                         '; '.join(f'{c[0]} {c[1]} (req {c[2]}): {why.get(int(c[0]), "kept").split(":")[0]}' for c in cand[:8]),
                         req0, 'below its lowest level: the rule (CoA\'s, 24_manastorm_greedy_demon.sql:132-158) takes RequiredLevel 1 and '
                         'up, and our low items of this quality carry RequiredLevel 0, which main\'s decision does not count as 1. A roll of '
                         'this quality here pays its gold and the best lower quality\'s item in the window (design section 6)'])
    write_tsv(OUT / 'greedy_window_gaps.tsv', ['quality', 'below its lowest level (levels)', 'its lowest level',
                                               'items the rule finds there before the exclusions', 'those items and why each is out',
                                               'items of that quality with RequiredLevel 0 that pass every other condition of the rule '
                                               '(any item level)', 'why'], gap_rows)
    for f_ in fails_w:
        print(f'FAIL greedy: {f_}')
    window_min = {qq: (min(win[(lvl, qq)] for lvl in range(lowest[qq], OUR_LEVEL_CAP + 1)) if lowest[qq] else 0) for qq in ('2', '3', '4')}
    write_tsv(OUT / 'greedy_window_min.tsv', ['quality', 'its lowest level', f'fewest items at any level from its lowest to {OUR_LEVEL_CAP}'],
              [[qq, lowest[qq] or '', n] for qq, n in window_min.items()])
    print(f'greedy window: from its lowest level to {OUR_LEVEL_CAP}, fewest items: quality 2 {window_min["2"]} (from {lowest["2"]}), '
          f'quality 3 {window_min["3"]} (from {lowest["3"]}), quality 4 {window_min["4"]} (from {lowest["4"]})')
    coa_pool = read_tsv(DATA / 'custom_manastorm_greedy_demon_loot_pool.tsv')
    coa_ids = {int(r['item_entry']) for r in coa_pool if 'db' in (r['sources'] or '').split(';')}
    print(f'greedy pool: CoA\'s {len(coa_ids)} items ({sum(1 for i in coa_ids if i <= STOCK_ITEM_MAX)} at or below '
          f'{STOCK_ITEM_MAX}, {sum(1 for i in coa_ids if i in stock)} stock 3.3.5); the same rule ({GREEDY_RULE_SOURCE}) over our '
          f'3.3.5 items: {len(rows)} (quality 2/3/4: {tiers.get("2", 0)}/{tiers.get("3", 0)}/{tiers.get("4", 0)}); '
          f'rows outside our 3.3.5 items: {len(bad)}')
    for i in leaked:
        print(f'FAIL greedy: item {i} in the pool ({why[int(i)].split(":")[0]})')
    return not bad and not empty and not leaked and not fails_w


# main's bc0b791a (agent 2's round 13): AzerothCore keeps BAG_FAMILY_MASK_CURRENCY_TOKENS only for an item its
# CurrencyTypes.dbc lists (ObjectMgr.cpp:3821-3828); CurrencyTypesfmt "xnxi" indexes the store by the item id. So every
# shipped item with 0x2000 needs a realm CurrencyTypes row, appended on the same row and bit as our client's.
BAG_FAMILY_CURRENCY_TOKENS = 0x2000
BONZO_BOLTS_KNOWN_BIT = 30   # agent 2's free known-currency bit (ms-client14, assets_currency_bits.tsv); set by main at the merge
REALM_CURRENCY_APPEND = [
    # (id, item, category, bit, why)
    (602, 1297308, 5, BONZO_BOLTS_KNOWN_BIT, "Bonzo Bolts: CoA's row 602, on the client's bit (the lowest free above 29 that is "
     "not 61); design section 2, main's bc0b791a"),
    (603, 1297307, 5, 61, "Bedlam Bullion: CoA's row 603 on bit 61, as our client's appendix has it (agent 1's choice, round 12, "
     "for main: the shipped row keeps CoA's 0x2000; the alternative clears 0x2000 in it, since Bullion is an account balance "
     "no player holds)"),
]


def currency_tokens(mutate=None):
    """Every shipped item whose bag family has the currency-token bit has a CurrencyTypes row on the realm after S5."""
    import struct
    b = (OUR_DBC / 'CurrencyTypes.dbc').read_bytes()
    _, n, nf, rs, _ = struct.unpack('<4s4I', b[:20])
    stock = [struct.unpack_from(f'<{nf}I', b, 20 + i * rs) for i in range(n)]
    append = [r for r in REALM_CURRENCY_APPEND if not (mutate == 'currency_token' and r[0] == 602)]
    if mutate == 'currency_token':
        print('mutation: the realm CurrencyTypes row 602 (Bonzo Bolts) is not appended')
    fails = []
    rows = [[r[0], r[1], r[2], r[3], 'ours: server/dbc/CurrencyTypes.dbc', ''] for r in stock]
    stock_ids, stock_items = {r[0] for r in stock}, {r[1] for r in stock}
    bits = collections.Counter(r[3] for r in stock)
    for cid, item, cat, bit, why in append:
        rows.append([cid, item, cat, bit, 'appended by S5 (step 2, before item_template)', why])
        if cid in stock_ids or item in stock_items:
            fails.append(f'CurrencyTypes {cid} (item {item}): our DBC already has that id or item')
        bits[bit] += 1
    # The realm's appended rows must equal the client's (main, the round 14 merge): the same id, item and bit, or the realm
    # keeps the token family on a currency the client lists on another bit.
    client = {int(r['currency']): (int(r['item']), int(r['our_bit'])) for r in read_tsv(DATA / 'assets_currency_bits.tsv')}
    if mutate == 'currency_bit_sides':
        print('mutation: the client reads Bonzo Bolts (602) on bit 31')
        client[602] = (client[602][0], 31)
    for cid, item, cat, bit, why in append:
        if client.get(cid) != (item, bit):
            fails.append(f'CurrencyTypes {cid}: realm (item {item}, bit {bit}) differs from the client {client.get(cid)}')
    for cid in set(client) - {r[0] for r in append}:
        fails.append(f'CurrencyTypes {cid}: appended on the client, not on the realm')
    for bit, k in bits.items():
        if k > 1:
            fails.append(f'CurrencyTypes known-currency bit {bit} is taken by {k} realm rows')
    realm = {r[1]: r for r in rows}
    shipped = {int(r['item']): r["CoA's name"] for r in read_tsv(prior('pool_items.tsv')) if r['status'].startswith("CoA's own item")}
    fam = {int(r['item']): r for r in read_tsv(DATA / 'coa_item_bag_families.tsv')}
    out = []
    for item, r in sorted(fam.items()):
        bf = int(r['BagFamily'], 0)
        if item not in shipped:
            fails.append(f'item {item} has a recorded bag family but is not a shipped item (pool_items.tsv)')
        if not bf & BAG_FAMILY_CURRENCY_TOKENS:
            continue
        ct = realm.get(item)
        st = (f'kept: realm CurrencyTypes {ct[0]} ({ct[4].split(":")[0]}), bit {ct[3]}' if ct else
              'FAIL: no realm CurrencyTypes row: the realm clears 0x2000 at load (ObjectMgr.cpp:3821-3828)')
        if not ct:
            fails.append(f'item {item} ({shipped.get(item)}) ships with BagFamily {r["BagFamily"]} and no realm CurrencyTypes row')
        out.append([item, shipped.get(item), r['BagFamily'], ct[0] if ct else None, st, r['source']])
    unread = sorted(set(shipped) - set(fam))
    write_tsv(OUT / 'currency_token_items.tsv', ['item', 'name', "CoA's BagFamily", 'realm CurrencyTypes', 'status', 'source'], out)
    write_tsv(OUT / 'realm_currency_types.tsv', ['id', 'item', 'category', 'bit', 'side', 'why'], rows)
    for f in fails:
        print('FAIL', f)
    print(f'currency tokens: {len(out)} shipped items with the token bag family, {sum(1 for o in out if o[3] is not None)} '
          f'with a realm CurrencyTypes row ({len(stock)} ours + {len(append)} appended); {len(unread)} shipped items have no recorded bag family '
          '(agent 2 reads them from Ascension\'s item caches)')
    return not fails


BEDLAM_BULLION = 1297307


def bullion_costs(ours, cols, mutate=None):
    """Design revision 13 (section 3, the purchase): a Bedlam Bullion cost is Bullion only. The engine takes the purchase
    from the account's balance, so an ItemExtendedCost naming Bullion that also asks for gold (the item's BuyPrice),
    honor, arena points or another item would leave that part unpaid: refused. ItemExtendedCost.dbc (16 words): 1 honor,
    2 arena points, 3 arena slot, 4-8 items, 9-13 their counts, 14 personal rating, 15 purchase group."""
    import struct
    b = (COA_DBC / 'ItemExtendedCost.dbc').read_bytes()
    _, n, nf, rs, _ = struct.unpack('<4s4I', b[:20])
    iec = {r[0]: list(r) for r in (struct.unpack_from(f'<{nf}I', b, 20 + i * rs) for i in range(n))}
    bull = {i: r for i, r in iec.items() if BEDLAM_BULLION in r[4:9]}
    if mutate == 'bullion_cost':
        first = min(bull)
        bull[first][1] = 100
        print(f'mutation: ItemExtendedCost {first} asks 100 honor beside its Bullion')
    rows_v = [d for d in rows_of('quests_loot_vendors.tsv', 'npc_vendor', cols)
              if d.get('ExtendedCost') not in (None, '0') and int(d['ExtendedCost']) in bull]
    items = sorted({int(d['item']) for d in rows_v})
    price = {}
    if items:
        for r in ours.select(ours.schema, 'item_template', ['entry', 'BuyPrice'], f'entry IN ({",".join(map(str, items))})'):
            price[int(r['entry'])] = int(r['BuyPrice'] or 0)
    coa_price = {int(r['entry']): int(r['BuyPrice']) for r in read_tsv(DATA / 'coa_items.tsv') if r.get('BuyPrice') not in (None, '')}
    fails, out, unread = [], [], set()
    for i in sorted(bull):
        r = bull[i]
        others = [f'{r[4 + k]} x{r[9 + k]}' for k in range(5) if r[4 + k] and r[4 + k] != BEDLAM_BULLION]
        count = sum(r[9 + k] for k in range(5) if r[4 + k] == BEDLAM_BULLION)
        what = [f'{r[1]} honor'] * bool(r[1]) + [f'{r[2]} arena points'] * bool(r[2]) + [f'item {o}' for o in others]
        users = [d for d in rows_v if int(d['ExtendedCost']) == i]
        gold = []
        for d in users:
            it = int(d['item'])
            g = coa_price.get(it, price.get(it))
            if g is None:
                unread.add(it)
            elif g:
                gold.append(f'item {it} {g} copper')
        what += [f'gold ({", ".join(gold)})'] if gold else []
        if what:
            fails.append(f'ItemExtendedCost {i} names {count} Bedlam Bullion and also {", ".join(what)}: a Bullion cost is Bullion only')
        out.append([i, count, r[1], r[2], ';'.join(others), r[14], len(users), ','.join(sorted({d['item'] for d in users}, key=int)),
                    ', '.join(what) or 'Bullion only'])
    write_tsv(OUT / 'bullion_costs.tsv', ['ItemExtendedCost', 'Bullion', 'honor', 'arena points', 'other items', 'personal rating',
                                          'vendor rows', 'items sold', 'besides Bullion'], out)
    for f in fails:
        print('FAIL', f)
    print(f'bullion costs: {len(bull)} ItemExtendedCost rows name Bedlam Bullion, {len(rows_v)} vendor rows use them; '
          f'{len(fails)} ask anything else. Gold not read for {len(unread)} items sold for Bullion: CoA\'s own items, '
          'whose item_template rows are in the repack\'s database only (coa_items.tsv has no BuyPrice)')
    return not fails


def check_items(ours, cols, mutate=False):
    """Every item a Manastorm reward, cache, material, vendor or loot table names, against our item_template."""
    stock = stock_items()
    refs = collections.defaultdict(set)
    for tbl, col in (('custom_manastorm_cache_bracket.tsv', 'cache_item_entry'), ('custom_manastorm_cache_unlock_requirement.tsv', 'item_entry'),
                     ('custom_manastorm_material_cache_pool.tsv', 'item_entry'), ('custom_manastorm_potential_reward.tsv', 'item_entry'),
                     ('custom_manastorm_reward_rule.tsv', 'item_entry'), ('custom_manastorm_treasure_keeper_rule.tsv', 'ability_case_item'),
                     ('custom_manastorm_treasure_keeper_rule.tsv', 'talent_case_item')):
        for r in read_tsv(DATA / tbl):
            if 'db' in (r['sources'] or '').split(';') and r.get(col) not in (None, '0'):
                refs[int(r[col])].add(tbl[7:-4])
    vendor_refs = set()
    for d in rows_of('quests_loot_vendors.tsv', 'npc_vendor', cols):
        if int(d['item']) < 0:   # AzerothCore: a negative item is another vendor's list (npc_vendor.entry), not an item
            vendor_refs.add(-int(d['item']))
            continue
        refs[int(d['item'])].add('npc_vendor')
    vendors = {int(d['entry']) for d in rows_of('quests_loot_vendors.tsv', 'npc_vendor', cols)}
    for v in sorted(vendor_refs):
        print(f'vendor list reference {v}: ' + ('a vendor list in the extract' if v in vendors else 'not in the extract (CoA vendor list read below)'))
    for t in ('item_loot_template', 'reference_loot_template'):
        for d in rows_of('quests_loot_vendors.tsv', t, cols):
            if d.get('Item') not in (None, '0') and d.get('Reference') in (None, '0'):
                refs[int(d['Item'])].add(t)
    if mutate:
        refs[999999].add('material_cache_pool')
        print('mutation: a material_cache_pool row names item 999999')
    ids = sorted(refs)
    fields = ['entry', 'name', 'class', 'subclass', 'Quality', 'ItemLevel', 'RequiredLevel', 'displayid', 'spellid_1']
    our, coa = {}, {}
    cdb = coa_db() if LIVE_COA else None
    for i in range(0, len(ids), 3000):
        part = ','.join(map(str, ids[i:i + 3000]))
        for r in ours.select(ours.schema, 'item_template', fields, f'entry IN ({part})'):
            our[int(r['entry'])] = r
        if cdb:
            for r in cdb.select('acore_world', 'item_template', fields, f'entry IN ({part})'):
                coa[int(r['entry'])] = r
    if cdb:
        # the repack's own rows for every item a Manastorm table names: the committed input of a run without the copy
        write_tsv(OUT / 'coa_items.tsv', fields, ([coa[i].get(f) for f in fields] for i in sorted(coa) if i != 999999))
    else:
        coa = {int(r['entry']): r for r in read_tsv(DATA / 'coa_items.tsv')}
        if mutate:
            pass   # the mutated item 999999 is looked up like any other
    overlap = {int(r['item']): r for r in read_tsv(DATA / 'item_id_overlap.tsv')} if (DATA / 'item_id_overlap.tsv').exists() else {}
    rows, fails, counts, collisions = [], [], collections.Counter(), []
    for i in ids:
        o, c = our.get(i), coa.get(i)
        users = ','.join(sorted(refs[i]))
        pool = 'material_cache_pool' in refs[i]
        if i in stock and o:
            st = 'ours: stock 3.3.5 item'
        elif o and c and all(o[k] == c[k] for k in ('name', 'class', 'subclass', 'Quality')):
            st = 'ours: the same item (name, class, subclass, quality equal)'
        elif o:
            st = 'COLLISION'
            collisions.append((i, users, o, c))
        elif c and refs[i] <= {'item_loot_template', 'reference_loot_template'}:
            st = ("replaced: a cache's loot content, absent in ours; the cache pools are rebuilt from our 3.3.5 loot "
                  "(section 1b), so the item is not ported")
        elif c:
            st = "CoA's own item, absent in ours: added under a free id (world_id_ranges.tsv)"
        else:
            st = 'MISSING in both'
        if st == 'COLLISION' and i not in overlap:
            fails.append(f'{i}: collision without a disposition in item_id_overlap.tsv')
        if st.startswith('MISSING'):
            fails.append(f'{i}: in neither realm')
        if pool and not (i in stock and o):
            fails.append(f'{i}: a pool item must be one of our 3.3.5 items ({st})')
        counts[st.split(':')[0]] += 1
        rows.append([i, users, st, (o or {}).get('name'), (c or {}).get('name'), (c or {}).get('Quality'), (c or {}).get('ItemLevel')])
    write_tsv(OUT / 'pool_items.tsv', ['item', 'named by', 'status', 'our name', "CoA's name", "CoA's quality", "CoA's item level"], rows)
    # item 10: what each colliding item is on each side, and its disposition
    ov = []
    for i, users, o, c in collisions:
        same_toy = c and o['class'] == c['class'] and o['subclass'] == c['subclass'] and o['spellid_1'] == c['spellid_1']
        ov.append([i, users, f'{o["name"]} (class {o["class"]}/{o["subclass"]}, quality {o["Quality"]}, display {o["displayid"]}, spell {o["spellid_1"]})',
                   f'{(c or {}).get("name")} (class {(c or {}).get("class")}/{(c or {}).get("subclass")}, quality {(c or {}).get("Quality")}, '
                   f'display {(c or {}).get("displayid")}, spell {(c or {}).get("spellid_1")})',
                   'kept: CoA\'s row points at ours (the same item)' if same_toy else
                   'adjusted: CoA\'s item gets a new id in our dense item range (world_id_ranges.tsv); every CoA row naming it is rewritten'])
    if not mutate:
        write_tsv(OUT / 'item_id_overlap.tsv', ['item', 'named by', 'ours (ale_world)', "CoA's (repack)", 'disposition'], ov)
        overlap = {r[0] for r in ov}
        fails = [f for f in fails if not (f.endswith('item_id_overlap.tsv') and int(f.split(':')[0]) in overlap)]
    print('items named by Manastorm reward, cache, material, vendor and loot tables:', dict(counts))
    for f in fails[:10]:
        print('FAIL item', f)
    return not fails


# --------------------------------------------------------------------------------------------
# 5. Segment spawn GUIDs against ours
# --------------------------------------------------------------------------------------------
FLOOR_REMAP = {'remap': {}, 'native_of': {}}   # filled by the floors check: (kind, CoA guid) -> our copy's guid on the native map


def check_spawns(ours, cols, mutate=False):
    roles = [r for r in read_tsv(DATA / 'custom_manastorm_segment_spawn.tsv') if r['final'] == 'module']
    guids = sorted({int(r['spawn_guid']) for r in roles})
    gset = set(guids)
    coa = {int(d['guid']): dict(d, id1=d.get('id1') or d.get('id')) for d in rows_of('spawns.tsv', 'creature', cols) if int(d['guid']) in gset}
    # CoA's private creatures (manastorm_private_creature): spawns CoA restores only inside its private stages
    private = {int(r['guid']): dict(r, id1=r.get('id')) for r in read_tsv(DATA / 'custom_manastorm_private_creature.tsv')
               if r['final'] == 'module' and int(r['guid']) in gset}
    for g, r in private.items():
        coa.setdefault(g, dict(r, _private=True))
    our = {}
    idcol = 'id1' if 'id1' in ours.columns(ours.schema, 'creature') else 'id'   # our realm's schema names it id
    for i in range(0, len(guids), 3000):
        part = guids[i:i + 3000]
        for r in ours.select(ours.schema, 'creature', ['guid', idcol, 'map', 'position_x', 'position_y', 'position_z'],
                             f'guid IN ({",".join(map(str, part))})'):
            r['id1'] = r.pop(idcol)
            our[int(r['guid'])] = r
    if mutate:
        g = next(iter(sorted(coa)))
        coa[g] = dict(coa[g], id1=str(int(coa[g].get('id1') or 0) + 1))
        print(f'mutation: CoA spawn {g} given entry {coa[g]["id1"]}')
    seg_enabled = {r['segment_id']: r['enabled'] for r in read_tsv(DATA / 'custom_manastorm_segment.tsv') if r['final'] == 'module'}
    # an enabled native-map floor runs on its native map: its role GUIDs are read against their copies there, not our continent
    native_floor = {str(f['segment']): f['map'] for f in mf.enabled_native_floors(sys.modules[__name__])}
    # a role GUID is a creature's where a creature has it (creature and gameobject GUIDs are separate spaces: 17081 is both)
    copy_of = {}
    for kind in ('gameobject', 'creature'):
        for (k, g), n in FLOOR_REMAP['remap'].items():
            if k == kind:
                copy_of[g] = (n, FLOOR_REMAP['native_of'].get((k, g)))
    rows, mism = [], []
    by_seg = collections.defaultdict(list)
    for r in roles:
        by_seg[int(r['spawn_guid'])].append(r['segment_id'])
    for g in guids:
        c, o = coa.get(g), our.get(g)
        segs = ','.join(sorted(set(by_seg[g]), key=int))
        enabled = any(seg_enabled.get(s) == '1' for s in by_seg[g])
        floor_maps = {native_floor[s] for s in by_seg[g] if s in native_floor}
        if floor_maps:
            n, m = copy_of.get(g, (None, None))
            st = (f'same: on native map {m} as our copy {n} (CoA\'s continental spawn, copied; floor_spawn_remap.tsv)'
                  if n and m in floor_maps else f'MISMATCH: an enabled floor on map {",".join(map(str, sorted(floor_maps)))} has no copy of it')
        elif c is None:
            st = 'CoA has no creature row for this role GUID'
        elif o is None:
            st = ('a Manastorm private creature, absent in ours (CoA restores an upstream-removed spawn)' if c.get('_private')
                  else 'absent in ours')
        else:
            dist = sum((float(o[k]) - float(c[k])) ** 2 for k in ('position_x', 'position_y', 'position_z')) ** 0.5
            if c.get('_private'):
                st = (f'MISMATCH: a Manastorm private creature (CoA entry {c.get("id1")}) on a GUID our realm uses for entry {o["id1"]}'
                      if o['id1'] != c.get('id1') or dist > 1.0 else 'same')
            elif o['id1'] != (c.get('id1') or c.get('id')) or o['map'] != c['map'] or dist > 1.0:
                st = f'MISMATCH: ours entry {o["id1"]} map {o["map"]}, CoA entry {c.get("id1")} map {c["map"]}, {dist:.1f} yd apart'
            else:
                st = 'same'
        if not st.startswith('same'):
            mism.append(g)
        rows.append([g, segs, 'yes' if enabled else 'no', st, (c or {}).get('id1'), (o or {}).get('id1'),
                     'adjusted: the role row names our copy on the native map' if st.startswith('same: on native') else
                     'kept: the role row names our spawn (same entry, map and position)' if st == 'same' else
                     ('adjusted: a run-only spawn row (design section 5, atherion_run_spawn): CoA\'s spawn at CoA\'s position as '
                      'a creature row of its own under a new GUID, flagged run-only and replacing our GUID; patch 24\'s grid loader '
                      'loads it only in a run instance and holds our spawn back only there; outside a run ours stays'
                      if st.startswith('MISMATCH') and o and c and o['id1'] == c.get('id1') else
                      'adjusted: a run-only spawn row (design section 5, atherion_run_spawn): CoA\'s creature at that spot as a '
                      'creature row of its own under a new GUID, flagged run-only and replacing our GUID; patch 24\'s grid loader '
                      'loads it only in a run instance and holds our spawn back only there; outside a run ours stays'
                      if st.startswith('MISMATCH') else
                      'adjusted: CoA\'s spawn added, run-only, under a new GUID of our dense range (world_id_ranges.tsv)'
                      if 'absent in ours' in st else
                      'replaced: the role row is dropped (CoA itself has no spawn for it)')])
    write_tsv(OUT / 'spawn_guid_check.tsv', ['guid', 'segments', 'on an enabled segment', 'status', "CoA's entry", 'our entry', 'disposition'], rows)
    c = collections.Counter(r[3].split(':')[0] + (' (native floor copy)' if r[3].startswith('same: on native') else '') for r in rows)
    print(f'segment spawn GUIDs: {len(guids)}; {dict(c)}')
    listed = {int(r['guid']) for r in read_tsv(prior('spawn_guid_check_accepted.tsv'))} if prior('spawn_guid_check_accepted.tsv').exists() else set()
    unlisted = [g for g in mism if g not in listed]
    print(f'mismatches without a recorded disposition: {len(unlisted)}')
    return not unlisted


# --------------------------------------------------------------------------------------------
# 11. Every world ID kind CoA adds: its range, collisions with our realm, our top, a proposed range
# --------------------------------------------------------------------------------------------
ID_KINDS = [
    # (label, table, key columns, the extract's kind file, filter on the row, our key columns)
    ('creature spawn GUIDs', 'creature', ['guid'], 'spawns.tsv'),
    ('gameobject spawn GUIDs', 'gameobject', ['guid'], 'gameobjects.tsv'),
    ('gossip menus', 'gossip_menu', ['MenuID', 'TextID'], 'gossip.tsv'),
    ('gossip options', 'gossip_menu_option', ['MenuID', 'OptionID'], 'gossip.tsv'),
    ('npc_text', 'npc_text', ['ID'], 'gossip.tsv'),
    ('broadcast_text', 'broadcast_text', ['ID'], 'gossip.tsv'),
    ('creature_text', 'creature_text', ['CreatureID', 'GroupID', 'ID'], 'scripted.tsv'),
    ('waypoints', 'waypoint_data', ['id', 'point'], 'movement.tsv'),
    ('SmartAI entryorguid', 'smart_scripts', ['entryorguid', 'source_type', 'id', 'link'], 'scripted.tsv'),
    ('item loot', 'item_loot_template', ['Entry', 'Item'], 'quests_loot_vendors.tsv'),
    ('reference loot', 'reference_loot_template', ['Entry', 'Item'], 'quests_loot_vendors.tsv'),
    ('conditions', 'conditions', ['SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId', 'ElseGroup',
                                  'ConditionTypeOrReference', 'ConditionTarget', 'ConditionValue1', 'ConditionValue2', 'ConditionValue3'],
     'scripted.tsv'),
]


def stock_keys(table, ncols):
    """keys of AzerothCore's 3.3.5 base dump of a table (its first ncols columns of every tuple)."""
    p = OUR_CORE / 'data' / 'sql' / 'base' / 'db_world' / f'{table}.sql'
    if not p.exists():
        return None
    rx = re.compile(r'^\((' + r',\s*'.join([r"(-?\d+|'[^']*')"] * ncols) + r')', re.M)
    out = set()
    for m in rx.finditer(p.read_text(encoding='utf-8', errors='replace')):
        out.add(tuple(x.strip().strip("'") for x in m.group(1).split(',')))
    return out


def smart_collisions(ours, cols, coll, keyed, same_rows=()):
    """CoA's SmartAI rows whose key our realm uses for another row: new row ids per (entryorguid, source_type), links
    rewritten; and the added keys our realm already holds with the same content (no new id)."""
    out, props = [], []
    for k in sorted(same_rows, key=lambda x: [int(v) for v in x]):
        d = keyed[k]
        out.append([k[0], k[1], k[2], k[2], k[3], k[3], 'the same row in ours (our AzerothCore holds it; the 3.3.5 base dump does not): '
                    'no collision, no new id', d.get('comment')])
    by_src = collections.defaultdict(list)
    for k in coll:
        by_src[(k[0], k[1])].append(k)
    for (e, st), keys in sorted(by_src.items(), key=lambda x: (int(x[0][0]), int(x[0][1]))):
        our_max = int(ours.query(f'SELECT MAX(id) FROM smart_scripts WHERE entryorguid={e} AND source_type={st}', ours.schema)[0][0] or 0)
        coa_rows = sorted((d for k, d in keyed.items() if k[0] == e and k[1] == st), key=lambda d: int(d['id']))
        colliding_ids = sorted({int(k[2]) for k in keys})
        new_of = {i: our_max + 1 + n for n, i in enumerate(colliding_ids)}
        for d in coa_rows:
            i, ln = int(d['id']), int(d['link'] or 0)
            if i in new_of or ln in new_of:
                out.append([e, st, i, new_of.get(i, i), ln, new_of.get(ln, ln) if ln else 0,
                            'the row moves to a new id' if i in new_of else 'its link follows a moved row', d.get('comment')])
        props.append(f'entry {e} source {st}: ids {",".join(map(str, colliding_ids))} -> {our_max + 1}-{our_max + len(colliding_ids)} '
                     f'(above our highest id {our_max} for it), links rewritten; entryorguid kept')
    write_tsv(OUT / 'smart_id_collisions.tsv', ['entryorguid', 'source_type', "CoA's id", 'new id', "CoA's link", 'new link', 'why',
                                                 'comment'], out)
    return ('; '.join(props) + ' (smart_id_collisions.tsv)') if props else "no collision: CoA's ids kept"


def loot_dispositions(cols):
    """review 3: the item and reference loot the migrations listed under CoA's keys. Every container is a Manastorm cache
    or case: a cache's contents are rebuilt from our 3.3.5 loot (section 1b; pool_items.tsv "replaced"), a Treasure Keeper
    case's rewards come from the catalogue (section 7): none of their rows is ported. A reference entry reached from one
    of them goes with it; one no container reaches is CoA's other loot. A container no Manastorm table names fails."""
    il = rows_of('quests_loot_vendors.tsv', 'item_loot_template', cols)
    rl = rows_of('quests_loot_vendors.tsv', 'reference_loot_template', cols)
    named = collections.defaultdict(set)
    for tbl, col in (('custom_manastorm_cache_bracket.tsv', 'cache_item_entry'), ('custom_manastorm_cache_unlock_requirement.tsv', 'item_entry'),
                     ('custom_manastorm_potential_reward.tsv', 'item_entry'), ('custom_manastorm_reward_rule.tsv', 'item_entry'),
                     ('custom_manastorm_treasure_keeper_rule.tsv', 'ability_case_item'), ('custom_manastorm_treasure_keeper_rule.tsv', 'talent_case_item')):
        for r in read_tsv(DATA / tbl):
            if 'db' in (r['sources'] or '').split(';') and r.get(col) not in (None, '0'):
                named[int(r[col])].add(tbl[17:-4])
    keys = collections.Counter(int(d['Entry']) for d in il)
    rkeys = collections.Counter(int(d['Entry']) for d in rl)
    refs = collections.defaultdict(set)
    for d in il:
        if d.get('Reference') not in (None, '0'):
            refs[int(d['Reference'])].add(('item', int(d['Entry'])))
    for d in rl:
        if d.get('Reference') not in (None, '0'):
            refs[int(d['Reference'])].add(('ref', int(d['Entry'])))
    out, fails = [], []
    replaced = set()
    for e in sorted(keys):
        by = named.get(e)
        if not by:
            fails.append(f'item_loot_template {e}: a container no Manastorm table names')
            disp = 'UNDECIDED: no Manastorm table names this container'
        elif by & {'treasure_keeper_rule'}:
            disp = "replaced, not ported: a Treasure Keeper case; its rewards come from the catalogue (MANASTORM_REWARDS.md, section 7)"
            replaced.add(('item', e))
        else:
            disp = ("replaced, not ported: a Manastorm cache; its contents are rebuilt from our 3.3.5 loot (section 1b; "
                    "pool_items.tsv); the container item itself is added")
            replaced.add(('item', e))
        out.append(['item_loot_template', e, keys[e], ','.join(sorted(by or [])), disp])
    # reference entries: reached from a replaced container (through any chain), or by none
    reach = {}

    def reached(e, seen=()):
        if e in reach:
            return reach[e]
        for src in refs.get(e, ()):
            if src in replaced or (src[0] == 'ref' and src[1] not in seen and reached(src[1], seen + (e,))):
                reach[e] = True
                return True
        reach[e] = False
        return False
    for e in sorted(rkeys):
        if reached(e):
            disp = 'replaced, not ported: reached from a replaced cache or case (its contents rebuilt from our loot)'
        else:
            disp = "not ported: no container the port carries reaches it (CoA's other loot)"
        out.append(['reference_loot_template', e, rkeys[e], '', disp])
    write_tsv(OUT / 'loot_dispositions.tsv', ['table', 'entry', 'keys (Entry, Item)', 'named by', 'disposition'], out)
    c = collections.Counter((r[0], r[4].split(':')[0]) for r in out)
    print(f'loot under CoA\'s keys: item_loot_template {sum(keys.values())} keys in {len(keys)} containers, reference_loot_template '
          f'{sum(rkeys.values())} rows in {len(rkeys)} entries; ' + '; '.join(f'{t} {d} {n}' for (t, d), n in sorted(c.items())))
    for f in fails:
        print('FAIL loot', f)
    return not fails


def s5_world_rows(ours, cols, mutate=False):
    """S3 review 5, suggestion 1: per S5 table, the rows CoA adds (keys not in AzerothCore's 3.3.5 base), the rows the port
    carries and those it sets apart, each with its source table, for the design's S5 order. A count that does not add up
    fails (--mutate s5)."""
    import collections as _c
    rows, fails = [], []
    final = _c.defaultdict(set)   # (table, first key) -> finals of the extract's rows
    for f in ('quests_loot_vendors.tsv', 'scripted.tsv', 'areatriggers_teleports.tsv', 'movement.tsv', 'events.tsv'):
        for r in read_tsv(DATA / f):
            final[(r['table'].lower(), r['key'].split('|')[0])].add(r.get('final') or '')

    def added(table, kfile, key):
        stock = stock_keys(table, len(key))
        return [d for d in rows_of(kfile, table, cols) if stock is None or tuple(str(d.get(c)) for c in key) not in stock]

    # npc_vendor: a Manastorm vendor's rows (the module's own, final 'module') are ported; CoA's rows of our stock vendors are not
    nv = added('npc_vendor', 'quests_loot_vendors.tsv', ['entry', 'item', 'ExtendedCost'])
    port_v = {str(d['entry']) for d in nv if 'module' in final[('npc_vendor', str(d['entry']))]}
    pv = [d for d in nv if str(d['entry']) in port_v]
    rows.append(['npc_vendor', len(nv), len(pv), len(nv) - len(pv),
                 f'the rows of vendor entries {",".join(sorted(port_v))}, the module\'s own (final module in the extract)',
                 "CoA's rows of stock vendors (ours stay)", 'quests_loot_vendors.tsv npc_vendor (the repack, the module\'s replay)'])
    # conditions
    cd = added('conditions', 'scripted.tsv', ['SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId', 'ElseGroup',
                                              'ConditionTypeOrReference', 'ConditionTarget', 'ConditionValue1', 'ConditionValue2',
                                              'ConditionValue3'])
    store = {(str(r['entry']), str(r['source_type'])) for r in read_tsv(prior('run_smart_index.tsv'))} if (prior('run_smart_index.tsv')).exists() else set()
    spells = {r['spell'] for r in read_tsv(DATA / 'spell_append.tsv')}
    why = _c.Counter()
    pc = 0
    for d in cd:
        st, g, e, i = (str(d.get(c)) for c in ('SourceTypeOrReferenceId', 'SourceGroup', 'SourceEntry', 'SourceId'))
        if st == '23' and g in port_v:
            pc += 1
        elif st == '22' and (e, i) in store:
            pc += 1
        elif st in ('13', '17') and e in spells:
            pc += 1
        else:
            why[f'source type {st} ({g}/{e}/{i})'] += 1
    rows.append(['conditions', len(cd), pc, len(cd) - pc, 'source type 23 on a ported vendor list (CONDITION_SPELL 25: Cogsworth\'s ranks), '
                 'type 22 on a store entry, type 13 / 17 on an appended spell',
                 '; '.join(f'{k} {n}' for k, n in why.most_common(5)) or 'none', 'scripted.tsv conditions'])
    # loot: replaced pools and caches are not ported (loot_dispositions.tsv)
    disp = {(r['table'], r['entry']): r['disposition'] for r in read_tsv(prior('loot_dispositions.tsv'))}
    for table in ('item_loot_template', 'reference_loot_template'):
        lt = added(table, 'quests_loot_vendors.tsv', ['Entry', 'Item'])
        kept = [d for d in lt if not disp.get((table, str(d['Entry'])), 'not ported').startswith(('replaced', 'not ported'))]
        cls = _c.Counter(disp.get((table, str(d['Entry'])), 'not ported: no disposition').split(':')[0] for d in lt)
        rows.append([table, len(lt), len(kept), len(lt) - len(kept), 'none: every key is a replaced cache or pool, or CoA\'s other loot',
                     '; '.join(f'{k} {n}' for k, n in sorted(cls.items())), 'quests_loot_vendors.tsv (loot_dispositions.tsv per entry)'])
    # game_tele: the module's teleports; the floors' start teleports rewritten to their native maps
    gt = [r for r in read_tsv(DATA / 'areatriggers_teleports.tsv') if r['table'] == 'game_tele' and r.get('final') == 'module']
    ft = read_tsv(prior('floor_teleports.tsv'))
    rows.append(['game_tele', len(gt), len(gt), 0, f'every one under CoA\'s id; {len(ft)} floor start teleports with their map rewritten to the '
                 'native map (floor_teleports.tsv)', 'none', 'areatriggers_teleports.tsv game_tele (the module)'])
    # waypoints: CoA's added points; the native floors' copied paths
    wp = added('waypoint_data', 'movement.tsv', ['id', 'point'])
    spawn_g = {str(d['guid']) for d in rows_of('spawns.tsv', 'creature', cols)}
    stock_g = stock_keys('creature', 1) or set()
    owners = {str(d['id']): str(int(d['id']) // 10) for d in wp}
    pw = [d for d in wp if owners[str(d['id'])] in spawn_g and (owners[str(d['id'])],) not in stock_g]
    rel = _c.Counter()
    for r in read_tsv(prior('floor_related_copy.tsv')):
        rel[r['table']] += int(r['rows'] or 0)
    rows.append(['waypoint_data', len(wp), len(pw), len(wp) - len(pw),
                 f'CoA\'s points of the paths of CoA\'s own spawns; besides them the native floors copy '
                 f'{rel["waypoint_data points copied"]} points ({rel["waypoint_data paths copied (CoA's points differ from ours or ours lacks the path)"]} paths) '
                 'under new ids (floor_related_copy.tsv)', 'points of a stock spawn\'s path (ours stay)', 'movement.tsv waypoint_data; floor_related_copy.tsv'])
    # ItemExtendedCost: the costs the ported vendor rows name, against ours
    import struct
    def dbc(p):
        b = Path(p).read_bytes()
        _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
        return {struct.unpack_from('<I', b, 20 + i * rs)[0]: struct.unpack_from(f'<{f}I', b, 20 + i * rs) for i in range(n)}
    ours_ec, coa_ec = dbc(OUR_DBC / 'ItemExtendedCost.dbc'), dbc(COA_DBC / 'ItemExtendedCost.dbc')
    used_all = {int(d['ExtendedCost']) for d in nv if d.get('ExtendedCost') not in (None, '0')}
    used_port = {int(d['ExtendedCost']) for d in pv if d.get('ExtendedCost') not in (None, '0')}
    add_all = [i for i in used_all if i not in ours_ec or ours_ec[i] != coa_ec.get(i)]
    add_port = [i for i in add_all if i in used_port]
    rows.append(['ItemExtendedCost.dbc', len(add_all), len(add_port), len(add_all) - len(add_port),
                 'the costs a ported vendor row names (main adds the rows, client and realm)', 'costs of stock vendors\' rows only',
                 "CoA's ItemExtendedCost.dbc, named by quests_loot_vendors.tsv npc_vendor.ExtendedCost"])
    # game_event links: CoA's links of closure spawns; the native floors' copies
    for table in ('game_event_creature', 'game_event_gameobject', 'game_event_npc_vendor', 'game_event_npcflag'):
        ev = [r for r in read_tsv(DATA / 'events.tsv') if r['table'] == table]
        cp = rel.get(table, 0)
        rows.append([table, len(ev) + cp, cp, len(ev),
                     f'the native floors\' copies of CoA\'s links ({cp}), the GUID rewritten to the copy\'s (floor_related_copy.tsv)',
                     f'{len(ev)} links of closure spawns on stock maps: the stock spawns keep ours' if ev else 'none',
                     'floor_coa_related.tsv (the floors); events.tsv'])
    if mutate == 's5':
        rows[1][2] += 1
        print('mutation: the conditions row ports one more row than it counts')
    for r in rows:
        if r[2] + r[3] != r[1]:
            fails.append(f'{r[0]}: {r[2]} ported + {r[3]} set apart != {r[1]}')
    write_tsv(OUT / 's5_world_rows.tsv', ['table', 'rows CoA adds (or the floors copy)', 'rows the port carries', 'rows set apart',
                                          'what is carried', 'what is set apart', 'source'], rows)
    print('s5 world rows: ' + '; '.join(f'{r[0]} {r[2]} of {r[1]}' for r in rows))
    for f in fails:
        print('FAIL s5', f)
    return not fails


def summary_server():
    """S3 review 5, finding 7: the counts the generated documents name, one machine-readable table (key, value) that
    main's manastorm_docs.py reads. The load checks write the load.* keys from their own tables; the walk's walk.* keys
    (manastorm_walk.py --write) are kept as committed."""
    import collections as _c
    out = []
    idx = read_tsv(prior('run_smart_index.tsv'))
    out += [('load.run_store.entries', len(idx)), ('load.run_store.entries_empty', sum(1 for r in idx if r['rows'] == '0')),
            ('load.run_store.rows', sum(int(r['rows']) for r in idx))]
    od = read_tsv(prior('overlay_diffs.tsv'))
    kept = [r for r in od if r['class'] in ('kept', 'adjusted') and r['table'] == 'creature_template']
    out += [('load.overlay.kept_renames', sum(1 for r in kept if r['field'] == 'name')),
            ('load.overlay.kept_subnames', sum(1 for r in kept if r['field'] == 'subname')),
            ('load.overlay.kept_differences', sum(1 for r in od if r['class'] in ('kept', 'adjusted')))]
    sir = read_tsv(prior('spell_index_rows.tsv'))
    out.append(('load.spell_index.SpellDifficulty_needed', sum(1 for r in sir if r['table'] == 'SpellDifficulty' and r['ours'].startswith('NEEDED'))))
    need = _c.Counter()
    for r in sir:
        st = r['ours']
        if st.startswith(('absent in ours', 'ours has another row', 'NEEDED', 'moves to')):
            need[r['table']] += 1
    for tb in sorted({r['table'] for r in sir}):
        out.append((f'load.spell_index.{tb}.needed_rows', need.get(tb, 0)))
    wir = {r['table']: r for r in read_tsv(prior('world_id_ranges.tsv'))}
    out.append(('load.smartai.collisions', int(wir.get('smart_scripts', {}).get('collisions with ours') or 0)))
    pi = read_tsv(prior('pool_items.tsv'))
    out.append(('load.items.collisions', sum(1 for r in pi if r['status'].startswith('COLLISION'))))
    out.append(('load.items.coa_items_to_add', sum(1 for r in pi if r['status'].startswith("CoA's own item"))))
    for r in read_tsv(prior('s5_world_rows.tsv')):
        out.append((f'load.s5.{r["table"]}.ported', r['rows the port carries']))
    # S3 review 6, finding 7: the remaining numbers the documents name
    gp = read_tsv(prior('greedy_pool_rule.tsv'))
    gl = read_tsv(prior('greedy_pool_levels.tsv'))
    lo = _c.Counter(r['why left out'].split(':')[0] for r in read_tsv(prior('greedy_pool_raid_only.tsv')))
    qc = _c.Counter(r['quality_tier'] for r in gp)
    out += [('load.greedy.left_out.raid_loot', lo.get('raid loot', 0)), ('load.greedy.left_out.raid_currency', lo.get('raid currency', 0)),
            ('load.greedy.left_out.no_source', lo.get('no source', 0)),
            ('load.greedy.left_out.raid_craft', lo.get('raid-level craft', 0)),
            ('load.greedy.raid_reagents', len(read_tsv(prior('greedy_raid_reagents.tsv')))),
            ('load.greedy.raid_currencies', len(read_tsv(prior('greedy_raid_currencies.tsv')))),
            ('load.greedy.high_level_kept', len(read_tsv(prior('greedy_pool_high_kept.tsv'))))]
    ct = read_tsv(prior('realm_currency_types.tsv'))
    out += [('load.bullion.costs', len(read_tsv(prior('bullion_costs.tsv')))),
            ('load.currency.token_items', len(read_tsv(prior('currency_token_items.tsv')))),
            ('load.currency.realm_appended', sum(1 for r in ct if r['side'].startswith('appended'))),
            ('load.currency.realm_rows', len(ct))]
    out += [(f'load.greedy.quality_{k}', qc.get(k, 0)) for k in ('2', '3', '4')]
    wm = read_tsv(prior('greedy_window_min.tsv'))
    out += [(f'load.greedy.window_min.q{r["quality"]}', r[f'fewest items at any level from its lowest to {OUR_LEVEL_CAP}']) for r in wm]
    out += [(f'load.greedy.window_from.q{r["quality"]}', r['its lowest level']) for r in wm if r['quality'] in ('3', '4')]
    out += [('load.greedy.pool_items', len(gp)), ('load.greedy.raid_only_left_out', sum(lo.values())),
            ('load.greedy.level_min_items', min(int(r['items (ours: required level 1-80)']) for r in gl) if gl else 0),
            ('load.greedy.levels_non_empty', sum(1 for r in gl if int(r['items (ours: required level 1-80)']) > 0))]
    cls = _c.Counter(r['class'] for r in od)
    out += [(f'load.overlay.class.{k}', cls.get(k, 0)) for k in ('kept', 'adjusted', 'excluded')]
    er = read_tsv(prior('encounter_refs_server.tsv'))
    out += [('load.encounters.segments', len(er)), ('load.encounters.equal', sum(1 for r in er if r['equal'] == 'equal')),
            ('load.encounters.differ', sum(1 for r in er if r['equal'] != 'equal')),
            ('load.encounters.absent_in_ours', sum(1 for r in er if not r['our DungeonEncounter at that id'].startswith('ours')))]
    sg = read_tsv(prior('spawn_guid_check.tsv'))
    mism = [r for r in sg if r['status'].startswith('MISMATCH')]
    rx = re.compile(r'ours entry (\d+) .* CoA entry (\d+)')
    out += [('load.spawn_guids.total', len(sg)), ('load.spawn_guids.equal', sum(1 for r in sg if r['status'] == 'same')),
            ('load.spawn_guids.native_copy', sum(1 for r in sg if r['status'].startswith('same: on native map'))),
            ('load.spawn_guids.replaced', sum(1 for r in mism if (lambda m: m and m.group(1) != m.group(2))(rx.search(r['status'])))),
            ('load.spawn_guids.moved', sum(1 for r in mism if (lambda m: m and m.group(1) == m.group(2))(rx.search(r['status']))))]
    rm = read_tsv(prior('floor_spawn_remap.tsv'))
    fr = {r['what']: r for r in read_tsv(prior('floor_id_ranges.tsv'))}
    out += [('load.native.floors', len({r['segment'] for r in read_tsv(prior('floor_population.tsv'))})),
            ('load.native.maps', len({r['native_map'] for r in rm})),
            ('load.native.creatures_copied', sum(1 for r in rm if r['kind'] == 'creature' and r['disposition'] == 'copied')),
            ('load.native.gameobjects_copied', sum(1 for r in rm if r['kind'] == 'gameobject' and r['disposition'] == 'copied')),
            ('load.native.excluded_world_content', sum(1 for r in rm if r['disposition'].startswith('excluded'))),
            ('load.native.pools', fr.get('pools', {}).get('ids', 0)), ('load.native.graveyards', fr.get('graveyards', {}).get('ids', 0)),
            ('load.native.waypoint_paths_copied', fr.get('waypoint paths (copied)', {}).get('ids', 0)),
            ('load.native.role_rows', len(read_tsv(prior('floor_role_remap.tsv')))),
            ('load.native.role_guids', len({r["CoA's role guid (continent)"] for r in read_tsv(prior('floor_role_remap.tsv'))}))]
    ta = read_tsv(prior('test_always_spawn.tsv'))
    out += [('load.always_spawn.bosses', len(ta)), ('load.always_spawn.in_store', sum(1 for r in ta if r['store'].startswith('in the store')))]
    fx = read_tsv(prior('floor_xp_by_level.tsv'))
    out += [('load.floor_xp.levels', len(fx))]
    walk = [(r['key'], r['value']) for r in read_tsv(DATA / 'summary_server.tsv') if r['key'].startswith('walk.')] \
        if (DATA / 'summary_server.tsv').exists() else []
    write_tsv(OUT / 'summary_server.tsv', ['key', 'value'], sorted(walk) + out)
    return True


def floor_xp(ours, mutate=False):
    """S3 review 6, finding 3: what a floor's pending XP row needs. Per level 10-79: the random dungeon (258 to 60, 259 to 70,
    261 to 80: A 25.4), its row in our lfg_dungeon_rewards (GetRandomDungeonReward: the first row whose maxLevel >= level,
    else the last; LFGMgr.cpp:2455-2468), the repeatable ("other") quest, its XP at that level (Quest::XPValue, QuestDef.cpp:
    200-237, over our QuestXP.dbc). No level 80 row and no money: at the level cap a floor gives nothing, as CoA's (review 7
    finding 9 withdrawn). A row the rule cannot fill fails (--mutate floor_xp)."""
    import struct
    b = (OUR_DBC / 'QuestXP.dbc').read_bytes()
    _, n, f, rs, _ = struct.unpack('<4s4I', b[:20])
    qxp = {v[0]: v[1:] for v in (struct.unpack_from(f'<{f}I', b, 20 + i * rs) for i in range(n))}
    conf = {}
    for line in CONF.read_text(encoding='utf-8', errors='replace').splitlines():
        m = re.match(r'^\s*([\w.]+)\s*=\s*"?([^"#]*)"?', line)
        if m:
            conf[m.group(1)] = m.group(2).strip()
    cap = int(conf.get('MaxPlayerLevel', 80))
    bonus_rate = float(conf.get('Rate.RewardBonusMoney', 1))
    df_rate = float(conf.get('Rate.XP.Quest.DF', 1))
    rewards = collections.defaultdict(list)
    for d, ml, fq, oq in ours.query('SELECT dungeonId, maxLevel, firstQuestId, otherQuestId FROM lfg_dungeon_rewards '
                                    'WHERE dungeonId IN (258, 259, 261) ORDER BY dungeonId, maxLevel', ours.schema):
        rewards[int(d)].append((int(ml), int(fq), int(oq)))
    qids = sorted({x[2] for v in rewards.values() for x in v} | {x[1] for v in rewards.values() for x in v})
    quests = {int(r[0]): r for r in ours.query(f'SELECT ID, QuestLevel, RewardXPDifficulty, Flags, LogTitle FROM quest_template '
                                              f'WHERE ID IN ({",".join(map(str, qids)) or "0"})', ours.schema)}

    def xp_value(qrow, lvl):
        ql = int(qrow[1])
        ql = lvl if ql == -1 else ql
        e = qxp.get(ql)
        if not e:
            return 0
        diff = max(1, min(10, 2 * (ql - lvl) + 20))
        xp = diff * e[int(qrow[2])] // 10
        if xp <= 100:
            return 5 * ((xp + 2) // 5)
        if xp <= 500:
            return 10 * ((xp + 5) // 10)
        if xp <= 1000:
            return 25 * ((xp + 12) // 25)
        return 50 * ((xp + 25) // 50)
    rows, fails = [], []
    for lvl in range(10, cap):
        dg = 258 if lvl <= 60 else 259 if lvl <= 70 else 261
        rr = rewards.get(dg, [])
        if mutate == 'floor_xp' and lvl == 65:
            rr = []
            print('mutation: random dungeon 259 has no reward row for level 65')
        row = next((x for x in rr if x[0] >= lvl), rr[-1] if rr else None)
        if not row or row[2] not in quests:
            fails.append(f'level {lvl}: random dungeon {dg} has no repeatable reward quest')
            continue
        qr = quests[row[2]]
        xp = xp_value(qr, lvl)
        rows.append([lvl, dg, row[0], row[2], qr[4], qr[1], qr[2], xp, int(xp * df_rate)])
    write_tsv(OUT / 'floor_xp_by_level.tsv', ['level at completion', 'random dungeon', 'its reward row (maxLevel)', 'repeatable quest',
                                               'title', 'QuestLevel', 'RewardXPDifficulty', 'XPValue(level)',
                                               f'x Rate.XP.Quest.DF ({df_rate})'], rows)
    print(f'floor xp: levels 10-{cap - 1}, random dungeons ' + ', '.join(f'{d} ({len(v)} reward rows)' for d, v in sorted(rewards.items())) +
          f'; {len(rows)} levels filled')
    for f_ in fails[:5]:
        print('FAIL floor xp', f_)
    return not fails


def model_info_rows(ours, cols, mutate=False):
    """S3 review 7, finding 7: the creature_model_info rows the port writes (the module's own: 11_manastorm_hub_vendors.sql:
    61-77, INSERT ... ON DUPLICATE KEY UPDATE). Each is keyed to the display the plan gives CoA's display
    (assets_dbc_collisions.tsv, CreatureDisplayInfo proposed_id): a display that moves takes its row with it. The B8-style
    check: no row may land on a key our realm holds (CoA's ON DUPLICATE KEY UPDATE would rewrite our row), so every new key
    must be absent in ours. --mutate model_info keys 19942's row to its old id (must fail)."""
    plan = {int(r['id']): (r['status'], int(r['proposed_id'] or r['id'])) for r in read_tsv(DATA / 'assets_dbc_collisions.tsv')
            if r['table'] == 'CreatureDisplayInfo'}
    src = [(r, json.loads(r['data'])) for r in read_tsv(DATA / 'creatures.tsv')
           if r['table'] == 'creature_model_info' and r.get('final') == 'module']
    keys = [int(d[0]) for _, d in src]
    have = {int(x[0]): x for x in ours.query(f'SELECT DisplayID, BoundingRadius, CombatReach, Gender, DisplayID_Other_Gender FROM '
                                             f'creature_model_info WHERE DisplayID IN ({",".join(map(str, keys + [plan.get(k, ("", k))[1] for k in keys])) or "0"})',
                                             ours.schema)}
    rows, fails = [], []
    for r, d in src:
        coa = int(d[0])
        st, new = plan.get(coa, ('absent from the plan', coa))
        if mutate == 'model_info' and coa == 19942:
            new = coa
            print('mutation: model info row 19942 keyed to its old display id')
        if coa in plan and new != plan[coa][1]:
            fails.append(f'model info {coa}: keyed {new}, the plan gives its display {plan[coa][1]}')
        if new in have:
            fails.append(f'model info {coa} -> {new}: our realm holds that display\'s row ({",".join(have[new][1:])}); CoA\'s ON '
                         f'DUPLICATE KEY UPDATE would rewrite ours')
        verdict = (f'moves with its display to {new} (CoA\'s {coa} is our display\'s id for another model)' if new != coa else
                   'added under its own id (the display is CoA\'s own, absent in ours)')
        rows.append([coa, new, st, ', '.join(d[1:5]), r['sources'], 'ours at the new key: ' + ('none' if new not in have else 'PRESENT'),
                     'ours at CoA\'s key: ' + (','.join(have[coa][1:]) if coa in have else 'none'), verdict])
    write_tsv(OUT / 'model_info_rows.tsv', ['CoA display', 'our key', 'plan status', "CoA's row (BoundingRadius, CombatReach, Gender, "
                                            'DisplayID_Other_Gender)', 'sources', 'our row at our key', "our row at CoA's key", 'verdict'], rows)
    print(f'model info: {len(rows)} rows the port writes; ' + '; '.join(f'{r[0]} -> {r[1]}' for r in rows))
    for f_ in fails:
        print('FAIL', f_)
    return not fails


def script_owners(ours, cols, mutate=False):
    """S3 review 8, S5.6: every ScriptName the port's rows name, and who owns it. The port's rows: the creature, gameobject
    and item templates CoA adds (keys not in AzerothCore's 3.3.5 base), CoA's spawns it adds and the native floors' copies,
    the overlay's kept ScriptName differences, the spell bindings of the appended spells (CoA's spell_script_names) and the
    module's own, and the template the port owes (spell_index_coa_rows.tsv). A name is owned when our core registers it
    (a stock script, src/server and modules) or when the checklist lists it as a script the port writes (its script kind).
    One owned by neither fails (--mutate script_owned)."""
    named = collections.defaultdict(set)
    for table, kfile, key in (('creature_template', 'creatures.tsv', 'entry'), ('gameobject_template', 'gameobjects.tsv', 'entry'),
                              ('item_template', 'quests_loot_vendors.tsv', 'entry')):
        stock = stock_keys(table, 1) or set()
        for d in rows_of(kfile, table, cols):
            if d.get('ScriptName') and (str(d.get(key)),) not in stock:
                named[d['ScriptName']].add(f'{table} {d.get(key)}')
    for table, kfile in (('creature', 'spawns.tsv'), ('gameobject', 'gameobjects.tsv')):
        stock = stock_keys(table, 1) or set()
        for d in rows_of(kfile, table, cols):
            if d.get('ScriptName') and (str(d.get('guid')),) not in stock:
                named[d['ScriptName']].add(f'{table} {d.get("guid")}')
    copied = {(r['kind'], r["CoA's guid (continent)"]) for r in read_tsv(prior('floor_spawn_remap.tsv')) if r['disposition'] == 'copied'}
    for r in read_tsv(prior('floor_coa_spawns.tsv')):
        d = json.loads(r['row'])
        if d.get('ScriptName') and (r['kind'], str(d.get('guid'))) in copied:
            named[d['ScriptName']].add(f'{r["kind"]} {d.get("guid")} (native floor copy)')
    for r in read_tsv(prior('overlay_diffs.tsv')):
        if r['field'] == 'ScriptName' and r['class'] in ('kept', 'adjusted') and r["CoA's (repack)"]:
            named[r["CoA's (repack)"]].add(f'overlay creature_template {r["key"]}')
    for r in read_tsv(DATA / 'spell_script_coa_bindings.tsv'):
        named[r['ScriptName']].add(f'spell_script_names {r["spell_id"]}')
    for d in rows_of('spells.tsv', 'spell_script_names', cols):
        named[d['ScriptName']].add(f'spell_script_names {d.get("spell_id")} (the module)')
    for r in read_tsv(DATA / 'spell_index_coa_rows.tsv'):
        if r.get('ScriptName (owed rows)'):
            named[r['ScriptName (owed rows)']].add(f'creature_template {r["entry"]} (owed)')
    if mutate == 'script_owned':
        named['npc_atherion_mutation_unowned'].add('creature_template 999999')
        print('mutation: a port row names ScriptName npc_atherion_mutation_unowned, which nobody owns')
    # our core's registered names
    ours_reg = {}
    for root in (OUR_CORE / 'src' / 'server', OUR_CORE / 'modules'):
        if not root.exists():
            continue
        for f in root.rglob('*.cpp'):
            tx = f.read_text(encoding='utf-8', errors='replace')
            for m in re.finditer(r'Register\w*WithArgs\(\s*\w+\s*,\s*"(\w+)"|(?:Script|Loader|AI|ScriptPair|>)\(\s*"(\w+)"|'
                                 r'Register\w*\(\s*(\w+)\s*[,)]|new\s+(\w+)\s*\(\s*\)', tx):
                nm = m.group(1) or m.group(2) or m.group(3) or m.group(4)
                ours_reg.setdefault(nm, f.relative_to(OUR_CORE).as_posix())
    chk = (DATA.parent / 'MANASTORM_PARITY_CHECKLIST.md').read_text(encoding='utf-8')
    port_scripts = set(re.findall(r'^\| `([^`|]+)` \| script \|', chk, re.M))
    rows, fails = [], []
    for nm in sorted(named):
        if nm == 'worldforged_pickup':
            owner = ("not ported: CoA's Worldforged pickups, a marker mod-worldforged-pickups reads (WorldforgedPickups.cpp:19); "
                     "CoA's own world content (section 1b)")
        elif nm in ours_reg:
            owner = f'ours: {ours_reg[nm]}'
        elif nm in port_scripts:
            owner = 'the port writes it (a checklist script row)'
        else:
            owner = 'NONE'
            fails.append(f'ScriptName {nm} ({", ".join(sorted(named[nm])[:3])}): neither a script of ours nor one the checklist lists')
        rows.append([nm, len(named[nm]), '; '.join(sorted(named[nm])[:4]), owner])
    write_tsv(OUT / 'script_owners.tsv', ['ScriptName', 'rows naming it', 'named by (first four)', 'owner'], rows)
    c = collections.Counter(r[3].split(':')[0] for r in rows)
    print(f'script owners: {len(rows)} ScriptNames the port names; ' + ', '.join(f'{k} {v}' for k, v in sorted(c.items())))
    for f_ in fails[:15]:
        print('FAIL scripts', f_)
    return not fails


def world_id_ranges(ours, cols):
    rows = []
    for label, table, key, kfile in ID_KINDS:
        if table not in cols:
            continue
        coa_rows = rows_of(kfile, table, cols)
        kn = len(key)
        stock = stock_keys(table, kn if table not in ('conditions',) else 10)
        keyed = {}
        for d in coa_rows:
            k = tuple(str(d.get(c)) for c in key)
            keyed[k] = d
        added = {k for k in keyed if stock is not None and k not in stock}
        if not added:
            rows.append([label, table, ','.join(key), 0, '', '', '', '', 'none added'])
            continue
        main = key[0]
        ids = sorted({int(k[0]) for k in added if re.fullmatch(r'-?\d+', k[0])})
        our_cols = ours.columns(ours.schema, table)
        present = {}
        idl = sorted(set(ids))
        cmp_cols = [c for c in cols[table] if c in our_cols and c not in ('comment', 'Comment', 'VerifiedBuild')]
        for i in range(0, len(idl), 2000):
            part = ','.join(map(str, idl[i:i + 2000]))
            for r in ours.select(ours.schema, table, cmp_cols, f'`{main}` IN ({part})'):
                present[tuple(str(r.get(c)) for c in key)] = r
        # a key our realm holds with the same content is the same row (our AzerothCore is newer than its 3.3.5 base dump,
        # which defines "added"), not a collision; a collision is our row at that key with other content
        same_rows = {k for k in added if k in present and all(same(present[k].get(c), keyed[k].get(c)) for c in cmp_cols)}
        coll = sorted({k for k in added if k in present and k not in same_rows}, key=lambda x: [int(v) if re.fullmatch(r'-?\d+', v) else 0 for v in x])
        if same_rows:
            print(f'  {label}: {len(same_rows)} added keys are the same row in ours (not collisions)')
        coll_main = sorted({int(k[0]) for k in coll})
        top = ours.query(f'SELECT MAX(`{main}`) FROM `{table}`', ours.schema)[0][0]
        prop = ''
        if table == 'smart_scripts':
            # review 2 finding 4: a SmartAI row is keyed by (entryorguid, source_type, id, link); the entry is the creature's,
            # so it never moves. The colliding rows of that entry take new ids above our highest id for it, and every link
            # of CoA's rows that names a moved id is rewritten (smart_id_collisions.tsv)
            prop = smart_collisions(ours, cols, coll, keyed, same_rows)
        elif coll_main:
            # dense above our top, one new id per colliding id (rows sharing a main key move together)
            prop = f'{int(top) + 1}-{int(top) + len(coll_main)}'
        rows.append([label, table, ','.join(key), len(added), f'{ids[0]}-{ids[-1]}' if ids else '', len(coll),
                     ';'.join(map(str, coll_main[:40])) + (' ...' if len(coll_main) > 40 else ''), top, prop or 'no collision: CoA\'s ids kept'])
    # ItemExtendedCost (a DBC): the vendor rows' costs against our server's table
    import struct
    def dbc(p):
        b = Path(p).read_bytes()
        _, n, f, rs, ss = struct.unpack('<4s4I', b[:20])
        return {struct.unpack_from('<I', b, 20 + i * rs)[0]: struct.unpack_from(f'<{f}I', b, 20 + i * rs) for i in range(n)}
    ours_ec, coa_ec = dbc(OUR_DBC / 'ItemExtendedCost.dbc'), dbc(COA_DBC / 'ItemExtendedCost.dbc')
    used = sorted({int(d['ExtendedCost']) for d in rows_of('quests_loot_vendors.tsv', 'npc_vendor', cols) if d.get('ExtendedCost') not in (None, '0')})
    added = [i for i in used if i not in ours_ec or ours_ec[i] != coa_ec.get(i)]
    coll = [i for i in added if i in ours_ec]
    rows.append(['ItemExtendedCost', 'ItemExtendedCost.dbc', 'ID', len(added), f'{added[0]}-{added[-1]}' if added else '', len(coll),
                 ';'.join(map(str, coll[:40])), max(ours_ec), f'{max(ours_ec) + 1}-{max(ours_ec) + len(coll)}' if coll else
                 'no collision: CoA\'s ids kept (main adds the rows)'])
    n = write_tsv(OUT / 'world_id_ranges.tsv', ['kind', 'table', 'key', 'CoA adds (keys not in AzerothCore\'s 3.3.5 base)', 'range of the first key',
                                                 'collisions with ours', 'colliding first keys', 'our top (ale_world)', 'proposed new range for the collisions'], rows)
    for r in rows:
        print(' ', r[0], '| adds', r[3], '| range', r[4], '| collisions', r[5], '| our top', r[7], '|', r[8])
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='write nothing; every table must equal the committed one')
    mode.add_argument('--write', action='store_true', help='regenerate: a passing run without a mutation copies its tables into data/')
    ap.add_argument('--only', choices=['world', 'items', 'greedy', 'spawns', 'ids', 'floors', 'overlay', 'encounters', 'spellindex', 'stagereward', 'floorxp', 'currency'])
    ap.add_argument('--mutate', choices=['items', 'greedy', 'greedy_levels', 'spawns', 'floors', 'overlay', 'encounters', 'spellindex', 'stagereward', 'services', 'overlay_loot', 'overlay_sai', 'spellindex_moves', 'store', 'graveyards', 'store_index', 's5', 'greedy_raid', 'floor_xp', 'greedy_emblem', 'greedy_window', 'model_info', 'greedy_craft', 'script_owned', 'currency_token', 'currency_bit_sides', 'bullion_cost'])
    ap.add_argument('--accept-spawn-mismatches', action='store_true', help='record the current mismatches with their disposition')
    ap.add_argument('--live-coa', action='store_true', help="read CoA's side from the repack copy (shared memory) and write CoA's input tables again")
    a = ap.parse_args()
    if a.write and a.mutate:
        print('refused: --write with a mutation would write the mutated tables; a mutation runs with --check and writes nothing')
        return 2
    global OUT, LIVE_COA
    import shutil
    LIVE_COA = a.live_coa
    OUT = Path(tempfile.mkdtemp(prefix='manastorm-load-checks-'))
    cols = {r['table'].lower(): r['columns'].split(',') for r in read_tsv(DATA / 'table_columns.tsv')}
    ours = OurRealm()
    ok = True
    try:
        if LIVE_COA and a.only in (None, 'floors', 'spawns'):
            mf.regenerate(sys.modules[__name__], OUT)
        if a.only in (None, 'floors', 'spawns'):
            r, FLOOR_REMAP['remap'], FLOOR_REMAP['native_of'] = mf.check_floors(sys.modules[__name__], ours, a.mutate if a.mutate in ('floors', 'services', 'graveyards') else False)
            ok &= r
        if a.only in (None, 'world'):
            ok &= check_world_diffs(ours, cols)
        if a.only in (None, 'stagereward'):
            ok &= msr.check_stage_rewards(sys.modules[__name__], a.mutate == 'stagereward')
        if a.only in (None, 'spellindex'):
            ok &= msi.check_spell_index(sys.modules[__name__], ours, a.mutate if a.mutate in ('spellindex', 'spellindex_moves') else False)
        if a.only in (None, 'encounters'):
            if LIVE_COA:
                me.regenerate(sys.modules[__name__], OUT)
            ok &= me.check_encounters(sys.modules[__name__], ours, a.mutate == 'encounters')
        if a.only in (None, 'overlay'):
            if LIVE_COA:
                mo.regenerate(sys.modules[__name__], OUT, cols)
            r, diffs, coa_rows, our_rows = mo.check_overlay(sys.modules[__name__], ours, cols, a.mutate if a.mutate in ('overlay', 'overlay_loot', 'overlay_sai') else False)
            ok &= r
            ok &= mo.smart_store(sys.modules[__name__], ours, diffs, coa_rows, our_rows, cols, a.mutate if a.mutate in ('store', 'store_index') else False)
            ok &= mo.flex_table(sys.modules[__name__], coa_rows)
        if a.only in (None, 'items'):
            ok &= check_items(ours, cols, a.mutate == 'items')
        if a.only in (None, 'items', 'currency'):
            ok &= currency_tokens(a.mutate)
            ok &= bullion_costs(ours, cols, a.mutate)
        if a.only in (None, 'floorxp'):
            ok &= floor_xp(ours, a.mutate)
        if a.only in (None, 'greedy'):
            ok &= greedy_rule(ours, cols, a.mutate if a.mutate in ('greedy', 'greedy_levels', 'greedy_raid', 'greedy_emblem', 'greedy_window', 'greedy_craft') else None)
        if a.only in (None, 'ids'):
            ok &= world_id_ranges(ours, cols)
            ok &= s5_world_rows(ours, cols, a.mutate)
            ok &= model_info_rows(ours, cols, a.mutate)
            ok &= script_owners(ours, cols, a.mutate)
            ok &= loot_dispositions(cols)
        if a.only in (None, 'spawns'):
            r = check_spawns(ours, cols, a.mutate == 'spawns')
            if a.accept_spawn_mismatches:
                rows = [x for x in read_tsv(prior('spawn_guid_check.tsv')) if not x['status'].startswith('same')]
                write_tsv(OUT / 'spawn_guid_check_accepted.tsv', ['guid', 'status', 'disposition'],
                          [[x['guid'], x['status'], x['disposition']] for x in rows])
                print(f'recorded {len(rows)} mismatches with their disposition')
                r = check_spawns(ours, cols, a.mutate == 'spawns')
            ok &= r
        if a.only is None:
            ok &= summary_server()
    finally:
        ours.close()
    written = sorted(p.name for p in OUT.iterdir())
    if a.check:
        # the committed evidence must reproduce: each table equal to the committed one (line endings aside)
        differ = []
        for name in written:
            new = (OUT / name).read_bytes().replace(b'\r\n', b'\n')
            old = (DATA / name).read_bytes().replace(b'\r\n', b'\n') if (DATA / name).exists() else None
            if new != old:
                differ.append(name + (' (not committed)' if old is None else ''))
        print(f'compared {len(written)} tables with the committed ones: {len(differ)} differ' + (': ' + ', '.join(differ) if differ else ''))
        if differ and not a.mutate:
            ok = False
        print(f'wrote nothing to {DATA} (--check; the tables stay in {OUT})')
    elif ok:
        for name in written:
            shutil.copyfile(OUT / name, DATA / name)
        print(f'wrote {len(written)} tables to {DATA}: {", ".join(written)}')
    else:
        print(f'wrote nothing to {DATA} (a failing run; its tables stay in {OUT})')
    print('load checks:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

#!/usr/bin/env python3
"""P19.G2 + P19.P1: doodad gameobject templates and Worldforged pin spawns from the live Bronzebeard data.

  p19_g2p1_gen.py plan                 decisions + SQL 01 (G2 templates) + plan.json (pin spawn candidates)
  p19_g2p1_gen.py probe  <scenario>    exploratory ground probe under every pin spawn candidate (point_ground_gap)
  p19_g2p1_gen.py spawns <result.json> floor per candidate from the probe result -> SQL 02 (pin spawns / moves)
  p19_g2p1_gen.py data   <dir>         data-check scenarios (G2 templates = cache, every P1 spawn on its ground)
  p19_g2p1_gen.py game   <scenario>    in-game sample (doodads visible at the client, pin pickups there and lootable)
  p19_g2p1_gen.py done                 refs/parity/P19-G2P1-done.tsv

Read-only on every input. Inputs: the warcraft-reborn gameobject cache (source #1), the LootCollector Bronzebeard pins
(#2), Questie-X Bronzebeard objects (#3), the client DataDir DBCs (WorldMapArea, GameObjectDisplayInfo, Spell,
QuestSuperTrack), the CoA exiles-db export (#9, SECONDARY: checked for gameobject positions and loot only), a
SELECT-only export of the verify world schema (p19_g13_export.sh; env P19G13_DB) and refs/parity/P19-*.tsv.
Env: P19G2P1 (work dir), P19G13_DB (DB export dir), P19G2P1_OUT (default $P19G2P1/gen).
"""
import collections
import csv
import gzip
import json
import math
import os
import re
import statistics
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_g13_common as C  # noqa: E402

csv.field_size_limit(1 << 30)
WORK = os.environ.get('P19G2P1', '/home/bronzebeard/p19g2p1')
OUT = os.environ.get('P19G2P1_OUT', WORK + '/gen')
os.makedirs(OUT + '/sql', exist_ok=True)
EXILES = C.REFS + '/hertigservices__exiles-db-export/tables/tables'
LC = C.REFS + '/hertigservices__ascension-data/cachedata/lootcollector/pins.tsv'
SRC_LC = 'ascension-data/cachedata/lootcollector/pins.tsv'
BB_REALM = 'Bronzebeard - Warcraft Reborn'
PREFIX = 'rev_20261118_14_bb_p19_g2p1'
G2_GUIDS = (12260000, 12299999)   # refs/parity/GUID-RANGES.md P19.G2 (no position source: unused)
P1_GUIDS = (12300001, 12309999)   # refs/parity/GUID-RANGES.md P19.P1 (Worldforged pins)
MATCH_YD = 40      # parity.py: a pin matches a spawn of a GO holding its item within 40 yd (2D)
# pins whose only floor is under water (t2 run, spawn_submerged 1): the looter swam there; the pickup stands on the sea floor
UNDERWATER = {'3841': 'Spitelash Warbanner: the CONFIRMED pin lies off the Azshara coast over water; the floor under it is the sea bed'}
# pins whose floor is under water but whose pickup our DB has on land nearby: not moved into the sea on one pin (final-1 run)
UNDERWATER_KEEP = {'4006': "Explorer's Last Wish: the FADING pin lies off the Tanaris coast (sea bed -9.5) 61 yd from our spawn on land "
                           '(z 0.3); moving the object under water on one fading pin is not safe evidence'}
MOVE_YD = 200      # an unsupported spawn of the same pickup this close to a Bronzebeard pin is the same object, moved
BS = chr(92)


def esc(s):
    return C.esc(s or '')


# ------------------------------------------------------------------ inputs
def load():
    g = {}
    g['GC'] = C.gocache()
    g['gt'] = {r['entry']: r for r in C.rd('gameobject_template')}
    g['it'] = {r['entry']: r for r in C.rd('item_template')}
    loot = collections.defaultdict(set)
    for r in C.rd('gameobject_loot_template'):
        loot[r['Entry']].add(r['Item'] if r['Reference'] in ('0', '') else 'REF:' + r['Reference'])
    ref = collections.defaultdict(set)
    for r in C.rd('reference_loot_template'):
        ref[r['Entry']].add(r['Item'] if r['Reference'] in ('0', '') else 'REF:' + r['Reference'])

    def items_of(lid):
        out, st, seen = set(), list(loot.get(lid, ())), set()
        while st:
            x = st.pop()
            if x.startswith('REF:'):
                if x not in seen:
                    seen.add(x)
                    st.extend(ref.get(x[4:], ()))
            else:
                out.add(x)
        return out
    g['items_of'] = items_of
    item2go = collections.defaultdict(set)
    for e, r in g['gt'].items():
        if r['type'] in ('3', '25') and r['Data1'] not in ('0', ''):
            for i in items_of(r['Data1']):
                item2go[i].add(e)
    g['item2go'] = item2go
    gsp = collections.defaultdict(list)
    near = collections.defaultdict(list)
    g['spawn'] = {}
    for r in C.rd('gameobject'):
        s = dict(guid=r['guid'], entry=r['id'], map=int(r['map']), x=float(r['position_x']), y=float(r['position_y']),
                 z=float(r['position_z']), o=r['orientation'], r0=r['rotation0'], r1=r['rotation1'], r2=r['rotation2'],
                 r3=r['rotation3'], spawntimesecs=r['spawntimesecs'], animprogress=r['animprogress'], state=r['state'],
                 spawnMask=r['spawnMask'], phaseMask=r['phaseMask'])
        gsp[r['id']].append(s)
        g['spawn'][r['guid']] = s
        near[s['map']].append((s['x'], s['y'], s['z'], 'go ' + r['id']))
    for r in C.rd('creature'):
        near[int(r['map'])].append((float(r['position_x']), float(r['position_y']), float(r['position_z']), 'cr ' + r['id']))
    g['gsp'], g['near'] = gsp, near
    rows, strs = C.dbc_rows('WorldMapArea.dbc')
    b = open(C.DBC + 'WorldMapArea.dbc', 'rb').read()
    _, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
    s0 = b[20 + cnt * rs:]
    wma = {}
    for i in range(cnt):
        u = struct.unpack_from('<%dI' % f, b, 20 + i * rs)
        fl = struct.unpack_from('<%df' % f, b, 20 + i * rs)
        if fl[4] == fl[5] or fl[6] == fl[7]:
            continue
        wma[u[0]] = dict(id=u[0], map=u[1], area=u[2], name=s0[u[3]:s0.index(b'\0', u[3])].decode(), left=fl[4],
                         right=fl[5], top=fl[6], bottom=fl[7])
    g['wma'] = wma
    g['lc'] = list(csv.DictReader(open(LC, encoding='utf-8', newline=''), delimiter='\t', quoting=csv.QUOTE_NONE))
    return g


def world(w, nx, ny):
    return w['top'] - ny * (w['top'] - w['bottom']), w['left'] - nx * (w['left'] - w['right'])


def projections(g, pin):
    """The pin's normalized map position through every client WorldMapArea: [(wma, map, x, y)]."""
    nx, ny = float(pin['norm_x']), float(pin['norm_y'])
    return [(w, w['map']) + world(w, nx, ny) for w in g['wma'].values()]


def prec(pin):
    return max(len(pin['norm_x'].split('.')[-1].rstrip('0')), len(pin['norm_y'].split('.')[-1].rstrip('0')))


def nearest_spawn(spawns, m, x, y):
    return min(((math.hypot(x - s['x'], y - s['y']), s) for s in spawns if s['map'] == m), default=(math.inf, None),
               key=lambda t: t[0])


# ================================================================== plan
def plan():
    g = load()
    GC, gt = g['GC'], g['gt']
    decisions = []

    def decide(batch, r, status, fix, why):
        decisions.append(dict(batch=batch, id=r['id'], kind=r['kind'], field=r['field'], cache_value=r['cache_value'],
                              db_value=r['db_value'], status=status, fix=fix, evidence_or_reason=why,
                              source_file=r['source_file'], source_row=r['source_row']))

    # ---------------------------------------------------------- G2: the type-5 doodads the cache has and we lack
    GODISP = C.dbc_ids('GameObjectDisplayInfo.dbc')
    QUESTS = {r['ID'] for r in C.rd('quest_template')}
    # spells that summon an object (SPELL_EFFECT_TRANS_DOOR 50, SUMMON_OBJECT_WILD 76, SUMMON_OBJECT_SLOT1-4 104-107):
    # Spell.dbc 3.3.5 Effect1-3 = fields 71-73, EffectMiscValue1-3 = 110-112
    srows, _ = C.dbc_rows('Spell.dbc')
    summoned = collections.defaultdict(list)
    for s in srows:
        for k in range(3):
            if s[71 + k] in (50, 76, 104, 105, 106, 107):
                summoned[str(s[110 + k])].append(s[0])
    sai = collections.defaultdict(list)
    for r in C.rd('smart_scripts'):
        if r['action_type'] == '50':  # SMART_ACTION_SUMMON_GO
            sai[r['action_param1']].append(f"{r['source_type']}:{r['entryorguid']}")
    QO, _QL = C.questie_objects()
    QUESTIE = {str(k) for k in QO}
    ex_go_spawn = sum(1 for _ in gzip.open(EXILES + '/gameobject_spawn.csv.gz', 'rt')) - 1
    ex_spawn = sum(1 for _ in gzip.open(EXILES + '/spawn.csv.gz', 'rt')) - 1
    g2 = []
    for r in C.parity_rows('missing'):
        if r['field'] != 'gameobject_template' or r['scope'] != 'ok' or GC[r['id']]['type'] != '5':
            continue
        e, c = r['id'], GC[r['id']]
        if e in gt:
            decide('G2', r, 'explained', '', 'template present now (another merged batch or later import)')
            continue
        if c['displayId'] != '0' and c['displayId'] not in GODISP:
            decide('G2', r, 'open', '', f"display {c['displayId']} is not in our client GameObjectDisplayInfo.dbc")
            continue
        if len(c['name']) > 100:  # gameobject_template.name is varchar(100) (data/sql/base/db_world/gameobject_template.sql)
            decide('G2', r, 'open', '', f"cache name is {len(c['name'])} characters, our gameobject_template.name holds 100 (a "
                   'schema change, not data); not added rather than truncated')
            continue
        g2.append(e)
        notes = []
        if summoned.get(e):
            notes.append(f"summoned by spell(s) {', '.join(map(str, sorted(summoned[e])[:5]))} (Spell.dbc)")
        if sai.get(e):
            notes.append(f"summoned by smart_scripts {', '.join(sai[e][:3])}")
        q = int(C.n(c['Data5']))
        if q > 0:
            notes.append(f"quest object for quest {q}" + ('' if str(q) in QUESTS else ' (quest not in our DB)'))
        notes.append('no spawn: no position source (the gameobject cache holds no placements; not a Questie-X object; '
                     f'the exiles gameobject_spawn/spawn tables have {ex_go_spawn}/{ex_spawn} rows; no LootCollector pin '
                     'names a doodad)')
        decide('G2', r, 'fixed', f'template added ({PREFIX}_01)', '; '.join(notes))
    assert not (QUESTIE & set(g2)), 'a G2 doodad is a Questie object: spawn it from Questie'

    # ---------------------------------------------------------- SQL 01: the doodad templates
    cols = ['entry', 'type', 'displayId', 'name', 'IconName', 'castBarCaption', 'unk1', 'size'] + \
           [f'Data{i}' for i in range(24)] + ['AIName', 'ScriptName', 'VerifiedBuild']
    collist = '(' + ', '.join(f'`{x}`' for x in cols) + ')'

    def sqlnum(col, v):
        v = C.n(v)
        if col == 'size':
            return v
        i = int(float(v))
        if col in ('Data1', 'Data6'):  # signed int columns
            return str(i - 2 ** 32 if i >= 2 ** 31 else i)
        return str(i + 2 ** 32 if i < 0 else i)
    g2 = sorted(g2, key=int)
    with open(f'{OUT}/sql/{PREFIX}_01_g2_doodad_templates.sql', 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('-- P19.G2: doodad gameobject templates (type 5 GENERIC) the live Bronzebeard gameobject cache has and our DB lacked\n'
                 f'-- Fixes refs/parity/P19-gameobjects.tsv kind missing (field gameobject_template, scope ok, type 5): {len(g2)} entries.\n'
                 '-- Every column is the cache row (ascension-data/cachedata/by-mode/warcraft-reborn/gameobjectcache.tsv.gz, row per\n'
                 '-- entry in the comment); AIName/ScriptName empty (no source), VerifiedBuild 12340. No spawns: no source holds a\n'
                 '-- position for them (status per row in refs/parity/P19-G2P1-done.tsv).\n'
                 '-- Idempotent: DELETE + INSERT per entry.\n')
        for i in range(0, len(g2), 200):
            fh.write(f"DELETE FROM `gameobject_template` WHERE `entry` IN ({', '.join(g2[i:i + 200])});\n")
        for e in g2:
            c = GC[e]
            v = [e, c['type'], c['displayId'], "'" + esc(c['name']) + "'", "'" + esc(c['IconName']) + "'",
                 "'" + esc(c['castBarCaption']) + "'", "'" + esc(c['unk1']) + "'", C.n(c['size'])]
            v += [sqlnum(f'Data{i}', c[f'Data{i}']) for i in range(24)]
            v += ["''", "''", '12340']
            fh.write(f"INSERT INTO `gameobject_template` {collist} VALUES ({', '.join(v)}); -- cache row {c['_row']}\n")

    # ---------------------------------------------------------- P1: the Worldforged pins without a matching spawn
    lc = g['lc']
    bbpins = collections.defaultdict(list)
    for n_, p in enumerate(lc, 2):
        if BB_REALM in p['realms'] and p['type'] == 'worldforged':
            bbpins[p['item']].append((n_, p))
    exsrc = {}
    with gzip.open(EXILES + '/items.csv.gz', 'rt', encoding='utf-8', newline='') as fh:
        for r in csv.DictReader(fh):
            exsrc[r['id']] = (r['source_label'], r['source_category'])
    byname = collections.defaultdict(list)
    for e, r in gt.items():
        if r['ScriptName'] == 'worldforged_pickup':
            byname[r['name'].lower()].append(e)

    def support(item, s):
        """BB pins of `item` that lie within MATCH_YD of spawn s (own coordinates or through any WorldMapArea)."""
        out = []
        for n_, p in bbpins.get(item, []):
            if int(p['map']) == s['map'] and math.hypot(float(p['server_x']) - s['x'], float(p['server_y']) - s['y']) <= MATCH_YD:
                out.append(n_)
                continue
            for w, m, x, y in projections(g, p):
                if m == s['map'] and math.hypot(x - s['x'], y - s['y']) <= MATCH_YD:
                    out.append(n_)
                    break
        return out

    def reprojected(p, entries):
        """(dist, wma, spawn): the nearest spawn of `entries` to the pin read through another WorldMapArea."""
        best = (math.inf, None, None)
        for w, m, x, y in projections(g, p):
            for e in entries:
                d, s = nearest_spawn(g['gsp'].get(e, []), m, x, y)
                if d < best[0]:
                    best = (d, w, s)
        return best

    cands, moved_guids = [], set()
    pinrows = [r for r in csv.DictReader(open(C.PARITY + '/P19-pins.tsv', encoding='utf-8', newline=''), delimiter='\t',
                                         quoting=csv.QUOTE_NONE) if r['kind'] == 'no_spawn_40yd']
    for r in pinrows:
        n_ = int(r['source_row'])
        p = lc[n_ - 2]
        item, m, x, y = p['item'], int(p['map']), float(p['server_x']), float(p['server_y'])
        iname = g['it'].get(item, {}).get('name', r['name'])
        tag = (f"pin row {n_}: {p['zone']} map {m} ({x},{y}) norm ({p['norm_x']},{p['norm_y']}), {p['status']}, "
               f"{p['records']} record(s), {p['first_seen']}..{p['last_seen']}")
        goes = sorted(g['item2go'].get(item, set()), key=int)
        if iname.startswith('Mystic Scroll') or exsrc.get(item, ('', ''))[1] == 'mystic_enchant':
            decide('P1', r, 'explained', '', f'{iname} is a Mystic Scroll (LootCollector typed the pin worldforged): the scroll is the '
                   'scripted 4% world drop (AscensionMysticEnchant.cpp), not a pickup to spawn; ' + tag)
            continue
        if goes:
            d, w, s = reprojected(p, goes)
            if d <= MATCH_YD and not (w['map'] == m and math.hypot(world(w, float(p['norm_x']), float(p['norm_y']))[0] - x, 0) < 1e-6):
                decide('P1', r, 'explained', '', f"zone mislabel in the pin: its map position ({p['norm_x']},{p['norm_y']}) read on the "
                       f"{w['name']} map (WorldMapArea {w['id']}) lies {d:.1f} yd from pickup {s['entry']} spawn {s['guid']}; the "
                       f"pin's zone '{p['zone']}' (WMA {p['wma_id']}) is wrong, the object is where our spawn is; " + tag)
                continue
        if not goes:
            same = byname.get(iname.lower(), [])
            if same:
                d, w, s = reprojected(p, same)
                d0, s0 = min((nearest_spawn(g['gsp'].get(e, []), m, x, y) for e in same), key=lambda t: t[0])
                if d0 < d:
                    d, s = d0, s0
                where = (f"pickup '{iname}' {', '.join(same)} has a spawn {d:.0f} yd from the pin (guid {s['guid']})" if s else
                         f"pickup '{iname}' {', '.join(same)} exists but has no spawn")
                its = sorted(g['items_of'](gt[s['entry'] if s else same[0]]['Data1']))
                # the pickup's own item: its Bronzebeard pins (count, first..last seen) near this pickup
                own = [(q['first_seen'], q['last_seen']) for i in its for _n, q in bbpins.get(i, [])]
                own_txt = (f"its item(s) {', '.join(its)} have {len(own)} Bronzebeard pin(s), seen {min(a for a, _ in own)}.."
                           f"{max(b for _, b in own)}" if own else f"its loot gives {', '.join(its) or 'nothing'}")
                if s and d <= 60:
                    decide('P1', r, 'explained', '', f'item {item} is in no gameobject loot, but {where} (within the 40 yd match plus the '
                           f"pin's precision) and {own_txt}: the object is there; the pin's item id is a same-name variant seen only "
                           f"{p['first_seen']}..{p['last_seen']} ({prec(p)}-decimal pin) - a loot-id question for C02/I2, not a missing spawn; " + tag)
                else:
                    decide('P1', r, 'open', '', f'item {item} is in no gameobject loot; {where}, and {own_txt}: the live object for item '
                           f'{item} here is unknown (no loot source names it); ' + tag)
            else:
                decide('P1', r, 'open', '', f'item {item} is in no gameobject loot and no pickup template has its name: no object identity '
                       '(type/display/loot) for a spawn in any source (cache, exiles gameobject_loot); ' + tag)
            continue
        # a pickup of this item exists: choose the template (seen on Bronzebeard = in the cache; then the one spawned nearest)
        def rank(e):
            d, _ = nearest_spawn(g['gsp'].get(e, []), m, x, y)
            return (e not in GC, d, int(e))
        entry = sorted(goes, key=rank)[0]
        # the same object placed elsewhere by CoA: an unsupported spawn of the pickup near the pin
        mv = None
        for e in goes:
            for s in g['gsp'].get(e, []):
                if s['map'] != m or s['guid'] in moved_guids:
                    continue
                d = math.hypot(s['x'] - x, s['y'] - y)
                if d <= MOVE_YD and not support(item, s) and (mv is None or d < mv[0]):
                    mv = (d, s)
        close = min((math.hypot(s['x'] - x, s['y'] - y), s['guid']) for e in goes for s in g['gsp'].get(e, []) if s['map'] == m) \
            if any(s['map'] == m for e in goes for s in g['gsp'].get(e, [])) else (math.inf, None)
        if prec(p) <= 2 and close[0] <= MOVE_YD:
            # a coarse pin (1% map grid; mostly equal to the item's db source label) is no position to move a placed spawn by
            lab = exsrc.get(item, ('', ''))[0]
            decide('P1', r, 'open', '', f'coarse pin (2-decimal map position, about +-15-25 yd; the item\'s exiles source label is '
                   f'"{lab}") {close[0]:.0f} yd from pickup spawn {close[1]}: not precise enough to move or duplicate a placed object; '
                   'owner question (keep, or move to the pin); ' + tag)
            continue
        near = sorted((math.hypot(x - a, y - b), z, what) for (a, b, z, what) in g['near'].get(m, [])
                      if abs(x - a) < 60 and abs(y - b) < 60)
        near = [t for t in near if t[0] <= 60][:5]
        # heights to read the floor from, in order: the nearest spawn within 60 yd, the median of the 5 nearest, the moved spawn
        hints = []
        if near:
            hints.append(('nearest spawn', near[0][1]))
            hints.append(('median of the nearest spawns', statistics.median([t[1] for t in near])))
        if mv:
            hints.append(('the moved spawn', mv[1]['z']))
        others = [(round(math.hypot(s['x'] - x, s['y'] - y)), s['guid'], len(support(item, s))) for e in goes
                  for s in g['gsp'].get(e, []) if s['map'] == m]
        cand = dict(row=r['source_row'], item=item, iname=iname, entry=entry, goes=goes, map=m, x=round(x, 2), y=round(y, 2),
                    zone=p['zone'], status=p['status'], records=p['records'], prec=prec(p), norm=(p['norm_x'], p['norm_y']),
                    seen=f"{p['first_seen']}..{p['last_seen']}", tag=tag,
                    move=(mv[1]['guid'] if mv else None), move_dist=(round(mv[0], 1) if mv else None),
                    hints=hints, near=[(round(d, 1), round(z, 2), w) for d, z, w in near],
                    others=others, cached=entry in GC)
        if mv:
            moved_guids.add(mv[1]['guid'])
        cands.append(cand)
        cands[-1]['tsv'] = r

    # ---------------------------------------------------------- the 732 G13 templates: any position source?
    g13 = json.load(open(os.environ.get('P19G13_PLAN', '/home/bronzebeard/p19g13/before/gen/plan.json')))['new']
    g13_pin = collections.defaultdict(list)
    for e in g13:
        r = gt.get(e)
        if not r or r['type'] not in ('3', '25') or r['Data1'] in ('0', ''):
            continue
        for i in g['items_of'](r['Data1']):
            for n_, p in bbpins.get(i, []):
                g13_pin[e].append((n_, i))
    g13_stat = dict(templates=len(g13), questie=len(QUESTIE & set(g13)), lootcollector_bb_pins=sum(len(v) for v in g13_pin.values()),
                    pins=dict(g13_pin), spawned=sum(1 for e in g13 if g['gsp'].get(e)), exiles_go_spawn_rows=ex_go_spawn,
                    exiles_spawn_rows=ex_spawn)
    plan_ = dict(g2=g2, cands=[{k: v for k, v in c.items() if k != 'tsv'} for c in cands], g13=g13_stat)
    json.dump(plan_, open(OUT + '/plan.json', 'w'), indent=0)
    with open(OUT + '/decisions.tsv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(decisions[0]), delimiter='\t', quoting=csv.QUOTE_NONE, escapechar=BS)
        w.writeheader()
        for d in decisions:
            w.writerow({k: str(v).replace('\t', ' ') for k, v in d.items()})
    print(dict(collections.Counter((d['batch'], d['status']) for d in decisions)))
    print('G2 templates', len(g2), 'summoned by spell', sum(1 for e in g2 if summoned.get(e)), 'by SAI', sum(1 for e in g2 if sai.get(e)),
          'quest objects', sum(1 for e in g2 if int(C.n(GC[e]['Data5'])) > 0))
    print('P1 spawn candidates', len(cands), 'moves', sum(1 for c in cands if c['move']), 'without a hint', sum(1 for c in cands if not c['hints']))
    print('G13 templates: questie', g13_stat['questie'], 'bb pins', g13_stat['lootcollector_bb_pins'], 'spawned now', g13_stat['spawned'])
    for c in cands:
        print(c['row'], c['item'], c['iname'][:24], c['entry'], c['map'], c['x'], c['y'], c['status'], 'prec', c['prec'],
              'move', c['move'], c['move_dist'], 'hints', [round(h, 2) for _, h in c['hints']], 'others', c['others'][:4], 'near', c['near'][:2])


# ================================================================== probe / spawns
OFFS = (2, 6, 15, 40)
TERRAIN_Z = 3000.0


def probe(d):
    """One exploratory scenario per candidate (a point without ground fails its scenario, not the others)."""
    P = json.load(open(OUT + '/plan.json'))
    names = []
    for k, c in enumerate(P['cands']):
        pts = ([('T', TERRAIN_Z)] if c['map'] in (0, 1) else []) +               [(f'h{j}+{o}', h + o) for j, (_w, h) in enumerate(c['hints']) for o in OFFS]
        if not pts:
            continue  # no hint height and no open-world terrain: no floor can be told (listed as skipped by `spawns`)
        steps = [{'action': 'wait', 'ms': 500}]
        for lab, z in pts:
            steps.append({'action': 'assert', 'label': f"probe {c['row']} {c['entry']} {c['map']} {c['x']} {c['y']} at {lab} z {round(z, 2)}",
                          'actor': 'p', 'metric': 'point_ground_gap', 'map': c['map'], 'x': c['x'], 'y': c['y'],
                          'z': round(z, 2), 'min': -100000, 'max': 100000})
        name = f'PROBE-bb-P19-G2P1-ground-{k:02d}'
        json.dump({'schema': 1, 'name': f'P19 G2P1 ground probe {k} (exploratory, not committed)',
                   'contract': ['Reads the ground under a planned pin spawn.'], 'timeout_ms': 120000,
                   'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 10}], 'steps': steps},
                  open(os.path.join(d, name + '.json'), 'w'), indent=1)
        names.append(name)
    print(' '.join(names))


def spawns(result):
    P = json.load(open(OUT + '/plan.json'))
    g = load()
    floors = collections.defaultdict(dict)
    for fn in sorted(os.listdir(result)):  # result = the gameplay cases dir of the probe run
        if not fn.startswith('PROBE-bb-P19-G2P1-ground-'):
            continue
        res = json.load(open(os.path.join(result, fn, 'result.json')))
        for s in res['steps']:
            m = re.match(r'probe (\d+) \S+ \S+ \S+ \S+ at (\S+) z (-?[\d.]+)', s.get('label', ''))
            if not m:
                continue
            k, lab, z = int(m.group(1)), m.group(2), float(m.group(3))
            floors[k][lab] = round(z - float(s['actual']), 2) if s.get('status') == 'passed' and s.get('actual') is not None else None
    out, skipped = [], []
    gnext = P1_GUIDS[0]
    for k, c in enumerate(P['cands']):
        f = floors.get(int(c['row']), {})
        terrain = f.get('T')
        z, why = None, ''
        # the floor at the looter's level: of every floor read here, the one closest to the first hint height that has a
        # floor within 8 yd below .. 3 yd above it (hints: nearest spawn, median of the 5 nearest, the moved spawn)
        read = sorted({v for v in f.values() if v is not None})
        for wh, h in c['hints']:
            ok = [v for v in read if h - 8 <= v <= h + 3]
            if ok:
                z = min(ok, key=lambda v: abs(v - h))
                why = f'floor under hint z {h:.2f} ({wh})'
                break
        if z is None and c['map'] in (0, 1) and read and max(read) - min(read) <= 0.1:
            z = read[0]
            why = ('the only surface under the point (every probe reads the .map terrain' +
                   (f'; the hint z {c["hints"][0][1]:.2f} is a spawn on a slope or ledge nearby' if c['hints'] else '') + ')')
        alts = sorted({v for k2, v in f.items() if v is not None and z is not None and abs(v - z) > 2})
        if alts:
            why += f'; other floors read here: {alts}'
        if c['row'] in UNDERWATER_KEEP:
            skipped.append((c, 'the only floor under the pin is under water: ' + UNDERWATER_KEEP[c['row']] + '; owner question'))
            continue
        if z is None:
            skipped.append((c, f"no floor found near the hint(s) {c['hints']} (readings {f}, terrain {terrain})"))
            continue
        c2 = dict(c, z=z, zwhy=why, floors=f, terrain=terrain)
        if c['move']:
            c2['guid'] = c['move']
            c2['ref'] = g['spawn'][c['move']]
        else:
            c2['guid'] = gnext
            gnext += 1
            near = min(g['gsp'][c['entry']], key=lambda s: (s['map'] != c['map'], math.hypot(s['x'] - c['x'], s['y'] - c['y']))) \
                if g['gsp'].get(c['entry']) else None
            c2['ref'] = near
        out.append(c2)
    assert gnext - 1 <= P1_GUIDS[1]
    P['spawns'] = out
    P['spawn_skipped'] = [dict(row=c['row'], item=c['item'], why=w) for c, w in skipped]
    json.dump(P, open(OUT + '/plan.json', 'w'), indent=0)
    new = [s for s in out if not s['move']]
    mov = [s for s in out if s['move']]
    path = f'{OUT}/sql/{PREFIX}_02_p1_worldforged_pin_spawns.sql'
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('-- P19.P1: Worldforged pickups where live Bronzebeard players looted them (LootCollector pins of realm\n'
                 '-- "Bronzebeard - Warcraft Reborn", ascension-data/cachedata/lootcollector/pins.tsv, row per spawn below).\n'
                 '-- Fixes refs/parity/P19-pins.tsv kind no_spawn_40yd (status per row in refs/parity/P19-G2P1-done.tsv).\n'
                 '-- Object: the pickup template whose loot holds the pin item (the cached one first). Position: the pin (the looter\n'
                 '-- stood there; the addon keeps no height); Z: the floor under it from a point_ground_gap probe at the height of\n'
                 '-- the nearest spawns; orientation 0 and rotation (0,0,0,1) for new spawns (no source); respawn time, anim\n'
                 '-- progress and state of the template\'s existing spawn (else 0/0/1, as 1,893 of the 1,949 pickup spawns).\n'
                 f'-- {len(mov)} UPDATEs move a spawn of the same pickup that lay <= {MOVE_YD} yd from the pin and that no Bronzebeard pin\n'
                 '-- supports (CoA placed it there; the old position is in the row comment). The others are new spawns, GUIDs\n'
                 f'-- {P1_GUIDS[0]}-{P1_GUIDS[1]} (refs/parity/GUID-RANGES.md P19.P1). Idempotent: DELETE the range + INSERT; UPDATE to fixed values.\n'
                 f'DELETE FROM `gameobject` WHERE `guid` BETWEEN {P1_GUIDS[0]} AND {P1_GUIDS[1]};\n')
        for s in mov:
            ref = s['ref']
            fh.write(f"UPDATE `gameobject` SET `position_x` = {s['x']}, `position_y` = {s['y']}, `position_z` = {s['z']}, `zoneId` = 0, "
                     f"`areaId` = 0 WHERE `guid` = {s['guid']} AND `id` = {ref['entry']}; -- {s['iname']} pin row {s['row']} "
                     f"({s['status']}, {s['zone']}); was ({ref['x']}, {ref['y']}, {ref['z']}), {s['move_dist']} yd away\n")
        for s in new:
            ref = s['ref'] or dict(spawntimesecs='0', animprogress='0', state='1')  # 1,893 of 1,949 pickup spawns use these
            fh.write('INSERT INTO `gameobject` (`guid`, `id`, `map`, `zoneId`, `areaId`, `spawnMask`, `phaseMask`, `position_x`, `position_y`, '
                     '`position_z`, `orientation`, `rotation0`, `rotation1`, `rotation2`, `rotation3`, `spawntimesecs`, `animprogress`, '
                     '`state`, `ScriptName`, `VerifiedBuild`, `Comment`) VALUES '
                     f"({s['guid']}, {s['entry']}, {s['map']}, 0, 0, 1, 1, {s['x']}, {s['y']}, {s['z']}, 0, 0, 0, 0, 1, {ref['spawntimesecs']}, "
                     f"{ref['animprogress']}, {ref['state']}, '', 12340, 'P19.P1 {esc(s['iname'])} ({s['item']}): LootCollector BB pin row "
                     f"{s['row']}, {s['status']}');\n")
    print(len(new), 'new spawns,', len(mov), 'moves,', len(skipped), 'skipped ->', path)
    for c, w in skipped:
        print(' skipped', c['row'], c['item'], c['iname'], c['map'], w)
    for s in out:
        print(' ', s['guid'], s['entry'], s['map'], s['x'], s['y'], s['z'], s['zwhy'][:60], 'terrain', s['terrain'])


# ================================================================== scenarios
def A(label, metric, equals=None, within=None, **kw):
    s = {'action': 'assert', 'label': label, 'actor': kw.pop('actor', 'p'), 'metric': metric}
    s.update(kw)
    if equals is not None:
        s['equals'] = equals
    if within:
        s['within_ms'] = within
    return s


def write_sc(path, sc):
    head = json.dumps({k: v for k, v in sc.items() if k != 'steps'}, indent=1, ensure_ascii=False)[:-2]
    body = ',\n  '.join(json.dumps(s, ensure_ascii=False) for s in sc['steps'])
    open(path, 'w', encoding='utf-8').write(head + ',\n "steps": [\n  ' + body + '\n ]\n}\n')
    json.load(open(path, encoding='utf-8'))


def data(d):
    P = json.load(open(OUT + '/plan.json'))
    GC = C.gocache()
    ents = P['g2']
    chunks = [ents[i:i + 400] for i in range(0, len(ents), 400)]
    names = []
    for n_, chunk in enumerate(chunks, 1):
        steps = [{'action': 'wait', 'ms': 1000}]
        for e in chunk:
            steps.append({'action': 'client_packet', 'label': f'CMSG_GAMEOBJECT_QUERY {e}', 'actor': 'p', 'opcode': 94,
                          'fields': [{'u32': int(e)}, {'u64': 0}], 'consumed': False})
        for e in chunk:
            c = GC[e]
            exp = {'type': 5, 'display_id': int(c['displayId']), 'name': c['name'], 'icon_name': c['IconName'],
                   'cast_bar_caption': c['castBarCaption'], 'size': float(C.n(c['size'])),
                   'data': {str(i): (int(C.n(c[f'Data{i}'])) + 2 ** 32) % 2 ** 32 for i in range(24)}}
            steps.append({'action': 'assert', 'label': f"{e} {c['name']} (doodad) matches the Bronzebeard gameobject cache row {c['_row']}",
                          'actor': 'p', 'metric': 'gameobject_query_mismatches', 'entry': int(e), 'expect': exp, 'equals': 0, 'within_ms': 5000})
        name = f'bb-P19-G2P1-doodad-query-matches-cache-{n_}.json'
        write_sc(os.path.join(d, name), {
            'schema': 1, 'name': f'Bronzebeard P19.G2 data check {n_}/{len(chunks)}: doodad gameobject query responses equal the live Bronzebeard cache',
            'contract': ['Drift guard for refs/parity/P19-gameobjects.tsv kind missing, type 5 (P19.G2). For every doodad template',
                         f'{PREFIX}_01 adds, the client sends CMSG_GAMEOBJECT_QUERY and the SMSG_GAMEOBJECT_QUERY_RESPONSE must equal the',
                         'warcraft-reborn gameobject cache row: type, display, name, icon, cast-bar caption, size and Data0-23. A missing',
                         'template makes the server answer "no such entry" and the case fails.'],
            'timeout_ms': 600000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps})
        names.append(name)
    # every P1 spawn: on its ground, not submerged, at the pin (2D), the right entry
    sp = P.get('spawns', [])
    steps = [{'action': 'wait', 'ms': 1000}]
    for s in sp:
        lab = f"{s['iname']} ({s['item']}) pickup {s['entry']} guid {s['guid']}, pin row {s['row']}"
        steps.append(A(f'{lab} stands on its ground', 'spawn_ground_gap', None, guid=int(s['guid']), spawn_type='gameobject', min=-0.5, max=0.5))
        if s['row'] in UNDERWATER:
            steps.append(A(f"{lab} lies on the sea bed under the water ({UNDERWATER[s['row']]})", 'spawn_submerged', 1,
                           guid=int(s['guid']), spawn_type='gameobject'))
        else:
            steps.append(A(f'{lab} is not under water', 'spawn_submerged', 0, guid=int(s['guid']), spawn_type='gameobject'))
        steps.append(A(f'{lab} is at the pin', 'spawn_distance', None, guid=int(s['guid']), spawn_type='gameobject',
                       x=s['x'], y=s['y'], z=s['z'], min=0, max=0.05))
        steps.append(A(f'{lab} shows a client display', 'spawn_display_state', 2, guid=int(s['guid']), spawn_type='gameobject'))
    name = 'bb-P19-G2P1-pin-spawns-on-ground.json'
    write_sc(os.path.join(d, name), {
        'schema': 1, 'name': 'Bronzebeard P19.P1 data check: every Worldforged pin spawn stands at its Bronzebeard pin, on the ground',
        'contract': ['Drift guard for refs/parity/P19-pins.tsv kind no_spawn_40yd (P19.P1). Every gameobject spawn',
                     f'{PREFIX}_02 adds or moves to a LootCollector Bronzebeard pin is loaded at the pin position (2D pin, Z from the',
                     'ground probe), stands on the ground under it (-0.5..+0.5 yd), is not under water and has a display the client',
                     'knows. A spawn that is missing fails ("spawn not found").'],
        'timeout_ms': 300000, 'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}], 'steps': steps})
    names.append(name)
    print(len(ents), 'doodads in', len(chunks), 'scenarios;', len(sp), 'pin spawns;', ' '.join(x[:-5] for x in names))


def game(path):
    """In-game sample: doodads summoned are visible to the client with the cached display; pin pickups are there at
    their Bronzebeard position, visible, and pay their item (picks named in the labels; chosen in SAMPLE)."""
    P = json.load(open(OUT + '/plan.json'))
    GC = C.gocache()
    g2 = P['g2']
    pick = [g2[0], g2[len(g2) // 3], g2[2 * len(g2) // 3], g2[-1]]
    steps = [{'action': 'wait', 'ms': 2000}]
    for e in pick:
        c = GC[e]
        steps += [{'action': 'summon_gameobject', 'actor': 'p', 'entry': int(e), 'distance': 4},
                  {'action': 'wait', 'label': f'let {c["name"]} appear', 'ms': 1000},
                  A(f"new doodad {e} {c['name']} is in the world", 'nearby_gameobject_count', 1, 2000, entry=int(e)),
                  A(f"doodad {e} carries the live display {c['displayId']}", 'nearby_gameobject_display', int(c['displayId']), 2000, entry=int(e)),
                  A(f"doodad {e} is visible at the client", 'nearby_gameobject_at_client', 1, 3000, entry=int(e))]
    sp = P.get('spawns', [])
    g = load()
    # sample: per continent one new and one moved open-world spawn whose pickup loot is the pin item alone
    by = collections.OrderedDict()
    for s in sorted(sp, key=lambda s: (s['status'] != 'CONFIRMED', int(s['row']))):
        if s['map'] not in (0, 1) or g['items_of'](g['gt'][s['entry']]['Data1']) != {s['item']}:
            continue
        by.setdefault((s['map'], bool(s['move'])), s)
    sample = list(by.values())
    for s in sample:
        it = int(s['item'])
        lab = f"{s['iname']} pickup {s['entry']} ({'moved' if s['move'] else 'new'} spawn {s['guid']}, pin row {s['row']})"
        steps += [{'action': 'set_phase', 'actor': 'p', 'value': 1},
                  {'action': 'teleport', 'actor': 'p', 'map': s['map'], 'x': s['x'], 'y': s['y'], 'z': s['z'] + 0.5, 'o': 0},
                  {'action': 'wait', 'ms': 1500},
                  A(f'{lab} stands at its Bronzebeard pin', 'nearby_gameobject_count', 1, 3000, entry=int(s['entry'])),
                  A(f'{lab} is visible at the client', 'nearby_gameobject_at_client', 1, 3000, entry=int(s['entry']))]
        if s['terrain'] is not None and abs(s['z'] - s['terrain']) < 0.05:
            steps.append(A(f'{lab} sits on the terrain (Z minus terrain)', 'nearby_gameobject_ground_offset', None, entry=int(s['entry']),
                           min=-0.5, max=0.5))
        steps += [{'action': 'cast', 'actor': 'p', 'spell': 3365, 'target_gameobject': int(s['entry']), 'label': f'open {lab}'},
                  A(f'{lab} offers item {it}', 'loot_entry', it, 6000, item=it),
                  {'action': 'loot_slot', 'actor': 'p', 'item': it},
                  A(f'item {it} {s["iname"]} reached the bags', 'item_count', 1, 2000, item=it),
                  {'action': 'close_loot', 'actor': 'p'}]
    first = sample[0] if sample else None
    sc = {'schema': 1, 'name': 'Bronzebeard P19.G2/P1: new doodads are visible and Worldforged pickups stand at their Bronzebeard pins',
          'contract': ['P19.G2 adds the doodad (type 5) templates of the live Bronzebeard gameobject cache; P19.P1 places Worldforged',
                       'pickups at the LootCollector Bronzebeard pins that had no matching spawn. Sample: four doodads summoned by',
                       'the player exist with the cached display and are in the client-visible set; pin pickups (new and moved, both',
                       'continents) stand at their pin on the ground, are visible, and opening them (spell 3365) offers and pays',
                       'the pin item. Picks are named in the labels.'],
          'timeout_ms': 240000,
          'location': {'map': 0, 'x': -9465, 'y': 64, 'z': 56, 'o': 0} if not first else
                      {'map': first['map'], 'x': first['x'], 'y': first['y'], 'z': first['z'] + 0.5, 'o': 0},
          'players': [{'id': 'p', 'race': 1, 'class': 1, 'level': 60}],
          'steps': [steps[0], {'action': 'learn', 'actor': 'p', 'spell': 3365}] + steps[1:]}
    json.dump(sc, open(path, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print(len(sc['steps']), 'steps; doodads', pick, '; pins', [(s['guid'], s['entry'], s['map']) for s in sample])


# ================================================================== done TSV
def done():
    P = json.load(open(OUT + '/plan.json'))
    rows = list(csv.DictReader(open(OUT + '/decisions.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE, escapechar=BS))
    pinrows = {r['source_row']: r for r in csv.DictReader(open(C.PARITY + '/P19-pins.tsv', encoding='utf-8', newline=''),
                                                          delimiter='\t', quoting=csv.QUOTE_NONE) if r['kind'] == 'no_spawn_40yd'}
    sp = {s['row']: s for s in P.get('spawns', [])}
    sk = {s['row']: s for s in P.get('spawn_skipped', [])}
    for c in P['cands']:
        r = pinrows[c['row']]
        d = dict(batch='P1', id=r['id'], kind=r['kind'], field=r['field'], cache_value=r['cache_value'], db_value=r['db_value'],
                 source_file=r['source_file'], source_row=r['source_row'])
        if c['row'] in sp:
            s = sp[c['row']]
            fix = (f"spawn {s['guid']} of {s['entry']} moved {s['move_dist']} yd to the pin" if s['move'] else
                   f"new spawn {s['guid']} of pickup {s['entry']}")
            d.update(status='fixed', fix=fix + f' ({PREFIX}_02)', evidence_or_reason=f"z {s['z']}: {s['zwhy']}; pin precision "
                     f"{c['prec']} decimals ({'coarse 1% map grid' if c['prec'] <= 2 else 'fine'}); " + c['tag'])
        else:
            d.update(status='open', fix='', evidence_or_reason=f"pickup {c['entry']} exists, but {sk.get(c['row'], {}).get('why', 'no spawn written')}; " + c['tag'])
        rows.append(d)
    fields = ['batch', 'id', 'kind', 'field', 'cache_value', 'db_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row']
    with open(C.PARITY + '/P19-G2P1-done.tsv', 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter='\t', quoting=csv.QUOTE_NONE, escapechar=BS)
        w.writeheader()
        for r in rows:
            w.writerow({k: str(r.get(k, '')).replace('\t', ' ').replace('\n', ' ') for k in fields})
    print(collections.Counter((r['batch'], r['status']) for r in rows).most_common())


if __name__ == '__main__':
    cmd = sys.argv[1]
    {'plan': lambda: plan(), 'probe': lambda: probe(sys.argv[2]), 'spawns': lambda: spawns(sys.argv[2]),
     'data': lambda: data(sys.argv[2]), 'game': lambda: game(sys.argv[2]), 'done': lambda: done()}[cmd]()

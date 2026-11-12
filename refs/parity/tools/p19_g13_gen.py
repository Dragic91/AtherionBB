#!/usr/bin/env python3
"""P19.G1 + G3: gameobject templates and field drift from the live Bronzebeard gameobject cache.

Read-only on every input; writes SQL, a decision TSV and the data-check scenarios into OUT (default $P19G13/gen).
Inputs: the warcraft-reborn gameobject cache (source #1), Questie-X Bronzebeard objects (#3), client DataDir DBCs, a
SELECT-only export of the verify world schema (p19_g13_export.sh, DB with every pending SQL of bb/bronzebeard/main),
the stock ACDB base dump (stock reference only) and the CoA exiles-db export (#9, SECONDARY: chest loot only).
Usage: python3 -I p19_g13_gen.py   (env P19G13, P19G13_DB, P19G13_OUT)
"""
import collections
import csv
import gzip
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p19_g13_common as C  # noqa: E402
from p19_n45_common import sql_rows  # noqa: E402

OUT = os.environ.get('P19G13_OUT', C.WORK + '/gen')
os.makedirs(OUT, exist_ok=True)
EXILES = C.REFS + '/hertigservices__exiles-db-export/tables/tables'
SRC_EX = 'ascension-data supplemental/exiles-db-export 2026-09-13 tables/gameobject_loot.csv.gz (CoA, SECONDARY)'

# ------------------------------------------------------------------ inputs
GC = C.gocache()
gt = {r['entry']: r for r in C.rd('gameobject_template')}
GT_COLS = open(C.DB + 'gameobject_template.tsv', encoding='utf-8').readline().rstrip('\n').split('\t')
qitems = collections.defaultdict(list)
for r in C.rd('gameobject_questitem'):
    qitems[r['GameObjectEntry']].append((int(r['Idx']), r['ItemId']))
loot = collections.defaultdict(list)
for r in C.rd('gameobject_loot_template'):
    loot[r['Entry']].append(r)
refloot = {r['Entry'] for r in C.rd('reference_loot_template')}
ITEMS = {r['entry'] for r in C.rd('item_template')}
QUESTS = {r['ID'] for r in C.rd('quest_template')}
PAGES = {r['ID'] for r in C.rd('page_text')}
GOSSIP = {r['MenuID'] for r in C.rd('gossip_menu')}
BTEXT = {r['ID'] for r in C.rd('broadcast_text')}
CREATURES = {r['entry'] for r in C.rd('creature_template')}
EVENTS = {r['id'] for r in C.rd('event_scripts')}
SAI_GO = {r['entryorguid'] for r in C.rd('smart_scripts') if r['source_type'] == '1'}
QSTART = {r['id'] for r in C.rd('gameobject_queststarter')}
QEND = {r['id'] for r in C.rd('gameobject_questender')}
gspawn = collections.defaultdict(list)
gspawn_full = collections.defaultdict(list)
for r in C.rd('gameobject'):
    gspawn[r['id']].append((int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z']), r['guid']))
    gspawn_full[r['id']].append((r['guid'], r['map'], r['position_x'], r['position_y'], r['position_z'], r['spawntimesecs']))
try:
    SPELL_DBC_TABLE = {r['ID'] for r in C.rd('spell_dbc')}
except FileNotFoundError:
    SPELL_DBC_TABLE = set()
SPELLS = C.dbc_ids('Spell.dbc') | SPELL_DBC_TABLE
LOCKS = C.dbc_ids('Lock.dbc')
GODISP = C.dbc_ids('GameObjectDisplayInfo.dbc')
FOCUS = C.dbc_ids('SpellFocusObject.dbc')
CINE = C.dbc_ids('CinematicSequences.dbc')
MAPS = C.dbc_ids('Map.dbc')
AREAS = C.dbc_ids('AreaTable.dbc')
TAXI = C.dbc_ids('TaxiPath.dbc')
COLS = ['entry', 'type', 'displayId', 'name', 'IconName', 'castBarCaption', 'unk1', 'size'] + [f'Data{i}' for i in range(24)] + \
       ['AIName', 'ScriptName', 'VerifiedBuild']
STOCK = {v[0]: dict(zip(COLS, v)) for v in sql_rows(C.ACDB + '/gameobject_template.sql')}


def exiles(table):
    with gzip.open(f'{EXILES}/{table}.csv.gz', 'rt', encoding='utf-8', newline='') as fh:
        yield from csv.DictReader(fh)


EXLOOT = collections.defaultdict(list)
for r in exiles('gameobject_loot'):
    EXLOOT[r['entry']].append(r)

# ------------------------------------------------------------------ data-field meaning per type (GameObjectData.h)
REF = {  # type -> {index: kind}
    0: {1: 'lock', 4: 'text', 5: 'text'},
    1: {1: 'lock', 3: 'trap', 6: 'text', 7: 'text'},
    2: {0: 'lock', 3: 'gossip', 6: 'text'},
    3: {0: 'lock', 1: 'loot', 6: 'event', 7: 'trap', 8: 'quest', 14: 'text'},
    5: {5: 'quest'},
    6: {0: 'lock', 3: 'spell', 12: 'text', 13: 'text'},
    7: {3: 'event'},
    8: {0: 'focus', 2: 'trap', 4: 'quest'},
    9: {0: 'page'},
    10: {0: 'lock', 1: 'quest', 2: 'event', 7: 'page', 10: 'spell', 12: 'trap', 14: 'text', 15: 'text', 19: 'gossip'},
    11: {3: 'event', 4: 'event'},
    12: {0: 'lock'},
    13: {0: 'lock', 1: 'cinematic', 2: 'event', 3: 'text'},
    15: {0: 'taxi', 3: 'event', 4: 'event', 6: 'map'},
    18: {1: 'spell', 2: 'spell', 4: 'spell'},
    21: {0: 'creature'},
    22: {0: 'spell'},
    23: {2: 'area'},
    24: {0: 'lock', 1: 'spell', 3: 'spell', 4: 'spell'},
    25: {1: 'loot', 4: 'lock'},
    26: {0: 'lock', 1: 'event', 2: 'spell'},
    29: {1: 'spell', **{i: 'event' for i in range(4, 12)}},
    30: {2: 'spell', 4: 'spell'},
    31: {0: 'map'},
    33: {1: 'creature', 3: 'event', 4: 'display', 9: 'event', 10: 'display', 14: 'event', 19: 'event', 22: 'event'},
}
NEW = {}  # entry -> cache row of templates this batch adds (filled below; linked traps may point at them)


def u32(v):
    v = int(C.n(str(v)))
    return v + 2 ** 32 if v < 0 else v


def ref_ok(kind, v):
    """(ok, why) for a referenced id; 0 (and -1 = 'any quest' for quests) is always fine."""
    v = int(C.n(v))
    if v == 0 or (kind == 'quest' and v == -1) or (kind == 'event'):
        return True, ''
    s = str(u32(v))
    ok = {'lock': s in LOCKS, 'loot': s in loot or s in EXLOOT_ADDED, 'quest': s in QUESTS, 'spell': s in SPELLS,
          'trap': (s in gt and (GC[s]['type'] if s in globals().get('TYPE_APPLY', {}) else gt[s]['type']) == '6') or (s in NEW and NEW[s]['type'] == '6'),
          'gossip': s in GOSSIP, 'text': s in BTEXT, 'focus': s in FOCUS, 'page': s in PAGES, 'cinematic': s in CINE,
          'map': s in MAPS, 'area': s in AREAS, 'creature': s in CREATURES, 'taxi': s in TAXI, 'display': s in GODISP}[kind]
    return ok, '' if ok else f'{kind} {v} does not exist on our side'


EXLOOT_ADDED = set()

# ------------------------------------------------------------------ parity rows (the TSV this batch fixes)
prow = collections.defaultdict(list)
for r in C.parity_rows():
    prow[(r['id'], r['kind'], r['field'])].append(r)
missing = [r for r in C.parity_rows('missing') if r['scope'] == 'ok' and r['field'] == 'gameobject_template']
differs = [r for r in C.parity_rows('differs') if r['scope'] == 'ok']

decisions = []  # rows for the done TSV


def decide(batch, r, status, fix, why):
    decisions.append(dict(batch=batch, id=r['id'], kind=r['kind'], field=r['field'], cache_value=r['cache_value'],
                          db_value=r['db_value'], status=status, fix=fix, evidence_or_reason=why,
                          source_file=r['source_file'], source_row=r['source_row']))


# ================================================================== G1: missing functional templates
g1_rows = []
for r in missing:
    e = r['id']
    c = GC[e]
    t = int(c['type'])
    if t == 5:
        continue  # doodads: P19.G2
    if e in gt:
        decide('G1', r, 'explained', '', 'template present now (another merged batch or later import)')
        continue
    if t == 15:
        decide('G1', r, 'open', '', f"MO_TRANSPORT: needs a `transports` row and taxi path {c['Data0']} on our side; no source for its "
               'route/map, and a template alone would only be loaded into TransportMgr path generation')
        continue
    disp = c['displayId']
    if disp != '0' and disp not in GODISP:
        decide('G1', r, 'open', '', f'display {disp} is not in our client GameObjectDisplayInfo.dbc (the object would be invisible)')
        continue
    NEW[e] = c
    g1_rows.append(r)

# AzerothCore's template load checks (ObjectMgr::LoadGameObjectTemplate): a new template that fails one would only add a
# load error and not work (missing lock, linked trap that is no trap, page, spell focus, caster spell). Those stay out.
LOADCHECK = {'lock', 'trap', 'page', 'focus'}
kept = collections.defaultdict(dict)  # entry -> {field: reason}  (excluded from the data check)
NEW_OVR = collections.defaultdict(dict)  # entry -> {column: value written instead of the cache value}
skipped = {}
while True:
    bad = {}
    for e, c in NEW.items():
        t = int(c['type'])
        for i, kind in REF.get(t, {}).items():
            ok, why = ref_ok(kind, c[f'Data{i}'])
            if not ok and kind in LOADCHECK:
                bad[e] = f'Data{i}: {why}'
                break
        if t == 22 and e not in bad and str(u32(c['Data0'])) not in SPELLS:
            bad[e] = f"Data0: spellcaster spell {c['Data0']} does not exist on our side"
    # a new non-trap object that other objects name as their linked trap would make those fail the linked-trap check
    for src in (gt, NEW):
        for x, row in src.items():
            for i, kind in REF.get(int(row['type']), {}).items():
                v = str(u32(row[f'Data{i}']))
                if kind == 'trap' and v in NEW and NEW[v]['type'] != '6' and v not in bad:
                    bad[v] = f"named as linked trap by {x} (Data{i}) but is type {NEW[v]['type']}, not a trap"
    if not bad:
        break
    for e, why in bad.items():
        skipped[e] = why
        del NEW[e]
for r in list(g1_rows):
    if r['id'] in skipped:
        g1_rows.remove(r)
        decide('G1', r, 'open', '', f"not added: {skipped[r['id']]} (the server's template load check would reject the field)")

# chest / fishing-hole loot for the new templates
new_loot = {}  # loot id -> rows (exiles), only when our DB has none
loot_note = {}
for e, c in NEW.items():
    t = int(c['type'])
    li = {3: 1, 25: 1}.get(t)
    if li is None:
        continue
    lid = c[f'Data{li}']
    if lid in ('0', ''):
        loot_note[e] = 'no loot id in the cache row'
    elif lid in loot:
        loot_note[e] = f'loot id {lid} reuses an existing gameobject_loot_template entry ({len(loot[lid])} rows)'
    elif lid in EXLOOT:
        rows = []
        bad = []
        for x in EXLOOT[lid]:
            ref = x['reference_id'] not in ('0', '')
            if ref and x['reference_id'] not in refloot:
                bad.append(f"reference {x['reference_id']}")
                continue
            if not ref and x['item_id'] not in ITEMS:
                bad.append(f"item {x['item_id']}")
                continue
            rows.append(x)
        if rows:
            new_loot[lid] = rows
            EXLOOT_ADDED.add(lid)
            loot_note[e] = f'loot id {lid}: {len(rows)} rows from the exiles export (SECONDARY)' + (
                f"; dropped (not in our DB): {', '.join(bad)}" if bad else '')
        else:
            loot_note[e] = f"loot id {lid}: exiles rows reference only ids we lack ({', '.join(bad)}); chest left without loot"
    else:
        loot_note[e] = f'loot id {lid}: no loot source (cache has none; not in our DB; not in the exiles export); chest left without loot'
    if lid not in ('0', '') and lid not in loot and lid not in new_loot:
        NEW_OVR[e][f'Data{li}'] = '0'
        kept[e][f'Data{li}'] = (f'cache loot id {lid} has no loot rows in any source; written as 0 (an empty chest either way) so the '
                                'server logs no missing-loot error; the cache id is listed here for a future source')

new_warn = {}
for e, c in NEW.items():
    t = int(c['type'])
    w = []
    for i, kind in REF.get(t, {}).items():
        ok, why = ref_ok(kind, c[f'Data{i}'])
        if not ok and kind != 'loot':
            w.append(f'Data{i} {why}')
    qi = [c[f'questItem{k}'] for k in range(1, 7) if c[f'questItem{k}'] not in ('', '0')]
    for it in qi:
        if it not in ITEMS:
            w.append(f'quest item {it} not in item_template')
    new_warn[e] = w

# ================================================================== spawns (position sources only)
QO, QL = C.questie_objects()
spawns = []
# 1) Questie points of present objects with no spawn within 50 yd (P19-gameobjects.tsv kind no_spawn_50yd)
for r in C.parity_rows('no_spawn_50yd'):
    pass  # evaluated below per object, with sibling entries of the same object
QUESTIE_SIBLINGS = {'192380': ['254677', '254678'], '244620': ['244620', '2300580'], '2300553': [str(x) for x in range(2300551, 2300559)]}


def nearest(entries, m, x, y):
    return min(((math.hypot(x - a, y - b), e) for e in entries for (mm, a, b, _z, _g) in gspawn.get(e, []) if mm == m),
               default=(math.inf, None))


questie_plan = []
for e, sib in QUESTIE_SIBLINGS.items():
    q = QO.get(int(e))
    for z, px, py, w in C.questie_points(q):
        if not w:
            continue
        m, x, y = w
        d, near_e = nearest(sib, m, x, y)
        questie_plan.append(dict(entry=e, zone=z, px=px, py=py, map=m, x=round(x, 2), y=round(y, 2), nearest=round(d, 1),
                                 near_entry=near_e, src=f'{C.SRC_QO}:{QL[int(e)]}'))

# 2) QuestSuperTrack objective nodes of quests whose GO objective is a new template
rows_qst, _ = C.dbc_rows('QuestSuperTrack.dbc')
b = open(C.DBC + 'SuperTrack.dbc', 'rb').read()
_, cnt, f, rs, ss = struct.unpack_from('<4s4I', b, 0)
ST = {}
for i in range(cnt):
    u = struct.unpack_from('<%dI' % f, b, 20 + i * rs)
    fl = struct.unpack_from('<%df' % f, b, 20 + i * rs)
    ST[u[0]] = (u[1], fl[2], fl[3], fl[4], fl[5])
QST = {}
for i in rows_qst:
    QST[str(i[1])] = [[(v, ST[v]) for v in i[2 + 20 * k:22 + 20 * k] if v and v in ST] for k in range(4)]
qt = {r['ID']: r for r in C.rd('quest_template')}
objective_plan = []
for q, r in qt.items():
    for k in range(1, 5):
        v = int(C.n(r.get(f'RequiredNpcOrGo{k}')))
        if v < 0 and str(-v) in NEW:
            for nid, (mm, xx, yy, zz, rad) in QST.get(q, [[]] * 4)[k - 1]:
                objective_plan.append(dict(entry=str(-v), quest=q, slot=k, node=nid, map=mm, x=round(xx, 2), y=round(yy, 2),
                                           z=round(zz, 2), radius=round(rad, 1)))
# chests that only open for a quest (chest.questId): that quest's objective nodes for an item the chest could hold are
# not attributable to the chest (QuestSuperTrack names no object), so they are listed, not spawned.
quest_chests = {e: c['Data8'] for e, c in NEW.items() if c['type'] == '3' and c['Data8'] not in ('0', '')}

# ================================================================== G3: field drift on present templates
TEXT = ('name', 'IconName', 'castBarCaption')
# type changes: decided per object (see the batch report); everything else keeps our type and its data fields
TYPE_APPLY = {
    '143230': 'unscripted; live is a spell focus whose linked trap 143231 teleports (the stock 3.3.5 sniff shape)',
    '143231': 'unscripted trap of 143230 (spell 11362)',
    '144181': 'unscripted questgiver without quest relations; live sent a generic object',
    '164729': 'unscripted; live sent a consumable goober',
    '176306': 'unscripted; live sent a door with a 10 s auto-close',
    '177000': 'unscripted; live is a spell focus 4 with linked trap 178164',
    '177727': 'unscripted questgiver without quest relations; live is forge focus 3',
    '180502': 'unscripted trap; live is a goober with gossip menu 6542',
    '180718': 'unscripted questgiver without quest relations; live sent a questgiver list 1 object',
    '180810': 'unscripted, no spawn; live is a chest with loot 180811',
    '2300717': 'unscripted; live sent a door',
    '2300718': 'unscripted; live sent a door',
    '210798': 'unscripted, no spawn; live is spellcaster 991584',
}
TYPE_KEEP = {
    '181288': 'Midsummer: our goober links trap 181290, and 181290 is the linked trap of 30 other Midsummer bonfire goobers '
              '(181332-181560); the live spell-focus / generic pair would make all of them fail the linked-trap load check',
    '181290': 'Midsummer: the linked trap of 31 bonfire goobers on our side (181288, 181332-181560); as a generic object it '
              'fails their linked-trap load check',
    '177964': 'SmartGameObjectAI drives it on our side (chest with loot 15100); the live goober shape would bypass the script',
    '180456': 'ScriptName go_wind_stone (gossip hello) — type 2 keeps it working; live goober data would change the gossip path',
    '180461': 'ScriptName go_wind_stone', '180466': 'ScriptName go_wind_stone', '180518': 'ScriptName go_wind_stone',
    '180529': 'ScriptName go_wind_stone', '180534': 'ScriptName go_wind_stone', '180544': 'ScriptName go_wind_stone',
    '180524': 'SmartGameObjectAI (Tonk Control Console button with linked trap 180525) on our side',
    '180526': 'ScriptName go_gong_of_bethekk is a goober script',
    '181206': 'spell focus 1364 is what the quest spell needs on our side; the live goober has no focus',
    '280142': 'ScriptName go_taerar_altar_bb (Bronzebeard world-boss altar) is a goober script; a 1-player ritual would bypass it',
    '280144': 'ScriptName go_soggoth_altar_bb (Bronzebeard world-boss altar) is a goober script',
    '380138': 'ScriptName go_setis_altar_coa is a goober script',
    '9000007': 'ScriptName go_ascension_tinker_battery is a goober script',
    '2300563': 'a bridge: as a door its collision would follow the door state (spawn state) and could let players fall through',
    '2300588': "id collision: ours is CoA's 'Muzah Arena Gate (Exit)' (door, spawned), live 'Kobold Treasure' (chest) is a different object",
}
upd = collections.defaultdict(dict)  # entry -> {col: value}
upd_src = collections.defaultdict(list)


def norm(f, v):
    if f == 'size':
        return f"{float(C.n(v)):.3f}"
    if f in TEXT:
        return (v or '').strip()
    return C.n(v)


by_entry = collections.defaultdict(list)
for r in differs:
    by_entry[r['id']].append(r)
for e, rows in by_entry.items():
    c, d = GC[e], gt.get(e)
    if d is None:
        for r in rows:
            decide('G3', r, 'explained', '', 'template no longer in our DB')
        continue
    type_change = c['type'] != d['type']
    if type_change and e not in TYPE_APPLY and e not in TYPE_KEEP:
        raise SystemExit(f'undecided type change {e}')
    t = int(c['type'])
    for r in rows:
        f = r['field']
        cv, dv = norm(f, c[f]), norm(f, d[f])
        if cv == dv:
            decide('G3', r, 'explained', '', 'already equal to the cache now')
            continue
        if type_change and e in TYPE_KEEP and (f == 'type' or f.startswith('Data') or e == '2300588'):
            kept[e][f] = TYPE_KEEP[e]
            decide('G3', r, 'kept', '', 'type change not applied: ' + TYPE_KEEP[e])
            continue
        why = ''
        if f == 'displayId' and cv != '0' and cv not in GODISP:
            why = f'display {cv} is not in our client GameObjectDisplayInfo.dbc'
        elif f.startswith('Data') and not type_change:
            i = int(f[4:])
            kind = REF.get(t, {}).get(i)
            if kind in ('spell', 'event', 'trap', 'gossip', 'quest', 'page', 'loot') and cv == '0' and dv not in ('0', '-1'):
                # server-side ids the client never uses: a 0 in the cache is no value (the live server did not send
                # them for custom objects; upstream scenarios mirror-shard-curse-shard-always, mulgore-corrupting-totem-
                # channel and bb-P19-Q01-alliance-start-zone-quests fail when the goober spell is cleared)
                why = f'cache sends 0 for the server-side {kind} id; ours {dv} is what the object uses (cache has no value)'
            elif kind == 'lock' and t in (0, 1) and dv == '0':
                why = (f'door/button lock {cv}: CoA cleared these dungeon door locks on purpose (keyless doors; upstream '
                       'scenario scarlet-monastery-chapel-door-6753); owner decision')
            elif t == 3 and i == 3 and cv == '1' and dv == '0':
                why = ('consumable chest: CoA made it non-consumable so a group can share it (upstream scenario '
                       'redridge-chalice-of-tyrenel-shared-9483 and siblings); owner decision')
            elif kind == 'loot' and cv != '0' and cv not in loot:
                why = f'loot id {cv} has no gameobject_loot_template rows on our side (ours {dv} has {len(loot.get(dv, []))}); keeping ours keeps the loot'
            elif kind == 'event' and cv == '0' and dv in EVENTS:
                why = f'our event {dv} has event_scripts rows; the live row drops it'
            elif t == 3 and i == 8 and dv == '0' and any(x['QuestRequired'] == '1' for x in loot.get(d['Data1'], [])):
                # GameObject::ActivateToQuest: with chest.questId the chest stays active for the whole quest, also after
                # the player holds all of this chest's quest items; CoA cleared it on purpose (#6969, upstream
                # scenario quest-goldshire-generosity-produce-6969). The quest-required loot already gates the chest.
                why = (f'chest questId {cv} would keep the chest active after its own quest items are complete (CoA #6969 '
                       'cleared it; its quest-required loot gates the chest)')
            elif kind == 'loot' and dv not in ('0', '') and dv in loot and not any(
                    x != e and gt[x]['type'] in ('3', '25') and gt[x]['Data1'] == dv for x in gt):
                why = f'our loot id {dv} is used by no other object; switching to {cv} would orphan its loot table'
            elif t == 22 and i == 0 and str(u32(c[f])) not in SPELLS:
                why = f'spellcaster spell {cv} does not exist (the template load check rejects it)'
            elif ((t == 3 and i == 3) or (t == 10 and i == 5)) and cv == '1' and any(
                    sp_row[5] == '0' for sp_row in gspawn_full.get(e, [])):
                why = 'consumable needs a respawn time; a spawn of it has spawntimesecs 0 (load check)'
            elif kind:
                ok, w = ref_ok(kind, c[f])
                if not ok:
                    why = w
        elif type_change:  # whole cache row: validate every reference of the cache type
            for i, kind in REF.get(t, {}).items():
                ok, w = ref_ok(kind, c[f'Data{i}'])
                if not ok and kind != 'event':
                    why = f'type change needs Data{i}: {w}'
                    break
        if why:
            kept[e][f] = why
            decide('G3', r, 'kept', '', why)
            continue
        col = f
        val = c[f]
        upd[e][col] = val
        upd_src[e].append(r)
        decide('G3', r, 'fixed', f'{col} {dv} -> {cv}', 'cache value' + ('' if not type_change else f' (type change: {TYPE_APPLY.get(e, 'not applied, ' + TYPE_KEEP.get(e, ''))})'))
    if type_change and e in TYPE_APPLY and 'type' not in kept[e]:
        # the data fields the cache type defines but the parity row set did not list (equal by chance) stay as they are
        upd[e]['type'] = c['type']

# quest items (gameobject_questitem): only 2 of the 10,867 cache rows carry any (the captures did not keep the field),
# so an empty cache list is "no value" and ours stays; new templates take the items a cache row does list.
qi_fix = {}
QI_CACHE_ROWS = sum(1 for c in GC.values() if any(c[f'questItem{k}'] not in ('', '0') for k in range(1, 7)))
for e in NEW:
    c = GC[e]
    want = [c[f'questItem{k}'] for k in range(1, 7) if c[f'questItem{k}'] not in ('', '0')]
    bad = [it for it in want if it not in ITEMS]
    if bad:
        kept[e]['quest_items'] = f"quest item(s) {', '.join(bad)} not in item_template"
    elif want:
        qi_fix[e] = list(enumerate(want))

# ================================================================== write SQL
CORE_SQL = OUT + '/sql'
os.makedirs(CORE_SQL, exist_ok=True)
for _f in os.listdir(CORE_SQL):
    os.remove(os.path.join(CORE_SQL, _f))
BS = chr(92)


def q(v):
    return "'" + C.esc(v or '') + "'"


def sqlnum(col, v):
    v = C.n(v)
    if col == 'size':
        return v
    i = int(float(v))
    if col in ('Data1', 'Data6'):  # signed int columns
        return str(i - 2 ** 32 if i >= 2 ** 31 else i)
    return str(i + 2 ** 32 if i < 0 else i)


def tsv_rows(rows):
    return ', '.join(f"{r['source_row']}" for r in rows)


PREFIX = 'rev_20261117_13_bb_p19_g13'
# --- 01 new templates
new_ids = sorted(NEW, key=int)
with open(f'{CORE_SQL}/{PREFIX}_01_g1_functional_templates.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.G1: functional gameobject templates the live Bronzebeard gameobject cache has and our DB lacked\n'
             f'-- Fixes refs/parity/P19-gameobjects.tsv kind missing (field gameobject_template, scope ok, type != 5): {len(new_ids)} entries\n'
             '-- (430 chests in the TSV; the rest doors, buttons, questgivers, traps, chairs, foci, texts, goobers, casters, ...).\n'
             '-- Every column is the cache row (ascension-data/cachedata/by-mode/warcraft-reborn/gameobjectcache.tsv.gz, row per\n'
             '-- entry in the comment); AIName/ScriptName empty (no source), VerifiedBuild 12340. Quest items: the cache questItem1-6.\n'
             '-- Skipped and listed in refs/parity/P19-G13-done.tsv: MO_TRANSPORT (no route) and displays our client lacks.\n'
             '-- Idempotent: DELETE + INSERT per entry.\n')
    for i in range(0, len(new_ids), 200):
        chunk = new_ids[i:i + 200]
        fh.write(f"DELETE FROM `gameobject_template` WHERE `entry` IN ({', '.join(chunk)});\n")
        fh.write(f"DELETE FROM `gameobject_questitem` WHERE `GameObjectEntry` IN ({', '.join(chunk)});\n")
    # one INSERT per row, so each row carries its cache source comment
    cols = ['entry', 'type', 'displayId', 'name', 'IconName', 'castBarCaption', 'unk1', 'size'] + [f'Data{i}' for i in range(24)] + \
           ['AIName', 'ScriptName', 'VerifiedBuild']
    collist = '(' + ', '.join(f'`{x}`' for x in cols) + ')'
    for e in new_ids:
        c = NEW[e]
        v = [e, c['type'], c['displayId'], q(c['name']), q(c['IconName']), q(c['castBarCaption']), q(c['unk1']), C.n(c['size'])]
        v += [sqlnum(f'Data{i}', NEW_OVR[e].get(f'Data{i}', c[f'Data{i}'])) for i in range(24)]
        v += ["''", "''", '12340']
        fh.write(f"INSERT INTO `gameobject_template` {collist} VALUES ({', '.join(str(x) for x in v)}); -- cache row {c['_row']}\n")
    for e in new_ids:
        for idx, it in qi_fix.get(e, []):
            fh.write(f"INSERT INTO `gameobject_questitem` (`GameObjectEntry`, `Idx`, `ItemId`, `VerifiedBuild`) VALUES ({e}, {idx}, {it}, 12340); "
                     f"-- cache row {NEW[e]['_row']} questItem{idx + 1}\n")

# --- 02 loot from the exiles export
# Calibration of the export's chance column against the loot rows our DB shares with it (same loot id and item): an
# ungrouped exiles row with chance 0.0000 is a 100 % row on our side (AzerothCore rejects an ungrouped 0 % row).
cal = collections.Counter()
for lid, rows in EXLOOT.items():
    for x in rows:
        if float(x['chance']) == 0 and x['groupid'] == '0':
            o = [r for r in loot.get(lid, []) if r['Item'] == x['item_id'] and r['GroupId'] == '0']
            if o:
                cal['100' if float(o[0]['Chance']) >= 100 else 'other'] += 1
CAL = f"{cal['100']} of {cal['100'] + cal['other']} shared ungrouped 0.0000 rows are 100 % in our DB"
print('exiles chance calibration:', CAL)


def ex_chance(x):
    c = float(x['chance'])
    return 100.0 if c == 0 and x['groupid'] == '0' else c


with open(f'{CORE_SQL}/{PREFIX}_02_g1_chest_loot_exiles.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.G1: loot for new chests whose loot id our DB lacks, from the CoA exiles-db export (refs/external-data-sources.md #9,\n'
             '-- SECONDARY; the gameobject cache holds no loot). Only rows whose item / reference exists in our DB.\n'
             f'-- Source: {SRC_EX}. Loot ids: {", ".join(sorted(new_loot, key=int)) or "none"}.\n'
             f'-- Chance: the export writes an ungrouped 100 % row as 0.0000 ({CAL}); such rows are written as 100.\n'
             '-- Idempotent: DELETE + INSERT per loot id (none of these ids had rows before).\n')
    for lid in sorted(new_loot, key=int):
        users = sorted((e for e, c in NEW.items() if c['type'] in ('3', '25') and c['Data1'] == lid), key=int)
        fh.write(f"DELETE FROM `gameobject_loot_template` WHERE `Entry` = {lid};  -- used by {', '.join(users)}\n")
        for x in new_loot[lid]:
            ref = x['reference_id'] not in ('0', '')
            item = x['reference_id'] if ref else x['item_id']
            fh.write('INSERT INTO `gameobject_loot_template` (`Entry`, `Item`, `Reference`, `Chance`, `QuestRequired`, `LootMode`, '
                     '`GroupId`, `MinCount`, `MaxCount`, `Comment`) VALUES '
                     f"({lid}, {item}, {x['reference_id'] if ref else 0}, {ex_chance(x):g}, {1 if x['quest_required'] == 't' else 0}, 1, "
                     f"{x['groupid']}, {x['mincount']}, {x['maxcount']}, 'P19.G13 exiles');\n")

# --- 03/04 field drift
txt_e = sorted((e for e in upd if any(k in TEXT or k in ('size', 'displayId') for k in upd[e])), key=int)
dat_e = sorted((e for e in upd if any(k.startswith('Data') or k == 'type' for k in upd[e])), key=int)
with open(f'{CORE_SQL}/{PREFIX}_03_g3_caption_name_size_display.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.G3: gameobject castBarCaption / name / IconName / size / displayId drift, set to the live Bronzebeard gameobject cache\n'
             '-- Fixes refs/parity/P19-gameobjects.tsv kind differs (scope ok), fields castBarCaption, name, IconName, size, displayId\n'
             '-- (rows listed per statement). displayId only where our client GameObjectDisplayInfo.dbc has the display.\n'
             '-- Idempotent: plain UPDATE to the cache value.\n')
    for e in txt_e:
        sets = [(k, v) for k, v in upd[e].items() if k in TEXT or k in ('size', 'displayId')]
        rows = [r for r in upd_src[e] if r['field'] in dict(sets)]
        s = ', '.join(f'`{k}` = {q(v) if k in TEXT else sqlnum(k, v)}' for k, v in sets)
        fh.write(f"UPDATE `gameobject_template` SET {s} WHERE `entry` = {e}; -- TSV rows {', '.join(r['field'] for r in rows)}, cache row {GC[e]['_row']}\n")
with open(f'{CORE_SQL}/{PREFIX}_04_g3_type_and_data_fields.sql', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('-- P19.G3: gameobject type / Data0-23 drift, set to the live Bronzebeard gameobject cache\n'
             '-- Fixes refs/parity/P19-gameobjects.tsv kind differs (scope ok), fields type and DataN. Each field was checked against\n'
             '-- the meaning it has for the object type (GameObjectData.h): locks must exist in Lock.dbc, loot ids must have loot,\n'
             '-- quests/spells/pages/gossip/linked traps must exist; a field that fails stays ours and is listed in P19-G13-done.tsv\n'
             '-- (status kept). Type changes only for unscripted objects (list in docs/evidence/P19-G13-report.txt).\n'
             '-- Idempotent: plain UPDATE to the cache value.\n')
    for e in dat_e:
        sets = [(k, v) for k, v in upd[e].items() if k.startswith('Data') or k == 'type']
        if 'type' in upd[e]:  # a type change takes the whole cache data block
            sets = [('type', GC[e]['type'])] + [(f'Data{i}', GC[e][f'Data{i}']) for i in range(24)]
        s = ', '.join(f'`{k}` = {sqlnum(k, v)}' for k, v in sets)
        rows = [r for r in upd_src[e] if r['field'].startswith('Data') or r['field'] == 'type']
        fh.write(f"UPDATE `gameobject_template` SET {s} WHERE `entry` = {e}; -- {gt[e]['name'][:40]} (t{gt[e]['type']}); "
                 f"TSV {', '.join(r['field'] for r in rows)}; cache row {GC[e]['_row']}\n")
qi_present = []

# ================================================================== plan + decisions out
for r in g1_rows:
    e = r['id']
    notes = [loot_note[e]] if e in loot_note else []
    notes += new_warn.get(e, [])
    if e in quest_chests:
        notes.append(f'opens only with quest {quest_chests[e]} active' + ('' if quest_chests[e] in QUESTS else ' (quest not in our DB)'))
    sp = [p for p in objective_plan if p['entry'] == e]
    notes.append('no spawn: no position source (Questie / QuestSuperTrack)' if not sp else f'{len(sp)} QuestSuperTrack objective node(s)')
    decide('G1', r, 'fixed', 'template added (rev_..._01)', '; '.join(notes))

json.dump(dict(new=new_ids, new_ovr=NEW_OVR, skipped=skipped, loot=sorted(new_loot), upd={e: upd[e] for e in upd}, kept=kept, qi=qi_fix, questie_plan=questie_plan,
               objective_plan=objective_plan, quest_chests=quest_chests, loot_note=loot_note, warn=new_warn),
          open(OUT + '/plan.json', 'w'), indent=0)
with open(OUT + '/decisions.tsv', 'w', encoding='utf-8', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(decisions[0]), delimiter='\t', quoting=csv.QUOTE_NONE, escapechar=BS)
    w.writeheader()
    for d in decisions:
        w.writerow({k: str(v).replace('\t', ' ') for k, v in d.items()})
S = collections.Counter((d['batch'], d['status']) for d in decisions)
print(dict(S))
print('new templates', len(new_ids), 'types', collections.Counter(NEW[e]['type'] for e in new_ids).most_common())
print('loot ids from exiles', len(new_loot), 'chests by loot note', collections.Counter(v.split(':')[0].split(' (')[0][:40] for v in loot_note.values()).most_common(8))
print('upd entries', len(upd), 'text', len(txt_e), 'data', len(dat_e), 'qi present', len(qi_present))
print('kept fields', sum(len(v) for v in kept.values()), collections.Counter(f for v in kept.values() for f in v).most_common(10))
print('questie plan', len(questie_plan), sum(1 for p in questie_plan if p['nearest'] > 50))
print('objective plan', len(objective_plan), collections.Counter(p['radius'] for p in objective_plan).most_common(10))
print('warns', sum(1 for v in new_warn.values() if v), collections.Counter(x.split(' ')[0] + ' ' + x.split(' ')[1] for v in new_warn.values() for x in v).most_common(10))

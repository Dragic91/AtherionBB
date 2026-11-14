#!/usr/bin/env python3
"""P19.N5r: restore every still-missing creature that the live Bronzebeard (warcraft-reborn) creature cache has
(owner rule 2026-11-14 "don't drop anything, restore everything Ascension had"; level/faction by the owner-approved
P19-N5 inference, owner-confirmed 2026-11-14). Read-only on every input; writes SQL text, scenarios and the done TSV.

Usage: p19_n5r_gen.py decide                       -> $P19N5R/decisions.json + summary
       p19_n5r_gen.py probe <scenario dir>         -> exploratory ground probe (point_ground_gap at every spawn point)
       p19_n5r_gen.py gen <sql dir> <scen dir> <ground.json>

Candidates: refs.json (p19_n5r_refs.py): the P19-N45 open rows, P19-N5i open quest NPCs, P19-N23 open credit targets.
Left out only when the cache has no row for the entry (no identity).

Identity (cache row): name, subname, IconName, type, family, rank, type_flags, KillCredit1/2 (targets that exist),
Health/Mana multipliers, RacialLeader, displays (modelid1-4, all of them: the core keeps a display unknown to the client
with a warning, ObjectMgr.cpp:807), questItem1-6 (items we have).

Level and faction, first basis that gives a value wins (each value carries its basis; everything but N45's own named
sources is INFERRED):
  S  a named source P19-N45 already found for one half (Questie / stock same-named / bb_world same-named / base entry)
  Q  P19-N5: the cached quest(s) the creature gives/takes/is the objective of -> level = the quest level band
     (QuestLevel, MinLevel where QuestLevel <= 0; most common, ties the lower); faction of a giver/ender = the majority
     of the town NPCs within 60 yd of the client turn-in marker (exactly the P19-N5i rule); faction of a kill objective
     = the majority hostile faction of same-type creatures spawned within 60 yd of the quest's objective node
  K  kill-credit neighbours: the creatures of ours whose cache KillCredit points at it (level = their min..max,
     faction = their majority)
  P  spawn neighbours: same-type creatures spawned within 60 yd of a position source of its own (exiles-db spawn,
     turn-in or objective node), else within 150 yd
  M  same-model neighbours: our templates showing one of its cached displays, same creature type
  N  name-pattern neighbours: our templates of the same type sharing its most specific name word (>= 4 letters)
  I  id-block neighbours: our templates of the same type within +-5 entry ids
  D  documented default (no evidence at all): level 1 for critters/not-specified/totems/companions/trigger names, 63 for
     a rank-3 boss, else 60 (the realm cap); faction 35 for a quest giver/ender (P19-N5b) or type 0, else the most common
     faction of the stock 3.3.5 creature_template rows of the same type
Neighbour sets ignore triggers ([DND]/Bunny/Trigger/Invisible, flags_extra 128, unit_flags NOT_SELECTABLE), the
CoA placeholder (level 1 + faction 35 with no type) and other candidates. A value = the most common (minlevel,
maxlevel) pair / faction, ties the lower.
Spawns: only at a position source: the exiles-db creature_spawn rows of the same id and name (SECONDARY, map 0/1 only),
and for a quest giver/ender the client turn-in marker (P19-N5i). Z = map ground (point_ground_gap probe). No spawn when
no cached display is in the client (it would stand invisible), or when a same-named creature of ours already stands
within 30 yd (the live NPC is ours under another id).
"""
import sys
import os
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
os.environ.setdefault('P19N45_DB', '/home/bronzebeard/p19n5r/db/')
from p19_n45_common import *  # noqa

WORK5 = os.environ.get('P19N5R', '/home/bronzebeard/p19n5r')
REFS = json.load(open(WORK5 + '/refs.json'))['out']
SEL = json.load(open('/home/bronzebeard/p19n45/select.json'))
CC = cache('creaturecache')
QC = cache('questcache')
DISP = display_ids()
NODES = quest_nodes()
ct = {r['entry']: r for r in rd('creature_template')}
CT_COLS = cols('creature_template')
qt = {r['ID']: r for r in rd('quest_template')}
items = {r['entry'] for r in rd('item_template')}
event_guids = {r['guid'] for r in rd('game_event_creature')}
ctm = collections.defaultdict(list)
by_disp = collections.defaultdict(set)
for r in rd('creature_template_model'):
    ctm[r['CreatureID']].append(r['CreatureDisplayID'])
    by_disp[r['CreatureDisplayID']].add(r['CreatureID'])
GRID = collections.defaultdict(list)
for r in rd('creature'):
    m, x, y, z = int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z'])
    GRID[(m, int(x // 100), int(y // 100))].append((x, y, z, r['id'], r['guid']))
FT = {i[0]: dict(group=i[3], friend=i[4], enemy=i[5]) for i, _ in dbc('FactionTemplate.dbc')[0]}
TRIGGER = re.compile(r'\[DND\]|Bunny|Trigger|Invisible|Dummy|Credit|Visual|Marker|Stalker', re.I)
CAND = {e for e, o in REFS.items() if o['in_cache']}
SRC_EXS = 'ascension-data supplemental/exiles-db-export 2026-09-13 tables/creature_spawn.csv.gz (CoA, SECONDARY)'
EXN = {r['id']: r['name'] for r in exiles('creature')}
AREA_PARENT = {i[0]: i[2] for i, _ in dbc('AreaTable.dbc')[0]}
WMA = {}
for i, fl in dbc('WorldMapArea.dbc')[0]:
    if i[2] not in (0, 0xFFFFFFFF):
        WMA.setdefault(i[2], dict(map=i[1], left=fl[4], right=fl[5], top=fl[6], bottom=fl[7]))


def pct_to_world(area, px, py):
    """exiles-db zone percent -> (map, x, y) through the client WorldMapArea.dbc bounds of the area's zone (AreaTable parent);
    checked against the 100k exiles rows that carry both: 99.5 % within 10 yd."""
    a = int(area)
    while a not in WMA and AREA_PARENT.get(a):
        a = AREA_PARENT[a]
    w = WMA.get(a)
    if not w:
        return None
    return w['map'], w['top'] - (w['top'] - w['bottom']) * py / 100.0, w['left'] - (w['left'] - w['right']) * px / 100.0


EXSP = collections.defaultdict(list)
for r in exiles('creature_spawn'):
    if r['entry'] not in CAND or r['map_id'] not in ('0', '1') or norm_name(EXN.get(r['entry'], '')) != norm_name(CC[r['entry']]['name']):
        continue
    if r['x'] and r['y'] and r['z']:
        EXSP[r['entry']].append(dict(guid=r['guid'], map=int(r['map_id']), x=float(r['x']), y=float(r['y']), z=float(r['z']),
                                     zone=r['zone_id'], area=r['area_id'], pct=None))
    elif r['zone_x_pct'] and r['area_id']:
        w = pct_to_world(r['area_id'], float(r['zone_x_pct']), float(r['zone_y_pct']))
        if w and w[0] == int(r['map_id']):
            EXSP[r['entry']].append(dict(guid=r['guid'], map=w[0], x=w[1], y=w[2], z=None, zone=r['zone_id'], area=r['area_id'],
                                         pct=(r['zone_x_pct'], r['zone_y_pct'])))
GUID0, GUID1 = 12330001, 12339999
STOP = {'the', 'of', 'and', 'elder', 'young', 'greater', 'lesser', 'captain', 'lord', 'lady', 'master', 'king', 'queen', 'chief',
        'high', 'great', 'giant', 'small', 'large', 'ancient', 'corrupted', 'enraged', 'spirit', 'shade', 'ghost', 'summoned',
        'servant', 'minion', 'guard', 'guardian', 'soldier', 'warrior', 'mage', 'priest', 'shaman', 'hunter', 'scout', 'brute',
        'elite', 'champion', 'apprentice', 'acolyte', 'cultist', 'image', 'mirror', 'totem', 'baby', 'with', 'from'}


def is_trigger(t):
    return bool(TRIGGER.search(t['name']) or int(t['flags_extra']) & 128 or int(t['unit_flags']) & 0x02000000)


def usable(t):
    return not is_trigger(t) and not (t['minlevel'] == '1' and t['faction'] == '35' and t['type'] == '0') and int(t['maxlevel']) <= 63


def hostile_to_players(ftid):
    f = FT.get(int(ftid))
    if not f:
        return True
    return bool(f['enemy'] & 1) or (f['enemy'] & 6) == 6


def near(m, x, y, z, rad):
    out = []
    for gx in range(int(x // 100) - 2, int(x // 100) + 3):
        for gy in range(int(y // 100) - 2, int(y // 100) + 3):
            for (a, b, c, e, g) in GRID.get((m, gx, gy), ()):
                d = math.dist((x, y), (a, b)) if z is None else math.dist((x, y, z), (a, b, c))
                if d <= rad and e in ct:
                    out.append((d, e, g))
    return sorted(out)


def pick(vals):
    """most common value, ties the lower; vals = list of hashables."""
    c = collections.Counter(vals)
    return sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0], c


def qlevel(q):
    c = QC[q]
    ql, ml = int(n(c['QuestLevel'])), int(n(c['MinLevel']))
    return (ql, 'QuestLevel') if ql > 0 else (ml, f'MinLevel (QuestLevel {ql})')


# cached quests that name each candidate
GIVES = collections.defaultdict(set)  # giver/ender: SEL named_by (texts) + exiles quest starts/ends of the same id
for e in CAND:
    for q in (SEL.get(e) or {}).get('named_by', []):
        GIVES[e].add(q)
EX_QS = collections.defaultdict(set)
for t in ('creature_quest_starts', 'creature_quest_ends'):
    for r in exiles(t):
        if r['id'] in CAND and r['quest_id'] in QC:
            EX_QS[r['id']].add(r['quest_id'])
CQE = collections.defaultdict(set)
for r in rd('creature_questender'):
    CQE[r['quest']].add(r['id'])
OBJ = collections.defaultdict(list)
for q, c in QC.items():
    for i in range(1, 5):
        v = int(n(c[f'RequiredNpcOrGo{i}'])) & 0xFFFFFFFF
        if v and not v & 0x80000000 and str(v) in CAND:
            OBJ[str(v)].append((q, i))
QST_SLOTS = {}
_st = {i[0]: (i[1], fl[2], fl[3], fl[4]) for i, fl in dbc('SuperTrack.dbc')[0]}
for i, _ in dbc('QuestSuperTrack.dbc')[0]:
    QST_SLOTS[str(i[1])] = [[_st[v] for v in i[2 + 20 * k:22 + 20 * k] if v and v in _st] for k in range(4)]
KILL_RE = re.compile(r'\b(slay|slain|kill|killed|destroy|defeat|wanted|bounty|eliminate|hunt down)\b', re.I)
KC_FROM = collections.defaultdict(set)
for e, c in CC.items():
    if e in ct:
        for k in ('KillCredit1', 'KillCredit2'):
            if n(c[k]) in REFS and n(c[k]) != e:
                KC_FROM[n(c[k])].add(e)
_sf = collections.defaultdict(collections.Counter)
for _r in stock_templates().values():
    _sf[n(_r['type'])][int(_r['faction'])] += 1
STOCK_FAC = collections.defaultdict(lambda: (35, 0, 0))
for _t, _c in _sf.items():
    (_v, _k), = sorted(_c.items(), key=lambda kv: (-kv[1], kv[0]))[:1]
    STOCK_FAC[_t] = (_v, _k, sum(_c.values()))
WORDS = collections.defaultdict(set)
for e, t in ct.items():
    for w in set(re.findall(r"[A-Za-z']{4,}", t['name'].lower())):
        WORDS[(w, t['type'])].add(e)


def lvl_of(es):
    return pick([(int(ct[e]['minlevel']), int(ct[e]['maxlevel'])) for e in es])


def fac_of(es):
    return pick([int(ct[e]['faction']) for e in es])


def town(m, x, y, z):
    ok = []
    for d, e, g in near(m, x, y, z, 60.0):
        t = ct[e]
        if is_trigger(t) or g in event_guids or not (t['type'] == '7' or t['npcflag'] != '0') or hostile_to_players(t['faction']):
            continue
        ok.append(e)
    return ok


def neighbours_at(pts, typ, rad):
    es = []
    for (m, x, y, z) in pts:
        for d, e, g in near(m, x, y, z, rad):
            t = ct[e]
            if e not in CAND and t['type'] == typ and usable(t) and g not in event_guids:
                es.append(e)
    return es


def seed_z(p):
    """probe start height: the z of our nearest spawn within 60 yd (2D) + 5, else 600 (open terrain from above)."""
    if p.get('z') is not None:
        return p['z']
    best = None
    for gx in range(int(p['x'] // 100) - 1, int(p['x'] // 100) + 2):
        for gy in range(int(p['y'] // 100) - 1, int(p['y'] // 100) + 2):
            for (a, b, c, e2, g) in GRID.get((p['map'], gx, gy), ()):
                d = math.dist((p['x'], p['y']), (a, b))
                if d <= 60 and (best is None or d < best[0]):
                    best = (d, c)
    return round(best[1] + 5, 2) if best else 600.0


def decide_one(e):
    c = CC[e]
    typ, rank = n(c['type']), int(n(c['rank']))
    s = SEL.get(e) or {}
    src = s.get('src') or {}
    rec = dict(entry=e, name=c['name'], cache_row=c['_row'], type=typ, rank=rank, origin=REFS[e]['cand']['origin'],
               tier=REFS[e]['tier'], refs=REFS[e]['refs'][:6])
    ms = [n(c[f'modelid{i}']) for i in range(1, 5) if n(c[f'modelid{i}']) != '0']
    rec['models'], rec['models_ok'] = ms, [m for m in ms if int(m) in DISP]
    L = F = None
    # S: N45's named sources
    if 'level' in src:
        (lo, hi), why = src['level']
        if hi <= 63:
            L = ((lo, hi), 'S', why)
        else:
            rec['level_note'] = f'N45 level source {why} gives {lo}-{hi} (above 63, not used)'
    if 'faction' in src:
        F = (src['faction'][0], 'S', src['faction'][1])
    gives = sorted(q for q in GIVES[e] | EX_QS[e] if not (q in qt and CQE.get(q)))  # our quest already has its ender: not this NPC
    gives = sorted(gives, key=int)
    objs = OBJ.get(e, [])
    rec['gives'], rec['objective_of'] = gives, objs
    # Q: P19-N5
    qs = gives + [q for q, _ in objs]
    if qs and not L:
        lv = [(qlevel(q)[0], q) for q in qs if qlevel(q)[0] > 0]
        if lv:
            v, cnt = pick([a for a, _ in lv])
            used = [q for a, q in lv if a == v]
            L = ((v, v), 'Q', 'P19-N5 quest level band: ' + '; '.join(f'quest {q} {qlevel(q)[1]} {v} (questcache row {QC[q]["_row"]})' for q in used[:3]))
    marker = None
    for q in gives:
        nd = NODES.get(q)
        if nd and nd[1]:
            marker = (q, nd[0], nd[1])
            break
    rec['marker'] = marker
    if marker and not F:
        tn = town(*marker[2])
        if tn:
            v, cnt = pick([int(ct[x]['faction']) for x in tn])
            F = (v, 'Q', f'P19-N5 majority of {len(tn)} town NPCs within 60 yd of turn-in node {marker[1]} (quest {marker[0]}): '
                 + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(4)))
    obj_pts = []
    for q, i in objs:
        for (m, x, y, z, *_r) in [tuple(p) + () for p in QST_SLOTS.get(q, [[]] * 4)[i - 1]]:
            obj_pts.append((q, (m, x, y, z)))
    if obj_pts and not F:
        es = [x for x in neighbours_at([p for _, p in obj_pts], typ, 60.0) if hostile_to_players(ct[x]['faction'])]
        if es:
            v, cnt = fac_of(es)
            F = (v, 'Q', f'P19-N5 kill objective of quest {obj_pts[0][0]}: majority hostile faction of {len(es)} same-type spawns within 60 yd of '
                 f'its objective node(s): ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # K: kill-credit neighbours
    kf = sorted(KC_FROM.get(e, ()), key=int)
    if kf:
        if not L:
            lo, hi = min(int(ct[x]['minlevel']) for x in kf), max(int(ct[x]['maxlevel']) for x in kf)
            L = ((lo, hi), 'K', f'kill-credit neighbours: min..max level of {len(kf)} creature(s) whose cache KillCredit names it ({",".join(kf[:6])})')
        if not F:
            v, cnt = fac_of(kf)
            F = (v, 'K', f'kill-credit neighbours: majority faction of {",".join(kf[:6])}: ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # P: spawn neighbours
    pts = [(p['map'], p['x'], p['y'], p['z']) for p in EXSP.get(e, [])] + ([marker[2]] if marker else []) + [p for _, p in obj_pts]
    rec['exiles_spawns'] = EXSP.get(e, [])
    for rad in (60.0, 150.0):
        if L and F:
            break
        es = neighbours_at(pts, typ, rad) if pts else []
        if es:
            if not L:
                v, cnt = lvl_of(es)
                L = (v, 'P', f'spawn neighbours: most common level of {len(es)} same-type spawns within {rad:.0f} yd of its position source(s)')
            if not F:
                v, cnt = fac_of(es)
                F = (v, 'P', f'spawn neighbours: majority faction of {len(es)} same-type spawns within {rad:.0f} yd: '
                     + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # M: same-model neighbours
    if not (L and F):
        es = sorted({x for m in ms for x in by_disp.get(m, ()) if x not in CAND and x != e and ct[x]['type'] == typ and usable(ct[x])}, key=int)
        if es:
            if not L:
                v, cnt = lvl_of(es)
                L = (v, 'M', f'same-model neighbours: most common level of {len(es)} template(s) with its display ({",".join(es[:5])})')
            if not F:
                v, cnt = fac_of(es)
                F = (v, 'M', f'same-model neighbours ({",".join(es[:5])}): ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # N: name-pattern neighbours
    if not (L and F):
        best = None
        for w in sorted(set(re.findall(r"[A-Za-z']{4,}", c["name"].lower())) - STOP):  # sorted: deterministic ties
            es = {x for x in WORDS.get((w, typ), ()) if x not in CAND and usable(ct[x])}
            if es and (best is None or len(es) < len(best[1])):
                best = (w, es)
        if best:
            es = sorted(best[1], key=int)
            if not L:
                v, cnt = lvl_of(es)
                L = (v, 'N', f'name-pattern neighbours: most common level of {len(es)} same-type template(s) named "{best[0]}" ({",".join(es[:5])})')
            if not F:
                v, cnt = fac_of(es)
                F = (v, 'N', f'name-pattern neighbours "{best[0]}" ({",".join(es[:5])}): ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # I: id-block neighbours
    if not (L and F):
        es = [str(x) for x in range(int(e) - 5, int(e) + 6) if str(x) in ct and str(x) not in CAND and ct[str(x)]['type'] == typ and usable(ct[str(x)])]
        if es:
            if not L:
                v, cnt = lvl_of(es)
                L = (v, 'I', f'id-block neighbours: most common level of same-type template(s) {",".join(es)}')
            if not F:
                v, cnt = fac_of(es)
                F = (v, 'I', f'id-block neighbours {",".join(es)}: ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    # D: documented defaults
    trig = bool(TRIGGER.search(c['name']))
    if not L:
        if typ in ('8', '10', '11', '12', '13') or trig:
            L = ((1, 1), 'D', f'default: level 1 for a type {typ} creature (critter/not specified/totem/companion/trigger)')
        elif rank == 3:
            L = ((63, 63), 'D', 'default: level 63 (boss, rank 3) - no evidence')
        else:
            L = ((60, 60), 'D', 'default: level 60 (the realm cap) - no evidence')
    if not F and typ == '0':
        F = (35, 'D', 'default: faction 35 (friendly to all) for creature type 0 (none given; the stock type-0 majority 12 is Stormwind)')
    if not F:
        v, k, tot = STOCK_FAC[typ]
        F = (v, 'D', f'default: faction {v}, the most common faction of the {tot} stock 3.3.5 creature_template rows of type {typ} ({k} of them)')
    if int(F[0]) not in FT:
        F = (35, 'D', f'default 35: the found faction {F[0]} is not in FactionTemplate.dbc ({F[2][:100]})')
    if gives and F[1] not in ('S', 'Q'):  # owner decision P19-N5r-b (2026-11-14): faction 35 for such quest givers
        rec['faction_note'] = f'neighbour faction {F[0]} ({F[1]}: {F[2][:120]}) not used for a quest giver/ender'
        F = (35, 'D', 'owner decision P19-N5r-b: faction 35 (friendly to all) for a quest giver/ender whose turn-in marker has no town NPC')
    kills = [q for q, _ in objs if KILL_RE.search((QC[q].get('Objectives') or '') + ' ' + QC[q]['Title'])]
    if kills and not gives and not (FT[int(F[0])]['enemy'] & 7):  # a bounty / slay target must be attackable by some side (P19-REST)
        es = [x for x in neighbours_at([p for _, p in obj_pts] + pts, typ, 150.0) if hostile_to_players(ct[x]['faction'])]
        if es:
            v, cnt = fac_of(es)
            F2 = (v, 'P', f'kill objective of quest {kills[0]} ("{QC[kills[0]]["Title"]}"): majority hostile faction of {len(es)} same-type spawns within 150 yd')
        else:
            F2 = (14, 'D', f'default: faction 14 (Monster, hostile) for the kill objective of quest {kills[0]} ("{QC[kills[0]]["Title"]}")')
        rec['faction_note'] = f'{F[0]} ({F[1]}) is hostile to neither side, but the creature is a kill objective: not used'
        F = F2
    rec['level'], rec['level_basis'], rec['level_src'] = L
    rec['faction'], rec['faction_basis'], rec['faction_src'] = F
    rec['npcflag'] = 2 if (gives and marker) else 0
    # spawns
    sp = []
    if rec['models_ok']:
        for p in EXSP.get(e, []):
            same = [x for d, x, g in near(p['map'], p['x'], p['y'], p['z'], 30.0) if norm_name(ct[x]['name']) == norm_name(c['name'])]
            if same:
                rec.setdefault('spawn_skipped', []).append(f'exiles guid {p["guid"]}: same-named {same[0]} of ours within 30 yd')
                continue
            how = f'zone {p["pct"][0]}/{p["pct"][1]} % of area {p["area"]} via WorldMapArea.dbc' if p['pct'] else f'x/y/z (zone {p["zone"]}, area {p["area"]})'
            sp.append(dict(kind='exiles', src=f'{SRC_EXS} guid {p["guid"]}: {how}', map=p['map'], x=p['x'], y=p['y'], z=p['z'], seed=seed_z(p)))
        if marker and not sp:
            m, x, y, z = marker[2]
            same = [x2 for d, x2, g in near(m, x, y, z, 30.0) if norm_name(ct[x2]['name']) == norm_name(c['name'])]
            if same:
                rec.setdefault('spawn_skipped', []).append(f'turn-in node {marker[1]}: same-named {same[0]} of ours within 30 yd')
            else:
                sp.append(dict(kind='marker', src=f'client QuestSuperTrack.dbc turn-in node {marker[1]} of quest {marker[0]}', map=m, x=x, y=y, z=z, seed=z))
    elif EXSP.get(e) or marker:
        rec['spawn_skipped'] = ['no cached display is in the client CreatureDisplayInfo.dbc: a spawn would stand invisible']
    if rec['origin'] == 'N45-gated':  # phase-gated (D-024 stage 5): template only
        if sp:
            rec['spawn_skipped'] = [f'phase-gated BWL/AQ/Naxxramas creature (D-024 stage 5): template only, {len(sp)} position(s) not used']
        sp = []
    rec['spawns'] = sp
    return rec


DUMMY_DISPLAY = '11686'  # the invisible trigger display 1,197 of our templates use (e.g. 2334)


def decide_dummy(e):
    """Kill-credit target that no cache holds (P19-N23 open credit rows). Owner 2026-11-14: a neutral credit dummy."""
    kf = sorted(KC_FROM.get(e, ()), key=int)
    rec = dict(entry=e, name=f'Kill Credit {e}', cache_row='', type='10', rank=0, origin='N23-dummy', tier=REFS[e]['tier'],
               refs=REFS[e]['refs'][:6], models=[DUMMY_DISPLAY], models_ok=[DUMMY_DISPLAY], gives=[], objective_of=[], marker=None,
               exiles_spawns=[], spawns=[], npcflag=0, dummy=True)
    if kf:
        lo, hi = min(int(ct[x]['minlevel']) for x in kf), max(int(ct[x]['maxlevel']) for x in kf)
        v, cnt = fac_of(kf)
        rec.update(level=(lo, hi), level_basis='K', faction=v, faction_basis='K',
                   level_src=f'kill-credit neighbours: min..max level of the {len(kf)} creature(s) whose cache KillCredit names it ({",".join(kf[:6])})',
                   faction_src=f'kill-credit neighbours ({",".join(kf[:6])}): ' + ', '.join(f'{f} x{k}' for f, k in cnt.most_common(3)))
    else:
        rec.update(level=(1, 1), level_basis='D', faction=35, faction_basis='D', level_src='default 1 (credit dummy)', faction_src='default 35 (credit dummy)')
    return rec


def decide():
    res = {}
    for e in sorted(CAND, key=int):
        res[e] = decide_one(e)
    for e in sorted(REFS, key=int):
        if not REFS[e]['in_cache'] and REFS[e]['cand']['origin'] == 'N23':
            res[e] = decide_dummy(e)
    return res


def summary(res):
    S = collections.Counter()
    for r in res.values():
        S['level ' + r['level_basis']] += 1
        S['faction ' + r['faction_basis']] += 1
        S['spawned entries'] += bool(r['spawns'])
        S['spawn rows'] += len(r['spawns'])
        S['models_ok' if r['models_ok'] else 'display missing'] += 1
    for k in sorted(S):
        print(k, S[k])
    print('not in cache (left out):', sorted((e for e, o in REFS.items() if not o['in_cache']), key=int)[:80])


if __name__ == '__main__' and sys.argv[1] == 'decide':
    res = decide()
    json.dump(res, open(WORK5 + '/decisions.json', 'w'), indent=0)
    summary(res)

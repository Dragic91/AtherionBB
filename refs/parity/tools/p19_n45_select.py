#!/usr/bin/env python3
"""P19.N4/N5 selection: every in-scope creature the live Bronzebeard creature cache (or Questie) has and our DB lacks ->
decision + named source for each value. Writes $P19N45/select.json and prints a summary. Read-only on all inputs.

Level/faction sources, in order (brief): Questie-X Bronzebeard; the base entry of a difficulty variant ("X (n)" =
base + n*100000, same NPC); a same-named stock 3.3.5 NPC (ACDB base dump, all same-named rows must agree); the CoA
exiles-db creature row of the same id and name (Ascension-custom ids only, SECONDARY; its level 1 and faction 0 mean
"unknown" there and are not used). Positions: Questie points; the client's QuestSuperTrack turn-in node of a cached
quest whose completion/objective text names the NPC; the objective node of a single-target objective.
"""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_n45_common import *  # noqa

CC = cache('creaturecache')
QC = cache('questcache')
QN, QN_L = questie_npcs()
ct = {r['entry']: r for r in rd('creature_template')}
CT_BY_NAME = collections.defaultdict(list)
for _r in ct.values():
    CT_BY_NAME[norm_name(_r['name'])].append(_r)
ctm = collections.defaultdict(list)
for r in rd('creature_template_model'):
    ctm[r['CreatureID']].append(r['CreatureDisplayID'])
spawned = collections.defaultdict(list)
for r in rd('creature'):
    spawned[r['id']].append((int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z']), r['guid']))
qt = {r['ID']: r for r in rd('quest_template')}
cqs = collections.defaultdict(set)
for r in rd('creature_queststarter'):
    cqs[r['quest']].add(r['id'])
cqe = collections.defaultdict(set)
for r in rd('creature_questender'):
    cqe[r['quest']].add(r['id'])
STOCK = stock_templates()
STOCK_BY_NAME = collections.defaultdict(list)
for e, r in STOCK.items():
    STOCK_BY_NAME[norm_name(r['name'])].append(r)
_, STOCK_CMAP = None, collections.defaultdict(set)
for v in sql_rows(ACDB + '/creature.sql'):  # guid, id1, id2, id3, map, ...
    STOCK_CMAP[v[1]].add(int(v[4]))
MAP_EXP = {i[0]: i[63] for i, _ in dbc('Map.dbc')[0]}  # Map.dbc expansion (parity.py map_scope)
# creature ids the BWL / AQ / Naxxramas scripts name (core script folders + the CoA raid-difficulty boss files)
CORE = '/home/bronzebeard/bb-runtime/wt/p19-n45/'
LATER_SCRIPT_IDS = {}
_dirs = ['src/server/scripts/Kalimdor/RuinsOfAhnQiraj', 'src/server/scripts/Kalimdor/TempleOfAhnQiraj',
         'src/server/scripts/EasternKingdoms/BlackrockMountain/BlackwingLair']
_files = [os.path.join(CORE + d, f) for d in _dirs for f in os.listdir(CORE + d)]
_mod = CORE + 'modules/mod-coa-raid-difficulty/src/'
_files += [_mod + f for f in os.listdir(_mod) if re.match(r'boss_(cthun|ouro|huhuran|sartura|skeram|twinemperors|buru|kurinnaxx|moam|'
                                                           r'ossirian|rajaxx|broodlord|bwl_drakes|chromaggus|nefarian|razorgore|vaelastrasz)', f)]
for _f in _files:
    for _m in re.finditer(r'\b(?:NPC|BOSS|CREATURE|ENTRY|MOB)_\w+\s*=\s*(\d{4,7})', open(_f, encoding='utf-8', errors='replace').read()):
        LATER_SCRIPT_IDS.setdefault(int(_m.group(1)) % 100000, os.path.basename(_f))
EX = {r['id']: r for r in exiles('creature')}
EXD = {}
for r in exiles('creature_difficulty'):
    for k in ('difficulty_1', 'difficulty_2', 'difficulty_3'):
        if r[k] and r[k] != '0':
            EXD[r[k]] = (r['entry'], k[-1])
DISP = display_ids()
NODES = quest_nodes()

# templates other pending SQL of this branch already adds (q01 Sakari/Erethina etc.)
PENDING = '/home/bronzebeard/bb-runtime/wt/p19-n45/data/sql/updates/pending_db_world/'
pending_ct = set()
for f in sorted(os.listdir(PENDING)):
    t = open(PENDING + f, encoding='utf-8', errors='replace').read()
    for m in re.finditer(r"DELETE FROM `creature_template` WHERE `entry` (?:= (\d+)|IN \(([\d, ]+)\))", t):
        for x in (m.group(1) or m.group(2)).replace(' ', '').split(','):
            pending_ct.add(x)

LATER = re.compile(r"Blackwing|Ahn'Qiraj|Naxxramas|Nefarian|Nefarius|C'Thun|Kel'Thuzad|Qiraji|Vaelastrasz|Ossirian", re.I)
LATER_SUB = re.compile(r"^(BWL|BWLS|AQ|AQR|AQ20|AQ40|Naxx\d*)$", re.I)
LATER_MAPS = {469, 509, 531, 533}
VARIANT = re.compile(r'^(.*?) \((\d)\)$')

rows = [r for r in csv.DictReader(open(PARITY + '/P19-creatures.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE)
        if r['kind'] == 'missing' and r['scope'] == 'ok']

# cached quests by the NPC name their texts name (turn-in / talk-to)
NAME_RE = re.compile(r"(?:Return to|Speak (?:with|to)|Report (?:back )?to|Find|Talk to|Bring [^.]*? to|Deliver [^.]*? to) "
                     r"((?:[A-Z][\w'\-\.]*|of|the|von|de|van)(?: (?:[A-Z][\w'\-\.]*|of|the|von|de|van))*)")
quests_naming = collections.defaultdict(list)
for q, c in QC.items():
    for fld in ('CompletedText', 'Objectives'):
        for m in NAME_RE.finditer(c.get(fld) or ''):
            nm = m.group(1).strip()
            for cut in range(nm.count(' ') + 1):  # "Kwexle Niftcoil at Lake" -> try prefixes
                quests_naming[norm_name(' '.join(nm.split(' ')[:cut + 1]))].append((q, fld))
# objective targets
obj_of = collections.defaultdict(list)
for q, c in QC.items():
    for i in range(1, 5):
        v = int(n(c[f'RequiredNpcOrGo{i}'])) & 0xFFFFFFFF
        if v and not v & 0x80000000:
            obj_of[str(v)].append((q, i, int(n(c[f'RequiredNpcOrGoCount{i}']))))
kc_of = collections.defaultdict(set)
for e, c in CC.items():
    for k in ('KillCredit1', 'KillCredit2'):
        if n(c[k]) not in ('0', e):
            kc_of[n(c[k])].add(e)


def scope_of(e, c, base):
    nm, sub = c['name'], c.get('subname') or ''
    if LATER.search(nm) or LATER.search(sub) or LATER_SUB.match(sub.strip()):
        return 'phase', 'name/subname names BWL/AQ/Naxxramas content'
    g = int(e) % 100000 if int(e) >= 100000 else int(e)
    if g in GROUP_LATER:
        return 'phase', GROUP_LATER[g]
    ln = later_name(nm)
    if ln:
        return 'phase', f'stock NPC "{ln}" spawns only in BWL/AQ/Naxxramas'
    maps = set(STOCK_CMAP.get(e, ())) | {s[0] for s in spawned.get(e, ())}
    if base:
        maps |= set(STOCK_CMAP.get(base, ())) | {s[0] for s in spawned.get(base, ())}
    if maps and maps <= LATER_MAPS:
        return 'phase', f'base/own spawns only on maps {sorted(maps)} (BWL/AQ/Naxxramas)'
    if g in LATER_SCRIPT_IDS:
        return 'phase', f'id {g} is named by the BWL/AQ/Naxxramas script {LATER_SCRIPT_IDS[g]}'
    if maps and all(m in (530, 571) or (MAP_EXP.get(m, 0) >= 1 and m < 800) for m in maps):
        return 'classic', f'base/own spawns only on TBC/WotLK maps {sorted(maps)}'
    return 'ok', ''


# phase-gated names: every creature name the stock DB spawns only on BWL/AQ/Naxxramas maps
LATER_NAMES = set()
_maps_by_name = collections.defaultdict(set)
for _e, _s in STOCK.items():
    if STOCK_CMAP.get(_e):
        _maps_by_name[norm_name(_s['name'])] |= STOCK_CMAP[_e]
for _nm, _ms in _maps_by_name.items():
    if _ms and _ms <= LATER_MAPS and len(_nm) >= 4:
        LATER_NAMES.add(_nm)
for _e, _s in STOCK.items():  # summoned BWL/AQ creatures (no stock spawn) that those scripts name
    if int(_e) in LATER_SCRIPT_IDS and len(norm_name(_s['name'])) >= 4:
        LATER_NAMES.add(norm_name(_s['name']))
GROUP_LATER = {}
for _e, _c in CC.items():
    _g = int(_e) % 100000 if int(_e) >= 100000 else int(_e)
    if LATER_SUB.match((_c.get('subname') or '').strip()) or LATER.search(_c['name']) or LATER.search(_c.get('subname') or ''):
        GROUP_LATER.setdefault(_g, f"variant group {_g}: {_e} {_c['name']} / {_c.get('subname')}")


def later_name(nm):
    base = norm_name(VARIANT.match(nm).group(1) if VARIANT.match(nm) else nm)
    for cand in (base, re.sub(r'^greater ', '', base)):
        if cand in LATER_NAMES:
            return cand
    for ln in LATER_NAMES:
        if len(ln) >= 7 and re.search(r'\b' + re.escape(ln) + r'\b', base):
            return ln
    return None


out = {}
for r in rows:
    e = r['id']
    c = CC.get(e)
    rec = dict(id=e, tsv_row=r, batch=None)
    q = QN.get(int(e))
    if not c:  # Questie-only NPC (not in the cache)
        rec.update(batch='N5b', name=r['name'], cache=None)
    else:
        only = c['_modes'] == 'warcraft-reborn'
        rec['batch'] = 'N4' if only else ('N5a' if int(n(c['rank'])) > 0 else 'N5b')
        rec['name'] = c['name']
        rec['cache'] = {k: c[k] for k in c if not k.startswith('_')}
        rec['cache_row'] = c['_row']
    rec['present_now'] = e in ct or e in pending_ct
    # difficulty variant / base entry
    base = None
    m = VARIANT.match(rec['name'] or '')
    ie = int(e)
    if ie >= 100000 and str(ie % 100000) in ct:
        b = ct[str(ie % 100000)]
        bn = norm_name(b['name'])
        if norm_name(m.group(1) if m else rec['name']) == bn:
            base = str(ie % 100000)
    if e in EXD:
        rec['exiles_difficulty_of'] = EXD[e]
    rec['base'] = base
    if base:
        b = ct[base]
        rec['base_difficulty_entries'] = [b['difficulty_entry_1'], b['difficulty_entry_2'], b['difficulty_entry_3']]
    sc, why = scope_of(e, c or {'name': rec['name']}, base)
    rec['scope'], rec['scope_why'] = sc, why
    # ---- level / faction sources
    src = {}
    if q:
        if isinstance(q.get(4), int) and q.get(4) > 0:
            src['level'] = ((q[4], q.get(5) or q[4]), f'{SRC_QN}:{QN_L[int(e)]}')
        if isinstance(q.get(12), int) and q.get(12) > 0:
            src['faction'] = (q[12], f'{SRC_QN}:{QN_L[int(e)]}')
        if isinstance(q.get(15), int):
            src['npcflag'] = (q[15], f'{SRC_QN}:{QN_L[int(e)]}')
    if base and ('level' not in src or 'faction' not in src):
        b = ct[base]
        src.setdefault('level', ((int(b['minlevel']), int(b['maxlevel'])), f'base entry {base} {b["name"]} (bb_world)'))
        src.setdefault('faction', (int(b['faction']), f'base entry {base} {b["name"]} (bb_world)'))
        src.setdefault('donor', (base, 'base entry'))
    ctype = n((c or {}).get('type')) if c else None
    crank = n((c or {}).get('rank')) if c else None
    same = [s for s in STOCK_BY_NAME.get(norm_name(rec['name']), [])
            if ctype is None or (n(s['type']) == ctype and n(s['rank']) == crank)]
    if STOCK_BY_NAME.get(norm_name(rec['name'])) and not same:
        rec['stock_same_name_rejected'] = 'same-named stock NPC has another creature type or rank: a different creature'
    if same and e not in STOCK:
        lv = {(int(s['minlevel']), int(s['maxlevel'])) for s in same}
        fa = {int(s['faction']) for s in same}
        ids = ','.join(s['entry'] for s in same[:5])
        if len(lv) == 1:
            src.setdefault('level', (lv.pop(), f'stock 3.3.5 same-named NPC {ids} (ACDB creature_template)'))
        else:
            rec['stock_level_ambiguous'] = sorted(lv)
        if len(fa) == 1:
            src.setdefault('faction', (fa.pop(), f'stock 3.3.5 same-named NPC {ids} (ACDB creature_template)'))
        else:
            rec['stock_faction_ambiguous'] = sorted(fa)
        if len(same) == 1 or len({(s['unit_class'], s['npcflag']) for s in same}) == 1:
            src.setdefault('donor', (same[0]['entry'], 'stock same-named NPC'))
    ours = [d for d in CT_BY_NAME.get(norm_name(rec['name']), [])
            if d['entry'] != e and (ctype is None or (n(d['type']) == ctype and n(d['rank']) == crank))]
    if ours and ('level' not in src or 'faction' not in src):
        lv = {(int(d['minlevel']), int(d['maxlevel'])) for d in ours}
        fa = {int(d['faction']) for d in ours}
        ids = ','.join(d['entry'] for d in ours[:5])
        placeholder = lv == {(1, 1)} and fa == {35} or any(h > 63 for _, h in lv)
        if placeholder:
            rec['ours_same_name_placeholder'] = [(d['entry'], d['minlevel'], d['maxlevel'], d['faction']) for d in ours[:6]]
        elif len(lv) == 1 and len(fa) == 1:
            src.setdefault('level', (lv.pop(), f'same-named NPC {ids} in bb_world (existing CoA reconstruction)'))
            src.setdefault('faction', (fa.pop(), f'same-named NPC {ids} in bb_world (existing CoA reconstruction)'))
            src.setdefault('donor', (ours[0]['entry'], 'same-named NPC in bb_world'))
        else:
            rec['ours_same_name_ambiguous'] = [(d['entry'], d['minlevel'], d['maxlevel'], d['faction']) for d in ours[:6]]
    x = EX.get(e)
    if x and e not in STOCK and norm_name(x['name']) == norm_name(rec['name']):
        lo, hi = int(x['min_level'] or 0), int(x['max_level'] or 0)
        if 1 < hi <= 63:
            src.setdefault('level', ((lo, hi), f'{SRC_EX} id {e} SECONDARY'))
        ft = int(x['faction_template_id'] or 0)
        if ft:
            src.setdefault('faction', (ft, f'{SRC_EX} id {e} SECONDARY'))
        rec['exiles_npcflag'] = x['npc_flags']
    elif x:
        rec['exiles_other'] = (x['name'], x['min_level'], x['faction_template_id'])
    rec['src'] = src
    # ---- models
    if c:
        ms = [n(c[f'modelid{i}']) for i in range(1, 5)]
        rec['models'] = [v for v in ms if v != '0']
        rec['models_ok'] = [v for v in rec['models'] if int(v) in DISP]
    else:
        rec['models'], rec['models_ok'] = [], []
    # ---- uses: quests that name it, objectives, kill credit
    rec['named_by'] = sorted({qq for qq, _ in quests_naming.get(norm_name(rec['name']), [])}, key=int)
    rec['objective_of'] = obj_of.get(e, [])
    rec['credit_from'] = sorted(kc_of.get(e, ()), key=int)
    # ---- positions
    pos = []
    if q and isinstance(q.get(7), dict):
        for z, coords in q[7].items():
            for pt in lst(coords):
                p = lst(pt)
                if len(p) >= 2 and isinstance(p[0], (int, float)) and p[0] >= 0:
                    pos.append(dict(kind='questie', zone=z, px=p[0], py=p[1], src=f'{SRC_QN}:{QN_L[int(e)]}'))
    for qq in rec['named_by']:
        nd = NODES.get(qq)
        if nd and nd[1]:
            mm, xx, yy, zz = nd[1]
            pos.append(dict(kind='turnin', quest=qq, node=nd[0], map=mm, x=round(xx, 2), y=round(yy, 2), z=round(zz, 2),
                            enders_db=sorted(cqe.get(qq, ())), in_db=qq in qt))
    for qq, i, cnt in rec['objective_of']:
        nd = NODES.get(qq)
        if nd:
            for nid, (mm, xx, yy, zz) in nd[2]:
                pass
    rec['positions'] = pos
    out[e] = rec

# objective nodes by objective slot (fields 2..21 = objective 1, 22..41 = 2, ...)
rows_qst, _ = dbc('QuestSuperTrack.dbc')
st = {i[0]: (i[1], fl[2], fl[3], fl[4], fl[5]) for i, fl in dbc('SuperTrack.dbc')[0]}
qst_slots = {}
for i, _ in rows_qst:
    qst_slots[str(i[1])] = [[st[v] for v in i[2 + 20 * k:22 + 20 * k] if v and v in st] for k in range(4)]
for e, rec in out.items():
    for qq, i, cnt in rec['objective_of']:
        nodes = qst_slots.get(qq, [[]] * 4)[i - 1]
        for (mm, xx, yy, zz, rad) in nodes:
            rec['positions'].append(dict(kind='objective', quest=qq, slot=i, count=cnt, map=mm, x=round(xx, 2), y=round(yy, 2),
                                         z=round(zz, 2), radius=round(rad, 1), in_db=qq in qt))

json.dump(out, open(WORK + '/select.json', 'w'), indent=0)
S = collections.Counter()
for e, r in out.items():
    k = r['batch']
    S[(k, 'all')] += 1
    if r['present_now']:
        S[(k, 'present_now')] += 1; continue
    S[(k, 'scope_' + r['scope'])] += 1
    if r['scope'] != 'ok':
        continue
    has = 'level' in r['src'] and 'faction' in r['src']
    S[(k, 'lvl+fac' if has else ('lvl_only' if 'level' in r['src'] else ('fac_only' if 'faction' in r['src'] else 'no_src')))] += 1
    if has:
        S[(k, 'lvl:' + r['src']['level'][1].split(' ')[0])] += 1
        S[(k, 'models_ok' if r['models_ok'] else 'no_valid_model')] += 1
        if r['positions']:
            S[(k, 'has_pos')] += 1
for k in sorted(S):
    print(k, S[k])

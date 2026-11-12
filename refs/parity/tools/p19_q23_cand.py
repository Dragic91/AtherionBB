"""Pick one takeable quest per zone of the P19.Q2/Q3 fixed set for the in-game scenarios (post-fix view of the DB)."""
import sys
sys.path.insert(0, "/mnt/e/Bronzebeard/repo/refs/parity/tools")
from p19_q23_common import *

sel = json.load(open('/home/bronzebeard/p19q23/sel.json'))
QC = qcache()
qt = {r['ID']: r for r in rd('quest_template')}
qta = {r['ID']: r for r in rd('quest_template_addon')}
ct = {r['entry']: r for r in rd('creature_template')}
MAPT = {i[0]: i[2] for i, _ in dbc('Map.dbc')}
FT = {i[0]: i for i, _ in dbc('FactionTemplate.dbc')}
AREA = {i[0]: (i[1], i[2], i[11]) for i, _ in dbc('AreaTable.dbc')}
spawn = collections.defaultdict(list)
for r in rd('creature'):
    spawn[r['id']].append((r['guid'], int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z'])))
spawn['1748'].append(('12192001', 0, -8442.95, 331.74, 122.58))
spawn['2425'].append(('12192002', 0, 1305.28, 320.40, -60.08))
cqs, cqe = collections.defaultdict(set), collections.defaultdict(set)
for r in rd('creature_queststarter'):
    cqs[r['quest']].add(r['id'])
for r in rd('creature_questender'):
    cqe[r['quest']].add(r['id'])
for line in open('/home/bronzebeard/p19q23/sql_02.sql'):
    m = re.match(r"INSERT INTO `creature_quest(starter|ender)` \(`id`, `quest`\) VALUES \((\d+), (\d+)\)", line)
    if m:
        (cqs if m.group(1) == 'starter' else cqe)[m.group(3)].add(m.group(2))
it = {r['entry']: r for r in rd('item_template')}


def side(entry):
    f = FT.get(int(ct[entry]['faction']))
    if not f:
        return None
    our, friend, hostile = f[3], f[4], f[5]
    a = not (hostile & 2) and ((friend & 2) or (our & 2) or not (hostile & 2))
    h = not (hostile & 4) and ((friend & 4) or (our & 4) or not (hostile & 4))
    return a, h


def zone_of(a):
    seen = 0
    while a in AREA and AREA[a][1] and seen < 6:
        a = AREA[a][1]
        seen += 1
    return a


def prev_chain(q, depth=0):
    a = qta.get(q, {})
    p = int(n(a.get('PrevQuestID', '0')))
    if p < 0 or depth > 12:
        return None
    if p == 0:
        return []
    up = prev_chain(str(p), depth + 1)
    return None if up is None else up + [str(p)]


def ok_spawn(e, any_map=False):
    for g, m, x, y, z in spawn.get(e, ()):
        if MAPT.get(m) == 0 or any_map:
            return (g, m, x, y, z)
    return None


gspawn = collections.defaultdict(list)
for r in rd('gameobject'):
    gspawn[r['id']].append((r['guid'], int(r['map']), float(r['position_x']), float(r['position_y']), float(r['position_z'])))
gqs, gqe = collections.defaultdict(set), collections.defaultdict(set)
for r in rd('gameobject_queststarter'):
    gqs[r['quest']].add(r['id'])
for r in rd('gameobject_questender'):
    gqe[r['quest']].add(r['id'])


EXCLUDE = {'175131': 'passes alone (probe9) but its giver 164376 does not accept while other bb-* cases share world phase 1', '2398': 'ender Baelog 6906 is not present at its Uldaman spawn for a solo visitor', '247': 'not takeable for the probe player (unscripted pre-step)', '1045': 'giver Krolg 3897 does not answer an Alliance player', '5050': 'not takeable without its unscripted pre-step', '1191': 'rewarded earlier in the run as a prerequisite'}

def candidate(q):
    if q in EXCLUDE:
        return None, 'excluded after probe: ' + EXCLUDE[q]
    d = qt.get(q)
    if not d:
        return None, 'not in DB'
    a = qta.get(q, {})
    if any(n(a.get(k, '0')) != '0' for k in ('RequiredSkillID', 'RequiredMaxRepFaction', 'BreadcrumbForQuestId')):
        return None, 'skill/rep/breadcrumb gate'
    rep = (n(a.get('RequiredMinRepFaction', '0')), int(n(a.get('RequiredMinRepValue', '0'))))
    if n(a.get('AllowableClasses', '0')) not in ('0',) and not (int(n(a['AllowableClasses'])) & 1):
        return None, 'class gate'
    if int(n(a.get('SpecialFlags', '0'))) & 2:
        return None, 'event objective'
    if n(d['RequiredFactionId1']) != '0' or n(d['RequiredPlayerKills']) != '0' or n(d['TimeAllowed']) != '0':
        return None, 'rep/pvp/timed objective'
    chain = prev_chain(q)
    if chain is None:
        return None, 'negative/deep prev'
    gs = [(e, ok_spawn(e), 'c') for e in sorted(cqs.get(q, ())) if e in ct and ok_spawn(e)]
    es = [(e, ok_spawn(e), 'c') for e in sorted(cqe.get(q, ())) if e in ct and ok_spawn(e)]
    inst = 0
    if not gs:
        gs = [(e, ok_spawn(e, True), 'c') for e in sorted(cqs.get(q, ())) if e in ct and ok_spawn(e, True)]
        gs += [(e, gspawn[e][0], 'g') for e in sorted(gqs.get(q, ())) if gspawn.get(e)]
        inst += 1
    if not es:
        es = [(e, ok_spawn(e, True), 'c') for e in sorted(cqe.get(q, ())) if e in ct and ok_spawn(e, True)]
        es += [(e, gspawn[e][0], 'g') for e in sorted(gqe.get(q, ())) if gspawn.get(e)]
        inst += 1
    if not gs or not es:
        return None, 'giver/ender not spawned'
    races = int(n(d['AllowableRaces']))
    sg = side(gs[0][0]) if gs[0][2] == 'c' else (True, True)
    se = side(es[0][0]) if es[0][2] == 'c' else (True, True)
    if not sg or not se:
        return None, 'no faction template'
    race = None
    if (races == 0 or races & 1101) and sg[0] and se[0]:
        race = 1
    elif (races == 0 or races & 690) and sg[1] and se[1]:
        race = 2
    if not race:
        return None, 'no race fits giver and ender'
    items = [(n(d[f'RequiredItemId{i}']), int(n(d[f'RequiredItemCount{i}']))) for i in range(1, 7) if n(d[f'RequiredItemId{i}']) not in ('0', n(d['StartItem']))]
    if any(i not in it for i, _ in items):
        return None, 'required item missing'
    slots = sum(-(-c // max(1, int(n(it[i]['stackable'])))) for i, c in items)
    if slots > 12:
        return None, 'too many item stacks'
    kills = any(n(d[f'RequiredNpcOrGo{i}']) != '0' for i in range(1, 5))
    score = (0 if q in sel else 1, inst, 1 if rep[0] != '0' else 0, len(chain), 1 if kills else 0, int(q))
    return dict(q=q, title=d['LogTitle'], giver=gs[0][0], ggrid=gs[0][1], gkind=gs[0][2], ender=es[0][0], egrid=es[0][1], ekind=es[0][2],
                rep=rep, race=race, items=items,
                kills=kills, chain=chain, score=score, minlevel=int(n(d['MinLevel']))), 'ok'


def band(q):
    c = QC.get(q)
    if not c:
        return None
    lv = int(n(c['QuestLevel']))
    l = lv if lv > 0 else int(n(c['MinLevel']))
    return 'Q2' if 21 <= l <= 40 else 'Q3' if 41 <= l <= 60 else None


zones = collections.defaultdict(list)
for q, v in sel.items():
    if v['status'] != 'missing':
        zones[(v['band'], v['zos'])].append(q)
# all in-band DB quests per cache ZoneOrSort, as fallback candidates
pool = collections.defaultdict(list)
for q, c in QC.items():
    b = band(q)
    if b and q in qt and int(n(c['ZoneOrSort'])) > 0:
        pool[(b, int(n(c['ZoneOrSort'])))].append(q)
out, miss = [], []
for key in sorted(zones):
    best, why = None, collections.Counter()
    for q in set(zones[key]) | set(pool[key]):
        c, r = candidate(q)
        if c and (best is None or c['score'] < best['score']):
            best = c
        why[r] += 1
    a = AREA.get(key[1], (0, 0, 0))
    if best:
        best['band'], best['zone'] = key[0], key[1]
        out.append(best)
    else:
        miss.append((key, dict(why)))
json.dump(out, open('/home/bronzebeard/p19q23/cand.json', 'w'), indent=0)
print(len(zones), 'zones', len(out), 'with a candidate')
for c in out:
    print(c['band'], c['zone'], c['q'], c['title'][:30], 'race', c['race'], 'giver', c['giver'], 'ender', c['ender'], 'chain', c['chain'], 'items', c['items'], 'kills', c['kills'], 'fixed' if c['q'] in sel else 'pool')
print('NO CANDIDATE:')
for m in miss:
    print(m)

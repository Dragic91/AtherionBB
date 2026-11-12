#!/usr/bin/env python3
"""P19.N4/N5 status list -> refs/parity/P19-N45-done.tsv (one row per in-scope missing creature, plus one row per quest the
quest batches left waiting for an NPC template). Inputs: $P19N45/select.json, decisions.json, the Q23/q01 done lists."""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_n45_common import *  # noqa

SEL = json.load(open(WORK + '/select.json'))
D = json.load(open(WORK + '/decisions.json'))
DEC = D['decisions']
CC = cache('creaturecache')
QC = cache('questcache')
CC_BY_NAME = collections.defaultdict(list)
for e, c in CC.items():
    CC_BY_NAME[norm_name(c['name'])].append(e)
out = [('batch', 'id', 'kind', 'field', 'cache_value', 'status', 'fix', 'evidence_or_reason', 'source_file', 'source_row')]
SQL = {'N4': 'rev_20261116_45_bb_p19_n45_01_n4_bronzebeard_only_templates.sql',
       'N5a': 'rev_20261116_45_bb_p19_n45_02_n5a_elite_rare_boss_templates.sql',
       'N5b': 'rev_20261116_45_bb_p19_n45_03_n5b_normal_templates.sql'}
unspawned = []
for e, d in sorted(DEC.items(), key=lambda x: int(x[0])):
    r = SEL[e]
    t = r['tsv_row']
    st = d['status']
    if st == 'fixed':
        pos = r['positions']
        if pos:
            p0 = pos[0]
            why = (f"template only, no spawn: the {p0['kind']} position of quest {p0.get('quest')} belongs to the NPC our DB already has "
                   f"there ({','.join(p0.get('enders_db') or []) or 'objective area, not a spawn point'})")
        else:
            why = 'template only, no spawn: no Questie point and no client quest marker names this creature'
        unspawned.append(e)
        fix = f"creature_template + model{'s' if len(r['models_ok']) > 1 else ''} {','.join(r['models_ok'])} ({SQL[d['batch']]})"
        if d.get('models_open'):
            fix += f"; displays {','.join(d['models_open'])} left out (not in the client CreatureDisplayInfo.dbc)"
        out.append((d['batch'], e, 'missing', 'creature_template', t['cache_value'], 'fixed', fix, d['reason'] + '; ' + why,
                    t['source_file'], t['source_row']))
    else:
        status = {'present': 'explained', 'phase_gated': 'out_of_scope', 'classic_gated': 'out_of_scope'}.get(st, 'open')
        out.append((d['batch'], e, 'missing', 'creature_template', t['cache_value'], status, '', d['reason'], t['source_file'], t['source_row']))

# quests waiting for an NPC template (P19-Q23-done.tsv open "missing" rows, P19-q01-done.tsv open rows)
waiting = []
for r in csv.DictReader(open(PARITY + '/P19-Q23-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
    if r['status'] == 'open' and r['kind'] == 'missing':
        waiting.append(('Q23', r['id'], r['evidence_or_reason']))
for r in csv.DictReader(open(PARITY + '/P19-q01-done.tsv', encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE):
    if r['status'] == 'open':
        waiting.append(('q01', r['id'], r['change_or_reason']))


def npc_state(e):
    d = DEC.get(e)
    if d:
        return f"{e} {d['name']}: {d['status']}" + ('' if d['status'] == 'fixed' else f" ({d['reason'][:160]})")
    if e in CC:
        return f"{e} {CC[e]['name']}: in our DB"
    return f"{e}: in no cache"


for src, q, reason in waiting:
    names = re.findall(r'"([^"]+)" has no creature template', reason)
    ids = re.findall(r'objective templates missing: ([\d,]+)', reason)
    ids = ids[0].split(',') if ids else []
    if src == 'q01':  # only the NPCs the row calls "cache identity only" / "no template" (other ids there are items/objects)
        if q == '162815':
            ids = ['162815']
        elif 'cache identit' in reason:
            ids += [x for x in re.findall(r'\b(\d{5,7})\b', reason) if x in CC and x != q]
    ents = []
    for nm in names:
        ents += CC_BY_NAME.get(norm_name(nm), []) or [f'name:{nm}']
    ents += [x for x in ids if x not in ents]
    if not ents:
        continue
    states = [npc_state(x) if not x.startswith('name:') else f"{x[5:]}: in no cache (no identity)" for x in ents]
    ok = all(s.split(': ')[1].startswith(('fixed', 'in our DB')) for s in states)
    title = QC.get(q, {}).get('Title', '')
    out.append(('quest', q, 'waiting_for_npc', title, ';'.join(ents), 'open' if not ok else 'unblocked',
                '', ('all its NPCs have a template now; the quest itself is P19.Q work' if ok else 'still blocked: ') + ' | '.join(states)
                + f' | earlier reason ({src}): {reason[:200]}', 'refs/parity/P19-' + ('Q23' if src == 'Q23' else 'q01') + '-done.tsv', q))

with open(PARITY + '/P19-N45-done.tsv', 'w', encoding='utf-8', newline='') as fh:
    for row in out:
        fh.write('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in row) + '\n')
S = collections.Counter((r[0], r[5]) for r in out[1:])
for k in sorted(S):
    print(k, S[k])
print('unspawned templates', len(unspawned))

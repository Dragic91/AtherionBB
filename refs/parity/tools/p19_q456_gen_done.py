"""refs/parity/P19-q456-done.tsv: every P19.Q4/Q5/Q6 row of the parity audit, with what was done or why it is open."""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *

W = '/home/bronzebeard/p19q456/'
QC = qcache()
S = json.load(open(W + 'before/scope.json'))
F = json.load(open(W + 'gen_fields.json'))
L = json.load(open(W + 'gen_lfg.json'))
B = json.load(open(W + 'gen_board.json'))
SQL = {'Q4': 'rev_20261117_42_p19_q456_callboard_offers.sql', 'Q6c': 'rev_20261117_43_p19_q456_commissions.sql',
       'pta': 'rev_20261117_44_p19_q456_pta_mount_up_givers.sql', 'bg': 'rev_20261117_45_p19_q456_battleground_reward_quests.sql',
       'lfg': 'rev_20261117_41_p19_q456_lfg_reward_quests.sql', 'f': 'rev_20261117_40_p19_q456_quest_fields.sql'}
P_PARITY = 'bb-P19-Q456-quest-cache-parity'
rows = []


def title(q):
    return (QC.get(q, {}).get('Title') or '')[:70]


def batch(b):
    return b.split()[0]


fixed_q = collections.defaultdict(list)
for band, q, kind, field, val, st, how, src, row in F['done']:
    fixed_q[q].append(field.split('->')[1] + '=' + str(val)[:40])
for q, ch in sorted(fixed_q.items(), key=lambda x: int(x[0])):
    rows.append((q, 'fixed', title(q), 'differs: ' + '; '.join(ch), SQL['f'], f"questcache.tsv.gz row {QC[q]['_row']}", P_PARITY))
for band, q, cf, df, why in F['skipped']:
    rows.append((q, 'kept', title(q), f'differs {cf}->{df}: {why}', '-', f"questcache.tsv.gz row {QC[q]['_row']}", '-'))
for x in L:
    b, q, kind, table, name, st, how, src, row = x
    if kind == 'missing':
        rows.append((q, 'fixed', name, how, SQL['lfg'], f'questcache.tsv.gz row {row}', P_PARITY + '; bb-P19-Q456-lfg-reward-quest (90055)'))
    else:
        rows.append(('lfg:' + q, 'fixed', name, how, SQL['lfg'], 'LFGData.json ' + row, 'bb-P19-Q456-lfg-reward-quest; lfg-* scenarios'))
for x in B:
    b, q, kind, table, name, st, how, src, row = x
    sql = SQL['bg'] if q in ('90001', '90002', '90003', '90004', '90005', '90008', '90009', '90010', '90012') else \
        SQL['Q6c'] if q.startswith('28') else SQL['pta'] if q.startswith('19035') else SQL['Q4']
    proof = P_PARITY
    if q in ('1005352', '170015', '81253', '81254', '100078', '18065'):
        proof += '; bb-P19-Q456-callboard-offer-take-reward'
    if q == '1903556':
        proof += '; bb-P19-Q456-pta-mount-up-riding-trainer'
    if sql == SQL['bg']:
        proof += ' (template); grant at battleground end not run in game: the harness has no battleground-end step'
    rows.append((q, 'fixed', name, f'{kind}: {how}', sql, src + (' row ' + row if row and src.startswith('quest') else ''), proof))
handled = set(r[0] for r in rows)
OPEN = {
    'missing': 'open: its objective target {t} has no creature/gameobject record in our DB{c}; the caches hold no spawn, so restoring it would give an objective nobody can reach',
}
ct = {r['entry']: r for r in rd('creature_template')}
CC = cache('creaturecache')
for key, ids in sorted(S.items()):
    b, kind = key.split('|')
    for q in ids:
        if q in handled or (kind in ('differs', 'differs_questie') and q in fixed_q):
            continue
        c = QC.get(q, {})
        reason = None
        if kind == 'missing':
            objs = [n(c.get(f'RequiredNpcOrGo{i}')) for i in range(1, 5) if n(c.get(f'RequiredNpcOrGo{i}')) != '0']
            miss = [o for o in objs if not o.startswith('-') and o not in ct]
            if c.get('Title', '').startswith(('Mythic+', 'Lead a Mythic+')):
                reason = 'open: N/A on this server (no Mythic+, mod-hero-call-board README); credit marker ' + ','.join(miss) + ' absent'
            elif miss:
                names = [CC[o]['name'] for o in miss if o in CC]
                reason = OPEN['missing'].format(t=','.join(miss), c=(' (cache names it: ' + ', '.join(names) + ')') if names else ' (in no cache either: a kill-credit marker whose credit path is unknown)')
            elif q == '865006':
                reason = 'open: no objective; needs a War Games completion credit (mod-war-games has no quest hook) and a board side'
            elif c.get('Title', '').endswith('Mystic Scrolls'):
                reason = 'open: the cache names no giver or ender and no QuestSuperTrack node exists; no source for who offers it'
            elif b.startswith('Q6 path'):
                reason = 'open: Path to Ascension quest the module does not track (cached rewards/objective credits; mod-path-to-ascension pays tutorials through TutorialRewards.dbc)'
            elif c.get('Title', '').startswith('Commission for'):
                reason = 'open: the giver or ender its cached Objectives name is not a spawned creature here'
            else:
                reason = 'open: no offer path source'
        elif kind.startswith('giver_none_scripted') or kind.startswith('ender_none_scripted') or kind.endswith('unspawned_scripted?'):
            reason = 'explained: ' + ('mod-path-to-ascension offers/completes it' if b.startswith('Q6 path') else 'offered by script/event (parity *_scripted?)')
        elif kind == 'giver_differs':
            reason = 'open: Questie starter 75118 Beginner\'s Book of Ascension has no quest-giver npcflag here (creature domain)'
        elif kind == 'differs_questie':
            reason = 'kept: Questie level/race differs from the cache, which wins (or the module owns it)'
        elif kind == 'coa_only_candidate':
            reason = 'not in any Bronzebeard cache: unchanged'
        elif kind in ('giver_none', 'ender_none') and b.startswith('Q5'):
            reason = 'explained: granted by the dungeon finder (lfg_dungeon_rewards), no giver by design'
        else:
            reason = 'open'
        rows.append((q, reason.split(':')[0], title(q), f'{kind}: {reason}', '-', f"questcache.tsv.gz row {c.get('_row', '-')}", '-'))
with open('/mnt/e/Bronzebeard/repo/refs/parity/P19-q456-done.tsv', 'w', newline='') as fh:
    fh.write('id\tstatus\tname\tchange_or_reason\tsql\tsource\tproof\n')
    for r in rows:
        fh.write('\t'.join(str(x).replace('\t', ' ').replace('\n', ' ') for x in r) + '\n')
print(len(rows), collections.Counter(r[1] for r in rows))

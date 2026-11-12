"""P19.Q4/Q5/Q6: data-check scenario. Every quest this batch fixed or restored carries the live cache values."""
import sys
sys.path.insert(0, '/mnt/e/Bronzebeard/repo/refs/parity/tools')
from p19_q456_common import *
import p19_q456_gen_fields as GF  # noqa: E402  (re-runs the field generator, read-only)

W = '/home/bronzebeard/p19q456/'
QC = GF.QC
qt = GF.qt
skip = collections.defaultdict(set)
for band, q, cf, df, why in GF.skipped:
    skip[q].add(df)
fixed = set(x[1] for x in GF.done)
restored = set(json.load(open(W + 'restored_lfg.json')))
board = json.load(open(W + 'gen_board.json'))
rel = collections.defaultdict(list)
for row in board:
    band, q, kind, table = row[0], row[1], row[2], row[3]
    if kind == 'missing':
        restored.add(q)
    if kind == 'giver_none':
        rel[q].append(('StarterGo', '402000'))
board_sql = open(W + 'sql_03_board.sql').read() + open(W + 'sql_04_commissions.sql').read() + open(W + 'sql_05_pta_givers.sql').read()
for m in re.finditer(r"INSERT INTO `(creature|gameobject)_quest(starter|ender)` \(`id`, `quest`\) VALUES (.+?);", board_sql):
    kind = ('Starter' if m.group(2) == 'starter' else 'Ender') + ('Npc' if m.group(1) == 'creature' else 'Go')
    for e, q in re.findall(r'\((\d+), (\d+)\)', m.group(3)):
        if (kind, e) not in rel[q]:
            rel[q].append((kind, e))
quests = sorted(fixed | restored | set(rel), key=int)
US, RS = '\u001f', '\u001e'
steps = [{"action": "wait", "label": "Let login settle", "ms": 500}]
nfields = 0
for q in quests:
    c = QC[q]
    d = qt.get(q)
    kv = []
    for cf, df, k in GF.QF:
        if df in skip[q]:
            continue
        if k == 't':
            v = c.get(cf) or ''
            v = '' if v.strip() == '(NULL)' else v
            if v.strip() == '' and d is not None and GF.txt(d.get(df)) != '':
                continue  # cache empty: ours kept
            kv.append((df, v))
        else:
            kv.append((df, n(c.get(cf))))
    if 'QuestSortID' in skip[q]:
        kv = [x for x in kv if x[0] != 'QuestSortID']
    cfl = int(n(c['Flags'])) & 0xFFFFFFFF
    if not cfl & 0x01000000:
        kv.append(('QuestLevel', n(c['QuestLevel'])))
    kv.append(('Flags16', str(cfl & 0xFFFF)))
    pta = GF.diffq.get(q, '').startswith('Q6 path')
    for i in range(1, 5):
        if pta:
            break
        v = int(n(c[f'RequiredNpcOrGo{i}'])) & 0xFFFFFFFF
        kv.append((f'RequiredNpcOrGo{i}', str(-(v & 0x7FFFFFFF) if v & 0x80000000 else v)))
    if pta:
        kv = [x for x in kv if not x[0].startswith(('RequiredNpcOrGoCount', 'ObjectiveText'))]
    if d is None or n(d['RewardMoneyDifficulty']) == '0':
        kv.append(('RewardMoney', n(c['RewOrReqMoney'])))
    kv += rel.get(q, [])
    nfields += len(kv)
    steps.append({"action": "assert", "label": f"{q} {c['Title'][:70]} matches the live quest cache (questcache.tsv.gz row {c['_row']}, {len(kv)} fields)",
                  "actor": "auditor", "metric": "quest_template_mismatches", "quest": int(q),
                  "text": RS.join(f"{a}{US}{b}" for a, b in kv), "equals": 0})
scen = {"schema": 1,
        "name": "Bronzebeard (wcr) P19.Q4-Q6: Call Board, dungeon finder, Path to Ascension and class/profession quests match the live Bronzebeard quest cache",
        "contract": [
            "P19 parity (refs/parity/P19-parity.md, batch Q4+Q5+Q6): every Hero's Call Board (-380/-381/-382/-383), dungeon-finder",
            "and battleground reward, Path to Ascension (-379) and class/profession/holiday quest that the live Bronzebeard quest",
            "cache (hertigservices/ascension-data cachedata/by-mode/warcraft-reborn/questcache.tsv.gz, 2025-10-30..2026-09-04)",
            "holds and our audit found different or missing loads with the cached values in the parity text form; restored and",
            "re-offered quests also check their board / NPC relations. Excluded by design (refs/parity/P19-q456-done.tsv):",
            "reputation override amounts (P19.Q7), 18030 QuestSortID (-542 kept), the Path to Ascension objective credits (module",
            "event quests), texts the cache holds empty. " + f"{len(quests)} quests, {nfields} field checks."],
        "timeout_ms": 120000,
        "players": [{"id": "auditor", "race": 1, "class": 1, "level": 60}],
        "steps": steps}
out = '/home/bronzebeard/bb-runtime/wt/p19-q456/apps/coa-gameplay-test/scenarios/bb-P19-Q456-quest-cache-parity.json'
json.dump(scen, open(out, 'w'), indent=2, ensure_ascii=False)
open(out, 'a').write('\n')
print(len(quests), 'quests', nfields, 'fields')

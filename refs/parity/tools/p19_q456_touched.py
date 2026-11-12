"""Scenarios that use a quest this batch touched (or the LFG/board/PtA code paths), for the final selection."""
import json, glob, os, re
W = '/home/bronzebeard/p19q456/'
S = '/home/bronzebeard/bb-runtime/wt/p19-q456/apps/coa-gameplay-test/scenarios/'
q = set()
for x in json.load(open(W + 'gen_fields.json'))['done']:
    q.add(int(x[1]))
q |= set(int(x) for x in json.load(open(W + 'restored_lfg.json')))
for x in json.load(open(W + 'gen_board.json')):
    if x[1].isdigit() and int(x[1]) > 1000:
        q.add(int(x[1]))
out = set()
for f in glob.glob(S + '*.json'):
    name = os.path.basename(f)[:-5]
    if name.startswith('bb-P19-Q456'):
        continue
    try:
        d = json.load(open(f))
    except Exception:
        continue
    used = set()
    for s in d.get('steps', []):
        for k in ('quest',):
            if isinstance(s.get(k), int):
                used.add(s[k])
    t = open(f).read()
    if used & q or any(k in t for k in ('"lfg_dungeon"', '"lfg_join"', '"lfg_final_credit"')) or re.search(r'"(402000|402001)"|: 40200[01]\b', t) \
            or name.startswith(('path-to-ascension', 'pta-', 'bb-g03-pta', 'quest-pta')):
        out.add(name)
print(' '.join(sorted(out)))

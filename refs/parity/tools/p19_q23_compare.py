import json, csv, collections
B = json.load(open('/home/bronzebeard/p19q23/before/summary.json'))
A = json.load(open('/home/bronzebeard/p19q23/after/summary.json'))
def bands(s):
    return {(b, k): v for b, k, v in s['quest_bands_real']}
b, a = bands(B), bands(A)
for k in sorted(set(b) | set(a)):
    if b.get(k) != a.get(k) or k[0] in ('21-30', '31-40', '41-50', '51-60'):
        print(k, b.get(k, 0), '->', a.get(k, 0))
def rows(p):
    return list(csv.DictReader(open(p, encoding='utf-8'), delimiter='\t'))
def band(r):
    try:
        lv = int(r['level'])
    except ValueError:
        return None
    return lv
sel = json.load(open('/home/bronzebeard/p19q23/sel.json'))
for name, p in (('before', '/home/bronzebeard/p19q23/before/out/P19-quests.tsv'), ('after', '/home/bronzebeard/p19q23/after/out/P19-quests.tsv')):
    c = collections.Counter()
    for r in rows(p):
        if r['id'] in sel:
            k = r['kind']
            if k == 'differs':
                k += ':rep-override' if 'Override' in r['field'] else ':real'
            c[(sel[r['id']]['band'], k)] += 1
    print(name, sorted(c.items()))
for name, p in (('before', '/home/bronzebeard/p19q23/before/out/P19-quests-objectives.tsv'), ('after', '/home/bronzebeard/p19q23/after/out/P19-quests-objectives.tsv')):
    print(name, 'objective rows', len(rows(p)))
print('quests stat before', B['quests']['stat'])
print('quests stat after ', A['quests']['stat'])
# what real rows remain for selected quests
for r in rows('/home/bronzebeard/p19q23/after/out/P19-quests.tsv'):
    if r['id'] in sel and r['kind'] == 'differs' and 'Override' not in r['field']:
        print('REMAIN', r['id'], r['field'], r['cache_value'][:40], r['db_value'][:40])

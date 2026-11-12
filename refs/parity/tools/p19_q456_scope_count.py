"""P19.Q4/Q5/Q6 scope counts from a parity P19-quests.tsv (distinct quests per batch and kind)."""
import csv,sys,collections
csv.field_size_limit(1<<30)
def batch(r):
    z=r['zone']; n=r['name']
    if z in ('sort -380','sort -381','sort -382','sort -383'): return 'Q4 '+z
    if z=='' and (n.startswith('Classic Random') or n.startswith('Classic Battleground')): return 'Q5 lfg'
    if z=='sort -379' or n.startswith('Path to Ascension'): return 'Q6 path-to-ascension'
    if z.startswith('sort -') or z=='': return 'Q6 class/prof/holiday'
    return None
def kind(r):
    k=r['kind']
    if k=='differs' and 'RewardFactionOverride' in r['field']: return None  # Q7
    if k=='differs' and r['field'].startswith('questie:'): return 'differs_questie'
    return k
rows=list(csv.DictReader(open(sys.argv[1],encoding='utf-8'),delimiter='\t',quoting=csv.QUOTE_NONE))
c=collections.defaultdict(set)
for r in rows:
    if r['scope']!='ok': continue
    b=batch(r); k=kind(r)
    if b and k: c[(b,k)].add(r['id'])
out=sys.argv[2] if len(sys.argv)>2 else None
for (b,k) in sorted(c): print(f"{b}\t{k}\t{len(c[(b,k)])}")
if out:
    import json; json.dump({f"{b}|{k}":sorted(v,key=int) for (b,k),v in c.items()},open(out,'w'),indent=0)

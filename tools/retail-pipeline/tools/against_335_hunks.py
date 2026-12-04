"""Our changes to stock files against the base, hunk by hunk: python -I pipeline/tools/against_335_hunks.py <out.json>

Run from the repository root. Counts hunks that edit stock lines, that cite a retail address, and that edit stock lines with no
address: what docs/verification/AGAINST_335.md reads first."""
import json, re, subprocess, sys
repo, out = ".", sys.argv[1]
d = subprocess.run(['git','-C',repo,'diff','--no-renames','--diff-filter=M','-U0','-w','e417e394','HEAD:client','--','Engine/Source','WoW/Source',':!WoW/Source/Retail'],capture_output=True,text=True,encoding='utf8',errors='replace').stdout
hunks=[];cur=None;h=None
for l in d.splitlines():
    if l.startswith('diff --git'):
        cur=l.split(' b/',1)[1];h=None
    elif l.startswith('@@'):
        m=re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)',l)
        h=dict(f=cur,old=int(m[1]),oldn=int(m[2] or 1),new=int(m[3]),newn=int(m[4] or 1),fn=m[5][:90],add=[],rem=[]);hunks.append(h)
    elif h is not None and l[:1]=='+' and not l.startswith('+++'):h['add'].append(l[1:])
    elif h is not None and l[:1]=='-' and not l.startswith('---'):h['rem'].append(l[1:])
trivial=re.compile(r'^\s*(#include.*|//.*|)$')
ADDR=re.compile(r'0x10[0-9a-fA-F]{7,8}')
for h in hunks:
    t='\n'.join(h['add'])
    h['addr']=sorted(set(a.lower() for a in ADDR.findall(t)))
    h['comment_only']=all(trivial.match(x) for x in h['add']) and all(trivial.match(x) for x in h['rem'])
    h['tag']=bool(re.search(r'Not in the original|Atherion',t))
    h['removes']=sum(1 for x in h['rem'] if not trivial.match(x))
    h['pure_add']=h['removes']==0
    h['retail_gate']=bool(re.search(r'RetailGameInterface|RetailScope|IsRetail|Retail::',t))
json.dump(hunks,open(out,'w'),indent=0)
real=[h for h in hunks if not h['comment_only']]
print('hunks',len(hunks),'real',len(real),'files',len(set(h['f'] for h in real)))
print('change stock lines',sum(1 for h in real if h['removes']),'cite addr',sum(1 for h in real if h['addr']),'remove and no addr',sum(1 for h in real if h['removes'] and not h['addr']))
import collections
c=collections.Counter()
for h in real:
    if h['removes'] and not h['addr']:c[h['f']]+=1
for f,n in c.most_common(70):print(n,f)

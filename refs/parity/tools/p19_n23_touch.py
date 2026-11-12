"""List scenarios whose assertions can see a changed creature field (health, rank, type, model, name, kill credit)."""
import json,glob,os,collections,csv,sys,re
plan=list(csv.DictReader(open(sys.argv[1],encoding='utf-8'),delimiter='\t',quoting=csv.QUOTE_NONE))
ch=collections.defaultdict(set)
for p in plan:
    if p['status']=='fix': ch[p['entry']].add(p['field'])
HEALTH=re.compile(r'health|kill|damage|attack|threat|loot|xp|die|dead|alive')
FIELDMETRIC={'rank':re.compile('rank|elite|xp|loot'),'type':re.compile('type|loot|skin|xp|aura|cast|spell|count|attack'),
             'models':re.compile('display|model|scale'),'name':re.compile('name|text|chat|query'),'subname':re.compile('name|query'),
             'KillCredit1':re.compile('quest|kill|credit|objective'),'KillCredit2':re.compile('quest|kill|credit|objective'),
             'family':re.compile('family|pet|tame|query'),'IconName':re.compile('icon|query'),'ManaModifier':re.compile('mana|power'),
             'HealthModifier':HEALTH}
out={}
for f in sorted(glob.glob(sys.argv[2]+'/*.json')):
    try: d=json.load(open(f,encoding='utf-8'))
    except Exception: continue
    fix_ids={}
    for c in d.get('creatures',[]) or []:
        if str(c.get('entry')) in ch: fix_ids[c.get('id')]=(str(c['entry']), 'health' in c)
    reasons=set()
    txt=json.dumps(d)
    for s in d.get('steps',[]):
        m=(s.get('metric') or '')+' '+(s.get('action') or '')
        e=str(s.get('entry',''))
        tgt=s.get('target') or s.get('actor')
        cand=[]
        if e in ch: cand.append((e,False))
        if tgt in fix_ids: cand.append(fix_ids[tgt])
        for ent,hset in cand:
            for fld in ch[ent]:
                if fld=='HealthModifier' and hset: continue
                if FIELDMETRIC[fld].search(m): reasons.add(f'{ent}:{fld}:{m.strip()}')
    if reasons: out[os.path.basename(f)[:-5]]=sorted(reasons)
for k,v in sorted(out.items()): print(k,'|',' '.join(v[:6]))
print(len(out),file=sys.stderr)

import csv,re,math,sys
csv.field_size_limit(1<<30)
DB=sys.argv[1]
sp=[]
with open(DB+'/creature.tsv',encoding='utf-8') as fh:
    h=fh.readline().rstrip('\n').split('\t')
    for l in fh:
        r=dict(zip(h,l.rstrip('\n').split('\t')))
        if r['id']=='161791': sp.append((r['guid'],float(r['position_x']),float(r['position_y'])))
for n,r in enumerate(csv.DictReader(open('/mnt/e/Bronzebeard/repo/refs/parity/P19-creatures.tsv',encoding='utf-8'),delimiter='\t',quoting=csv.QUOTE_NONE),start=2):
    if r['id']=='30719' and r['kind']=='no_spawn_50yd':
        x,y=map(float,re.search(r'\(([-\d.]+),([-\d.]+)\)',r['cache_value']).groups())
        g,d=min(((s[0],math.hypot(s[1]-x,s[2]-y)) for s in sp),key=lambda t:t[1])
        print(f"{n}\t({x},{y})\tnearest Uneasy Citizen 161791 guid {g} at {d:.1f} yd")

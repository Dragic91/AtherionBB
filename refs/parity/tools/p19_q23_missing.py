import sys; sys.path.insert(0, "/mnt/e/Bronzebeard/repo/refs/parity/tools")
from p19_q23_common import *
sel=json.load(open('/home/bronzebeard/p19q23/sel.json'))
miss=[q for q,v in sel.items() if v['status']=='missing']
QC=qcache()
QST={str(i[1]):i for i,_ in dbc('QuestSuperTrack.dbc')}
ST={i[0]:(i[1],fl[2],fl[3],fl[4]) for i,fl in dbc('SuperTrack.dbc')}
ct={r['entry']:r for r in rd('creature_template')}
gt={r['entry']:r for r in rd('gameobject_template')}
it=set(r['entry'] for r in rd('item_template'))
cr=collections.defaultdict(list)
for r in rd('creature'): cr[r['id']].append((int(r['map']),float(r['position_x']),float(r['position_y']),float(r['position_z']),r['guid']))
go=collections.defaultdict(list)
for r in rd('gameobject'): go[r['id']].append((int(r['map']),float(r['position_x']),float(r['position_y'])))
loot=collections.defaultdict(set)
for t in ('creature_loot_template','gameobject_loot_template','reference_loot_template'):
    for r in rd(t): loot[r['Item']].add(t[:2]+':'+r['Entry'])
grid=collections.defaultdict(list)
for e,L in cr.items():
    for (m,x,y,z,g) in L: grid[(m,int(x//50),int(y//50))].append((e,x,y,z,g))
def nearby(m,x,y,r=30):
    out=[]
    for i in range(int(x//50)-1,int(x//50)+2):
        for j in range(int(y//50)-1,int(y//50)+2):
            for (e,xx,yy,zz,g) in grid.get((m,i,j),()):
                d=math.hypot(x-xx,y-yy)
                if d<=r: out.append((round(d,1),e,ct.get(e,{}).get('name','?'),ct.get(e,{}).get('npcflag','?'),g))
    return sorted(out)
prev=collections.defaultdict(list)
for q,c in QC.items():
    if n(c['NextQuestInChain'])!='0': prev[n(c['NextQuestInChain'])].append(q)
cqe=collections.defaultdict(set)
for r in rd('creature_questender'): cqe[r['quest']].add(r['id'])
out={}
for q in sorted(miss,key=int):
    c=QC[q]; info={'title':c['Title'],'lvl':c['QuestLevel'],'min':c['MinLevel'],'zone':c['ZoneOrSort'],'completed':c['CompletedText'],'next':c['NextQuestInChain'],'method':c['Method']}
    info['prev']=[(p,QC[p]['Title'],'ender:'+','.join(cqe.get(p,())) ) for p in prev.get(q,[])]
    if q in QST and QST[q][82] in ST:
        m,x,y,z=ST[QST[q][82]]; info['endnode']=(m,round(x,1),round(y,1)); info['near_end']=[a for a in nearby(m,x,y,15)][:4]
    if q in QST:
        objn=[v for v in QST[q][2:82] if v]
        info['objnodes']=len(objn)
    objs=[]
    for i in range(1,5):
        v=int(n(c[f'RequiredNpcOrGo{i}']))&0xFFFFFFFF
        if v:
            if v&0x80000000: e=str(v&0x7FFFFFFF); objs.append(('GO',e,gt.get(e,{}).get('name','NO-TEMPLATE'),len(go.get(e,()))))
            else: e=str(v); objs.append(('NPC',e,ct.get(e,{}).get('name','NO-TEMPLATE'),len(cr.get(e,()))))
    for i in range(1,7):
        v=n(c[f'RequiredItemId{i}'])
        if v!='0': objs.append(('ITEM',v,'exists' if v in it else 'NO-ITEM',sorted(loot.get(v,()))[:3]))
    for i in range(1,5):
        v=n(c[f'RequiredSourceItemId{i}'])
        if v!='0': objs.append(('SRC',v,'exists' if v in it else 'NO-ITEM'))
    info['objs']=objs
    rw=[n(c[f'RewardItem{i}']) for i in range(1,5)]+[n(c[f'RewardChoiceItemId{i}']) for i in range(1,7)]+[n(c['SrcItemId'])]
    info['rewmissing']=[r for r in rw if r!='0' and r not in it]
    out[q]=info
    print(q,json.dumps(info,ensure_ascii=False)[:1500]); print()
json.dump(out,open('/home/bronzebeard/p19q23/missing_info.json','w'),indent=1)

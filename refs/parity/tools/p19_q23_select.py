import runpy, sys, json, collections, pickle
sys.argv=['parity.py','/home/bronzebeard/p19q23/before','/home/bronzebeard/p19q23/before/out2']
g=runpy.run_path('/home/bronzebeard/p19q23/parity.py')
QR=g['QUEST_ROWS']
sel={}
for qid,row in QR.items():
    if row["status"] not in ("missing","differs","matched"): continue
    if row["status"]!="missing" and not row["real"]: continue
    z=row["zos"]; lv=row["level"] if row["level"]>0 else row["min"]
    if z<=0: continue
    if 21<=lv<=40: b='Q2'
    elif 41<=lv<=60: b='Q3'
    else: continue
    sel[qid]=dict(band=b,status=row["status"],groups=sorted(row["real"]),zos=z,level=row["level"],min=row["min"],title=row["title"],modes=row["modes"])
json.dump(sel,open('/home/bronzebeard/p19q23/sel.json','w'),indent=0)
c=collections.Counter((v['band'],v['status']) for v in sel.values()); print(c)
gc=collections.Counter((v['band'],gg) for v in sel.values() for gg in v['groups']); print(sorted(gc.items()))

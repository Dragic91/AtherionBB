REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import os,re,collections,json
ROOT=ROOT_
SRC=REPO_+"/client/WoW/Source"
UI=ROOT+"/retail/wow-ui-source/Interface/AddOns"
# calls in the shipped Lua
calls=collections.Counter()
for r,_,fs in os.walk(UI):
    if 'Deprecated' in r or 'APIDocumentation' in r: continue
    for f in fs:
        if f.endswith('.lua'):
            t=open(os.path.join(r,f),encoding='utf-8',errors='replace').read()
            for m in re.finditer(r'\b(C_[A-Za-z0-9]+\.)?([A-Za-z][A-Za-z0-9_]+)\s*\(',t):
                calls[(m.group(1) or '')+m.group(2)]+=1
stub=re.compile(r'\{\s*"([A-Za-z0-9_]+)"\s*,\s*&?(Script_False|Script_Nothing|Script_Zero|Script_EmptyTable|Script_True|Script_EmptyString|Script_Nil|Script_CannotUse|Script_ActorTrue|Script_ActorFalse)\s*\}')
tab=re.compile(r'(?:const\s+)?(?:luaL_Reg|Function|\w+)\s+(k\w+)\[\]\s*=\s*\{')
out=[]
for r,_,fs in os.walk(SRC):
    for f in fs:
        if not f.endswith('.cpp'): continue
        p=os.path.join(r,f)
        t=open(p,encoding='latin-1').read()
        spots=[(m.start(),m.group(1)) for m in tab.finditer(t)]
        for m in stub.finditer(t):
            name=m.group(1); kind=m.group(2)
            ns=''
            # the table's namespace: nearest string C_ before registering is unknowable: use the file
            out.append((name,kind,os.path.relpath(p,SRC)))
res=[]
byname=collections.Counter()
for k,v in calls.items():
    byname[k.split('.')[-1]]+=v
for n,k,f in out:
    res.append((byname.get(n,0),n,k,f))
res.sort(reverse=True)
print(len(res),'stubs')
files=collections.Counter(f for _,_,_,f in res)
print(files.most_common(30))
import sys
with open(sys.argv[1],'w',encoding='utf-8') as o:
    for c,n,k,f in res: o.write(f"{c}\t{n}\t{k}\t{f}\n")
print('calledstubs',sum(1 for c,_,_,_ in res if c>0))
for c,n,k,f in res[:90]: print(c,n,k,f.split('/')[-1])

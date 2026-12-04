"""3.3.5's events as the client signals them against retail's documented payloads, for events no system reshapes."""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import os,re,sys,collections
ROOT=ROOT_
DOC=ROOT+"/retail/wow-ui-source/Interface/AddOns/Blizzard_APIDocumentationGenerated"
SRC=REPO_+"/client/WoW/Source"
UI=ROOT+"/retail/wow-ui-source/Interface/AddOns"
events={}
for name in os.listdir(DOC):
    if not name.endswith(".lua"): continue
    t=open(os.path.join(DOC,name),encoding="utf-8",errors="replace").read()
    for m in re.finditer(r'LiteralName = "(\w+)",(.*?)\n\t\t\},',t,re.S):
        pay=re.search(r"Payload =\s*\{(.*?)\n\t\t\t\}",m.group(2),re.S)
        args=re.findall(r'\{ Name = "(\w+)", Type = "(\w+)"',pay.group(1)) if pay else []
        events[m.group(1)]=args
fixes=set(); signals=collections.defaultdict(set)
for r,_,fs in os.walk(SRC):
    for f in fs:
        if f.endswith(".cpp"):
            t=open(os.path.join(r,f),encoding="latin-1").read()
            fixes.update(re.findall(r'SetPayloadFix\("(\w+)"',t))
            for m in re.finditer(r'SCRIPT_EVENT_(\w+), *"((?:%[a-zA-Z])+)"',t):
                signals[m.group(1)].add(m.group(2))
            for m in re.finditer(r'SCRIPT_EVENT_(\w+), *nullptr',t):
                signals[m.group(1)].add("")
heard=collections.Counter()
for r,_,fs in os.walk(UI):
    if 'Deprecated' in r or 'APIDocumentation' in r: continue
    for f in fs:
        if f.endswith(('.lua','.xml')):
            t=open(os.path.join(r,f),encoding='utf-8',errors='replace').read()
            for m in re.finditer(r'"([A-Z][A-Z0-9_]{3,})"',t): heard[m.group(1)]+=1
def kind(t):
    t=t.lower()
    if t in("number","luaindex","fileid","time_t","uitoken") or t.endswith("enum"): return "n"
    if t=="bool": return "b"
    if "string" in t or "guid" in t or "token" in t: return "s"
    return "?"
rows=[]
for ev,fmts in signals.items():
    if ev in fixes or ev not in events: continue
    doc=events[ev]
    for fmt in fmts:
        got=re.findall(r"%([a-zA-Z])",fmt)
        bad=[]
        for i,c in enumerate(got):
            if i>=len(doc): bad.append(f"extra {c}"); continue
            k=kind(doc[i][1])
            cc={'s':'s','d':'n','f':'n','u':'n','b':'b','l':'n'}.get(c,'?')
            if k!='?' and cc!='?' and k!=cc and not (k=='b' and cc=='n'):
                bad.append(f"{i+1} {doc[i][0]}:{doc[i][1]} got %{c}")
        short=len(doc)-len(got)
        if bad:
            rows.append((heard[ev],ev,fmt,"; ".join(bad)[:90],short))
rows.sort(reverse=True)
print(len(rows),'with a type or place that differs; events compared',sum(1 for e in signals if e in events and e not in fixes))
for r in rows[:int(sys.argv[1])]: print(*r)

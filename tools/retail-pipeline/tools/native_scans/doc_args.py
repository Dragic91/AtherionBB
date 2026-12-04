"""Documented arguments against what our natives read: a native reading fewer arguments than retail's Lua passes in its documented required list."""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import os,re,sys,collections
ROOT=ROOT_
DOC=ROOT+"/retail/wow-ui-source/Interface/AddOns/Blizzard_APIDocumentationGenerated"
SRC=REPO_+"/client/WoW/Source/Retail"
UI=ROOT+"/retail/wow-ui-source/Interface/AddOns"
def block(t,start):
    i=t.index("{",start);d=0;s=False
    for j in range(i,len(t)):
        c=t[j]
        if c=='"' and t[j-1]!=chr(92): s=not s
        if s: continue
        if c=="{": d+=1
        elif c=="}":
            d-=1
            if d==0: return t[i+1:j]
    return ""
funcs={}
for name in os.listdir(DOC):
    if not name.endswith(".lua"): continue
    t=open(os.path.join(DOC,name),encoding="utf-8",errors="replace").read()
    ns=re.search(r'Namespace = "(\w+)"',t); ns=ns.group(1) if ns else ""
    m=re.search(r"\bFunctions =",t)
    if not m: continue
    body=block(t,m.end())
    for f in re.finditer(r'Name = "(\w+)",\s*Type = "Function"',body):
        head=f.end();nxt=re.search(r'Name = "\w+",\s*Type = "Function"',body[head:])
        seg=body[head:head+nxt.start()] if nxt else body[head:]
        a=re.search(r"\bArguments =",seg)
        args=[]
        if a:
            args=re.findall(r'\{ Name = "(\w+)", Type = "\w+"[^}]*?Nilable = (true|false)',block(seg,a.end()))
        funcs[(ns,f.group(1))]=args
calls=collections.Counter()
for r,_,fs in os.walk(UI):
    if 'Deprecated' in r or 'APIDocumentation' in r: continue
    for f in fs:
        if f.endswith('.lua'):
            t=open(os.path.join(r,f),encoding='utf-8',errors='replace').read()
            for m in re.finditer(r'\b(?:(C_[A-Za-z0-9]+)\.)?([A-Za-z][A-Za-z0-9_]+)\s*\(',t): calls[(m.group(1) or '',m.group(2))]+=1
fn=re.compile(r"^(?:static )?int32_t (Script_\w+)\(lua_State\* (?:L|/\*L\*/)\) \{\n(.*?)^\}",re.S|re.M)
reg=re.compile(r'\{\s*"(\w+)"\s*,\s*&?(Script_\w+)\s*\}')
rep=[]
for r,_,fs in os.walk(SRC):
    for f in fs:
        if not f.endswith(".cpp"): continue
        t=open(os.path.join(r,f),encoding="latin-1").read().replace("\r\n","\n")
        bodies={m.group(1):m.group(2) for m in fn.finditer(t)}
        spaces={m.group(2):m.group(1) for m in re.finditer(r'"(C_\w+)"[^;\n]*?\b(k\w+)\b',t)}
        for tb in re.finditer(r"(k\w+)\[\] = \{(.*?)^\};",t,re.S|re.M):
            sp=spaces.get(tb.group(1),"C_"+tb.group(1)[1:])
            for name,script in reg.findall(tb.group(2)):
                if script not in bodies: continue
                args=funcs.get((sp,name)) or funcs.get(("",name))
                if not args: continue
                body=bodies[script]
                if len(body.strip())<10: continue
                req=[a for a,n in args if n=="false"]
                reads=[int(x) for x in re.findall(r"\(L, (\d+)",body)]
                top=max(reads) if reads else 0
                if "lua_gettop" in body or "Forward(" in body or "CallGameNative" in body or re.search(r"\b\w+\(L\)",body): continue
                if top<len(req) and len(req)>=1:
                    w=calls.get((sp,name),0)
                    rep.append((w,sp+"."+name,len(req),top,f,",".join(req)[:60]))
rep.sort(reverse=True)
print(len(rep))
for x in rep[:int(sys.argv[1])]: print(*x)

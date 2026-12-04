REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
# natives whose whole body returns constants, and tables with constant fields, in Retail/, weighed by calls in the shipped Lua
import os,re,collections,sys
ROOT=ROOT_
SRC=REPO_+"/client/WoW/Source/Retail"
UI=ROOT+"/retail/wow-ui-source/Interface/AddOns"
calls=collections.Counter()
for r,_,fs in os.walk(UI):
    if 'Deprecated' in r or 'APIDocumentation' in r: continue
    for f in fs:
        if f.endswith('.lua'):
            t=open(os.path.join(r,f),encoding='utf-8',errors='replace').read()
            for m in re.finditer(r'\b(?:C_[A-Za-z0-9]+\.)?([A-Za-z][A-Za-z0-9_]+)\s*\(',t):
                calls[m.group(1)]+=1
fn=re.compile(r'^int32_t (Script_\w+)\(lua_State\* L\) \{\n(.*?)^\}',re.S|re.M)
reg=re.compile(r'\{\s*"(\w+)"\s*,\s*&?(Script_\w+)\s*\}')
rows=[]
for r,_,fs in os.walk(SRC):
    for f in fs:
        if not f.endswith('.cpp'): continue
        t=open(os.path.join(r,f),encoding='latin-1').read().replace('\r\n','\n')
        names={}
        for m in reg.finditer(t): names.setdefault(m.group(2),m.group(1))
        for m in re.finditer(r'lua_register\(L, "(\w+)", &(Script_\w+)\)',t): names.setdefault(m.group(2),m.group(1))
        for m in fn.finditer(t):
            s,b=m.group(1),m.group(2)
            lines=[l for l in b.split('\n') if l.strip() and not l.strip().startswith('//')]
            if len(lines)>12: continue
            uses_state=re.search(r'->|::|lua_to|luaL_check|CallGame|lua_get|Game\w*\(|\w+\(L, *[0-9-]|Get\w+\(',b)
            pushes=re.findall(r'lua_push\w+\(L, *([^)]*)\)|PushBool\(L, *([^)]*)\)|PushNumber\(L, *([^)]*)\)',b)
            only_const=not uses_state and all(True for _ in pushes)
            if not uses_state:
                n=names.get(s,s.replace('Script_',''))
                rows.append((calls.get(n,0),n,f,' '.join(x.strip() for x in lines)[:110]))
rows.sort(reverse=True)
print(len(rows))
for r in rows[:int(sys.argv[1])]: print(r[0],r[1],r[2],'|',r[3])

"""3.3.5's own Lua against retail's for each native neither overrides: the names each gives the returned values, position by position. A native whose values moved shows here."""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import collections, glob, os, re, sys
B = chr(92)
ROOT = ROOT_
sys.path.insert(0, REPO_ + "/pipeline/tools")
import storm
UI = ROOT + "/retail/wow-ui-source/Interface/AddOns"
RETAIL = REPO_ + "/client/WoW/Source/Retail"
retail_names = set()
for r, _, fs in os.walk(RETAIL):
    for f in fs:
        if f.endswith((".cpp", ".inc")):
            t_=open(os.path.join(r, f), encoding="latin-1").read(); retail_names.update(re.findall(r'\{\s*"([A-Z]\w+)"\s*,\s*&', t_)); retail_names.update(re.findall(r'lua_register\(\w+, "([A-Z]\w+)"', t_)); retail_names.update(re.findall(r'SetField\(L, nullptr, "([A-Z]\w+)"', t_))
pat = re.compile(r"local\s+([A-Za-z_][\w]*(?:\s*,\s*[A-Za-z_][\w]*)+)\s*=\s*([A-Z][A-Za-z0-9_]+)\s*\(")
pat2 = re.compile(r"^\s*([A-Za-z_][\w]*(?:\s*,\s*[A-Za-z_][\w]*)+)\s*=\s*([A-Z][A-Za-z0-9_]+)\s*\(", re.M)


def harvest(t, out, where):
    for p in (pat, pat2):
        for m in p.finditer(t):
            names = [x.strip() for x in m.group(1).split(",")]
            if len(names) > len(out[m.group(2)][0]):
                out[m.group(2)] = (names, where)


old = collections.defaultdict(lambda: ([], ""))
D = ROOT + "/Azeroth Core Client/Data"
archives = []
for p in glob.glob(D + "/*.MPQ") + glob.glob(D + "/enUS/*.MPQ"):
    base = os.path.basename(p).lower()
    if base.startswith(("patch-e", "patch-b", "patch-d", "patch-m", "patch-n")):
        continue
    archives.append(p)
seen = {}
for p in archives:
    try:
        a = storm.Archive(p.replace("/", B))
    except OSError:
        continue
    for n in a.names("*.lua"):
        l = n.lower()
        if l.startswith("interface" + B):
            seen.setdefault(l, []).append((p, n))
    a.close()
print("3.3.5 lua", len(seen))
opened = {}
for l, items in seen.items():
    p, n = sorted(items, key=lambda x: ("patch" in os.path.basename(x[0]).lower()))[-1]
    if p not in opened:
        opened[p] = storm.Archive(p.replace("/", B))
    harvest(opened[p].read(n).decode("latin-1"), old, n.split(B)[-1])
new = collections.defaultdict(lambda: ([], ""))
for r, _, fs in os.walk(UI):
    if any(x in r for x in ("Deprecated", "APIDocumentation", "Classic", "Vanilla", "TBC", "Wrath", "Cata", "Mists")):
        continue
    for f in fs:
        if f.endswith(".lua"):
            harvest(open(os.path.join(r, f), encoding="utf-8", errors="replace").read(), new, f)
rows = []
for name in sorted(set(old) & set(new)):
    if name in retail_names:
        continue
    a, wa = old[name]
    b, wb = new[name]
    if [x.lower() for x in a] == [x.lower() for x in b]:
        continue
    rows.append((name, a, b, wa, wb))
print(len(rows))
for name, a, b, wa, wb in rows:
    print(name)
    print("   3.3.5 ", ",".join(a)[:150], "(" + wa[:22] + ")")
    print("   retail", ",".join(b)[:150], "(" + wb[:22] + ")")

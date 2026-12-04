"""Natives 3.3.5's own interface calls that retail's interface never calls, and our code never calls: a game native that
set state its own code reads (CombatTextSetActiveUnit left the floating combat text dead this way) would be among them.
usage: dropped_scan.py [name filter regex]"""
import collections, glob, os, re, sys
B = chr(92)
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = REPO
while not os.path.isdir(os.path.join(ROOT, "retail", "wow-ui-source")):
    ROOT = os.path.dirname(ROOT)
sys.path.insert(0, REPO + "/pipeline/tools")
import storm
SRC = REPO + "/client/WoW/Source"
CALL = re.compile(r"(?<![\.:\w])([A-Z][A-Za-z0-9_]+)\s*\(")

stock = {}
for d in ("Ui", "Object", "WowSvcs", "Console", "Sound", "Movement", "Magic"):
    for r, _, fs in os.walk(os.path.join(SRC, d)):
        for f in fs:
            if f.endswith(".cpp"):
                t = open(os.path.join(r, f), encoding="latin-1").read()
                for n in re.findall(r'\{\s*"([A-Z]\w+)"\s*,\s*&?\w*Script_\w+\s*\}', t):
                    stock[n] = f

retail = collections.Counter()
for r, _, fs in os.walk(ROOT + "/retail/wow-ui-source/Interface/AddOns"):
    for f in fs:
        if f.endswith((".lua", ".xml")):
            t = re.sub(r"--[^\n]*", "", open(os.path.join(r, f), encoding="utf-8", errors="replace").read())
            retail.update(CALL.findall(t))

ours = set()
for r, _, fs in os.walk(SRC + "/Retail"):
    for f in fs:
        if f.endswith((".cpp", ".inc")):
            ours.update(re.findall(r'"([A-Z]\w+)"', open(os.path.join(r, f), encoding="latin-1").read()))

old = collections.Counter()
seen = set()
D = ROOT + "/Azeroth Core Client/Data"
for p in glob.glob(D + "/*.MPQ") + glob.glob(D + "/enUS/*.MPQ"):
    base = os.path.basename(p).lower()
    if base.startswith(("patch-e", "patch-b", "patch-d", "patch-m", "patch-n")):
        continue
    try:
        a = storm.Archive(p.replace("/", B))
    except OSError:
        continue
    for n in a.names("*.lua"):
        l = n.lower()
        if l.startswith("interface" + B) and l not in seen:
            try:
                data = a.read(n).decode("latin-1")
            except Exception:
                continue
            seen.add(l)
            old.update(CALL.findall(re.sub(r"--[^\n]*", "", data)))
    a.close()

flt = re.compile(sys.argv[1]) if len(sys.argv) > 1 else None
rows = []
for n, c in old.items():
    if n in stock and n not in retail and n not in ours and (not flt or flt.search(n)):
        rows.append((c, n, stock[n]))
rows.sort(reverse=True)
print(len(seen), "3.3.5 files;", len(rows), "dropped")
for c, n, f in rows:
    print(c, n, f.replace(".cpp", ""))

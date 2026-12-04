"""Stock 3.3.5 natives that retail's Lua calls with more arguments than the native reads: another signature, the first arguments meaning something else."""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import collections, os, re, sys
ROOT = ROOT_
UI = ROOT + "/retail/wow-ui-source/Interface/AddOns"
BASES = ["WoW/Source/Ui", "WoW/Source/Object", "WoW/Source/Magic", "WoW/Source/WowSvcs", "WoW/Source/UIUtil"]
RETAIL = REPO_ + "/client/WoW/Source/Retail"
retail_names = set()
for r, _, fs in os.walk(RETAIL):
    for f in fs:
        if f.endswith((".cpp", ".inc")):
            retail_names.update(re.findall(r'"([A-Z]\w+)"', open(os.path.join(r, f), encoding="latin-1").read()))
fn = re.compile(r"^static int32_t Script_(\w+)\(lua_State\* (?:L|/\*L\*/)\) \{\n(.*?)^\}", re.S | re.M)
stock = {}
for b in BASES:
    for r, _, fs in os.walk(os.path.join(REPO_, "client", b)):
        for f in fs:
            if f.endswith(".cpp"):
                t = open(os.path.join(r, f), encoding="latin-1").read().replace("\r\n", "\n")
                for m in fn.finditer(t):
                    reads = [int(x) for x in re.findall(r"\(L, (\d+)", m.group(2))]
                    stock[m.group(1)] = (max(reads) if reads else 0, f)
pat = re.compile(r"(?<![\.:\w])([A-Z]\w+)\s*\(")


def args_at(t, i):
    depth = 1
    n = 0
    any_ = False
    in_s = None
    j = i
    while j < len(t) and depth:
        c = t[j]
        if in_s:
            if c == in_s and t[j - 1] != chr(92):
                in_s = None
        elif c in "\"'":
            in_s = c
            any_ = True
        elif c in "({[":
            depth += 1
            any_ = True
        elif c in ")}]":
            depth -= 1
        elif c == "," and depth == 1:
            n += 1
        elif not c.isspace():
            any_ = True
        j += 1
    return (n + 1) if any_ else 0


seen = collections.defaultdict(lambda: [0, "", ""])
for r, _, fs in os.walk(UI):
    if any(x in r for x in ("Deprecated", "APIDocumentation", "Classic", "Vanilla", "TBC", "Wrath", "Cata", "Mists")):
        continue
    for f in fs:
        if not f.endswith(".lua"):
            continue
        t = open(os.path.join(r, f), encoding="utf-8", errors="replace").read()
        for m in pat.finditer(t):
            name = m.group(1)
            if name in stock and name not in retail_names:
                n = args_at(t, m.end())
                if n > seen[name][0]:
                    line = t[t.rfind("\n", 0, m.start()) + 1:t.find("\n", m.start())].strip()
                    seen[name] = [n, f, line[:90]]
rows = [(v[0] - stock[k][0], k, v[0], stock[k][0], stock[k][1], v[1], v[2]) for k, v in seen.items() if v[0] > stock[k][0]]
rows.sort(reverse=True)
print(len(rows))
for d, k, n, s, f, w, line in rows[:int(sys.argv[1])]:
    print("%-30s lua %d reads %d | %s | %s" % (k, n, s, w[:26], line))

"""Our table-registered native bodies under Retail/ (the glue's left out), ranked by how often retail's shipped Lua calls the name.
Writes docs/verification/NATIVE_RANKS.tsv: rank, calls, name, Script_ function, file, lines. The committed file is the frozen list the
reading streams share: a new native added later does not move anyone's place.
usage: rank_list.py             the file
       rank_list.py LO HI [N]   print those ranks' bodies, N lines of each"""
import collections, os, re, sys
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ROOT = REPO
while not os.path.isdir(os.path.join(ROOT, "retail", "wow-ui-source")):
    ROOT = os.path.dirname(ROOT)
UI = ROOT + "/retail/wow-ui-source/Interface/AddOns"
SRC = REPO + "/client/WoW/Source/Retail"
OUT = REPO + "/docs/verification/NATIVE_RANKS.tsv"

calls = collections.Counter()
for r, _, fs in os.walk(UI):
    if "Deprecated" in r or "APIDocumentation" in r:
        continue
    for f in fs:
        if f.endswith(".lua"):
            t = re.sub(r"--[^\n]*", "", open(os.path.join(r, f), encoding="utf-8", errors="replace").read())
            for m in re.finditer(r"(?<![\.:\w])((?:C_[A-Za-z0-9]+\.)?[A-Z][A-Za-z0-9_]+)\s*\(", t):
                calls[m.group(1).split(".")[-1]] += 1

rows = []
for r, ds, fs in os.walk(SRC):
    ds.sort()
    if os.sep + "Glue" in r or "/Glue" in r:
        continue
    for f in sorted(fs):
        if not f.endswith(".cpp"):
            continue
        p = os.path.join(r, f)
        t = open(p, encoding="latin-1").read()
        bodies = {}
        for m in re.finditer(r"^(?:static\s+)?int32_t\s+(Script_\w+)\s*\(\s*lua_State\s*\*\s*\w*\s*\)\s*\{", t, re.M):
            i, d = m.end(), 1
            while i < len(t) and d:
                d += {"{": 1, "}": -1}.get(t[i], 0)
                i += 1
            bodies[m.group(1)] = t[m.start():i]
        seen = set()
        for m in re.finditer(r'\{\s*"(\w+)"\s*,\s*&(Script_\w+)\s*\}', t):
            n, fn = m.group(1), m.group(2)
            if (n, fn) in seen or fn not in bodies:
                continue
            seen.add((n, fn))
            rows.append((calls[n], n, fn, os.path.relpath(p, SRC).replace("\\", "/"), bodies[fn]))
rows.sort(key=lambda x: (-x[0], x[1], x[3]))

if len(sys.argv) > 2:
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    mx = int(sys.argv[3]) if len(sys.argv) > 3 else 24
    # the frozen order, read from the file: a body added since keeps out of the numbering
    order = []
    for line in open(OUT, encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        if c[0].isdigit():
            order.append((int(c[0]), c[2], c[3], c[4]))
    index = {(n, fn, f): b for _, n, fn, f, b in rows}
    for rank, n, fn, f in order:
        if lo <= rank <= hi:
            b = index.get((n, fn, f))
            lines = b.splitlines() if b else []
            print(f"### {rank} {n} {f.split('/')[-1]} ({len(lines)})")
            for l in lines[1:mx]:
                l = l.strip()
                if l and l != "}" and l not in ("return 1;", "lua_pushnil(L);", "return 0;"):
                    print(l[:125])
else:
    with open(OUT, "w", encoding="utf-8", newline="\n") as o:
        o.write("rank\tcalls\tname\tfunction\tfile\tlines\n")
        for i, (c, n, fn, f, b) in enumerate(rows, 1):
            o.write(f"{i}\t{c}\t{n}\t{fn}\t{f}\t{b.count(chr(10)) + 1}\n")
    print(len(rows), "written")

"""Natives whose return count is below what retail's own Lua destructures. A value retail reads and we never give is nil where retail computes."""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import collections, os, re, sys
ROOT = ROOT_
UI = ROOT + "/retail/wow-ui-source/Interface/AddOns"
BASES = [REPO_ + "/client/WoW/Source/Ui", REPO_ + "/client/WoW/Source/Object", REPO_ + "/client/WoW/Source/Magic",
         REPO_ + "/client/WoW/Source/WowSvcs", REPO_ + "/client/Engine/Source/Frame", REPO_ + "/client/WoW/Source/UIUtil", REPO_ + "/client/WoW/Source/Retail"]
wants = collections.defaultdict(lambda: [0, ""])
pat = re.compile(r"local\s+([A-Za-z_][\w]*(?:\s*,\s*[A-Za-z_][\w]*)+)\s*=\s*((?:C_[A-Za-z0-9]+\.)?[A-Z][A-Za-z0-9_]+)\s*\(")
sel = re.compile(r"select\s*\(\s*(\d+)\s*,\s*((?:C_[A-Za-z0-9]+\.)?[A-Z][A-Za-z0-9_]+)\s*\(")
for r, _, fs in os.walk(UI):
    if "Deprecated" in r or "APIDocumentation" in r or "Classic" in r or "Vanilla" in r or "TBC" in r or "Wrath" in r or "Cata" in r or "Mists" in r:
        continue
    for f in fs:
        if not f.endswith(".lua"):
            continue
        t = open(os.path.join(r, f), encoding="utf-8", errors="replace").read()
        for m in pat.finditer(t):
            n = m.group(1).count(",") + 1
            if n > wants[m.group(2)][0]:
                wants[m.group(2)] = [n, f + ":" + str(t.count("\n", 0, m.start()) + 1)]
        for m in sel.finditer(t):
            n = int(m.group(1))
            if n > wants[m.group(2)][0]:
                wants[m.group(2)] = [n, f + ":" + str(t.count("\n", 0, m.start()) + 1)]
fn = re.compile(r"^(?:static )?int32_t (\w+)\(lua_State\* (?:L|/\*L\*/)\) \{\n(.*?)^\}", re.S | re.M)
reg = re.compile(r'\{\s*"(\w+)"\s*,\s*&?(\w+)\s*\}')
found = {}
for base in BASES:
    retail = base.endswith("Retail")
    for r, _, fs in os.walk(base):
        for f in fs:
            if not f.endswith(".cpp"):
                continue
            t = open(os.path.join(r, f), encoding="latin-1").read().replace("\r\n", "\n")
            bodies = {m.group(1): m.group(2) for m in fn.finditer(t)}
            spaces = {}
            for m in re.finditer(r'"(C_\w+)"[^;\n]*?\b(k\w+)\b', t):
                spaces[m.group(2)] = m.group(1)
            for tb in re.finditer(r"(k\w+|s_\w+)\[\] = \{(.*?)^\};", t, re.S | re.M):
                prefix = spaces.get(tb.group(1)) or ("C_" + tb.group(1)[1:] if tb.group(1).startswith("k") else "")
                for name, script in reg.findall(tb.group(2)):
                    if script not in bodies:
                        continue
                    body = bodies[script]
                    rets = [int(x) for x in re.findall(r"\breturn (\d+);", body)]
                    delegates = bool(re.search(r"return (?!\d)\w+\(", body)) or "lua_gettop(L) -" in body or "return count" in body or "return results" in body or "return n" in body
                    top = max(rets) if rets else 0
                    for key in (name, prefix + "." + name):
                        if retail or key not in found:
                            if not (retail and key in found and found[key][2] == "retail" and found[key][0] >= top):
                                found[key] = (top, delegates, "retail" if retail else "stock", f, script)
out = []
for name, (n, where) in wants.items():
    if name in found:
        top, delegates, kind, f, script = found[name]
        if not delegates and top < n:
            out.append((n - top, name, n, top, kind, f, where))
out.sort(key=lambda x: (-x[0], x[1]))
print(len(out), "natives returning fewer than retail's Lua reads")
for d, name, n, top, kind, f, where in out[:int(sys.argv[1])]:
    print("%-44s retail reads %2d ours %2d %-6s %-30s %s" % (name, n, top, kind, f[:30], where[:44]))

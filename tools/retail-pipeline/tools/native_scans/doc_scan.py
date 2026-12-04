"""Retail's generated API documentation against our natives, by code: every documented function we implement in Retail/.
Reports, weighted by calls in the shipped Lua:
  RET   the Lua stack count returned differs from the documented returns
  FIELD a non-nilable field of a documented returned structure that our function (and helpers it calls in the same file, two levels) never sets
"""
REPO_ = __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__)))))
ROOT_ = REPO_
while not __import__("os").path.isdir(__import__("os").path.join(ROOT_, "retail", "wow-ui-source")):
    ROOT_ = __import__("os").path.dirname(ROOT_)
import collections, os, re, sys
ROOT = ROOT_
DOC = ROOT + "/retail/wow-ui-source/Interface/AddOns/Blizzard_APIDocumentationGenerated"
UI = ROOT + "/retail/wow-ui-source/Interface/AddOns"
SRC = REPO_ + "/client/WoW/Source/Retail"
ENG = REPO_ + "/client/Engine/Source"


def block(t, start):
    """the balanced {...} from the first { at or after start"""
    i = t.index("{", start)
    depth = 0
    in_str = False
    for j in range(i, len(t)):
        c = t[j]
        if c == '"' and t[j - 1] != chr(92):
            in_str = not in_str
        if in_str:
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return t[i + 1:j]
    return ""


funcs = {}
structs = {}
for name in os.listdir(DOC):
    if not name.endswith(".lua"):
        continue
    t = open(os.path.join(DOC, name), encoding="utf-8", errors="replace").read()
    ns = re.search(r'Namespace = "(\w+)"', t)
    ns = ns.group(1) if ns else ""
    m = re.search(r"\bFunctions =", t)
    if m:
        body = block(t, m.end())
        for f in re.finditer(r'Name = "(\w+)",\s*Type = "Function"', body):
            head = f.end()
            nxt = re.search(r'Name = "\w+",\s*Type = "Function"', body[head:])
            segment = body[head:head + nxt.start()] if nxt else body[head:]
            ret = re.search(r"\bReturns =", segment)
            returns = []
            if ret:
                for r in re.finditer(r'\{ Name = "(\w+)", Type = "(\w+)"(?:, Mixin = "\w+")?(?:, InnerType = "(\w+)")?, Nilable = (true|false)', block(segment, ret.end())):
                    returns.append((r.group(1), r.group(2), r.group(3), r.group(4) == "true"))
            funcs[(ns, f.group(1))] = returns
    m = re.search(r"\bTables =", t)
    if m:
        body = block(t, m.end())
        for s in re.finditer(r'Name = "(\w+)",\s*Type = "Structure"', body):
            fb = re.search(r"\bFields =", body[s.end():])
            if fb:
                fields = re.findall(r'\{ Name = "(\w+)", Type = "\w+"(?:, InnerType = "\w+")?(?:, Mixin = "\w+")?, Nilable = (true|false)', block(body[s.end():], fb.end()))
                structs[s.group(1)] = [n for n, nil in fields if nil == "false"]

calls = collections.Counter()
for r, _, fs in os.walk(UI):
    if "Deprecated" in r or "APIDocumentation" in r:
        continue
    for f in fs:
        if f.endswith(".lua"):
            t = open(os.path.join(r, f), encoding="utf-8", errors="replace").read()
            for m in re.finditer(r"\b(?:(C_[A-Za-z0-9]+)\.)?([A-Za-z][A-Za-z0-9_]+)\s*\(", t):
                calls[(m.group(1) or "", m.group(2))] += 1

fn = re.compile(r"^(?:static )?int32_t (Script_\w+)\(lua_State\* (?:L|/\*L\*/)\) \{\n(.*?)^\}", re.S | re.M)
reg = re.compile(r'\{\s*"(\w+)"\s*,\s*&?(Script_\w+)\s*\}')
regf = re.compile(r'lua_register\(L, "(\w+)", &(Script_\w+)\)')
setf = re.compile(r'SetField\(L, "(C_\w+)", "(\w+)", &(Script_\w+)\)')
report = []
seen = set()
for r, _, fs in os.walk(SRC):
    for f in fs:
        if not f.endswith(".cpp"):
            continue
        t = open(os.path.join(r, f), encoding="latin-1").read().replace("\r\n", "\n")
        bodies = {m.group(1): m.group(2) for m in fn.finditer(t)}
        helpers = {m.group(1): m.group(2) for m in re.finditer(r"^(?:static )?\w[\w:<>\*& ]* (\w+)\([^;\n]*\) \{\n(.*?)^\}", t, re.S | re.M)}
        tables = {}
        for m in re.finditer(r"(k\w+)\[\] = \{(.*?)^\};", t, re.S | re.M):
            tables[m.group(1)] = reg.findall(m.group(2))
        spaces = {}
        for m in re.finditer(r'"(C_\w+)"[^;\n]*?\b(k\w+)\b', t):
            spaces[m.group(2)] = m.group(1)
        triples = []
        for tname, items in tables.items():
            for name, script in items:
                triples.append((spaces.get(tname, "C_" + tname[1:]), name, script))
        triples += [("", m.group(1), m.group(2)) for m in regf.finditer(t)] + [(m.group(1), m.group(2), m.group(3)) for m in setf.finditer(t)]
        for space, name, script in triples:
            if space is None or not any(k[0] == space for k in funcs):
                docs = [(k, v) for k, v in funcs.items() if k[1] == name and not k[0]]
            else:
                docs = [(k, v) for k, v in funcs.items() if k[1] == name and k[0] == space]
            if not docs or script not in bodies:
                continue
            body = bodies[script]
            # helpers reached, two levels
            text = body
            level = body
            for _ in range(2):
                nxt = ""
                for h in set(re.findall(r"\b([A-Z]\w+)\(", level)):
                    if h in helpers:
                        nxt += helpers[h]
                text += nxt
                level = nxt
            returns_in = {int(x) for x in re.findall(r"\breturn (\d+);", body)}
            delegates = bool(re.search(r"return \w+\(", body))
            setfields = set(re.findall(r'"(\w+)"', text))
            for (ns, fname), rets in docs:
                if (f, name, ns) in seen:
                    continue
                seen.add((f, name, ns))
                weight = calls.get((ns, name), 0) + (calls.get(("", name), 0) if not ns else 0)
                required = sum(1 for x in rets if not x[3])
                total = len(rets)
                if returns_in and not delegates and total:
                    top = max(returns_in)
                    if top < required or top > total:
                        report.append((weight, "RET", f, ns, name, "ours %s, documented %d (%d required)" % (sorted(returns_in), total, required)))
                for rn, rt, inner, nil in rets:
                    st = structs.get(inner if rt == "table" and inner else rt)
                    if st:
                        missing = [x for x in st if x not in setfields]
                        if missing and len(missing) < len(st):
                            report.append((weight, "FIELD", f, ns, name, "%s lacks %s" % (inner or rt, " ".join(missing))))
report.sort(key=lambda x: -x[0])
print(len(funcs), "documented", len(structs), "structures", len(report), "reports")
with open(sys.argv[1], "w", encoding="utf-8") as o:
    for w, k, f, ns, n, d in report:
        o.write("%d\t%s\t%s\t%s.%s\t%s\n" % (w, k, f, ns, n, d))
for w, k, f, ns, n, d in report[:int(sys.argv[2])]:
    print(w, k, f.replace("Api.cpp", ""), ns + "." + n, d[:150])

"""Every Lua the client can load, through the client's own compiler: every global, C_ function, method and handler it calls exists in our tables or in shipped Lua, with the arguments our native needs and the values it destructures."""
import collections
import os
import re

import common
import uidata
from retail_db2 import Tables

BSL = common.BSL
STD = set("assert collectgarbage date error gcinfo getfenv getmetatable ipairs load loadfile loadstring module newproxy next pairs pcall print rawequal rawget rawset require select setfenv setmetatable tonumber tostring type unpack xpcall".split())
STD_TABLES = {"bit", "string", "math", "table", "coroutine", "debug", "os", "_G"}
STRING_METHODS = set("byte char dump find format gmatch gsub len lower match rep reverse sub upper".split())
REGISTER = re.compile(r'\b(?:REGISTER|RegisterTable|Register|RegisterFunctions)\s*\(\s*\w+\s*,\s*("(?:\w+)"|nullptr)\s*,\s*(\w+)')
SERVICE = re.compile(r"\b(C_\w+) = true")
# A native's required arguments: an unguarded luaL_check, or the usage error of a test of the argument.
CHECK = re.compile(r"luaL_check(?:number|integer|string|lstring|table|type)\s*\(\s*L\s*,\s*(\d+)")
USAGE = re.compile(r"if\s*\(\s*!\s*lua_is(?:number|string|table|function|boolean)\s*\(\s*L\s*,\s*(\d+)\s*\)\s*\)\s*\{?\s*(?:return\s+)?luaL_error")
RETURN = re.compile(r"\breturn\s+([^;]+);")


def services():
    """GlueAddOns.cpp BuildEnums: the namespaces every documented function of which is filled with its empty answer. game, glue."""
    text = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Core", "GlueAddOns.cpp"))
    glue = set(SERVICE.findall(text[text.index("local unbacked = {"):text.index("if __AtherionGame then unbacked")]))
    game = set(SERVICE.findall(text[text.index("if __AtherionGame then unbacked"):text.index("__AtherionPending = {}")]))
    pending = set(SERVICE.findall(text[text.index("__AtherionPending = {}"):text.index("local strings = {")]))
    # documented namespaces filled by name in the same text: if doc.Namespace == 'C_X' then
    named = set(re.findall(r"doc\.Namespace == '(C_\w+)'", text))
    return game | pending | named, glue | named


def namespaces_of(natives):
    """namespace -> names as REGISTER and its kin place them; "" the globals. Each table is its own file's."""
    placed = collections.defaultdict(set)
    tables_seen = set()
    by_file = collections.defaultdict(set)
    for key, table in natives.tables.items():
        by_file[key.split(":")[0]].update(table)
    for path in uidata.cpp_sources():
        rel = os.path.relpath(path, common.CLIENT).replace(os.sep, "/")
        text = common.read_text(path)
        for ns, table in REGISTER.findall(text):
            key = rel + ":" + table
            if key in natives.tables:
                tables_seen.add(key)
                placed[ns.strip('"') if ns != "nullptr" else ""].update(natives.tables[key])
        # lua_getglobal(L, "C_X"), then its table walked or its fields set: a file that names a namespace and registers a function places it there
        named = set(re.findall(r'"(C_\w+)"', text))
        if named:
            # the names may stand in pair tables walked by name (CalendarApi.cpp kSame): every identifier the file holds as a string
            held = set(re.findall(r'"([A-Za-z_][A-Za-z0-9_]*)"', text))
            for ns in named:
                placed[ns].update(held)
    return placed, tables_seen


def retail_surface():
    root = os.path.join(common.WORKSPACE, "retail", "ketho", "bir")
    names = set(re.findall(r'"([A-Za-z_][\w.]*)"', common.read_text(os.path.join(root, "GlobalAPI.lua"))))
    methods = set(re.findall(r'"([A-Za-z_]\w*)"', common.read_text(os.path.join(root, "WidgetAPI.lua")) + common.read_text(os.path.join(root, "ScriptObjectAPI.lua"))))
    events = set(re.findall(r'"([A-Z_0-9]+)"', common.read_text(os.path.join(root, "Events.lua"))))
    return {"globals": names, "methods": methods, "events": events}


def required_arguments(body):
    most = 0
    for m in CHECK.finditer(body):
        at = m.start()
        # a check inside a test of the argument's presence is not required
        before = body[max(0, at - 90):at]
        if re.search(r"(?:lua_gettop|lua_isnone|lua_isnoneornil|lua_isnil|lua_type)\s*\(", before):
            continue
        most = max(most, int(m.group(1)))
    for m in USAGE.finditer(body):
        most = max(most, int(m.group(1)))
    return most


def most_returned(body):
    """The largest fixed count a body returns, or None when any return is not a number (a helper's result, a counter)."""
    counts = []
    for value in RETURN.findall(body):
        value = value.strip()
        if value.isdigit():
            counts.append(int(value))
        elif value.startswith("luaL_error"):
            continue
        else:
            return None
    return max(counts) if counts else None


def run(result, shared):
    ui = uidata.interface(shared)
    natives = uidata.natives(shared)
    docs = uidata.documentation(shared)
    rows = uidata.records(shared)
    result.note("%d Lua files and %d XML files reachable by the tables of contents; %d chunks with inline handlers; %d records from the compiler" % (len(ui.lua), len(ui.xml), len(ui.chunks), len(rows)))

    # Lua inside our C++
    chunks = []
    folder = os.path.join(common.WORK, "embedded")
    os.makedirs(folder, exist_ok=True)
    for i, (rel, line, body) in enumerate(natives.embedded):
        disk = os.path.join(folder, "%d.lua" % i)
        with open(disk, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            f.write(body)
        chunks.append(("client/%s:%d" % (rel, line), disk))
    embedded = uidata.scan(chunks)
    result.note("%d Lua texts found inside our C++" % len(chunks))
    for x in embedded:
        if x[0] == "E" and not re.search(r"(near '<eof>'|'end' expected|unexpected symbol near '\.\.\.')", x[3]):
            result.fault("does not compile: %s: %s" % (x[1], x[3]))

    for x in rows:
        if x[0] == "E":
            result.fault("does not compile: %s: %s" % (x[1], x[3]))

    for who, target in ui.missing:
        result.fault("%s names %s, which no archive holds" % (who, target))
    for path, message in ui.bad_xml:
        result.fault("%s: the XML does not parse: %s" % (path, message))

    # what exists
    sets = {x[3] for x in rows if x[0] == "S"} | {x[3] for x in embedded if x[0] == "S"}
    keys = {x[3] for x in rows if x[0] == "K"} | {x[3] for x in embedded if x[0] == "K"}
    xml_names = set()
    xml_keys = set()
    for tree in ui.xml.values():
        for node in uidata.walk(tree):
            if "name" in node.attrs:
                xml_names.add(node.attrs["name"])
            for attr in ("parentKey", "parentArray"):
                if attr in node.attrs:
                    xml_keys.add(node.attrs[attr])
            if node.tag == "KeyValue" and "key" in node.attrs:
                xml_keys.add(node.attrs["key"])
    placed, tables_seen = namespaces_of(natives)
    literal = natives.literals
    global_names = literal | sets | xml_names | STD | placed.get("", set()) | {k for k in docs["functions"] if "." not in k}
    game_fill, glue_fill = services()
    fill = game_fill | glue_fill
    documented = docs["namespaces"]
    result.note("our tables: %d arrays placed by REGISTER, %d namespaces; documented filled: %d namespaces" % (len(tables_seen), len(placed), len(fill)))

    # strings the client defines from retail's tables
    tables = Tables()
    strings = {str(r.get("BaseTag")) for r in tables["GlobalStrings"]}
    colors = {str(r.get("LuaConstantName")) for r in tables["GlobalColor"]}
    native_text = set()
    for path in ("Interface\\FrameXML\\GlobalStrings.lua", "Interface\\GlueXML\\GlueStrings.lua", "Interface\\FrameXML\\FontStyles.xml"):
        data = shared.chain.read(path)
        if data:
            native_text.update(re.findall(r"^\s*([A-Za-z_]\w*)\s*=", data.decode("utf-8", "replace"), re.M))
    # retail_enums.py's file, walked at start by BuildEnums; GameErrors.inc's table gives LE_GAME_ERR_*
    data = shared.chain.read("Interface\\Atherion\\Enums.lua")
    if data:
        native_text.update(re.findall(r"^\s*([A-Za-z_]\w*)\s*=", data.decode("utf-8", "replace"), re.M))
    else:
        result.fault("Interface\\Atherion\\Enums.lua is in no archive")
    errors = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Core", "GameErrors.inc"))
    native_text.update("LE_GAME_" + n for n in re.findall(r'"(ERR_\w+)"', errors))
    readable = global_names | strings | colors | {c + "_CODE" for c in colors} | native_text | fill | set(placed) | documented.keys()

    def nil_call(kind, name, x):
        unresolved[(kind, name)].append("%s:%s" % (x[1], x[2]))

    unresolved = collections.defaultdict(list)
    reads = collections.defaultdict(list)
    short_args = collections.defaultdict(list)
    short_returns = collections.defaultdict(list)
    calls = 0
    for x in rows:
        if x[0] == "G":
            if x[3] not in readable:
                reads[x[3]].append("%s:%s" % (x[1], x[2]))
            continue
        if x[0] != "C":
            continue
        kind, name, nargs, nret = x[3], x[4], int(x[5]), int(x[6])
        calls += 1
        func = None
        if kind == "g":
            if name not in global_names:
                nil_call("global", name, x)
            funcs = natives.functions.get(name, ())
            func = next(iter(funcs)) if len(funcs) == 1 else None
        elif kind == "f":
            head, tail = name.split(".", 1)
            if head in STD_TABLES:
                continue
            if head.startswith("C_"):
                ours = tail in placed.get(head, ())
                filled = head in fill and tail in documented.get(head, ())
                if not ours and not filled and tail not in keys and tail not in natives.fields:
                    nil_call("C_", name, x)
                if ours:
                    funcs = natives.functions.get(tail, ())
                    func = next(iter(funcs)) if len(funcs) == 1 else None
            elif tail not in keys and tail not in literal and tail not in xml_keys:
                nil_call("field", name, x)
        elif kind == "m":
            if name not in keys and name not in literal and name not in xml_keys and name not in STRING_METHODS:
                nil_call("method", name, x)
            # a widget method's own arguments, self apart: only where no Lua defines the name and one C function answers it
            funcs = natives.functions.get(name, ())
            if nargs >= 0 and name not in keys and len(funcs) == 1:
                body = natives.bodies.get(next(iter(funcs))) or natives.bodies.get(next(iter(funcs)).split("::")[-1])
                if body:
                    needed = required_arguments(body[0]) - 1
                    if nargs < needed:
                        short_args[name].append("%s:%s passes %d, method %s (%s) needs %d" % (x[1], x[2], nargs, next(iter(funcs)), body[1], needed))
            continue
        else:
            continue
        if not func or func == "?" or func.startswith("Script_Nothing"):
            continue
        body = natives.bodies.get(func) or natives.bodies.get(func.split("::")[-1])
        if not body:
            continue
        needed = required_arguments(body[0])
        if nargs >= 0 and nargs < needed:
            short_args[name].append("%s:%s passes %d, %s (%s) needs %d" % (x[1], x[2], nargs, func, body[1], needed))
        if nret > 1:
            most = most_returned(body[0])
            if most is not None and most < nret:
                short_returns[name].append("%s:%s reads %d, %s (%s) returns at most %d" % (x[1], x[2], nret, func, body[1], most))

    # Retail's own surface (BlizzardInterfaceResources, retail/ketho/bir): a name retail's client has not got either is retail's own dead reference, not a fault of ours.
    surface = retail_surface()
    dead = {}
    for (kind, name), where in sorted(unresolved.items(), key=lambda kv: (kv[0][0], kv[1][0])):
        if kind in ("global", "C_") and name not in surface["globals"]:
            dead[name] = where
        elif kind == "method" and name not in surface["methods"]:
            dead[name] = where
        elif kind == "field":
            dead[name] = where
        else:
            result.fault("%s %s is retail's and defined by nothing here: %d calls: %s" % (kind, name, len(where), " ".join(where[:3])))
    result.note("%d calls walked; nil if reached, by no table or Lua: %d names" % (calls, len(unresolved)))
    for name, where in sorted(short_args.items()):
        result.fault("too few arguments: %s" % where[0])
    for name, where in sorted(short_returns.items()):
        result.fault("too few values: %s" % where[0])

    # handlers named in XML
    for path, line, handler, function, method in ui.handlers:
        if function and function not in global_names:
            if function in surface["globals"]:
                result.fault("%s:%d %s function=%s is retail's and defined by nothing here" % (path, line, handler, function))
            else:
                dead[function] = ["%s:%d" % (path, line)]
        if method and method not in keys and method not in literal and method not in xml_keys:
            result.fault("%s:%d %s method=%s is defined by nothing" % (path, line, handler, method))

    result.note("%d names retail's own client has not got either (no such native in BlizzardInterfaceResources' GlobalAPI, WidgetAPI): its Lua's dead references, no fault of ours" % len(dead))
    path = os.path.join(common.PIPELINE, "out", "offline", "lua_retail_dead_references.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for name, where in sorted(dead.items()):
            f.write("%s\t%d\t%s\n" % (name, len(where), " ".join(where[:3])))

    # a global read that is nil: not a nil call; a number or string that is missing. Counted and kept.
    nil_reads = {k: v for k, v in reads.items()}
    path = os.path.join(common.PIPELINE, "out", "offline", "lua_nil_globals.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for name, where in sorted(nil_reads.items(), key=lambda kv: -len(kv[1])):
            f.write("%s\t%d\t%s\n" % (name, len(where), " ".join(where[:3])))
    result.note("%d distinct global names read and set by nothing (nil on read): %s" % (len(nil_reads), path))

    # events: a name our tables cannot fire is silence, not an error
    registered = collections.defaultdict(list)
    for x in rows:
        if x[0] == "C" and x[3] == "m" and x[4] in ("RegisterEvent", "RegisterUnitEvent") and len(x) > 7 and x[7]:
            registered[x[7]].append("%s:%s" % (x[1], x[2]))
    known = {n for n in literal if n.isupper()}
    for path in uidata.cpp_sources():
        if os.path.basename(path).startswith(("ScriptEvents", "GlueScriptEvents")) or "Event" in os.path.basename(path):
            known.update(re.findall(r"\b(?:SCRIPT_EVENT_)?([A-Z][A-Z0-9_]{3,})\b", common.read_text(path)))
    surface = retail_surface()
    silent = {e: w for e, w in registered.items() if e not in known and e not in docs["events"]}
    # Registering a name nothing fires is silence, as in retail (FrameScript: an unknown name is not an error here); the panel's own wait never ends. Listed, not a fault,
    # unless retail's own list holds it: then a system of retail's waits on an event ours never sends.
    theirs = {e: w for e, w in silent.items() if e in surface["events"]}
    result.note("%d events registered by a literal; %d in neither our C++ nor retail's documentation; %d of those retail's own Events list holds" % (len(registered), len(silent), len(theirs)))
    for event, where in sorted(theirs.items()):
        result.fault("event %s is retail's, registered at %s, and our C++ never names it" % (event, where[0]))
    result.cannot("A name that exists is not a value that is right. A call inside `if X then` is counted as a nil call when X is defined by nothing; the waiver says so.")

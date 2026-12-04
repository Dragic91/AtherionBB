"""What Ascension's Manastorm interface needs from the rest of Ascension's interface, and what stands in for it in our client (S3 review
finding 1).

  python -I pipeline/tools/manastorm_ui_deps.py            writes docs/manastorm/data/ui_dependencies.tsv; exit 1 on a fault
  python -I pipeline/tools/manastorm_ui_deps.py --check    regenerates it in memory and compares it with the committed table, byte for byte
  python -I pipeline/tools/manastorm_ui_deps.py --check --mutate   the same with one row changed first (must fail)

The touch set: every file of the Ascension_Manastorm add-on (patch-B), FrameXML\\Util\\ManastormUtil.lua whole, and in every other interface
file of the official client that names Manastorm, the top-level statement (Lua) or element (XML) that names it -- the overlay. In it, every
global the code reads, calls or writes (a Lua lexer with block scopes: locals, parameters and loop variables are not globals; a table key
`{ name = ...}` and a field after `.` / `:` are not either), the first member of a global table (`C_LFG:CanUseManastorm`), and from the XML
every template (`inherits`), mixin (`mixin`, `MixinAndLoadScripts`), parent frame, font object and named frame.

Each name is looked up where it is defined:
  addon       the add-on or ManastormUtil defines it (ported with the add-on, S7);
  ascension   another file of Ascension's interface defines it (file:line of the first definition);
  stock       3.3.5's own FrameXML defines it (our game folder's stock archives);
  native      a native: 3.3.5's (the 32-bit reference capture client/Tools/Parity/ref_surface_32.txt), or Extensions.dll's (C_Manastorm);
and against retail's interface at our pinned build (wow-ui-source: its Lua and XML, and Blizzard_APIDocumentationGenerated's natives), which
our client runs whole (AGENTS.md story 70-72). Our client loads no Ascension FrameXML: its 3.3.5 scope reads stock FrameXML.toc only
(client/WoW/Source/Retail/Core/AddOnScope.cpp:683) and a player add-on loads only from a folder on disk (client/WoW/Source/UIUtil/AddOns.cpp:
1026-1036). So every name "ascension" defines and retail lacks is absent in our client until the port supplies it; the stand_in column says
what in our client does that job.
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import manastorm_ui as mui  # noqa: E402
import paths  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
DATA_OUT = os.path.join(REPO, "docs", "manastorm", "data")
RETAIL_UI = os.path.join(paths.WORKSPACE, "retail", "wow-ui-source", "Interface")
EXT_DLL = os.path.join(paths.WORKSPACE, "lanes", "ms-client-work", "ida", "Extensions.dll")   # the official client's copy (SHA-256 7f7505e2...)
DLL_REFERENCE = os.path.join(r"E:\WOW COA COMPILE SOURCE AND GAME\ascension-extensions-reconstruction-main", "docs", "DLL_REFERENCE.md")
REF_SURFACE = os.path.join(REPO, "client", "Tools", "Parity", "ref_surface_32.txt")
BSL = "\\"
ADDON = mui.ADDON
UTIL = "interface\\framexml\\util\\manastormutil.lua"

KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local", "nil", "not", "or", "repeat",
            "return", "then", "true", "until", "while"}
LUA_STD = {"_G", "assert", "collectgarbage", "error", "getfenv", "getmetatable", "ipairs", "next", "pairs", "pcall", "print", "rawequal",
           "rawget", "rawset", "select", "setfenv", "setmetatable", "tonumber", "tostring", "type", "unpack", "xpcall", "math", "string", "table",
           "coroutine", "os", "debug", "self", "format", "strsub", "strlen", "strlower", "strupper", "strfind", "strmatch", "gsub", "gmatch", "tinsert",
           "tremove", "wipe", "floor", "ceil", "abs", "min", "max", "sqrt", "random", "mod", "strjoin", "strsplit", "strtrim", "strrep", "tContains",
           "sort", "date", "time", "bit", "...", "arg", "max", "strbyte", "strchar", "sin", "cos", "tan", "exp", "log", "fmod", "deg", "rad"}

TOKEN = re.compile(r"""
    (?P<ws>\s+)
  | (?P<lcomment>--\[(?P<leq>=*)\[.*?\](?P=leq)\])
  | (?P<comment>--[^\n]*)
  | (?P<lstring>\[(?P<seq>=*)\[.*?\](?P=seq)\])
  | (?P<string>"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
  | (?P<number>0[xX][0-9a-fA-F]+|\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z_0-9]*)
  | (?P<op>\.\.\.|\.\.|==|~=|<=|>=|[-+*/%^\#<>=(){}\[\];:,.])
""", re.S | re.X)


def tokens(text):
    out, i, line = [], 0, 1
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m:
            i += 1
            continue
        kind = m.lastgroup if m.lastgroup not in ("leq", "seq") else None
        for k in ("ws", "lcomment", "comment", "lstring", "string", "number", "name", "op"):
            if m.group(k) is not None:
                kind = k
                break
        v = m.group(0)
        if kind not in ("ws", "comment", "lcomment"):
            out.append((kind, v, line))
        line += v.count("\n")
        i = m.end()
    return out


class Uses:
    """Every global a Lua chunk touches: name -> [(how, line)]; and the globals it defines."""

    def __init__(self):
        self.uses = collections.defaultdict(list)
        self.defs = {}

    def scan(self, text, base_line=1, scopes=None, keep=None):
        t = tokens(text)
        uses, defs = self.uses, self.defs
        if keep is not None:
            # the whole block is read for its scopes; only the kept lines' globals are recorded
            class Filtered(dict):
                pass
            self.uses, self.defs = collections.defaultdict(list), {}
        scopes = [set()] if scopes is None else scopes
        pending = []      # loop variables or parameters for the scope the next opener makes

        def local(n):
            return any(n in s for s in scopes)
        depth_brace = []  # inside a table constructor: a name followed by '=' right after '{' ',' ';' is a key
        i = 0
        while i < len(t):
            kind, v, line = t[i]
            line += base_line - 1
            prev = t[i - 1][1] if i else ""
            nxt = t[i + 1][1] if i + 1 < len(t) else ""
            if kind == "op":
                if v == "{":
                    depth_brace.append(True)
                elif v == "}":
                    if depth_brace:
                        depth_brace.pop()
                i += 1
                continue
            if kind != "name":
                i += 1
                continue
            if v in KEYWORDS:
                if v == "local":
                    if nxt == "function":
                        scopes[-1].add(t[i + 2][1])
                        i += 2
                        continue
                    j = i + 1
                    while j < len(t) and t[j][0] == "name":
                        scopes[-1].add(t[j][1])
                        if j + 1 < len(t) and t[j + 1][1] == ",":
                            j += 2
                        else:
                            break
                    i = j + 1
                    continue
                if v == "function":
                    # function [Name[.f]*[:m]] ( params )
                    j = i + 1
                    method = False
                    if j < len(t) and t[j][0] == "name":
                        n0 = t[j][1]
                        qual = n0
                        k = j + 1
                        while k + 1 < len(t) and t[k][1] in (".", ":"):
                            method = method or t[k][1] == ":"
                            qual += t[k][1] + t[k + 1][1]
                            k += 2
                        if not local(n0):
                            if qual == n0:
                                self.defs.setdefault(n0, line)
                            else:
                                self.uses[n0].append(("defines " + qual, line))
                                self.defs.setdefault(qual, line)
                        j = k
                    params = set(["self"] if method else [])
                    if j < len(t) and t[j][1] == "(":
                        k = j + 1
                        while k < len(t) and t[k][1] != ")":
                            if t[k][0] == "name" or t[k][1] == "...":
                                params.add(t[k][1])
                            k += 1
                        j = k
                    scopes.append(params)
                    i = j + 1
                    continue
                if v == "for":
                    j = i + 1
                    while j < len(t) and t[j][1] not in ("in", "="):
                        if t[j][0] == "name":
                            pending.append(t[j][1])
                        j += 1
                    i = j
                    continue
                if v in ("do", "then", "repeat"):
                    scopes.append(set(pending))
                    pending = []
                elif v in ("end", "until"):
                    if len(scopes) > 1:
                        scopes.pop()
                elif v in ("else", "elseif"):
                    if len(scopes) > 1:
                        scopes.pop()
                    if v == "else":
                        scopes.append(set())
                i += 1
                continue
            if prev in (".", ":"):
                i += 1
                continue
            if depth_brace and nxt == "=" and prev in ("{", ",", ";"):
                i += 1
                continue
            if local(v):
                i += 1
                continue
            how = "reads"
            if nxt in ("(", "{") or (i + 1 < len(t) and t[i + 1][0] in ("string", "lstring")):
                how = "calls"
            elif nxt == "=" and (i + 2 >= len(t) or t[i + 2][1] != "="):
                how = "writes"
                self.defs.setdefault(v, line)
            self.uses[v].append((how, line))
            if nxt in (".", ":") and i + 2 < len(t) and t[i + 2][0] == "name":
                member = v + nxt + t[i + 2][1]
                after = t[i + 3][1] if i + 3 < len(t) else ""
                self.uses[member].append(("calls" if after in ("(",) or (i + 3 < len(t) and t[i + 3][0] == "string") else
                                          "writes" if after == "=" else "reads", line))
            i += 1
        if keep is not None:
            for n, lst in self.uses.items():
                for how, ln in lst:
                    if any(a <= ln <= b for a, b in keep):
                        uses[n].append((how, ln))
            for n, ln in self.defs.items():
                if any(a <= ln <= b for a, b in keep):
                    defs.setdefault(n, ln)
            self.uses, self.defs = uses, defs
        return self


def statement_ranges(text, base_line=1):
    """(first, last) line of each statement that names Manastorm: from the line that names it down through every line indented deeper,
    and the line that closes it at its own indent (end, }, ), until, else, elseif) when it opens a block."""
    lines = text.split("\n")
    out = []

    def ind(l):
        return len(l) - len(l.lstrip(" \t").replace("\t", "    ")) if l.strip() else None
    for n, l in enumerate(lines):
        if not mentions(l):
            continue
        base = len(l) - len(l.lstrip())
        last = n
        for m in range(n + 1, len(lines)):
            ln = lines[m]
            if not ln.strip():
                continue
            d = len(ln) - len(ln.lstrip())
            if d > base:
                last = m
                continue
            if d == base and re.match(r"\s*(end\b|\}|\)|until\b)", ln):
                last = m
            break
        out.append((n + base_line, last + base_line))
    return out


# --- the definitions of an interface ------------------------------------------------------------------------------------------------------

NOT_NAMED = {"Attribute", "KeyValue", "Include", "Script"}   # elements whose name= is no global
DEF_LUA = re.compile(r"^(?:function\s+([A-Za-z_][\w]*(?:[.:][A-Za-z_]\w*)?)\s*\(|([A-Za-z_]\w*(?:\.[A-Za-z_]\w*)?)\s*=(?!=))", re.M)
DEF_XML = re.compile(r"<(\w+)\b[^>]*?\bname=\"([A-Za-z_]\w*)\"[^>]*?>", re.S)


def index_interface(files, read, prefix):
    """name -> (file:line, kind) for every global a Lua file defines at its top level (column 0) and every named XML element."""
    out = {}
    for key in sorted(files):
        name = files[key]
        if key.endswith(".lua"):
            text = read(name)
            for m in DEF_LUA.finditer(text):
                n = m.group(1) or m.group(2)
                if n in KEYWORDS or n.split(".")[0] in KEYWORDS:
                    continue
                out.setdefault(n, ("%s%s:%d" % (prefix, name, text.count("\n", 0, m.start()) + 1),
                                   "mixin" if re.search(r"Mixin$", n) else "function" if m.group(1) else "global"))
        elif key.endswith(".xml"):
            root, _ = mui.parse_xml(read(name).encode("utf-8"), name)

            def walk(node, parent_name):
                for k in node.kids:
                    n = k.get("name")
                    full = None
                    if n and k.tag not in NOT_NAMED:
                        full = n.replace("$parent", parent_name or "").replace("$Parent", parent_name or "")
                        if "$" not in full and re.match(r"^[A-Za-z_]\w*$", full):
                            kind = ("template" if (k.get("virtual") or "").lower() == "true" else "font" if k.tag in ("Font", "FontFamily")
                                    else "frame")
                            out.setdefault(full, ("%s%s:%d" % (prefix, name, k.line), kind))
                    walk(k, full if full else parent_name)
            walk(root, None)
    # a method defined as A:b is looked up as A.b
    return {k.replace(":", "."): v for k, v in reversed(list(out.items()))}


def game_files():
    """Retail's files the mainline game loads: every addon whose mainline toc lets it load in the game (no AllowLoad, Game or Both), its
    toc's lines whose conditions allow the mainline game, every XML's Include and Script followed (retail_ui_inventory.py's rules, read
    from wow-ui-source on disk). A glue-only addon (GlueParent, GlueXML) is not among them: the game's interface never sees it."""
    import retail_ui_inventory as inv
    disk = {}
    for root, _, names in os.walk(RETAIL_UI):
        for n in names:
            full = os.path.join(root, n)
            rel = os.path.relpath(full, os.path.dirname(RETAIL_UI)).replace(os.sep, "/").lower()
            disk[rel] = full

    def read(path):
        with open(disk[path], encoding="utf-8", errors="replace") as f:
            return f.read().lstrip("\ufeff")
    loaded = {}
    for addon in sorted(os.listdir(os.path.join(RETAIL_UI, "AddOns"))):
        low = addon.lower()
        toc = inv.mainline_toc(low, disk)
        if not toc:
            continue
        body = read(toc)
        directives, order, seen = {}, [], set()
        folder = "interface/addons/%s" % low

        def add(path):
            if path in seen:
                return
            seen.add(path)
            order.append(path)
            if path.endswith(".xml"):
                xml = re.sub(r"<!--.*?-->", "", read(path), flags=re.S)
                for m in re.finditer(r"<(Include|Script)\b[^>]*\bfile\s*=\s*\"([^\"]+)\"", xml):
                    found = inv.resolve(m.group(2), os.path.dirname(path), disk)
                    if found:
                        add(found)
        for line in body.splitlines():
            if line.startswith("##"):
                m = re.match(r"##\s*([A-Za-z-]+)\s*:\s*(.*)", line)
                if m:
                    directives[m.group(1).lower()] = m.group(2).strip()
                continue
            if not line.strip() or line.startswith("#") or not inv.line_allowed(line):
                continue
            found = inv.resolve(re.sub(r"\[(?!Family\]|Game\])[^\]]*\]", "", line).strip(), folder, disk)
            if found:
                add(found)
        if not inv.game_addon(directives):
            continue
        for path in order:
            if path.endswith((".lua", ".xml")):
                loaded[path.replace("/", BSL)] = disk[path]
    return loaded


def retail_index():
    files, docs = game_files(), {}
    GAME_FILES.clear()
    GAME_FILES.update(files)
    idx = index_interface(files, lambda p: open(p, encoding="utf-8-sig", errors="replace").read(), "")
    out = {k: (os.path.relpath(v[0].rsplit(":", 1)[0], os.path.dirname(RETAIL_UI)).replace("/", BSL) + ":" + v[0].rsplit(":", 1)[1], v[1])
           for k, v in idx.items()}
    gen = os.path.join(RETAIL_UI, "AddOns", "Blizzard_APIDocumentationGenerated")
    for n in sorted(os.listdir(gen)) if os.path.isdir(gen) else []:
        if not n.endswith(".lua"):
            continue
        text = open(os.path.join(gen, n), encoding="utf-8", errors="replace").read()
        ns = re.search(r'Namespace\s*=\s*"(\w+)"', text)
        fb = re.search(r"Functions\s*=\s*\{(.*?)\n\t\},\n\n\tEvents", text, re.S) or re.search(r"Functions\s*=\s*\{(.*)", text, re.S)
        for m in re.finditer(r'Name\s*=\s*"(\w+)",\s*Type\s*=\s*"Function"', fb.group(1) if fb else ""):
            full = (ns.group(1) + "." + m.group(1)) if ns else m.group(1)
            docs.setdefault(full, "native (%s)" % n)
        if ns:
            docs.setdefault(ns.group(1), "native namespace (%s)" % n)
        for m in re.finditer(r'Name\s*=\s*"(\w+)",\s*Type\s*=\s*"Enumeration"', text):
            docs.setdefault("Enum." + m.group(1), "Enum.%s (%s; our client builds Enum from the documentation)" % (m.group(1), n))
            docs.setdefault("Enum", "Enum (built from Blizzard_APIDocumentationGenerated)")
    return out, docs


def ext_natives():
    """Natives Extensions.dll registers: the reconstruction's table (docs/DLL_REFERENCE.md), each name found as a string in the official
    build's bytes (a name the official DLL lacks is not counted)."""
    out = {}
    if not (os.path.exists(DLL_REFERENCE) and os.path.exists(EXT_DLL)):
        return out
    blob = open(EXT_DLL, "rb").read()
    for line in open(DLL_REFERENCE, encoding="utf-8", errors="replace"):
        m = re.match(r"^\| `([A-Za-z_][\w.:]*)` \| (world|glue|both)[^|]*\|", line)
        if m:
            n = m.group(1)
            leaf = re.split(r"[.:]", n)[-1].encode()
            if b"\0" + leaf + b"\0" in blob:
                out.setdefault(n.replace(":", "."), "Extensions.dll native, in the official build's strings; the reconstruction's docs/DLL_REFERENCE.md")
                if "." in n or ":" in n:
                    out.setdefault(re.split(r"[.:]", n)[0], "Extensions.dll native namespace")
    return out


def ref_natives():
    out = set()
    if os.path.exists(REF_SURFACE):
        for line in open(REF_SURFACE, encoding="utf-8", errors="replace"):
            p = line.split()
            if len(p) == 2 and p[0] in ("G", "N"):
                out.add(p[1])
                if p[0] == "N":
                    out.add(p[1].split(".")[0])
    return out


# --- the touch set -----------------------------------------------------------------------------------------------------------------------

def top_blocks(text):
    """(first line, last line, text) of each top-level Lua statement: a block starts on a line with no indent and runs while the depth is
    above zero (Ascension's files are formatted so; a statement's continuation lines are indented)."""
    lines = text.split("\n")
    out, cur, start = [], [], 1
    depth = 0
    for n, l in enumerate(lines, 1):
        if depth == 0 and l and not l[0].isspace() and not l.startswith(("end", "}", ")", "--")) and cur:
            out.append((start, n - 1, "\n".join(cur)))
            cur, start = [], n
        if not cur:
            start = n
        cur.append(l)
        for kind, v, _ in tokens(l):
            if kind == "name" and v in ("function", "do", "then", "repeat"):
                depth += 1
            elif kind == "name" and v in ("end", "until"):
                depth -= 1
            elif kind == "name" and v == "elseif":
                depth -= 1
            elif v in ("{", "("):
                depth += 1
            elif v in ("}", ")"):
                depth -= 1
        depth = max(depth, 0)
    if cur:
        out.append((start, len(lines), "\n".join(cur)))
    return out


def xml_elements(root):
    for k in root.kids:
        yield k
        yield from xml_elements(k)


def mentions(s):
    return "anastorm" in s.lower()


def touch_set(ui):
    """[(file, kind, line, text-or-node, who)]: the add-on and ManastormUtil whole, the overlay's Manastorm statements and elements."""
    out = []
    for key in mui.manastorm_keys(ui):
        name = ui.files[key]
        own = key.startswith(ADDON) or key == UTIL
        who = "add-on" if key.startswith(ADDON) else "ManastormUtil" if key == UTIL else "overlay"
        data = ui.coa.read(name)
        if key.endswith(".lua"):
            text = data.decode("utf-8", "replace")
            if own:
                out.append((name, "lua", 1, text, who))
            else:
                for a, b, block in top_blocks(text):
                    if mentions(block):
                        out.append((name, "lua", a, (block, statement_ranges(block, a)), who))
        elif key.endswith(".xml"):
            root, _ = mui.parse_xml(data, name)
            if own:
                out.append((name, "xml", 0, root, who))
            else:
                for top in root.kids:
                    for el in [top] + list(xml_elements(top)):
                        # the smallest elements that name Manastorm: an element whose own attributes or text do
                        own_text = " ".join(el.a.values()) + " " + (el.text or "")
                        if mentions(own_text):
                            out.append((name, "xml", el.line, el, who))
        elif key.endswith(".toc") and own:
            out.append((name, "toc", 1, data.decode("utf-8", "replace"), who))
    return out


def xml_uses(node, file, uses_xml, lua_uses):
    """Templates, mixins, parents, font objects of an XML subtree; its scripts' Lua."""
    def add(name, how, line):
        uses_xml[name].append((how, "%s:%d" % (file, line)))
    for el in [node] + list(xml_elements(node)):
        for t in [x.strip() for x in (el.get("inherits") or "").split(",") if x.strip()]:
            add(t, "inherits", el.line)
        for t in [x.strip() for x in (el.get("mixin") or "").split(",") if x.strip()]:
            add(t, "mixin", el.line)
        for attr in ("parent", "font", "fontObject", "normalFont", "highlightFont", "disabledFont"):
            v = el.get(attr)
            if v and re.match(r"^[A-Za-z_]\w*$", v) and "$" not in v:
                add(v, attr, el.line)
        if el.tag in ("NormalFont", "HighlightFont", "DisabledFont") and el.get("style"):
            add(el.get("style"), "font style", el.line)
        for attr in ("function", "method"):
            v = el.get(attr)
            if v and attr == "function":
                add(v, "script function", el.line)
        if el.tag.startswith("On") and (el.text or "").strip():
            lua_uses.append((file, el.line, el.text))


def build():
    ui = mui.Interface()
    asc = index_interface(ui.files, lambda n: ui.coa.read(n).decode("utf-8-sig", "replace"), "")
    strings = dict((k, "Interface\\FrameXML\\GlobalStrings.lua") for k in ui.strings)
    gs = mc.Dbc(ui.coa.read("DBFilesClient\\GlobalStrings.dbc"), "GlobalStrings")
    for i in range(gs.count):
        strings.setdefault(gs.str(i, 2), "DBFilesClient\\GlobalStrings.dbc row %d (%s)" % (gs.u32(i, 0), os.path.basename(
            ui.coa.order[ui.coa.where()["dbfilesclient\\globalstrings.dbc"][0]])))
    stock = mc_stock_index()
    retail, docs = retail_index()
    natives = ref_natives()
    ext = ext_natives()
    frames = set(re.findall(r'\{ "([A-Za-z_]\w*)", "', open(SCOPE_FRAMES, encoding="utf-8").read())) if os.path.exists(SCOPE_FRAMES) else set()
    ts = touch_set(ui)
    uses = collections.defaultdict(list)   # name -> [(how, where, who)]
    addon_defs = {}
    for file, kind, line, obj, who in ts:
        if kind == "lua":
            if isinstance(obj, tuple):
                u = Uses().scan(obj[0], line, keep=obj[1])
            else:
                u = Uses().scan(obj, line)
            for n, lst in u.uses.items():
                for how, ln in lst:
                    uses[n].append((how, "%s:%d" % (file, ln), who))
            if who != "overlay":
                for n, ln in u.defs.items():
                    addon_defs.setdefault(n, "%s:%d" % (file, ln))
            else:
                for n, ln in u.defs.items():
                    uses[n].append(("defines (overlay)", "%s:%d" % (file, ln), who))
        elif kind == "xml":
            ux, lu = collections.defaultdict(list), []
            xml_uses(obj, file, ux, lu)
            for n, lst in ux.items():
                for how, where in lst:
                    uses[n].append((how, where, who))
            for f, ln, text in lu:
                u = Uses().scan(text, ln, keep=statement_ranges(text, ln) if who == "overlay" else None)
                for n, lst in u.uses.items():
                    for how, l2 in lst:
                        uses[n].append((how + " (script)", "%s:%d" % (f, l2), who))
            if who != "overlay":
                for el in [obj] + list(xml_elements(obj)):
                    n = el.get("name")
                    if n and "$" not in n:
                        addon_defs.setdefault(n, el.where())
            else:
                for el in [obj]:
                    n = el.get("name")
                    if n and "$" not in n and el.tag not in NOT_NAMED:
                        uses[n].append(("defines (overlay element)", el.where(), who))
    # a member row (A.b, A:b) is kept only where its definition is found; otherwise its uses count under A (a frame's or a string's method)
    known = set(asc) | set(stock) | set(retail) | set(docs) | set(ext) | {k.replace(":", ".") for k in addon_defs}
    for n in [x for x in list(uses) if ("." in x or ":" in x)]:
        q = n.replace(":", ".")
        base = re.split(r"[.:]", n)[0]
        if q not in known and not q.startswith("C_Manastorm."):
            uses[base].extend((h + " (member)", w, who) for h, w, who in uses.pop(n))
    try:
        import retail_db2
        tables = retail_db2.Tables()
        for row in tables["GlobalStrings"].rows.values():
            docs.setdefault(row["BaseTag"], "retail GlobalStrings table (our client registers it: Retail/Core/InterfaceApi.cpp)")
        for row in tables["GlobalColor"].rows.values():
            docs.setdefault(row["LuaConstantName"], "retail GlobalColor table (C_UIColor: Retail/Core/InterfaceApi.cpp)")
    except Exception as e:   # the download cache absent: strings are then looked up in retail's Lua only (said in the output)
        print("retail GlobalStrings / GlobalColor not read: %s" % e)
    rows = []
    for n, lst in uses.items():
        if n in LUA_STD or n in KEYWORDS:
            continue
        base = n.split(".")[0].split(":")[0]
        if n != base and base in LUA_STD:
            continue
        kinds_used = sorted({h for h, _, _ in lst})
        whos = sorted({w for _, _, w in lst})
        first = min(lst, key=lambda x: (x[1].split(":")[0], int(x[1].rsplit(":", 1)[1])))
        q = n.replace(":", ".") if ":" in n else n
        if n in addon_defs or q in addon_defs or q in {k.replace(":", ".") for k in addon_defs}:
            defined, kind = "addon " + (addon_defs.get(n) or addon_defs.get(q) or {k.replace(":", "."): v for k, v in addon_defs.items()}[q]), "the port's own"
        elif n in asc or q in asc:
            loc, kind = asc.get(n) or asc.get(q)
            defined = "ascension " + loc
        elif n in strings:
            defined, kind = "ascension " + strings[n], "string"
        elif n in stock or q in stock:
            loc, kind = stock.get(n) or stock.get(q)
            defined = "stock " + loc
        elif (q in natives or n in natives) and not q.startswith("C_"):
            # the 32-bit reference was captured with Ascension's wardrobe version.dll loaded: its globals are 3.3.5's (that DLL added C_ tables)
            defined, kind = "native 3.3.5 (ref_surface_32.txt)%s" % (": Extensions.dll registers one of the same name too" if q in ext else ""), "native"
        elif q.startswith("C_Manastorm"):
            defined, kind = "native Extensions.dll (C_Manastorm, natives table 0x105F0490; MANASTORM_ASSET_INVENTORY.md)", "native"
        elif q in ext or n in ext:
            defined, kind = "native Extensions.dll (the official build holds the name; listed in the reconstruction's docs/DLL_REFERENCE.md)", "native"
        elif re.match(r"^[A-Z][A-Z0-9_]+$", n):
            defined, kind = "undefined in every interface file (a global string or constant no file defines: nil at run time)", "string"
        else:
            defined, kind = "undefined in every interface file", "unknown"
        if kind == "unknown" and any(h.startswith("writes") or h.startswith("defines") for h in kinds_used):
            kind = "global (the overlay sets it)"
        if "GlobalStrings" in defined:
            kind = "string"
        if kind in ("function", "global") and re.search(r"Mixin$", base):
            kind = "mixin"
        if any(h in ("inherits",) for h in kinds_used) and kind not in ("the port's own",):
            kind = "template"
        if any(h == "mixin" for h in kinds_used) and kind not in ("the port's own",):
            kind = "mixin"
        scope_at, scope_file = scope_resolve(n, q, kind, stock, retail, docs, natives, frames)
        if not scope_at and defined.startswith("addon"):
            scope_at = "the add-on's own"
        if not scope_at and defined.startswith("native"):
            scope_at = "the port's native" if q.startswith("C_Manastorm") else "absent: an Ascension native"
        if not scope_at:
            scope_at = "absent in the scope (the port supplies it)"
        r_loc = retail.get(n) or retail.get(q) or docs.get(q) or docs.get(n)
        if isinstance(r_loc, tuple):
            r_loc = "%s (%s)" % (r_loc[0], r_loc[1])
        si = stand_in(n, defined, r_loc, kind, first[1])
        files = {u.rsplit(":", 1)[0].lower() for _, u, _ in lst}
        why_not = {NOT_PORTED_FILES[f] for f in files if f in NOT_PORTED_FILES}
        if why_not and all(f in NOT_PORTED_FILES for f in files) and not defined.startswith(("addon", "native")) and not (r_loc and r_loc != "-"):
            # every use of the name is in a file of a system the port does not carry: nothing supplies it
            si = "not supplied: " + "; ".join(sorted(why_not))
            scope_at = "not supplied (" + "; ".join(sorted(why_not)) + ")"
        rows.append({"name": n, "kind": kind, "used_as": ",".join(kinds_used)[:120], "first_use": first[1], "uses": len(lst),
                     "used_by": ",".join(whos), "defined_in": defined, "retail": r_loc or "-", "stand_in": si,
                     "in_the_3_3_5_scope": scope_at, "scope_file": scope_file})
    rows.sort(key=lambda r: (r["defined_in"].split(" ")[0], r["name"].lower()))
    VISIBLE.clear()
    VISIBLE.update(k.lower() for k in STOCK_FILES)
    VISIBLE.update(k.lower() for k in GAME_FILES)
    return rows, ts, len(asc), len(stock), len(retail), len(docs)


VISIBLE = set()
GAME_FILES = {}


def mc_stock_index():
    """3.3.5's FrameXML as the 3.3.5 scope loads it: FrameXML_CreateFrames("Interface\\FrameXML\\FrameXML.toc") (AddOnScope.cpp:683), every
    XML's Include and Script followed. GlueXML and the Blizzard_ add-ons are not in it."""
    import manastorm_assets as ma
    chain = ma.stock_chain()
    where = chain.where()
    files, order = {}, []

    def text(key):
        data = chain.read(where[key][1]) if key in where else None
        return data.decode("utf-8-sig", "replace") if data else ""

    def add(key):
        if key in files or key not in where:
            return
        files[key] = where[key][1]
        if key.endswith(".xml"):
            for m in re.finditer(r"<(Include|Script)\b[^>]*\bfile\s*=\s*\"([^\"]+)\"", re.sub(r"<!--.*?-->", "", text(key), flags=re.S)):
                add((key.rsplit(BSL, 1)[0] + BSL + m.group(2).replace("/", BSL)).lower())
    for line in text("interface\\framexml\\framexml.toc").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            add(("interface\\framexml\\" + line.replace("/", BSL)).lower())
    STOCK_FILES.clear()
    STOCK_FILES.update(files)
    return index_interface(files, lambda n: chain.read(n).decode("utf-8-sig", "replace"), "")


STOCK_FILES = {}
TEMPLATE_SUPPORT = ("UIPanelTemplates.lua", "MoneyFrame.lua", "ItemButtonTemplate.lua", "ActionButton.lua", "SecureTemplates.lua",
                    "UnitFrame.lua", "GameTooltip.lua", "OptionsPanelTemplates.lua", "OptionsFrameTemplates.lua", "AutoComplete.lua")
SCOPE_FRAMES = os.path.join(REPO, "client", "WoW", "Source", "Retail", "Core", "AddOnScopeFrames.inc")


def scope_resolve(n, q, kind, stock, retail, docs, natives, frames):
    """Where the 3.3.5 scope finds a name (client/WoW/Source/Retail/Core/AddOnScope.cpp): in the scope first -- the game's natives retail
    replaced (CopyReplacedNatives), 3.3.5 FrameXML's strings always, its template-support functions (TemplateSupport, :451-467) and
    GetBindingText even where retail has the name, its other names only where retail has not, its frames retail lacks made hidden
    (AddOnScopeFrames.inc) -- then the shared globals: retail's interface and natives."""
    s = stock.get(n) or stock.get(q)
    if s and s[1] == "frame":
        s = None   # the scope loads 3.3.5's FrameXML for its templates only (FrameXML_SetTemplatesOnly): no frame of it is made
    r = retail.get(n) or retail.get(q)
    d = docs.get(q) or docs.get(n)
    # a game native: a global C function of the 32-bit capture, not a C_ table (those were the old wardrobe DLL's) and not a name 3.3.5's
    # FrameXML defines in Lua (the capture saw Lua functions some DLL had wrapped in C)
    native = "." not in q and not q.startswith("C_") and (n in natives) and not s
    if native and (r or d):
        return "scope: the game's native (the scope's copy of what retail replaced)", ""
    if s:
        loc, k = s
        support = any(loc.rsplit(":", 1)[0].lower().endswith(BSL + f.lower()) for f in TEMPLATE_SUPPORT) and k in ("function", "mixin")
        if kind == "string" or k == "global" and re.match(r"^[A-Z][A-Z0-9_]*$", n) or support or n == "GetBindingText" or not (r or d):
            return "scope: 3.3.5 FrameXML %s" % loc, loc.rsplit(":", 1)[0]
    if r:
        return "shared: retail %s" % r[0], r[0].rsplit(":", 1)[0]
    if d:
        return "shared: retail %s" % d, ""
    if native:
        return "scope/shared: the game's native", ""
    if n in ("UIParent", "WorldFrame"):
        return "shared: the client's own frame (made natively before retail's interface loads)", ""
    if n in frames:
        return "scope: a 3.3.5 frame retail lacks, made hidden on first read (AddOnScopeFrames.inc)", ""
    return "", ""


# what in our client does an Ascension FrameXML system's job (our client runs retail's interface whole)
SYSTEMS = [
    (r"(?i)toast|Notification", "retail's alert system (AlertFrame, Blizzard_FrameXMLUtil AlertFrameSystems): the port's toast is an alert "
                                "subsystem of its own, as retail adds one per kind (S7)"),
    (r"(?i)staticpopup", "retail's StaticPopup (Blizzard_StaticPopup / _Game: StaticPopupDialogs, StaticPopup_Show): the port registers its "
                         "dialogs in it"),
    (r"(?i)minimap|tracking", "retail's minimap (MinimapCluster) and its tracking menu (Blizzard_Minimap: the Menu API): the port adds its "
                              "Leave entry there"),
    (r"(?i)paperdoll|stat(s)?panel|ascension_characterframe", "retail's character panel (PaperDollFrame, PAPERDOLL_STATCATEGORIES): the port "
                                                              "adds a stat category"),
    (r"(?i)c_lfg|ascension_lfg|ascension_pve|pvefr", "retail's group finder (PVEFrame, GroupFinderFrame): the port adds its queue as a tab"),
    (r"(?i)uiparent|loadui|uiparentloadaddon", "retail's UIParent and its load-on-demand (UIParentLoadAddOn, C_AddOns.LoadAddOn)"),
    (r"(?i)Ascension_POI|MapPOI", "retail's map pins (Blizzard_SharedMapDataProviders: AreaPOI pins): the port's vendor pins as map POIs"),
    (r"(?i)combo", "retail's class power bars (ClassResourceBar): the cache clear on a run's change is the port's"),
]


# The touch-set files of systems the port does not carry: a name used only there is supplied by nothing (S3 review 6, finding 7)
NOT_PORTED_FILES = {
    "interface\\addons\\ascension_vanitycollection\\vanitystore.lua":
        "Ascension's shop, not ported (MANASTORM_REWARDS.md P5: the Manastorm vanity filter, never bought)",
    "interface\\addons\\ascensionui\\gossips\\prestigemode.lua":
        "Ascension's prestige mode, not ported (MANASTORM_SERVER_PORT.md: mod-coa-prestige not ported)",
}


def stand_in(n, defined, retail, kind, first_use=""):
    if defined.startswith("addon"):
        return "the port's own add-on (S7), on retail's interface"
    if retail and retail != "-":
        if defined.startswith("native"):
            return "retail's native of the same name (our client registers retail's natives)"
        return "retail's own %s of the same name (our client runs retail's interface whole)" % kind
    if defined.startswith("native Extensions") and n.startswith("C_Manastorm"):
        return "the port's native C_Manastorm (client/WoW/Source/Retail/Game/World/RunApi.cpp, D 9; MANASTORM_SERVER_PORT.md; ui_natives.tsv)"
    if defined.startswith("native Extensions"):
        return ("absent: an Ascension native (Extensions.dll) our client never had; the port calls our client's equivalent or supplies it "
                "(S7)")
    if defined.startswith("native"):
        return "3.3.5's native, still in our client (retail's interface keeps the game's natives in Atherion.GameNatives)"
    if defined.startswith("stock"):
        return ("absent on retail's interface; 3.3.5's (the 3.3.5 scope library, AddOnScope.cpp:683) if the port ran as a 3.3.5 add-on: "
                "the port supplies it")
    src = defined.split(" ", 1)[1] if " " in defined else ""
    for pat, what in SYSTEMS:
        if (re.search(pat, first_use) if kind == "string" else (re.search(pat, n) or re.search(pat, src))):
            return what
    if kind == "string":
        return "absent: the port's own string (its GlobalStrings rows, S7)"
    return "absent in our client: the port supplies it (Ascension's own interface code, not loaded by our client)"


def render(rows):
    cols = ["name", "kind", "used_as", "first_use", "uses", "used_by", "defined_in", "retail", "in_the_3_3_5_scope", "stand_in"]
    out = ["\t".join(cols)]
    for r in rows:
        out.append("\t".join(str(r[c]).replace("\t", " ").replace("\n", " ") for c in cols))
    return "\n".join(out) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    rows, ts, n_asc, n_stock, n_retail, n_docs = build()
    if a.mutate:
        for r in rows:
            if r["name"] == "HideUIPanel":
                r["scope_file"] = "Interface\\AddOns\\Blizzard_GlueParent\\Mainline\\GlueParent.lua"
                r["in_the_3_3_5_scope"] = "shared: retail " + r["scope_file"] + ":813"
        print("MUTATION: HideUIPanel resolved to retail's glue file GlueParent.lua")
    faults = [r["name"] for r in rows if r["defined_in"].startswith("undefined") and r["kind"] == "unknown" and "overlay" not in r["used_by"]]
    unseen = ["%s -> %s" % (r["name"], r["scope_file"]) for r in rows if r.get("scope_file") and r["scope_file"].lower() not in VISIBLE]
    for u in unseen:
        print("FAULT %s: the 3.3.5 scope resolves it to a file it cannot see (neither 3.3.5's FrameXML.toc nor retail's game loads it)" % u)
    faults += unseen
    text = render(rows)
    path = os.path.join(DATA_OUT, "ui_dependencies.tsv")
    c = collections.Counter(r["defined_in"].split(" ")[0] for r in rows)
    print("touch set: %d pieces (%s); names %d by definition %s; index: ascension %d, stock %d, retail %d + %d documented natives" % (
        len(ts), dict(collections.Counter(w for *_, w in ts)), len(rows), dict(c), n_asc, n_stock, n_retail, n_docs))
    if a.check:
        if a.mutate:
            text = text.replace("\tascension ", "\tstock ", 1)
            print("MUTATION: one row's definition changed")
        have = open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n")
        same = have == text
        print("the committed ui_dependencies.tsv equals the archives, byte for byte" if same else "FAULT ui_dependencies.tsv differs from what the archives give now")
        return 0 if same and not faults else 1
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    for x in faults[:20]:
        print("FAULT %s: the add-on uses a name no file defines and no native answers" % x)
    print("faults %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

"""The shipped interface as the client loads it, read from the archive chain: GlueAddOns.cpp's Discover and ParseToc, each XML's Include and Script, inline Lua.
Everything is extracted once per chain state into pipeline/work/offline/ui and shared by check_lua, check_xml, check_headless."""
import collections
import json
import os
import re
import subprocess
import xml.parsers.expat

import common

BSL = common.BSL
ADDONS = "interface" + BSL + "addons" + BSL
KIND = {"game": ("game", "both"), "glue": ("glue", "both")}
GAME_TYPE = ("mainline", "standard")
TEXT_LOCALE = "enus"


def allowed(condition, mode):
    """GlueAddOns.cpp Allowed()."""
    text = condition.strip()
    m = re.search(r"[ :]", text)
    key = (text[:m.start()] if m else text).lower()
    values = [w.lower() for w in re.split(r"[, \t]+", text[m.start() + 1:]) if w] if m else []
    if key == "allowload":
        return mode in values or "both" in values
    if key == "allowloadgametype":
        return bool(set(values) & set(GAME_TYPE))
    if key == "excludeloadgametype":
        return not set(values) & set(GAME_TYPE)
    if key == "allowloadtextlocale":
        return TEXT_LOCALE in values
    return True


class AddOn:
    def __init__(self, name, toc):
        self.name = name
        self.toc = toc
        self.files = []        # (path as the archive would find it, bootstrap)
        self.directives = {}
        self.dependencies = []
        self.optional = []
        self.may_load = False
        self.on_demand = False
        self.load_first = False


def parse_toc(addon, text, mode):
    """GlueAddOns.cpp ParseToc()."""
    for raw in text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        if line[0] == "#":
            if line[:2] == "##" and ":" in line:
                key, value = line[2:].split(":", 1)
                key, value = key.strip().lower(), value.strip()
                dependency = key in ("dependencies", "requireddep", "requireddeps", "dep")
                if not dependency:
                    applies = True
                    for cond in re.findall(r"\[([^\]]*)\]", value):
                        applies = applies and allowed(cond, mode)
                    if not applies:
                        continue
                    value = re.sub(r"\[[^\]]*\]", "", value).strip()
                stored = addon.directives.get(key, "")
                addon.directives[key] = value if not stored else stored + ", " + value
            continue
        bootstrap = False
        ok = True
        path = ""
        i = 0
        while i < len(line):
            if line[i] == "[":
                close = line.find("]", i)
                if close < 0:
                    break
                inside = line[i + 1:close]
                lower = inside.lower()
                if lower == "family":
                    path += "Mainline"
                elif lower == "game":
                    path += "Standard"
                elif lower.startswith("loadintoenvironment"):
                    pass
                elif lower.split(" ")[0].split(":")[0] == "bootstrap":
                    bootstrap = True
                elif not allowed(inside, mode):
                    ok = False
                i = close + 1
            else:
                path += BSL if line[i] == "/" else line[i]
                i += 1
        path = path.strip()
        if ok and path:
            addon.files.append((ADDONS + addon.name + BSL + path, bootstrap))
    for key, optional in (("dependencies", False), ("requireddep", False), ("requireddeps", False), ("dep", False), ("optionaldeps", True), ("optionaldep", True)):
        listed = addon.directives.get(key)
        if not listed:
            continue
        for entry in re.split(r",(?![^\[]*\])", listed):
            name = re.sub(r"\[[^\]]*\]", "", entry).strip().lower()
            if not name:
                continue
            if all(allowed(c, mode) for c in re.findall(r"\[([^\]]*)\]", entry)):
                (addon.optional if optional else addon.dependencies).append(name)
    allow = [w.lower() for w in re.split(r"[, \t]+", addon.directives.get("allowload", "")) if w]
    types = [w.lower() for w in re.split(r"[, \t]+", addon.directives.get("allowloadgametype", "")) if w]
    addon.may_load = (mode in allow or "both" in allow or (mode == "game" and not allow)) and (not types or bool(set(types) & set(GAME_TYPE))) and addon.directives.get("onlybetaandptr") != "1"
    addon.on_demand = addon.directives.get("loadondemand") == "1"
    addon.load_first = addon.directives.get("loadfirst") == "1"


def legacy_toc(text):
    m = re.search(r"## interface:([^\r\n]*)", text, re.I)
    if not m:
        return False
    value = m.group(1).strip()
    return len(value) == 5 and value[0] <= "3"


def discover(chain, mode):
    tocs = collections.defaultdict(list)
    for key, index in chain.where().items():
        if index < 0 or not key.endswith(".toc") or not key.startswith(ADDONS):
            continue
        rest = key[len(ADDONS):]
        if rest.count(BSL) == 1:
            tocs[rest.split(BSL)[0]].append(key)
    out = {}
    for name, listed in sorted(tocs.items()):
        for suffix in ("_mainline.toc", ".toc"):
            chosen = [t for t in listed if t.rsplit(BSL, 1)[1] == name + suffix]
            if not chosen:
                continue
            data = chain.read(chosen[0])
            if data is None:
                continue
            text = data.decode("utf-8", "replace").lstrip("﻿").replace("\r", "")
            if legacy_toc(text):
                continue
            addon = AddOn(name, chosen[0])
            parse_toc(addon, text, mode)
            out[name] = addon
            break
    return out


class Node:
    __slots__ = ("tag", "attrs", "children", "text", "line", "parent")

    def __init__(self, tag, attrs, line, parent):
        self.tag = tag
        self.attrs = attrs
        self.children = []
        self.text = []
        self.line = line
        self.parent = parent


def parse_xml(data):
    """A retail XML with line numbers. Expat in place of ElementTree: a tree whose names keep their case. Raises on a file the parser refuses.
    Comments and processing instructions are dropped as the client's parser drops them."""
    root = Node("#root", {}, 0, None)
    stack = [root]
    parser = xml.parsers.expat.ParserCreate("utf-8")
    parser.buffer_text = True

    def start(tag, attrs):
        tag = tag.rsplit(":", 1)[-1]
        n = Node(tag, attrs, parser.CurrentLineNumber, stack[-1])
        stack[-1].children.append(n)
        stack.append(n)

    def end(tag):
        stack.pop()

    def text(chars):
        stack[-1].text.append(chars)

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    parser.Parse(data, True)
    return root


def walk(node):
    yield node
    for child in node.children:
        yield from walk(child)


SCRIPT_HOLDERS = {"Scripts"}
HANDLER_ARGS = {
    "OnEvent": "self, event", "OnClick": "self, button, down", "OnEnter": "self, motion", "OnLeave": "self, motion", "OnUpdate": "self, elapsed",
    "OnValueChanged": "self, value, userInput", "OnMouseDown": "self, button", "OnMouseUp": "self, button", "OnMouseWheel": "self, delta", "OnDragStart": "self, button",
    "OnDragStop": "self", "OnReceiveDrag": "self", "OnTextChanged": "self, userInput", "OnChar": "self, text", "OnKeyDown": "self, key", "OnKeyUp": "self, key",
    "PreClick": "self, button, down", "PostClick": "self, button, down", "OnAttributeChanged": "self, name, value", "OnSizeChanged": "self, width, height",
    "OnHyperlinkClick": "self, link, text, button", "OnHyperlinkEnter": "self, link, text", "OnHyperlinkLeave": "self", "OnTooltipSetDefaultAnchor": "self",
}


class Interface:
    """Every Lua and XML file the client may load, its XML parsed, its inline Lua cut into chunks on disk, in load order where a run needs it."""

    def __init__(self, chain):
        self.chain = chain
        self.addons = {"game": discover(chain, "game"), "glue": discover(chain, "glue")}
        self.lua = {}           # lower path -> disk path
        self.xml = {}           # lower path -> tree
        self.includes = {}      # lower xml path -> [(line, kind, target lower path, exists)]
        self.owner = {}         # lower path -> addon name
        self.chunks = []        # (chunk name, disk path)
        self.bad_xml = []       # (path, message)
        self.missing = []       # (who names it, target)
        self.root = os.path.join(common.WORK, "ui")
        os.makedirs(self.root, exist_ok=True)
        self.handlers = []      # (xml path, line, handler, function name, method name)
        seen = set()
        for mode in ("game", "glue"):
            for name, addon in self.addons[mode].items():
                if not addon.may_load:
                    continue
                for path, _ in addon.files:
                    self.visit(path, addon.toc, name, seen)

    def disk(self, path):
        return os.path.join(self.root, path.lower().replace(BSL, "__").replace(":", "_"))

    def resolve(self, xml_path, file):
        """FrameXML.cpp FrameXML_ResolvePath: next to the XML; where it is not there, from each folder above up to the add-on's own."""
        folder = xml_path.rsplit(BSL, 1)[0] + BSL
        first = (folder + file).lower()
        if self.chain.has(first):
            return first
        at = folder.find("interface" + BSL + "addons" + BSL)
        root = folder.find(BSL, at + 17) if at >= 0 else -1
        while root >= 0 and len(folder) > root + 1:
            up = folder.rfind(BSL, 0, len(folder) - 1)
            if up < root:
                break
            folder = folder[:up + 1]
            if self.chain.has(folder + file.lower()):
                return folder + file.lower()
        return first

    def visit(self, path, who, owner, seen):
        key = path.lower().replace("/", BSL)
        # the path's own "..\" as the client's file reader folds it
        while BSL + ".." + BSL in key:
            key = re.sub(r"[^" + BSL * 2 + r"]+" + BSL * 2 + r"\.\." + BSL * 2, "", key, count=1)
        if key in seen:
            return
        seen.add(key)
        data = self.chain.read(key)
        if data is None:
            self.missing.append((who, key))
            return
        self.owner[key] = owner
        if key.endswith(".lua"):
            disk = self.disk(key)
            with open(disk, "wb") as f:
                f.write(data)
            self.lua[key] = disk
            self.chunks.append((key, disk))
        elif key.endswith(".xml"):
            try:
                tree = parse_xml(data)
            except xml.parsers.expat.ExpatError as e:
                self.bad_xml.append((key, str(e)))
                return
            self.xml[key] = tree
            folder = key.rsplit(BSL, 1)[0] + BSL
            for node in walk(tree):
                if node.tag in ("Include", "Script"):
                    file = node.attrs.get("file")
                    if file:
                        self.visit(self.resolve(key, file.replace("/", BSL)), key, owner, seen)
                    elif node.tag == "Script":
                        body = "".join(node.text)
                        if body.strip():
                            self.inline(key, node.line, "Script", body)
                elif node.parent is not None and node.parent.tag in SCRIPT_HOLDERS:
                    body = "".join(node.text)
                    if body.strip():
                        self.inline(key, node.line, node.tag, "local " + HANDLER_ARGS.get(node.tag, "self") + " = ...; " + body)
                    self.handlers.append((key, node.line, node.tag, node.attrs.get("function"), node.attrs.get("method")))
        # other files (.toc, a texture) are nobody's business here

    def inline(self, xml_path, line, kind, body):
        chunk = "%s:%d:%s" % (xml_path, line, kind)
        disk = self.disk(xml_path) + ".%d.lua" % line
        with open(disk, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            f.write("\n" * max(0, line - 1) + body)
        self.chunks.append((chunk, disk))


def scan(chunks):
    """luascan over (chunk name, disk path): the client's own compiler. A list of records, tab split."""
    exe = common.luascan()
    feed = "".join("%s\t%s\n" % (name, path) for name, path in chunks).encode("utf-8", "surrogateescape")
    p = subprocess.run([exe], input=feed, capture_output=True)
    rows = []
    for line in p.stdout.decode("utf-8", "replace").split("\n"):
        if line:
            rows.append(line.rstrip("\r").split("\t"))
    return rows


def interface(shared):
    if "interface" not in shared.cache:
        shared.cache["interface"] = Interface(shared.chain)
    return shared.cache["interface"]


def records(shared):
    if "records" not in shared.cache:
        shared.cache["records"] = scan(interface(shared).chunks)
    return shared.cache["records"]


# --- natives: what the client's C++ registers ----------------------------------------------------------------------------------------------


TABLE_ENTRY = re.compile(r'\{\s*"([A-Za-z_]\w*)"\s*,\s*&?\s*([A-Za-z_][\w:]*(?:<[^>{}]*>)?)\s*(?:,[^{}]*)?\}')
SETTERS = re.compile(r'lua_(setglobal|setfield)\s*\(\s*\w+\s*,\s*(?:-?\w+\s*,\s*)?"([A-Za-z_]\w*)"\s*\)')
SETTERS_FIELD = re.compile(r'lua_setfield\s*\(\s*\w+\s*,\s*-?\w+\s*,\s*"([A-Za-z_]\w*)"\s*\)')
REG_CALL = re.compile(r'(?:FrameScript_RegisterFunction|FrameScript_RegisterScriptFunction|lua_register)\s*\(\s*(?:\w+\s*,\s*)?"([A-Za-z_]\w*)"')
TABLE_DECL = re.compile(r'(\w+)\s*\[[^\]]*\]\s*=\s*\{')
RAW_LUA = re.compile(r'R"(\w*)\((.*?)\)\1"', re.S)
QUOTED_RUN = re.compile(r'((?:"(?:[^"\\\n]|\\.)*"\s*(?://[^\n]*\n\s*)*){4,})')
RAW_JOIN = re.compile(r'\)LUA"\s*(?://[^\n]*\n\s*)*R"LUA\(')


def cpp_sources():
    out = []
    for folder in (os.path.join("WoW", "Source"), os.path.join("Engine", "Source")):
        for path in common.source_files(folder):
            if os.sep + "third_party" + os.sep in path:
                continue
            out.append(path)
    return out


class Natives:
    """Names our C++ registers. `tables`: array name -> names with their function; `functions`: every name -> C functions; `globals_set`: lua_setglobal;
    `fields`: lua_setfield. Bodies: `bodies`[C function] text, for the argument check."""

    def __init__(self):
        self.functions = collections.defaultdict(set)
        self.tables = collections.defaultdict(dict)
        self.globals_set = set()
        self.fields = set()
        self.literals = set()
        self.bodies = {}
        self.embedded = []
        self.where = {}
        fn = re.compile(r"^(?:static\s+)?(?:int32_t|int)\s+([\w:]+)\s*\(\s*lua_State\s*\*\s*(?:L|/\*\s*L\s*\*/)?\s*\)\s*\{\n(.*?)^\}", re.S | re.M)
        for path in cpp_sources():
            text = common.read_text(path)
            rel = os.path.relpath(path, common.CLIENT).replace(os.sep, "/")
            for m in re.finditer(r'"([A-Za-z_][A-Za-z0-9_]*)"', text):
                self.literals.add(m.group(1))
            for m in fn.finditer(text):
                self.bodies.setdefault(m.group(1), (m.group(2), rel))
            for m in TABLE_ENTRY.finditer(text):
                self.functions[m.group(1)].add(m.group(2))
                self.where.setdefault(m.group(1), rel)
            for d in TABLE_DECL.finditer(text):
                # an array of registrations, by its declaration, to its closing brace
                depth = 0
                for at in range(d.end() - 1, min(len(text), d.end() + 400000)):
                    if text[at] == "{":
                        depth += 1
                    elif text[at] == "}":
                        depth -= 1
                        if not depth:
                            break
                for e in TABLE_ENTRY.finditer(text, d.end() - 1, at + 1):
                    self.tables[rel + ":" + d.group(1)][e.group(1)] = e.group(2)
            for kind, name in SETTERS.findall(text):
                (self.globals_set if kind == "setglobal" else self.fields).add(name)
            for name in REG_CALL.findall(text):
                self.functions[name].add("?")
                self.where.setdefault(name, rel)
            text = RAW_JOIN.sub("", text)   # adjacent raw strings are one string
            for m in RAW_LUA.finditer(text) if not path.endswith(".inc") else ():
                if m.group(1) != "HLSL" and looks_like_lua(m.group(2)):
                    self.embedded.append((rel, text.count("\n", 0, m.start()) + 1, m.group(2)))
            for m in QUOTED_RUN.finditer(text) if not path.endswith(".inc") else ():
                body = "".join(unescape(s) for s in re.findall(r'"((?:[^"\\\n]|\\.)*)"', re.sub(r"//[^\n]*", "", m.group(1))))
                if looks_like_lua(body):
                    self.embedded.append((rel, text.count("\n", 0, m.start()) + 1, body))


LUAISH = re.compile(r"\b(?:local|function|end|then|return)\b")


def looks_like_lua(body):
    """Embedded text that is Lua and not HLSL, XML or a message: a real test is the compiler; this keeps HLSL's own raw strings out."""
    if "<Ui" in body or "#define" in body or "float4" in body or "cbuffer" in body or "SV_" in body or "<Frame" in body:
        return False
    return len(LUAISH.findall(body)) >= 2


def unescape(s):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(m.group(1), m.group(1)), s)


def natives(shared):
    if "natives" not in shared.cache:
        shared.cache["natives"] = Natives()
    return shared.cache["natives"]


def documentation(shared):
    """Blizzard_APIDocumentationGenerated as shipped: namespace -> function -> {args, returns}; events; globals. Read by a Lua-table parser of the shape those files have."""
    if "docs" in shared.cache:
        return shared.cache["docs"]
    docs = {"functions": {}, "events": {}, "namespaces": collections.defaultdict(set), "structures": {}, "enums": set()}
    block_re = re.compile(r'\{\s*Name = "(\w+)",\s*Type = "Function"(.*?)\n\t\t\},', re.S)
    field = re.compile(r'\{ Name = "(\w+)", Type = "(\w+)"[^}]*?Nilable = (true|false)([^}]*)\}')
    root = common.UI_SOURCE
    folder = os.path.join(root, "Blizzard_APIDocumentationGenerated")
    for name in sorted(os.listdir(folder)):
        if not name.endswith(".lua"):
            continue
        text = common.read_text(os.path.join(folder, name))
        ns = re.search(r'Namespace = "(\w+)"', text)
        ns = ns.group(1) if ns else ""
        for m in block_re.finditer(text):
            body = m.group(2)
            args = rets = []
            a = re.search(r"Arguments =\s*\{(.*?)\n\t\t\t\},", body, re.S)
            r = re.search(r"Returns =\s*\{(.*?)\n\t\t\t\},", body, re.S)
            own = re.search(r'Namespace = "(\w*)"', body)
            place = own.group(1) if own else ns
            if a:
                args = [(f[0], f[1], f[2] == "true" or "Default" in f[3]) for f in field.findall(a.group(1))]
            if r:
                rets = [(f[0], f[1], f[2] == "true") for f in field.findall(r.group(1))]
            key = (place + "." + m.group(1)) if place else m.group(1)
            docs["functions"][key] = {"args": args, "returns": rets, "file": name, "reads_nothing": "MayReturnNothing" in body}
            docs["namespaces"][place].add(m.group(1))
        for m in re.finditer(r'LiteralName = "(\w+)"', text):
            docs["events"][m.group(1)] = name
        for m in re.finditer(r'Name = "(\w+)",\s*Type = "Enumeration"', text):
            docs["enums"].add(m.group(1))
    shared.cache["docs"] = docs
    return docs

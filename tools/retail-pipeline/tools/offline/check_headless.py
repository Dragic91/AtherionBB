"""A headless Lua run of the shipped interface in the client's own Lua: load order, stand-in frames with exactly our types' methods, stand-in natives by their documentation; a call of what a type has not got is caught on the paths a stand-in reaches."""
import collections
import os
import re
import subprocess

import common
import uidata
import check_lua
from retail_db2 import Tables

BSL = common.BSL
# XML elements that make a region of a type, beyond a type's own name
TAGS = {"NormalTexture": "Texture", "PushedTexture": "Texture", "DisabledTexture": "Texture", "HighlightTexture": "Texture", "CheckedTexture": "Texture", "DisabledCheckedTexture": "Texture", "ThumbTexture": "Texture",
        "BarTexture": "Texture", "ColorWheelTexture": "Texture", "ColorWheelThumbTexture": "Texture", "ColorValueTexture": "Texture", "ColorValueThumbTexture": "Texture", "ColorAlphaTexture": "Texture", "ColorAlphaThumbTexture": "Texture",
        "SwipeTexture": "Texture", "EdgeTexture": "Texture", "BlingTexture": "Texture", "ButtonText": "FontString", "NormalFont": None, "HighlightFont": None, "DisabledFont": None, "MaskTexture": "MaskTexture", "Texture": "Texture", "FontString": "FontString", "Line": "Line",
        "AnimationGroup": "AnimationGroup", "Alpha": "Alpha", "Scale": "Scale", "Translation": "Translation", "Rotation": "Rotation", "LineScale": "LineScale", "LineTranslation": "LineTranslation", "FlipBook": "FlipBook", "Path": "Path", "TextureCoordTranslation": "TextureCoordTranslation", "VertexColor": "VertexColor", "Animation": "Animation"}


def lua_string(s):
    out = ['"']
    for c in s:
        code = ord(c)
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif c == "\n":
            out.append("\\n")
        elif c == "\r":
            out.append("\\r")
        elif code < 32:
            out.append("\\%03d" % code)
        else:
            out.append(c)
    out.append('"')
    return "".join(out)


def serialize(ui, xml_path, node, out, disk_lua):
    attrs = ",".join("[%s]=%s" % (lua_string(k), lua_string(v)) for k, v in node.attrs.items())
    out.append("{t=%s,l=%d,a={%s}" % (lua_string(node.tag), node.line, attrs))
    text = "".join(node.text)
    if text.strip() and (node.parent is not None and (node.parent.tag == "Scripts" or node.tag == "Script")):
        out.append(",s=%s" % lua_string(text))
    if node.tag in ("Include", "Script") and node.attrs.get("file"):
        target = ui.resolve(xml_path, node.attrs["file"].replace("/", BSL))
        if target in ui.lua:
            out.append(",path=%s" % lua_string(ui.lua[target].replace(BSL, "/")))
        elif target in ui.xml:
            out.append(",xml=%s" % lua_string(disk_lua(target)))
    if node.children:
        out.append(",c={")
        for child in node.children:
            serialize(ui, xml_path, child, out, disk_lua)
            out.append(",\n")
        out.append("}")
    out.append("}")


def walk_load_order(ui):
    """GlueAddOns.cpp BootGameInterface: secure, LoadFirst, bootstraps, the rest by name, each after its dependencies; then, for this run alone, each on-demand add-on in full."""
    addons = {k: v for k, v in ui.addons["game"].items() if v.may_load}
    loaded = set()
    steps = []

    def load(name, stage):
        if name in loaded or name not in addons:
            return
        loaded.add(name)
        addon = addons[name]
        for dep in addon.dependencies:
            load(dep, stage)
        for dep in addon.optional:
            if dep in addons and not addons[dep].on_demand:
                load(dep, stage)
        for path, _ in addon.files:
            steps.append((stage, name, path.lower().replace("/", BSL)))

    first = [n for n, a in sorted(addons.items()) if not a.on_demand and a.directives.get("usesecureenvironment") == "1"]
    first += [n for n, a in sorted(addons.items()) if not a.on_demand and a.load_first]
    for name in first:
        load(name, "load")
    for name, a in sorted(addons.items()):
        if a.on_demand and name not in loaded:
            for path, bootstrap in a.files:
                if bootstrap:
                    steps.append(("load", name, path.lower().replace("/", BSL)))
    for name, a in sorted(addons.items()):
        if not a.on_demand:
            load(name, "load")
    for name, a in sorted(addons.items()):
        if a.on_demand:
            load(name, "ondemand")
    return steps


def widget_methods():
    """[type] = names our client gives it. The running client's own list where one is on disk (retail_ui_inventory.py's snapshot, `M Type:Method`), which a build's C++ tables can only approximate."""
    for root in (os.path.join(common.PIPELINE, "out", "retail_ui"), os.path.join(common.WORKSPACE, "AtherionWoW", "pipeline", "out", "retail_ui")):
        path = os.path.join(root, "client_snapshot.txt")
        if os.path.exists(path):
            table = collections.defaultdict(set)
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    m = re.match(r"M (\w+):(\w+)", line)
                    if m:
                        table[m.group(1)].add(m.group(2))
            return table, path
    return None, None


def run(result, shared):
    ui = uidata.interface(shared)
    natives = uidata.natives(shared)
    docs = uidata.documentation(shared)
    root = os.path.join(common.WORK, "headless")
    os.makedirs(root, exist_ok=True)
    methods, source = widget_methods()
    if methods is None:
        result.note("no client snapshot on this machine: the run has no typed method list, and is not run. retail_ui_inventory.py snapshot <out>, from a client, makes it")
        result.cannot("The headless run needs one snapshot of a client's widget methods.")
        return
    # C++ literals newer than the snapshot: a name a client of this tree has, a type's list unknown: every type may answer
    result.note("widget types and methods from %s (%d types)" % (source, len(methods)))
    # the literal names added since the snapshot go to their type by the C++ table's own file is not known: they count for every type
    snapshot_all = set().union(*methods.values())
    with open(os.path.join(root, "methods.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write("return {\n")
        for kind, names in sorted(methods.items()):
            f.write("[%s]={%s},\n" % (lua_string(kind), ",".join(lua_string(n) for n in sorted(names))))
        f.write("}\n")
    with open(os.path.join(root, "tags.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write("return {%s}\n" % ",".join("[%s]=%s" % (lua_string(k), lua_string(v)) for k, v in TAGS.items() if v))
    # natives: documented kinds where documented
    strings = {"cstring", "string", "WOWGUID", "ClubId", "ClubStreamId", "textureAtlas"}
    def kinds(key):
        info = docs["functions"].get(key)
        if not info:
            return ""
        out = ""
        for name, kind, nilable in info["returns"]:
            if nilable:
                out += "n"
            elif kind == "bool":
                out += "b"
            elif kind in strings:
                out += "s"
            elif kind == "table":
                out += "t"
            elif kind.startswith("Lua") or kind.endswith("Object"):
                out += "a"
            elif kind[0].isupper() and kind not in docs["enums"]:
                out += "t"
            else:
                out += "0"
        return out
    placed, _ = check_lua.namespaces_of(natives)
    game_fill, glue_fill = check_lua.services()
    with open(os.path.join(root, "natives.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write("return {globals={\n")
        names = set(placed.get("", ())) | {k for k in docs["functions"] if "." not in k}
        # every other name our C++ holds as a string and retail's own list calls a function: the kAbsent tables' pairs, tables walked by name
        surface = check_lua.retail_surface()
        for name in natives.literals:
            if name in surface["globals"]:
                names.add(name)
        for name in sorted(names):
            f.write("[%s]=%s,\n" % (lua_string(name), lua_string(kinds(name))))
        f.write("},namespaces={\n")
        table = collections.defaultdict(set)
        for ns, listed in placed.items():
            if ns.startswith("C_"):
                table[ns].update(n for n in listed if n in docs["namespaces"].get(ns, ()) or n in natives.functions)
        for ns in game_fill | glue_fill:
            table[ns].update(docs["namespaces"].get(ns, ()))
        for ns, listed in sorted(table.items()):
            f.write("[%s]={%s},\n" % (lua_string(ns), ",".join("[%s]=%s" % (lua_string(n), lua_string(kinds(ns + "." + n))) for n in sorted(listed))))
        f.write("}}\n")
    # Enum from documentation
    with open(os.path.join(root, "enums.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write("local E = {}\n")
        folder = os.path.join(common.UI_SOURCE, "Blizzard_APIDocumentationGenerated")
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".lua"):
                continue
            text = common.read_text(os.path.join(folder, name))
            for m in re.finditer(r'Name = "(\w+)",\s*Type = "Enumeration"(.*?)\n\t\t\},', text, re.S):
                fields = re.findall(r'\{ Name = "(\w+)", Type = "\w+", EnumValue = (-?\d+)', m.group(2))
                f.write("E[%s]={%s}\n" % (lua_string(m.group(1)), ",".join("[%s]=%s" % (lua_string(k), v) for k, v in fields)))
        f.write("return E\n")
    # strings
    tables = Tables()
    with open(os.path.join(root, "strings.lua"), "w", encoding="utf-8", newline="\n") as f:
        for row in tables["GlobalStrings"]:
            tag = str(row.get("BaseTag") or "")
            if re.fullmatch(r"[A-Za-z_]\w*", tag) and not tag.startswith("C_"):
                f.write("%s=%s\n" % (tag, lua_string(str(row.get("TagText_lang") or row.get("TagText") or tag))))
        for row in tables["GlobalColor"]:
            tag = str(row.get("LuaConstantName") or "")
            if re.fullmatch(r"[A-Za-z_]\w*", tag):
                pass
    # XML trees
    files = {}

    def disk_lua(path):
        return os.path.join(root, "x_" + re.sub(r"\W", "_", path) + ".lua").replace(BSL, "/")

    for path, tree in ui.xml.items():
        out = ["local T={f=%s,c={\n" % lua_string(path)]
        ui_node = next((c for c in tree.children if c.tag == "Ui"), None)
        for child in (ui_node.children if ui_node else tree.children):
            serialize(ui, path, child, out, disk_lua)
            out.append(",\n")
        out.append("}}\nreturn T\n")
        with open(disk_lua(path), "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            f.write("".join(out))
        files[path] = disk_lua(path)
    steps = walk_load_order(ui)
    with open(os.path.join(root, "order.lua"), "w", encoding="utf-8", newline="\n") as f:
        f.write("return {\n")
        for stage, addon, path in steps:
            target = uidata.Interface.resolve(ui, path + "x", path.rsplit(BSL, 1)[1]) if False else path
            if target in ui.xml:
                f.write("{stage=%s,addon=%s,path=%s,xml=%s},\n" % (lua_string(stage), lua_string(addon), lua_string(target), lua_string(files[target])))
            elif target in ui.lua:
                f.write("{stage=%s,addon=%s,path=%s},\n" % (lua_string(stage), lua_string(addon), lua_string(ui.lua[target].replace(BSL, "/"))))
        f.write("}\n")
    exe = common.luascan()
    script = os.path.join(common.HERE, "lua", "headless.lua")
    p = subprocess.run([exe, "run", script, root.replace(BSL, "/")], capture_output=True, text=True, errors="replace", timeout=1800, cwd=root)
    text = p.stdout
    with open(os.path.join(common.PIPELINE, "out", "offline", "headless_raw.txt"), "w", encoding="utf-8", errors="replace", newline="\n") as f:
        f.write(text + "\n--- stderr\n" + p.stderr[-4000:])
    rows = [l.split("\t") for l in text.split("\n") if l.startswith("E\t")]
    done = [l for l in text.split("\n") if l.startswith("D\t")]
    if p.returncode or not done:
        result.fault("the run stopped, exit %d: %s" % (p.returncode, p.stderr[-400:].replace("\n", " | ")))
    kinds_of = collections.Counter()
    typed = collections.defaultdict(list)
    for row in rows:
        stage = row[1]
        chunk = row[2]
        message = row[3] if len(row) > 3 else ""
        where = row[4] if len(row) > 4 else ""
        m = re.search(r"attempt to call (method|global|field) '([^']+)' \(a nil value\)", message)
        if m:
            kinds_of["nil " + m.group(1)] += 1
            typed[(m.group(1), m.group(2))].append(message[:120] + " | " + where[:80])
        elif "attempt to" in message:
            kinds_of["other attempt"] += 1
        else:
            kinds_of["other"] += 1
    result.note("%s; %d errors under stand-ins: %s" % (done[0] if done else "no end", len(rows), ", ".join("%s %d" % kv for kv in kinds_of.most_common())))
    known_method = {x[3] for x in uidata.records(shared) if x[0] == "K"}
    report = os.path.join(common.PIPELINE, "out", "offline", "headless_calls.txt")
    lacking = 0
    with open(report, "w", encoding="utf-8", newline="\n") as f:
        for (kind, name), where in sorted(typed.items()):
            own = name in known_method
            f.write("%s\t%s\t%d\t%s\t%s\n" % (kind, name, len(where), "a Lua table defines it" if own else "no Lua defines it", where[0]))
            # A method no Lua table defines, that some widget type of ours has and this object's has not: the one thing a stand-in cannot excuse. Judged in headless_judged.txt.
            if kind == "method" and not own and name in snapshot_all:
                lacking += 1
                result.fault("a type lacks %s, which another type has: %d times: %s" % (name, len(where), where[0]))
    result.note("%d nil calls by distinct name: %s. They follow from stand-ins' empty answers unless judged otherwise: the real client's FrameXML.log held none of them at load" % (len(typed), report))
    result.cannot("Stand-ins: a frame has no size, a native no data. The run reaches load, OnLoad, OnShow, and each event's first lines; it proves a call exists on those paths, not that the panel works.")

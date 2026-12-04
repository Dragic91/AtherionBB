"""Manastorm's interface as numbers a check can read (docs/goals/MANASTORM_PORT.md section 7c): every frame, region, button, sound and
client-side transition of Ascension's Manastorm UI, read offline from the official client's archives (D:/COA TEST: Ascension wins), with
templates, font objects, atlases, global strings and sound kits resolved through Ascension's own FrameXML / SharedXML.

  python -I pipeline/tools/manastorm_ui.py            writes docs/manastorm/data/ui_frames.tsv, ui_buttons.tsv, ui_sounds.tsv,
                                                      ui_transitions.tsv, ui_api.tsv
  python -I pipeline/tools/manastorm_ui.py --check    reads them back and fails on a row whose source no longer says the same (the
                                                      committed tables against the archives), and on a mutated copy

What it covers: the Ascension_Manastorm add-on (patch-B), FrameXML\\Util\\ManastormUtil.lua, and every FrameXML / SharedXML / AddOns piece whose
text names Manastorm (the toast template and style, static popups, the minimap menu, the LFG tab, the stats panel, the atlas rows). What it
cannot: a value computed at run time (a SetPoint with a variable) is recorded as the expression with its file and line, never evaluated.
"""
import argparse
import collections
import os
import re
import sys
import xml.parsers.expat

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
DATA_OUT = os.path.join(REPO, "docs", "manastorm", "data")
BSL = "\\"
ADDON = "interface\\addons\\ascension_manastorm\\"
FRAME_TAGS = {"Frame", "Button", "CheckButton", "StatusBar", "ScrollFrame", "EditBox", "Slider", "Model", "PlayerModel", "Cooldown", "GameTooltip",
              "MessageFrame", "ScrollingMessageFrame", "SimpleHTML", "ColorSelect", "MovieFrame", "DressUpModel", "TabardModel"}
REGION_TAGS = {"Texture", "FontString"}
BUTTON_STATES = ("NormalTexture", "PushedTexture", "HighlightTexture", "DisabledTexture", "CheckedTexture", "DisabledCheckedTexture")
FONT_STATES = ("NormalFont", "HighlightFont", "DisabledFont")


class Node:
    __slots__ = ("tag", "a", "kids", "line", "text", "file", "parent")

    def __init__(self, tag, a, line, file, parent):
        self.tag, self.a, self.kids, self.line, self.text, self.file, self.parent = tag, a, [], line, "", file, parent

    def get(self, k, d=None):
        for key, v in self.a.items():
            if key.lower() == k.lower():
                return v
        return d

    def kid(self, tag):
        for k in self.kids:
            if k.tag == tag:
                return k
        return None

    def where(self):
        return "%s:%d" % (self.file, self.line)


def parse_xml(data, file):
    text = data.decode("utf-8-sig", "replace")
    root = Node("#root", {}, 0, file, None)
    for attempt in range(2):
        stack = [root]
        root.kids = []
        p = xml.parsers.expat.ParserCreate()

        def start(tag, attrs):
            tag = tag.split("}")[-1].split(" ")[-1]
            n = Node(tag, attrs, p.CurrentLineNumber, file, stack[-1])
            stack[-1].kids.append(n)
            stack.append(n)

        def end(tag):
            stack.pop()

        def chars(t):
            stack[-1].text += t
        p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = start, end, chars
        try:
            p.Parse(text, True)
            return root, None
        except xml.parsers.expat.ExpatError as ex:
            if attempt == 0:
                text = re.sub(r"&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)", "&amp;", text)
                continue
            return root, "%s: %s" % (file, ex)
    return root, None


class Interface:
    """Ascension's interface, as the official client's chain holds it."""

    def __init__(self):
        self.coa = mc.chain("coa")
        self.templates = {}
        self.fonts = {}
        self.named = {}
        self.errors = []
        self.files = {}
        for key, (idx, name, size) in self.coa.where().items():
            if idx >= 0 and key.startswith("interface\\") and key.endswith((".xml", ".lua", ".toc")):
                self.files[key] = name
        for key in sorted(self.files):
            if key.endswith(".xml"):
                root, err = parse_xml(self.coa.read(self.files[key]), self.files[key])
                if err:
                    self.errors.append(err)
                self.index(root)
        self.atlas = self.read_atlas()
        self.strings = self.read_globals("interface\\framexml\\globalstrings.lua")
        self.soundkit = self.read_soundkit()

    def index(self, node):
        for k in node.kids:
            name = k.get("name")
            if name and "$" not in name:
                if k.tag == "Font":
                    self.fonts.setdefault(name, k)
                else:
                    self.templates.setdefault(name, k)
            self.index(k)

    def read_atlas(self):
        out = {}
        for key, name in self.files.items():
            if key.endswith("atlasinfo.lua"):
                text = self.coa.read(name).decode("latin-1")
                for m in re.finditer(r'\["([^"]+)"\]\s*=\s*\{\s*"([^"]+)"\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)', text):
                    out.setdefault(m.group(1).lower(), {"file": m.group(2).replace("\\\\", BSL), "w": m.group(3), "h": m.group(4),
                                                         "coords": "%s,%s,%s,%s" % m.group(5, 6, 7, 8), "src": "%s:%d" % (name, text.count("\n", 0, m.start()) + 1)})
        return out

    def read_globals(self, key):
        out = {}
        name = self.files.get(key)
        if name:
            text = self.coa.read(name).decode("utf-8", "replace")
            for m in re.finditer(r'^\s*([A-Z_0-9]+)\s*=\s*"((?:[^"\\]|\\.)*)"', text, re.M):
                out[m.group(1)] = m.group(2)
        return out

    def read_soundkit(self):
        out = {}
        for key, name in self.files.items():
            if key.endswith(".lua"):
                text = self.coa.read(name).decode("latin-1")
                m = re.search(r"\bSOUNDKIT\s*=\s*\{(.*?)\n\}", text, re.S)
                if m:
                    # a value is one SoundEntries id or a table of them, played in turn (SharedXML\Util\SharedOverwrites.lua PlaySound)
                    for k, v in re.findall(r"\b([A-Z_0-9]+)\s*=\s*(\d+|\{[^}]*\})", m.group(1)):
                        ids = [int(x) for x in re.findall(r"\d+", v)]
                        out.setdefault(k, (ids, name))
        return out

    def lua(self, key):
        name = self.files.get(key.lower())
        return self.coa.read(name).decode("utf-8", "replace") if name else ""

    # --- resolution through the inherits chain -----------------------------------------------------------------------------------------

    def chain(self, node):
        """The node, then each template it inherits (depth first, left to right), as the 3.3.5 loader applies them (template first)."""
        out, seen = [node], set()

        def walk(n):
            for t in [x.strip() for x in (n.get("inherits") or "").split(",") if x.strip()]:
                tn = self.templates.get(t) or self.fonts.get(t)
                if tn is not None and t not in seen:
                    seen.add(t)
                    out.append(tn)
                    walk(tn)
        walk(node)
        return out

    def first(self, node, fn):
        for n in self.chain(node):
            v = fn(n)
            if v not in (None, ""):
                return v, (n.get("name") if n is not node else "")
        return None, ""

    def font(self, name, depth=0):
        """A font object: face, height, outline, colour, through its inherits."""
        f = self.fonts.get(name)
        if f is None or depth > 8:
            return {}
        base = self.font(f.get("inherits", ""), depth + 1) if f.get("inherits") else {}
        out = dict(base)
        if f.get("font"):
            out["face"] = f.get("font")
        if f.get("height"):
            out["size"] = f.get("height")
        h = f.kid("FontHeight")
        if h is not None:
            av = h.kid("AbsValue")
            if av is not None:
                out["size"] = av.get("val")
        if f.get("outline"):
            out["outline"] = f.get("outline")
        c = f.kid("Color")
        if c is not None:
            out["color"] = "%s,%s,%s,%s" % (c.get("r", "1"), c.get("g", "1"), c.get("b", "1"), c.get("a", "1"))
        out["src"] = f.where()
        return out


def size_of(n):
    s = n.kid("Size")
    if s is None:
        return None
    x, y = s.get("x"), s.get("y")
    ad = s.kid("AbsDimension")
    if ad is not None:
        x, y = ad.get("x", x), ad.get("y", y)
    return "%sx%s" % (x if x is not None else "-", y if y is not None else "-")


def anchors_of(n):
    a = n.kid("Anchors")
    if a is None:
        return None
    out = []
    for an in a.kids:
        if an.tag != "Anchor":
            continue
        x, y = an.get("x", "0"), an.get("y", "0")
        off = an.kid("Offset")
        if off is not None and off.kid("AbsDimension") is not None:
            x, y = off.kid("AbsDimension").get("x", x), off.kid("AbsDimension").get("y", y)
        out.append("%s>%s.%s(%s,%s)" % (an.get("point"), an.get("relativeTo") or an.get("relativeKey") or "$parent",
                                         an.get("relativePoint") or an.get("point"), x, y))
    return "; ".join(out)


def color_of(n):
    c = n.kid("Color")
    if c is None:
        return None
    return "%s,%s,%s,%s" % (c.get("r", "1"), c.get("g", "1"), c.get("b", "1"), c.get("a", "1"))


def texcoords_of(n):
    t = n.kid("TexCoords")
    if t is None:
        return None
    return "%s,%s,%s,%s" % (t.get("left", "0"), t.get("right", "1"), t.get("top", "0"), t.get("bottom", "1"))


def script_text(n, handler):
    s = n.kid("Scripts")
    if s is None:
        return None
    h = s.kid(handler)
    if h is None:
        return None
    return (h.get("function") or h.get("method") or " ".join(h.text.split()))[:300], h.where()


class Extract:
    def __init__(self, ui):
        self.ui = ui
        self.frames, self.buttons, self.sounds, self.transitions, self.api = [], [], [], [], []
        self.lua_texts = {}

    def texture_info(self, n):
        f = n.get("file")
        atlas = n.get("atlas")
        out = {}
        if atlas:
            info = self.ui.atlas.get(atlas.lower())
            out["texture"] = "atlas %s -> %s" % (atlas, ("%s %sx%s coords %s (%s)" % (info["file"], info["w"], info["h"], info["coords"], info["src"])) if info else "NOT IN AtlasInfo.lua")
        elif f:
            out["texture"] = f
        tc = texcoords_of(n)
        if tc:
            out["texcoords"] = tc
        return out

    def row(self, n, name, parent, origin_note, layer=""):
        ui = self.ui
        r = {"object": name, "type": n.tag, "origin": n.where() + (" (from %s)" % origin_note if origin_note else ""), "parent": parent,
             "inherits": n.get("inherits", ""), "virtual": n.get("virtual", "")}
        for col, fn in (("size", size_of), ("anchors", anchors_of)):
            v, src = ui.first(n, fn)
            r[col] = (v or "") + (" [template %s]" % src if v and src else "")
        r["setAllPoints"] = ui.first(n, lambda x: x.get("setAllPoints"))[0] or ""
        r["strata"] = ui.first(n, lambda x: x.get("frameStrata"))[0] or ""
        r["level"] = ui.first(n, lambda x: x.get("frameLevel"))[0] or ""
        r["layer"] = layer
        r["sublevel"] = n.get("textureSubLevel", "")
        if n.tag == "Texture":
            info = {}
            for x in ui.chain(n):
                for k, v in self.texture_info(x).items():
                    info.setdefault(k, v)
            r.update(info)
            c, _ = ui.first(n, color_of)
            r["color"] = c or ""
        if n.tag == "FontString":
            fo, _ = ui.first(n, lambda x: x.get("inherits") if x.get("inherits") in ui.fonts else None)
            fd = ui.font(fo) if fo else {}
            own = n.get("font")
            r["font"] = "%s: %s %s %s (%s)" % (fo, fd.get("face", ""), fd.get("size", ""), fd.get("outline", ""), fd.get("src", "")) if fo else (own or "")
            c, _ = ui.first(n, color_of)
            r["color"] = c or fd.get("color", "")
            key = n.get("text")
            r["text"] = ("%s = %s" % (key, ui.strings[key])) if key and key in ui.strings else (key or "")
            r["justify"] = "%s/%s" % (n.get("justifyH", ""), n.get("justifyV", ""))
        for col, attr in (("scale", "scale"), ("alpha", "alpha"), ("hidden", "hidden"), ("enableMouse", "enableMouse"), ("movable", "movable"),
                          ("clampedToScreen", "clampedToScreen"), ("toplevel", "toplevel"), ("dontSavePosition", "dontSavePosition"),
                          ("userPlaced", "userPlaced")):
            v, _ = ui.first(n, lambda x, a=attr: x.get(a))
            r[col] = v or ""
        bd, _ = ui.first(n, lambda x: x.kid("Backdrop"))
        if bd is not None:
            r["backdrop"] = "bg %s edge %s %s" % (bd.get("bgFile", ""), bd.get("edgeFile", ""), " ".join(
                "%s=%s" % (k.tag, k.get("val") or color_of(bd) or "") for k in bd.kids))
        return r

    def expand(self, n, parent_name, origin_note="", depth=0, seen_tpl=()):
        """Rows for a frame as created: the frame, its layers' regions and child frames, its templates' regions and children (template
        children first, as the loader creates them)."""
        if depth > 12:
            return
        raw = n.get("name") or ""
        name = raw.replace("$parent", parent_name) if raw else "%s.%s" % (parent_name, n.get("parentKey") or "<anon %s:%d>" % (n.tag, n.line))
        self.frames.append(self.row(n, name, parent_name, origin_note))
        if n.tag in ("Button", "CheckButton"):
            self.button(n, name)
        for t in self.ui.chain(n)[1:]:
            if t.tag in FRAME_TAGS and t.get("name") not in seen_tpl:
                self.children(t, name, "template " + t.get("name"), depth + 1, seen_tpl + (t.get("name"),))
        self.children(n, name, origin_note, depth + 1, seen_tpl)

    def children(self, n, name, origin_note, depth, seen_tpl):
        for k in n.kids:
            if k.tag == "Layers":
                for layer in k.kids:
                    for reg in layer.kids:
                        if reg.tag in REGION_TAGS:
                            rn = (reg.get("name") or "").replace("$parent", name) or "%s.%s" % (name, reg.get("parentKey") or "<anon %s:%d>" % (reg.tag, reg.line))
                            self.frames.append(self.row(reg, rn, name, origin_note, layer.get("level", "ARTWORK")))
            elif k.tag == "Frames":
                for f in k.kids:
                    if f.tag in FRAME_TAGS:
                        self.expand(f, name, origin_note, depth, seen_tpl)

    def button(self, n, name):
        ui = self.ui
        r = {"button": name, "origin": n.where(), "inherits": n.get("inherits", "")}
        for st in BUTTON_STATES:
            v = None
            for x in ui.chain(n):
                el = x.kid(st)
                if el is not None:
                    info = self.texture_info(el)
                    v = (info.get("texture", "") + (" coords " + info["texcoords"] if "texcoords" in info else "") + (" [%s]" % x.get("name") if x is not n else "")) or "(element without file)"
                    break
                attr = x.get(st[0].lower() + st[1:])
                if attr:
                    v = attr + (" [%s]" % x.get("name") if x is not n else "")
                    break
            r[st] = v or ""
        for st in FONT_STATES:
            v = None
            for x in ui.chain(n):
                el = x.kid(st)
                attr = x.get(st[0].lower() + st[1:])
                style = el.get("style") if el is not None else attr
                if style:
                    fd = ui.font(style)
                    v = "%s: %s %s %s colour %s" % (style, fd.get("face", ""), fd.get("size", ""), fd.get("outline", ""), fd.get("color", ""))
                    break
            r[st] = v or ""
        key = n.get("text")
        r["text"] = ("%s = %s" % (key, ui.strings[key])) if key and key in ui.strings else (key or "")
        clicks = [script_text(x, "OnClick") for x in ui.chain(n)]
        r["OnClick"] = " | ".join("%s @ %s" % c for c in clicks if c)
        snd = []
        for c in clicks:
            if c:
                for m in re.finditer(r"PlaySound(?:File)?\(([^)]*)\)", c[0]):
                    snd.append(self.sound_ref(m.group(1), c[1], "click on " + name))
        r["click_sound"] = "; ".join(snd)
        ent = [script_text(x, "OnEnter") for x in ui.chain(n)]
        r["tooltip"] = " | ".join("%s @ %s" % c for c in ent if c)
        hr, _ = ui.first(n, lambda x: x.kid("HitRectInsets"))
        r["hit_rect"] = ("%s,%s,%s,%s" % (hr.get("left", "0"), hr.get("right", "0"), hr.get("top", "0"), hr.get("bottom", "0"))) if hr is not None else ""
        r["motionScriptsWhileDisabled"] = ui.first(n, lambda x: x.get("motionScriptsWhileDisabled"))[0] or ""
        r["registerForClicks"] = ui.first(n, lambda x: x.get("registerForClicks"))[0] or ""
        self.buttons.append(r)

    def sound_ref(self, arg, where, trigger):
        """A PlaySound argument: a SOUNDKIT constant -> its SoundEntries row -> files; a name; a file."""
        arg = arg.strip().split(",")[0].strip()
        kit = re.match(r"SOUNDKIT\.(\w+)", arg)
        bare = arg.strip("\"'")
        ids, src = [], ""
        if kit:
            ids, src = self.ui.soundkit.get(kit.group(1), ([], ""))
            if not ids:
                src = "NOT IN SOUNDKIT (SharedXML\\Util\\SoundKit.lua): PlaySound(nil) plays nothing"
        elif bare.isdigit():
            ids = [int(bare)]
        elif re.fullmatch(r"[A-Z0-9_]+", bare) and "toast" in trigger:
            # ToastMixin.lua: a style's soundkit string is read as SOUNDKIT[name]
            ids, src = self.ui.soundkit.get(bare, ([], ""))
            if not ids:
                src = "SOUNDKIT[%s] is not defined (SharedXML\\Util\\SoundKit.lua): the toast plays no sound, as Ascension ships it" % bare
        rot = "played in turn: %s (SharedOverwrites.lua PlaySound)" % ids if len(ids) > 1 else ""
        if not ids:
            row = {"sound": arg, "trigger": trigger, "where": where, "kit_defined_at": src}
            self.sound_row(row, None, bare if not kit and not re.fullmatch(r"[A-Z0-9_]+", bare) else None)
        for sid in ids:
            row = {"sound": arg, "trigger": trigger, "where": where, "kit_defined_at": src, "rotation": rot}
            self.sound_row(row, sid)
        return "%s (%s)" % (arg, ("SoundEntries %s" % ids) if ids else src or "a sound name")

    def sound_row(self, row, sid, name=None):
        se = mc.dbc("coa", "SoundEntries")
        i = None
        if sid:
            i = se.row(sid)
        elif name:
            for k in range(se.count):
                if se.str(k, 2).lower() == name.lower():
                    i = k
                    break
        if i is not None:
            folder = se.str(i, 23)
            files = [se.str(i, c) for c in range(3, 13) if se.str(i, c)]
            row.update({"sound_entry": se.u32(i, 0), "name": se.str(i, 2), "files": "; ".join("%s\\%s" % (folder, f) for f in files),
                        "sound_type": se.u32(i, 1), "volume": "%.3f" % se.f32(i, 24), "flags": "0x%x" % se.u32(i, 25),
                        "min_distance": "%.1f" % se.f32(i, 26), "distance_cutoff": "%.1f" % se.f32(i, 27), "advanced": se.u32(i, 29)})
            adv = se.u32(i, 29)
            if adv:
                a = mc.dbc("coa", "SoundEntriesAdvanced")
                ai = a.row(adv)
                if ai is not None:
                    row["advanced"] = "%d: %s" % (adv, ",".join(str(a.u32(ai, c)) if a.u32(ai, c) < 0x10000000 else "%.2f" % a.f32(ai, c) for c in range(1, a.fields)))
        else:
            row["files"] = "NO SoundEntries row for this reference"
        self.sounds.append(row)

    # --- Lua: frames and regions made in code, timers, fades, sounds, the API --------------------------------------------------------

    def lua_scan(self, key):
        text = self.ui.lua(key)
        name = self.ui.files.get(key, key)
        self.lua_texts[name] = text
        lines = text.splitlines()
        own = key.startswith(ADDON) or "manastorm" in key
        for no, line in enumerate(lines, 1):
            w = "%s:%d" % (name, no)
            if not own and "anastorm" not in line and "anastorm" not in self.enclosing(lines, no):
                continue   # another FrameXML file: only its Manastorm lines and functions
            m = re.search(r"(self(?:\.\w+)+|\w+)\s*=\s*(?:CreateFrame\(\s*\"(\w+)\"\s*,\s*\"([^\"]*)\"\s*,\s*([^,)]+)|([\w.]+):Create(Texture|FontString)\(\s*\"([^\"]*)\"\s*,\s*\"(\w+)\"(?:\s*,\s*\"(\w+)\")?)", line)
            if m:
                if m.group(2):
                    self.frames.append({"object": m.group(1), "type": m.group(2), "origin": w + " (made in Lua)", "parent": m.group(4).strip(),
                                        "inherits": "", "notes": "name %s" % m.group(3)})
                else:
                    r = {"object": m.group(1), "type": m.group(6), "origin": w + " (made in Lua)", "parent": m.group(5), "layer": m.group(8),
                         "inherits": m.group(9) or "", "notes": "name %s" % m.group(7)}
                    if m.group(9) and m.group(9) in self.ui.fonts:
                        fd = self.ui.font(m.group(9))
                        r["font"] = "%s: %s %s %s" % (m.group(9), fd.get("face", ""), fd.get("size", ""), fd.get("outline", ""))
                        r["color"] = fd.get("color", "")
                    self.frames.append(r)
            for m in re.finditer(r"(self(?:\.\w+)*|\w+):(SetSize|SetPoint|SetAllPoints|SetAtlas|SetTexture|SetPortraitTexture|SetColorTexture|SetVertexColor|"
                                 r"SetTexCoord|SetJustifyH|SetFrameStrata|SetFrameLevel|SetScale|SetAlpha|RegisterForDrag|SetMovable|SetUserPlaced|"
                                 r"SetClampedToScreen|EnableMouse|SetDesaturated|SetFont|SetFontObject)\(([^)]*)\)", line):
                obj, call, args = m.groups()
                extra = ""
                if call == "SetAtlas":
                    atlas = args.split(",")[0].strip().strip("\"'")
                    info = self.ui.atlas.get(atlas.lower())
                    extra = " -> %s %sx%s coords %s (%s)" % (info["file"], info["w"], info["h"], info["coords"], info["src"]) if info else " -> NOT IN AtlasInfo.lua"
                self.frames.append({"object": obj, "type": "(call)", "origin": w, "notes": "%s(%s)%s" % (call, args.strip(), extra)})
            for m in re.finditer(r"PlaySound(?:File)?\(([^)]*)\)", line):
                fn = self.enclosing(lines, no)
                self.sound_ref(m.group(1), w, "Lua %s" % fn)
            for m in re.finditer(r"(C_Timer\.(?:After|NewTimer|NewTicker)|UIFrameFade(?:In|Out)|UIFrameFlash|SetDuration|AddToastStyle|EnqueueGenericNotification)\(([^)]*)\)", line):
                self.transitions.append({"what": m.group(1), "args": m.group(2).strip(), "where": w, "function": self.enclosing(lines, no),
                                         "duration_ms": self.duration_ms(m.group(1), m.group(2))})
            for m in re.finditer(r"StaticPopup_Show\(\s*\"(\w+)\"", line):
                self.transitions.append({"what": "StaticPopup_Show", "args": m.group(1), "where": w, "function": self.enclosing(lines, no), "duration_ms": ""})
            m = re.match(r"^(\w+)\s*=\s*(.+)$", line)
            if m and not line.startswith(" "):
                self.api.append({"kind": "global", "name": m.group(1), "where": w, "detail": m.group(2)[:120]})
            m = re.match(r"^function\s+([\w.:]+)\s*\(([^)]*)\)", line)
            if m:
                self.api.append({"kind": "function", "name": m.group(1), "where": w, "detail": "(%s)" % m.group(2)})
            for m in re.finditer(r"C_Manastorm\.(\w+)", line):
                self.api.append({"kind": "uses native", "name": "C_Manastorm." + m.group(1), "where": w, "detail": ""})
            for m in re.finditer(r"RegisterEvent\(\s*\"?([\w.]+)\"?\s*\)", line):
                self.api.append({"kind": "listens", "name": m.group(1), "where": w, "detail": ""})

    @staticmethod
    def enclosing(lines, no):
        for k in range(no - 1, -1, -1):
            m = re.match(r"\s*(?:local\s+)?function\s+([\w.:]+)", lines[k])
            if m:
                return m.group(1)
        return "(file scope)"

    @staticmethod
    def duration_ms(what, args):
        parts = [p.strip() for p in args.split(",")]
        try:
            if what.startswith("C_Timer"):
                return str(int(float(parts[0]) * 1000))
            if what.startswith("UIFrameFade"):
                return str(int(float(parts[1]) * 1000))
            if what == "AddToastStyle" and len(parts) >= 6:
                return str(int(float(parts[5]) * 1000))
        except (ValueError, IndexError):
            return "computed at run time"
        return ""


def manastorm_keys(ui):
    """The interface files that are Manastorm's or name it."""
    out = []
    for key, name in sorted(ui.files.items()):
        if key.startswith(ADDON) or "manastorm" in key:
            out.append(key)
            continue
        data = ui.coa.read(name)
        if data and b"anastorm" in data:
            out.append(key)
    return out


def run():
    ui = Interface()
    ex = Extract(ui)
    keys = manastorm_keys(ui)
    for key in keys:
        if key.endswith(".xml"):
            root, _ = parse_xml(ui.coa.read(ui.files[key]), ui.files[key])
            for top in root.kids:
                for n in top.kids:
                    if n.tag in FRAME_TAGS:
                        own = key.startswith(ADDON) or "manastorm" in (n.get("name") or "").lower()
                        if own:
                            ex.expand(n, n.get("parent") or ("UIParent" if not n.get("virtual") else "(template)"))
    for key in keys:
        if key.endswith(".lua"):
            ex.lua_scan(key)
    # only the Lua of other FrameXML files that is Manastorm's: keep their Manastorm lines' rows
    ex.frames = [r for r in ex.frames if ADDON[10:] in r["origin"].lower() or "manastorm" in (r["origin"] + r.get("object", "") + r.get("notes", "")).lower()]
    # the toast style and the static popups (FrameXML), read whole
    for key in keys:
        text = ui.lua(key)
        name = ui.files[key]
        for m in re.finditer(r'StaticPopupDialogs\["(\w*MANASTORM\w*)"\]\s*=\s*\{(.*?)\n\}', text, re.S):
            body = " ".join(m.group(2).split())
            ex.transitions.append({"what": "StaticPopupDialogs", "args": m.group(1), "where": "%s:%d" % (name, text.count("\n", 0, m.start()) + 1),
                                   "function": body[:300], "duration_ms": (re.search(r"timeout\s*=\s*(\d+)", body).group(1) + "000") if re.search(r"timeout\s*=\s*(\d+)", body) else "no timeout"})
        for m in re.finditer(r'AddToastStyle\("ManastormLevel"[^\n]*', text):
            snd = re.search(r'"(UI_[A-Z0-9_]+)"', m.group(0))
            if snd:
                ex.sound_ref('"%s"' % snd.group(1), "%s:%d" % (name, text.count("\n", 0, m.start()) + 1), "toast ManastormLevel shown")
    return ui, ex, keys


def natives_api(ex):
    """Extensions.dll's Manastorm surface, from the reconstruction's reference (docs/DLL_REFERENCE.md: C_Manastorm, its CVar, opcodes, events)."""
    ref = os.path.join(r"E:\WOW COA COMPILE SOURCE AND GAME\ascension-extensions-reconstruction-main", "docs", "DLL_REFERENCE.md")
    text = open(ref, encoding="utf-8", errors="replace").read()
    for no, line in enumerate(text.splitlines(), 1):
        m = re.match(r"\| `(\w+)` \| world \| \(([^)]*)\) \| ([^|]+) \| `(0x[0-9A-F]+)` \| \[AscManastorm\]", line)
        if m:
            ex.api.append({"kind": "Extensions.dll native", "name": "C_Manastorm." + m.group(1), "where": "DLL_REFERENCE.md:%d (Extensions.dll %s)" % (no, m.group(4)),
                           "detail": "args (%s) returns %s" % (m.group(2), m.group(3).strip())})
        m = re.match(r"\| `(0x[0-9A-F]+)` \| ((?:SMSG|CMSG)_\w+) \| \[Asc(Manastorm|PatchData)\]", line)
        if m and "MANASTORM" in m.group(2):
            ex.api.append({"kind": "opcode", "name": m.group(2), "where": "DLL_REFERENCE.md:%d" % no, "detail": m.group(1)})
        m = re.match(r"\| `(\w*MANASTORM\w*)` \| \[AscManastorm\]", line)
        if m:
            ex.api.append({"kind": "event (fired by Extensions.dll)", "name": m.group(1), "where": "DLL_REFERENCE.md:%d" % no, "detail": ""})
    ex.api.append({"kind": "CVar", "name": "manastormObjectiveIconCulling", "where": "DLL_REFERENCE.md (AscManastorm)", "detail": "default 0"})
    ex.api.append({"kind": "client patch (Extensions.dll)", "name": "0x80DB37 jne->jmp while a Manastorm is active; SpellRange rows 114, 445 flags 0 (else 2)",
                   "where": "AscManastorm.cpp OnActiveData (reconstruction)", "detail": "our client: a native equivalent, never a byte patch"})
    ex.api.append({"kind": "client patch (Extensions.dll)", "name": "objective icon geometry scaled by distance / 20 in [1, 10] (0xAF46AC..0xAF46D0)",
                   "where": "AscManastorm.cpp OnObjectUpdate / SetObjectiveIconScale", "detail": "after 0x743EC0, a unit with a raid target icon"})


def render(rows):
    seen, uniq = set(), []
    for r in rows:   # a template reached twice (two inherits paths) gives the same row twice: kept once
        k = tuple(sorted((a, str(b)) for a, b in r.items()))
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    rows[:] = uniq
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    out = ["\t".join(cols)]
    for r in rows:
        out.append("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in cols))
    return "\n".join(out) + "\n"


def write(name, rows):
    text = render(rows)
    with open(os.path.join(DATA_OUT, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return len(rows)


def server_sounds(ex):
    """The server half of Manastorm's sound: Voice of Millhouse's pools and their durations (the module's C++), each row resolved here."""
    import manastorm_assets as ma
    tree = ma.ref_tree()
    p = os.path.join(tree, ma.MODULE, "src", "ManastormVoiceOfMillhouse.cpp")
    text = open(p, encoding="utf-8", errors="replace").read()
    durations = {int(a): int(b) for a, b in re.findall(r"case (\d+): return (\d+);", text)}
    for m in ma.ARRAY.finditer(text):
        line = text.count("\n", 0, m.start()) + 1
        for v in re.findall(r"\b(\d+)\b", re.sub(r"//[^\n]*", "", m.group(2))):
            row = {"sound": v, "trigger": "server: Voice of Millhouse pool %s (SMSG_PLAY_OBJECT_SOUND from emitter 80911)" % m.group(1),
                   "where": "%s/src/ManastormVoiceOfMillhouse.cpp:%d" % (ma.MODULE, line), "duration_ms": durations.get(int(v), "")}
            ex.sound_row(row, int(v))
    m = re.search(r"INTRO_FIRST_TIME\s*=\s*(\d+)", text)
    if m:
        ex.sound_row({"sound": m.group(1), "trigger": "server: first Manastorm intro", "where": "ManastormVoiceOfMillhouse.cpp:%d" % (text.count("\n", 0, m.start()) + 1),
                      "duration_ms": durations.get(int(m.group(1)), "")}, int(m.group(1)))
    for name, val in re.findall(r"constexpr\s+(?:uint32|Milliseconds)\s+(\w*(?:MS|Delay|DELAY|LIFETIME|TIMEOUT)\w*)\s*=\s*(?:Milliseconds\()?(\d+)", "".join(
            open(q, encoding="utf-8", errors="replace").read() for q in sorted(__import__("glob").glob(os.path.join(tree, ma.MODULE, "src", "*.cpp"))))):
        ex.transitions.append({"what": "server constant (agent 1 owns)", "args": name, "where": ma.MODULE + "/src", "function": "", "duration_ms": val})


def channel_of(sound_type, server):
    """The channel our client plays a SoundEntries row on: dialog for SoundType 17 and 31, and 10 when the realm sent it
    (client/WoW/Source/SoundInterface/SoundInterface2.cpp:104 SI2::IsDialogSound, honoured at :791 under Sound_EnableDialog); every other
    row of a PlaySound / PlayObjectSound is the effects channel. Music and ambience are the ZoneMusic / SoundAmbience paths, not a
    SoundType, and no Manastorm row here is played through them."""
    if sound_type in (17, 31) or (server and sound_type == 10):
        return "dialog"
    return "effects"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="regenerate in memory and compare with the committed tables, byte for byte")
    ap.add_argument("--mutate", action="store_true", help="with --check: change one regenerated value first; the check must then fail")
    a = ap.parse_args()
    ui, ex, keys = run()
    natives_api(ex)
    server_sounds(ex)
    for r in ex.sounds:
        if isinstance(r.get("sound_type"), int):
            r["channel"] = channel_of(r["sound_type"], r["trigger"].startswith("server"))
        if r.get("flags"):
            # SoundEntries.Flags 0x200 loops the sound (client/WoW/Source/SoundInterface/SoundInterface2.cpp:934)
            r["loop"] = "yes" if int(r["flags"], 16) & 0x200 else "no"
    counts = {}
    for name, rows in (("ui_frames.tsv", ex.frames), ("ui_buttons.tsv", ex.buttons), ("ui_sounds.tsv", ex.sounds), ("ui_transitions.tsv", ex.transitions),
                       ("ui_api.tsv", ex.api)):
        if a.check:
            if a.mutate and name == "ui_frames.tsv":
                rows[0] = dict(rows[0], size="1x1")
            text = render(rows)
            with open(os.path.join(DATA_OUT, name), encoding="utf-8", newline="") as f:
                have = f.read().replace("\r\n", "\n")   # a checkout may give the committed table CRLF line ends
            counts[name] = (len(rows), text == have)
        else:
            counts[name] = write(name, rows)
    print("interface files read: %d (%d XML errors), Manastorm's: %d; templates %d, font objects %d, atlases %d, global strings %d, sound kits %d" % (
        len(ui.files), len(ui.errors), len(keys), len(ui.templates), len(ui.fonts), len(ui.atlas), len(ui.strings), len(ui.soundkit)))
    print(counts)
    if a.check:
        bad = {k: v for k, v in counts.items() if not v[1]}
        print("FAULT tables differ from what the archives give now: %s" % sorted(bad) if bad else "the committed UI tables equal the archives, byte for byte")
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

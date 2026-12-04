"""Every interface XML file: elements our loader makes, templates and mixins that exist, anchors to frames that exist, handlers our objects know, textures, fonts and atlases that exist in the archive chain, rects on the screen."""
import collections
import os
import re

import common
import uidata
from retail_db2 import Tables

BSL = common.BSL
# Elements that are a frame: each needs a factory. RetailFrames.cpp's types and the engine's. Layout elements are not listed.
REGION_TAGS = {"Texture", "FontString", "MaskTexture", "Line", "NormalTexture", "PushedTexture", "DisabledTexture", "HighlightTexture", "CheckedTexture", "DisabledCheckedTexture",
               "ThumbTexture", "BarTexture", "ColorWheelTexture", "ColorWheelThumbTexture", "ColorValueTexture", "ColorValueThumbTexture", "ColorAlphaTexture", "ColorAlphaThumbTexture",
               "SwipeTexture", "EdgeTexture", "BlingTexture", "ButtonText", "FontStringHeader1", "FontStringHeader2", "FontStringHeader3", "FontStringHeader4",
               "BarLineTexture"}
FILE_ATTRS = ("file", "bgFile", "edgeFile", "texture")
TOP_LEVEL_NON_FRAME = {"Script", "Include", "Font", "FontFamily", "Texture", "FontString", "ScopedModifier", "Actor", "AnimationGroup", "Animation", "Line", "MaskTexture"}
FRAME_CHILD_HOLDERS = {"Frames"}


def texture_exists(chain, value):
    """Our CSimpleRender.cpp: a number names FileData\\<id>.blp; a path takes .blp when it has no extension, and a .tga or .blp as written."""
    value = value.strip().replace("/", BSL)
    if not value or value.lower() in ("none",):
        return True
    if value.isdigit():
        return chain.has("FileData" + BSL + value + ".blp")
    low = value.lower()
    if low.endswith((".blp", ".tga")):
        return chain.has(low) or chain.has(low[:-4] + ".blp")
    return chain.has(low + ".blp") or chain.has(low + ".tga") or chain.has(low)


def factories():
    names = set()
    for path in uidata.cpp_sources():
        if "Frame" not in path and "Retail" not in path and "Glue" not in path and "Ui" not in path:
            continue
        text = common.read_text(path)
        names.update(re.findall(r'FrameXML_RegisterFactory\(\s*"(\w+)"', text))
    # RetailFrames.cpp names its types in a table: { { "FogOfWarFrame", 0, LUA_NOREF, nullptr }, ...
    text = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Core", "RetailFrames.cpp"))
    names.update(re.findall(r'\{\s*"(\w+)"\s*,\s*0\s*,\s*LUA_NOREF', text))
    return names


def run(result, shared):
    ui = uidata.interface(shared)
    chain = shared.chain
    natives = uidata.natives(shared)
    rows = uidata.records(shared)
    sets = {x[3] for x in rows if x[0] == "S"}
    keys = {x[3] for x in rows if x[0] == "K"}
    literal = natives.literals
    lua_frame_names = {x[7] for x in rows if x[0] == "C" and x[4] == "CreateFrame" and len(x) > 7 and x[7]}

    # names: every named object, each with its file. Names fold case: FrameXML's and Lua's names of templates are looked up without it (retail's own XML spells WoWScrollBox and WowScrollBox).
    named = {}
    templates = {}
    frame_tags = collections.Counter()
    intrinsic = set()
    for path, tree in ui.xml.items():
        for node in uidata.walk(tree):
            name = node.attrs.get("name")
            if name and node.attrs.get("intrinsic") == "true":
                intrinsic.add(name)
            if name and (node.attrs.get("virtual") == "true" or node.attrs.get("intrinsic") == "true" or node.tag == "Font"):
                templates.setdefault(name.lower(), (path, node))
            elif name and "$" not in name:
                named.setdefault(name.lower(), path)

    def expand(node, parent_name, depth, seen):
        """The names a frame's children take: $parent is the frame's; a template's children come with it."""
        if depth > 12:
            return
        for child in node.children:
            own = child.attrs.get("name")
            full = parent_name
            if own and child.attrs.get("virtual") != "true":
                full = own.replace("$parent", parent_name or "").replace("$Parent", parent_name or "")
                named.setdefault(full.lower(), "")
            for inherit in re.split(r"[,\s]+", child.attrs.get("inherits", "").strip()):
                if inherit and own and child.attrs.get("virtual") != "true" and inherit.lower() in templates and inherit.lower() not in seen:
                    expand(templates[inherit.lower()][1], full, depth + 1, seen | {inherit.lower()})
            if child.attrs.get("virtual") != "true":
                expand(child, full, depth + 1, seen)

    for path, tree in ui.xml.items():
        expand(tree, "", 0, frozenset())
    result.note("%d XML files, %d named objects with templates expanded, %d templates, %d intrinsic types" % (len(ui.xml), len(named), len(templates), len(intrinsic)))
    made = factories()
    frames = texture_refs = bad_textures = atlas_refs = 0

    tables = Tables()
    elements = {r["ID"]: str(r.get("Name") or "").lower() for r in tables["UiTextureAtlasElement"]}
    atlas_file = {r["ID"]: r.get("FileDataID") for r in tables["UiTextureAtlas"]}
    atlases = {}
    for r in tables["UiTextureAtlasMember"]:
        for name in (str(r.get("CommittedName") or "").lower(), elements.get(r.get("UiTextureAtlasElementID"), "")):
            if name:
                atlases[name] = atlas_file.get(r.get("UiTextureAtlasID"))
    result.note("%d atlas names by UiTextureAtlasMember and Element" % len(atlases))

    # the panels the realm has no system for: reported apart, each by the addon's own name
    missing_textures = collections.defaultdict(list)
    missing_atlases = collections.defaultdict(list)
    missing_atlas_files = collections.defaultdict(list)
    scripts_unknown = collections.defaultdict(list)
    tags_unknown = collections.defaultdict(list)
    inherit_unknown = collections.defaultdict(list)
    mixin_unknown = collections.defaultdict(list)
    anchor_unknown = collections.defaultdict(list)
    offscreen = []
    bad_size = []

    def known_frame_tag(tag):
        return tag in made or tag in intrinsic or tag in TOP_LEVEL_NON_FRAME or tag in REGION_TAGS

    known_scripts = literal | {"OnLoad", "OnShow", "OnHide"}
    for path, tree in ui.xml.items():
        for node in uidata.walk(tree):
            where = "%s:%d" % (path, node.line)
            parent = node.parent
            if parent is not None and (parent.tag in FRAME_CHILD_HOLDERS or parent.tag in ("Ui", "ScopedModifier")):
                frames += 1
                frame_tags[node.tag] += 1
                if not known_frame_tag(node.tag):
                    tags_unknown[node.tag].append(where)
            if parent is not None and parent.tag == "Scripts" and node.tag not in known_scripts:
                scripts_unknown[node.tag].append(where)
            inherits = node.attrs.get("inherits")
            if inherits:
                for name in re.split(r"[,\s]+", inherits.strip()):
                    if name and name.lower() not in templates and name.lower() not in named:
                        inherit_unknown[name].append(where)
            for attr in ("mixin", "secureMixin"):
                if attr in node.attrs:
                    for name in re.split(r"[,\s]+", node.attrs[attr].strip()):
                        if name and name not in sets and name not in literal:
                            mixin_unknown[name].append(where)
            if node.tag == "Anchor":
                rel = node.attrs.get("relativeTo")
                if rel and "$" not in rel and rel.lower() not in named and rel not in lua_frame_names and rel not in literal and rel not in sets:
                    anchor_unknown[rel].append(where)
                for axis in ("x", "y"):
                    value = node.attrs.get(axis)
                    try:
                        if value is not None and abs(float(value)) > 8192:
                            offscreen.append("%s %s=%s" % (where, axis, value))
                    except ValueError:
                        pass
            if node.tag == "Size" and parent is not None:
                for axis in ("x", "y"):
                    value = node.attrs.get(axis)
                    try:
                        if value is not None and float(value) < 0:
                            bad_size.append("%s %s=%s" % (where, axis, value))
                    except ValueError:
                        pass
            for attr in FILE_ATTRS:
                value = node.attrs.get(attr)
                if value and node.tag not in ("Script", "Include"):
                    if node.tag == "Font" and attr != "font":
                        continue
                    texture_refs += 1
                    if not texture_exists(chain, value):
                        bad_textures += 1
                        missing_textures[value.lower()].append(where)
            atlas = node.attrs.get("atlas")
            if atlas:
                atlas_refs += 1
                low = atlas.lower()
                if low not in atlases:
                    missing_atlases[low].append(where)
                elif atlases[low] and not chain.has("FileData" + BSL + "%s.blp" % atlases[low]):
                    missing_atlas_files[low].append("%s FileData %s" % (where, atlases[low]))
            font = node.attrs.get("font")
            if font and node.tag in ("Font", "FontFamily", "FontString", "Member"):
                if "\\" in font or "/" in font:
                    if not (chain.has(font) or os.path.exists(os.path.join(common.GAME, font.replace(BSL, os.sep)))):
                        missing_textures[font.lower()].append(where)

    # the same, for literals in Lua: a string that is a path to an interface texture, an atlas passed by a literal
    for x in rows:
        if x[0] == "C" and x[3] == "m" and x[4] in ("SetAtlas", "SetNormalAtlas", "SetPushedAtlas", "SetHighlightAtlas", "SetDisabledAtlas", "SetCheckedAtlas", "SetDisabledCheckedAtlas", "SetThumbAtlas", "SetColorAtlas") and len(x) > 7 and x[7]:
            low = x[7].lower()
            atlas_refs += 1
            if low not in atlases:
                missing_atlases[low].append("%s:%s" % (x[1], x[2]))
            elif atlases[low] and not chain.has("FileData" + BSL + "%s.blp" % atlases[low]):
                missing_atlas_files[low].append("%s:%s FileData %s" % (x[1], x[2], atlases[low]))
        elif x[0] == "C" and x[3] == "m" and x[4] in ("SetTexture", "SetNormalTexture", "SetPushedTexture", "SetHighlightTexture", "SetDisabledTexture", "SetCheckedTexture", "SetDisabledCheckedTexture", "SetMask", "SetStatusBarTexture", "SetSwipeTexture", "SetEdgeTexture", "SetBlingTexture", "SetFont") and len(x) > 7 and x[7]:
            value = x[7]
            if BSL in value or "/" in value:
                texture_refs += 1
                if x[4] == "SetFont":
                    continue
                if not texture_exists(chain, value):
                    bad_textures += 1
                    missing_textures[value.lower()].append("%s:%s" % (x[1], x[2]))
    result.note("%d frame elements: %s" % (frames, ", ".join("%s %d" % kv for kv in frame_tags.most_common(14))))
    result.note("%d texture references by XML attribute or Lua literal, %d names resolve to nothing; %d atlas references, %d atlas names unknown, %d atlases whose file is not held" % (
        texture_refs, len(missing_textures), atlas_refs, len(missing_atlases), len(missing_atlas_files)))

    def report(title, table):
        for name, where in sorted(table.items()):
            result.fault("%s %s: %d: %s" % (title, name, len(where), " ".join(where[:2])))

    # A file retail's own listfile does not name is retail's dead reference (the client it ships for has it not either), a count and not a fault.
    listed = common.retail_interface_listfile()
    dead = {}
    for name in list(missing_textures):
        stem = name.replace(BSL, "/")
        stem = stem[:-4] if stem.endswith((".blp", ".tga", ".png")) else stem
        if not any(stem + ext in listed for ext in (".blp", ".tga", ".png", "")) and not name.endswith(".ttf"):
            dead[name] = missing_textures.pop(name)
    result.note("%d of those names retail's own listfile does not hold either: retail's dead references, %s" % (len(dead), ", ".join(sorted(dead))[:400]))
    report("no factory for the element", tags_unknown)
    report("no object knows the handler", scripts_unknown)
    report("no such template", inherit_unknown)
    report("no such mixin", mixin_unknown)
    report("anchor to no such frame", anchor_unknown)
    report("texture or font not in the archive chain", missing_textures)
    report("no such atlas", missing_atlases)
    report("atlas's file not in the archive chain", missing_atlas_files)
    for row in offscreen[:200]:
        result.fault("an anchor off any screen: %s" % row)
    for row in bad_size[:200]:
        result.fault("a negative size: %s" % row)
    result.cannot("Anchors by $parent through a template, and a rect Lua sets later, are not resolved here; a frame's final rect needs a layout engine. sweep/layout_check.lua reads it on a client.")

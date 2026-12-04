"""Retail's UI widgets for the realm's maps: client/WoW/Source/Retail/Game/Hud/WidgetData.inc.

  python tools/retail_widgets.py

Retail draws its world-state widgets (battleground scores, capture bars, zone objectives) from its own tables,
evaluated on the client against the world states the server sends: UiWidget (its visualization, map, condition, sets),
UiWidgetVisualization (type, texture kits, size, animations), UiWidgetMap, UiWidgetXWidgetSet, and its values --
UiWidgetConstantSource (a constant), UiWidgetDataSource (a world state, type 0, or a world state expression, type 1),
UiWidgetStringSource (text with world state tokens) -- each bound to a field of the type's visualization info by
UiWidgetVisTypeDataReq (its name, value type and default). The realm's server sends 3.3.5's world states; retail kept
their ids for the old maps (Warsong Gulch's captures 1581/1582, Alterac Valley's reinforcements 3127/3128 ...), so
retail's widgets for those maps read the realm's values.

What the client gets: every widget on a map of the realm's game (Map.ExpansionID <= 2) whose visualization type it
draws, with its sources; the PlayerCondition rows they name (only the fields the client evaluates, and whether the
row asks for anything else -- such a row is not met); the WorldStateExpression rows they reach (directly, through a
condition, or nested in another expression). Every expression is decoded here by TrinityCore's reading of retail's
bytecode (ConditionMgr::IsMeetingWorldStateExpression) and must consume its bytes exactly. Every field a request sets
is one of the documented structure's (Blizzard_APIDocumentationGenerated/UIWidgetManagerDocumentation.lua).
"""
import glob
import os
import re
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "client", "WoW", "Source", "Retail", "Game", "Hud", "WidgetData.inc")
DOCS = os.path.join(os.path.dirname(ROOT), "retail", "wow-ui-source", "Interface", "AddOns",
                    "Blizzard_APIDocumentationGenerated", "UIWidgetManagerDocumentation.lua")

# the visualization types the client draws: type -> (documented structure)
VIS_TYPES = {
    0: "IconAndTextWidgetVisualizationInfo",
    1: "CaptureBarWidgetVisualizationInfo",
    2: "StatusBarWidgetVisualizationInfo",
    3: "DoubleStatusBarWidgetVisualizationInfo",
    4: "IconTextAndBackgroundWidgetVisualizationInfo",
    8: "TextWithStateWidgetVisualizationInfo",
    10: "BulletTextListWidgetVisualizationInfo",
    14: "DoubleStateIconRowVisualizationInfo",
    25: "TextWithSubtextWidgetVisualizationInfo",
}

# a request's field where its name is not the field's own (name after "<Type>: ")
RENAMES = {
    "State Value": "state",
    "Shown State Value": "shownState",
    "Tooltip Location": "tooltipLoc",
    "Left Bar Tooltip Location": "leftBarTooltipLoc",
    "Right Bar Tooltip Location": "rightBarTooltipLoc",
    "Shift Text Setting": "shiftTextType",
    "Glow Anim": "glowAnimType",
    "Glow Animation": "glowAnimType",
    "Fill Direction": "fillDirectionType",
    "Bar Fill Color Tint": "colorTint",
    "Bar Fill Motion Type": "fillMotionType",
    "Bar Text Color": "barTextEnabledState",
    "Glow Shown State": "showGlowState",
    "Subtext": "subText",
    "Subtext Color": "subTextEnabledState",
    "Subtext Size Type": "subTextSizeType",
    "Subtext Font Type": "subTextFontType",
    "Subtext Horizontal Alignment": "subTextHAlign",
    "Text Horizontal Alignment": "hAlign",
    "Horizontal Alignment": "hAlign",
}
# per type: a "Text Color" is the text's enabled state (WidgetEnabledState), a "Font Type" its font
TYPE_RENAMES = {
    2: {"Text Color": "textEnabledState"},
    8: {"Text Color": "enabledState"},
    10: {"Text Color": "enabledState"},
    25: {"Text Color": "enabledState", "Text Font Type": "fontType"},
}

# PlayerCondition fields the client evaluates; any other set field makes the row unmet. Not evaluated, as retail's
# meaning does not apply here: ContentTuningID (retail's squished level ranges, not a 3.3.5 level), WeaponSubclassMask
# (1048866 on 48,454 of retail's rows -- no weapon requirement; its meaning unproven), Flags other than Invert,
# Disabled and InvertModifierTree (ClientExecutable, WithinOrAboveRecord ... describe how retail evaluates).
DEFAULTS = {"Gender": -1, "NativeGender": -1, "MinExpansionLevel": -1, "MaxExpansionLevel": -1,
            "ChrSpecializationIndex": -1, "ChrSpecializationRole": -1, "PowerType": -1,
            "MaxExpansionTier": -1, "MinExpansionTier": -1}
IGNORED = {"ID", "Failure_description_lang", "ContentTuningID", "WeaponSubclassMask", "Flags"}
EVALUATED = {"RaceMasks", "ClassMask", "MinLevel", "MaxLevel", "Gender", "NativeGender", "CurrentPvpFaction",
             "AreaLogic", "AreaID", "AuraSpellLogic", "AuraSpellID", "AuraStacks", "WorldStateExpressionID",
             "SpellLogic", "SpellID", "AchievementLogic", "Achievement", "PrevQuestLogic", "PrevQuestID"}


def camel(name):
    words = name.strip().split()
    return words[0].lower() + "".join(w[:1].upper() + w[1:] for w in words[1:])


def field_key(vis_type, name):
    tail = name.split(": ", 1)[1].strip()
    m = re.match(r"Partition (\d) Value$", tail)
    if m:
        return "partitionValues[%s]" % m.group(1)
    m = re.match(r"Line (\d)$", tail)
    if m:
        return "lines[%s]" % m.group(1)
    m = re.match(r"(Left|Right) Icon (\d) State( (\d) Tooltip)?$", tail)
    if m:
        side = m.group(1).lower() + "Icons"
        return "%s[%s].%s" % (side, m.group(2), "state%sTooltip" % m.group(4) if m.group(3) else "iconState")
    return TYPE_RENAMES.get(vis_type, {}).get(tail) or RENAMES.get(tail) or camel(tail)


def doc_structures():
    src = open(DOCS, encoding="utf-8").read()
    out = {}
    for m in re.finditer(r'Name = "(\w+)",\s*Type = "Structure",\s*Fields =\s*\{(.*?)\n\t\t\t\},', src, re.S):
        out[m.group(1)] = [(n, t) for n, t in re.findall(r'Name = "(\w+)", Type = "(\w+)"', m.group(2))]
    return out


# --- world state expressions (TrinityCore's reading) ---------------------------------------------------------------

class Expr:
    def __init__(self, data):
        self.data = data
        self.pos = 0
        self.states = set()
        self.nested = set()

    def u8(self):
        v = self.data[self.pos]
        self.pos += 1
        return v

    def i32(self):
        v = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return v

    def single(self):
        kind = self.u8()
        if kind == 1:
            self.i32()
        elif kind == 2:
            self.states.add(self.i32())
        elif kind == 3:
            fn = self.i32()
            a = self.single_value_for_nested()
            self.single()
            if fn == 22 and a is not None:
                self.nested.add(a)

    def single_value_for_nested(self):
        # the nested expression's id is its first argument, a constant
        start = self.pos
        kind = self.data[self.pos]
        if kind == 1:
            self.pos += 1
            return self.i32()
        self.pos = start
        self.single()
        return None

    def value(self):
        self.single()
        if self.u8():
            self.single()

    def relop(self):
        self.value()
        if self.u8():
            self.value()

    def parse(self):
        if not self.data or not self.u8():
            return
        self.relop()
        while self.pos < len(self.data):
            if not self.u8():
                break
            self.relop()


def c_string(text):
    out = []
    for b in (text or "").encode("utf-8"):
        c = chr(b)
        if c == "\\":
            out.append("\\\\")
        elif c == '"':
            out.append('\\"')
        elif 32 <= b < 127:
            out.append(c)
        else:
            out.append("\\%03o" % b)
    return '"' + "".join(out) + '"'


def main():
    t = retail_db2.Tables()
    docs = doc_structures()
    ours = {m["ID"] for m in t["Map"] if m["ExpansionID"] <= 2}
    vis = {r["ID"]: r for r in t["UiWidgetVisualization"]}
    kits = {r["ID"]: r["KitPrefix"] for r in t["UiTextureKit"]}
    reqs = {r["ID"]: r for r in t["UiWidgetVisTypeDataReq"]}
    maps = defaultdict(set)
    for r in t["UiWidgetMap"]:
        maps[r["ParentWidgetID"]].add(r["MapID"])
    sets = defaultdict(set)
    for r in t["UiWidgetXWidgetSet"]:
        sets[r["UiWidgetID"]].add(r["ParentSet"])
    sources = defaultdict(list)
    for r in t["UiWidgetConstantSource"]:
        sources[r["ParentWidgetID"]].append((r["ReqID"], 0, r["Value"], ""))
    unsupported_types = defaultdict(int)
    for r in t["UiWidgetDataSource"]:
        if r["SourceType"] in (0, 1):
            sources[r["ParentWidgetID"]].append((r["ReqID"], 1 if r["SourceType"] == 0 else 2, r["SourceID"], ""))
        else:
            sources[r["ParentWidgetID"]].append((r["ReqID"], 4, r["SourceType"], ""))
            unsupported_types[r["SourceType"]] += 1
    for r in t["UiWidgetStringSource"]:
        sources[r["ParentWidgetID"]].append((r["ReqID"], 3, 0, r["Value_lang"] or ""))

    # the request fields, checked against the documented structures
    errors = []
    req_rows = []
    for rid, r in sorted(reqs.items()):
        if r["VisType"] not in VIS_TYPES:
            continue
        key = field_key(r["VisType"], r["Name"])
        doc = dict(docs[VIS_TYPES[r["VisType"]]])
        base = key.split("[")[0]
        if base not in doc:
            errors.append("%d %r -> %s not in %s" % (rid, r["Name"], key, VIS_TYPES[r["VisType"]]))
        req_rows.append((rid, r["VisType"], r["ValueType"], r["Default"], key))
    if errors:
        raise SystemExit("unmapped request fields:\n  " + "\n  ".join(errors))

    # the documented fields no request sets and the widget's own records do not give: their documented empty value
    common = {"widgetSizeSetting", "textureKit", "frameTextureKit", "hasTimer", "orderIndex", "widgetTag", "inAnimType",
              "outAnimType", "widgetScale", "layoutDirection", "modelSceneLayer", "scriptedAnimationEffectID"}
    doc_defaults = []
    for vt, struct_name in sorted(VIS_TYPES.items()):
        set_fields = {key.split("[")[0] for rid, v, _, _, key in req_rows if v == vt}
        for name, kind in docs[struct_name]:
            if name in common or name in set_fields:
                continue
            lua = 3 if kind == "table" else (1 if kind in ("string", "cstring", "textureKit") else (2 if kind == "bool" else 0))
            doc_defaults.append((vt, name, lua))

    widgets = []
    skipped = defaultdict(int)
    for w in t["UiWidget"]:
        wm = maps.get(w["ID"], set()) | ({w["MapID"]} if w["MapID"] else set())
        if not wm or not (wm & ours):
            continue
        v = vis.get(w["VisID"])
        if not v or v["VisType"] not in VIS_TYPES:
            skipped[v["VisType"] if v else -1] += 1
            continue
        widgets.append(w)

    cond_rows = {}
    pc = t["PlayerCondition"]
    expr_ids = set()
    for w in widgets:
        cid = w["PlayerConditionID"]
        if cid and cid not in cond_rows:
            r = pc.get(cid)
            if r is None:
                cond_rows[cid] = None
                continue
            asked = [k for k, val in r.items() if k not in IGNORED and k not in EVALUATED
                     and val != DEFAULTS.get(k, 0) and not (isinstance(val, list) and not any(val))
                     and val not in ("", None)]
            cond_rows[cid] = (r, asked)
            if r["WorldStateExpressionID"]:
                expr_ids.add(r["WorldStateExpressionID"])
        for s in sources[w["ID"]]:
            if s[1] == 2:
                expr_ids.add(s[2])

    exprs = {r["ID"]: r["Expression"] for r in t["WorldStateExpression"]}
    done = {}
    todo = list(expr_ids)
    bad = []
    while todo:
        eid = todo.pop()
        if eid in done or eid not in exprs:
            continue
        e = Expr(bytes.fromhex(exprs[eid]))
        try:
            e.parse()
        except (IndexError, struct.error):
            bad.append(eid)
        if e.pos != len(e.data):
            bad.append(eid)
        done[eid] = exprs[eid]
        todo.extend(e.nested)
    if bad:
        raise SystemExit("expressions not read whole: %s" % sorted(set(bad))[:20])

    lines = ["// Generated by pipeline/tools/retail_widgets.py from retail's tables (12.1.5); do not edit.", ""]
    lines.append("const WidgetReq kWidgetReqs[] = {")
    for rid, vt, valueType, default, key in req_rows:
        lines.append("    { %d, %d, %d, %d, %s }," % (rid, vt, valueType, default, c_string(key)))
    lines.append("};")
    lines.append("")
    lines.append("// documented fields no request sets: type, field, its empty value's kind (0 number, 1 string, 2 bool, 3 table)")
    lines.append("const WidgetDocField kWidgetDocFields[] = {")
    for vt, name, lua in doc_defaults:
        lines.append("    { %d, %s, %d }," % (vt, c_string(name), lua))
    lines.append("};")
    lines.append("")
    set_list, map_list, src_list = [], [], []
    lines.append("const WidgetDef kWidgets[] = {")
    for w in sorted(widgets, key=lambda w: w["ID"]):
        v = vis[w["VisID"]]
        ws = sorted(sets.get(w["ID"]) or ({w["ParentSetID"]} if w["ParentSetID"] else set()))
        wm = sorted((maps.get(w["ID"], set()) | ({w["MapID"]} if w["MapID"] else set())) & ours)
        srcs = sorted(sources[w["ID"]], key=lambda s: (s[0], s[1]))
        lines.append("    { %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %s, %s, %s, %d, %d, %d, %d, %d, %d }," % (
            w["ID"], v["VisType"], w["PlayerConditionID"], w["OrderIndex"], w["LayoutDirection"], v["SizeSetting"],
            v["WidgetScale"], v["InAnimType"], v["OutAnimType"], v["ModelSceneLayer"], v["ScriptedAnimationEffectID"],
            c_string(kits.get(v["TextureKit"], "")), c_string(kits.get(v["FrameTextureKit"], "")),
            c_string(w["WidgetTag"] or ""), len(set_list), len(ws), len(map_list), len(wm), len(src_list), len(srcs)))
        set_list.extend(ws)
        map_list.extend(wm)
        src_list.extend(srcs)
    lines.append("};")
    lines.append("")
    lines.append("const int32_t kWidgetSets[] = {")
    for i in range(0, len(set_list), 16):
        lines.append("    " + ", ".join(str(x) for x in set_list[i:i + 16]) + ",")
    lines.append("};")
    lines.append("")
    lines.append("const int32_t kWidgetMaps[] = {")
    for i in range(0, len(map_list), 16):
        lines.append("    " + ", ".join(str(x) for x in map_list[i:i + 16]) + ",")
    lines.append("};")
    lines.append("")
    lines.append("// req, kind (0 constant, 1 world state, 2 world state expression, 3 text, 4 a source this client has not "
                 "got: its source type), value, text")
    lines.append("const WidgetSource kWidgetSources[] = {")
    for req, kind, value, text in src_list:
        lines.append("    { %d, %d, %d, %s }," % (req, kind, value, c_string(text)))
    lines.append("};")
    lines.append("")
    lines.append("// id, met at all (false: asks for something this client does not evaluate), race masks, class mask, levels,")
    lines.append("// gender, native gender, pvp faction, flags, area logic and ids, aura logic, ids and stacks, expression,")
    lines.append("// spell logic and ids, achievement logic and ids, previous quest logic and ids")
    lines.append("const WidgetCondition kWidgetConditions[] = {")
    unmet = []
    for cid in sorted(cond_rows):
        row = cond_rows[cid]
        if row is None:
            lines.append("    { %d, false }," % cid)
            unmet.append((cid, ["missing"]))
            continue
        r, asked = row
        if asked:
            unmet.append((cid, asked))
        rm = r["RaceMasks"]
        lines.append("    { %d, %s, { %du, %du }, %d, %d, %d, %d, %d, %d, %d, %d, { %s }, %d, { %s }, { %s }, %d, %d, { %s }, %d, { %s }, %d, { %s } }," % (
            cid, "false" if asked else "true", rm[0] & 0xFFFFFFFF, rm[1] & 0xFFFFFFFF, r["ClassMask"], r["MinLevel"],
            r["MaxLevel"], r["Gender"], r["NativeGender"], r["CurrentPvpFaction"], r["Flags"], r["AreaLogic"],
            ", ".join(str(x) for x in r["AreaID"]), r["AuraSpellLogic"], ", ".join(str(x) for x in r["AuraSpellID"]),
            ", ".join(str(x) for x in r["AuraStacks"]), r["WorldStateExpressionID"], r["SpellLogic"],
            ", ".join(str(x) for x in r["SpellID"]), r["AchievementLogic"], ", ".join(str(x) for x in r["Achievement"]),
            r["PrevQuestLogic"], ", ".join(str(x) for x in r["PrevQuestID"])))
    lines.append("};")
    lines.append("")
    lines.append("const WidgetExpression kWidgetExpressions[] = {")
    for eid in sorted(done):
        lines.append("    { %d, %s }," % (eid, c_string(done[eid])))
    lines.append("};")
    lines.append("")
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines))

    print("%s: %d widgets (%d sources), %d request fields, %d conditions (%d asking for more than the client evaluates), "
          "%d expressions" % (OUT, len(widgets), len(src_list), len(req_rows), len(cond_rows), len(unmet), len(done)))
    print("  widgets of types not drawn here: %s" % dict(skipped))
    print("  data sources of other types (left at their default): %s" % dict(sorted(unsupported_types.items())))
    asked_fields = defaultdict(int)
    for _, asked in unmet:
        for a in asked:
            asked_fields[a] += 1
    print("  unmet conditions ask for: %s" % dict(asked_fields))


if __name__ == "__main__":
    main()

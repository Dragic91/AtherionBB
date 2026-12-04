"""The inventory of retail's whole game interface against ours: every system, nothing missed.

  python tools/retail_ui_inventory.py build [snapshot]   fetch, read and measure; write the report and the data
  python tools/retail_ui_inventory.py snapshot <out>      the Lua that dumps the running client's surface (dev.py)

Retail's game interface is its Blizzard_* addons whose mainline table of contents lets them load in the game (no
## AllowLoad, or Game / Both), each with exactly the files that table loads there (its lines' conditions read as the
mainline game reads them, [Family] and [Game] resolved, every XML's <Include> and <Script> followed). Retail's API
is its own generated documentation (Blizzard_APIDocumentationGenerated): every system, its namespace, functions and
events, and the widget objects' methods (its ScriptObject systems).

For each addon the report lists what it is built of and what it needs from the client: the natives it calls (C_
functions, and the global functions no retail Lua defines), the events it registers, the console variables it reads
or sets, the settings it registers, its saved variables, its named frames, its load-on-demand and dependencies. With
a snapshot of the running client (snapshot: the game's globals and the retail scope's, every C_ table's members, the
events the client knows, the console variables it has, every widget type's methods), each need is marked present or
missing. Output: pipeline/out/retail_ui/inventory.json (everything) and REPORT.md (per addon, and the totals).
"""
import collections
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_glue  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out", "retail_ui")
DOCS = "blizzard_apidocumentationgenerated"



# Names the game addons call that retail's own game state has not got either (read from retail's image: the glue's
# and the shop's natives, and names nothing defines), with the evidence of each
def _not_game():
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "retail", "not_game_natives.tsv")
    with open(path, encoding="utf-8") as f:
        return {line.split("	")[0] for line in list(f)[1:] if line.strip()}


NOT_GAME = _not_game()

def text(fdid):
    path = retail_cdn.path(fdid)
    if not os.path.exists(path):
        return None
    with open(path, "rb") as f:
        return f.read().decode("utf-8", errors="replace").lstrip("\ufeff")


def mainline_toc(addon, files):
    """The addon's mainline table of contents: <addon>_Mainline.toc, else <addon>.toc."""
    for name in (f"interface/addons/{addon}/{addon}_mainline.toc", f"interface/addons/{addon}/{addon}.toc"):
        if name in files:
            return name
    return None


def resolve(path, folder, files):
    """A file path a toc or XML names, relative to `folder`, as the listfile names it (None when absent). [Family]
    and [Game] are the mainline client's own substitutions."""
    path = path.strip().replace("\\", "/")
    candidates = [path]
    # the mainline client's own substitutions: [Family] its flavour, [Game] its game mode
    candidates = [c.replace("[Family]", "Mainline").replace("[Game]", "Standard") for c in candidates]
    for candidate in candidates:
        full = os.path.normpath(folder + "/" + candidate).replace("\\", "/").lower()
        if full in files:
            return full
    return None


def line_allowed(line):
    """Whether a toc line loads in mainline's game: every [condition] on it allows (AllowLoad*, ExcludeLoad*,
    AllowLoadEnvironment; [Bootstrap] and [LoadIntoEnvironment] load)."""
    for cond in re.findall(r"\[([^\]]*)\]", line):
        words = cond.replace(",", " ").replace(":", " ").lower().split()
        if not words or words[0] in ("bootstrap", "family", "game", "loadintoenvironment"):
            continue
        key, values = words[0], words[1:]
        if key == "allowload" and not ("game" in values or "both" in values):
            return False
        if key == "allowloadgametype" and not ({"mainline", "standard"} & set(values)):
            return False
        if key == "excludeloadgametype" and ({"mainline", "standard"} & set(values)):
            return False
        if key == "allowloadenvironment" and not ({"global", "game", "both"} & set(values)):
            return False
        if key == "allowloadtextlocale" and "enus" not in values:
            return False
    return True


def load_list(addon, files):
    """The addon's files in load order (its toc's lines, every XML's includes and scripts followed), and its toc's
    directives."""
    toc = mainline_toc(addon, files)
    if not toc:
        return [], {}
    body = text(files[toc]) or ""
    folder = f"interface/addons/{addon}"
    directives = {}
    order = []
    seen = set()

    def add(path):
        if path in seen:
            return
        seen.add(path)
        order.append(path)
        if path.endswith(".xml"):
            xml = text(files[path]) or ""
            xml = re.sub(r"<!--.*?-->", "", xml, flags=re.S)
            for m in re.finditer(r"<(Include|Script)\b[^>]*\bfile\s*=\s*\"([^\"]+)\"", xml):
                found = resolve(m.group(2), os.path.dirname(path), files)
                if found:
                    add(found)

    for line in body.splitlines():
        if line.startswith("##"):
            m = re.match(r"##\s*([A-Za-z-]+)\s*:\s*(.*)", line)
            if m:
                key = m.group(1).lower()
                value = m.group(2).strip()
                directives[key] = directives[key] + ", " + value if key in directives else value
            continue
        if not line.strip() or line.startswith("#") or not line_allowed(line):
            continue
        # the conditions go; [Family] and [Game] stay in the path for resolve to substitute
        found = resolve(re.sub(r"\[(?!Family\]|Game\])[^\]]*\]", "", line).strip(), folder, files)
        if found:
            add(found)
    return order, directives


def game_addon(directives):
    """Whether the addon loads in mainline's game (no AllowLoad, or Game / Both where its conditions allow)."""
    value = directives.get("allowload", "")
    if not value:
        return True
    plain = re.sub(r"\[[^\]]*\]", "", value).strip().lower()
    return plain in ("game", "both", "")


# --- the API documentation -------------------------------------------------------------------------------------------

def documentation(files):
    """Retail's documented API: system name -> {namespace, type, functions[], events[]} from its generated docs."""
    systems = {}
    for name, fdid in files.items():
        if not name.startswith(f"interface/addons/{DOCS}/") or not name.endswith(".lua"):
            continue
        body = text(fdid)
        if not body:
            continue
        system = re.search(r'\bName\s*=\s*"([^"]+)"', body)
        namespace = re.search(r'\bNamespace\s*=\s*"([^"]+)"', body)
        kind = re.search(r'\bType\s*=\s*"(System|ScriptObject)"', body)
        functions = []
        functions_block = re.search(r"\bFunctions\s*=\s*\{(.*?)\n\t\},\n\n\tEvents", body, flags=re.S)
        for m in re.finditer(r'\n\t\t\{\n\t\t\tName = "([^"]+)",\n\t\t\tType = "Function"',
                             functions_block.group(1) if functions_block else body):
            functions.append(m.group(1))
        events = re.findall(r'LiteralName\s*=\s*"([^"]+)"', body)
        systems[system.group(1) if system else os.path.basename(name)] = {
            "file": name.split("/")[-1],
            "namespace": namespace.group(1) if namespace else None,
            "type": kind.group(1) if kind else "System",
            "functions": sorted(set(functions)),
            "events": sorted(set(events)),
        }
    return systems


# --- reading the code ------------------------------------------------------------------------------------------------

def strip_lua(src):
    """The code with its comments gone and every string literal emptied (""), and the strings' contents -- one pass
    left to right, as Lua's lexer reads: a "--" inside a string is no comment, a quote inside a comment no string."""
    token = re.compile(r"--\[(=*)\[.*?\]\1\]|--[^\n]*|\[(=*)\[(.*?)\]\2\]|"
                       r'"((?:\\.|[^"\\\n])*)"|' r"'((?:\\.|[^'\\\n])*)'", re.S)
    strings = []

    def replace(m):
        if m.group(0).startswith("--"):
            return "\n" * m.group(0).count("\n")
        strings.append(next(g for g in (m.group(3), m.group(4), m.group(5)) if g is not None))
        return '""' + "\n" * m.group(0).count("\n")

    return token.sub(replace, src), strings


def read_addon(paths, files):
    """What an addon's files define and use."""
    out = {
        "defines": set(), "calls": set(), "c_calls": set(), "events": set(), "cvars": set(), "settings": set(),
        "frames": set(), "templates": set(), "inherits": set(), "mixins": set(), "methods": set(),
    }
    for path in paths:
        body = text(files[path])
        if body is None:
            continue
        if path.endswith(".lua"):
            code, strings = strip_lua(body)
            for m in re.finditer(r"^\s*function\s+([A-Za-z_]\w*)\s*\(", code, flags=re.M):
                out["defines"].add(m.group(1))
            for m in re.finditer(r"^([A-Za-z_]\w*)\s*=", code, flags=re.M):
                out["defines"].add(m.group(1))
            for m in re.finditer(r":([A-Z]\w*)\s*\(", code):
                out["methods"].add(m.group(1))
            for m in re.finditer(r"(?<![\w.:])(C_\w+)\.(\w+)\s*\(", code):
                out["c_calls"].add(m.group(1) + "." + m.group(2))
            # a file's own locals, local functions and parameters are not the client's
            local = set(re.findall(r"\blocal\s+function\s+(\w+)", code))
            for m in re.finditer(r"\blocal\s+([\w \t,]+?)[ \t]*(?:=|;|$)", code, flags=re.M):
                local.update(n.strip() for n in m.group(1).split(","))
            for m in re.finditer(r"\bfunction\s*[\w.:]*\s*\(([^)]*)\)", code):
                local.update(n.strip() for n in m.group(1).split(","))
            for m in re.finditer(r"\bfor\s+([\w\s,]+?)\s+(?:in|=)", code):
                local.update(n.strip() for n in m.group(1).split(","))
            for m in re.finditer(r"(?<![\w.:])([A-Z]\w*)\s*\(", code):
                if m.group(1) not in local:
                    out["calls"].add(m.group(1))
            # events: RegisterEvent / RegisterUnitEvent / event tables -- every ALL_CAPS string a frame registers
            for m in re.finditer(r'Register(?:Unit)?Event\s*\(\s*"([A-Z0-9_]+)"', body):
                out["events"].add(m.group(1))
            for m in re.finditer(r'(?:GetCVar(?:Bool|Default|Info|BitfieldDefault)?|SetCVar|C_CVar\.\w+|'
                                 r'RegisterCVarSetting|RegisterCVar)\s*\(\s*(?:[\w.]+\s*,\s*)?"([A-Za-z0-9_]+)"', body):
                out["cvars"].add(m.group(1))
            for m in re.finditer(r'Settings\.Register(?:AddOn|Proxy|CVar)?Setting\s*\([^,]*,\s*"([A-Za-z0-9_]+)"', body):
                out["settings"].add(m.group(1))
            for m in re.finditer(r'Settings\.Register(?:Vertical|Canvas)?LayoutCategory\s*\(\s*([^)]*)\)', body):
                out["settings"].add("category:" + m.group(1).strip()[:60])
            for s in strings:
                if re.fullmatch(r"[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+", s):
                    out["events"].add(s)  # filtered against the documented events later
        else:
            xml = re.sub(r"<!--.*?-->", "", body, flags=re.S)
            for m in re.finditer(r"<(\w+)\b([^>]*)>", xml):
                attrs = m.group(2)
                name = re.search(r'\bname\s*=\s*"([^"$]+)"', attrs)
                virtual = re.search(r'\bvirtual\s*=\s*"true"', attrs)
                if name:
                    (out["templates"] if virtual else out["frames"]).add(name.group(1))
                inherits = re.search(r'\binherits\s*=\s*"([^"]+)"', attrs)
                if inherits:
                    out["inherits"].update(i.strip() for i in inherits.group(1).split(","))
                mixin = re.search(r'\bmixin\s*=\s*"([^"]+)"', attrs)
                if mixin:
                    out["mixins"].update(i.strip() for i in mixin.group(1).split(","))
            for m in re.finditer(r'\bmethod\s*=\s*"[^"]*"|<(On\w+)\b[^>]*\bfunction\s*=\s*"(\w+)"', xml):
                if m.group(2):
                    out["calls"].add(m.group(2))
    return out


# --- the client's surface --------------------------------------------------------------------------------------------

SNAPSHOT_LUA = r"""
local e = RETAILENV or _G
local out = {}
local function add(kind, name) out[#out + 1] = kind .. " " .. name end
local seen = {}
for _, scope in ipairs({ _G, e }) do
  for k, v in pairs(scope) do
    if type(k) == "string" and not seen[k] then
      local t = type(v)
      if t == "function" then seen[k] = 1 add("F", k)
      elseif t == "table" and k:match("^C_") then
        seen[k] = 1
        for m, f in pairs(v) do if type(f) == "function" then add("C", k .. "." .. m) end end
      elseif t == "table" and v.GetObjectType then seen[k] = 1 add("O", k)
      elseif t == "table" then seen[k] = 1 add("T", k) end
    end
  end
end
local mt = getmetatable(e)
local base = mt and mt.__index
if type(base) == "table" then
  for k, v in pairs(base) do
    if type(k) == "string" and not seen[k] and type(v) == "function" then seen[k] = 1 add("F", k) end
  end
end
local function methods(kind, object)
  local meta = object and getmetatable(object)
  local index = meta and meta.__index
  if type(index) == "table" then for m in pairs(index) do add("M", kind .. ":" .. m) end end
end
do
  local f = CreateFrame("Frame")
  for _, made in ipairs({ { "MaskTexture", "CreateMaskTexture" }, { "Line", "CreateLine" } }) do
    local ok, r = pcall(f[made[2]] or error, f)
    if ok then methods(made[1], r) end
  end
  local okF, font = pcall(CreateFont, "AtherionSnapshotFont")
  if okF then methods("Font", font) end
  local okG, group = pcall(f.CreateAnimationGroup, f)
  if okG and group then
    for _, kind in ipairs({ "Animation", "Alpha", "Rotation", "Scale", "Translation", "Path", "FlipBook",
                            "TextureCoordTranslation", "VertexColor", "LineScale", "LineTranslation" }) do
      local ok, a = pcall(group.CreateAnimation, group, kind)
      if ok and a then
        methods(kind, a)
        if kind == "Path" then
          local okP, point = pcall(a.CreateControlPoint, a)
          if okP then methods("ControlPoint", point) end
        end
      end
    end
  end
  local okS, scene = pcall(CreateFrame, "ModelScene")
  if okS and scene and scene.CreateActor then
    local okA, actor = pcall(scene.CreateActor, scene)
    if okA then methods("ModelSceneActor", actor) end
  end
  if Minimap then methods("Minimap", Minimap) end
end
for _, kind in ipairs({ "Frame", "Button", "CheckButton", "EditBox", "ScrollFrame", "Slider", "StatusBar",
                         "Cooldown", "Model", "PlayerModel", "DressUpModel", "CinematicModel", "TabardModel",
                         "ModelScene", "SimpleHTML", "MessageFrame", "ScrollingMessageFrame", "GameTooltip",
                         "ColorSelect", "MovieFrame", "UnitPositionFrame", "QuestPOIFrame", "ScenarioPOIFrame",
                         "ArchaeologyDigSiteFrame", "FogOfWarFrame", "OffScreenFrame", "Browser", "ModelFFX",
                         "Checkout" }) do
  local ok, f = pcall(CreateFrame, kind)
  if ok and f then
    local meta = getmetatable(f)
    local index = meta and meta.__index
    if type(index) == "table" then for m in pairs(index) do add("M", kind .. ":" .. m) end end
    if kind == "Frame" then
      local t = f:CreateTexture() local tm = getmetatable(t).__index
      if type(tm) == "table" then for m in pairs(tm) do add("M", "Texture:" .. m) end end
      local s = f:CreateFontString() local sm = getmetatable(s).__index
      if type(sm) == "table" then for m in pairs(sm) do add("M", "FontString:" .. m) end end
      local okA, a = pcall(f.CreateAnimationGroup, f)
      if okA and a then local am = getmetatable(a).__index
        if type(am) == "table" then for m in pairs(am) do add("M", "AnimationGroup:" .. m) end end end
    end
  end
end
return table.concat(out, "\n")
"""


# The names retail's EnvironmentCleanup removes from the global environment, read in the secure one (the harness's
# ATHERION_SECURE_SCOPE: its own, the global environment's and the natives as registered, through its __index).
SNAPSHOT_SECURE_LUA = r"""
local secure = ATHERION_SECURE_SCOPE
if type(secure) == "table" then
  for _, k in ipairs(ATHERION_SECURE_NAMES) do
    if not seen[k] then
      local v = secure[k]
      local t = type(v)
      if t == "function" then seen[k] = 1 add("F", k)
      elseif t == "table" and k:match("^C_") then
        seen[k] = 1
        for m, f in pairs(v) do if type(f) == "function" then add("C", k .. "." .. m) end end
      elseif t == "table" then seen[k] = 1 add("T", k) end
    end
  end
end
"""


# What the client knows of the events and console variables the game addons use (the last build's inventory names
# them): an event a frame can register (the client keeps no listener for one it does not know: IsEventRegistered is
# false), a console variable GetCVar answers.
SNAPSHOT_KNOWN_LUA = r"""
local probe = CreateFrame("Frame")
for _, name in ipairs(ATHERION_EVENTS) do
  probe:RegisterEvent(name)
  if probe:IsEventRegistered(name) then add("E", name) end
  probe:UnregisterEvent(name)
end
local getcvar = (C_CVar and C_CVar.GetCVar) or GetCVar
for _, name in ipairs(ATHERION_CVARS) do
  local ok, value = pcall(getcvar, name)
  if ok and value ~= nil then add("V", name:lower()) end
end
"""


def snapshot_lua():
    """SNAPSHOT_LUA, with the events and console variables of the last build's inventory measured too"""
    path = os.path.join(OUT, "inventory.json")
    events, cvars = set(), set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for entry in json.load(f)["addons"].values():
                events.update(entry.get("events", []))
                cvars.update(entry.get("cvars", []))
    # what retail's EnvironmentCleanup takes from the global environment lives on in the secure one (C_StoreSecure,
    # C_SecureTransfer, C_WowTokenSecure, ...): read there
    files = retail_glue.in_build(retail_glue.listfile())
    cleanup = "interface/addons/blizzard_environmentcleanup/environmentcleanup.lua"
    secure = []
    if cleanup in files:
        retail_cdn.fetch([files[cleanup]])
        secure = re.findall(r"^(\w+)\s*=\s*nil", text(files[cleanup]) or "", re.M)
    names = "ATHERION_EVENTS = {%s}\nATHERION_CVARS = {%s}\nATHERION_SECURE_NAMES = {%s}\n" % (
        ",".join('"%s"' % e for e in sorted(events)), ",".join('"%s"' % c for c in sorted(cvars)),
        ",".join('"%s"' % n for n in secure))
    tail = 'return table.concat(out, "\\n")'
    assert tail in SNAPSHOT_LUA
    return names + SNAPSHOT_LUA.replace(tail, SNAPSHOT_KNOWN_LUA + SNAPSHOT_SECURE_LUA + tail)


def read_snapshot(path):
    have = {"F": set(), "C": set(), "O": set(), "T": set(), "M": set(), "E": set(), "V": set()}
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            kind, _, name = line.rstrip("\n").partition(" ")
            if kind in have and name:
                have[kind].add(name)
    return have


# --- the report ------------------------------------------------------------------------------------------------------

RETAIL_CVARS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "..", "retail",
                            "ketho", "bir", "CVars.lua")


def retail_cvar_names():
    """the console variables retail's client registers (the pinned dump of them), lower case; empty without it"""
    path = os.path.normpath(RETAIL_CVARS)
    if not os.path.exists(path):
        return set()
    text = open(path, encoding="utf-8", errors="replace").read()
    return {m.group(1).lower() for m in re.finditer(r'\["([A-Za-z0-9_]+)"\]\s*=\s*\{', text)}


def build(snapshot_path=None):
    files = retail_glue.in_build(retail_glue.listfile())
    tocs = [n for n in files if n.endswith(".toc") and n.count("/") == 3]
    retail_cdn.fetch(files[n] for n in tocs)
    addons = sorted({n.split("/")[2] for n in tocs})

    loads = {}
    for addon in addons:
        paths, directives = load_list(addon, files)
        if paths or directives:
            loads[addon] = (paths, directives)
    game = {a: v for a, v in loads.items() if game_addon(v[1]) and a != DOCS}

    retail_cdn.fetch(files[p] for paths, _ in game.values() for p in paths)
    retail_cdn.fetch(f for n, f in files.items() if n.startswith(f"interface/addons/{DOCS}/"))
    systems = documentation(files)
    documented_c = {f"{s['namespace']}.{f}" for s in systems.values() if s["namespace"] for f in s["functions"]}
    documented_globals = {f for s in systems.values() if not s["namespace"] and s["type"] == "System"
                          for f in s["functions"]}
    documented_events = {e for s in systems.values() for e in s["events"]}

    read = {a: read_addon(paths, files) for a, (paths, _) in game.items()}
    # a global the glue's addons define is retail Lua's too (an addon both load calls it only at the glue)
    glue = {a: v for a, v in loads.items() if a not in game and a != DOCS}
    retail_cdn.fetch(files[p] for paths, _ in glue.values() for p in paths if p.endswith(".lua"))
    glue_read = [read_addon([p for p in paths if p.endswith(".lua")], files) for paths, _ in glue.values()]
    defined = set().union(*(r["defines"] for r in read.values()), *(r["frames"] for r in read.values()),
                          *(r["defines"] for r in glue_read))
    retail_cvars = retail_cvar_names()
    have = read_snapshot(snapshot_path)

    report = {}
    for addon, (paths, directives) in sorted(game.items()):
        r = read[addon]
        natives = sorted(c for c in r["calls"] if c not in defined)
        events = sorted(e for e in r["events"] if e in documented_events)
        entry = {
            "files": paths,
            "loadondemand": directives.get("loadondemand", "0") == "1",
            "dependencies": [d for k in ("dependencies", "requireddep", "dep") for d in
                             re.split(r",(?![^\[]*\])", directives.get(k, "")) if d.strip()],
            "savedvariables": directives.get("savedvariables", ""),
            "savedvariablespercharacter": directives.get("savedvariablespercharacter", ""),
            "c_calls": sorted(r["c_calls"]),
            "natives": natives,
            "events": events,
            "cvars": sorted(r["cvars"]),
            "settings": sorted(r["settings"]),
            "frames": sorted(r["frames"]),
            "templates": len(r["templates"]),
        }
        if have is not None:
            entry["missing_c"] = [c for c in entry["c_calls"] if c not in have["C"] and c not in NOT_GAME]
            entry["missing_natives"] = [n for n in natives if n not in have["F"] and n not in have["O"] and n not in NOT_GAME
                                        and n not in have["T"]]
            if have["E"]:
                entry["missing_events"] = [e for e in events if e not in have["E"]]
            if have["V"]:
                # a variable retail's client registers and ours not (one retail's has not either is read guarded,
                # or is a prefix the reading caught: not missing)
                entry["missing_cvars"] = [c for c in entry["cvars"] if c.lower() not in have["V"]
                                          and (not retail_cvars or c.lower() in retail_cvars)]
        report[addon] = entry

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "inventory.json"), "w", encoding="utf-8") as f:
        json.dump({"addons": report, "systems": systems}, f, indent=1, sort_keys=True)
    methods_used = set().union(*(r.get("methods", set()) for r in read.values()))
    write_markdown(report, systems, documented_c, documented_globals, documented_events, have, methods_used)
    print(f"{len(game)} game addons, {sum(len(v[0]) for v in game.values())} files, {len(systems)} API systems")


# retail's documented ScriptObject systems -> the widget type of ours that must have their methods
WIDGET_DOCS = {
    "SimpleObjectAPI": "Frame", "SimpleFrameScriptObjectAPI": "Frame", "SimpleScriptRegionAPI": "Frame",
    "SimpleScriptRegionResizingAPI": "Frame", "SimpleAnimatableObjectAPI": "Frame", "SimpleFrameAPI": "Frame",
    "SimpleRegionAPI": "Texture", "SimpleTextureBaseAPI": "Texture", "SimpleTextureAPI": "Texture",
    "SimpleMaskTextureAPI": "MaskTexture", "SimpleLineAPI": "Line", "SimpleFontStringAPI": "FontString",
    "SimpleFontAPI": "Font", "SimpleButtonAPI": "Button", "SimpleCheckboxAPI": "CheckButton",
    "SimpleEditBoxAPI": "EditBox", "SimpleSliderAPI": "Slider", "SimpleStatusBarAPI": "StatusBar",
    "SimpleScrollFrameAPI": "ScrollFrame", "SimpleMessageFrameAPI": "MessageFrame", "SimpleHTMLAPI": "SimpleHTML",
    "SimpleColorSelectAPI": "ColorSelect", "SimpleModelAPI": "Model", "FrameAPICharacterModelBase": "PlayerModel",
    "FrameAPICinematicModel": "CinematicModel", "FrameAPIDressUpModel": "DressUpModel",
    "FrameAPITabardModelBase": "TabardModel", "FrameAPITabardModel": "TabardModel",
    "FrameAPIModelSceneFrame": "ModelScene", "FrameAPIModelSceneFrameActorBase": "ModelSceneActor",
    "FrameAPIModelSceneFrameActor": "ModelSceneActor", "FrameAPICooldown": "Cooldown", "FrameAPITooltip": "GameTooltip",
    "MinimapFrameAPI": "Minimap", "SimpleMovieAPI": "MovieFrame", "SimpleAnimGroupAPI": "AnimationGroup",
    "SimpleAnimAPI": "Animation", "SimpleAnimAlphaAPI": "Alpha", "SimpleAnimRotationAPI": "Rotation",
    "SimpleAnimScaleAPI": "Scale", "SimpleAnimTranslationAPI": "Translation", "SimpleAnimPathAPI": "Path",
    "SimpleControlPointAPI": "ControlPoint", "SimpleAnimFlipBookAPI": "FlipBook",
    "SimpleAnimTextureCoordTranslationAPI": "TextureCoordTranslation", "SimpleAnimVertexColorAPI": "VertexColor",
    "SimpleAnimScaleLineAPI": "LineScale", "SimpleAnimTranslationLineAPI": "LineTranslation",
    "FrameAPIUnitPositionFrame": "UnitPositionFrame", "FrameAPIQuestPOI": "QuestPOIFrame",
    "FrameAPIScenarioPOI": "ScenarioPOIFrame", "FrameAPIArchaeologyDigsite": "ArchaeologyDigSiteFrame",
    "FrameAPIFogOfWarFrame": "FogOfWarFrame", "FrameAPIBlob": "QuestPOIFrame",
    "SimpleOffScreenFrameAPI": "OffScreenFrame", "SimpleBrowserAPI": "Browser", "SimpleModelFFXAPI": "ModelFFX",
    "FrameAPISimpleCheckout": "Checkout",
}


def widget_gaps(systems, have, methods_used):
    """Per widget type: the documented methods its objects lack -- (type, used, unused) lists, used meaning a game
    addon calls a method of that name."""
    gaps = {}
    for system, kind in WIDGET_DOCS.items():
        s = systems.get(system)
        if not s:
            continue
        present = {m.split(":", 1)[1] for m in have["M"] if m.split(":", 1)[0] == kind}
        if not present:
            gaps.setdefault(kind, (set(), set(), True))
            continue
        used, unused, _ = gaps.setdefault(kind, (set(), set(), False))
        for f in s["functions"]:
            if f not in present:
                (used if f in methods_used else unused).add(f)
    return gaps


def write_markdown(report, systems, documented_c, documented_globals, documented_events, have, methods_used=()):
    lines = ["# Retail's game interface against ours", "",
             "Generated by `pipeline/tools/retail_ui_inventory.py build` from the pinned retail build's own files "
             "(its mainline tables of contents and generated API documentation)" +
             (" and a snapshot of the running client." if have else "; no client snapshot given."), ""]
    all_c = set().union(*(set(e["c_calls"]) for e in report.values()))
    all_natives = set().union(*(set(e["natives"]) for e in report.values()))
    all_events = set().union(*(set(e["events"]) for e in report.values()))
    all_cvars = set().union(*(set(e["cvars"]) for e in report.values()))
    lines += ["## Totals", "",
              f"- game addons: {len(report)} ({sum(1 for e in report.values() if e['loadondemand'])} load on demand)",
              f"- files: {sum(len(e['files']) for e in report.values())}",
              f"- documented API: {len(systems)} systems, {len(documented_c)} C_ functions, "
              f"{len(documented_globals)} global functions, {len(documented_events)} events",
              f"- used by the game addons: {len(all_c)} C_ functions, {len(all_natives)} other natives, "
              f"{len(all_events)} events, {len(all_cvars)} console variables"]
    if have:
        excluded = sorted(n for n in all_c | all_natives if n in NOT_GAME)
        all_c = {c for c in all_c if c not in NOT_GAME}
        all_natives = {n for n in all_natives if n not in NOT_GAME}
        missing_c = sorted(c for c in all_c if c not in have["C"])
        missing_n = sorted(n for n in all_natives if n not in have["F"] and n not in have["O"] and n not in have["T"])
        lines += [f"- not natives of retail's game state ({len(excluded)}, `pipeline/retail/not_game_natives.tsv`: the "
                  f"glue's, the shop's secure environment's, names retail's own Lua calls and nothing defines): left out",
                  f"- our client has: {len(all_c) - len(missing_c)} / {len(all_c)} of those C_ functions, "
                  f"{len(all_natives) - len(missing_n)} / {len(all_natives)} of those natives"]
        if have["E"]:
            missing_e = sorted(e for e in all_events if e not in have["E"])
            lines += [f"- events: {len(all_events) - len(missing_e)} / {len(all_events)} known to our client"]
        if have["V"]:
            retail_v = retail_cvar_names()
            missing_v = sorted(c for c in all_cvars if c.lower() not in have["V"] and (not retail_v or c.lower() in retail_v))
            lines += [f"- console variables: {len(all_cvars) - len(missing_v)} / {len(all_cvars)} in our client"]
        gaps = widget_gaps(systems, have, set(methods_used))
        missing_used = sum(len(g[0]) for g in gaps.values())
        lines += [f"- widget methods: {missing_used} documented methods the game addons call are missing; "
                  f"{sum(len(g[1]) for g in gaps.values())} more uncalled; "
                  f"{sum(1 for g in gaps.values() if g[2])} widget types not creatable"]
        by_ns = collections.Counter(c.split(".")[0] for c in missing_c)
        lines += ["", "## Missing C_ namespaces (functions used and absent)", ""]
        lines += [f"- {ns}: {n}" for ns, n in by_ns.most_common()]
        lines += ["", "## Widget methods (documented, called by the game addons, absent)", ""]
        for kind, (used, unused, absent) in sorted(gaps.items()):
            if absent:
                lines.append(f"- **{kind}**: the type cannot be created")
            elif used or unused:
                lines.append(f"- **{kind}** ({len(used)} called, {len(unused)} uncalled): " + ", ".join(sorted(used)) +
                             (" -- uncalled: " + ", ".join(sorted(unused)) if unused else ""))
    lines += ["", "## Addons", ""]
    for addon, e in report.items():
        flags = []
        if e["loadondemand"]:
            flags.append("on demand")
        if e["savedvariables"] or e["savedvariablespercharacter"]:
            flags.append("saved: " + ", ".join(x for x in (e["savedvariables"], e["savedvariablespercharacter"]) if x))
        lines += [f"### {addon}" + (f" ({'; '.join(flags)})" if flags else ""), "",
                  f"{len(e['files'])} files, {len(e['frames'])} named frames, {e['templates']} templates; "
                  f"{len(e['c_calls'])} C_ calls, {len(e['natives'])} other natives, {len(e['events'])} events, "
                  f"{len(e['cvars'])} cvars, {len(e['settings'])} settings"]
        if e["dependencies"]:
            lines.append("- depends on: " + ", ".join(d.strip() for d in e["dependencies"]))
        if e["settings"]:
            lines.append("- settings: " + ", ".join(e["settings"]))
        if e["cvars"]:
            lines.append("- cvars: " + ", ".join(e["cvars"]))
        for key, label in (("missing_c", "missing C_"), ("missing_natives", "missing natives"),
                           ("missing_events", "missing events"), ("missing_cvars", "missing cvars")):
            if e.get(key):
                lines.append(f"- **{label} ({len(e[key])})**: " + ", ".join(e[key]))
        lines.append("")
    with open(os.path.join(OUT, "REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def api(names):
    """Prints retail's documentation of the given systems or namespaces (C_Container, UnitAuras, ...), or of every
    function, event or table whose name matches: arguments and returns with their types, nilable and defaults."""
    files = retail_glue.in_build(retail_glue.listfile())
    docs = {n: f for n, f in files.items() if n.startswith(f"interface/addons/{DOCS}/") and n.endswith(".lua")}
    retail_cdn.fetch(docs.values())
    wanted = [n.lower() for n in names]
    for name, fdid in sorted(docs.items()):
        body = text(fdid) or ""
        system = re.search(r'\bName\s*=\s*"([^"]+)"', body)
        namespace = re.search(r'\bNamespace\s*=\s*"([^"]+)"', body)
        keys = {(system.group(1) if system else "").lower(), (namespace.group(1) if namespace else "").lower()}
        whole = bool(keys & set(wanted))
        for kind in ("Functions", "Events", "Tables"):
            block = re.search(r"\n\t" + kind + r"\s*=\s*\{(.*?)\n\t\},", body, flags=re.S)
            if not block:
                continue
            for entry in re.split(r"\n\t\t\{\n", block.group(1))[1:]:
                n = re.search(r'Name\s*=\s*"([^"]+)"', entry)
                if not n or not (whole or n.group(1).lower() in wanted):
                    continue
                prefix = (namespace.group(1) + "." if namespace and kind == "Functions" else "")
                print(f"{kind[:-1].lower()} {prefix}{n.group(1)}  [{name.split('/')[-1]}]")
                for section in ("Arguments", "Returns", "Payload", "Fields", "Values"):
                    part = re.search(r"\n\t\t\t" + section + r"\s*=\s*\{(.*?)\n\t\t\t\},", entry, flags=re.S)
                    if not part:
                        continue
                    for item in re.findall(r"\{([^{}]*)\}", part.group(1)):
                        fields = dict(re.findall(r'(\w+)\s*=\s*("[^"]*"|[^,]+)', item))
                        desc = " ".join(f"{k}={v.strip()}" for k, v in fields.items() if k != "Name")
                        print(f"    {section[:3].lower()} {fields.get('Name', '?').strip()} {desc}")


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "api":
        api(sys.argv[2:])
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "build":
        build(sys.argv[2] if len(sys.argv) > 2 else None)
    elif len(sys.argv) >= 3 and sys.argv[1] == "snapshot":
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            f.write(snapshot_lua())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

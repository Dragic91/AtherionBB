"""Every CVar of Settings and of the shipped Lua: registered, a reader found in C++ or Lua by a scan, its default against retail's, and each panel option's row of the live pass."""
import collections
import os
import re

import common
import uidata
import retail_settings_audit as audit

audit.RETAIL = common.UI_SOURCE  # its own default is the main tree's neighbour, not a lane's

CVAR_CALLS = {"GetCVar", "SetCVar", "GetCVarBool", "GetCVarDefault", "RegisterCVar", "C_CVar.GetCVar", "C_CVar.SetCVar", "C_CVar.GetCVarBool", "C_CVar.GetCVarDefault", "C_CVar.GetCVarInfo", "C_CVar.GetCVarBitfield", "C_CVar.SetCVarBitfield", "C_CVar.ResetTestCVars",
              "CVarCallbackRegistry.GetCVarValueBool", "CVarCallbackRegistry.GetCVarValue"}
REGISTER = re.compile(r'CVar::Register\(\s*"(\w+)"\s*,\s*(?:"(?:[^"\\]|\\.)*"|nullptr|NULL)\s*,\s*[^,]+,\s*(?:"((?:[^"\\]|\\.)*)"|([\w:]+))')


def same_value(a, b):
    if a == b:
        return True
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return str(a).lower() == str(b).lower()


def run(result, shared):
    chain = shared.chain
    rows = uidata.records(shared)

    data = chain.read("Interface\\Atherion\\CVars.txt")
    if data is None:
        result.fault("Interface\\Atherion\\CVars.txt is in no archive: RegisterRetailCVars registers nothing")
        return
    from_file = {}
    for line in data.decode("utf-8", "replace").replace("\r", "").split("\n"):
        parts = line.split("\t")
        if len(parts) >= 2:
            from_file[parts[0].lower()] = parts[1]
    in_cpp = {}
    for path in uidata.cpp_sources():
        text = common.read_text(path)
        if "CVar::Register" in text:
            for name, value, ident in REGISTER.findall(text):
                in_cpp.setdefault(name.lower(), value if not ident else None)
    # kStored and other tables walked into CVar::Register
    gq = common.read_text(os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Core", "InterfaceApi.cpp"))
    for name, value in re.findall(r'\{\s*"(\w+)"\s*,\s*0x\w+\s*,\s*"([^"]*)"\s*\}', gq):
        in_cpp.setdefault(name.lower(), value)
    registered = set(from_file) | set(in_cpp)
    natives = uidata.natives(shared)
    lower_literals = {n.lower() for n in natives.literals}

    retail = {}
    text = common.read_text(os.path.join(common.WORKSPACE, "retail", "ketho", "bir", "CVars.lua"))
    for name, default, category, account, character, secure in re.findall(r'\["(\w+)"\] = \{"([^"]*)", (\d+), (true|false), (true|false), (true|false)', text):
        retail[name.lower()] = default
    result.note("registered: %d by Interface\\Atherion\\CVars.txt, %d by CVar::Register in C++; retail lists %d" % (len(from_file), len(in_cpp), len(retail)))

    # every literal the shipped Lua passes to a CVar call
    used = collections.defaultdict(list)
    for x in rows:
        if x[0] == "C" and x[3] in ("g", "f") and x[4] in CVAR_CALLS and len(x) > 7 and x[7]:
            used[x[7]].append("%s:%s" % (x[1], x[2]))
    unknown = {n: w for n, w in used.items() if n.lower() not in registered and n.lower() not in lower_literals}
    result.note("%d CVars named by a literal in the shipped Lua; %d registered by nothing" % (len(used), len(unknown)))
    dead = 0
    for name, where in sorted(unknown.items()):
        if name.lower() not in retail:
            dead += 1
            continue
        result.fault("Lua reads %s, retail has it, nothing registers it: %s" % (name, " ".join(where[:2])))
    if dead:
        result.note("  of those, %d retail's own list has not got either: its dead references" % dead)

    # Settings: the audit's universe, its status of each
    found = audit.settings()
    cpp = audit.cpp_texts()
    lua_texts = {p: open(p, encoding="utf-8", errors="replace").read()
                 for p in audit.lua_files([d for d in os.listdir(audit.RETAIL) if d not in audit.DEFINITIONS and "Documentation" not in d])
                 if "NewDefinitions" not in p}
    live = audit.live_panel()
    settings = {}
    for path, kind, variable, body in found:
        settings.setdefault(variable.lower(), (kind, variable, path))
    livecvar = {}
    livepath = os.path.join(audit.OUT, "retail_ui", "settings_live.txt")
    if os.path.exists(livepath):
        with open(livepath, encoding="utf-8", errors="replace") as f:
            for line in f:
                p = line.rstrip("\n").split("\t")
                if p[0] not in ("ROW", "NOROW") and len(p) >= 9:
                    livecvar[p[2].lower()] = (p[6] == "true", p[2])
    for name, (is_cvar, variable) in livecvar.items():
        if name not in settings:
            settings[name] = ("RegisterCVarSetting" if is_cvar else "RegisterProxySetting", variable, "(panel)")

    def shown(name):
        places = live.get(name)
        return bool(places) and any(p[2] == "true" for p in places)

    counts = collections.Counter()
    for name, (kind, variable, path) in sorted(settings.items()):
        if kind == "RegisterProxySetting" or (name in livecvar and not livecvar[name][0]):
            counts["proxy"] += 1
            continue
        status_shown = shown(name)
        is_registered = name in registered or name in lower_literals
        if not is_registered:
            counts["unregistered"] += 1
            if status_shown:
                result.fault("Settings shows %s (%s), nothing registers it" % (variable, os.path.basename(path)))
            continue
        readers = audit.cpp_readers(variable, cpp)
        lua = audit.retail_lua_readers(variable, lua_texts) if not readers else []
        counts["engine" if readers else "lua" if lua else "inert"] += 1
        if not readers and not lua and status_shown:
            result.fault("Settings shows %s (%s), no C++ or Lua reads it" % (variable, os.path.basename(path)))
        # the default
        if name in retail:
            ours = in_cpp.get(name) if in_cpp.get(name) is not None else from_file.get(name)  # C++ registers first; the file only what is not yet registered
            if ours is not None and not same_value(ours, retail[name]):
                counts["default differs"] += 1
                if status_shown:
                    result.fault("default of %s, shown in Settings: ours %r, retail's %r" % (variable, ours, retail[name]))
    result.note("Settings variables: %s" % ", ".join("%s %d" % kv for kv in sorted(counts.items())))

    # The option's chain as driven: docs/verification/SETTINGS_LIVE.md, a row per option
    page = common.read_text(os.path.join(common.REPO, "docs", "verification", "SETTINGS_LIVE.md"))
    table_rows = [r for r in page.split("\n") if r.startswith("| ") and not r.startswith("| Category") and not r.startswith("|---")]
    survives = collections.Counter()
    for r in table_rows:
        cells = [c.strip() for c in r.strip("|").split(" | ")]
        if len(cells) >= 7:
            survives[cells[6].split(" ")[0].strip(",").lower()] += 1
            # a row whose value was not kept is a chain that broke
            if cells[6].lower().startswith(("no", "lost", "reset")):
                result.fault("SETTINGS_LIVE: %s / %s does not survive: %s" % (cells[0], cells[1], cells[6][:80]))
    result.note("SETTINGS_LIVE.md: %d rows; survive /reload, relog, restart: %s" % (len(table_rows), ", ".join("%s %d" % kv for kv in survives.most_common(6))))
    result.cannot("A reader found by a scan may not act on the value the way the option says; SETTINGS_LIVE.md's rows were driven on an earlier build. Device and sound options were not driven: KNOWN_ISSUES.")

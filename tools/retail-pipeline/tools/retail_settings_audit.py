"""Every option of retail's Settings panel and who acts on it in this client: the one count of inert settings.
  python -I client/Tools/Parity/dev.py file settings/census.lua 20 > pipeline/out/retail_ui/settings_live.txt
  python tools/retail_settings_audit.py      -> out/retail_ui/settings_audit.md
The unit is a distinct variable. Its universe is the running panel (settings_live.txt, the census of every initializer
with whether the player sees it) joined to what the source registers (which the running client does not reach: Mac.lua,
the implementation readme). Case does not matter: CVars are case insensitive. Each variable, by its name:
  * a CVar: the client's C++ that reads it -- a CVar::Lookup, a registered variable other code uses, a change callback,
    any other quoted use; a bare CVar::Register whose result nobody uses is not a reader -- then retail's Lua that
    reads it outside the settings definitions (Blizzard_Commentator and the kiosks, which only set them, do not
    count); none of either: inert;
  * a proxy: the global natives its getter and setter call (the setting's own function bodies), each present in the
    client's native inventory (out/retail_ui/inventory.json) or not.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUT, ROOT  # noqa: E402

RETAIL = os.path.join(ROOT, "..", "..", "retail", "wow-ui-source", "Interface", "AddOns")
CLIENT = os.path.join(ROOT, "..", "client")
DEFINITIONS = ("Blizzard_SettingsDefinitions_Frame", "Blizzard_SettingsDefinitions_Shared", "Blizzard_Settings_Shared")
REGISTER = re.compile(r"Settings\.(RegisterCVarSetting|SetupCVarCheckbox|SetupCVarSlider|SetupCVarDropdown|"
                      r"RegisterProxySetting|RegisterAddOnSetting)\s*\(\s*([^,]+),\s*\"([^\"]+)\"")
CALL = re.compile(r"\b((?:C_\w+\.)?[A-Z]\w+)\s*\(")
REGISTER_LINE = re.compile(r"(?:(\w+)\s*=\s*)?CVar::Register\(\s*\"[^\"]+\"\s*,[^\n]*")
STATES = ("shown", "hidden", "not in the client's panel")


def lua_files(dirs):
    for d in dirs:
        for base, _, files in os.walk(os.path.join(RETAIL, d)):
            for f in files:
                if f.endswith(".lua"):
                    yield os.path.join(base, f)


def settings():
    """[(file, kind, variable, body)] -- body: the text from the registration to the next one (its getter / setter)"""
    out = []
    for path in lua_files(DEFINITIONS):
        text = open(path, encoding="utf-8", errors="replace").read()
        found = list(REGISTER.finditer(text))
        for i, m in enumerate(found):
            # a proxy's getter and setter are the functions defined just before its registration
            start = found[i - 1].end() if i else 0
            out.append((os.path.relpath(path, RETAIL), m.group(1), m.group(3), text[start:m.end()]))
    return out


def cpp_texts():
    texts = {}
    for base, _, files in os.walk(CLIENT):
        if os.sep + "out" + os.sep in base + os.sep or os.sep + "references" in base:
            continue
        for f in files:
            if f.endswith((".cpp", ".h", ".inc")):
                p = os.path.join(base, f)
                texts[p] = open(p, encoding="utf-8", errors="replace").read()
    return texts


def retail_lua_readers(variable, lua_texts):
    # quoted (GetCVar("name")) or a table key / identifier (a CVar-to-option map: CompactUnitFrameProfiles' keys)
    pattern = re.compile(r"(?<![\w.])" + re.escape(variable) + r"(?!\w)", re.I)
    return [os.path.relpath(p, RETAIL) for p, t in lua_texts.items()
            if pattern.search(t) and "Commentator" not in p and "Kiosk" not in p]


def cpp_readers(variable, cpp):
    """The C++ files that act on the variable; a file that only registers it, its result unused, is not one"""
    quoted = re.compile('"' + re.escape(variable) + '"', re.I)
    readers = []
    for path, text in cpp.items():
        if path.endswith("RealmLayout.cpp") or not quoted.search(text):
            continue
        for line in text.split("\n"):
            if not quoted.search(line):
                continue
            if "lua_setfield" in line:  # a field of a Lua table of the same name: AuraData.nameplateShowAll is no reader
                continue
            m = REGISTER_LINE.search(line)
            if not m:
                readers.append(path)
                break
            handle = m.group(1)
            # CVar::Register(name, help, flags, default, callback, ...): the callback is the fifth argument
            parts = [a.strip() for a in re.sub(r'"[^"]*"', '""', line[m.start():]).split(",")]
            callback = len(parts) > 4 and parts[4] not in ("nullptr", "NULL", "0")
            used = False
            if handle:
                word = re.compile(r"\b" + handle + r"\b")
                for p, t in cpp.items():
                    if p.endswith(".h"):
                        continue
                    # the file that defines it mentions it twice: its definition and this registration
                    if len(word.findall(t)) > (2 if p == path else 0):
                        used = True
                        break
            if callback or used:
                readers.append(path)
                break
    return readers


def live_panel():
    """{variable (lower case): [(category, label, shown)]}: the census, with the variables no row of a list holds"""
    path = os.path.join(OUT, "retail_ui", "settings_live.txt")
    rows = {}
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding="utf-8", errors="replace"):
        f = line.rstrip("\n").split("\t")
        if f[0] == "NOROW" and len(f) >= 3:
            rows.setdefault(f[2].lower(), []).append((f[1], f[2], "norow"))
        elif f[0] != "ROW" and len(f) >= 9:
            rows.setdefault(f[2].lower(), []).append((f[0], f[1], f[3], f[2]))
    return rows


def main():
    found = settings()
    cpp = cpp_texts()
    lua_texts = {p: open(p, encoding="utf-8", errors="replace").read()
                 for p in lua_files([d for d in os.listdir(RETAIL) if d not in DEFINITIONS and "Documentation" not in d])
                 if "NewDefinitions" not in p}
    # the client's globals and C_ functions as the running client listed them (retail_ui_inventory.py's snapshot)
    snapshot = os.path.join(OUT, "retail_ui", "client_snapshot.txt")
    present = set()
    if os.path.exists(snapshot):
        for line in open(snapshot, encoding="utf-8", errors="replace"):
            if line[:2] in ("F ", "C "):
                present.add(line[2:].strip())
    # retail's documented natives (its API documentation: each system's functions, namespaced or global)
    documented = set()
    inventory = os.path.join(OUT, "retail_ui", "inventory.json")
    if os.path.exists(inventory):
        import json
        for system in json.load(open(inventory, encoding="utf-8"))["systems"].values():
            if system.get("type") == "ScriptObject":   # a widget's methods, not natives
                continue
            for function in system.get("functions", []):
                documented.add((system["namespace"] + "." if system.get("namespace") else "") + function)
    # the natives the client answers with a fixed value -- retail's answer for a character without the system
    # (GlobalsApi.cpp / NativesApi.cpp kAbsent): a proxy over them changes nothing
    fixed = set()
    for name in ("GlobalsApi.cpp", "NativesApi.cpp"):
        text = cpp.get(os.path.join(CLIENT, "WoW", "Source", "Retail", "Core", name), "")
        body = text[text.find("kAbsent[] = {"):]
        body = body[:body.find("};")]
        for namespace, function in re.findall(r'\{\s*"(C_\w+)",\s*"(\w+)"', body):
            fixed.add(namespace + "." + function)
        for function in re.findall(r'\{\s*"([A-Z]\w+)",\s*"[^"]*"\s*\}', body):
            fixed.add(function)

    def cvar_row(row, name):
        row["cpp"] = [os.path.relpath(p, CLIENT) for p in cpp_readers(name, cpp)]
        row["lua"] = retail_lua_readers(name, lua_texts)
        row["status"] = "engine" if row["cpp"] else ("lua" if row["lua"] else "inert")

    # one row a variable; the first registration names it
    byName = {}
    for path, kind, variable, body in found:
        if variable.lower() in byName:
            continue
        row = {"file": path, "variable": variable}
        if kind == "RegisterProxySetting":
            calls = sorted({c for c in CALL.findall(body) if c in documented})
            row.update(status="proxy", natives=calls, fixed=[c for c in calls if c in fixed],
                       missing=[c for c in calls if present and c not in present])
        else:
            cvar_row(row, variable)
        byName[variable.lower()] = row
    # what the running panel holds and the regular expression does not reach: the graphics quality sections, the
    # definitions' own loops. A variable no console variable answers to is a proxy.
    live = live_panel()
    livecvar = {}
    path = os.path.join(OUT, "retail_ui", "settings_live.txt")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8", errors="replace"):
            f = line.rstrip("\n").split("\t")
            if f[0] not in ("ROW", "NOROW") and len(f) >= 9:
                livecvar[f[2].lower()] = f[6] == "true"
    for name, places in live.items():
        if name in byName:
            continue
        variable = places[0][1] if places[0][2] == "norow" else places[0][3]
        row = {"file": "(panel)", "variable": variable}
        if not livecvar.get(name, False):
            row.update(status="proxy", natives=[], fixed=[], missing=[])
        else:
            cvar_row(row, name)
        byName[name] = row
    distinct = list(byName.values())

    def seen(r):
        places = live.get(r["variable"].lower())
        if not places:
            return STATES[2]
        return STATES[0] if any(p[2] == "true" for p in places) else STATES[1]

    counts = {(s, v): sum(1 for r in distinct if r["status"] == s and seen(r) == v)
              for s in ("inert", "proxy", "lua", "engine") for v in STATES}
    lines = ["# Retail's settings: who acts on each", "",
             "The one count (TASKS 10, ISSUES 7, census 6.2 row 23). %d distinct variables: the %d registrations of retail's "
             "settings definitions, a variable registered twice counted once, joined to the running panel's census "
             "(settings_live.txt, client/Tools/Parity/settings/census.lua). **engine** the client's C++ reads the CVar; "
             "**lua** retail's Lua reads it outside the definitions; **inert** nothing reads it; **proxy** a native-backed "
             "setting (natives listed)." % (len(distinct), len(found)), "",
             "| status | shown to the player | hidden in the panel | not in the client's panel | total |",
             "|---|---:|---:|---:|---:|"]
    for s in ("inert", "proxy", "lua", "engine"):
        a, b, c = (counts[(s, v)] for v in STATES)
        lines.append("| %s | %d | %d | %d | %d |" % (s, a, b, c, a + b + c))
    lines += ["", "## Why three numbers stood in the documents", "",
              "- **49 of 199** (ISSUES 7, 2026-10-27): options of the panel as it was then, with six categories taken out; "
              "\"dead\" meant a CVar the engine had not registered and no Lua quoted. A variable counted once per option.",
              "- **38 of 263** (TASKS 10, 2026-10-28, scratch settings_cvars.py): every CVar named by any call in the "
              "settings code, the five files of categories then hidden (Audio Assist, Ping System, Mounts, Mac, Advanced "
              "Options) set aside; proxies not counted.",
              "- **46 of 301** (TASKS 10, 2026-10-28, this tool as it was): every registration, proxies among them, "
              "duplicates counted, those five files counted in, the C++ matched with case, so `autointeract` (the game's "
              "`autoInteract`) read as inert.",
              "", "Different universes, not disagreements. This page replaces all three.", ""]
    for status in ("inert", "proxy", "lua", "engine"):
        group = [r for r in distinct if r["status"] == status]
        lines += ["## %s (%d)" % (status, len(group)), "", "| file | variable | panel | category | detail |",
                  "|---|---|---|---|---|"]
        for r in sorted(group, key=lambda r: (STATES.index(seen(r)), r["file"], r["variable"])):
            if status == "proxy":
                detail = ", ".join(r["natives"]) + ((" -- MISSING: " + ", ".join(r["missing"])) if r["missing"] else "") \
                    + ((" -- FIXED ANSWER: " + ", ".join(r["fixed"])) if r["fixed"] else "")
            elif status == "engine":
                detail = ", ".join(r["cpp"][:3])
            elif status == "lua":
                detail = ", ".join(r["lua"][:3])
            else:
                detail = ""
            places = live.get(r["variable"].lower(), [])
            lines.append("| %s | `%s` | %s | %s | %s |" % (r["file"].split(os.sep)[-1], r["variable"], seen(r),
                                                       ", ".join(sorted({p[0] for p in places})), detail))
        lines.append("")
    out = os.path.join(OUT, "retail_ui", "settings_audit.md")
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(out, "variables", len(distinct), "registrations", len(found))
    print("\n".join(lines[4:10]))


if __name__ == "__main__":
    main()

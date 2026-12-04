"""Every option of docs/verification/SETTINGS_REVIEW.md, control to reader, against retail: the evidence table.

  python -I pipeline/tools/retail_settings_compare.py options          writes <work>/settings_options.json: option, its CVars
  (in IDA: the readers of those CVars in retail's binary, written to <work>/settings_native.json)
  python -I pipeline/tools/retail_settings_compare.py table            prints each option's evidence

An option's control is retail's definition in Blizzard_SettingsDefinitions_* or Blizzard_Settings_Shared. A proxy's CVars are
those named in the text of its getter and setter, the functions defined before its registration. Readers are by name: a
CVar's native readers in retail by its object and its hash, its Lua readers by file, ours by a quoted use and the pointer it
is held in. A row this prints is evidence for reading, not a verdict: docs/ledger/G.md holds what the reading found.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT  # noqa: E402



def retail_root():
    """retail/ beside the main tree or above a lane's tree"""
    here = os.path.abspath(ROOT)
    while os.path.dirname(here) != here:
        path = os.path.join(here, "retail", "wow-ui-source", "Interface", "AddOns")
        if os.path.isdir(path):
            return path
        here = os.path.dirname(here)
    raise SystemExit("no retail/wow-ui-source above " + ROOT)


RETAIL = retail_root()
CLIENT = os.path.join(ROOT, "..", "client", "WoW", "Source")
ENGINE = os.path.join(ROOT, "..", "client", "Engine", "Source")
REVIEW = os.path.join(ROOT, "..", "docs", "verification", "SETTINGS_REVIEW.md")
DEFINITIONS = ("Blizzard_SettingsDefinitions_Frame", "Blizzard_SettingsDefinitions_Shared", "Blizzard_Settings_Shared")
OLD = re.compile(r"[/\\](Cata|Classic|Vanilla|Mists|TBC|Wrath)[/\\]|_(Cata|Classic|Vanilla|Mists|TBC|Wrath)\.")
REGISTER = re.compile(r"Settings\.(RegisterCVarSetting|SetupCVarCheckbox|SetupCVarSlider|SetupCVarDropdown|RegisterProxySetting|RegisterAddOnSetting)\s*\(\s*([^,]+),\s*\"([^\"]+)\"")
CVAR_CALL = re.compile(r"\b(?:GetCVar|GetCVarBool|SetCVar|GetCVarNumberOrDefault|GetCVarDefault|C_CVar\.\w+|CVarCallbackRegistry:\w+|Settings\.\w*CVar\w*)\s*\(\s*(?:self,\s*)?\"(\w+)\"")
WORK = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.environ.get("TEMP", "."), "settings_compare")


def lua_files(root):
    for base, _, files in os.walk(root):
        for name in files:
            path = os.path.join(base, name)
            if name.endswith(".lua") and not OLD.search(path):
                yield path


def review_rows():
    rows = []
    for line in open(REVIEW, encoding="utf-8"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and cells[2].startswith("`"):
            rows.append(dict(category=cells[0], option=cells[1], variable=cells[2].strip("`"), result=cells[5], applies=cells[6]))
    return rows


def definitions():
    found = {}
    for d in DEFINITIONS:
        for path in lua_files(os.path.join(RETAIL, d)):
            text = open(path, encoding="utf-8", errors="replace").read()
            marks = list(REGISTER.finditer(text))
            for i, m in enumerate(marks):
                start = marks[i - 1].end() if i else 0
                found.setdefault(m.group(3).lower(), (os.path.relpath(path, RETAIL), text[start:m.end()], m.group(1)))
    return found


def options():
    defs = definitions()
    out = []
    for row in review_rows():
        d = defs.get(row["variable"].lower())
        cvars = [row["variable"]] if not row["variable"].upper().startswith("PROXY") and row["variable"].isascii() else []
        if d:
            cvars += [c for c in CVAR_CALL.findall(d[1]) if c not in cvars]
        out.append(dict(row, file=d[0] if d else None, kind=d[2] if d else None, cvars=cvars))
    os.makedirs(WORK, exist_ok=True)
    json.dump(out, open(os.path.join(WORK, "settings_options.json"), "w"), indent=0)
    names = sorted({c for o in out for c in o["cvars"]}, key=str.lower)
    print(len(out), "options,", len(names), "CVars,", sum(1 for o in out if not o["cvars"]), "with none named")
    for o in out:
        if not o["cvars"]:
            print("  none:", o["category"], "|", o["option"], "|", o["variable"], "|", o["file"])


def sources(root, exts):
    text = {}
    for base, _, files in os.walk(root):
        for name in files:
            if name.endswith(exts):
                path = os.path.join(base, name)
                text[os.path.relpath(path, root)] = open(path, encoding="utf-8", errors="replace").read()
    return text


def table():
    opts = json.load(open(os.path.join(WORK, "settings_options.json")))
    native = json.load(open(os.path.join(WORK, "settings_native.json")))
    ours = sources(CLIENT, (".cpp", ".h"))
    ours.update(sources(ENGINE, (".cpp", ".h")))
    lua = {os.path.relpath(p, RETAIL): open(p, encoding="utf-8", errors="replace").read() for p in lua_files(RETAIL)}
    held = {}
    for path, text in ours.items():
        for m in re.finditer(r"(\w+)\s*=\s*CVar::Register\(\s*\"(\w+)\"", text):
            held.setdefault(m.group(2).lower(), m.group(1))
    rows = []
    for o in opts:
        for cvar in o["cvars"] or [None]:
            rec = dict(category=o["category"], option=o["option"], variable=o["variable"], cvar=cvar, result=o["result"][:30])
            if cvar:
                pattern = re.compile(r"\"" + re.escape(cvar) + r"\"", re.I)
                rec["luaReaders"] = [p for p, t in lua.items() if pattern.search(t) and not p.startswith(DEFINITIONS)][:4]
                pointer = held.get(cvar.lower())
                quoted = [p for p, t in ours.items() if pattern.search(t)]
                uses = [p for p, t in ours.items() if pointer and re.search(r"\b" + pointer + r"\b", t)]
                rec["oursQuoted"] = quoted[:4]
                rec["oursPointer"] = pointer
                rec["oursUses"] = uses[:4]
                rec["retail"] = native.get(cvar.lower())
            rows.append(rec)
    json.dump(rows, open(os.path.join(WORK, "settings_table.json"), "w"), indent=0)
    print(len(rows), "rows")


if __name__ == "__main__":
    {"options": options, "table": table}[sys.argv[1]]()

"""Stream Z: each retail system on 3.3.5, every native and event its retail Lua uses, against our natives and retail's code.

  python pipeline/tools/retail_systems_audit.py <native_table.json> <missing.txt> [system ...]
      -> docs/verification/RETAIL_SYSTEMS_NATIVES.tsv, a summary per system on stdout

missing.txt: one name a line, what a client running in retail's scope answered no function for (a walk of the names of a
former run of this tool): the only "absent" that counts, as a native may be registered by a form this reader does not follow.

native_table.json: IDA's walk of the offline binary, {name: [[namespace, function, table or code:function], ...]}: retail's
registration tables and registering functions, by name. wow-ui-source: retail's interface. A native's answer is one of:
  body      a body of ours with something to read
  stub      a shared constant (Script_False and kin) or a body that reads nothing and returns a constant
  absent    retail's Lua calls it and no table of ours has it
Lua's own, a name Lua defines itself and 3.3.5's natives count as present where the game's own tables have them.
"""
import collections
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = REPO
while not os.path.isdir(os.path.join(ROOT, "retail", "wow-ui-source")):
    ROOT = os.path.dirname(ROOT)
UI = os.path.join(ROOT, "retail", "wow-ui-source", "Interface", "AddOns")
DOC = os.path.join(UI, "Blizzard_APIDocumentationGenerated")
SRC = os.path.join(REPO, "client", "WoW", "Source")
ENGINE = os.path.join(REPO, "client", "Engine", "Source")
OUT = os.path.join(REPO, "docs", "verification", "RETAIL_SYSTEMS_NATIVES.tsv")

# Each system: retail's folders, a file pattern within a shared folder where it is one part of it.
SYSTEMS = {
    "Toy Box": [("Blizzard_Collections", r"ToyBox")],
    "Wardrobe collection": [("Blizzard_Collections", r"Wardrobe|Transmog")],
    "Mount Journal": [("Blizzard_Collections", r"MountCollection")],
    "Pet Journal": [("Blizzard_Collections", r"PetCollection")],
    "Heirlooms": [("Blizzard_Collections", r"Heirloom")],
    "Adventure Guide": [("Blizzard_EncounterJournal", None)],
    "Group Finder": [("Blizzard_GroupFinder", None), ("Blizzard_LFGUtil", None), ("Blizzard_QueueStatusFrame", None)],
    "Great Vault": [("Blizzard_WeeklyRewards", None), ("Blizzard_WeeklyRewardsUtil", None)],
    "Edit Mode": [("Blizzard_EditMode", None)],
    "Character Panel": [("Blizzard_UIPanels_Game", r"PaperDoll|CharacterFrame|EquipmentManager")],
    "Reputation": [("Blizzard_UIPanels_Game", r"Reputation")],
    "Currency": [("Blizzard_TokenUI", None), ("Blizzard_UIPanels_Game", r"Token")],
    "Achievements": [("Blizzard_AchievementUI", None)],
    "Calendar": [("Blizzard_Calendar", None)],
    "Guild and Communities": [("Blizzard_Communities", None), ("Blizzard_GuildControlUI", None), ("Blizzard_GuildBankUI", None)],
    "Mail": [("Blizzard_MailFrame", None)],
    "Auction House": [("Blizzard_AuctionHouseUI", None)],
    "Professions": [("Blizzard_Professions", None), ("Blizzard_ProfessionsTemplates", None), ("Blizzard_ProfessionsBook", None)],
    "Bank": [("Blizzard_UIPanels_Game", r"Bank")],
    "Combined Bags": [("Blizzard_UIPanels_Game", r"ContainerFrame"), ("Blizzard_MainMenuBarBagButtons", None)],
    "Loot History": [("Blizzard_UIPanels_Game", r"LootHistory|GroupLoot|LootFrame")],
    "Death Recap": [("Blizzard_DeathRecap", None)],
    "Raid Markers": [("Blizzard_RaidUI", None), ("Blizzard_RaidFrame", None)],
    "Damage Meter": [("Blizzard_DamageMeter", None)],
    "Tutorial and Help tips": [("Blizzard_Tutorials", None), ("Blizzard_TutorialManager", None), ("Blizzard_TutorialTemplates", None),
                               ("Blizzard_NewPlayerExperience", None), ("Blizzard_HelpPlate", None), ("Blizzard_HelpFrame", None)],
    "Objective Tracker": [("Blizzard_ObjectiveTracker", None)],
    "Barber": [("Blizzard_BarbershopUI", None), ("Blizzard_CharacterCustomize", None)],
    "Dressing Room": [("Blizzard_UIPanels_Game", r"DressUp")],
    "Inspect": [("Blizzard_InspectUI", None)],
    "PvP": [("Blizzard_PVPUI", None)],
    "Trainer": [("Blizzard_TrainerUI", None)],
    "Stable": [("Blizzard_StableUI", None)],
    "Macro": [("Blizzard_MacroUI", None)],
    "Time Manager": [("Blizzard_TimeManager", None)],
    "Item Socketing": [("Blizzard_ItemSocketingUI", None)],
    "Friends": [("Blizzard_FriendsFrame", None)],
}

CALL = re.compile(r"(?<![\w\.:\"'])((?:C_[A-Za-z0-9]+\.)?[A-Z][A-Za-z0-9_]*)\s*\(")
DEF = re.compile(r"(?:function\s+|local\s+function\s+)([A-Za-z_][\w]*)\s*\(|([A-Za-z_][\w]*)\s*=\s*function\s*\(")
STRING_EVENT = re.compile(r"[\"']([A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+)[\"']")
ENTRY = re.compile(r'\{\s*"([A-Za-z_]\w*)"\s*,\s*&?((?:\w+::)*\w+)\s*[,}]')
TABLE = re.compile(r"luaL_Reg\s+(\w+)\[\]\s*=\s*\{")
REG = re.compile(r'RegisterTable\s*\(\s*L\s*,\s*"(\w+)"\s*,\s*(\w+)\s*\)')
SHARED_STUB = re.compile(r"^Script_(False|True|Nothing|Zero|EmptyTable|EmptyString|Nil|CannotUse)$")
CONST = re.compile(r"^\s*(?:lua_push(?:boolean|nil|number|integer|string)\s*\(\s*L[^;]*;\s*)*"
                   r"(?:lua_createtable\s*\(\s*L[^;]*;\s*|lua_newtable\s*\(\s*L\s*\)\s*;\s*)?return\s+\w+\s*;\s*$")
HELPER = {"0x101023f30"}    # retail's namespace registrar, beside every code-registered name


def walk(top, ext):
    for r, _, fs in os.walk(top):
        for f in fs:
            if f.endswith(ext):
                yield os.path.join(r, f)


def retail_lua_defs():
    names = set()
    for path in walk(UI, ".lua"):
        if "APIDocumentation" in path:
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for a, b in DEF.findall(f.read()):
                names.add(a or b)
    return names


def documented():
    funcs, events = set(), set()
    for path in walk(DOC, ".lua"):
        with open(path, encoding="utf-8", errors="replace") as f:
            t = f.read()
        m = re.search(r'Namespace\s*=\s*"(\w+)"', t)
        ns = m.group(1) if m else ""
        for n in re.findall(r'Name\s*=\s*"(\w+)",\s*\n\s*Type\s*=\s*"Function"', t):
            funcs.add((ns + "." + n) if ns else n)
        events.update(re.findall(r'LiteralName\s*=\s*"(\w+)"', t))
    return funcs, events


def ours():
    """{name or C_x.name: (function, file)} over Retail and the game's own tables."""
    table_rows, regs, bodies, flat = {}, [], {}, {}
    all_entries = collections.defaultdict(list)     # name: (function, file) of every table
    file_namespaces = collections.defaultdict(set)  # file: the namespaces it names, for tables not set by RegisterTable
    for path in list(walk(SRC, ".cpp")) + list(walk(ENGINE, ".cpp")):
        with open(path, encoding="latin-1") as f:
            t = f.read()
        rel = os.path.relpath(path, SRC).replace("\\", "/")
        for m in TABLE.finditer(t):
            end = t.find("};", m.end())
            table_rows[(path, m.group(1))] = ENTRY.findall(t[m.end():end])
        for m in REG.finditer(t):
            regs.append((path, m.group(1), m.group(2)))
        for n, fn in ENTRY.findall(t):
            flat.setdefault(n, (fn, rel))
            all_entries[n].append((fn, rel))
        file_namespaces[rel].update(re.findall(r'"(C_\w+)"', t))
        for m in re.finditer(r"(?:static\s+)?int(?:32_t)?\s+((?:\w+::)*Script_\w+)\s*\(\s*lua_State\s*\*\s*\w*\s*\)\s*\{", t):
            i, depth = m.end(), 1
            while i < len(t) and depth:
                depth += {"{": 1, "}": -1}.get(t[i], 0)
                i += 1
            bodies[m.group(1).split("::")[-1]] = t[m.end():i - 1]
    out = {}
    for path, ns, tab in regs:
        for n, fn in table_rows.get((path, tab), []):
            out[ns + "." + n] = (fn, os.path.relpath(path, SRC).replace("\\", "/"))
    for name, rows in all_entries.items():
        for fn, rel in rows:
            for ns in file_namespaces[rel]:
                out.setdefault(ns + "." + name, (fn, rel))
    return out, flat, bodies


def kind(fn, bodies):
    short = fn.split("::")[-1]
    if SHARED_STUB.match(short):
        return "stub"
    body = bodies.get(short)
    if body is None:
        return "body"       # a table of the game's or a shared helper of another name: read by hand where it matters
    return "stub" if CONST.match(body) else "body"


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        table = json.load(f)
    with open(sys.argv[2], encoding="utf-8") as f:
        missing = {line.strip() for line in f if line.strip()}
    wanted = sys.argv[3:] or list(SYSTEMS)
    defs = retail_lua_defs()
    doc_funcs, doc_events = documented()
    natives, flat, bodies = ours()
    texts = []
    for path in list(walk(SRC, ".cpp")) + list(walk(SRC, ".inc")) + list(walk(SRC, ".h")):
        with open(path, encoding="latin-1") as f:
            texts.append(f.read())
    text = "\n".join(texts)
    fired = set(re.findall(r'"([A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+)"', text)) | set(re.findall(r"\bEVENT\(([A-Z0-9_]+),", text))
    rows = [("system", "kind", "name", "calls", "retail address", "ours", "file", "state")]
    print("%-26s %7s %5s %5s %6s | %6s %7s" % ("system", "natives", "body", "stub", "absent", "events", "unfired"))
    for name in wanted:
        calls, events = collections.Counter(), collections.Counter()
        for folder, pattern in SYSTEMS[name]:
            for path in walk(os.path.join(UI, folder), ".lua"):
                if pattern and not re.search(pattern, os.path.basename(path)):
                    continue
                if re.search(r"[\\/](Classic|Vanilla|TBC|Wrath|Cata|Mists)[\\/]|_(Classic|Vanilla|TBC|Wrath|Cata|Mists)\.", path):
                    continue
                with open(path, encoding="utf-8", errors="replace") as f:
                    t = f.read()
                t = re.sub(r"--\[\[.*?\]\]", "", t, flags=re.S)
                t = re.sub(r"--[^\n]*", "", t)
                local = {a or b for a, b in DEF.findall(t)}
                for m in CALL.finditer(t):
                    n = m.group(1)
                    if n.startswith("C_"):
                        calls[n] += 1
                    elif n in local or n in defs:
                        continue
                    elif n in doc_funcs or n in flat:
                        calls[n] += 1
                    elif re.match(r"^[A-Z][a-z]+[A-Za-z0-9]*$", n) and not n.endswith("Mixin"):
                        calls[n] += 1
                for ev in STRING_EVENT.findall(t):
                    if ev in doc_events:
                        events[ev] += 1
        count = collections.Counter()
        for n, c in sorted(calls.items(), key=lambda kv: -kv[1]):
            short = n.split(".")[-1]
            ns = n.split(".")[0] if "." in n else ""
            cands = [r for r in table.get(short, []) if not ns or ns in r[0]]
            addrs = sorted({r[1] for r in cands if r[1] not in HELPER})
            mine = natives.get(n) if ns else flat.get(short)
            if n in missing:
                state = "absent"
            else:
                state = kind(mine[0], bodies) if mine else "body"
            count[state] += 1
            rows.append((name, "native", n, c, " ".join(addrs[:2]), mine[0] if mine else "", mine[1] if mine else "", state))
        unfired = 0
        for ev, c in sorted(events.items()):
            has = ev in fired
            unfired += not has
            rows.append((name, "event", ev, c, "", "", "", "fired" if has else "unfired"))
        print("%-26s %7d %5d %5d %6d | %6d %7d" % (name, len(calls), count["body"], count["stub"], count["absent"], len(events), unfired))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")


if __name__ == "__main__":
    main()

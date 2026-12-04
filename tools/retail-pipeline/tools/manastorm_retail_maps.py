"""The 27 Ascension map IDs Manastorm takes (and their area IDs) against retail's own tables, which our client reads by the same IDs
(S3 review 2, finding 13).

  python -I pipeline/tools/manastorm_retail_maps.py            writes docs/manastorm/data/maps_retail.tsv and maps_retail_readers.tsv
  python -I pipeline/tools/manastorm_retail_maps.py --check    fails on a reader of retail's map- or area-keyed tables the committed
                                                               reader table lacks, or a committed reader the source no longer has
  python -I pipeline/tools/manastorm_retail_maps.py --check --mutate   the same with one committed reader dropped (must fail)

A reader is a use of retail's Map, AreaTable, Light, JournalInstance, JournalInstanceEntrance, DungeonEncounter, MapDifficulty,
UiMapAssignment, LFGDungeons or WarbandScene table (`Retail::g_*DB`, or the unqualified name inside `namespace Retail` of a file that
includes DB/Retail; the game's own 3.3.5 tables of the same names are not readers: they hold Ascension's appended rows, which is right).
"""
import argparse
import collections
import csv
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402
import retail_db2  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
SRC = os.path.join(REPO, "client", "WoW", "Source")
DATA = os.path.join(REPO, "docs", "manastorm", "data")
NAMES = ["g_mapDB", "g_lightDB", "g_journalInstanceDB", "g_journalInstanceEntranceDB", "g_dungeonEncounterDB", "g_mapDifficultyDB",
         "g_uiMapAssignmentDB", "g_areaTableDB", "g_lFGDungeonsDB", "g_warbandSceneDB"]
USE = re.compile(r"(Retail::|::)?\b(" + "|".join(NAMES) + r"|RetailMapFor|RetailAreaFor)\b")
# the guard (Run.h, RunSeams.cpp): retail's row only where its map is ours by directory (design section 9). The readers our 27 maps
# change must read through it, and none of them may read the Map or AreaTable rows directly
GUARD = {"RetailMapFor": "Map (through the guard)", "RetailAreaFor": "AreaTable (through the guard)"}
GUARDED = ("PositionShown", "Script_UnitPosition", "RaidGateOn", "CorpseKit", "InArea", "Script_GetDungeonEntrancesForMap",
           "Script_IsCharacterInTutorialMap", "Script_GetBasicCharacterInfo")
FN = re.compile(r"^[A-Za-z_][\w:<>\*&\s,]*?\b([\w:~]+)\s*\([^;]*$")

# what each reader does with the row it finds, and whether one of our 27 maps (or their areas) reaches it
READERS = {
    "PositionShown": ("Map", "Flags[1] 0x10000000, Flags[2] 0x200, InstanceType 0/5 of the unit's map: whether UnitPosition answers",
                      "yes: on 16 maps retail has no row (no position at all), on 1762, 1763, 1771 a dungeon's (no position), on the 8 others "
                      "retail's open-world or scenario row (a position)"),
    "Script_UnitPosition": ("AreaTable", "a group member's zone -> retail's ContinentID -> the map PositionShown asks",
                            "yes: 9 of Ascension's 16 area IDs are other retail areas on other continents (1643, 1681, 1795, 2222): a member there "
                            "is placed on a retail map, so not shown"),
    "Script_IsCharacterInTutorialMap": ("Map", "Flags[0] 0x40000 of the character's map", "no: none of the 11 rows has the flag"),
    "CorpseKit": ("Map", "Flags[0] 0x800000: the corpse's sparkle kit 108801", "only with retailSpells 1 (off for everyone today): 1760, 1762, 1763, "
                                                                              "1771, 1795 would draw retail's corpse sparkle"),
    "RaidGateOn": ("Map", "InstanceType: a retail visual row gated to a dungeon or raid in a group",
                   "yes, for retail visuals: 1762, 1763, 1771 read as dungeons (as our own row says, type 1), the other 24 as open world "
                   "(our row says 1), so a gated kit differs from what our own row would give"),
    "InArea": ("AreaTable", "a retail widget condition's area, through retail's parent chain",
               "yes: a retail widget conditioned on Arathi Basin Winter (1681) or 2222's areas would see our areas 11425, 11427, 11433 ... as inside them"),
    "AreaZone": ("AreaTable", "the zone of a retail dungeon entrance's area", "no: entrances are retail's own"),
    "Script_GetDungeonEntrancesForMap": ("JournalInstanceEntrance", "retail's dungeon entrances on a map",
                                         "1795: two entrances of the Vale of Eternal Blossoms would be pinned where its UiMap is shown"),
    "RetailWorldPlace": ("UiMapAssignment", "a UiMap point -> retail's world map and place", "no: journal instances only, none on our 27"),
    "PlaceFloor": ("UiMapAssignment", "the floor of an instance's world place", "no: journal instances only, none on our 27"),
    "Instance": ("JournalInstance", "a journal instance by its ID", "no: by journal ID, not map"),
    "PushEncounterInfo": ("DungeonEncounter", "an encounter's name: retail's row first, then the realm's",
                          "yes, by encounter ID (finding 9): see dungeon_encounters.tsv"),
    "Script_GetRecipeRequirements": ("AreaTable", "a recipe group's required area", "no: a recipe's area is retail's own"),
    "DungeonIcon": ("LFGDungeons", "the toast icon of a group-finder dungeon, by its map", "no: no LFG dungeon of ours lies on the 27 (Manastorm's "
                                                                                          "one row, 258, is the random classic dungeon)"),
    "InstanceRec": ("JournalInstance", "a journal instance by its ID", "no: by journal ID, not by map"),
    "Script_GetBasicCharacterInfo": ("AreaTable", "the character's zone name where our AreaTable lacks the area",
                                     "no: Ascension's 16 areas are appended to ours, so ours answers"),
    "LoadMapLights": ("Light", "retail's lights of a map", "no: only on a retail map (CMap::s_retailMap, DayNight.cpp:582), never by a map ID of ours"),
    "Scene": ("WarbandScene", "a warband camp", "no: glue only; no camp's MapID is one of the 27"),
    "SceneWdt": ("Map", "a camp's map's WDT", "no: the camp's own retail map"),
    "Script_SearchWarbandSceneEntries": ("WarbandScene", "the camp list", "no: glue only"),
    "WarbandRandomScene": ("WarbandScene", "a random camp", "no: glue only"),
    "WarbandDefaultScene": ("WarbandScene", "the default camp", "no: glue only"),
    "RetailMapFor": ("Map", "the guard: retail's row only when its Directory is our own Map row's", "the guard: none of the 11 (their directories differ)"),
    "RetailAreaFor": ("AreaTable", "the guard: retail's area only when its continent passes RetailMapFor", "the guard: none of the 9 colliding areas"),
}


def tsv(name):
    with open(os.path.join(DATA, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def scan():
    out = []
    for root, _, files in os.walk(SRC):
        if "DB" + os.sep + "Retail" in root:
            continue
        for fn in sorted(files):
            if not fn.endswith(".cpp"):
                continue
            p = os.path.join(root, fn)
            text = open(p, encoding="utf-8", errors="replace").read()
            retail_inc = "DB/Retail" in text
            lines = text.split("\n")
            depth, stack = 0, []
            for i, l in enumerate(lines):
                s = re.sub(r'"(\\.|[^"\\])*"', '""', l.split("//")[0])
                opens = bool(re.search(r"\bnamespace\s+Retail\b[^;]*\{", s))
                for m in USE.finditer(s):
                    pre, name = m.group(1), m.group(2)
                    retail = pre == "Retail::" or (not pre and stack and retail_inc) or name in GUARD
                    if not retail:
                        continue
                    fn_name, at = "?", 0
                    for j in range(i, -1, -1):
                        q = lines[j]
                        if q and not q[0].isspace() and q[0] not in "/#}{" and "(" in q and not q.startswith(("if", "for", "while", "return")):
                            mm = FN.match(q)
                            if mm:
                                fn_name, at = mm.group(1), j + 1
                                break
                    if fn_name == name:
                        continue   # the guard's own definition
                    out.append((os.path.relpath(p, REPO).replace(os.sep, "/"), i + 1, name, fn_name))
                for ch in s:
                    if ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if stack and depth < stack[-1]:
                            stack.pop()
                if opens:
                    stack.append(depth)
    return out


def readers_table():
    rows = []
    for path, line, name, fn in scan():
        if name in GUARD:
            table = GUARD[name]
        else:
            table = name[2:-2]
            table = table[0].upper() + table[1:]
        what, reach = READERS.get(fn, ("", ""))[1:] if fn in READERS else ("(not classified)", "(not classified)")
        rows.append({"reader": fn, "at": "%s:%d" % (path, line), "table": table, "does": what, "on_our_27_maps": reach})
    return rows


COLS = ["reader", "at", "table", "does", "on_our_27_maps"]


def render(rows):
    return "\t".join(COLS) + "\n" + "".join("\t".join(r[c] for c in COLS) + "\n" for r in rows)


def maps_table():
    ids = [int(r["map"]) for r in tsv("maps_own.tsv") if r["named_by"] == "Manastorm row"]
    db = retail_db2.Tables()
    rm = db["Map"].rows
    ours = mc.dbc("coa", "Map")
    hits = {}
    for t, col in (("UiMapAssignment", "MapID"), ("JournalInstance", "MapID"), ("JournalInstanceEntrance", "MapID"), ("LFGDungeons", "MapID"),
                   ("WarbandScene", "MapID"), ("DungeonEncounter", "MapID"), ("MapDifficulty", "MapID"), ("Light", "ContinentID")):
        hits[t] = collections.Counter(int(dict(r)[col]) for r in db[t].rows.values() if int(dict(r)[col]) in ids)
    out = []
    for i in ids:
        r = rm.get(i)
        a = ours.row(i)
        row = {"map": i, "ascension": "%s (%s, type %d)" % (ours.str(a, 1), ours.str(a, 5), ours.u32(a, 2))}
        if r:
            d = dict(r)
            f = [x & 0xFFFFFFFF for x in d["Flags"]]
            row.update({"retail_row": "%s (%s)" % (d["Directory"], d["MapName_lang"]), "retail_type": d["InstanceType"],
                        "retail_flags": "0x%08x 0x%08x 0x%08x" % tuple(f),
                        "position_shown": "yes" if (f[2] & 0x200 or d["InstanceType"] in (0, 5)) else "no",
                        "corpse_kit": "yes" if f[0] & 0x800000 else "no", "tutorial": "yes" if f[0] & 0x40000 else "no"})
        else:
            row.update({"retail_row": "none", "retail_type": "", "retail_flags": "", "position_shown": "no (no retail row)", "corpse_kit": "no",
                        "tutorial": "no"})
        row["other_retail_rows"] = ", ".join("%s %d" % (t, c[i]) for t, c in hits.items() if c[i]) or "none"
        out.append(row)
    return out


MCOLS = ["map", "ascension", "retail_row", "retail_type", "retail_flags", "position_shown", "corpse_kit", "tutorial", "other_retail_rows"]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    ap.add_argument("--mutate-guard", action="store_true", help="PositionShown's guarded read taken as a direct one (must fail)")
    a = ap.parse_args()
    readers = readers_table()
    unclassified = [r for r in readers if r["does"] == "(not classified)"]
    print("readers %d (%d unclassified)" % (len(readers), len(unclassified)))
    path = os.path.join(DATA, "maps_retail_readers.tsv")
    if a.check:
        have = open(path, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
        if a.mutate:
            have = [l for l in have if not l.startswith("PositionShown\t")]
            print("MUTATION: the PositionShown reader dropped from the committed table")
        key = lambda l: tuple(l.split("\t")[:3])
        now = render(readers).split("\n")
        hk, nk = {key(l) for l in have if l}, {key(l) for l in now if l}
        faults = ["a reader the committed table lacks: %s" % " ".join(k) for k in sorted(nk - hk)] + \
                 ["a committed reader the source no longer has: %s" % " ".join(k) for k in sorted(hk - nk)]
        rows = readers_table()
        if a.mutate_guard:
            rows = [dict(r, table="Map") if r["reader"] == "PositionShown" else r for r in rows]
            print("MUTATION: PositionShown's guarded read taken as a direct read of Map")
        for g in GUARDED:
            mine = [r for r in rows if r["reader"] == g]
            if not any("through the guard" in r["table"] for r in mine):
                faults.append("%s changes on our 27 maps and reads no row through the guard (RetailMapFor / RetailAreaFor)" % g)
            for r in mine:
                if r["table"] in ("Map", "AreaTable"):
                    faults.append("%s reads retail's %s directly at %s, past the guard" % (g, r["table"], r["at"]))
        for f in faults:
            print("FAULT " + f)
        print("the committed maps_retail_readers.tsv equals the source" if not faults else "faults %d" % len(faults))
        return 1 if faults else 0
    open(path, "w", encoding="utf-8", newline="\n").write(render(readers))
    maps = maps_table()
    with open(os.path.join(DATA, "maps_retail.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(MCOLS) + "\n")
        for r in maps:
            f.write("\t".join(str(r.get(c, "")) for c in MCOLS) + "\n")
    print("maps %d, with a retail row %d" % (len(maps), sum(1 for r in maps if r["retail_row"] != "none")))
    return 0


if __name__ == "__main__":
    sys.exit(main())

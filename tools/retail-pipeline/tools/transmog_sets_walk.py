"""The Sets tab's class filter, walked over every row of retail's TransmogSet, offline: no client.

  python -I pipeline/tools/transmog_sets_walk.py                     the walk, its counts per class; exit 1 on a fault
  python -I pipeline/tools/transmog_sets_walk.py --mutate NAME       the same walk over a broken rule or broken data: must fail
  python -I pipeline/tools/transmog_sets_walk.py --selftest          every mutation in turn; exit 1 if one of them passes
  python -I pipeline/tools/transmog_sets_walk.py --art               the micro row's Up art against the Transmog button's numbers

The rule, all retail's (macOS 12.1.0.69933):
  * 0x1023B6480 builds the record of a base set (Flags 1 clear, the player's faction by Flags 4 and 8, ParentTransmogSetID 0): its class
    mask is TransmogSet.ClassMask as the table has it, nothing derived. Its bit 1 is collected, bit 2 Flags 0x10 (PvP), bit 4 Flags 2.
  * 0x102392930, the filter of C_TransmogSets.GetBaseSets: out when the mask is not 0 and the class's bit is clear. A set with mask 0 is every
    class's. No field of TransmogSet, TransmogSetGroup or TransmogSetItem names a race; a race reaches a set only through ConditionID's
    PlayerCondition (0x10239BE60), counted here.
  * 0x10239D7F0, GetBaseSets: the filtered list less a record hidden and uncollected ((+100 & 5) == 4), and less a base whose condition turns
    the character down, and each variant's too (0x10239BE60). Of a condition only the race is asked here (0x101A67750: RaceMasks, bit race - 1): the
    catalogue's raceRule field, walked against retail's PlayerCondition. Quests, modifier trees and covenants have no side on this realm.

What is independent of the rule: each class of a mask is held against the armour of the set's pieces (Item.SubclassID against
ChrClasses.ArmorTypeMask, cloaks aside). A rule that hands a class another's sets fails there, and the ten counts must equal the sum of what
each mask holds. The client's half, Parity/proofs/Z_transmog_sets.py, imports this walk and reads each class's list against it.
"""
import argparse
import collections
import json
import os
import re
import statistics
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retail_db2  # noqa: E402
from paths import GAME_DATA, OUT  # noqa: E402
from storm import Archive  # noqa: E402

ARCHIVE = os.path.join(GAME_DATA, "Atherion", "retail-wardrobe.MPQ")
NAME = "Atherion\\Wardrobe.bin"
CLASSES = {1: "Warrior", 2: "Paladin", 3: "Hunter", 4: "Rogue", 5: "Priest", 6: "Death Knight", 7: "Shaman", 8: "Mage", 9: "Warlock", 11: "Druid"}
TEN = sum(1 << (c - 1) for c in CLASSES)
NOT_IN_UI, HIDDEN, ALLIANCE, HORDE, PVP = 0x1, 0x2, 0x4, 0x8, 0x10
CLOAK = 16
ARMOUR = {1: "cloth", 2: "leather", 3: "mail", 4: "plate"}
MUTATIONS = ("rule-off-by-one", "rule-zero-is-none", "rule-ignores-mask", "bin-masks-cleared", "bin-masks-shifted", "faction-swapped", "hidden-listed",
             "race-ignored", "bin-race-rule-cleared", "bin-race-rule-shifted")
ALLIANCE_RACES = {1, 3, 4, 7, 11}
RACES = {1: "Human", 2: "Orc", 3: "Dwarf", 4: "Night Elf", 5: "Undead", 6: "Tauren", 7: "Gnome", 8: "Troll", 10: "Blood Elf", 11: "Draenei"}
_MAX_STRINGS = 64 * 1024 * 1024


def race_allows(rule, race, mutate=None):
    """0x101A67750 on the catalogue's raceRule"""
    if mutate == "race-ignored":
        return True
    return not rule or bool(rule & (1 << (race - 1)))


def read_catalogue(path=ARCHIVE):
    """Atherion\\Wardrobe.bin's sets and their pieces (retail_wardrobe.py's layout), every count bounded by the file. A pack, or the .bin itself."""
    if path.lower().endswith(".bin"):
        with open(path, "rb") as f:
            blob = f.read()
    else:
        archive = Archive(path)
        try:
            blob = archive.read(NAME)
        finally:
            archive.close()
    if blob[:4] != b"ATWD" or len(blob) < 52:
        raise ValueError("not a wardrobe catalogue")
    version, sources, sets, items = struct.unpack_from("<4I", blob, 4)
    if version != 4:
        raise ValueError("catalogue version %d, the walk reads 4" % version)
    source_at, set_at = 52, 52 + sources * 48
    item_at = set_at + sets * 44
    if item_at + items * 12 > len(blob):
        raise ValueError("catalogue shorter than its counts")
    out = []
    for i in range(sets):
        v = struct.unpack_from("<8IiIBxH", blob, set_at + i * 44)
        out.append({"id": v[0], "mask": v[3], "parent": v[6], "flags": v[7], "race": v[11]})
    pieces = collections.defaultdict(list)
    for i in range(items):
        s, source, _ = struct.unpack_from("<3I", blob, item_at + i * 12)
        pieces[s].append(source)
    return out, pieces


_TABLES = None


def _tables():
    """One read a process: the mutations walk the same tables"""
    global _TABLES
    if _TABLES is None:
        _TABLES = retail_db2.Tables()
    return _TABLES


_WORN = None


def _worn_armour(tables, pieces):
    """set -> the armour subclasses of its pieces, cloaks aside"""
    global _WORN
    if _WORN is None:
        item = {r["ID"]: r for r in tables["Item"]}
        appearance = {r["ID"]: r["ItemID"] for r in tables["ItemModifiedAppearance"]}
        _WORN = {}
        for set_id, sources in pieces.items():
            kinds = set()
            for source in sources:
                rec = item.get(appearance.get(source))
                if rec and rec["ClassID"] == 4 and rec["SubclassID"] in ARMOUR and rec["InventoryType"] != CLOAK:
                    kinds.add(rec["SubclassID"])
            _WORN[set_id] = kinds
    return _WORN


def is_out(mask, class_id, mutate=None):
    """0x102392930: out of the class's list."""
    if mutate == "rule-ignores-mask":
        return False
    if mutate == "rule-zero-is-none":
        return not mask & (1 << (class_id - 1))
    bit = class_id if mutate == "rule-off-by-one" else class_id - 1
    return mask != 0 and not mask & (1 << bit)


def base_sets(catalogue):
    """A set with no parent; ours: also one whose parent the catalogue left out (TransmogCollectionApi.cpp's BaseSet)."""
    ids = {s["id"] for s in catalogue}
    return [s for s in catalogue if not s["parent"] or s["parent"] not in ids]


def listed(catalogue, class_id, race, mutate=None):
    """The ids GetBaseSets lists for a class and a race, for a character who has collected none of the hidden ones, and those hidden ids."""
    shown, hidden = [], []
    alliance = race in ALLIANCE_RACES
    other = HORDE if alliance else ALLIANCE
    if mutate == "faction-swapped":
        other = ALLIANCE if alliance else HORDE
    ids = {s["id"] for s in catalogue}
    variants = collections.defaultdict(list)
    for s in catalogue:
        if s["parent"] in ids:
            variants[s["parent"]].append(s)
    for s in base_sets(catalogue):
        if s["flags"] & other or is_out(s["mask"], class_id, mutate):
            continue
        if not race_allows(s["race"], race, mutate) and not any(race_allows(v["race"], race, mutate) for v in variants[s["id"]]):
            continue
        if s["flags"] & HIDDEN and mutate != "hidden-listed":
            hidden.append(s["id"])
        else:
            shown.append(s["id"])
    return shown, hidden


def walk(mutate=None, say=print, archive=ARCHIVE):
    faults = []
    tables = _tables()
    catalogue, pieces = read_catalogue(archive)
    retail = {r["ID"]: r for r in tables["TransmogSet"]}
    if mutate == "bin-masks-cleared":
        for s in catalogue:
            s["mask"] = 0
    elif mutate == "bin-masks-shifted":
        for s in catalogue:
            s["mask"] = (s["mask"] << 1) & 0xFFFFFFFF
    elif mutate == "bin-race-rule-cleared":
        for s in catalogue:
            s["race"] = 0
    elif mutate == "bin-race-rule-shifted":
        for s in catalogue:
            s["race"] = (s["race"] & 0x8000) | ((s["race"] << 1) & 0x7FFF) if s["race"] else 0

    # every row of retail's table
    rows = collections.Counter()
    in_catalogue = {s["id"] for s in catalogue}
    for row in retail.values():
        key = "not in the sets UI (Flags 1)" if row["Flags"] & NOT_IN_UI else ("in the catalogue" if row["ID"] in in_catalogue else "a piece the realm lacks")
        rows[key] += 1
    say("TransmogSet rows %d: %s" % (len(retail), ", ".join("%s %d" % (k, v) for k, v in sorted(rows.items()))))
    if sum(rows.values()) != len(retail) or not rows["in the catalogue"]:
        faults.append("the walk read nothing")

    # the catalogue's masks are the table's
    for s in catalogue:
        row = retail.get(s["id"])
        if not row:
            faults.append("set %d is no row of retail's table" % s["id"])
        elif row["ClassMask"] & 0xFFFFFFFF != s["mask"]:
            faults.append("set %d: mask %d, retail's ClassMask %d" % (s["id"], s["mask"], row["ClassMask"]))

    # the pieces' armour against the classes of the mask: data the rule does not read
    armour = {r["ID"]: r["ArmorTypeMask"] for r in tables["ChrClasses"]}
    worn = _worn_armour(tables, pieces)
    def armour_types(set_id):
        return worn.get(set_id, ())

    bases = base_sets(catalogue)
    say("base sets %d of %d in the catalogue; a parent the catalogue left out: %d" % (len(bases), len(catalogue), sum(1 for s in catalogue if s["parent"] and s["parent"] not in in_catalogue)))
    if not any(armour_types(s["id"]) for s in bases):
        faults.append("the armour read nothing")
    empty = collections.Counter()
    for s in bases:
        kinds = armour_types(s["id"])
        if not s["mask"]:
            empty[tuple(sorted(ARMOUR[k] for k in kinds)) or ("no armour",)] += 1
    say("mask 0 bases %d, by their pieces' armour: %s" % (sum(empty.values()), ", ".join("%s %d" % ("+".join(k), v) for k, v in empty.most_common())))

    worn_wrong = []
    # the mask of the list a class is really given, walked against each piece
    for class_id in CLASSES:
        for s in bases:
            if s["mask"] and not is_out(s["mask"], class_id, mutate):
                wrong = [k for k in armour_types(s["id"]) if not armour.get(class_id, 0) & (1 << k)]
                if wrong:
                    worn_wrong.append((s["id"], class_id, [ARMOUR[k] for k in wrong]))
    say("a class listed for a set of armour it does not wear: %d" % len(worn_wrong))
    # retail's own data has a few such sets (mixed pieces, a class's own mask): named, and a fault past the number the table itself holds
    table_wrong = []
    for class_id in CLASSES:
        for s in bases:
            if s["mask"] & (1 << (class_id - 1)):
                wrong = [k for k in armour_types(s["id"]) if not armour.get(class_id, 0) & (1 << k)]
                if wrong:
                    table_wrong.append((s["id"], class_id, [ARMOUR[k] for k in wrong]))
    say("  of them the table's own: %d %s" % (len(table_wrong), table_wrong[:6]))
    if len(worn_wrong) > len(table_wrong):
        faults.append("%d classes listed for armour they do not wear, past the table's own %d: %s" % (len(worn_wrong), len(table_wrong), [x for x in worn_wrong if x not in table_wrong][:5]))

    # races: what retail's table says, against the catalogue's field; the rule of each set is retail's, not the file's
    conditions = {r["ID"]: r for r in tables["PlayerCondition"]}
    def truth_races(set_id):
        row = conditions.get(retail[set_id]["ConditionID"])
        return (row["RaceMasks"][0] & 0xFFFFFFFF, row["RaceMasks"][1] & 0xFFFFFFFF) if row else (0, 0)
    with_condition = with_race = with_class = 0
    for s in catalogue:
        low, high = truth_races(s["id"])
        want = 0x8000 | (low & 0x7FF) if low or high else 0
        if s["race"] != want:
            faults.append("set %d: raceRule %#x, retail's RaceMasks %#x %#x" % (s["id"], s["race"], low, high))
        condition = conditions.get(retail[s["id"]]["ConditionID"])
        with_condition += bool(condition)
        with_race += bool(want)
        with_class += bool(condition and condition["ClassMask"])
        if condition and condition["ClassMask"] and retail[s["id"]]["ClassMask"] & ~condition["ClassMask"]:
            faults.append("set %d: its condition's class %d is narrower than its ClassMask %d, and is not asked" % (s["id"], condition["ClassMask"], retail[s["id"]]["ClassMask"]))
    say("sets of the catalogue with a ConditionID %d: a race in it %d, a class %d (each within the set's own ClassMask), the rest quests, modifier trees, covenants" % (with_condition, with_race, with_class))
    fields = sorted(k for table in ("TransmogSet", "TransmogSetGroup", "TransmogSetItem") for k in next(iter(tables[table])).keys() if "ace" in k and "lace" not in k)
    say("a race field on TransmogSet, TransmogSetGroup, TransmogSetItem: %s" % (fields or "none"))

    # no class's list may hold a set of another mask or race, none may lack one of its own: over retail's table, not the file's fields
    counts = {}
    in_ids = {s["id"] for s in catalogue}
    children = collections.defaultdict(list)
    for s in catalogue:
        if s["parent"] in in_ids:
            children[s["parent"]].append(s["id"])
    def race_truth(set_id, race):
        low, high = truth_races(set_id)
        return not (low or high) or bool(low & (1 << (race - 1)))
    for race, race_name in RACES.items():
        other = HORDE if race in ALLIANCE_RACES else ALLIANCE
        row = {}
        for class_id, name in CLASSES.items():
            shown, hidden = listed(catalogue, class_id, race, mutate)
            row[class_id] = (len(shown), len(hidden))
            for set_id in shown + hidden:
                truth = retail[set_id]["ClassMask"] & 0xFFFFFFFF
                if truth and not truth & (1 << (class_id - 1)):
                    faults.append("%s's list holds set %d, ClassMask %d" % (name, set_id, truth))
                    break
            want = {s["id"] for s in bases if not retail[s["id"]]["Flags"] & other and not retail[s["id"]]["Flags"] & HIDDEN
                    and (not retail[s["id"]]["ClassMask"] or retail[s["id"]]["ClassMask"] & (1 << (class_id - 1)))
                    and (race_truth(s["id"], race) or any(race_truth(c, race) for c in children[s["id"]]))}
            if want != set(shown):
                faults.append("%s %s: %d sets lacking, %d too many, first %s" % (race_name, name, len(want - set(shown)), len(set(shown) - want), min(want ^ set(shown))))
        counts[race_name] = row
        say("%-9s %s" % (race_name, "  ".join("%s %d" % (CLASSES[c], row[c][0]) for c in CLASSES)))
        say("  hidden until collected: %s" % "  ".join("%s %d" % (CLASSES[c], row[c][1]) for c in CLASSES))

    for row in faults[:12]:
        say("FAULT " + row)
    if len(faults) > 12:
        say("... and %d more" % (len(faults) - 12))
    return faults, counts


# The micro row. A cell of the row's art is 64 by 82 pixels drawn in 32 by 40 units (the template's size, every state's texture on all points).
ROW = ("Achievements", "AdventureGuide", "Collections", "GameMenu", "Groupfinder", "GuildCommunities", "Housing", "Professions", "Questlog", "Shop", "SpecTalents", "SpellbookAbilities")
HELM = "crosshair_transmogrify_64"
CELL_W, CELL_H, DRAWN_W, DRAWN_H = 64, 82, 32.0, 40.0
OPAQUE = 128
SOURCE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "client", "WoW", "Source", "Retail", "Wardrobe", "TransmogMicroButton.cpp")


def blp_rgba(data):
    """A BLP2's top mip as (width, height, alpha at x, y), raw BGRA (encoding 3) only: the two sheets here are; bounded by the file"""
    if data is None or data[:4] != b"BLP2" or len(data) < 148 or data[8] != 3:
        raise ValueError("not a raw BLP2")
    width, height = struct.unpack_from("<2I", data, 12)
    offset = struct.unpack_from("<I", data, 20)[0]
    if offset + width * height * 4 > len(data):
        raise ValueError("BLP2 shorter than its size")
    return width, height, lambda x, y: data[offset + (y * width + x) * 4 + 3]


def opaque_box(alpha, left, top, right, bottom):
    xs, ys = [], []
    for y in range(top, bottom):
        for x in range(left, right):
            if alpha(x, y) >= OPAQUE:
                xs.append(x - left)
                ys.append(y - top)
    return (min(xs), min(ys), max(xs) + 1, max(ys) + 1) if xs else None


_ART = None


def art_measures():
    """The opaque box of each Up cell and of the helm, in their own pixels, from the sheets the client reads and retail's atlas tables"""
    global _ART
    if _ART is not None:
        return _ART
    import icon_walk
    tables = _tables()
    atlases = {r["ID"]: r for r in tables["UiTextureAtlas"]}
    names = {r["ID"]: r["Name"] for r in tables["UiTextureAtlasElement"]}
    members = {names.get(m["UiTextureAtlasElementID"], "").lower(): m for m in tables["UiTextureAtlasMember"]}
    sheets = {}
    # the archives' names take a minute to list: what they gave is kept, against their sizes and times
    stamp = sorted((os.path.basename(path), os.path.getsize(path), int(os.path.getmtime(path))) for path in icon_walk.client_archives())
    stamp = [list(row) for row in stamp]
    kept = os.path.join(OUT, "transmog_art.json")
    if os.path.exists(kept):
        with open(kept, encoding="utf-8") as f:
            saved = json.load(f)
        if saved.get("stamp") == stamp:
            _ART = {k: (tuple(v[0]), tuple(v[1])) for k, v in saved["row"].items()}, (tuple(saved["helm"][0]), tuple(saved["helm"][1]))
            return _ART
    files = icon_walk.Files()

    def box(name):
        member = members[name.lower()]
        atlas = atlases[member["UiTextureAtlasID"]]
        if atlas["FileDataID"] not in sheets:
            sheets[atlas["FileDataID"]] = blp_rgba(files.read("FileData\\%d.blp" % atlas["FileDataID"]))
        width, height, alpha = sheets[atlas["FileDataID"]]
        sx, sy = width / atlas["AtlasWidth"], height / atlas["AtlasHeight"]
        left, top, right, bottom = int(member["CommittedLeft"] * sx), int(member["CommittedTop"] * sy), int(member["CommittedRight"] * sx), int(member["CommittedBottom"] * sy)
        return (right - left, bottom - top), opaque_box(alpha, left, top, right, bottom)

    _ART = {name: box("UI-HUD-MicroMenu-%s-Up" % name) for name in ROW}, box(HELM)
    with open(kept, "w", encoding="utf-8") as f:
        json.dump({"stamp": stamp, "row": _ART[0], "helm": _ART[1]}, f)
    return _ART


def button_numbers(text=None):
    """ICON_SIZE, ICON_X, ICON_Y as the source has them"""
    if text is None:
        with open(SOURCE, encoding="utf-8") as f:
            text = f.read()
    size = re.search(r"local ICON_SIZE = ([\d.]+)", text)
    place = re.search(r"local ICON_X, ICON_Y = (-?[\d.]+), (-?[\d.]+)", text)
    return float(size.group(1)), float(place.group(1)), float(place.group(2))


def art_targets(row, helm):
    """What the row says the helm should be: the median height of its opaque boxes in units, and the median offset of their centres (x right, y up)"""
    unit_y = DRAWN_H / CELL_H
    unit_x = DRAWN_W / CELL_W
    heights = [box[3] - box[1] for _, box in row.values()]
    tall = statistics.median(heights) * unit_y
    across = statistics.median((box[0] + box[2]) / 2 - cell[0] / 2 for cell, box in row.values()) * unit_x
    up = -statistics.median((box[1] + box[3]) / 2 - cell[1] / 2 for cell, box in row.values()) * unit_y
    (cell_w, cell_h), box = helm
    size = cell_h * tall / (box[3] - box[1])
    scale = size / cell_h
    x = across - ((box[0] + box[2]) / 2 - cell_w / 2) * scale
    y = up + ((box[1] + box[3]) / 2 - cell_h / 2) * scale
    return {"tall": tall, "min": min(heights) * unit_y, "max": max(heights) * unit_y, "size": size, "x": x, "y": y, "opaque": (box[3] - box[1]) / cell_h, "across": across, "up": up}


def art_walk(numbers=None, say=print):
    row, helm = art_measures()
    faults = []
    if len(row) != len(ROW) or not all(box for _, box in row.values()) or not helm[1]:
        faults.append("the art read nothing")
        return faults, None
    target = art_targets(row, helm)
    for name, (cell, box) in row.items():
        say("  %-20s cell %dx%d opaque %dx%d, %.1f units tall" % (name, cell[0], cell[1], box[2] - box[0], box[3] - box[1], (box[3] - box[1]) * DRAWN_H / CELL_H))
        if cell != (CELL_W, CELL_H):
            faults.append("%s: a cell of %dx%d, the row's are %dx%d" % (name, cell[0], cell[1], CELL_W, CELL_H))
    size, x, y = numbers or button_numbers()
    drawn = size * target["opaque"]
    say("row: %.2f units tall at the median (%.2f to %.2f). Helm: opaque %d of %d pixels; the row asks size %.2f at (%.2f, %.2f); the button has %.2f at (%.2f, %.2f), %.2f units tall" % (
        target["tall"], target["min"], target["max"], helm[1][3] - helm[1][1], helm[0][1], target["size"], target["x"], target["y"], size, x, y, drawn))
    if abs(drawn - target["tall"]) > 0.25:
        faults.append("the helm is %.2f units tall, the row's median %.2f" % (drawn, target["tall"]))
    if drawn > target["max"]:
        faults.append("the helm, %.2f units tall, stands over the row's tallest %.2f" % (drawn, target["max"]))
    if abs(x - target["x"]) > 0.25 or abs(y - target["y"]) > 0.25:
        faults.append("the helm's centre at (%.2f, %.2f), the row asks (%.2f, %.2f)" % (x, y, target["x"], target["y"]))
    return faults, target


def expected(race, archive=ARCHIVE):
    """{class: (shown ids, hidden ids)}, for the client's proof."""
    catalogue, _ = read_catalogue(archive)
    return {c: listed(catalogue, c, race) for c in CLASSES}


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mutate", choices=MUTATIONS)
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--json", help="write the counts here")
    parser.add_argument("--archive", default=ARCHIVE, help="the pack to walk (default: the game folder's)")
    parser.add_argument("--art", action="store_true")
    args = parser.parse_args()
    if args.art:
        faults, _ = art_walk()
        for row in faults:
            print("FAULT " + row)
        old, _ = art_walk((30.3, -1.9, 0.7), say=lambda *_: None)
        print("the numbers before the fix, 30.3 at (-1.9, 0.7): %s" % ("%d faults, as they must: %s" % (len(old), old[0]) if old else "PASSED: THE CHECK IS BLIND"))
        print("%s: %d faults" % ("FAIL" if faults or not old else "PASS", len(faults)))
        return 1 if faults or not old else 0
    if args.selftest:
        bad = 0
        for name in MUTATIONS:
            faults, _ = walk(name, say=lambda *_: None, archive=args.archive)
            print("mutation %-20s %s, %d faults%s" % (name, "fails, as it must" if faults else "PASSED: THE WALK IS BLIND", len(faults), (": " + faults[0][:100]) if faults else ""))
            bad += not faults
        faults, _ = walk(None, say=lambda *_: None, archive=args.archive)
        print("no mutation: %d faults" % len(faults))
        return 1 if bad or faults else 0
    faults, counts = walk(args.mutate, archive=args.archive)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(counts, f, indent=1)
    print("%s: %d faults" % ("FAIL" if faults else "PASS", len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

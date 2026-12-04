"""Bronzebeard (D-046, phase 4): every item on every body, checked as the client resolves it (offline sweep).

  python tools/gear_sweep.py [--per-slot N]     -> out/phase4/gear_sweep.csv and gear_sweep.md

Bodies: every retail race a realm race is drawn as, both sexes, and the forms (Worgen's human 23, Dracthyr's visage
75/76; the dragon form 52/70 wears no helm or shoulders: retail's AllowedTransmogSlots). Skyborne (95/96) through
the merged tables of retail-z-skyborne.MPQ (Forever's rows), so their picks follow ChrRaces' fallbacks as the client's.

Displays: per slot, a sample of each kind the client draws differently -- linked by retail item, linked by the
Eclipse port's id, linked by identical art (all three: retail's display), linked by model name (3.3.5 textures on
retail's per-race model), and Ascension's own (3.3.5 files) -- plus the edge cases: the largest shoulders, capes,
robes, helms that hide hair or ears.

For each body and display, as ItemDisplays.cpp and CharacterComponent.cpp choose (PickFor / PickFile, the classic
model link, HelmRaces.h, the drawn-as race for everything else):
  * every section texture, model and model texture file: chosen, and present in the archives the client reads;
  * the attachment points the pieces hang on (helm 11, shoulders 5/6, hands 1/2, shield 0, back 12, belt buckle
    53, quiver 26/27): present on the body's skeleton;
  * every model's bounds about its attachment: its origin inside them (else FLOATING), not empty.
A piece retail draws none of for that body (no file in the fallback chain, a slot the body does not wear) is NONE
by rule, not a failure. Everything else not OK is a row to fix.
"""
import collections
import csv
import json
import os
import random
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
import retail_items  # noqa: E402
import forever_db2  # noqa: E402
from paths import OUT, WORK  # noqa: E402

# retail race -> 3.3.5 race drawn as (RealmRaces.h), the forms with their own retail race
BODIES = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10, 11: 11, 22: 1, 23: 1, 25: 1, 26: 2, 27: 10,
          28: 6, 29: 10, 30: 11, 31: 8, 32: 1, 34: 3, 35: 7, 36: 2, 37: 7, 52: 4, 70: 10, 75: 4, 76: 10, 84: 3, 85: 3,
          86: 4, 91: 8, 95: 10, 96: 10}
PREFIX = {1: "Hu", 2: "Or", 3: "Dw", 4: "Ni", 5: "Sc", 6: "Ta", 7: "Gn", 8: "Tr", 9: "Go", 10: "Be", 11: "Dr"}
SEXES = ("M", "F")
HELM_RACES_H = os.environ.get("BB_HELM_RACES", r"E:\Bronzebeard\wt\coa64-p4\WoW\Source\Retail\Bodies\HelmRaces.h")
# inventory type -> (slot name, component item slot (AllowedTransmogSlots bit), attachment points needed)
SLOTS = {1: ("head", 0, [11]), 3: ("shoulder", 1, [5, 6]), 4: ("shirt", 2, []), 5: ("chest", 3, []),
         20: ("robe", 3, []), 6: ("waist", 4, []), 7: ("legs", 5, []), 8: ("feet", 6, []), 9: ("wrist", 7, []),
         10: ("hands", 8, []), 16: ("back", 9, []), 19: ("tabard", 10, []), 13: ("1h", -1, [1]), 21: ("main hand", -1, [1]),
         17: ("2h", -1, [1]), 22: ("off hand", -1, [2]), 14: ("shield", -1, [0]), 23: ("held", -1, [2]), 15: ("ranged", -1, [2]),
         26: ("ranged right", -1, [1])}
WEAPON_FOLDER = {13: "Weapon", 21: "Weapon", 17: "Weapon", 22: "Weapon", 23: "Weapon", 15: "Weapon", 26: "Weapon", 14: "Shield"}
SECTION_FOLDERS = ["ArmUpperTexture", "ArmLowerTexture", "HandTexture", "TorsoUpperTexture", "TorsoLowerTexture",
                   "LegUpperTexture", "LegLowerTexture", "FootTexture"]


class Files:
    """Name lookups over the archives the client reads (coa64's order), names lowercased."""

    def __init__(self):
        self.archives = retail_items.client_archives(listfile=False)
        self.cache = {}

    def read(self, name):
        key = name.lower().replace("/", "\\")
        if key not in self.cache:
            data = None
            for a in self.archives:
                data = a.read(name)
                if data is not None:
                    break
            self.cache[key] = data
        return self.cache[key]

    def exists(self, name):
        return self.read(name) is not None


def bounds(data):
    if not data:
        return None
    block = data
    if data[:4] == b"MD21":
        block = data[8:8 + struct.unpack_from("<I", data, 4)[0]]
    if block[:4] != b"MD20":
        return None
    n, o = struct.unpack_from("<II", block, 0x3C)
    if not n:
        return "EMPTY"
    # the header's box (0xA0), as the client measures it: a rigged model's rest-pose vertices aren't where it draws
    box = struct.unpack_from("<6f", block, 0xA0)
    if any(box):
        lo, hi = list(box[:3]), list(box[3:])
    else:
        pts = [struct.unpack_from("<3f", block, o + 48 * i) for i in range(n)]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
    centre = [(hi[k] + lo[k]) / 2 for k in range(3)]
    half = 0.5 * sum((hi[k] - lo[k]) ** 2 for k in range(3)) ** 0.5
    off = sum(c * c for c in centre) ** 0.5
    return "FLOATING" if off > half * 1.05 else "OK"


def attachment_ids(files, t, race, sex, forever):
    """The body's skeleton's attachment ids."""
    links = forever["ChrRaceXChrModel"] if race in (95, 96) else t["ChrRaceXChrModel"]
    models = forever["ChrModel"] if race in (95, 96) else t["ChrModel"]
    cdi = forever["CreatureDisplayInfo"] if race in (95, 96) else t["CreatureDisplayInfo"]
    cmd = forever["CreatureModelData"] if race in (95, 96) else t["CreatureModelData"]
    chr_model = next((r["ChrModelID"] for r in links if r["ChrRacesID"] == race and r["Sex"] == sex), None)
    cm = models.get(chr_model) if chr_model else None
    d = cdi.get(cm["DisplayID"]) if cm else None
    m = cmd.get(d["ModelID"]) if d else None
    if not m:
        return set(), None
    data = files.read("FileData\\%d.m2" % m["FileDataID"])
    if not data or data[:4] != b"MD21":
        return set(), m["FileDataID"]
    at, skid = 0, None
    while at + 8 <= len(data):
        tag, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        if tag == b"SKID":
            skid = struct.unpack_from("<I", data, at + 8)[0]
        at += 8 + size
    skel = files.read("FileData\\%d.skel" % skid) if skid else None
    ids = set()
    at = 0
    while skel and at + 8 <= len(skel):
        tag, size = skel[at:at + 4], struct.unpack_from("<I", skel, at + 4)[0]
        if tag == b"SKA1":
            n, o = struct.unpack_from("<II", skel, at + 8)
            ids = {struct.unpack_from("<I", skel, at + 8 + o + 40 * i)[0] for i in range(n)}
        at += 8 + size
    return ids, m["FileDataID"]


class Picker:
    """PickFor / PickFile of ItemDisplays.cpp over retail's component tables."""

    def __init__(self, t, forever):
        self.models = {r["ID"]: r for r in t["ComponentModelFileData"]}
        self.textures = {r["ID"]: r for r in t["ComponentTextureFileData"]}
        self.races = {r["ID"]: r for r in t["ChrRaces"]}
        for rid in (95, 96):
            self.races[rid] = forever["ChrRaces"][rid]

    @staticmethod
    def pick_for(files, table, race, sex, cls, position):
        best, best_rank = 0, None
        for f in files:
            row = table.get(f)
            if row is None:
                rank = (3, 3, 3, 3)
            else:
                if row.get("ClassID", 0) and row["ClassID"] != cls:
                    continue
                if row["RaceID"] and row["RaceID"] != race:
                    continue
                g = row["GenderIndex"]
                if sex in (0, 1) and g not in (sex, 2, 3):
                    continue
                pos = row.get("PositionIndex", -1)
                if position >= 0 and pos not in (-1, position):
                    continue
                rank = (0 if row.get("ClassID") else 1, 0 if row["RaceID"] else 1, 0 if g == sex else 1,
                        0 if position >= 0 and pos == position else 1)
            if best_rank is None or rank <= best_rank:
                best, best_rank = f, rank
        return best

    def pick(self, files, texture, race, sex, cls, position):
        table = self.textures if texture else self.models
        f = self.pick_for(files, table, race, sex, cls, position)
        rec = self.races.get(race) if not f else None
        guard = 0
        while rec and guard < 16:
            guard += 1
            if texture:
                nxt = rec["MaleTextureFallbackRaceID"] if sex == 0 else rec["FemaleTextureFallbackRaceID"]
                nsex = rec["MaleTextureFallbackSex"] if sex == 0 else rec["FemaleTextureFallbackSex"]
            else:
                nxt = rec["MaleModelFallbackRaceID"] if sex == 0 else rec["FemaleModelFallbackRaceID"]
                nsex = rec["MaleModelFallbackSex"] if sex == 0 else rec["FemaleModelFallbackSex"]
            if not nxt:
                return 0
            sex = nsex if nsex in (0, 1) else sex
            f = self.pick_for(files, table, nxt, sex, cls, position)
            if f:
                return f
            rec = self.races.get(nxt)
        return f


def hangs(inv, piece):
    """A piece hung on one attachment point: its bounds about that point say whether it floats."""
    return (inv == 1 and piece == "model0") or inv == 3 or inv in WEAPON_FOLDER


def text(dbc, i, col):
    """A string field; offset 0 is empty (the merged table's block does not begin with one: the Eclipse port's rows)."""
    return dbc.str(i, col) if dbc.u32(i, col) else ""


def helm_races():
    text = open(HELM_RACES_H, encoding="utf-8").read()
    return {(int(a), int(b)): int(c) for a, b, c in re.findall(r"\{ (\d+), (\d+), (\d+)[,} ]", text) if int(a)}


def main():
    per_slot = int(sys.argv[sys.argv.index("--per-slot") + 1]) if "--per-slot" in sys.argv else 12
    random.seed(46)
    t = retail_db2.Tables()
    forever = {n: forever_db2.table(n) for n in ("ChrRaces", "ChrRaceXChrModel", "ChrModel", "CreatureDisplayInfo",
                                                    "CreatureModelData")}

    class FT:  # Forever's table with retail_db2's interface
        def __init__(self, rows):
            self.rows = rows

        def __iter__(self):
            return iter(self.rows.values())

        def get(self, k):
            return self.rows.get(k)
    forever = {k: (FT(v) if k != "ChrRaces" else v) for k, v in forever.items()}
    files = Files()
    picker = Picker(t, forever)
    index = retail_items.build_index(t)
    content = json.load(open(os.path.join(WORK, "retail_items_classic_content.json"), encoding="utf-8"))
    raw = bytes.fromhex(content["tables"]["ItemDisplayLinkClassic"])
    links = dict(struct.unpack_from("<2I", raw, 20 + 8 * k) for k in range(struct.unpack_from("<I", raw, 4)[0]))
    eclipse = {int(k) for k in content.get("eclipse_links", {})}
    by_art = {int(k) for k in content.get("content_links", {})}
    model_links = {}
    ml_path = os.path.join(WORK, "classic_model_links.json")
    if os.path.exists(ml_path):
        for d, k, r in json.load(open(ml_path, encoding="utf-8"))["rows"]:
            model_links[(d, k)] = r
    resource_files = collections.defaultdict(list)
    for r in t["ModelFileData"]:
        resource_files[r["ModelResourcesID"]].append(r["FileDataID"])
    allowed = {}
    for r in t["ChrRaceXChrModel"]:
        allowed[(r["ChrRacesID"], r["Sex"])] = r["AllowedTransmogSlots"]
    for r in forever["ChrRaceXChrModel"]:
        if r["ChrRacesID"] in (95, 96):
            allowed[(r["ChrRacesID"], r["Sex"])] = r["AllowedTransmogSlots"]
    helms = helm_races()
    if os.environ.get("BB_SWEEP_BEFORE") == "1":
        # as the client resolved before phase 4: no Eclipse-id links, no model-name links, helms by drawn-as race
        links = {d: r for d, r in links.items() if d not in eclipse}
        model_links, helms = {}, {}

    dbc = retail_items.game_table("ItemDisplayInfo")
    didx = dbc.index()
    items = retail_items.game_table("Item")
    by_slot = collections.defaultdict(set)
    for _, i in items.index().items():
        inv, d = items.u32(i, 6), items.u32(i, 5)
        if inv in SLOTS and d in didx:
            by_slot[inv].add(d)

    def kind(d):
        if d in links:
            return "eclipse" if d in eclipse else "art" if d in by_art else "item"
        if any((d, k) in model_links for k in (0, 1)):
            return "model-name"
        return "ascension"

    sample = []
    for inv, ds in sorted(by_slot.items()):
        groups = collections.defaultdict(list)
        for d in ds:
            groups[kind(d)].append(d)
        for k, group in sorted(groups.items()):
            group.sort()
            sample += [(inv, d, k) for d in random.sample(group, min(per_slot, len(group)))]

    rows = []
    attach_cache = {}
    for race, drawn in sorted(BODIES.items()):
        for sex in (0, 1):
            key = (race, sex)
            if key not in attach_cache:
                attach_cache[key] = attachment_ids(files, t, race, sex, forever)
            points, body_file = attach_cache[key]
            for inv, d, k in sample:
                name, bit, needs = SLOTS[inv]
                mask = allowed.get(key, 0)
                worn = bit < 0 or not mask or mask == 0xFFFFFFFF and False or (mask >> bit) & 1
                if bit >= 0 and mask and not (mask >> bit) & 1:
                    rows.append((race, sex, name, d, k, "-", "NONE", "the body wears no %s" % name))
                    continue
                missing_points = [p for p in needs if points and p not in points]
                if missing_points:
                    rows.append((race, sex, name, d, k, "-", "NOATTACH", "points %s" % missing_points))
                results = []
                i = didx[d]
                if d in links:
                    rd = t["ItemDisplayInfo"].get(links[d])
                    for mat in index["materials"].get(links[d], []):
                        f = picker.pick(index["textures"].get(mat, []), True, race, sex, 0, -1)
                        results.append(("section", f, "blp"))
                    for m in range(2):
                        res = rd["ModelResourcesID"][m] if rd else 0
                        if res:
                            pos = m if inv == 3 else -1
                            f = picker.pick(index["models"].get(res, []), False, race, sex, 0, pos)
                            results.append(("model%d" % m, f, "m2") if f else ("model%d" % m, None, "fallback"))
                    if not results:
                        results.append(("none", None, "no files"))
                else:
                    # the client reads model 0 only for helms and weapons, both for shoulders
                    for m in range(2 if inv == 3 else 1):
                        mname = text(dbc, i, 1 + m)
                        if not mname:
                            continue
                        stem = mname[:mname.rfind(".")] if "." in mname else mname
                        res = model_links.get((d, m))
                        if res and inv in (1, 3):
                            f = picker.pick(resource_files.get(res, []), False, race, sex, 0, m if inv == 3 else -1)
                            if f:
                                results.append(("model%d" % m, f, "m2"))
                                continue
                        if inv == 1:
                            hr = helms.get((race, sex), drawn)
                            path = "Item\\ObjectComponents\\Head\\%s_%s%s.m2" % (stem, PREFIX.get(hr, "Hu"), SEXES[sex])
                        elif inv == 3:
                            path = "Item\\ObjectComponents\\Shoulder\\%s.m2" % stem
                        elif inv in WEAPON_FOLDER:
                            path = "Item\\ObjectComponents\\%s\\%s.m2" % (WEAPON_FOLDER[inv], stem)
                        else:
                            continue
                        results.append(("model%d" % m, path, "path"))
                    for s_i, folder in enumerate(SECTION_FOLDERS):
                        tex = text(dbc, i, 15 + s_i)
                        if tex:
                            ok = any(files.exists("Item\\TextureComponents\\%s\\%s_%s.blp" % (folder, tex, suf)) for suf in ("U", "M", "F") if suf in ("U", SEXES[sex]))
                            results.append(("section", "Item\\TextureComponents\\%s\\%s" % (folder, tex), "ok" if ok else "missing"))
                for piece, f, how in results:
                    if how == "fallback":
                        verdict, note = "FALLBACK", "no retail file for this body: 3.3.5 file of the drawn-as race"
                        path = None
                    elif how == "no files":
                        verdict, note, path = "NONE", "the display has no files", None
                    elif how in ("ok", "missing"):
                        verdict, note, path = ("OK" if how == "ok" else "MISSING"), "", f
                    elif how == "path":
                        data = files.read(f)
                        verdict = "MISSING" if data is None else (bounds(data) or "BADMODEL")
                        note, path = "", f
                    else:
                        path = "FileData\\%d.%s" % (f, how) if f else None
                        if not f:
                            verdict, note = "NONE", "retail draws none for this body"
                        elif how == "m2":
                            data = files.read(path)
                            verdict, note = ("MISSING", "") if data is None else (bounds(data) or "BADMODEL", "")
                        else:
                            verdict, note = ("OK", "") if files.exists(path) else ("MISSING", "")
                    if verdict == "FLOATING" and not hangs(inv, piece):
                        verdict = "OK"  # skinned to the body's bones (a robe, a cape, a belt's), not hung on a point
                    rows.append((race, sex, name, d, k, piece, verdict, note if not path else path))
    os.makedirs(os.path.join(OUT, "phase4"), exist_ok=True)
    tag = "_before" if os.environ.get("BB_SWEEP_BEFORE") == "1" else ""
    out_csv = os.path.join(OUT, "phase4", "gear_sweep%s.csv" % tag)
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["retail_race", "sex", "slot", "display", "kind", "piece", "verdict", "detail"])
        w.writerows(rows)
    counts = collections.Counter(r[6] for r in rows)
    by = collections.Counter((r[6], r[4]) for r in rows if r[6] not in ("OK", "NONE"))
    lines = ["# Gear sweep (tools/retail-pipeline/tools/gear_sweep.py)", "",
             "%d bodies x %d displays: %d pieces checked" % (len(BODIES) * 2, len(sample), len(rows)), "",
             "| verdict | pieces |", "|---|---|"] + ["| %s | %d |" % kv for kv in sorted(counts.items())] + [
             "", "| not OK, by kind | pieces |", "|---|---|"] + ["| %s %s | %d |" % (a, b, c) for (a, b), c in sorted(by.items())]
    open(os.path.join(OUT, "phase4", "gear_sweep%s.md" % tag), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()

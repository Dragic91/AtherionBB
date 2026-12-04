"""Every playable body against what item models and looks ask of it, from retail's own files and tables.

  python tools/retail_body_audit.py          -> out/retail_body_audit.md

For every ChrModel a playable race draws (and its other form):
  * attachment points: which of the points items hang on the body's skeleton defines (its .skel's SKA1, walking SKPD to
    the parent, as M2Retail.cpp merges them; the model's own table when it names no skeleton), and each point's bone
    and offset, so a body's point can be compared with another's;
  * item files: for every head and shoulder display retail lists, the model file ComponentModelFileData picks for the
    body under the rule of ItemDisplays.cpp's PickFor / PickFile (retail's 0x10005f2a0, 0x10005f080, read from retail
    2026-10-28), and how many displays leave it none, by race and sex, and how many reach it through a fallback race;
  * empty canvases (ISSUES 15): each texture type a canvas of the body gives (ChrModelMaterial) with no layer in any
    choice's default, the geosets of the batches that sample it;
  * every item on every body: for every model resource of every retail display the realm has (ItemDisplayLink's displays
    through the ledger, `pipeline/ledger/item_displays.tsv`), the file the body picks, and whether it is packed.

Numbers only: nothing here says how retail draws them.
"""
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_files  # noqa: E402
from paths import OUT, ROOT  # noqa: E402

# 0 shield, 1 / 2 hands, 5 / 6 shoulders, 11 head, 26 .. 32 sheaths, 53 waist, 54 crossbow, 57 back, 70 / 71 upright
# shoulders (ItemDisplays.cpp AttachedPoint, WorldBodies.cpp, ISSUES 73)
POINTS = [0, 1, 2, 5, 6, 11, 26, 27, 28, 29, 30, 31, 32, 53, 54, 57, 70, 71]
SLOTS = {1: "head", 3: "shoulder"}


def m2chunks(fdid):
    data = retail_cdn.read(fdid)
    return dict(retail_files.chunks(data)) if data else {}


def skeleton_attachments(fdid, depth=0):
    """{point: (bone, x, y, z)} of a .skel, its parent's when it has no SKA1."""
    chunks = m2chunks(fdid)
    ska = chunks.get("SKA1")
    if ska is None:
        skpd = chunks.get("SKPD")
        parent = struct.unpack_from("<I", skpd, 8)[0] if skpd and len(skpd) >= 12 else 0
        return skeleton_attachments(parent, depth + 1) if parent and depth < 6 else {}
    return read_attachments(ska, 0)


def read_attachments(block, base):
    n, o, ln, lo = struct.unpack_from("<IIII", block, base)
    lookup = struct.unpack_from("<%dH" % ln, block, lo) if ln else ()
    out = {}
    for point, index in enumerate(lookup):
        if index < n:
            at = o + index * 40
            ident, bone = struct.unpack_from("<IH", block, at)
            x, y, z = struct.unpack_from("<fff", block, at + 8)
            out[point] = (bone, round(x, 3), round(y, 3), round(z, 3))
    return out


def body_attachments(fdid):
    chunks = m2chunks(fdid)
    skid = chunks.get("SKID")
    if skid:
        return skeleton_attachments(struct.unpack_from("<I", skid, 0)[0]), "skel"
    md = chunks.get("MD21")
    if md is None:
        return {}, "none"
    return read_attachments(md, 0xF0), "model"


def batches_by_type(fdid):
    """texture type -> geoset ids of the first skin's batches that sample it."""
    chunks = m2chunks(fdid)
    md = chunks.get("MD21")
    sfid = chunks.get("SFID", b"")
    if md is None or len(sfid) < 4:
        return {}
    n, o = struct.unpack_from("<II", md, 0x50)
    types = [struct.unpack_from("<I", md, o + i * 16)[0] for i in range(n)]
    cn, co = struct.unpack_from("<II", md, 0x80)
    combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
    skin = retail_cdn.read(struct.unpack_from("<I", sfid, 0)[0])
    sn, so = struct.unpack_from("<II", skin, 28)
    bn, bo = struct.unpack_from("<II", skin, 36)
    out = collections.defaultdict(set)
    for b in range(bn):
        fields = struct.unpack_from("<BbHHHHHHHHHHH", skin, bo + b * 24)
        section, count, combo = fields[3], fields[8], fields[9]
        geoset = struct.unpack_from("<H", skin, so + section * 48)[0] if section < sn else -1
        for k in range(count):
            if combo + k < len(combos) and combos[combo + k] < len(types):
                out[types[combos[combo + k]]].add(geoset)
    return out


class Picker:
    def __init__(self, t):
        self.component = {r["ID"]: r for r in t["ComponentModelFileData"]}
        self.races = {r["ID"]: r for r in t["ChrRaces"]}

    def pick_for(self, files, race, sex, position):
        best, rank_best = 0, 1 << 30
        for f in files:
            r = self.component.get(f)
            fsex = r["GenderIndex"] if r else 3
            fclass = r["ClassID"] if r else 0
            frace = r["RaceID"] if r else 0
            fpos = r["PositionIndex"] if r else -1
            sex_own = sex <= 1 and fsex == sex
            race_own = race and frace == race
            pos_own = position != -1 and fpos == position
            if (not sex_own and fsex < 2) or fclass or (not race_own and frace) or \
                    (not pos_own and position != -1 and fpos != -1):
                continue
            rank = 8 + (0 if race_own else 4) + (2 if sex_own else 0) + (0 if pos_own else 1)
            if rank <= rank_best:
                best, rank_best = f, rank
        return best

    def pick(self, files, race, sex, position):
        """(file, how many fallback steps)"""
        f = self.pick_for(files, race, sex, position)
        rec = None if f or not race else self.races.get(race)
        steps = 0
        for _ in range(16):
            if not rec:
                break
            steps += 1
            key = "Male" if sex == 0 else "Female"
            nxt, nsex = rec[key + "ModelFallbackRaceID"], rec[key + "ModelFallbackSex"]
            if not nxt:
                return 0, steps
            f = self.pick_for(files, nxt, nsex, position)
            if f:
                return f, steps
            rec = self.races.get(nxt)
        return f, steps


def main():
    t = retail_db2.Tables()
    races = {r["ID"]: r for r in t["ChrRaces"]}
    playable = {r["ID"] for r in races.values() if 0 <= r["PlayableRaceBit"] < 32}
    playable |= {races[r]["UnalteredVisualRaceID"] for r in list(playable) if races[r]["UnalteredVisualRaceID"] > 0}
    bodies = {}
    for link in t["ChrRaceXChrModel"]:
        if link["ChrRacesID"] in playable:
            bodies.setdefault(link["ChrModelID"], (link["ChrRacesID"], link["Sex"]))

    # displays by slot
    inventory = {r["ID"]: r.get("InventoryType") for r in t["Item"]}
    appearance = t["ItemAppearance"]
    displays = collections.defaultdict(set)
    for r in t["ItemModifiedAppearance"]:
        slot = SLOTS.get(inventory.get(r["ItemID"]))
        a = appearance.get(r["ItemAppearanceID"])
        if slot and a and a["ItemDisplayInfoID"]:
            displays[slot].add(a["ItemDisplayInfoID"])
    files = collections.defaultdict(list)
    for r in t["ModelFileData"]:
        files[r["ModelResourcesID"]].append(r["FileDataID"])
    info = t["ItemDisplayInfo"]
    resources = collections.defaultdict(set)
    for slot, ids in displays.items():
        for i in ids:
            d = info.get(i)
            if d:
                for k in (0, 1):
                    if d["ModelResourcesID"][k]:
                        resources[slot].add(d["ModelResourcesID"][k])

    picker = Picker(t)
    lines = ["# Retail bodies against items", "", "Written by `pipeline/tools/retail_body_audit.py` from retail's tables and files.", ""]
    rows, canvases = [], []
    layouts = collections.defaultdict(set)
    for m in t["ChrModelMaterial"]:
        layouts[m["CharComponentTextureLayoutsID"]].add(m["TextureType"])
    layered = collections.defaultdict(set)
    for m in t["ChrModelTextureLayer"]:
        layered[m["CharComponentTextureLayoutsID"]].add(m["TextureType"]) if "TextureType" in m else None

    reference = {}
    for model_id, (race, sex) in sorted(bodies.items()):
        chr_model = t["ChrModel"].get(model_id)
        display = t["CreatureDisplayInfo"].get(chr_model["DisplayID"]) if chr_model else None
        data = t["CreatureModelData"].get(display["ModelID"]) if display else None
        if not data or not data["FileDataID"]:
            continue
        name = "%s %s (%d)" % (races[race]["ClientFileString"], "MF"[sex], model_id)
        points, kind = body_attachments(data["FileDataID"])
        missing = [p for p in POINTS if p not in points]
        reference.setdefault(race, points)
        counts = {}
        for slot in ("head", "shoulder"):
            none = fallback = 0
            positions = (-1,) if slot == "head" else (0, 1)
            for resource in resources[slot]:
                for position in positions:
                    f, steps = picker.pick(files[resource], race, sex, position)
                    none += 0 if f else 1
                    fallback += 1 if f and steps else 0
            counts[slot] = (none, fallback, len(resources[slot]) * len(positions))
        rows.append((name, kind, len(points), missing, counts))
        by_type = batches_by_type(data["FileDataID"])
        layout = chr_model["CharComponentTextureLayoutID"]
        for ty in sorted(layouts[layout] - {1, 2}):
            if ty in by_type:
                canvases.append((name, ty, sorted(by_type[ty])))

    # every item on every body: the realm's displays, each resource's file for each body, packed or not
    from retail_item_sweep import held_files
    held = held_files()
    realm = set()
    with open(os.path.join(ROOT, "ledger", "item_displays.tsv"), encoding="utf-8") as f:
        for line in f:
            key = line.split("	")[0]
            if key.startswith("retail:"):
                realm.add(int(key.split(":")[1]))
    used = set()
    for i in realm:
        d = info.get(i)
        if d:
            used.update(r for r in d["ModelResourcesID"] if r)
    every = []
    for model_id, (race, sex) in sorted(bodies.items()):
        missing = none = 0
        example = None
        for resource in used:
            for position in (-1, 0, 1):
                f, _ = picker.pick(files[resource], race, sex, position)
                if not f:
                    none += 1 if position == -1 else 0
                elif "filedata" + chr(92) + "%d.m2" % f not in held:
                    missing += 1
                    example = example or f
        every.append("| %s %s (%d) | %d | %d | %s |" % (races[race]["ClientFileString"], "MF"[sex], model_id, none, missing, example or ""))
    lines += ["## Every realm item on every body", "", "%d displays, %d model resources. `no file`: the resource leaves the body none, retail draws nothing there." % (len(realm), len(used)), "",
              "| body | no file | picked, not packed | e.g. |", "|---|---:|---:|---|"] + every + [""]
    lines += ["## Points and item files", "",
              "`none`: resources whose files leave this body no model; `fallback`: reached only through a fallback race. Of",
              "%d head and %d shoulder resources (shoulders asked twice, a side each)." % (len(resources["head"]), len(resources["shoulder"])), "",
              "| body | points from | points | missing of the items' | head none | head fallback | shoulder none | shoulder fallback |",
              "|---|---|---:|---|---:|---:|---:|---:|"]
    for name, kind, count, missing, counts in rows:
        lines.append("| %s | %s | %d | %s | %d | %d | %d | %d |" % (name, kind, count, " ".join(map(str, missing)) or "-",
                     counts["head"][0], counts["head"][1], counts["shoulder"][0], counts["shoulder"][1]))
    lines += ["", "## Texture types a body's canvases give, the geosets that sample them", "",
              "| body | type | geosets |", "|---|---:|---|"]
    for name, ty, geosets in canvases:
        lines.append("| %s | %d | %s |" % (name, ty, " ".join(map(str, geosets))))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "retail_body_audit.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:80]))


if __name__ == "__main__":
    main()

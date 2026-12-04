"""Bronzebeard (D-046, phase 4): Ascension's limb points (55-63) for retail bodies, measured.

  python tools/limb_points.py [--write <LimbPoints.h>]

Ascension's split collection pieces (ItemDisplayInfoCollections.dbc) on points 55-63 are modelled in the 3.3.5 race's
body space and hang on a limb bone with no offset, so the bone carries them as it would skin them. Ascension's HD bodies
are built on retail's skeletons: the same bone-name CRCs and, for the same race, the same pivots. For each 3.3.5 race and
sex this reads the HD body's points 55-63: the bone's CRC and pivot, and a reference bone (its farthest child, else its
parent) that gives the limb's direction and length. A retail body finds the same CRCs in its own skeleton at run time
and carries the piece from the 3.3.5 race's rest pose onto its own (Retail/Bodies/LimbPoints.h). The report lists which
retail bodies (forms and Skyborne included) have every point's bones.
"""
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gear_sweep  # noqa: E402
import retail_db2  # noqa: E402
import forever_db2  # noqa: E402
from paths import OUT  # noqa: E402
from helm_fit import BODIES, CLASSIC  # noqa: E402

POINTS = range(55, 64)
FOLDER = {1: "Human", 2: "Orc", 3: "Dwarf", 4: "NightElf", 5: "Scourge", 6: "Tauren", 7: "Gnome", 8: "Troll",
          10: "BloodElf", 11: "Draenei"}


def bones_of(block, n, o):
    out = []
    for i in range(n):
        p = o + 88 * i
        key, _flags, parent, _sub, crc = struct.unpack_from("<iIhHI", block, p)
        out.append({"key": key, "parent": parent, "crc": crc, "pivot": struct.unpack_from("<3f", block, p + 76)})
    return out


def atts_of(block, n, o):
    return {struct.unpack_from("<I", block, o + 40 * i)[0]: (struct.unpack_from("<H", block, o + 40 * i + 4)[0],
            struct.unpack_from("<3f", block, o + 40 * i + 8)) for i in range(n)}


def chunks(data):
    at, out = 0, {}
    while data and at + 8 <= len(data):
        tag, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        out[tag] = data[at + 8:at + 8 + size]
        at += 8 + size
    return out


def classic_body(files, race, sex):
    name = FOLDER[race] + ("Female" if sex else "Male")
    data = files.read("Character\\%s\\%s\\%s.m2" % (FOLDER[race], "Female" if sex else "Male", name))
    if not data:
        return None
    if data[:4] == b"MD21":
        data = data[8:8 + struct.unpack_from("<I", data, 4)[0]]
    nb, ob = struct.unpack_from("<II", data, 0x2C)
    na, oa = struct.unpack_from("<II", data, 0xF0)
    return bones_of(data, nb, ob), atts_of(data, na, oa)


def retail_skeleton(files, fdid):
    c = chunks(files.read("FileData\\%d.m2" % fdid))
    if b"SKID" not in c:  # bones in the model itself
        block = c.get(b"MD21")
        if not block:
            return []
        n, o = struct.unpack_from("<II", block, 0x2C)
        return bones_of(block, n, o)
    skel = chunks(files.read("FileData\\%d.skel" % struct.unpack_from("<I", c[b"SKID"])[0]))
    if b"SKB1" not in skel and b"SKPD" in skel:
        skel = chunks(files.read("FileData\\%d.skel" % struct.unpack_from("<I", skel[b"SKPD"], 8)[0]))
    if b"SKB1" not in skel:
        return []
    n, o = struct.unpack_from("<II", skel[b"SKB1"], 0)
    return bones_of(skel[b"SKB1"], n, o)


def reference(bones, index):
    """The bone giving the limb's direction from `index`: its farthest child (0 without one)."""
    pivot = bones[index]["pivot"]
    kids = [j for j, b in enumerate(bones) if b["parent"] == index and b["crc"] and math.dist(b["pivot"], pivot) > 1e-3
            and any(abs(v) > 1e-4 for v in b["pivot"])]  # not a helper at the origin
    return max(kids, key=lambda j: math.dist(bones[j]["pivot"], pivot)) if kids else None


def keyed_parent(bones, index):
    """The nearest ancestor with a key bone id, the bone a body without the limb bone's name still has."""
    at = bones[index]["parent"]
    while 0 <= at < len(bones):
        if bones[at]["key"] >= 0:
            return at
        at = bones[at]["parent"]
    return None


def resolve(row, crcs, keys):
    """As the client does (LimbPoints.h): the anchor bone the body has (the bone, else its keyed ancestor) and a direction pair."""
    bone, ref, anc, key = row["bone"], row["ref"], row["anc"], row["key"]
    if bone in crcs:
        anchor = "bone"
    elif anc in crcs or key in keys:
        anchor = "anc"
    else:
        return None
    pairs = [("bone", "ref"), ("anc", "bone")] if anchor == "bone" else [("anc", "bone")]
    have = lambda n: (row[n] in crcs) or (n == "anc" and key in keys)
    for a, b in pairs:
        if row[a] and row[b] and have(a) and have(b):
            return anchor, (a, b)
    return anchor, None


def body_model(t, forever, race, sex):
    src = forever if race in (95, 96) else None
    links = src["ChrRaceXChrModel"].values() if src else t["ChrRaceXChrModel"]
    chr_model = next((r["ChrModelID"] for r in links if r["ChrRacesID"] == race and r["Sex"] == sex), None)
    get = (lambda n, k: src[n].get(k)) if src else (lambda n, k: t[n].get(k))
    cm = get("ChrModel", chr_model) if chr_model else None
    d = get("CreatureDisplayInfo", cm["DisplayID"]) if cm else None
    m = get("CreatureModelData", d["ModelID"]) if d else None
    return m["FileDataID"] if m else None


def main():
    files = gear_sweep.Files()
    t = retail_db2.Tables()
    forever = {n: forever_db2.table(n) for n in ("ChrRaceXChrModel", "ChrModel", "CreatureDisplayInfo", "CreatureModelData")}
    helms = gear_sweep.helm_races()  # (retail race, sex) -> the 3.3.5 race its pieces are drawn from
    rows, lines = [], ["# Limb points 55-63 on retail bodies (tools/retail-pipeline/tools/limb_points.py)", "",
                       "## 3.3.5 HD bodies: the point's bone, its reference child, its keyed ancestor", "",
                       "| race | sex | point | bone | pivot | ref | ancestor (key) | offset |", "|---|---|---|---|---|---|---|---|"]
    by_race = collections.defaultdict(dict)
    for race in FOLDER:
        for sex in (0, 1):
            body = classic_body(files, race, sex)
            if not body:
                lines.append("| %s | %d | | no HD body | | | | |" % (CLASSIC[race], sex))
                continue
            bones, atts = body
            for point in POINTS:
                if point not in atts:
                    continue
                bone, offset = atts[point]
                ref, anc = reference(bones, bone), keyed_parent(bones, bone)
                zero = (0.0, 0.0, 0.0)
                row = {"race": race, "sex": sex, "point": point, "bone": bones[bone]["crc"], "pivot": bones[bone]["pivot"],
                       "ref": bones[ref]["crc"] if ref is not None else 0, "refPivot": bones[ref]["pivot"] if ref is not None else zero,
                       "anc": bones[anc]["crc"] if anc is not None else 0, "key": bones[anc]["key"] if anc is not None else -1,
                       "ancPivot": bones[anc]["pivot"] if anc is not None else zero}
                rows.append(row)
                by_race[(race, sex)][point] = row
                lines.append("| %s | %d | %d | %08x | %s | %08x | %08x (%d) | %s |" % (
                    CLASSIC[race], sex, point, row["bone"], " ".join("%.3f" % v for v in row["pivot"]), row["ref"], row["anc"],
                    row["key"], " ".join("%.3f" % v for v in offset)))
    lines += ["", "## Retail bodies: each point's anchor (bone, else keyed ancestor) and direction pair", "",
              "| retail race | sex | from 3.3.5 | model | anchored | by bone | turned | missing |", "|---|---|---|---|---|---|---|---|"]
    for race in sorted(set(BODIES) | set(FOLDER)):
        for sex in (0, 1):
            source = race if race in FOLDER else helms.get((race, sex), 11)  # no helm row (Dracthyr): Draenei, as the client
            fdid = body_model(t, forever, race, sex)
            skeleton = retail_skeleton(files, fdid) if fdid else []
            crcs, keys = {b["crc"] for b in skeleton}, {b["key"] for b in skeleton if b["key"] >= 0}
            got = {p: resolve(by_race[(source, sex)][p], crcs, keys) for p in POINTS if p in by_race.get((source, sex), {})}
            anchored = [p for p, r in got.items() if r]
            lines.append("| %d | %d | %s | %s | %d/9 | %d | %d | %s |" % (
                race, sex, CLASSIC.get(source, "-"), fdid, len(anchored), sum(1 for p in anchored if got[p][0] == "bone"),
                sum(1 for p in anchored if got[p][1]), " ".join(str(p) for p in POINTS if p not in anchored)))
    os.makedirs(os.path.join(OUT, "phase4"), exist_ok=True)
    with open(os.path.join(OUT, "phase4", "limb_points.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if "--write" in sys.argv:
        path = sys.argv[sys.argv.index("--write") + 1]
        text = open(path, encoding="utf-8").read()
        start, end = text.index("// <limb-points>"), text.index("// </limb-points>")
        v = lambda x: "{ %.4ff, %.4ff, %.4ff }" % tuple(x)
        body = "// <limb-points>\ninline constexpr LimbPoint kLimbPoints[] = {\n" + "".join(
            "    { %d, %d, %d, 0x%08Xu, 0x%08Xu, 0x%08Xu, %d, %s, %s, %s },\n" % (
                r["race"], r["sex"], r["point"], r["bone"], r["ref"], r["anc"], r["key"], v(r["pivot"]), v(r["refPivot"]), v(r["ancPivot"]))
            for r in rows) + "};\n"
        open(path, "w", encoding="utf-8", newline="\n").write(text[:start] + body + text[end:])
        print("wrote %d rows into %s" % (len(rows), path))


if __name__ == "__main__":
    main()

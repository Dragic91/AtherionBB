"""Bronzebeard (D-046, phase 4): which 3.3.5 race's helm file fits each retail body best, measured.

  python tools/helm_fit.py [--write <HelmRaces.h>]

A helm with no retail file (Ascension's own art, ~600 displays after classic_model_links.py) is one 3.3.5 file per race,
<helm>_<prefix><sex>.m2, made around that race's head; a retail body 3.3.5 never had must wear one of them. Retail's
artists made every classic helm again for every race, each copy fitted to its race's head: those copies measure the
heads. For reference helms that retail has a file of for many races (ComponentModelFileData), each race and sex's
file is read and its vertices' extents (x forward, y side, z up) and centre, around the model's origin (the head
attachment it hangs on), measured. The misfit of 3.3.5 race R for body B is, averaged over the references both
have, the root of the summed squared log ratios of the three extents plus the distance of the centres over B's helm
size. Each body takes the classic race of least misfit (the same sex); the report lists every score. A body retail
gives no file of its own (Skyborne) takes its ChrRaces model fallback, as retail's renderer does.
"""
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
from paths import OUT, WORKSPACE  # noqa: E402

CLASSIC = {1: "Human", 2: "Orc", 3: "Dwarf", 4: "NightElf", 5: "Scourge", 6: "Tauren", 7: "Gnome", 8: "Troll",
           10: "BloodElf", 11: "Draenei"}
# every retail race a realm body is drawn as (RealmRaces.h), its forms (23 Gilnean human, 75/76 visage), Goblin 9
BODIES = [9, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 34, 35, 36, 37, 52, 70, 75, 76, 84, 85, 86, 91, 95, 96]
REFERENCES = 24
LISTFILE = os.path.join(WORKSPACE, "retail", "community-listfile.csv")


def vertices(data):
    block = data
    if data[:4] == b"MD21":
        size = struct.unpack_from("<I", data, 4)[0]
        block = data[8:8 + size]
    if block[:4] != b"MD20":
        return None
    n, o = struct.unpack_from("<II", block, 0x3C)
    if not n:
        return None
    return [struct.unpack_from("<3f", block, o + 48 * i) for i in range(n)]


def shape(data):
    pts = vertices(data)
    if not pts:
        return None
    lo = [min(p[k] for p in pts) for k in range(3)]
    hi = [max(p[k] for p in pts) for k in range(3)]
    return tuple(hi[k] - lo[k] for k in range(3)), tuple((hi[k] + lo[k]) / 2 for k in range(3))


def offset_scale(pair):
    """How retail's copies of the same helms differ between the body (b) and the 3.3.5 race (c): the mean shift of
    their centres and the geometric mean of their extents' ratios. A 3.3.5 helm of race c, moved and scaled by it,
    sits as retail's own copy for the body would."""
    n = len(pair)
    logs = [math.log(max(b[0][k], 1e-3) / max(c[0][k], 1e-3)) for b, c in pair for k in range(3)]
    scale = math.exp(sum(logs) / len(logs))
    shift = [sum(b[1][k] - scale * c[1][k] for b, c in pair) / n for k in range(3)]
    return (shift[0], shift[1], shift[2], scale)


PREFIX = {1: "Hu", 2: "Or", 3: "Dw", 4: "Ni", 5: "Sc", 6: "Ta", 7: "Gn", 8: "Tr", 10: "Be", 11: "Dr"}


def classic_fits(limit=40):
    """Retail remade the 3.3.5 races' helms for their new bodies, whose head point sits elsewhere: for each 3.3.5
    race and sex, how retail's copy of a helm differs from the 3.3.5 file of the same name in the client's archives
    (offset_scale over up to `limit` helms both have). A 3.3.5 helm on a retail body is moved by it first."""
    import re
    import gear_sweep
    files = gear_sweep.Files()
    names = {}
    pattern = re.compile(r"item/objectcomponents/head/(helm_[a-z0-9_]+?)_(hu|or|dw|ni|sc|ta|gn|tr|be|dr)([mf])\.m2$")
    with open(LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, path = line.rstrip("\n").partition(";")
            m = pattern.match(path)
            if m:
                names[(m.group(1), m.group(2).capitalize(), m.group(3))] = int(fdid)
    stems = collections.Counter(k[0] for k in names)
    fits = {}
    for race, prefix in PREFIX.items():
        for sex, letter in ((0, "m"), (1, "f")):
            pair = []
            for stem, _ in stems.most_common():
                fdid = names.get((stem, prefix, letter))
                if not fdid:
                    continue
                classic = files.read("Item\\ObjectComponents\\Head\\%s_%s%s.m2" % (stem, prefix, letter.upper()))
                if not classic:
                    continue
                try:
                    b, c = shape(retail_cdn.read(fdid)), shape(classic)
                except Exception:  # noqa: BLE001
                    continue
                if b and c:
                    pair.append((b, c))
                if len(pair) >= limit:
                    break
            fits[(race, sex)] = offset_scale(pair) if pair else (0.0, 0.0, 0.0, 1.0)
    return fits


def compose(first, then):
    """p -> then(first(p)) for (dx, dy, dz, scale) fits: p * s1 * s2 + t1 * s2 + t2."""
    s = first[3] * then[3]
    return tuple(first[k] * then[3] + then[k] for k in range(3)) + (s,)


def misfit(b, c):
    (eb, cb), (ec, cc) = b, c
    size = sum(math.log(max(eb[k], 1e-3) / max(ec[k], 1e-3)) ** 2 for k in range(3))
    scale = max(sum(eb) / 3, 1e-3)
    return math.sqrt(size) + math.sqrt(sum((cb[k] - cc[k]) ** 2 for k in range(3))) / scale


def head_files():
    out = set()
    with open(LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, path = line.rstrip("\n").partition(";")
            if path.lower().startswith("item/objectcomponents/head/") and path.lower().endswith(".m2"):
                out.add(int(fdid))
    return out


def main():
    t = retail_db2.Tables()
    heads = head_files()
    resource_of = {r["FileDataID"]: r["ModelResourcesID"] for r in t["ModelFileData"]}
    files = collections.defaultdict(dict)  # resource -> {(race, sex): fdid}
    for r in t["ComponentModelFileData"]:
        fdid = r["ID"]
        if fdid in heads and fdid in resource_of and r["RaceID"] and r["GenderIndex"] in (0, 1):
            files[resource_of[fdid]][(r["RaceID"], r["GenderIndex"])] = fdid
    wanted = set((r, s) for r in list(CLASSIC) + BODIES for s in (0, 1))
    refs = sorted(files, key=lambda res: -len(wanted & set(files[res])))[:REFERENCES]
    shapes = {}
    for res in refs:
        for key, fdid in files[res].items():
            if key in wanted:
                try:
                    shapes[(res, key)] = shape(retail_cdn.read(fdid))
                except Exception:  # noqa: BLE001
                    shapes[(res, key)] = None
    races = {r["ID"]: r for r in t["ChrRaces"]}
    lines = ["# Helm fit: the 3.3.5 race whose helm file each retail body wears (tools/retail-pipeline/tools/helm_fit.py)", "",
             "References: %d helm resources retail made for the most races; misfit 0 is the same head." % len(refs), "",
             "| retail race | sex | refs | best 3.3.5 | misfit | runner-up | every score |", "|---|---|---|---|---|---|---|"]
    rows = []
    pending = []
    # Skyborne's rows are Forever's (merged into the client's tables by forever_merge.py)
    import forever_db2
    for rid, rec in forever_db2.table("ChrRaces").items():
        if rid in (95, 96):
            races[rid] = rec
    for race in BODIES:
        for sex in (0, 1):
            scores = []
            used = 0
            for classic in CLASSIC:
                pair = [(shapes.get((res, (race, sex))), shapes.get((res, (classic, sex)))) for res in refs]
                pair = [(b, c) for b, c in pair if b and c]
                if pair:
                    used = max(used, len(pair))
                    scores.append((sum(misfit(b, c) for b, c in pair) / len(pair), classic))
            if not scores:
                pending.append((race, sex))
                continue
            scores.sort()
            best, runner = scores[0], scores[1] if len(scores) > 1 else (0.0, 0)
            pair = [(shapes.get((res, (race, sex))), shapes.get((res, (best[1], sex)))) for res in refs]
            pair = [(b, c) for b, c in pair if b and c]
            rows.append((race, sex, best[1]) + offset_scale(pair))
            lines.append("| %d | %d | %d | %s | %.3f | %s %.3f | %s |" % (
                race, sex, used, CLASSIC[best[1]], best[0], CLASSIC.get(runner[1], ""), runner[0],
                " ".join("%s:%.2f" % (CLASSIC[c][:2], v) for v, c in scores)))
    # a body retail made no helm files for wears its ChrRaces model fallback's, followed to a measured or classic race
    chosen = {(r[0], r[1]): r[2] for r in rows}
    measured = {(r[0], r[1]): r[3:] for r in rows}
    for race, sex in pending:
        seen, cur, cur_sex = [], race, sex
        result = 0
        fit = (0.0, 0.0, 0.0, 1.0)
        while cur and (cur, cur_sex) not in seen and len(seen) < 8:
            seen.append((cur, cur_sex))
            if cur in CLASSIC:
                result = cur
                break
            if (cur, cur_sex) in chosen:
                result = chosen[(cur, cur_sex)]
                fit = measured[(cur, cur_sex)]  # the measured race's own shift and scale, as retail's fallback draws its files
                break
            rec = races.get(cur)
            if not rec:
                break
            nxt = rec["MaleModelFallbackRaceID"] if cur_sex == 0 else rec["FemaleModelFallbackRaceID"]
            nxt_sex = rec["MaleModelFallbackSex"] if cur_sex == 0 else rec["FemaleModelFallbackSex"]
            cur, cur_sex = nxt, (nxt_sex if nxt_sex in (0, 1) else cur_sex)
        path = " -> ".join("%d/%d" % k for k in seen)
        lines.append("| %d | %d | 0 | %s | | | no retail helm files: fallback %s |" % (race, sex, CLASSIC.get(result, "none (wears no helm)"), path))
        if result:
            rows.append((race, sex, result) + tuple(fit))
            chosen[(race, sex)] = result
            measured[(race, sex)] = tuple(fit)
    # a 3.3.5 file is first moved to where retail's copy of it sits for its own race, then to the body
    fits = classic_fits()
    rows = [(r[0], r[1], r[2]) + compose(fits[(r[2], r[1])], r[3:]) for r in rows]
    lines += ["", "3.3.5 file -> retail's copy, per 3.3.5 race (the retail body of that race wears it so):", "",
              "| race | sex | dx | dy | dz | scale |", "|---|---|---|---|---|---|"]
    for (race, sex), fit in sorted(fits.items()):
        rows.append((race, sex, race) + fit)
        lines.append("| %s | %d | %.3f | %.3f | %.3f | %.3f |" % ((CLASSIC[race], sex) + fit))
    os.makedirs(os.path.join(OUT, "phase4"), exist_ok=True)
    with open(os.path.join(OUT, "phase4", "helm_fit.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if "--write" in sys.argv:
        path = sys.argv[sys.argv.index("--write") + 1]
        text = open(path, encoding="utf-8").read()
        start, end = text.index("// <helm-races>"), text.index("// </helm-races>")
        body = "// <helm-races>\ninline constexpr HelmRace kHelmRaces[] = {\n" + "".join(
            "    { %d, %d, %d, %.4ff, %.4ff, %.4ff, %.4ff },\n" % r for r in rows) + "};\n"
        open(path, "w", encoding="utf-8", newline="\n").write(text[:start] + body + text[end:])
        print("wrote %d rows into %s" % (len(rows), path))


if __name__ == "__main__":
    main()

"""Which retail files' emitters take their z source from EXP2, what its value is, what the old track says, and how far the two differ. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_zsource_walk.py [--spell-models] [--limit N] [--out file.json]

Retail, 0x1010c2810: with an EXP2 chunk (shared +0x260) the generator's +52 is the entry's first float, and the emitter's +752 points at the entry; 0x1010da030 writes the track's value to +52 per frame only
when +752 is empty. M2's old z source track at particle +0xF0 is 255 in files with EXP2 (the exporter's filler): read as a z source it makes each particle's velocity (position - (0,0,255)) normalised: straight
along the model's -Z for a positive speed and +Z for a negative one.

Reach: the realm's spells' attach and missile models (retail_spell_walk's table, through spell_effect_walk's reach), read from the CDN cache.
"""
import argparse
import collections
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retail_cdn  # noqa: E402


def chunks(data):
    out = {}
    at = 0
    while at + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, at)
        at += 8
        if at + size > len(data):
            break
        out[tag.decode("latin-1")] = data[at:at + size]
        at += size
    return out


def first_key(md, at):
    """The first key of the first sequence of an M2Track<float>; None when it has none"""
    _, _, _, _, vn, vo = struct.unpack_from("<HhIIII", md, at)
    for s in range(vn):
        if vo + s * 8 + 8 > len(md):
            return None
        n, o = struct.unpack_from("<II", md, vo + s * 8)
        if n and o + 4 <= len(md):
            return struct.unpack_from("<f", md, o)[0]
    return None


def read_file(data):
    """[(emitter, flags, type, speed, old track, EXP2's or None)] of a retail file"""
    if data[:4] != b"MD21":
        return None
    c = chunks(data)
    md = c.get("MD21")
    if not md:
        return None
    count, offset = struct.unpack_from("<II", md, 0x128)
    if offset + count * 492 > len(md):
        return None
    exp2 = c.get("EXP2")
    table = None
    if exp2 and len(exp2) >= 8:
        n, o = struct.unpack_from("<II", exp2, 0)
        table = (n, o)
    out = []
    for i in range(count):
        at = offset + i * 492
        flags = struct.unpack_from("<I", md, at + 4)[0]
        kind = md[at + 0x29]
        track = first_key(md, at + 0xF0)
        speed = first_key(md, at + 0x34)
        own, more = None, None
        if table:
            if i >= table[0]:
                more = "past"
            elif table[1] + i * 28 + 28 > len(exp2):
                more = "cut"
            else:
                own = struct.unpack_from("<f", exp2, table[1] + i * 28)[0]
                more = struct.unpack_from("<2f", exp2, table[1] + i * 28 + 4)
        out.append((i, flags, kind, speed, track, own, more))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", type=int, default=None)
    ap.add_argument("--out")
    ap.add_argument("--mutate", action="store_true", help="read the old track as EXP2's: the walk must then read no fault")
    args = ap.parse_args()
    files = args.files
    if not files:
        # the models the realm's spells reach, as LR37's walk finds them: kits, missiles, GPID and RPID children, the class previews
        import spell_flat_walk
        models = spell_flat_walk.reach()[0]
        files = sorted(fid for fid, where in models.items() if "spell" in where)
        print("models reached by a realm spell:", len(files))
    tally = collections.Counter()
    examples = collections.defaultdict(list)
    per_file = {}
    missing = 0
    for fid in files:
        try:
            data = retail_cdn.read(fid, lenient=True)
        except Exception:
            data = None
        if not data:
            missing += 1
            continue
        rows = read_file(data)
        if rows is None:
            tally["not MD21 or bad"] += 1
            continue
        tally["files"] += 1
        wrong = 0
        for i, flags, kind, speed, track, own, more in rows:
            tally["emitters"] += 1
            if more in ("past", "cut"):
                # the chunk is there, the entry is not: retail reads past its array here (0x1010c2810 tests only the chunk)
                tally["EXP2 chunk, entry %s" % more] += 1
                continue
            if own is None:
                tally["no EXP2 entry"] += 1
                continue
            # the entry's other fields, each against what retail's code reads them as (0x101195a60: the colour's and alpha's multipliers)
            for label, value in zip(("colorMult", "alphaMult"), more):
                tally["%s %s" % (label, "1" if value == 1.0 else "0" if value == 0.0 else "255" if value == 255.0 else "negative" if value < 0 else "other")] += 1
                if value not in (0.0, 1.0) and len(examples[label]) < 10:
                    examples[label].append((fid, i, round(value, 3)))
            tally["EXP2 entry"] += 1
            old = own if args.mutate else track
            old = 0.0 if old is None else old
            if abs(old - own) < 0.001:
                tally["same"] += 1
                continue
            tally["old track differs"] += 1
            wrong += 1
            tally["old track %s" % (("255" if old == 255 else "other"))] += 1
            if speed is not None and speed < 0:
                tally["negative speed: rose"] += 1
            elif speed:
                tally["positive speed: fell"] += 1
            if own != 0:
                tally["EXP2 not zero"] += 1
                if len(examples["own"]) < 12:
                    examples["own"].append((fid, i, own, old))
        if wrong:
            tally["files with a wrong emitter"] += 1
            per_file[fid] = wrong
    tally["no file in the cache"] = missing
    for k, v in sorted(tally.items()):
        print("%-32s %d" % (k, v))
    print(examples["own"])
    print("colorMult", examples["colorMult"])
    print("alphaMult", examples["alphaMult"])
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump({"tally": tally, "files": per_file}, f)
    if not tally["files"]:
        print("read nothing: a failure")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Retail files' compressed gravity keys that two sequences or two emitters share. docs/ledger/LR44.md.

  python -I pipeline/tools/spell_gravity_walk.py [--files id ...]

Retail decodes a key at each read (0x1011088f0). Our load decoded each sequence's keys in place (Model2/Retail/M2Retail.cpp, Particles): where an exporter's sequences share one array, its second pass read the first's float as a compressed key. Far Sight's Hold: key 0xffcf0000, 2.08 down, became particles at 187 yards in a second, upward.
Counts each emitter of flag 0x800000: its keys; arrays seen before in the file, and of those any not zero: each is a wrong emitter on the old code. Exits 2 when it reads no file.
"""
import argparse
import collections
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retail_cdn  # noqa: E402
from spell_zsource_walk import chunks  # noqa: E402


def decode(raw):
    """(x, y, z) of a compressed key as 0x1011088f0 reads it"""
    x, y, m = struct.unpack("<bbh", raw)
    gx, gy = x * 0.0078125, y * 0.0078125
    gz = math.sqrt(max(0.0, 1.0 - gx * gx - gy * gy))
    magnitude = m * 0.042385526
    if magnitude < 0:
        gz, magnitude = -gz, -magnitude
    return gx * magnitude, gy * magnitude, gz * magnitude


def twice(raw):
    """What the old code's second pass made of a key: the first pass's scalar, read as a key"""
    z = decode(raw)[2]
    return decode(struct.pack("<f", -z))


def read_file(data):
    """[(emitter, keys, shared arrays, worst size of the double read)] of a retail file's compressed emitters"""
    md = chunks(data).get("MD21") if data[:4] == b"MD21" else data
    if not md:
        return None
    count, offset = struct.unpack_from("<II", md, 0x128)
    if offset + count * 492 > len(md):
        return None
    seen = set()
    out = []
    for i in range(count):
        at = offset + i * 492
        flags = struct.unpack_from("<I", md, at + 4)[0]
        if not flags & 0x800000:
            continue
        kind, _global, _tn, _to, vn, vo = struct.unpack_from("<HhIIII", md, at + 0x84)
        stride = 12 if kind >= 2 else 4
        keys, shared, worst = 0, 0, 0.0
        for s in range(min(vn, 4096)):
            if vo + s * 8 + 8 > len(md):
                break
            n, o = struct.unpack_from("<II", md, vo + s * 8)
            if not n or o + n * stride > len(md):
                continue
            keys += n
            if o in seen:
                raws = [md[o + k * stride:o + k * stride + 4] for k in range(n)]
                if any(r != b"\0\0\0\0" for r in raws):
                    shared += 1
                    worst = max(worst, max(max(map(abs, twice(r))) for r in raws))
            seen.add(o)
        out.append((i, keys, shared, worst))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", nargs="*", type=int, default=None)
    args = ap.parse_args()
    files = args.files
    if not files:
        import spell_flat_walk
        models = spell_flat_walk.reach()[0]
        files = sorted(fid for fid, where in models.items() if "spell" in where)
        print("models reached by a realm spell:", len(files))
    tally = collections.Counter()
    bad = []
    for fid in files:
        try:
            data = retail_cdn.read(fid, lenient=True)
        except Exception:
            data = None
        rows = read_file(data) if data else None
        if rows is None:
            tally["no file or not read"] += 1
            continue
        tally["files"] += 1
        wrong = 0
        for i, keys, shared, worst in rows:
            tally["emitters of compressed gravity"] += 1
            tally["keys"] += keys
            if shared:
                tally["emitters with a shared array, not zero"] += 1
                wrong += 1
                bad.append((round(worst, 1), fid, i, shared))
        if wrong:
            tally["files with one"] += 1
    if not tally["files"]:
        print("read nothing: a failure")
        return 2
    for k, v in sorted(tally.items()):
        print("%-40s %d" % (k, v))
    bad.sort(reverse=True)
    print("worst size of the double read, file, emitter, arrays:", bad[:20])
    return 0


if __name__ == "__main__":
    sys.exit(main())

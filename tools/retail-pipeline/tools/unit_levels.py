"""What lighter levels a unit's model holds, from the client's own archives (docs/ledger/LR40.md): for each file, each skin of its SFID past the profiles, its batches, sections and triangles.

  python -I tools/unit_levels.py FileData\\123.m2 [...]          or a file of names, one a line, with @path
  python -I tools/unit_levels.py --mutate                        a check that can fail: a walk of a made file against known counts, and wrong counts must fail

Only reads. Retail's rule for a unit is 0x1013F6A10: level (distance - entityLodOffset) / (radius x entityLodDist x the view's scale), at most 7, at most what the file holds; an attachment takes its parent's.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def chunks(data):
    at = 0
    while at + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, at)
        yield tag, data[at + 8:at + 8 + size]
        at += 8 + size


def skin_counts(skin):
    if skin[:4] != b"SKIN" or len(skin) < 48:
        return None
    indices = struct.unpack_from("<I", skin, 12)[0]
    sections = struct.unpack_from("<I", skin, 28)[0]
    batches = struct.unpack_from("<I", skin, 36)[0]
    return batches, sections, indices // 3


def levels_of(data, read):
    """[(batches, sections, triangles)] for each skin of the file's SFID, and its LDV1 level count, profile count"""
    sfid = None
    ldv = 0
    profiles = 0
    for tag, body in chunks(data):
        if tag == b"SFID":
            sfid = body
        elif tag == b"LDV1" and len(body) >= 4:
            ldv = struct.unpack_from("<H", body, 2)[0]
        elif tag == b"MD21" and len(body) >= 0x48:
            profiles = struct.unpack_from("<I", body, 0x44)[0]
    if sfid is None:
        return None, ldv, profiles
    out = []
    for i in range(len(sfid) // 4):
        file_id = struct.unpack_from("<I", sfid, i * 4)[0]
        skin = read("FileData\\%u.skin" % file_id)
        out.append(skin_counts(skin) if skin else None)
    return out, ldv, profiles


def made_skin(batches, sections, triangles):
    return b"SKIN" + struct.pack("<IIIIIIII", 0, 0, triangles * 3, 0, 0, 0, sections, 0) + struct.pack("<III", batches, 0, 0)


def mutate():
    skin = made_skin(12, 7, 900)
    if skin_counts(skin) != (12, 7, 900):
        sys.exit("the reader reads a made skin wrongly: %s" % (skin_counts(skin),))
    if skin_counts(b"XKIN" + skin[4:]) is not None:
        sys.exit("a file not a skin was read")
    if skin_counts(made_skin(11, 7, 900)) == (12, 7, 900):
        sys.exit("a wrong count passed")
    data = b"MD21" + struct.pack("<I", 0x50) + b"\0" * 0x44 + struct.pack("<I", 1) + b"\0" * 8
    data += b"SFID" + struct.pack("<III", 8, 11, 22) + b"LDV1" + struct.pack("<IHH", 4, 0, 2)
    levels, ldv, profiles = levels_of(data, lambda name: {"FileData\\11.skin": made_skin(10, 5, 500), "FileData\\22.skin": made_skin(2, 1, 50)}.get(name))
    if levels != [(10, 5, 500), (2, 1, 50)] or ldv != 2 or profiles != 1:
        sys.exit("a made file read wrongly: %s %s %s" % (levels, ldv, profiles))
    print("made files read right; the wrong ones refused")


def main():
    args = sys.argv[1:]
    if "--mutate" in args:
        mutate()
        return
    from retail_npc_textures import Chain
    chain = Chain()
    names = []
    for a in args:
        if a.startswith("@"):
            names += [l.strip() for l in open(a[1:], encoding="utf8") if l.strip()]
        else:
            names.append(a)
    drop = []
    for name in sorted(set(names)):
        data = chain.read(name)
        if not data:
            print("%s: not in the archives" % name)
            continue
        levels, ldv, profiles = levels_of(data, chain.read)
        print("%s: LDV1 %d, profiles %d, skins %s" % (name, ldv, profiles, levels), flush=True)
        if levels and levels[0] and levels[-1]:
            drop.append((levels[0][0], levels[-1][0], levels[0][2], levels[-1][2]))
    if drop:
        n = len(drop)
        print("%d files with levels: batches first %.0f last %.0f; triangles first %.0f last %.0f (means; a whole skin, shown or not)" % (n, sum(d[0] for d in drop) / n, sum(d[1] for d in drop) / n, sum(d[2] for d in drop) / n, sum(d[3] for d in drop) / n))


if __name__ == "__main__":
    main()

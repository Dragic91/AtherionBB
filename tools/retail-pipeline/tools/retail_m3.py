"""Retail's M3 models: every chunk of a file, and who in retail's data names one (FIX_LIST F269, F374).

  python tools/retail_m3.py dump <FileDataID|path> ...   chunks of a .m3 or a .mtl3lib, as 0x1011289a0 walks them
  python tools/retail_m3.py census                       -> out/retail_m3_census.md, the pinned build
  python tools/retail_m3.py census --ptr                 -> out/retail_m3_census_ptr.md, PTR 12.1.7.70424, by layout hash
  python tools/retail_m3.py census --latest wow|wowt     -> the same over that product's current build, read from the patch server

The census reads every table of pipeline/retail/db2.tsv, every integer column, against every model and library the
listfile names and every file of the root the listfile does not name whose first bytes say M3DT or m3S2. Tables with no
layout are scanned raw. Sections and files under an unpublished key read as absent, as they do for the game until a
hotfix gives the key (retail_cdn.py keys).

The format as retail reads it, macOS 12.1.0.69933, Engine/Source/Model3 (the addresses are that build's):

  Loading: 0x1013f3120 picks M3 by file type 125, 0x1013f31b0 by the extension m3; 0x1010b5df0 makes the CM3Shared by
  FileDataID, 0x1011e7b70 gives it ModelFileData's GeoBox, 0x101128330 loads, 0x1011289a0 is ParseChunksPreLoad,
  0x10112bc40 LoadMeshData, 0x1011290f0 Initialize. No .skin, no .anim, no LOD files: all of it is in the one file.

  File: chunks of a 16-byte header {magic, size excluding the header, version word, word}.
    M3DT  version must be 1 (0x1011289a0). +24 flags: 1 mesh buffers per LOD (0x1011290f0), 2 has M3CL (all 9 files), 8 has particles.
          +28 box, +52 radius, +56 second box, +80 radius, byte +84 particle emitters. Box = LOD 0's VPOS through M3XF.
    M3SI  an m3IS block {magic, version, size in words, 0, count, first record in words}. Record: library FileDataID (a
          string reference when the top bits are 01), 16-byte material GUID, then parameters: 96 bytes at version 4, 88
          before; 0x1011289a0 widens the older form.
    MES3  sub-chunks with the same header, below.
    M3CL  sub-chunks of an 8-byte header {magic, size}: CPOS 12 bytes each, CNML 12, CINX u16 (0x10112baf0). Kept at +448,
          or +504 raising +17 flag 0x80; which of the two is unread.
    M3XF  4x4 float matrix, the model's transform. Absent: identity (0x101128f50).
    M3ST  strings, 0x1010a7ed0: count +16, three offsets in words +20, +24, +28. In no file of the build.
    M3VS  version must be 1. M3EP kept at +440. M3PT per emitter (0x101191bf0: P3DT, SHDR, MALS, MALI, MAIN, EMIS, BURS).
          In no file of the build.

  MES3 (0x10112bc40): M3VR's word is the version, 2 to 4.
    VPOS 0, VNML 1, VTAN 2, VUV0-5 3-8, VCL0-1 9-10: streams, the slot in 0x10112cba0, the word 8 tag their format:
      1F32 2F32 3F32 4F32 2F16 4F16 U10N 1U32 1U16 4U16 4U08 4U8N, sizes 4 8 12 16 4 8 4 4 2 8 4 4 (0x103522e20).
    VWTS  one chunk, two streams: tags at word 8 and word 12, weights in slot 11, indices in 12. VIBP bind poses, word 8.
    VINX  word 8 the format. LODS word 8 levels - 1, word 12 geosets per level, then (vertices, indices) per level, each
          level's indices relative to its own vertices. VINX pads to 4 bytes.
    VGEO  word 8 count; 36 bytes to version 3, 76 at 4: flags?, name offset, name size (into VSTR), first index, index
          count, first vertex, vertex count. Version up to 2 zeroes +20..+27 and +30..+33.
    RBAT  8 bytes: u16, u16, geoset, material (index into M3SI).

  Library (.mtl3lib, 0x10120c170): chunks {magic, version, size in words}. m3S2 shaders (m3SL older): {count +16, first
  +20}, a record's first 16 bytes a GUID, then VS and PS FileDataIDs, then parameter layouts. m3M2 materials (m3ML older).
  0x1011290f0: material GUID -> m3M2 record -> shader -> the two programs, a TAFG fat file of 05XD, 06XD GXSH archives.
"""
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
from paths import OUT, WORKSPACE  # noqa: E402

LISTFILE = os.path.join(WORKSPACE, "retail", "community-listfile.csv")
PTR = {"build": "328e394e14935f6e1017674de430603e", "cdn": "837a654343ce719ad447e92a6c0b557f",
       "version": "12.1.7.70424"}
MAGIC_M3 = b"M3DT"
MAGIC_LIB = b"m3S2"


def listfile():
    """FileDataID -> path, and every listed id."""
    m3, listed = {}, set()
    with open(LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, name = line.strip().partition(";")
            if not fid.isdigit():
                continue
            listed.add(int(fid))
            if name.lower().endswith((".m3", ".mtl3lib")):
                m3[int(fid)] = name
    return m3, listed


def chunks(data):
    """(magic, offset of the body, size, word 8, word 12) of each chunk: 16 bytes of header, the size excludes it."""
    p = 0
    while p + 16 <= len(data):
        magic, size, a, b = struct.unpack_from("<4sIII", data, p)
        if p + 16 + size > len(data):
            raise ValueError("chunk %r at %d runs past the end" % (magic, p))
        yield magic.decode("latin1"), p + 16, size, a, b
        p += 16 + size


def fourcc(value):
    return struct.pack("<I", value).decode("latin1") if value else "-"


def mesh(data, at, size):
    """MES3 (0x10112bc40): sub-chunks with the same 16-byte header. Every count below is checked against its stream."""
    sub = {m: (body, n, a, b) for m, body, n, a, b in chunks(data[at:at + size])}
    get = lambda name: (at + sub[name][0], sub[name][1], sub[name][2], sub[name][3])    # noqa: E731
    version = sub["M3VR"][2]
    out = {"version": version}
    streams = {m: "%s %d bytes" % (fourcc(sub[m][2]), sub[m][1]) for m in sub if m[0] == "V" and m not in ("VGEO", "VSTR")}
    out["streams"] = streams
    vertices = sub["VPOS"][1] // 12
    index_at, index_size = get("VINX")[:2]
    indices = struct.unpack_from("<%dH" % (index_size // 2), data, index_at)
    lods_at, _, levels, per_lod = get("LODS")
    pairs = struct.unpack_from("<%dI" % (2 * (levels + 1)), data, lods_at)
    lods = list(zip(pairs[0::2], pairs[1::2]))
    # VINX is padded to 4 bytes: an odd count leaves one u16 over.
    assert sum(p[0] for p in lods) == vertices and 0 <= len(indices) - sum(p[1] for p in lods) <= 1, "LODS against VPOS, VINX"
    geo_at, geo_size, count = get("VGEO")[:3]
    record = geo_size // count
    assert record == (76 if version > 3 else 36), "VGEO record for version %d" % version
    names_at, names_size = get("VSTR")[:2]
    geosets = []
    for i in range(count):
        _, name, name_size, first_index, index_count, first_vertex, vertex_count = struct.unpack_from("<7I", data, geo_at + i * record)
        assert name + name_size <= names_size and first_index + index_count <= len(indices)
        geosets.append((data[names_at + name:names_at + name + name_size].decode("latin1"), first_index, index_count,
                        first_vertex, vertex_count))
    batches_at, _, batches = get("RBAT")[:3]
    pos_at = get("VPOS")[0]
    positions = struct.unpack_from("<%df" % (vertices * 3), data, pos_at)
    lod0 = positions[:3 * lods[0][0]]
    box = [min(lod0[i::3]) for i in range(3)] + [max(lod0[i::3]) for i in range(3)]
    out.update(vertices=vertices, indices=sum(p[1] for p in lods), lods=lods, per_lod=per_lod, geosets=geosets, lod0_box=box,
               batches=[struct.unpack_from("<4H", data, batches_at + 8 * i) for i in range(batches)],
               largest_index=max(indices))
    return out


def dump(arg):
    data = open(arg, "rb").read() if os.path.exists(arg) else retail_cdn.read(int(arg))
    print("%s: %d bytes" % (arg, len(data)))
    if data[:4] == MAGIC_LIB:
        library(data)
        return
    for magic, at, size, a, b in chunks(data):
        print("  %s, %d bytes, version %d" % (magic, size, a))
        if magic == "M3DT":
            words = struct.unpack_from("<2I4I I", data, at)
            box = struct.unpack_from("<7f7f", data, at + 28)
            print("    word1 %d, flags 0x%x, box %s radius %.4f, second box %s radius %.4f, particles %d" % (
                words[1], words[6], ["%.4f" % v for v in box[:6]], box[6], ["%.4f" % v for v in box[7:13]], box[13],
                data[at + 84]))
        elif magic == "M3SI":
            # m3IS: 0x1011289a0 widens a version up to 3's 88-byte record to the 96 bytes version 4 stores.
            stride = 96 if struct.unpack_from("<I", data, at + 4)[0] > 3 else 88
            count, first = struct.unpack_from("<2I", data, at + 16)
            for i in range(count):
                lib, g0, g1, g2, g3 = struct.unpack_from("<5I", data, at + 4 * first + stride * i)
                print("    material %d: library %d, GUID %08x %08x %08x %08x" % (i, lib, g0, g1, g2, g3))
        elif magic == "MES3":
            m = mesh(data, at, size)
            for key, value in m.items():
                print("    %s: %s" % (key, value))
        elif magic == "M3CL":
            p, end = at, at + size
            while p + 8 <= end:
                tag, n = struct.unpack_from("<4sI", data, p)
                print("    %s %d bytes" % (tag.decode("latin1"), n))
                p += 8 + n
        elif magic == "M3XF":
            print("    %s" % ["%.3f" % v for v in struct.unpack_from("<16f", data, at)])


def library(data):
    """A .mtl3lib (0x10120c170): chunks of {magic, version, size in words}; 0x1011290f0 reads the shaders' two ids."""
    p = 0
    while p + 12 <= len(data):
        magic, version, words = struct.unpack_from("<4sII", data, p)
        name = magic.decode("latin1")
        print("  %s version %d, %d words" % (name, version, words))
        if name == "m3S2":
            count, first = struct.unpack_from("<2I", data, p + 16)
            for i in range(count):
                print("    shader %d: VS %d, PS %d" % ((i,) + struct.unpack_from("<2I", data, p + 4 * first + 16)))
        if not words:
            break
        p += 4 * words


def integers(value):
    if isinstance(value, int):
        yield value
    elif isinstance(value, (list, tuple)):
        for v in value:
            if isinstance(v, int):
                yield v


def scan(tables, names, wanted, resources):
    """Every (table, column, row, value) of `wanted`, and of `resources` in a column that says it holds model resources."""
    hits, resource_hits, unread = [], [], {}
    for name in names:
        try:
            table = tables[name]
        except (retail_db2.Db2Error, retail_cdn.CdnError, struct.error, ValueError, IndexError, KeyError) as e:
            unread[name] = str(e)[:120]
            continue
        for row in table:
            for column, value in row.items():
                for v in integers(value):
                    if v in wanted:
                        hits.append((name, column, row.get("ID"), v))
                    if v in resources and "modelresources" in column.lower():
                        resource_hits.append((name, column, row.get("ID"), v))
        tables._tables.pop(name.lower(), None)      # 1,126 tables do not fit in the machine's free memory at once
    return hits, resource_hits, unread


def sniff(ids):
    """First four bytes of each file, fetched by its own bytes; (Counter, {magic: [ids]}). An unpublished key leaves none."""
    import retail_tact
    failed = retail_tact.fetch(ids, log=lambda *_: None) if ids else {}
    magics, found = collections.Counter(), collections.defaultdict(list)
    for f in ids:
        if f in failed or not os.path.exists(retail_cdn.path(f)):
            magics["unreadable"] += 1
            continue
        with open(retail_cdn.path(f), "rb") as fh:
            head = fh.read(4)
        magics[head.decode("latin1")] += 1
        found[head].append(f)
    return magics, found


def raw_scan(fdid, wanted):
    """A table without a layout: every byte offset as a little-endian u32. Finds byte-aligned columns only."""
    p = retail_cdn.path(fdid) if os.path.exists(retail_cdn.path(fdid)) else retail_cdn.partial_path(fdid)
    if not os.path.exists(p):
        return None
    with open(p, "rb") as f:
        data = f.read()
    return sorted(w for w in wanted if struct.pack("<I", w) in data)


def census(ptr=False):
    if ptr:
        ptr_setup()
    named, listed = listfile()
    tables = retail_db2.Tables()
    rows = list(tables["ModelFileData"])
    import retail_tact
    root_ids = retail_tact.Build().roots()[0].tolist()
    unlisted = sorted(set(root_ids) - listed)
    magics, found = sniff(unlisted)
    model_ids = {r["FileDataID"] for r in rows}
    in_table = sorted(model_ids - listed)
    unreadable_models = [f for f in in_table if not os.path.exists(retail_cdn.path(f))]
    in_root = set(root_ids)
    locked_models = [f for f in unreadable_models if f in in_root]
    wanted = set(named) | set(found[MAGIC_M3]) | set(found[MAGIC_LIB])
    held = wanted & set(root_ids)
    resources = {r["ModelResourcesID"] for r in rows if r["FileDataID"] in wanted} - {0}
    by_file = {r["FileDataID"]: r for r in rows if r["FileDataID"] in wanted}
    names = sorted(retail_cdn.db2_ids())
    hits, resource_hits, unread = scan(tables, names, wanted, resources)
    ids = retail_cdn.db2_ids()
    absent = {n for n, why in unread.items() if "not in the build" in why}
    raw = {n: raw_scan(ids[n], wanted) for n in unread if n not in absent}
    lines = ["# M3 census", "", "Written by `pipeline/tools/retail_m3.py census%s` at %s." % (" --ptr" if ptr else "", retail_cdn.build()["version"]), "",
             "Root: %d files, %d in no listfile row, first bytes %s." % (len(root_ids), len(unlisted), dict(magics.most_common(12))),
             "", "%d listed `.m3` and `.mtl3lib` (%d of all named here in this root), %d unlisted M3DT, %d unlisted m3S2." % (
                 len(named), len(held), len(found[MAGIC_M3]), len(found[MAGIC_LIB])),
             "", "ModelFileData: %d rows, %d ids unlisted, %d of those in no root, %d under an unpublished key: %s." % (
                 len(rows), len(in_table), len(unreadable_models) - len(locked_models), len(locked_models), locked_models),
             "", "Tables: %d names in db2.tsv, %d absent from this root, %d read, %d unread by layout and scanned raw." % (
                 len(names), len(absent), len(names) - len(unread), len(raw)), "", "## Files", ""]
    for fid in sorted(wanted):
        r = by_file.get(fid)
        lines.append("- %d %s, %s, ModelResources %s" % (fid, named.get(fid, "unlisted"), "in the root" if fid in held else "NOT in the root",
                                                         r["ModelResourcesID"] if r else "no ModelFileData row"))
    lines += ["", "## Every integer equal to one of those ids, ModelFileData's own rows aside", ""]
    lines += ["- %s.%s row %s = %d" % h for h in hits if h[0] != "modelfiledata"] or ["None."]
    lines += ["", "## Columns naming model resources, equal to one of theirs, %s, ModelFileData aside" % sorted(resources), ""]
    lines += ["- %s.%s row %s = %d" % h for h in resource_hits if h[0] != "modelfiledata"] or ["None."]
    lines += ["", "## Unread by layout, scanned raw", ""]
    lines += ["- %s: %s; hits %s" % (n, unread[n][:90], raw[n]) for n in sorted(raw)] or ["None."]
    path = os.path.join(OUT, "retail_m3_census%s.md" % (("_" + retail_cdn.build()["version"]) if ptr else ""))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:60]))


def latest(product):
    """The product's current build, by Blizzard's version server: what was named a moment ago, not what a table here pins"""
    import urllib.request
    text = urllib.request.urlopen("http://us.patch.battle.net:1119/%s/versions" % product, timeout=30).read().decode()
    row = [l.split("|") for l in text.splitlines() if l.startswith("us|")][0]
    PTR.update(build=row[1], cdn=row[2], version=row[-2])
    return row[-2]


def ptr_setup():
    """The PTR build in its own folder. Tables are read by each file's layout hash, the pinned WoWDBDefs naming no PTR build;
    encrypted blocks go through retail_tact.blte_lenient, so no CDN archive is downloaded whole."""
    import retail_tact
    retail_cdn.use_build(PTR["version"], PTR["build"], PTR["cdn"])
    keys = {}
    with open(os.path.join(retail_cdn.WORK, "12.1.5.70575", "storage", "keys.txt")) as f:
        for line in f:
            w = line.split()
            if len(w) == 2:
                keys[w[0].upper()] = bytes.fromhex(w[1])
    want = list(retail_cdn.db2_ids().values())
    os.makedirs(retail_cdn.files_dir(), exist_ok=True)
    left = [f for f, why in retail_tact.fetch(want).items() if "mode" in why]
    build = retail_tact.Build()
    ckeys = build.ckeys(left)
    ekeys = build.ekeys(ckeys.values())
    places = build.locate(ekeys.values())
    for f in left:
        e = ekeys[ckeys[f]]
        if e in places:
            a, o, size = places[e]
            encoded = retail_tact.http("/%s/data/%s/%s/%s" % (retail_tact.CDN_PATH, a[:2], a[2:4], a), (o, o + size - 1))
        else:
            encoded = retail_tact.cdn_file("data", e.hex())
        data, _ = retail_tact.blte_lenient(encoded, keys)
        with open(retail_cdn.partial_path(f), "wb") as out:
            out.write(data)
        with open(retail_cdn.partial_path(f) + ".keys", "w") as out:
            out.write(retail_cdn.TACTKEYS_SHA256)
    original = retail_db2._dbd_text
    ids = retail_cdn.db2_ids()

    def text(table):
        fdid = ids[table.lower()]
        p = retail_cdn.path(fdid) if os.path.exists(retail_cdn.path(fdid)) else retail_cdn.partial_path(fdid)
        with open(p, "rb") as f:
            head = f.read(retail_db2.HEADER.size)
        wanted = "%08X" % retail_db2.HEADER.unpack_from(head, 0)[8]
        blocks = original(table).replace("\r", "").split("\n\n")
        for i, block in enumerate(blocks):
            if any(l.startswith("LAYOUT ") and wanted in l.upper() for l in block.split("\n")):
                blocks[i] = "BUILD %s\n%s" % (PTR["version"], block)
        return "\n\n".join(blocks)

    retail_db2._dbd_text = text


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["dump"]:
        for a in args[1:]:
            dump(a)
    elif args[:1] == ["census"]:
        if "--latest" in args:
            print("the latest of %s: %s" % (args[args.index("--latest") + 1], latest(args[args.index("--latest") + 1])))
        census("--ptr" in args or "--latest" in args)
    else:
        print(__doc__)

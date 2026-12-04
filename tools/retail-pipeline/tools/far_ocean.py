"""The open sea past this client's own tiles, for far land (docs/ledger/LR51.md). Nothing here reads anything of WoW Forever's.

  python -I pipeline/tools/far_ocean.py <out.MPQ>            the _far.bin of each far land map as the client reads it now, with retail's ocean tiles after it
  python -I pipeline/tools/far_ocean.py --check <pack.MPQ>   the pack against retail's WDLs: fails on a tile missing, a cell of land, a level wrong
  python -I pipeline/tools/far_ocean.py --mutate <pack.MPQ>  the check on copies made wrong, each must fail

3.3.5's WDL holds a tile only where an ADT is, so far land stopped at the coastal tiles in straight edges against the sky (the owner's picture of 2026-11-07,
Stranglethorn's coast). Retail's own WDL (each map's WDT, MPHD's sixth file) holds the sea around a continent as tiles of their own, each with MARE heights, MAOE
the 16 x 16 cells that are ocean and MAHO; retail draws such an area's ocean (MapAreaLod.cpp: 0x1013311A0 reads MAOE through 0x101331380, 0x101330B80 makes
the ocean area, 0x101332350 its liquid). This takes each tile of retail's WDL that our WDL lacks and that MAOE marks ocean anywhere, and writes it after the
_far.bin's own tiles: every cell MAOE does not mark ocean a hole, so none of retail's land is drawn; the vertices of ocean cells at level 0 in the sea's own
colour, the median of this map's own open sea (its fully wet tiles' vertices at level 0).

  each tile: uint16 index (y * 64 + x), uint16 0, 16 uint16 rows of holes (MAHO's layout: row, bit = column; set = no cell), 545 int16 retail's heights,
             545 x 3 B, G, R, 545 int16 levels (32767 none), one byte of padding
  the tail:  uint32 count, uint32 offset of the first tile, 'AFO1'
CMapLowDetail::LoadFarOcean reads it. A file without the tail reads as before.
"""
import configparser
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import far_colors as fc  # noqa: E402

MAPS = {"Azeroth": 0, "Kalimdor": 1, "Northrend": 571}
ENTRY = 4 + 32 + 545 * 2 + 545 * 3 + 545 * 2 + 1
TAIL = b"AFO1"


def retail_wdl(map_id):
    """{(x, y): (545 heights, 16 MAOE rows or None)} of retail's WDL for a map, read from the cached files of the pinned build"""
    import retail_cdn
    import retail_db2

    config = configparser.ConfigParser()
    with open(retail_cdn.BUILD_INI) as f:
        config.read_string("[build]\n" + f.read())
    files = os.path.join(retail_cdn.WORK, config.get("build", "version"), "files")
    row = next(r for r in retail_db2.Tables()["Map"] if r["ID"] == map_id)
    with open(os.path.join(files, str(row["WdtFileDataID"])), "rb") as f:
        wdt = f.read()
    wdl_id = None
    at = 0
    while at + 8 <= len(wdt):
        size = struct.unpack_from("<I", wdt, at + 4)[0]
        if wdt[at:at + 4][::-1] == b"MPHD":
            wdl_id = struct.unpack_from("<8I", wdt, at + 8)[6]     # flags, then lgt, occ, fogs, mpv, tex, wdl, pd4 (retail_files.py)
            break
        at += 8 + size
    path = os.path.join(files, str(wdl_id))
    if not wdl_id or not os.path.exists(path):
        raise SystemExit("retail's WDL of map %d is not cached: python -I pipeline/tools/retail_cdn.py fetch %s" % (map_id, wdl_id))
    with open(path, "rb") as f:
        data = f.read()
    maof = None
    at = 0
    while at + 8 <= len(data):
        size = struct.unpack_from("<I", data, at + 4)[0]
        if data[at:at + 4][::-1] == b"MAOF":
            maof = struct.unpack_from("<4096I", data, at + 8)
        at += 8 + size
    out = {}
    for i, offset in enumerate(maof or ()):
        if not offset:
            continue
        mare = maoe = None
        p = offset
        while p + 8 <= len(data):
            tag = data[p:p + 4][::-1]
            size = struct.unpack_from("<I", data, p + 4)[0]
            if tag == b"MARE" and mare is None:
                mare = struct.unpack_from("<545h", data, p + 8)
            elif tag == b"MAOE":
                maoe = struct.unpack_from("<16H", data, p + 8)
            elif tag != b"MAHO":
                break
            p += 8 + size
            if tag == b"MAHO":
                break
        if mare is not None:
            out[(i % 64, i // 64)] = (mare, maoe)
    return out


def ocean_cells(maoe):
    """16 x 16 bool, row by column: MAOE's set bits (0x101339F30 reads bit (v & 15) of row v >> 4)"""
    return np.array([[bool(maoe[r] >> c & 1) for c in range(16)] for r in range(16)])


def levels_of(cells):
    """545 int16: 0 on a vertex touching an ocean cell, NO_WATER elsewhere; outer 17 x 17 then inner 16 x 16"""
    out = np.full(fc.VERTICES, fc.NO_WATER, dtype=np.int16)
    for r in range(17):
        for c in range(17):
            near = cells[max(r - 1, 0):min(r + 1, 16), max(c - 1, 0):min(c + 1, 16)]
            if near.any():
                out[r * 17 + c] = 0
    out[289:] = np.where(cells.reshape(-1), 0, fc.NO_WATER)
    return out


def sea_colour(data):
    """B, G, R: the median of this map's own open sea, its fully wet tiles' vertices at level 0"""
    offsets = struct.unpack_from("<4096I", data, 4)
    picks = []
    for o in offsets:
        if not o:
            continue
        lv = np.frombuffer(data, dtype="<i2", count=fc.VERTICES, offset=o + fc.VERTICES * 3)
        if (lv == 0).all():
            picks.append(np.frombuffer(data, dtype=np.uint8, count=fc.VERTICES * 3, offset=o).reshape(-1, 3))
    return np.median(np.concatenate(picks), axis=0).astype(np.uint8) if picks else np.array([41, 29, 0], dtype=np.uint8)


def base_of(data):
    """the file without an ocean tail of an earlier run"""
    if len(data) >= 12 and data[-4:] == TAIL:
        return data[:struct.unpack_from("<I", data, len(data) - 8)[0]]
    return data


def with_ocean(data, ours, retail):
    data = base_of(data)
    colour = sea_colour(data)
    body = bytearray()
    count = 0
    for (x, y) in sorted(retail, key=lambda k: (k[1], k[0])):
        if (x, y) in ours:
            continue
        heights, maoe = retail[(x, y)]
        if not maoe or not any(maoe):
            continue
        cells = ocean_cells(maoe)
        holes = [sum((0 if cells[r, c] else 1) << c for c in range(16)) for r in range(16)]
        body += struct.pack("<HH", y * 64 + x, 0) + struct.pack("<16H", *holes) + struct.pack("<545h", *heights)
        body += np.tile(colour, (fc.VERTICES, 1)).tobytes() + levels_of(cells).astype("<i2").tobytes() + b"\0"
        count += 1
    first = len(data) + (len(data) & 1)
    return data + b"\0" * (first - len(data)) + bytes(body) + struct.pack("<II", count, first) + TAIL, count


def read_tail(data):
    """[(index, holes, heights, colours, levels)] or None"""
    if len(data) < 12 or data[-4:] != TAIL:
        return None
    count, first = struct.unpack_from("<II", data, len(data) - 12)
    if first > len(data) - 12 or (len(data) - 12 - first) // ENTRY < count:
        return None
    out = []
    for n in range(count):
        at = first + n * ENTRY
        index = struct.unpack_from("<H", data, at)[0]
        holes = struct.unpack_from("<16H", data, at + 4)
        heights = struct.unpack_from("<545h", data, at + 36)
        colours = np.frombuffer(data, dtype=np.uint8, count=545 * 3, offset=at + 36 + 1090).reshape(-1, 3)
        levels = np.frombuffer(data, dtype="<i2", count=545, offset=at + 36 + 1090 + 1635)
        out.append((index, holes, heights, colours, levels))
    return out


def check_one(name, data, ours, retail):
    """faults of one map's file"""
    faults = []
    tiles = read_tail(data)
    if tiles is None:
        return ["%s: no ocean tail" % name]
    seen = set()
    for index, holes, heights, colours, levels in tiles:
        key = (index % 64, index // 64)
        if key in ours:
            faults.append("%s %s: a tile this client has" % (name, key))
            continue
        if key not in retail or not retail[key][1]:
            faults.append("%s %s: not an ocean tile of retail's WDL" % (name, key))
            continue
        cells = ocean_cells(retail[key][1])
        for r in range(16):
            for c in range(16):
                if bool(holes[r] >> c & 1) == bool(cells[r, c]):
                    faults.append("%s %s: cell %d,%d is %s, retail's MAOE says %s" % (name, key, r, c, "a hole" if holes[r] >> c & 1 else "drawn", "ocean" if cells[r, c] else "land"))
        if tuple(heights) != tuple(retail[key][0]):
            faults.append("%s %s: heights not retail's" % (name, key))
        if not np.array_equal(levels, levels_of(cells)):
            faults.append("%s %s: levels wrong" % (name, key))
        seen.add(key)
    wanted = {k for k, (h, maoe) in retail.items() if k not in ours and maoe and any(maoe)}
    for key in sorted(wanted - seen):
        faults.append("%s %s: retail's ocean tile missing" % (name, key))
    return faults


def maps(chain):
    out = {}
    for name, map_id in MAPS.items():
        data = chain.read("World\\Maps\\%s\\%s_far.bin" % (name, name))
        ours = fc.wdl_tiles(chain.read("World\\Maps\\%s\\%s.wdl" % (name, name)))
        out[name] = (data, set(ours), retail_wdl(map_id))
    return out


def main():
    import retail_items
    import storm
    from water_fields import SearchOrder

    args = sys.argv[1:]
    chain = SearchOrder(retail_items.client_archives())
    try:
        found = maps(chain)
    finally:
        chain.close()
    if args[0] in ("--check", "--mutate"):
        with storm.Archive(args[1]) as pack:
            files = {name: pack.read("World\\Maps\\%s\\%s_far.bin" % (name, name)) for name in MAPS}
        if args[0] == "--check":
            faults = []
            for name, (_, ours, retail) in found.items():
                f = check_one(name, files[name], ours, retail)
                print("%-10s ocean tiles %d, faults %d" % (name, len(read_tail(files[name]) or []), len(f)))
                faults += f
            for f in faults[:20]:
                print("FAIL", f)
            sys.exit(1 if faults else 0)
        # each mutation must fail the check
        name = "Azeroth"
        data, (ours, retail) = files[name], found[name][1:]
        tiles = read_tail(data)
        count, first = struct.unpack_from("<II", data, len(data) - 12)
        mutations = {}
        b = bytearray(data)
        b[first + 4] ^= 1                                                   # a hole flipped
        mutations["a hole flipped"] = bytes(b)
        b = bytearray(data)
        struct.pack_into("<I", b, len(b) - 12, count - 1)                   # the last tile dropped
        mutations["a tile dropped"] = bytes(b)
        b = bytearray(data)
        struct.pack_into("<h", b, first + 36 + 1090 + 1635 + 300 * 2, 5)    # a level moved
        mutations["a level moved"] = bytes(b)
        b = bytearray(data)
        struct.pack_into("<H", b, first, next(iter(sorted(ours)))[1] * 64 + next(iter(sorted(ours)))[0])   # a tile of our own
        mutations["our own tile"] = bytes(b)
        mutations["no tail"] = data[:-4]
        caught = 0
        for label, mutated in mutations.items():
            f = check_one(name, mutated, ours, retail)
            print("%-16s %s (%d faults)" % (label, "caught" if f else "MISSED", len(f)))
            caught += bool(f)
        print("%d of %d caught" % (caught, len(mutations)))
        sys.exit(0 if caught == len(mutations) else 1)
    files = []
    for name, (data, ours, retail) in found.items():
        out, count = with_ocean(data, ours, retail)
        f = check_one(name, out, ours, retail)
        print("%-10s our tiles %d, retail's %d, ocean tiles added %d, faults %d, %d bytes" % (name, len(ours), len(retail), count, len(f), len(out)))
        if f:
            raise SystemExit("FAIL " + "; ".join(f[:5]))
        files.append(("World\\Maps\\%s\\%s_far.bin" % (name, name), out))
    storm.write_archive(args[0], files)
    print("wrote", args[0])


if __name__ == "__main__":
    main()

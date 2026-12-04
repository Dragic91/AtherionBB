"""The colour of far terrain, baked from 3.3.5's own minimap tiles into our own pack. Nothing here reads anything of WoW Forever's or retail's.

  python -I pipeline/tools/far_colors.py <out.MPQ> [map,map]      the maps retail draws far land on by default (LOD_MAPS)
  python -I pipeline/tools/far_colors.py --check <pack.MPQ>       the pack against the WDLs and retail's WDTs: fails on a tile with no colour, a map retail has no far land on, a map it has that is missing
  python -I pipeline/tools/far_colors.py --test                   the math on a made-up tile
  ATHERION_FAR_PICTURE=1 before the first form: every vertex the minimap's picture, as before ledger LR39
  python -I pipeline/tools/far_colors.py --orient [map]           which way a minimap tile lies against the WDL's heights, measured

Retail draws past its full terrain from _lod.adt with a baked picture of each tile (world\\maptextures), on a map whose WDT holds MPHD 0x100 (0x10135dbd0). Of the maps this client has, that is three: LOD_MAPS, read by --check from retail's own WDTs. A map without it holds fog and full terrain to 1300 yards in retail, and does so here. 3.3.5 has neither, but its WDL holds the shape (17 x 17 + 16 x 16 heights a tile) and
its minimap tiles (textures\\minimap, named by md5translate.trs) hold a picture of each tile from above. One RGB a WDL vertex, the box of the minimap around that vertex: no texture to stream,
no draw to add. Written as World\\Maps\\<map>\\<map>_far.bin:
  'AFC2', then 4096 uint32 (y * 64 + x): the offset of that tile's 545 x 3 bytes (B, G, R, in the WDL's own order, outer vertices then inner), then 545 int16, the level of the water on that vertex in yards, 32767 for none; 0 where the tile has no picture.
The water: the ADT's own liquid (MH2O, MCLQ) by its 8 x 8 cells a chunk, four cells around a vertex, more than half of them wet. So lakes and seas lie at their own level on the mesh, with no floor showing through. 'AFC1', the colours alone, is still read.

Row runs along -x and column along -y in the WDL (CMapLowDetail::Load); `--orient` proves the tile lies the same way, by water: the bluest pixels against the lowest heights, in all eight flips.
numpy only; below normal priority; one tile at a time, the whole under 500 MB.
"""
import ctypes
import os
import struct
import sys

import numpy as np

LOD_MAPS = ["Azeroth", "Kalimdor", "Northrend"]     # CMapLowDetail::LoadFarColors reads the same three
GRID = 16           # WDL cells per tile
OUTER = GRID + 1
VERTICES = OUTER * OUTER + GRID * GRID
NO_WATER = 32767


def outer_inner(picture):
    """545 x 3 of a tile's picture (h x w x 3, h = w): each vertex takes the box of a cell's size around it, by an integral image, so nothing aliases."""
    size = picture.shape[0]
    cell = size / GRID
    total = np.zeros((size + 1, size + 1, 3), dtype=np.float64)
    total[1:, 1:] = picture.astype(np.float64).cumsum(0).cumsum(1)

    def box(rows, cols):
        half = cell / 2
        top = np.clip(np.rint(rows - half), 0, size).astype(int)
        bottom = np.clip(np.rint(rows + half), 0, size).astype(int)
        left = np.clip(np.rint(cols - half), 0, size).astype(int)
        right = np.clip(np.rint(cols + half), 0, size).astype(int)
        area = np.maximum((bottom - top) * (right - left), 1)[..., None]
        return (total[bottom, right] - total[top, right] - total[bottom, left] + total[top, left]) / area

    grid = np.arange(OUTER) * cell
    outer = box(*np.meshgrid(grid, grid, indexing="ij"))
    middle = (np.arange(GRID) + 0.5) * cell
    inner = box(*np.meshgrid(middle, middle, indexing="ij"))
    return np.concatenate([outer.reshape(-1, 3), inner.reshape(-1, 3)])


def wdl_tiles(data):
    """{(x, y): 545 int16 heights} of a WDL, as CMapLowDetail::Load reads it: MAOF's 4096 offsets, each to a MARE."""
    at = 0
    offsets = None
    while at + 8 <= len(data):
        magic = data[at:at + 4][::-1]
        size = struct.unpack_from("<I", data, at + 4)[0]
        if magic == b"MAOF":
            offsets = struct.unpack_from("<4096I", data, at + 8)
            break
        at += 8 + size
    tiles = {}
    for index, offset in enumerate(offsets or ()):
        if offset:
            tiles[(index % 64, index // 64)] = np.frombuffer(data, dtype="<i2", count=VERTICES, offset=offset + 8)
    return tiles


def translate(chain):
    """{map lowercase: {(x, y): path of the minimap BLP}} from md5translate.trs."""
    data = chain.read("textures\\Minimap\\md5translate.trs")
    out = {}
    for line in data.decode("latin-1").splitlines():
        parts = line.strip().split("\t")
        if len(parts) != 2 or parts[0].lower().startswith("dir:"):
            continue
        left = parts[0].replace("/", "\\").split("\\")
        name = left[-1].lower()
        if len(left) < 2 or not name.startswith("map") or not name.endswith(".blp"):
            continue
        try:
            x, y = [int(v) for v in name[3:-4].split("_")]
        except ValueError:
            continue
        out.setdefault(left[-2].lower(), {})[(x, y)] = "textures\\Minimap\\" + parts[1].strip()
    return out


def picture(chain, path, decode):
    data = chain.read(path)
    if data is None:
        return None
    try:
        rgba = decode(data)
    except Exception as e:     # a tile no decoder reads goes without a colour, and is counted
        print("  unreadable", path, e)
        return None
    if rgba is None or rgba.shape[0] != rgba.shape[1]:
        return None
    return rgba[..., :3]


def water_levels(wet):
    """545 int16: of a tile's 128 x 128 liquid levels (NaN for dry, row by MCNK y * 8 + cell y, column by MCNK x * 8 + cell x), the level over each WDL vertex: the cells within two of it, in this tile, more than half wet; NO_WATER if not."""
    out = np.full(VERTICES, NO_WATER, dtype=np.int16)

    def one(row, col):
        window = wet[max(row - 2, 0):row + 2, max(col - 2, 0):col + 2]
        have = ~np.isnan(window)
        if window.size and have.sum() * 2 > window.size:
            return int(np.clip(np.rint(window[have].mean()), -32000, 32000))
        return NO_WATER

    for r in range(OUTER):
        for c in range(OUTER):
            out[r * OUTER + c] = one(r * 8, c * 8)
    for r in range(GRID):
        for c in range(GRID):
            out[OUTER * OUTER + r * GRID + c] = one(r * 8 + 4, c * 8 + 4)
    return out


def tile_liquid(tile):
    """128 x 128 levels of an adt_read tile, its MH2O over its MCLQ."""
    wet = np.full((128, 128), np.nan)
    for source in ("old_water", "water"):
        for (chunk, cell_x, cell_y), (_, level) in tile.get(source, {}).items():
            if 0 <= cell_x < 8 and 0 <= cell_y < 8:
                wet[(chunk // 16) * 8 + cell_y, (chunk % 16) * 8 + cell_x] = level
    return wet


def self_test():
    # left half red, right half blue, a 256 tile: outer vertices of the first column red, the last blue, the middle column their mean, nothing outside the range
    tile = np.zeros((256, 256, 3), dtype=np.uint8)
    tile[:, :128, 0] = 200
    tile[:, 128:, 2] = 100
    v = outer_inner(tile).reshape(-1, 3)
    assert v.shape == (VERTICES, 3)
    assert abs(v[0][0] - 200) < 1e-6 and abs(v[16][2] - 100) < 1e-6
    assert abs(v[8][0] - 100) < 1e-6 and abs(v[8][2] - 50) < 1e-6
    # inner vertex 0 lies half a cell in: wholly left
    assert abs(v[OUTER * OUTER][0] - 200) < 1e-6 and abs(v[OUTER * OUTER][2]) < 1e-6
    # a lake in the tile's first chunk: the map's corner and the chunk's centre wet at its level, the next chunk's centre dry, its far corner under half wet
    lake = np.full((128, 128), np.nan)
    lake[:8, :8] = 12.4
    levels = water_levels(lake)
    assert levels[0] == 12 and levels[OUTER * OUTER] == 12, levels[:2]
    assert levels[OUTER * OUTER + 1] == NO_WATER and levels[OUTER + 1] == NO_WATER and levels[2] == NO_WATER
    # half a window is not more than half
    half = np.full((128, 128), np.nan)
    half[:, :64] = 0.0
    assert water_levels(half)[8] == NO_WATER
    # a chunk's cells by its index: chunk 17 is row 1, column 1
    assert np.argwhere(~np.isnan(tile_liquid({"water": {(17, 3, 5): (0, 2.0)}})))[0].tolist() == [13, 11]
    print("self test: ok")


def flips(rgb):
    for k in range(4):
        turned = np.rot90(rgb, k)
        yield "rot%d" % (k * 90), turned
        yield "rot%d+flip" % (k * 90), turned[:, ::-1]


def orient(chain, decode, map_name, table):
    """Over tiles holding both water and land: the correlation of how blue a vertex is against how low it lies, for each way of laying the tile."""
    data = chain.read("World\\Maps\\%s\\%s.wdl" % (map_name, map_name))
    tiles = wdl_tiles(data)
    scores = {}
    used = 0
    for key, heights in sorted(tiles.items()):
        path = table.get(key)
        if not path or used >= 120:
            continue
        rgb = picture(chain, path, decode)
        if rgb is None:
            continue
        low = heights[:OUTER * OUTER].astype(np.float32).reshape(OUTER, OUTER)
        if low.max() - low.min() < 60 or low.min() > 0:
            continue
        used += 1
        for name, turned in flips(rgb):
            v = outer_inner(turned)[:OUTER * OUTER].reshape(OUTER, OUTER, 3)
            blue = v[..., 2] - (v[..., 0] + v[..., 1]) / 2
            if blue.std() < 1:
                continue
            scores.setdefault(name, []).append(float(np.corrcoef(blue.ravel(), -low.ravel())[0, 1]))
    print(map_name, "tiles read", used)
    for name, values in sorted(scores.items(), key=lambda kv: -np.mean(kv[1])):
        print("  %-10s mean correlation %+.3f over %d" % (name, np.mean(values), len(values)))


def retail_lod_maps():
    """{directory lowercase: holds MPHD 0x100} of retail's Map table, by each map's own WDT at the pinned build."""
    import configparser

    import retail_cdn
    import retail_db2

    with open(retail_cdn.BUILD_INI) as f:
        config = configparser.ConfigParser()
        config.read_string("[build]\n" + f.read())
    version = config.get("build", "version")
    out = {}
    for row in retail_db2.Tables()["Map"]:
        path = os.path.join(retail_cdn.WORK, version, "files", str(row["WdtFileDataID"]))
        if not row["WdtFileDataID"] or not os.path.exists(path):
            continue
        with open(path, "rb") as f:
            data = f.read()
        at = 0
        while at + 8 <= len(data):
            size = struct.unpack_from("<I", data, at + 4)[0]
            if data[at:at + 4][::-1] == b"MPHD":
                out[row["Directory"].lower()] = bool(struct.unpack_from("<I", data, at + 8)[0] & 0x100)
                break
            at += 8 + size
    return out


def check_pack(path, chain):
    """0 when the pack holds retail's far land maps and only those, each whole."""
    import storm

    bad = 0
    lod = retail_lod_maps()
    with storm.Archive(path) as pack:
        names = {n.split(chr(92))[2].lower(): n for n in pack.names() if n.lower().endswith("_far.bin")}
        wanted = {m.lower() for m in LOD_MAPS}
        client = set(translate(chain))
        by_retail = {m for m in client if lod.get(m)}
        if by_retail != wanted:
            print("FAIL: of the client's maps retail's WDTs hold 0x100 on", sorted(by_retail), "not", sorted(wanted))
            bad += 1
        print("of %d maps in the client's minimaps, retail's WDTs read for %d, holding 0x100: %s" % (len(client), sum(1 for m in client if m in lod), sorted(by_retail)))
        for name in sorted(set(names) | wanted):
            if name not in wanted:
                print("FAIL: the pack holds", name, "and retail draws no far land there")
                bad += 1
                continue
            if name not in names:
                print("FAIL: the pack has no", name)
                bad += 1
                continue
            data = pack.read(names[name])
            offsets = struct.unpack_from("<4096I", data, 4)
            directory = next(m for m in LOD_MAPS if m.lower() == name)
            tiles = wdl_tiles(chain.read(chr(92).join(["World", "Maps", directory, directory + ".wdl"])))
            missing = [k for k in tiles if not offsets[k[1] * 64 + k[0]]]
            short = [i for i, o in enumerate(offsets) if o and o + VERTICES * 5 > len(data)]
            extra = [i for i, o in enumerate(offsets) if o and (i % 64, i // 64) not in tiles]
            print("%-10s tiles %4d, no colour %d, runs past the file %d, past the WDL %d" % (directory, len(tiles), len(missing), len(short), len(extra)))
            levels = [np.frombuffer(data, dtype="<i2", count=VERTICES, offset=o + VERTICES * 3) for o in offsets if o]
            wet = sum(int((row != NO_WATER).sum()) for row in levels)
            wild = sum(int(((row != NO_WATER) & (np.abs(row) > 8000)).sum()) for row in levels)
            print("%-10s wet vertices %d of %d, past 8000 yards %d" % (directory, wet, len(levels) * VERTICES, wild))
            # AFC3 alone (ledger LR39): an older pack's minimap stands 0.84 to 1.22 off near land, and this exe reads it at its old gain
            if data[:4] != b"AFC3" or missing or short or extra or wild or not wet:
                print("FAIL:", directory)
                bad += 1
    return bad


def main():
    args = sys.argv[1:]
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)     # below normal
    except (AttributeError, OSError):
        pass
    self_test()
    if args[:1] == ["--test"]:
        return
    sys.path.insert(0, os.environ.get("ATHERION_STORM_TOOLS", os.path.dirname(os.path.abspath(__file__))))
    import retail_items
    import retail_world_assets as world
    import storm
    from water_fields import SearchOrder

    def decode(data):
        info = world.blp_info(data)
        return world.blp_decode(data, info, 0)

    chain = SearchOrder(retail_items.client_archives())
    try:
        table = translate(chain)
        print("maps in md5translate:", len(table), "tiles:", sum(len(t) for t in table.values()))
        if args[:1] == ["--orient"]:
            for name in (args[1:] or ["Azeroth", "Kalimdor"]):
                orient(chain, decode, name, table.get(name.lower(), {}))
            return
        if args[:1] == ["--check"]:
            bad = check_pack(args[1], chain)
            print("FAIL %d" % bad if bad else "the pack is retail's far land maps, whole")
            sys.exit(1 if bad else 0)
        names = args[1].split(",") if len(args) > 1 else LOD_MAPS
        files = []
        for name in names:
            found = table.get(name.lower())
            wdl = chain.read("World\\Maps\\%s\\%s.wdl" % (name, name)) if found else None
            if wdl is None:
                continue
            tiles = wdl_tiles(wdl)
            # Ledger LR39: a dry vertex the ground near land's own program forms there (far_albedo.py), not the minimap's picture, which holds this zone's trees, roofs and baked light: the gain near land asks of it read 0.87 at the Barrens, 3.4 at Stranglethorn. The trees are far objects; water stays the picture's
            grid = {}
            ground_read = 0
            if not os.environ.get("ATHERION_FAR_PICTURE"):
                import far_albedo
                big, _ = far_albedo.map_big_alpha(chain, name)
                textures = {}
                for key in tiles:
                    tile_ground = far_albedo.ground_of_tile(chain, world, name, key[0], key[1], big, textures)
                    if tile_ground is not None:
                        grid[key] = tile_ground
            offsets = [0] * 4096
            body = bytearray()
            done = 0
            missing = 0
            mean = np.zeros(3)
            for (x, y) in sorted(tiles):
                path = found.get((x, y))
                rgb = picture(chain, path, decode) if path else None
                if rgb is None:
                    missing += 1
                    continue
                colours = outer_inner(rgb)
                adt = chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
                levels = water_levels(tile_liquid(world.adt_read(adt)) if adt else np.full((128, 128), np.nan))
                if grid:
                    ground = far_albedo.vertices_of(grid, x, y)
                    # as FarWater: water over a vertex unless it lies more than a WDL height's error under it
                    heights = np.asarray(tiles[(x, y)], dtype=np.int32)
                    dry = (levels == NO_WATER) | (levels.astype(np.int32) < heights - 8)
                    use = dry & ~np.isnan(ground[:, 0])
                    colours = np.where(use[:, None], ground, colours)
                    ground_read += int(use.sum())
                vertices = np.clip(np.rint(colours), 0, 255).astype(np.uint8)
                mean += vertices.mean(0)
                offsets[y * 64 + x] = 4 + 4096 * 4 + len(body)
                body += vertices[:, ::-1].tobytes()     # B, G, R
                body += levels.astype("<i2").tobytes()
                done += 1
            if not done:
                continue
            head = (b"AFC3" if grid else b"AFC2") + struct.pack("<4096I", *offsets)
            files.append(("World\\Maps\\%s\\%s_far.bin" % (name, name), head + bytes(body)))
            print("%-28s wdl tiles %4d, coloured %4d, no picture %4d, vertices by their ground %d of %d, mean rgb %s" % (name, len(tiles), done, missing, ground_read, done * VERTICES, np.rint(mean / done).astype(int).tolist()), flush=True)
    finally:
        chain.close()
    storm.write_archive(args[0], files)
    print("wrote", args[0], len(files), "files", sum(len(d) for _, d in files), "bytes")


if __name__ == "__main__":
    main()

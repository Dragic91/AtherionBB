"""The mix the owner saw: per zone, per kind of doodad, how much of what stands draws modern. By walking every tile's placements and every map object's sets, each once by its unique id.

  python -I pipeline/tools/world_mix.py walk                the placements with their world position, area and zone: s42/walk.pkl, s42/grid.pkl on E
  python -I pipeline/tools/world_mix.py table [out.md]      the table: share by size per zone and kind, from mapping.tsv as it stands
  python -I pipeline/tools/world_mix.py area <name>         every file standing in an area, what draws it and why not

Share is by size: a placement counts for its file's height x width x its scale squared, so a big old tree counts for more than a flower. It is not pixels.
"""
import array
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world_art as art  # noqa: E402
from world_art import world, load, save, work  # noqa: E402
import world_kinds  # noqa: E402

TILE = 533.3333333
ORIGIN = 17066.6666667


def area_rows(files):
    import dbc
    t = dbc.Dbc(files.read_stock("DBFilesClient\\AreaTable.dbc"))
    return {t.u32(i, 0): (t.u32(i, 1), t.u32(i, 2), t.str(i, 11)) for i in range(t.count)}


def top_area(a, rows):
    seen = 0
    while a in rows and rows[a][1] and seen < 8:
        a = rows[a][1]
        seen += 1
    return a


def rotate(rot, local):
    """A local point through a map object's placement, as CMap::CreateMapObjDef's matrix: Z by rotation.y + pi, Y by rotation.x, X by rotation.z."""
    rz, ry, rx = math.radians(rot[1]) + math.pi, math.radians(rot[0]), math.radians(rot[2])
    x, y, z = local
    # X first: the matrix is built right to left
    y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
    x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
    x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
    return x, y, z


def cmd_walk():
    t0 = time.time()
    files = world._worker_files()
    maps = world._maps(files)
    rows = area_rows(files)
    names, name_index = [], {}

    def model_of(n):
        if n not in name_index:
            name_index[n] = len(names)
            names.append(n)
        return name_index[n]

    col = {k: array.array(c) for k, c in (("name", "I"), ("map", "H"), ("area", "H"), ("scale", "f"), ("set", "B"), ("outer", "B"), ("uid", "I"))}
    pos = array.array("f")
    grid = {}        # (map id, x, y) -> 256 area ids
    wmo_cache = {}
    tiles = 0
    dup_d = dup_w = 0

    outer_cache = {}

    def outer_doodads(name, root):
        """The doodads an outer group of a map object holds (MOGI 0x8 or 0x40, MODR): what stands outdoors in its sets."""
        if name not in outer_cache:
            found = set()
            stem_ = name[:-4]
            for index, (flags, _) in enumerate(root["mogi"]):
                if not flags & 0x48:
                    continue
                data = files.read_stock("%s_%03d.wmo" % (stem_, index)) or files.read_reforged("%s_%03d.wmo" % (stem_, index))
                if not data:
                    continue
                refs = world.wmo_group(data).get("modr")
                if refs:
                    found.update(struct.unpack("<%dH" % (len(refs) // 2), refs[:len(refs) & ~1]))
            outer_cache[name] = found
        return outer_cache[name]

    def root_of(n):
        if n not in wmo_cache:
            data = files.read_stock(n) or files.read_reforged(n)
            wmo_cache[n] = world.wmo_root(data) if data else None
        return wmo_cache[n]

    for mid, directory in sorted(maps.items()):
        wdt = files.read_stock(world.norm("World\\Maps\\%s\\%s.wdt" % (directory, directory)))
        if wdt is None:
            continue
        flagged = []
        wdt_wmo = []
        modf_names = {}
        for tag, at, size in world.map_chunks(wdt):
            if tag == "MAIN":
                for i in range(size // 8):
                    if struct.unpack_from("<I", wdt, at + i * 8)[0] & 1:
                        flagged.append((i % 64, i // 64))
            elif tag == "MWMO":
                modf_names = {0: next(iter(world.strings(wdt[at:at + size]).values()), None)}
            elif tag == "MODF":
                for i in range(size // 64):
                    name_i, uid = struct.unpack_from("<II", wdt, at + i * 64)
                    p = struct.unpack_from("<3f", wdt, at + i * 64 + 8)
                    r = struct.unpack_from("<3f", wdt, at + i * 64 + 20)
                    dset = struct.unpack_from("<H", wdt, at + i * 64 + 58)[0]
                    wdt_wmo.append((modf_names.get(0), uid, p, r, dset))
        seen_d, seen_w = set(), set()
        map_objects = []

        for wmo in wdt_wmo:
            if wmo[0]:
                map_objects.append((world.norm(wmo[0]),) + wmo[1:])
        for x, y in flagged:
            name = world.norm("World\\Maps\\%s\\%s_%d_%d.adt" % (directory, directory, x, y))
            data = files.read_stock(name) or files.read_reforged(name)
            if data is None:
                continue
            tile = world.adt_read(data)
            tiles += 1
            cells = array.array("H", [0] * 256)
            for (ix, iy), a in tile["areas"].items():
                if ix < 16 and iy < 16:
                    cells[iy * 16 + ix] = a & 0xFFFF
            grid[(mid, x, y)] = cells
            model_names = [tile["mmdx"].get(o) for o in tile.get("mmid", ())]
            wmo_list = [tile["mwmo"].get(o) for o in tile.get("mwid", ())]
            for n, uid, p, r, scale, flags in tile["mddf"]:
                if n >= len(model_names) or not model_names[n]:
                    continue
                if uid in seen_d:
                    dup_d += 1
                    continue
                seen_d.add(uid)
                col["name"].append(model_of(world.model_name(model_names[n])))
                col["map"].append(mid)
                col["area"].append(0)
                col["scale"].append(scale / 1024.0)
                col["set"].append(0)
                col["outer"].append(1)
                col["uid"].append(uid)
                pos.extend((ORIGIN - p[2], ORIGIN - p[0], p[1]))
            for rec in tile["modf"]:
                n = rec[0]
                if n >= len(wmo_list) or not wmo_list[n]:
                    continue
                if rec[1] in seen_w:
                    dup_w += 1
                    continue
                seen_w.add(rec[1])
                map_objects.append((world.norm(wmo_list[n]), rec[1], rec[2], rec[3], rec[6]))
        for root_name, uid, p, r, dset in map_objects:
            root = root_of(root_name)
            if not root:
                continue
            at = (ORIGIN - p[2], ORIGIN - p[0], p[1])
            modd, mods = root["modd"], root["mods"]
            outer = outer_doodads(root_name, root)
            # a map object shows its set 0 and the set its placement names
            indices = []
            for s in {0, dset}:
                if s < len(mods):
                    indices.extend(range(mods[s][1], min(mods[s][1] + mods[s][2], len(modd))))
            for i in indices:
                offset, local, _, scale = modd[i]
                n = root["modn"].get(offset)
                if not n:
                    continue
                q = rotate(r, local)
                col["name"].append(model_of(world.model_name(n)))
                col["map"].append(mid)
                col["area"].append(0)
                col["scale"].append(scale)
                col["set"].append(1)
                col["outer"].append(1 if i in outer else 0)
                col["uid"].append(uid)
                pos.extend((at[0] + q[0], at[1] + q[1], at[2] + q[2]))
        print("%-30s %d tiles, %d placements, %.0f s" % (directory, len(flagged), len(col["uid"]), time.time() - t0), flush=True)
    # each placement's area, by its own position: what the engine reads
    n = len(col["uid"])
    for i in range(n):
        x, y = pos[i * 3], pos[i * 3 + 1]
        tx, ty = (ORIGIN - y) / TILE, (ORIGIN - x) / TILE
        cells = grid.get((col["map"][i], int(tx), int(ty))) if tx >= 0 and ty >= 0 else None
        if cells:
            cx, cy = int((tx - int(tx)) * 16), int((ty - int(ty)) * 16)
            col["area"][i] = cells[cy * 16 + cx]
    print("%d tiles; %d placements (%d on tiles, %d in map objects' sets); the same unique id again: %d doodads, %d map objects; %d on no area" % (tiles, n, n - sum(col["set"]), sum(col["set"]), dup_d, dup_w, sum(1 for a in col["area"] if not a)))
    os.makedirs(work("s42"), exist_ok=True)
    save("s42/walk.pkl", {"names": names, "maps": maps, "areas": rows, "columns": {k: v.tobytes() for k, v in col.items()}, "pos": pos.tobytes()})
    save("s42/grid.pkl", {k: v.tobytes() for k, v in grid.items()})


def zone_names(walk):
    """A zone is the area with no parent, by name."""
    areas = walk["areas"]
    return {a: areas[top_area(a, areas)][2] for a in areas}


def load_walk():
    import numpy as np
    w = load("s42/walk.pkl")
    c = w["columns"]
    w["name"] = np.frombuffer(c["name"], dtype=np.uint32)
    w["map"] = np.frombuffer(c["map"], dtype=np.uint16)
    w["area"] = np.frombuffer(c["area"], dtype=np.uint16)
    w["scale"] = np.frombuffer(c["scale"], dtype=np.float32)
    w["set"] = np.frombuffer(c["set"], dtype=np.uint8)
    w["outer"] = np.frombuffer(c["outer"], dtype=np.uint8)
    w["pos"] = np.frombuffer(w["pos"], dtype=np.float32).reshape(-1, 3)
    z = zone_names(w)
    zones, index = [], {}
    out = np.zeros(len(w["name"]), dtype=np.uint16)
    pairs = w["map"].astype(np.uint32) << 16 | w["area"]
    for key in np.unique(pairs):
        m, a = int(key) >> 16, int(key) & 0xFFFF
        label = (z.get(a) if a else None) or w["maps"].get(m, str(m))
        if label not in index:
            index[label] = len(zones)
            zones.append(label)
        out[pairs == key] = index[label]
    w["zone"] = out
    w["zones"] = zones
    return w


def size_of(old, name):
    """Height x width of a file: how much of a view it fills at scale 1."""
    r = old.get(name)
    if not r or "error" in r:
        return 0.0
    b = r["box"]
    return max(b[5] - b[2], 0.01) * max(b[3] - b[0], b[4] - b[1], 0.01)


def reworked_names():
    """The models `retail-ground-models` holds at their own path: Blizzard's own rework of that file (retail_ground_assets.py). Its listfile, read once."""
    import storm
    from paths import WORKSPACE
    if os.path.exists(work("s42/reworked.pkl")):
        return load("s42/reworked.pkl")
    out = set()
    with storm.Archive(os.path.join(WORKSPACE, "Azeroth Core Client", "Data", "Atherion", "retail-ground-models.MPQ")) as a:
        for n in a.names():
            if n.lower().endswith(".m2"):
                out.add(n.lower().replace("/", "\\"))
    save("s42/reworked.pkl", out)
    return out


def read_mapping(path=None):
    """{(old file, palette or *, in a set): row} of mapping.tsv as it stands. A row of the first round's, with no set's column, is both."""
    rows = {}
    with open(path or os.path.join(art.MAPPING, "mapping.tsv"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue
            a = line.rstrip("\n").split("\t")
            row = {"new": a[2], "fid": int(a[3]), "scale": float(a[4]), "lift": float(a[5]), "look": a[6]}
            if len(a) > 18:
                row.update(ox=float(a[16]), oy=float(a[17]), yaw=float(a[18]))
            if len(a) > 24:
                row.update(crown_fid=int(a[20]), crown_scale=float(a[21]), crown_lift=float(a[22]), crown_x=float(a[23]), crown_y=float(a[24]))
            if len(a) > 19:
                rows[(a[0], a[1], int(a[19]))] = row
            else:
                rows[(a[0], a[1], 0)] = rows[(a[0], a[1], 1)] = row
    return rows


def zone_palettes():
    out = {}
    q = os.path.join(art.MAPPING, "zones.tsv")
    if os.path.exists(q):
        with open(q, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line and not line.startswith("#"):
                    a = line.split("\t")
                    out[a[0]] = a[1]
    return out


def shares(w, old, mapping, rework, sets=True, per_set=None):
    """{zone: {kind: [size under a row, size reworked, size old, placements under a row, reworked, old]}}, and each (zone, kind, file)'s. per_set, a dict, is filled by (zone, kind, file, in a set): a file's row on tiles says nothing of it in sets."""
    import numpy as np
    table = {}
    per_file = {}
    kinds = {}
    palettes = zone_palettes()
    sizes = np.zeros(len(w["names"]))
    for i, n in enumerate(w["names"]):
        kinds[i] = world_kinds.kind_of(n)
        sizes[i] = size_of(old, n)
    take = np.nonzero(w["set"] == 0)[0] if not sets else np.arange(len(w["name"]))
    order = take[np.lexsort((w["set"][take], w["name"][take], w["zone"][take]))]
    name, zone, inset = w["name"][order], w["zone"][order], w["set"][order]
    scale2 = (w["scale"][order].astype(np.float64)) ** 2
    weight = sizes[name] * scale2
    n = len(order)
    edges = np.nonzero((name[1:] != name[:-1]) | (zone[1:] != zone[:-1]) | (inset[1:] != inset[:-1]))[0] + 1
    starts = np.concatenate([[0], edges])
    stops = np.concatenate([edges, [n]])
    for a, b in zip(starts, stops):
        ni, zi = int(name[a]), int(zone[a])
        fname, zname = w["names"][ni], w["zones"][zi]
        kind = kinds[ni]
        s = float(weight[a:b].sum())
        c = int(b - a)
        if (fname, palettes.get(zname), int(inset[a])) in mapping or (fname, "*", int(inset[a])) in mapping:
            cls = 0
        elif fname in rework:
            cls = 1
        else:
            cls = 2
        row = table.setdefault(zname, {}).setdefault(kind, [0.0, 0.0, 0.0, 0, 0, 0])
        row[cls] += s
        row[cls + 3] += c
        if per_set is not None:
            per_set[(zname, kind, fname, int(inset[a]))] = (cls, s, c)
        was = per_file.get((zname, kind, fname), (cls, 0.0, 0))
        per_file[(zname, kind, fname)] = (min(cls, was[0]), s + was[1], c + was[2])
    return table, per_file


def share_of(row, rework=True):
    total = row[0] + row[1] + row[2]
    return (row[0] + (row[1] if rework else 0)) / total if total else None


def table_text(w, table):
    totals = {}
    for z, kinds in table.items():
        for k, r in kinds.items():
            t = totals.setdefault(k, [0.0] * 6)
            for i in range(6):
                t[i] += r[i]
    kinds = list(world_kinds.LOOK_KINDS)
    lines = ["| Kind | Placed | Under a row | Blizzard's rework at its path | Old | Modern by placements | by size | Rows alone, by size |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for k in kinds + ["structure", "underwater", "critter", "other"]:
        t = totals.get(k)
        if not t:
            continue
        count = t[3] + t[4] + t[5]
        lines.append("| %s | %d | %d | %d | %d | %.0f%% | %.0f%% | %.0f%% |" % (k, count, t[3], t[4], t[5], 100.0 * (t[3] + t[4]) / max(count, 1), 100.0 * share_of(t), 100.0 * share_of(t, False)))
    lines.append("")
    lines.append("| Zone | Placed |" + "".join(" %s |" % k for k in kinds))
    lines.append("|---|---:|" + "---:|" * len(kinds))
    for z, row in sorted(table.items(), key=lambda kv: -sum(r[3] + r[4] + r[5] for r in kv[1].values())):
        cells = []
        for k in kinds:
            r = row.get(k)
            cells.append(" %.0f |" % (100.0 * share_of(r)) if r and (r[3] + r[4] + r[5]) and share_of(r) is not None else " |")
        lines.append("| %s | %d |%s" % (z, sum(r[3] + r[4] + r[5] for r in row.values()), "".join(cells)))
    return "\n".join(lines)


def cmd_table(out=None, sets="sets"):
    w = load_walk()
    old = load("old.pkl")
    table, _ = shares(w, old, read_mapping(), reworked_names(), sets != "tiles")
    text = table_text(w, table)
    if out:
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")
    print(text)


def cmd_area(wanted):
    """Every file standing in an area or zone by name, biggest first."""
    import numpy as np
    w = load_walk()
    old = load("old.pkl")
    mapping = read_mapping()
    rework = reworked_names()
    palettes = zone_palettes()
    labels = zone_names(w)
    keep = {a for a, r in w["areas"].items() if r[2].lower() == wanted.lower()}
    for a in w["areas"]:
        seen, q = 0, a
        while q in w["areas"] and seen < 8:
            if q in keep:
                keep.add(a)
                break
            q = w["areas"][q][1]
            seen += 1
    at = np.nonzero(np.isin(w["area"], np.array(sorted(keep), dtype=np.uint16)))[0]
    rows = {}
    for i in at:
        n = w["names"][w["name"][i]]
        r = rows.setdefault(n, [0, 0.0, 0])
        r[0] += 1
        r[1] += size_of(old, n) * float(w["scale"][i]) ** 2
        r[2] += int(w["set"][i])
    print("%s: areas %s, %d placements, %d files" % (wanted, sorted(keep), len(at), len(rows)))
    for n, (c, s, inset) in sorted(rows.items(), key=lambda kv: -kv[1][1]):
        z = mapping.get((n, "*", 0)) or next((mapping.get((n, p, 0)) for p in {palettes.get(labels.get(a)) for a in keep}), None)
        print("%-7s %-7s %6d %9.0f %4d %s -> %s" % (world_kinds.kind_of(n), "row" if z else "rework" if n in rework else "OLD", c, s, inset, n, z["new"].rsplit("/", 1)[-1] if z else ""))


def cmd_walls(*args):
    """Where a player can stop against nothing: each row's wall (stock's collision, the wall a walker meets, 0.3 to 3 yd up) and step (a surface 1 to 6 yd up) against what is drawn, 95th percentile of points, at the scale most of its placements stand. By rows and placements in bands, the worst by name. A sampled read that reads high, never low."""
    import world_palette
    rows = world_palette.walls_of_the_table(load("old.pkl"))
    old = load("old.pkl")
    bands = (0.0, 1.0, 2.0, 3.5, 5.0, 7.5, 10.0, 1e9)

    def table(field, these):
        out = [[0, 0] for _ in bands[1:]]
        none = [0, 0]
        for r in these:
            v = r.get(field)
            if v is None:
                none[0] += 1
                none[1] += r["placed"]
                continue
            for i in range(len(out)):
                if bands[i] <= v < bands[i + 1]:
                    out[i][0] += 1
                    out[i][1] += r["placed"]
                    break
        return out, none

    print("| Read | Rows | Placements | no surface: rows | placements |" + "".join(" %g to %g yd |" % (bands[i], bands[i + 1]) if bands[i + 1] < 1e8 else " %g yd up |" % bands[i] for i in range(len(bands) - 1)))
    print("|---|---:|---:|---:|---:|" + "---:|" * (len(bands) - 1))
    tall = [r for r in rows if r["kind"] == "tree" and old[r["old"]]["box"][5] >= 30.0]
    giant = [r for r in rows if r["kind"] == "tree" and old[r["old"]]["box"][5] >= 100.0]
    for label, these in (("every row", rows), ("trees 30 yd up", tall), ("trees 100 yd up", giant)):
        for field, word in (("wall", "wall"), ("gap", "step")):
            out, none = table(field, these)
            print("| %s, %s | %d | %d | %d | %d |%s" % (label, word, len(these), sum(r["placed"] for r in these), none[0], none[1], "".join(" %d rows, %d |" % tuple(x) for x in out)))
    worst = sorted((r for r in rows if r.get("wall") is not None), key=lambda r: -r["wall"])[:12]
    print("")
    print("Worst walls:", ", ".join("%s in %s %.1f yd (%d)" % (r["old"].rsplit("\\", 1)[-1][:-3], r["zone"], r["wall"], r["placed"]) for r in worst))
    worst = sorted((r for r in rows if r.get("gap") is not None), key=lambda r: -r["gap"])[:12]
    print("Worst steps:", ", ".join("%s in %s %.1f yd (%d)" % (r["old"].rsplit("\\", 1)[-1][:-3], r["zone"], r["gap"], r["placed"]) for r in worst))
    # the limits, read of what the table now holds, a sunk row and a crown's trunk as they stand
    past = [r for r in rows if r["why"] or (r.get("wall") or 0.0) > world_palette.WALL_MOST or (r.get("gap") or 0.0) > world_palette.STEP_MOST]
    bare = [r for r in rows if r.get("wall") is None and r["placed"]]
    print("the walls: %d rows read of the tree's table at each row's largest placement, %d past %g yd of wall, %g of step, or what a player meets; %d rows (%d placements) whose stock file has no wall a walker meets, so not judged by a wall" % (len(rows), len(past), world_palette.WALL_MOST, world_palette.STEP_MOST, len(bare), sum(r["placed"] for r in bare)))
    for r in past[:60]:
        print(" WALL %s in %s%s, placed %d, %s: wall %s, step %s" % (r["old"].rsplit("\\", 1)[-1], r["zone"], " in sets" if r["inset"] else "", r["placed"], r["why"] or "past the most", r["wall"], r["gap"]))
    return 1 if past else 0


FLOAT_MORE = 0.75       # yards: how much further off the ground a drawn base may stand than the old one did at the same placement
FLOAT_SHARE = 0.02      # of a row's placements past it: a slope's few are a judgement, a row that always floats is not


def ground_grid(tile):
    """A tile's ground on its 129 x 129 outer vertices, by a tile's own coordinates: row along z, column along x. NaN where a chunk has none."""
    import numpy as np
    grid = np.full((129, 129), np.nan, dtype=np.float32)
    for (ix, iy), h in tile["heights"].items():
        if h is None or ix > 15 or iy > 15:
            continue
        base, vals = h
        v = np.asarray(vals, dtype=np.float32)
        for row in range(9):
            grid[iy * 8 + row, ix * 8:ix * 8 + 9] = base + v[row * 17:row * 17 + 9]
    return grid


def floats(grid, x0, z0, px, pz, py, low, radius):
    """Over the placements: how far a base's lowest point stands above the ground under it, the worst of 8 directions at its radius. A cell's ground by its nearest vertex."""
    import numpy as np
    worst = np.zeros(len(px), dtype=np.float32)
    for a in range(8):
        ang = a * math.pi / 4
        gx = np.clip(((px + radius * math.cos(ang) - x0) / (TILE / 128.0) + 0.5).astype(np.int64), 0, 128)
        gz = np.clip(((pz + radius * math.sin(ang) - z0) / (TILE / 128.0) + 0.5).astype(np.int64), 0, 128)
        gap = py + low - grid[gz, gx]
        gap = np.where(np.isnan(gap), 0.0, gap)
        worst = np.maximum(worst, gap)
    return worst


def cmd_ground(*args):
    """Nothing floats: every tile's placement under a row against its own tile's ground: how far the drawn base stands above the ground beside it, against how far the old file's did, at the same place. Tilted placements are read as upright. Exit 1 on a row past the limit."""
    import numpy as np
    w = load_walk()
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    palettes = zone_palettes()
    # the tree's own table; --working the work folder's, while settle moves it
    if "--working" in args:
        by = {(r["old"], r["zone"]): r for r in load("s42/rows.pkl") if not r.get("inset")}
    else:
        by = {(o, z): r for (o, z, i), r in read_mapping().items() if not i}
    # a row the catalogue can't read would be skipped below: it is a fault here, as is reading nothing at the end
    unread = [k for k, r in by.items() if not old.get(k[0]) or not cat.get(r["new"])]
    zone_pal = np.array([palettes.get(z, "") for z in w["zones"]], dtype=object)
    names = w["names"]
    files = world._worker_files()
    tile_only = np.nonzero(w["set"] == 0)[0]
    tx = ((ORIGIN - w["pos"][tile_only, 1]) / TILE).astype(np.int32)
    ty = ((ORIGIN - w["pos"][tile_only, 0]) / TILE).astype(np.int32)
    keys = (w["map"][tile_only].astype(np.int64) << 16) | (tx.astype(np.int64) << 8) | ty
    order = np.argsort(keys, kind="stable")
    keys_sorted = keys[order]
    edges = np.nonzero(keys_sorted[1:] != keys_sorted[:-1])[0] + 1
    tally = {}
    for a, b in zip(np.concatenate([[0], edges]), np.concatenate([edges, [len(order)]])):
        k = int(keys_sorted[a])
        mid, x, y = k >> 16, (k >> 8) & 0xFF, k & 0xFF
        at = tile_only[order[a:b]]
        directory = w["maps"].get(mid)
        if directory is None:
            continue
        name = world.norm("World\\Maps\\%s\\%s_%d_%d.adt" % (directory, directory, x, y))
        data = files.read_stock(name) or files.read_reforged(name)
        if not data:
            continue
        grid = ground_grid(world.adt_read(data))
        x0, z0 = x * TILE, y * TILE
        px = ORIGIN - w["pos"][at, 1]
        pz = ORIGIN - w["pos"][at, 0]
        py = w["pos"][at, 2]
        scale = w["scale"][at]
        pal = zone_pal[w["zone"][at]]
        nm = w["name"][at]
        pairs = {}
        for i in range(len(at)):
            pairs.setdefault((int(nm[i]), pal[i]), []).append(i)
        for (ni, palette), idx in pairs.items():
            r = by.get((names[ni], palette))
            if not r:
                continue
            o = old.get(names[ni])
            c = cat.get(r["new"])
            if not o or not c:
                continue
            idx = np.array(idx)
            s_ = scale[idx]
            old_low = o["box"][2] * s_
            new_low = (c["box"][2] * r["scale"] + r["lift"]) * s_
            old_r = (o.get("base_radius", 0.0) + math.hypot(*o["base_xy"])) * s_
            new_r = (c.get("base_radius", 0.0) * r["scale"] + math.hypot(*o["base_xy"])) * s_
            before = floats(grid, x0, z0, px[idx], pz[idx], py[idx], old_low, old_r)
            after = floats(grid, x0, z0, px[idx], pz[idx], py[idx], new_low, new_r)
            t = tally.setdefault((names[ni], palette), [0, 0, 0.0, []])
            t[0] += len(idx)
            # a giant's roots are its height's: 2% of what stands, a yard's three quarters at least
            t[1] += int((after > before + np.maximum(FLOAT_MORE, 0.02 * o["box"][5] * s_)).sum())
            t[2] = max(t[2], float((after - before).max()))
            t[3].append(((after - before) / np.maximum(s_, 0.05)).astype(np.float32))
    bad = {k: v[:3] + [float(np.percentile(np.concatenate(v[3]), 98))] for k, v in tally.items() if v[1] > FLOAT_SHARE * v[0] and v[1] > 3}
    total, over = sum(v[0] for v in tally.values()), sum(v[1] for v in tally.values())
    print("the ground: %d placements under %d rows, %d stand over %.2f yd further off the ground than the old file; %d rows past %.0f%%" % (total, len(tally), over, FLOAT_MORE, len(bad), FLOAT_SHARE * 100))
    for k in unread[:20]:
        print(" FLOATS unread, a row no file reads: %s in %s" % (k[0].rsplit("\\", 1)[-1], k[1]))
    if not tally:
        print(" FLOATS unread: no placement read at all")
    for (n, palette), v in sorted(bad.items(), key=lambda kv: -kv[1][1])[:40]:
        print(" FLOATS %s in %s: %d of %d, worst %.1f yd" % (n.rsplit("\\", 1)[-1], palette, v[1], v[0], v[2]))
    if len(bad) > 40:
        print(" FLOATS and %d rows more" % (len(bad) - 40))
    save("s42/floats.pkl", bad)
    return 1 if bad or unread or not tally else 0


def table_against_mapping(rows, mapping, numbers):
    """What differs between a pack's table and the tree's mapping.tsv: a row one has and the other hasn't, its file, scale, lift, offset, turn. A stale pack would pass every other check: they read one or the other."""
    out = []
    want = {art.row_key({"old": o, "zone": z, "inset": i}, numbers): r for (o, z, i), r in mapping.items()}
    have = {r["key"]: r for r in rows}
    for key in sorted(set(want) - set(have))[:20]:
        out.append("in mapping.tsv, not the pack: %s" % key)
    for key in sorted(set(have) - set(want))[:20]:
        out.append("in the pack, not mapping.tsv: %s" % key)
    out += ["and %d rows more" % (len(set(want) ^ set(have)) - 40)] if len(set(want) ^ set(have)) > 40 else []
    for key in sorted(set(want) & set(have)):
        a, b = want[key], have[key]
        fid = os.path.basename(art.root_name(b["drawn"]).replace("\\", "/")).split(".")[0]
        if fid != str(a["fid"]):
            out.append("%s: draws %s, mapping.tsv says %d" % (key, fid, a["fid"]))
        for field in ("scale", "lift", "ox", "oy", "yaw"):
            if field in a and abs(a[field] - b[field]) > 0.001:
                out.append("%s: %s %g, mapping.tsv says %g" % (key, field, b[field], a[field]))
        # a crown: its file and where it hangs
        if "crown_fid" in a:
            crown = os.path.basename(art.root_name(b["crown"]).replace("\\", "/")).split(".")[0] if b["crown"] else "0"
            if crown != str(a["crown_fid"]):
                out.append("%s: a crown %s, mapping.tsv says %d" % (key, crown, a["crown_fid"]))
            elif a["crown_fid"]:
                for field in ("crown_scale", "crown_lift", "crown_x", "crown_y"):
                    if abs(a[field] - b[field]) > 0.001:
                        out.append("%s: %s %g, mapping.tsv says %g" % (key, field, b[field], a[field]))
    return out


def stock_kept(folder, mapping):
    """Stock's collision is kept only if no pack holds a file at an old file's path: every name a pack holds that an old file of the table, or its skin, also has."""
    import storm
    olds = {o.lower().replace("/", "\\") for (o, z, i) in mapping}
    olds |= {o[:-3] + "00.skin" for o in olds}
    out = []
    for n in sorted(os.listdir(folder)):
        if n.lower().startswith("world-art-") and n.lower().endswith(".mpq"):
            with storm.Archive(os.path.join(folder, n)) as a:
                for name in a.names():
                    if name.lower().replace("/", "\\") in olds:
                        out.append("%s holds %s: an old file's own path, stock's collision would not stand" % (n, name))
    return out


def cmd_check(*args):
    """The owner's number: no zone left mixed in a kind. Every file standing old in a kind a zone's palette holds must carry its reason, by name, and a zone's share is printed; with --mutate a reason's loss must fail. Exit 1 on an old file with no reason."""
    w = load_walk()
    old = load("old.pkl")
    mapping = read_mapping()
    rework = reworked_names()
    per_set = {}
    table, per_file = shares(w, old, mapping, rework, per_set=per_set)
    # the reasons are the table's, in the tree beside it: never the work folder's, which may be of another table
    named = {}
    with open(os.path.join(art.MAPPING, "stayed.tsv"), encoding="utf-8") as f:
        for line in f:
            if not line.startswith("#") and line.strip():
                palette, name, inset, why = line.rstrip("\n").split("\t", 3)
                named[(palette, name, int(inset))] = why
    palettes = zone_palettes()

    def faults(reasons):
        out = []
        for (zone, kind, fname, inset), (cls, size, count) in per_set.items():
            if cls == 2 and kind in world_kinds.LOOK_KINDS and palettes.get(zone) and (palettes[zone], fname, inset) not in reasons:
                out.append((zone, kind, fname, inset, count))
        return out

    bad = faults(named)
    mixed = {}
    total = {}
    for zone, row in table.items():
        for kind, r in row.items():
            if kind not in world_kinds.LOOK_KINDS or not (r[3] + r[4] + r[5]):
                continue
            share = share_of(r)
            total[kind] = total.get(kind, 0) + 1
            if share is not None and 0.1 < share < 0.9:
                mixed.setdefault(kind, []).append((zone, round(100 * share)))
    print("zones by kind, mixed (10% to 90% modern by size) of those that hold it:")
    for kind in world_kinds.LOOK_KINDS:
        print(" %-7s %d of %d" % (kind, len(mixed.get(kind, ())), total.get(kind, 0)))
    print("old files with no reason named: %d" % len(bad))
    for row in bad[:20]:
        print(" UNNAMED", row)
    code = 1 if bad else 0
    # the packs against the tree: one table
    import storm
    numbers = art.palette_numbers()
    folder = os.environ.get("ATHERION_WORLD_ART_PACKS") or art.PACKS
    with storm.Archive(os.path.join(folder, "world-art-tables.MPQ")) as t:
        pack_rows = art.read_table(t.read(art.TABLE))
    differ = table_against_mapping(pack_rows, mapping, numbers)
    differ += stock_kept(folder, mapping)
    print("the packs' table against mapping.tsv, crowns and stock's collision too: %d rows against %d, %d differ" % (len(pack_rows), len(mapping), len(differ)))
    for line in differ[:20]:
        print(" PACKDIFF", line)
    code = 1 if differ else code
    # the game folder's own: what a player has. Before a deploy it is the last table: said, and a fault only with --deployed
    game = os.path.join(os.environ.get("ATHERION_GAME", os.path.join(__import__("paths").WORKSPACE, "Azeroth Core Client")), "Data", "Atherion")
    if os.path.exists(os.path.join(game, "world-art-tables.MPQ")):
        with storm.Archive(os.path.join(game, "world-art-tables.MPQ")) as t:
            game_rows = art.read_table(t.read(art.TABLE))
        deployed = table_against_mapping(game_rows, mapping, numbers) + stock_kept(game, mapping)
        print("the game folder's packs against mapping.tsv: %d rows, %d differ%s" % (len(game_rows), len(deployed), "" if "--deployed" in args else ": the last deploy, not this table, so said only; --deployed faults it"))
        if "--deployed" in args:
            for line in deployed[:20]:
                print(" PACKDIFF deployed:", line)
            code = 1 if deployed else code
    elif "--deployed" in args:
        print(" PACKDIFF deployed: no world-art-tables.MPQ in %s" % game)
        code = 1
    if "--mutate" in args:
        # a reason lost must show
        some = next(((p, n, i) for (z, k, n, i), (c, s, m) in per_set.items() for p in [palettes.get(z)] if c == 2 and k in world_kinds.LOOK_KINDS and p), None)
        less = dict(named)
        less.pop(some, None)
        caught = len(faults(less)) > len(bad)
        print(" mutated, a reason lost: %s" % ("caught" if caught else "THE CHECK DID NOT FAIL"))
        # a reason under the other set flag is no reason: every row with a reason under the other flag, lost
        both = {k for k in named if (k[0], k[1], 1 - k[2]) in named}
        other = {k: v for k, v in named.items() if k not in both or k[2] == 0}
        flag = len(faults(other)) > len(bad)
        print(" mutated, the reasons of one set flag lost where the other has one: %s" % ("caught" if flag else "THE CHECK DID NOT FAIL"))
        caught = caught and flag
        # a stale pack must show: a row gone, a scale moved
        gone = table_against_mapping(pack_rows[1:], mapping, numbers)
        moved_rows = [dict(r) for r in pack_rows]
        moved_rows[0]["scale"] *= 1.1
        far = table_against_mapping(moved_rows, mapping, numbers)
        crowned_at = next((i for i, r in enumerate(pack_rows) if r["crown"]), None)
        if crowned_at is not None:
            moved_rows = [dict(r) for r in pack_rows]
            moved_rows[crowned_at]["crown_lift"] += 1.0
            if not len(table_against_mapping(moved_rows, mapping, numbers)) > len(differ):
                far = []
        stale = len(gone) > len(differ) and len(far) > len(differ)
        print(" mutated, a pack's row gone, a pack's scale moved, a crown moved: %s" % ("caught" if stale else "THE CHECK DID NOT FAIL"))
        caught = caught and stale
        # a row lost must show in the shares
        key = next(iter(mapping))
        fewer = dict(mapping)
        fewer.pop(key)
        t2, f2 = shares(w, old, fewer, rework)
        moved = sum(v[2] for v in f2.values() if v[0] == 2) > sum(v[2] for v in per_file.values() if v[0] == 2)
        print(" mutated, a row lost: %s" % ("caught" if moved else "THE MEASURE DID NOT MOVE"))
        if not caught or not moved:
            code = 1
    return code


COST_PLACES = (("Northshire", 0, -8913, -130), ("Goldshire", 0, -9458, 52), ("Duskwood", 0, -10600, -500), ("Teldrassil", 1, 10130, 1000), ("Grizzly Hills", 571, 3800, -3600), ("Stormwind", 0, -8830, 620))


def cmd_cost():
    """Over a place's placements within 350 and 1,000 yd: triangles, batches, bones and texture memory of the distinct files, what stood and what the table draws. A sum of what stands, not of what a client draws: no cull in it. The frame is read in pairs, rendering/world_art_ab.py."""
    import numpy as np
    w = load_walk()
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    oc = load("colours_old.pkl")
    nc = load("colours_new.pkl")
    rows = {(r["old"], r["zone"], r.get("inset", 0)): r for r in load("s42/rows.pkl")}
    palettes = zone_palettes()
    print("| Place, yards | Placed | Under a row | Triangles | Batches | Bones | Texture MB |")
    print("|---|---:|---:|---|---|---|---|")
    for name, mid, x, y in COST_PLACES:
        d2 = (w["pos"][:, 0] - x) ** 2 + (w["pos"][:, 1] - y) ** 2
        for radius in (350, 1000):
            at = np.nonzero((w["map"] == mid) & (d2 < radius * radius))[0]
            before = dict(tris=0, batches=0, bones=0)
            after = dict(before)
            tex0, tex1 = {}, {}
            under = 0
            keys, counts = np.unique(np.stack([w["name"][at], w["zone"][at], w["set"][at]], axis=1), axis=0, return_counts=True)
            for (ni, zi, inset), c in zip(keys, counts):
                n = w["names"][int(ni)]
                o = old.get(n)
                if not o or "error" in o:
                    continue
                l0 = (o["lods"] or [None])[0] or {"tris": 0, "batches": 0}
                before["tris"] += l0["tris"] * c
                before["batches"] += l0["batches"] * c
                before["bones"] += o["bones"] * c
                tex0[n] = oc.get(n, {}).get("memory", 0)
                r = rows.get((n, palettes.get(w["zones"][int(zi)]), int(inset)))
                if r:
                    under += int(c)
                    nr = cat[r["new"]]
                    level = nr["lods"][r.get("level", 0)] or nr["lods"][0]
                    after["tris"] += level["tris"] * c
                    after["batches"] += level["batches"] * c
                    after["bones"] += nr["bones"] * c
                    tex1[r["new"]] = nc[r["new"]]["memory"]
                    if r.get("crown"):
                        cr = cat[r["crown"]]
                        cl = cr["lods"][r.get("crown_level", 0)] or cr["lods"][0]
                        after["tris"] += cl["tris"] * c
                        after["batches"] += cl["batches"] * c
                        after["bones"] += cr["bones"] * c
                        tex1[r["crown"]] = nc[r["crown"]]["memory"]
                else:
                    after["tris"] += l0["tris"] * c
                    after["batches"] += l0["batches"] * c
                    after["bones"] += o["bones"] * c
                    tex1[n] = tex0[n]
            print("| %s, %d | %d | %d | %d to %d | %d to %d | %d to %d | %.0f to %.0f |" % (name, radius, len(at), under, before["tris"], after["tris"], before["batches"], after["batches"], before["bones"], after["bones"], sum(tex0.values()) / 1048576.0, sum(tex1.values()) / 1048576.0))


def surface_points(idx, verts, per_yard=6.0, most=6000, seed=5):
    """Points on every triangle of a collision, by area: what the other side's walls are read against. None where it has no area."""
    import numpy as np
    v = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
    t = np.asarray(idx, dtype=np.int64).reshape(-1, 3)
    if not len(t):
        return None
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    if area.sum() <= 0:
        return None
    rng = np.random.default_rng(seed)
    n = int(min(most, area.sum() * per_yard + len(t)))
    chosen = rng.choice(len(t), size=n, p=area / area.sum())
    r1, r2 = rng.random(n)[:, None], rng.random(n)[:, None]
    q = np.sqrt(r1)
    return np.concatenate([(1 - q) * a[chosen] + q * (1 - r2) * b[chosen] + q * r2 * c[chosen], v])


def directed(points, cloud, scale):
    """How far the worst of some points (all but 5%) lies from another surface, in yards at a placement's scale: 0 where there are none, inf where there is no other surface."""
    import numpy as np
    if points is None or not len(points):
        return 0.0
    if cloud is None:
        return float("inf")
    best = np.array([np.min(np.sum((cloud - q) ** 2, axis=1)) for q in points])
    return float(np.percentile(np.sqrt(best), 95)) * scale


def cmd_realm(*args):
    """What the realm doesn't see. AzerothCore's vmaps and mmaps are cut from stock's files, so line of sight, a creature's path and a spell's reach stand on stock's collision while a client
    collides with the drawn file's own (world_art.table_blob). Per row of the tree's mapping.tsv, at the scale most of its placements stand (--largest: its largest placement's): stock's walls (0.3 to 3 yd up) against the drawn collision's surface,
    where the realm holds a wall the client walks through; the drawn collision's walls against stock's surface, where the client stops and the realm holds nothing; and the boxes' sides apart.
    A sampled read: high by the points' spacing, never low. Nothing is changed: the realm's to rebuild."""
    import numpy as np
    import world_palette
    mapping = read_mapping(next((a for a in args if not a.startswith("--")), None))
    cat = load("catalogue.pkl")
    by_fid = {r["fid"]: (n, r) for n, r in cat.items() if "error" not in r}
    pairs = world_palette.placed_pairs()
    files = art.world._worker_files()
    stock, own = {}, {}
    out = []
    for (name, zone, inset), r in sorted(mapping.items()):
        info = pairs.get((zone, name, inset))
        if not info:
            continue
        if name not in stock:
            data = files.read_stock(name)
            m = art.world.Model(data) if data else None
            idx, verts = m.collision() if m else ((), ())
            box = m.coll_bounds()[0] if m else (0.0,) * 6
            stock[name] = (art.walkable_points_of(idx, verts)[1] if len(idx) else None, surface_points(idx, verts) if len(idx) else None, box if len(idx) else None)
        if r["fid"] not in own:
            own[r["fid"]] = art.drawn_collision(art.drawn_bytes(r["fid"])) if r["fid"] in by_fid and by_fid[r["fid"]][1].get("coll_tris") else None
        coll = own[r["fid"]]
        row = {"old": name, "zone": zone, "inset": inset, "kind": world_kinds.kind_of(name), "placed": info["placed"], "largest": info["largest"]}
        s_walls, s_surface, s_box = stock[name]
        if coll is None or s_box is None:
            # a drawn file with none keeps stock's; stock's with none keeps none (world_art.drawn_collision): the realm's own either way
            row.update(drawn=False, realm_wall=0.0, client_wall=0.0, sides=0.0, held=coll is not None)
            out.append(row)
            continue
        f = art.row_floats(dict(r, yaw=r.get("yaw", 0)))
        pos_b, idx_b, _, box, _ = art.moved_collision(coll, f)
        verts = np.frombuffer(pos_b, dtype="<f4").astype(np.float64)
        idx = np.frombuffer(idx_b, dtype="<u2")
        d_walls = art.walkable_points_of(idx, verts)[1]
        d_surface = surface_points(idx, verts)
        k = info["largest"] if "--largest" in args else info["typical"]
        row.update(drawn=True, held=False, realm_wall=directed(s_walls, d_surface, k), client_wall=directed(d_walls, s_surface, k),
                   sides=max(abs(a - b) for a, b in zip(box, s_box)) * k)
        out.append(row)
    bands = (0.0, 0.25, 1.0, 2.0, 5.0, 10.0, float("inf"))
    drawn = [r for r in out if r["drawn"]]
    print("the realm against the client: %d rows of mapping.tsv, %d placements; %d rows (%d placements) collide with their drawn file's own, %d (%d) keep stock's, as the realm's vmaps are" % (
        len(out), sum(r["placed"] for r in out), len(drawn), sum(r["placed"] for r in drawn), len(out) - len(drawn), sum(r["placed"] for r in out if not r["drawn"])))
    held = [r for r in out if r["held"]]
    print("of those keeping stock's, %d rows (%d placements) draw a file with collision over a stock file with none: held to none, so no wall rises where 3.3.5's map and the realm have none" % (len(held), sum(r["placed"] for r in held)))
    print("| Read, yards at %s | " % ("the largest placement" if "--largest" in args else "the typical placement's scale") + " | ".join("%g to %g" % (bands[i], bands[i + 1]) if bands[i + 1] < 1e9 else "%g up" % bands[i] for i in range(len(bands) - 1)) + " |")
    print("|---|" + "---:|" * (len(bands) - 1))
    for field, word in (("realm_wall", "stock's wall the client walks through (the realm holds it)"), ("client_wall", "the drawn wall the realm doesn't hold (the client stops)"), ("sides", "the boxes' sides apart")):
        cells = []
        for i in range(len(bands) - 1):
            these = [r for r in drawn if bands[i] <= r[field] < bands[i + 1] or (bands[i + 1] == float("inf") and r[field] == float("inf"))]
            cells.append("%d rows, %d" % (len(these), sum(r["placed"] for r in these)))
        print("| %s | %s |" % (word, " | ".join(cells)))
    for field in ("realm_wall", "client_wall"):
        vals = np.array([min(r[field], 1e6) for r in drawn for _ in range(1)])
        weights = np.array([r["placed"] for r in drawn])
        if len(vals):
            order = np.argsort(vals)
            cum = np.cumsum(weights[order]) / weights.sum()
            print("%s: by placements, median %.2f yd, 90%% %.2f, worst %.2f" % (field, vals[order][np.searchsorted(cum, 0.5)], vals[order][min(np.searchsorted(cum, 0.9), len(vals) - 1)], vals.max()))
    for field in ("realm_wall", "client_wall"):
        worst = sorted(drawn, key=lambda r: -min(r[field], 1e6))[:12]
        print("worst %s: %s" % (field, ", ".join("%s in %s %.1f yd (%d)" % (r["old"].rsplit("\\", 1)[-1][:-3], r["zone"], r[field], r["placed"]) for r in worst)))
    by_kind = {}
    for r in drawn:
        k = by_kind.setdefault(r["kind"], [0, 0, 0])
        k[0] += 1
        k[1] += r["placed"]
        k[2] += r["placed"] if max(r["realm_wall"], r["client_wall"]) > 1.0 else 0
    print("by kind, rows, placements, placements past a yard either way: " + ", ".join("%s %d, %d, %d" % (k, *v) for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1][1])))
    if "--save" in args:
        save("s42/realm.pkl", out)
    return 0


COMMANDS = {"walk": cmd_walk, "table": cmd_table, "area": cmd_area, "ground": cmd_ground, "check": cmd_check, "cost": cmd_cost, "walls": cmd_walls, "realm": cmd_realm}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    sys.exit(COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0)

"""Retail's ground and props in place of ours, file by file: every terrain layer, ground clutter, every placed doodad.

  python -I pipeline/tools/retail_ground_assets.py tiles      retail's own tile of each 3.3.5 tile: shape, layers, height maps, placements, written a row at a time
  python -I pipeline/tools/retail_ground_assets.py summary    what the rest asks of those tiles, kept small
  python -I pipeline/tools/retail_ground_assets.py terrain    every terrain layer against retail's file of the same name, with _s and _h
  python -I pipeline/tools/retail_ground_assets.py clutter    GroundEffectTexture and GroundEffectDoodad against retail's rows
  python -I pipeline/tools/retail_ground_assets.py clutter_tables  the rows taken and kept
  python -I pipeline/tools/retail_ground_assets.py props      every doodad M2 the world places against retail's: has it been reworked
  python -I pipeline/tools/retail_ground_assets.py textures   the textures only doodads name, against retail's
  python -I pipeline/tools/retail_ground_assets.py collision  Reforged's doodads' collision surfaces against stock's
  python -I pipeline/tools/retail_ground_assets.py choose     the choice for every file, with its reason
  python -I pipeline/tools/retail_ground_assets.py collision2  what a player can meet on the doodads retail's file cannot replace, then choose again
  python -I pipeline/tools/retail_ground_assets.py additions  what retail places where the ground is unchanged and we do not: each with its verdict
  python -I pipeline/tools/retail_ground_assets.py pack [folder]  Data/Atherion/retail-ground-*.MPQ, or a test folder given
  python -I pipeline/tools/retail_ground_assets.py list [text]  every choice with its reason, filtered by text

Run in that order. Every job runs one file at a time in one process and holds under 1 GB; none starts under 3 GB free.

Stream S's pipeline/tools/retail_world_assets.py owns map objects and their textures, and the walk: which files the world
reaches. This tool reads that walk and its readers and adds what is the ground's. Nothing is converted: Blizzard's bytes at the
path the world names. Shapes never change: no tile, height, hole or chunk of retail's is taken, and nothing in a tile is
edited. A check that fails keeps the current file. Results and intermediates: pipeline/work/retail_ground.
"""
import hashlib
import os
import pickle
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import GAME_DATA, ROOT, WORK as _WORK, WORKSPACE  # noqa: E402

try:
    import retail_world_assets as world
except ImportError:     # Stream S's tree until its tool is on main
    sys.path.insert(0, os.path.join(WORKSPACE, "lanes", "sky", "pipeline", "tools"))
    import retail_world_assets as world
import retail_cdn  # noqa: E402

WORK = os.path.join(_WORK, "retail_ground")


def _path(name):
    return os.path.join(WORK, name)


def save(name, value):
    os.makedirs(WORK, exist_ok=True)
    with open(_path(name) + ".tmp", "wb") as f:
        pickle.dump(value, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(_path(name) + ".tmp", _path(name))


def load(name):
    with open(_path(name), "rb") as f:
        return pickle.load(f)


def world_load(name):
    """A result of Stream S's tool: this tree's, or the lane it ran in."""
    for folder in (world.WORK, os.path.join(WORKSPACE, "lanes", "sky", "pipeline", "work", "retail_world")):
        if os.path.exists(os.path.join(folder, name)):
            with open(os.path.join(folder, name), "rb") as f:
                return pickle.load(f)
    raise FileNotFoundError(name)


def listfile(wanted=None, prefix=None):
    """({normalised path: FileDataID}, {FileDataID: normalised path}) of the lines a set of names or a path prefix asks for; the file
    is read a line at a time and the whole of it (1.9 million names) is never held."""
    by_name, by_id = {}, {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            key = world.norm(path)
            if (wanted is not None and key in wanted) or (prefix is not None and key.startswith(prefix)):
                by_name[key] = int(fid)
                by_id[int(fid)] = key
    return by_name, by_id


def free_gb():
    """Free physical memory: Windows' own count."""
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong), ("pagefile", ctypes.c_ulonglong),
                    ("availpage", ctypes.c_ulonglong), ("virtual", ctypes.c_ulonglong), ("availvirtual", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
    status = Status()
    status.length = ctypes.sizeof(Status)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.avail / 1073741824.0


def wait_for_memory(least=3.0):
    """A heavy job does not start under this much free memory: the machine holds the realm and other streams' builds."""
    while free_gb() < least:
        print("waiting for memory: %.1f GB free" % free_gb(), flush=True)
        time.sleep(60)


def source_files():
    """Stock's and Reforged's archives, not the 75 of Data/Atherion: their tables are what a job would otherwise hold."""
    return world._worker_files()


# ---- tiles -------------------------------------------------------------------------------------------------------

def _mcnk_sub(data, at, size, start):
    """The sub-chunks of a chunk from `start` into it: {tag: (at, size)}; an MCNK of a split file has them one after another."""
    out = {}
    p = at + start
    end = at + size
    while p + 8 <= end:
        tag, n = struct.unpack_from("<4sI", data, p)
        p += 8
        if n > end - p:
            n = end - p
        out.setdefault(tag[::-1].decode("latin-1"), (p, n))
        p += n
    return out


def layers_of_335(data):
    """{(ix, iy): [(texture index, flags, effect)]} of a whole 3.3.5 tile (MCLY by the header's offset)."""
    out = {}
    for tag, at, size in world.map_chunks(data):
        if tag != "MCNK":
            continue
        _, ix, iy, count = struct.unpack_from("<4I", data, at)
        ofs = struct.unpack_from("<I", data, at + 0x1C)[0]
        rows = []
        p = at - 8 + ofs
        if ofs and data[p:p + 4] == b"YLCM":
            n = struct.unpack_from("<I", data, p + 4)[0] // 16
            for i in range(n):
                tex, flags, _, effect = struct.unpack_from("<4I", data, p + 8 + i * 16)
                rows.append((tex, flags, effect))
        out[(ix, iy)] = rows
    return out


def retail_tex0(data):
    """A retail _tex0: textures by FileDataID, height maps, texture parameters, the layers of each chunk in file order."""
    tile = {"mdid": [], "mhid": [], "mtxp": [], "mtxf": [], "mtex": [], "chunks": []}
    for tag, at, size in world.map_chunks(data):
        if tag == "MDID":
            tile["mdid"] = list(struct.unpack_from("<%dI" % (size // 4), data, at))
        elif tag == "MHID":
            tile["mhid"] = list(struct.unpack_from("<%dI" % (size // 4), data, at))
        elif tag == "MTXP":
            tile["mtxp"] = [struct.unpack_from("<Iff", data, at + i * 16) for i in range(size // 16)]
        elif tag == "MTXF":
            tile["mtxf"] = list(struct.unpack_from("<%dI" % (size // 4), data, at))
        elif tag == "MTEX":
            tile["mtex"] = list(world.strings(data[at:at + size]).values())
        elif tag == "MCNK":
            sub = _mcnk_sub(data, at, size, 0)
            rows = []
            if "MCLY" in sub:
                a, n = sub["MCLY"]
                for i in range(n // 16):
                    tex, flags, _, effect = struct.unpack_from("<4I", data, a + i * 16)
                    rows.append((tex, flags, effect))
            tile["chunks"].append(rows)
    return tile


def _expand_holes(low):
    """3.3.5's sixteen hole bits as retail's 64 (each low cell is four high ones), as an integer."""
    out = 0
    for i in range(16):
        if low & (1 << i):
            x, y = i % 4, i // 4
            for dy in (0, 1):
                for dx in (0, 1):
                    out |= 1 << ((y * 2 + dy) * 8 + (x * 2 + dx))
    return out


def retail_root(data):
    """A retail root: each chunk's heights and holes (MCVT as a sub-chunk), in file order with its indices from the header."""
    import numpy as np
    out = {}
    for tag, at, size in world.map_chunks(data):
        if tag != "MCNK":
            continue
        flags, ix, iy = struct.unpack_from("<III", data, at)
        base = struct.unpack_from("<f", data, at + 0x70)[0]
        if flags & 0x10000:
            holes = int.from_bytes(data[at + 0x14:at + 0x1C], "little")
        else:
            holes = _expand_holes(struct.unpack_from("<I", data, at + 0x3C)[0])
        area = struct.unpack_from("<I", data, at + 0x34)[0]
        sub = _mcnk_sub(data, at, size, 0x80)
        h = None
        if "MCVT" in sub:
            a, n = sub["MCVT"]
            h = base + np.array(struct.unpack_from("<145f", data, a), dtype=np.float32)
        out[(ix, iy)] = (h, holes, area)
    return out


def retail_obj0(data):
    """A retail _obj0: placements with their names as FileDataIDs (or through MMDX where the file still has one)."""
    tile = {"mddf": [], "modf": []}
    mmdx, mmid, mwmo, mwid = {}, (), {}, ()
    for tag, at, size in world.map_chunks(data):
        if tag == "MMDX":
            mmdx = world.strings(data[at:at + size])
        elif tag == "MMID":
            mmid = struct.unpack_from("<%dI" % (size // 4), data, at)
        elif tag == "MWMO":
            mwmo = world.strings(data[at:at + size])
        elif tag == "MWID":
            mwid = struct.unpack_from("<%dI" % (size // 4), data, at)
        elif tag == "MDDF":
            for i in range(size // 36):
                name, uid = struct.unpack_from("<II", data, at + i * 36)
                pos = struct.unpack_from("<3f", data, at + i * 36 + 8)
                rot = struct.unpack_from("<3f", data, at + i * 36 + 20)
                scale, flags = struct.unpack_from("<HH", data, at + i * 36 + 32)
                if flags & 0x40:
                    tile["mddf"].append((name, uid, pos, rot, scale, flags))
                else:
                    text = mmdx.get(mmid[name], "") if name < len(mmid) else ""
                    tile["mddf"].append((world.model_name(text), uid, pos, rot, scale, flags))
        elif tag == "MODF":
            for i in range(size // 64):
                name, uid = struct.unpack_from("<II", data, at + i * 64)
                pos = struct.unpack_from("<3f", data, at + i * 64 + 8)
                flags = struct.unpack_from("<H", data, at + i * 64 + 56)[0]
                tile["modf"].append((name, uid, pos, flags))
    return tile


def _normal_tex(path):
    """A terrain name without the specular suffix: stock's tiles say x.blp, retail's x_s.blp, for the same layer."""
    return path[:-6] + ".blp" if path.endswith("_s.blp") else path


TILES = "tiles.stream"


def iter_tiles():
    """Each tile's row in turn, one held at a time."""
    with open(_path(TILES), "rb") as f:
        while True:
            try:
                yield pickle.load(f)
            except EOFError:
                return


def cmd_tiles():
    """Retail's own tile of each stock tile, read: is its shape ours, its layers, its height maps, its placements. Written a row at a
    time: the whole table in memory is 3 GB."""
    import numpy as np
    wait_for_memory()
    t0 = time.time()
    walk = world_load("walk.pkl")
    tiles = sorted(k[:3] for k in walk["tiles"] if k[3] == "stock")
    del walk
    stems = {}
    for d, x, y in tiles:
        stem = "world\\maps\\%s\\%s_%d_%d" % (d.lower(), d.lower(), x, y)
        for suffix in ("", "_tex0", "_obj0"):
            stems[stem + suffix + ".adt"] = True
    by_name, _ = listfile(wanted=stems)
    del stems
    failed = retail_cdn.fetch(sorted(by_name.values()))
    print("fetched, %d failed of %d, %.0f s" % (len(failed), len(by_name), time.time() - t0), flush=True)
    files = source_files()
    os.makedirs(WORK, exist_ok=True)
    count = 0
    with open(_path(TILES) + ".tmp", "wb") as out:
        for i, (d, x, y) in enumerate(tiles):
            name = "world\\maps\\%s\\%s_%d_%d.adt" % (d.lower(), d.lower(), x, y)
            stock_data = files.read_stock(name)
            if stock_data is None:
                continue
            stock = world.adt_read(stock_data)
            row = {"key": (d, x, y), "mtex": [world.norm(t) for t in stock["mtex"]], "stock_layers": layers_of_335(stock_data), "areas": dict(stock["areas"])}
            row["stock_mddf"] = [(world.model_name(stock["model_names"][r[0]]) if r[0] < len(stock["model_names"]) else "", r[1], r[2], r[3], r[4], r[5]) for r in stock["mddf"]]
            row["stock_modf"] = [(world.norm(stock["wmo_names"][r[0]]) if r[0] < len(stock["wmo_names"]) else "", r[1], r[2], r[5]) for r in stock["modf"]]
            stem = name[:-4]
            ids = {s: by_name.get(stem + s + ".adt") for s in ("", "_tex0", "_obj0")}
            have = {s: (f if f and os.path.exists(retail_cdn.path(f)) else None) for s, f in ids.items()}
            row["retail_ids"] = have
            if have[""]:
                with open(retail_cdn.path(have[""]), "rb") as f:
                    root = retail_root(f.read())
                heights = world._height_grid(stock)
                worst, moved, holes, areas = 0.0, 0, 0, 0
                for key, h in heights.items():
                    r = root.get(key)
                    if r is None or r[0] is None:
                        moved += 1
                        worst = max(worst, 1e6)
                        continue
                    dz = float(np.abs(h - r[0]).max())
                    worst = max(worst, dz)
                    moved += 1 if dz > 0.05 else 0
                    holes += 1 if _expand_holes(stock["holes"][key]) != r[1] else 0
                    areas += 1 if stock["areas"][key] != r[2] else 0
                row.update({"ground_max": worst, "chunks_moved": moved, "holes": holes, "areas_diff": areas})
            if have["_tex0"]:
                with open(retail_cdn.path(have["_tex0"]), "rb") as f:
                    row["retail_tex"] = retail_tex0(f.read())
            if have["_obj0"]:
                with open(retail_cdn.path(have["_obj0"]), "rb") as f:
                    obj = retail_obj0(f.read())
                row["retail_mddf"] = obj["mddf"]
                row["retail_modf"] = obj["modf"]
            pickle.dump(row, out, protocol=pickle.HIGHEST_PROTOCOL)
            count += 1
            if i % 500 == 0:
                print(i, len(tiles), "%.0f s, %.1f GB free" % (time.time() - t0, free_gb()), flush=True)
    os.replace(_path(TILES) + ".tmp", _path(TILES))
    print("tiles: %d read, %.0f s" % (count, time.time() - t0))
    cmd_tile_summary()


def cmd_tile_summary():
    """What the rest asks of the tiles, kept small: per map, per texture and per effect."""
    by_id = listfile(prefix="tileset\\")[1]
    maps = {}
    heights = {}
    used = {}
    layer_effect = {"same": 0, "differ": 0}
    layer_lists = {"same": 0, "differ": 0}
    for row in iter_tiles():
        d = row["key"][0]
        m = maps.setdefault(d, {"tiles": 0, "no_retail": 0, "same_shape": 0, "mhid": 0, "mtxp": 0, "retail_doodads": 0, "stock_doodads": 0})
        m["tiles"] += 1
        if "ground_max" not in row:
            m["no_retail"] += 1
        elif row["ground_max"] <= 0.05 and row["holes"] == 0:
            m["same_shape"] += 1
        m["stock_doodads"] += len(row["stock_mddf"])
        m["retail_doodads"] += len(row.get("retail_mddf", ()))
        for rows in row["stock_layers"].values():
            for r in rows:
                used[r[2]] = used.get(r[2], 0) + 1
        t = row.get("retail_tex")
        if not t:
            continue
        m["mhid"] += 1 if any(t["mhid"]) else 0
        m["mtxp"] += 1 if t["mtxp"] else 0
        for i, fid in enumerate(t["mdid"]):
            if i < len(t["mhid"]) and t["mhid"][i]:
                heights.setdefault(fid, set()).add(t["mhid"][i])
        if not t["mdid"]:
            continue
        for ci, rows in enumerate(t["chunks"]):
            ours = row["stock_layers"].get((ci % 16, ci // 16))
            if ours is None:
                continue
            a = [_normal_tex(row["mtex"][x[0]]) for x in ours if x[0] < len(row["mtex"])]
            b = [_normal_tex(by_id.get(t["mdid"][x[0]], "?")) for x in rows if x[0] < len(t["mdid"])]
            layer_lists["same" if a == b else "differ"] += 1
            for p, q, u, v in zip(ours, rows, a, b):
                if u == v:
                    layer_effect["same" if p[2] == q[2] else "differ"] += 1
    save("tile_summary.pkl", {"maps": maps, "heights": heights, "used_effects": used, "layer_effect": layer_effect, "layer_lists": layer_lists})
    print("summary: %d maps, layer lists %s, layer effects %s" % (len(maps), layer_lists, layer_effect))


# ---- terrain layers ----------------------------------------------------------------------------------------------

def _build_ckeys(fids):
    import retail_tact
    return retail_tact.Build().ckeys(sorted(set(fids)))


def _measure_stock_kinds(files, name):
    """The file by name in stock and in Reforged: (bytes, measure) each, None where neither holds it."""
    out = {}
    for kind, reader in (("stock", files.read_stock), ("reforged", files.read_reforged)):
        d = reader(name)
        out[kind] = (d, world.blp_measure(d) if d is not None else None)
    return out


def tile_layer_names(walk):
    """Every texture a tile names, stock's or Reforged's: the .blp the client asks for, without the specular suffix."""
    return sorted(n for n, u in walk["uses"].items() if "tile" in u["via"] and n.endswith(".blp"))


def cmd_terrain():
    """Each terrain layer against retail's file of the same name: format, size, mips, alpha, and its _s and _h."""
    wait_for_memory()
    walk = world_load("walk.pkl")
    names = tile_layer_names(walk)
    by_name, by_id = listfile(prefix="tileset\\")
    paths = {}
    for n in names:
        stem = n[:-4]
        paths[n] = {"base": n, "s": stem + "_s.blp", "h": stem + "_h.blp"}
    # the height map retail's tiles name for each layer: (MDID, MHID) pairs of retail's own tiles
    heights = load("tile_summary.pkl")["heights"]
    all_ids = {by_name[p] for n in names for p in paths[n].values() if p in by_name}
    ckeys = _build_ckeys(all_ids)
    files = source_files()
    fetch = set()
    stock_md5 = {}
    for n in names:
        for role, p in paths[n].items():
            fid = by_name.get(p)
            if fid is None or fid not in ckeys:
                continue
            d = files.read_stock(p)
            stock_md5[p] = hashlib.md5(d).digest() if d is not None else None
            if stock_md5[p] != bytes(ckeys[fid]):
                fetch.add(fid)
    failed = retail_cdn.fetch(sorted(fetch))
    print("%d textures, %d retail files to read, %d not fetched" % (len(names), len(fetch), len(failed)), flush=True)
    rows = {}
    for n in names:
        row = {"uses": walk["uses"][n]["placed"], "maps": sorted(walk["uses"][n]["maps"])}
        for role, p in paths[n].items():
            fid = by_name.get(p)
            r = {"path": p, "fdid": fid, "in_build": bool(fid and fid in ckeys), "same_stock": False}
            kinds = _measure_stock_kinds(files, p)
            r["stock"] = kinds["stock"][1]
            r["reforged"] = kinds["reforged"][1]
            if r["in_build"]:
                r["same_stock"] = stock_md5.get(p) == bytes(ckeys[fid])
                if r["same_stock"]:
                    r["retail"] = r["stock"]
                elif os.path.exists(retail_cdn.path(fid)):
                    r["retail"] = world.blp_measure(open(retail_cdn.path(fid), "rb").read())
                    r["retail_md5"] = bytes(ckeys[fid])
            current = r["reforged"] or r["stock"]
            r["current"] = "reforged" if r["reforged"] else ("stock" if r["stock"] else None)
            r["why"] = world.texture_checks(current, r.get("retail")) if r.get("retail") else ["retail has no such file"]
            if r.get("retail") and not r["same_stock"]:
                stock_bytes = files.read_stock(p)
                r["why_stock"] = world.texture_checks(r["stock"], r["retail"]) if r["stock"] else r["why"]
                if stock_bytes is not None:
                    with open(retail_cdn.path(fid), "rb") as f:
                        r["rework"] = world.picture_difference(stock_bytes, f.read())
            row[role] = r
        row["height_of_s"] = sorted(heights.get(by_name.get(paths[n]["s"]), ())) + sorted(heights.get(by_name.get(paths[n]["base"]), ()))
        rows[n] = row
    save("terrain.pkl", rows)
    differ = [(n, role, r[role]) for n, r in rows.items() for role in ("base", "s", "h") if r[role]["in_build"] and not r[role]["same_stock"]]
    print("retail's that differ from stock: %d" % len(differ))
    for n, role, r in differ:
        m = r.get("retail") or {}
        c = r["reforged"] or r["stock"] or {}
        print("%-62s %-4s %8d retail %s %sx%s mips %s alpha %s | now %s %s %sx%s %s | %s" % (r["path"][-62:], role, r["fdid"], m.get("format"), m.get("w"), m.get("h"), m.get("mips"), m.get("alpha"), r["current"], c.get("format"), c.get("w"), c.get("h"), c.get("alpha"), "; ".join(r["why"]) or "PASS"))
    print("height maps retail's tiles name for our layers: %d of %d" % (sum(1 for r in rows.values() if r["height_of_s"]), len(rows)))
    print("no _s anywhere: %s" % [n for n, r in rows.items() if not (r["s"]["stock"] or r["s"]["reforged"] or r["s"].get("retail"))])


# ---- props: what a model holds, stock's against retail's -----------------------------------------------------------

REWORK_VERTICES = 0.005 # the share of vertices (place and coordinates, in any order) that may differ: rounding at the bins' edges


def model_content(data):
    """What can differ between two files of one model, as the world sees it (header offsets: wowdev M2, unchanged since 3.3.5)."""
    m = world.Model(data)
    d = m.d
    nv, ov = m.arr(60)
    verts = struct.unpack_from("<%df" % (nv * 3), b"".join(d[ov + i * 48:ov + i * 48 + 12] for i in range(nv))) if nv else ()
    uv = struct.unpack_from("<%df" % (nv * 2), b"".join(d[ov + i * 48 + 32:ov + i * 48 + 40] for i in range(nv))) if nv else ()
    return {"retail": m.retail, "nv": nv, "verts": verts, "uv": uv, "lights": m.arr(264)[0], "ribbons": m.arr(288)[0], "particles": m.arr(296)[0], "seqs": m.arr(28)[0],
            "tex_anims": m.arr(96)[0], "transparency": m.arr(88)[0], "colors": m.arr(72)[0], "textures": m.textures(), "txid": m.txid, "sfid": m.sfid}


def _vertices_differ(a, b):
    """The share of one model's vertices with no twin in the other, in any order: Blizzard's later exports sort them anew."""
    import numpy as np

    def keys(c):
        pos = np.round(np.array(c["verts"], dtype=np.float64).reshape(-1, 3) / 0.01).astype(np.int64)
        uv = np.round(np.array(c["uv"], dtype=np.float64).reshape(-1, 2) / 0.004).astype(np.int64)
        return np.concatenate([pos, uv], axis=1)
    x, y = keys(a), keys(b)
    xs = {tuple(row) for row in x.tolist()}
    ys = {tuple(row) for row in y.tolist()}
    return max(len(xs - ys) / max(len(xs), 1), len(ys - xs) / max(len(ys), 1))


def _skin_geosets(data):
    """The geoset ids a skin profile's pieces hold (M2SkinSection +0)."""
    if not data or data[:4] != b"SKIN":
        return None
    n, o = struct.unpack_from("<II", data, 0x1C)
    return sorted(struct.unpack_from("<H", data, o + i * 48)[0] for i in range(n))


def _props_job(args):
    name, row, by_name_texture = args
    files = source_files()
    stock = files.read_stock(name)
    reforged = files.read_reforged(name)
    out = {"name": name}
    data = world._retail_bytes(row, stock) if row and row["in_build"] else None
    if data is None:
        return out
    try:
        new = model_content(data)
        out["retail"] = {k: new[k] for k in ("nv", "lights", "ribbons", "particles", "seqs", "tex_anims", "transparency", "colors")}
        out["sfid"], out["txid"] = new["sfid"], new["txid"]
        out["retail_memory_named"] = sorted(t[2].lower() for t in new["textures"] if t[2])
        if stock:
            old = model_content(stock)
            out["stock"] = {k: old[k] for k in ("nv", "lights", "ribbons", "particles", "seqs", "tex_anims", "transparency", "colors")}
            changes = []
            if old["nv"] != new["nv"]:
                changes.append("vertices %d to %d" % (old["nv"], new["nv"]))
            elif old["nv"]:
                moved = _vertices_differ(old, new)
                if moved > REWORK_VERTICES:
                    changes.append("%.0f%% of vertices moved" % (moved * 100.0))
            for key, what in (("lights", "lights"), ("particles", "particle emitters"), ("ribbons", "ribbons")):
                if old[key] != new[key]:
                    changes.append("%s %d to %d" % (what, old[key], new[key]))
            if old["seqs"] < new["seqs"]:
                changes.append("animations %d to %d" % (old["seqs"], new["seqs"]))
            names = [world.norm(t[2]) for t in old["textures"]]
            out["stock_textures"] = names
            ids = []
            for i, t in enumerate(new["textures"]):
                ids.append(new["txid"][i] if i < len(new["txid"]) and new["txid"][i] else by_name_texture.get(world.norm(t[2])))
            out["retail_texture_ids"] = ids
            old_ids = [by_name_texture.get(n) for n in names]
            if sorted(x for x in ids if x) != sorted(x for x in old_ids if x):
                changes.append("textures %s to %s" % (old_ids[:4], ids[:4]))
            out["changes"] = changes
        if stock and new["sfid"]:
            skin = files.read_stock(name[:-3] + "00.skin")
            f = new["sfid"][0]
            out["geosets_stock"] = _skin_geosets(skin)
            out["skin_id"] = f
        ref = stock or reforged
        if reforged and stock:
            old = world.Model(stock)
            new_ref = world.Model(reforged)
            out["reforged_collision"] = (len(new_ref.collision()[0]) // 3, len(old.collision()[0]) // 3)
            if out["reforged_collision"][0] or out["reforged_collision"][1]:
                c0, c1 = new_ref.collision(), old.collision()
                out["reforged_gap"] = _collision_gap(c1, c0)
        m = world.Model(data)
        out["retail_collision"] = len(m.collision()[0]) // 3
    except (ValueError, struct.error, KeyError, IndexError) as e:
        out["error"] = str(e)
    return out


def _collision_gap(a, b):
    """How far two collision meshes lie apart in yards: the worst point of either's corners from the other's box (a mesh gone or
    new is a gap of its size). A bound on what a player's feet meet, cheap enough for every model."""
    ia, va = a
    ib, vb = b
    def box(v):
        xs, ys, zs = v[0::3], v[1::3], v[2::3]
        return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)
    if not va and not vb:
        return 0.0
    if not va or not vb:
        bb = box(va or vb)
        return max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2])
    x, y = box(va), box(vb)
    return max(abs(p - q) for p, q in zip(x, y))


def cmd_props():
    """Every doodad the world places, against retail's: has Blizzard reworked it, does it pass every check. One file at a time."""
    wait_for_memory()
    retail = world_load("retail.pkl")
    m2 = world_load("check_m2.pkl")
    # a texture's FileDataID by its name: retail.pkl's, the walk's names
    texture_ids = {k: v["fdid"] for k, v in retail.items() if k.endswith(".blp") and v.get("fdid")}
    t0 = time.time()
    rows = {}
    for i, n in enumerate(sorted(m2)):
        rows[n] = _props_job((n, retail.get(n), texture_ids))
        if i % 1000 == 0:
            print("props", i, len(m2), "%.0f s, %.1f GB free" % (time.time() - t0, free_gb()), flush=True)
    save("props.pkl", rows)
    print("props: %d, %.0f s" % (len(rows), time.time() - t0))


# ---- ground clutter ----------------------------------------------------------------------------------------------

DETAIL = "world\\nodxt\\detail\\"


def clutter_tables(files):
    """GroundEffectTexture and GroundEffectDoodad as the client reads them, stock's: ({id: (doodads, weights, density, sound)}, {id: (name, flags)})"""
    import dbc
    gt = dbc.Dbc(files.read_current("DBFilesClient\\GroundEffectTexture.dbc"))
    gd = dbc.Dbc(files.read_current("DBFilesClient\\GroundEffectDoodad.dbc"))
    tex = {gt.u32(i, 0): ([gt.u32(i, j) for j in range(1, 5)], [gt.u32(i, j) for j in range(5, 9)], gt.u32(i, 9), gt.u32(i, 10)) for i in range(gt.count)}
    doodad = {gd.u32(i, 0): (gd.str(i, 1), gd.u32(i, 2)) for i in range(gd.count)}
    return tex, doodad


def _clutter_model(args):
    """One detail doodad: stock's, Reforged's, retail's; every check; its texture named by path."""
    name, fid, in_build, texture_ids = args
    files = source_files()
    stock = files.read_stock(name)
    reforged = files.read_reforged(name)
    out = {"name": name, "fdid": fid, "stock": bool(stock), "reforged": bool(reforged)}
    if not fid or not in_build or not os.path.exists(retail_cdn.path(fid)):
        out["why"] = ["retail has no such file"]
        return out
    data = open(retail_cdn.path(fid), "rb").read()
    try:
        out["why"], _ = world.model_checks(stock or reforged, data)
        new = model_content(data)
        out["retail"] = {k: new[k] for k in ("nv", "lights", "particles", "seqs")}
        out["sfid"], out["txid"] = new["sfid"], new["txid"]
        changes = []
        if stock:
            old = model_content(stock)
            out["stock_nv"] = old["nv"]
            if old["nv"] != new["nv"]:
                changes.append("vertices %d to %d" % (old["nv"], new["nv"]))
            elif old["nv"] and _vertices_differ(old, new) > REWORK_VERTICES:
                changes.append("vertices moved")
            oldt = [texture_ids.get(world.norm(t[2])) for t in old["textures"]]
            newt = [new["txid"][i] if i < len(new["txid"]) and new["txid"][i] else texture_ids.get(world.norm(t[2])) for i, t in enumerate(new["textures"])]
            out["stock_texture_ids"], out["retail_texture_ids"] = oldt, newt
            if oldt[:1] != newt[:1]:
                changes.append("its texture %s to %s" % (oldt[:1], newt[:1]))
        out["changes"] = changes
    except (ValueError, struct.error, KeyError, IndexError) as e:
        out["why"] = ["unreadable: %s" % e]
    return out


def cmd_clutter():
    """The tables row by row against retail's, on the rows 3.3.5's tiles use; every detail doodad. One file at a time."""
    import retail_db2
    wait_for_memory()
    files = source_files()
    tex, doodad = clutter_tables(files)
    tables = retail_db2.Tables()
    rtex = {r["ID"]: r for r in tables["GroundEffectTexture"]}
    rdoodad = {r["ID"]: r for r in tables["GroundEffectDoodad"]}
    summary = load("tile_summary.pkl")
    used, chunks = summary["used_effects"], summary["layer_effect"]
    by_name, by_id = listfile(prefix=DETAIL)
    rows = {}
    for i, (doodads, weights, density, sound) in sorted(tex.items()):
        r = rtex.get(i)
        if i not in used and not any(doodads):
            continue
        rows[i] = {"used": used.get(i, 0), "doodads": doodads, "weights": weights, "density": density, "sound": sound,
                   "retail_doodads": r and list(r["DoodadID"]), "retail_weights": r and list(r["DoodadWeight"]), "retail_density": r and r["Density"], "retail_sound": r and r["Sound"]}
    # the doodads
    wanted = {}
    for i, (n, flags) in doodad.items():
        wanted[DETAIL + world.model_name(n)] = {"id": i, "flags": flags, "retail": rdoodad.get(i)}
    fids = {n: by_name.get(n) for n in wanted}
    for n, w in wanted.items():
        rf = w["retail"]["ModelFileID"] if w["retail"] else 0
        if rf:
            fids[n] = rf
    ckeys = _build_ckeys(f for f in fids.values() if f)
    failed = retail_cdn.fetch(sorted(f for f in fids.values() if f and f in ckeys))
    print("%d texture rows named, %d used by tiles, %d doodads, %d retail models not fetched" % (len(rows), len(used), len(wanted), len(failed)), flush=True)
    texture_ids = {k: v for k, v in by_name.items() if k.endswith(".blp")}
    models = {}
    for n in sorted(wanted):
        models[n] = _clutter_model((n, fids[n], fids[n] in ckeys if fids[n] else False, texture_ids))
    for n, m in models.items():
        m["id"], m["flags"] = wanted[n]["id"], wanted[n]["flags"]
        m["retail_row"] = wanted[n]["retail"]
    save("clutter.pkl", {"rows": rows, "models": models, "used": used, "layer_effect": chunks, "retail_doodads": rdoodad})
    differ = [(i, r) for i, r in rows.items() if r["retail_doodads"] is not None and (r["retail_doodads"] != r["doodads"] or r["retail_density"] != r["density"] or r["retail_weights"] != r["weights"])]
    print("rows used by a tile: %d; differing from retail's: %d; of those used: %d" % (sum(1 for r in rows.values() if r["used"]), len(differ), sum(1 for i, r in differ if r["used"])))
    for i, r in sorted(differ, key=lambda kv: -kv[1]["used"])[:60]:
        print(i, "used", r["used"], "ours", r["doodads"], r["weights"], r["density"], "retail", r["retail_doodads"], r["retail_weights"], r["retail_density"])
    print("layer effect ids, retail's own tile on the same texture: %s" % chunks)
    print("doodads: same file %d" % sum(1 for m in models.values() if not m.get("changes")))
    for n, m in sorted(models.items()):
        if m.get("changes") or "retail" not in m:
            print(n.split("\\")[-1], m.get("fdid"), m.get("changes"), m.get("why"))


# ---- doodads' textures ------------------------------------------------------------------------------------------

def cmd_textures():
    """The textures only doodads name (a map object's are Stream S's, a tile's are terrain): retail's against stock's and what stands."""
    wait_for_memory()
    walk = world_load("walk.pkl")
    retail = world_load("retail.pkl")
    names = []
    for n, use in walk["uses"].items():
        if n.endswith(".blp") and world.in_scope(n) and "tile" not in use["via"] and not any(v.endswith(".wmo") for v in use["via"]):
            names.append((n, use["placed"]))
    del walk
    files = source_files()
    rows = {}
    t0 = time.time()
    for i, (n, placed) in enumerate(sorted(names)):
        row = retail.get(n)
        out = {"placed": placed, "fdid": row and row["fdid"]}
        if not row or not row["in_build"]:
            out["why"] = ["retail has no such file"]
        elif row["same_stock"]:
            out["same_stock"] = True
        else:
            data = world._retail_bytes(row, None)
            stock = files.read_stock(n)
            reforged = files.read_reforged(n)
            if data is not None:
                out["retail"] = {k: v for k, v in (world.blp_measure(data) or {}).items() if not k.startswith("coarse") and k != "bands"}
                new = world.blp_measure(data)
                sm = world.blp_measure(stock) if stock else None
                rm = world.blp_measure(reforged) if reforged else None
                out["stock"] = sm and {k: v for k, v in sm.items() if not k.startswith("coarse") and k != "bands"}
                out["reforged"] = rm and {k: v for k, v in rm.items() if not k.startswith("coarse") and k != "bands"}
                current = rm or sm
                out["why"] = world.texture_checks(current, new)
                if stock:
                    out["rework"] = world.picture_difference(stock, data)
            else:
                out["why"] = ["not fetched"]
        rows[n] = out
        if i % 2000 == 0:
            print("textures", i, len(names), "%.0f s, %.1f GB free" % (time.time() - t0, free_gb()), flush=True)
    save("doodad_textures.pkl", rows)
    print("textures: %d, of those retail's bytes differ from stock's: %d, %.0f s" % (len(rows), sum(1 for r in rows.values() if "retail" in r), time.time() - t0))


# ---- collision: Reforged's doodads against stock's, what the realm's maps were cut from ------------------------------

def _collision_triangles(model):
    import numpy as np
    indices, verts = model.collision()
    if not indices or not verts:
        return np.zeros((0, 3, 3), dtype=np.float32)
    v = np.array(verts, dtype=np.float32).reshape(-1, 3)
    i = np.array(indices[:len(indices) // 3 * 3], dtype=np.int64).reshape(-1, 3)
    return v[i]


def cmd_collision():
    """The surfaces themselves, both ways, where the boxes of Reforged's and stock's collision lie apart: Stream S's surface_gap."""
    wait_for_memory()
    props = load("props.pkl")
    files = source_files()
    rows = {}
    for n, r in sorted(props.items()):
        if r.get("reforged_gap", 0.0) <= 0.0:
            continue
        stock, reforged = world.Model(files.read_stock(n)), world.Model(files.read_reforged(n))
        a, b = _collision_triangles(stock), _collision_triangles(reforged)
        rows[n] = {"stock_to_reforged": world.surface_gap(a, b), "reforged_to_stock": world.surface_gap(b, a), "tris": (len(a), len(b))}
    save("collision.pkl", rows)
    over = [n for n, r in rows.items() if max(r["stock_to_reforged"], r["reforged_to_stock"]) > world.SURFACE_LIMIT]
    print("%d doodads whose collision differs, %d whose surfaces leave stock's past %.1f yd" % (len(rows), len(over), world.SURFACE_LIMIT))


# ---- the doodads whose retail file fails: Stream S's rule, the same cut ------------------------------------------------

HIT_LIMIT = 0.25        # yards: world.GROUND_LIMIT, Stream S's cut: past an ankle's height a player meets it
WALKABLE = 0.64         # a normal's z: cos 50 degrees, what a unit stands on (the engine's MaxSlope)
STAND_AREA = 0.36       # square yards: a player's feet, a capsule of 0.3 yd radius, squared


def _reach(a, b, batch=256):
    """How far each point of `a` lies from the nearest point of `b`: exact, in batches; the distance that all but world.UNCOVERED of them
    are within."""
    import numpy as np
    if not len(a):
        return 0.0
    if not len(b):
        return float("inf")
    out = np.zeros(len(a), dtype=np.float32)
    for i in range(0, len(a), batch):
        d = a[i:i + batch, None, :] - b[None, :, :]
        out[i:i + batch] = np.sqrt((d * d).sum(axis=2)).min(axis=1)
    return float(np.quantile(out, 1.0 - world.UNCOVERED))


def _walkable(tris):
    import numpy as np
    if not len(tris):
        return tris
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(n, axis=1)
    return tris[(np.abs(n[:, 2]) >= WALKABLE * length) & (length > 0)]


def _lost_ground(walkable, reforged_points, limit):
    """Square yards of stock's walkable triangles with none of Reforged's surface within the limit: what a player can stand on in the realm and
    not in the client. Less than a player's feet is nothing to stand on."""
    import numpy as np
    if not len(walkable):
        return 0.0
    area = np.linalg.norm(np.cross(walkable[:, 1] - walkable[:, 0], walkable[:, 2] - walkable[:, 0]), axis=1) * 0.5
    if not len(reforged_points):
        return float(area.sum())
    centers = walkable.mean(axis=1)
    lost = 0.0
    for i in range(len(centers)):
        d = reforged_points - centers[i]
        if float((d * d).sum(axis=1).min()) > limit * limit:
            lost += float(area[i])
    return lost


def _vmo_index():
    folder = os.path.join(world.SERVER, "vmaps")
    return folder, {n.lower(): n for n in os.listdir(folder) if n.lower().endswith(".m2.vmo")}


def cmd_collision2():
    """Each doodad whose Reforged collision leaves stock's and whose retail file fails: what a player can meet, in yards, at the largest scale
    the world places it. New: Reforged's surface away from stock's: the client stops a player where the realm has nothing. Lost: stock's ground
    with none of Reforged's on it: the realm stands a player where the client lets him fall. What is lost and no one can stand on hits nothing."""
    import numpy as np
    wait_for_memory()
    choices = load("choices.pkl")
    props = load("props.pkl")
    names = [n for n, c in choices.items() if c["kind"] == "model" and c["choice"] in ("reforged", "stock") and c.get("reforged_gap", 0) > world.SURFACE_LIMIT]
    wanted = set(names)
    scales = {}
    for row in iter_tiles():
        for rec in row["stock_mddf"]:
            if rec[0] in wanted:
                scales[rec[0]] = max(scales.get(rec[0], 0.0), rec[4] / 1024.0)
    files = source_files()
    folder, vmos = _vmo_index()
    rows = {}
    for n in sorted(names):
        stock_bytes, reforged_bytes = files.read_stock(n), files.read_reforged(n)
        a, b = _collision_triangles(world.Model(stock_bytes)), _collision_triangles(world.Model(reforged_bytes))
        pa = world._samples(a, cap=6000)
        pb = world._samples(b, cap=6000)
        pw = world._samples(_walkable(a), cap=6000)
        scale = max(scales.get(n, 1.0), 1.0)
        new = _reach(pb, pa) * scale
        lost = _reach(pa, pb) * scale
        lost_walk = _reach(pw, pb) * scale
        lost_area = _lost_ground(_walkable(a), pb, HIT_LIMIT / scale) * scale * scale
        vmo = vmos.get(n.split("\\")[-1] + ".vmo")
        realm = None
        if vmo:
            try:
                realm = sum(g[1] for g in world.vmo_read(os.path.join(folder, vmo)))
            except struct.error:
                realm = None
        rows[n] = {"new": new, "lost": lost, "lost_walk": lost_walk, "scale": scale, "stock_tris": len(a), "reforged_tris": len(b), "realm_tris": realm,
                   "lost_area": lost_area, "can_hit": new > HIT_LIMIT or (lost_walk > HIT_LIMIT and lost_area >= STAND_AREA), "placed": choices[n].get("placed", 0)}
    save("collision2.pkl", rows)
    hit = [n for n, r in rows.items() if r["can_hit"]]
    print("%d doodads: %d can hit or trap a player past %.2f yd, %d cannot" % (len(rows), len(hit), HIT_LIMIT, len(rows) - len(hit)))
    agree = sum(1 for r in rows.values() if r["realm_tris"] == r["stock_tris"])
    other = [(n, r["realm_tris"], r["stock_tris"], r["reforged_tris"]) for n, r in rows.items() if r["realm_tris"] not in (None, r["stock_tris"])]
    print("realm's vmo triangles equal stock's on %d, no vmo on %d, other on %d: %s" % (agree, sum(1 for r in rows.values() if r["realm_tris"] is None), len(other), other[:6]))
    for n, r in sorted(rows.items(), key=lambda kv: -kv[1]["placed"]):
        print("%-5s %6d new %7.2f lost %7.2f walk %7.2f area %6.2f scale %.2f tris %d %d %s" % ("HIT" if r["can_hit"] else "keep", r["placed"], r["new"], r["lost"], r["lost_walk"], r["lost_area"], r["scale"], r["stock_tris"], r["reforged_tris"], n.split("\\")[-1]))


# ---- the choice for every file ------------------------------------------------------------------------------------

def reworked_picture(rework):
    """The test Stream S measured (2026-11-02): retail's file counts as reworked if its size differs, or its coarse picture lies 3 or
    more off stock's, or its alpha 8 or more. Under that it is the same picture saved again."""
    if not rework:
        return False
    return not rework.get("same_size") or rework.get("coarse_rmse", 99) >= world.REWORK_COARSE or rework.get("alpha_rmse", 99) >= world.REWORK_ALPHA


def _texture_pairs_reworked(row, files, by_id_ids):
    """Where a model's only change is its texture list: is any picture truly another? Pairs by place in the list."""
    import retail_files
    old = row.get("stock_textures") or []
    new = row.get("retail_texture_ids") or []
    fetch = [f for f in new if f and not os.path.exists(retail_cdn.path(f))]
    if fetch:
        retail_cdn.fetch(fetch)
    if len(old) != len(new):
        return True
    for name, fid in zip(old, new):
        if not name or not fid or by_id_ids.get(name) == fid:
            continue
        stock = files.read_stock(name)
        if stock is None or not os.path.exists(retail_cdn.path(fid)):
            return True
        with open(retail_cdn.path(fid), "rb") as f:
            if reworked_picture(world.picture_difference(stock, f.read())):
                return True
    return False


def _surface_box(data):
    """The box of a model's own vertices, whatever its header says."""
    if not data:
        return None
    m = world.Model(data)
    n, o = m.arr(60)
    if not n:
        return None
    xyz = [struct.unpack_from("<3f", m.d, o + i * 48) for i in range(n)]
    return tuple(min(v[k] for v in xyz) for k in range(3)) + tuple(max(v[k] for v in xyz) for k in range(3))


def _atherion_names():
    """The names Data/Atherion already serves, kept small: asked of Stream S's index once."""
    path = _path("atherion_names.pkl")
    if not os.path.exists(path):
        index = world_load("index.pkl")
        names = {n for n in index["atherion"] if n.startswith(("world\\", "tileset\\", "dungeons\\"))}
        del index
        save("atherion_names.pkl", names)
        return names
    return load("atherion_names.pkl")


def cmd_choose():
    wait_for_memory()
    props = load("props.pkl")
    m2 = world_load("check_m2.pkl")
    retail = world_load("retail.pkl")
    walk_models = {n: (m.get("placed", 0), m.get("capitals", [])) for n, m in world_load("walk.pkl")["models"].items()}
    terrain = load("terrain.pkl")
    doodad_tex = load("doodad_textures.pkl")
    clutter = load("clutter.pkl")
    ours = _atherion_names()
    collision = load("collision.pkl")
    texture_ids = {k: v["fdid"] for k, v in retail.items() if k.endswith(".blp") and v.get("fdid")}
    files = source_files()
    choices = {}

    def put(name, kind, choice, reason, **extra):
        choices[name] = dict(kind=kind, choice=choice, reason=reason, **extra)

    # terrain: a pair, x.blp and x_s.blp; the client reads _s under specular, x.blp without
    for n, row in terrain.items():
        for role in ("base", "s"):
            r = row[role]
            path = r["path"]
            stands = r["current"] or "none"
            if path in ours:
                put(path, "terrain", "ours", "already in Data/Atherion")
            elif not r["in_build"]:
                put(path, "terrain", stands, "retail has no such file")
            elif r["same_stock"]:
                put(path, "terrain", stands, "retail's is stock's very bytes: no rework")
            elif not r.get("retail"):
                put(path, "terrain", stands, "retail's not fetched")
            elif not reworked_picture(r.get("rework")):
                put(path, "terrain", stands, "retail's is stock's picture saved again (%.2f off at the coarse picture)" % (r.get("rework") or {}).get("coarse_rmse", -1))
            elif r["why"] and r.get("why_stock"):
                put(path, "terrain", stands, "retail fails: " + "; ".join(r["why"]), rework=r["rework"])
            else:
                put(path, "terrain", "retail", "reworked by Blizzard, every check passes", fdid=r["fdid"], rework=r["rework"], memory=(r["retail"]["memory"], (r["reforged"] or r["stock"] or {}).get("memory", 0)))
        if row["h"]["in_build"]:
            put(row["h"]["path"], "height", "none", "retail holds it, no tile of retail's names it for this layer" if not row.get("height_of_s") else "named by retail's tiles", fdid=row["h"]["fdid"])

    # a layer's pair and its set: retail's recolour is painted for the layers it lies beside, and x.blp and x_s.blp are one picture.
    # Reworked and refused keeps the whole folder's as they stand.
    refused = {n.rsplit("\\", 1)[0] for n, c in choices.items() if c["kind"] == "terrain" and c["reason"].startswith("retail fails")}
    for n, c in choices.items():
        if c["kind"] == "terrain" and c["choice"] == "retail" and n.rsplit("\\", 1)[0] in refused:
            c["choice"] = terrain[n.replace("_s.blp", ".blp")][("s" if n.endswith("_s.blp") else "base")]["current"]
            c["reason"] = "reworked and passes, but another reworked layer of its set fails: a set stays one colour"

    for n, c in choices.items():
        if c["kind"] == "terrain" and c["choice"] == "retail" and not n.endswith("_s.blp"):
            partner = choices.get(n[:-4] + "_s.blp")
            if partner and partner["choice"] != "retail" and "very bytes" not in partner["reason"] and "saved again" not in partner["reason"]:
                c["choice"] = terrain[n]["base"]["current"]
                c["reason"] = "its pair, the file the client reads under specular, stays: " + partner["reason"]

    # doodads
    for n, r in props.items():
        c = m2.get(n, {})
        placed, capitals = walk_models.get(n, (0, []))
        stands = "reforged" if c.get("reforged") else ("stock" if c.get("stock") else "none")
        gap = r.get("reforged_gap", 0.0)
        extra = {"placed": placed, "capitals": capitals, "fdid": (retail.get(n) or {}).get("fdid"), "reforged_gap": gap, "reforged_collision": r.get("reforged_collision")}
        if n in ours:
            put(n, "model", "ours", "already in Data/Atherion", **extra)
            continue
        if "error" in r or "retail" not in r:
            put(n, "model", stands, "read failed: %s" % r["error"] if "error" in r else "retail has no such file", **extra)
            continue
        why = c.get("why", [])
        changes = r.get("changes")
        if changes is None:
            # no stock file to measure against: Reforged's alone, or a name nobody ships
            if stands == "none":
                put(n, "model", "retail" if not why else "none", "the world places it and no archive holds it" + (": " + "; ".join(why) if why else ""), **extra)
            elif why:
                put(n, "model", stands, "retail fails against Reforged's: " + "; ".join(why[:5]), **extra)
            else:
                put(n, "model", "retail", "Reforged's own, retail's same file passes every check against it", **extra)
            continue
        # retail's header box takes in what a model's lights and emitters reach, and each new light or emitter hangs on a bone of its own,
        # so a lamp that gained a light fails on bounds and bones with its surface where it was. The surfaces' own boxes settle it: within
        # Stream S's PLACE_LIMIT of stock's, with root pivot, attachments, animations and collision as stock's. What it lights is not its shape.
        glow = r.get("stock") and (r["retail"]["lights"] > r["stock"]["lights"] or r["retail"]["particles"] > r["stock"]["particles"])
        if why and glow and all(w.startswith(("bounds ", "radius ", "bones ", "bone pivots ")) for w in why):
            stock_box, retail_box = _surface_box(files.read_stock(n)), _surface_box(world._retail_bytes(retail[n], None))
            if stock_box and retail_box and world._close(stock_box, retail_box, world.PLACE_LIMIT):
                extra["header_box"] = why
                why = []
        only_textures = changes and all(x.startswith("textures ") for x in changes)
        if only_textures and not why and not _texture_pairs_reworked(r, files, texture_ids):
            changes = []
        surfaces = collision.get(n)
        gap = max(surfaces["stock_to_reforged"], surfaces["reforged_to_stock"]) if surfaces else 0.0
        extra["reforged_gap"] = gap
        bad_collision = gap > world.SURFACE_LIMIT
        if not why and (changes or bad_collision) and r.get("skin_id") and r.get("geosets_stock") is not None:
            retail_cdn.fetch([r["skin_id"]])
            if os.path.exists(retail_cdn.path(r["skin_id"])):
                with open(retail_cdn.path(r["skin_id"]), "rb") as f:
                    new_sets = _skin_geosets(f.read())
                if new_sets is None or set(new_sets) - set(r["geosets_stock"]):
                    why = ["geosets %s against %s" % (sorted(set(new_sets or ())), sorted(set(r["geosets_stock"])))]
        if why:
            put(n, "model", stands, "retail fails: " + "; ".join(why[:5]) + ("; Reforged's collision leaves stock's by %.1f yd, listed" % gap if bad_collision else ""), changes=changes, **extra)
        elif changes:
            put(n, "model", "retail", "reworked (%s), every check passes" % "; ".join(changes[:4]), changes=changes, **extra)
        elif bad_collision:
            put(n, "model", "retail", "same as stock's; Reforged's collision leaves stock's, the realm's, by %.1f yd: retail's has stock's shape" % gap, **extra)
        else:
            put(n, "model", stands, "retail's holds stock's content: no rework", **extra)

    # Stream S's rule on what retail cannot replace: the cut settles Reforged's or stock's
    second = load("collision2.pkl") if os.path.exists(_path("collision2.pkl")) else {}
    for n, r in second.items():
        c = choices.get(n)
        if not c:
            continue
        if r["can_hit"]:
            c["choice"] = "stock"
            c["reason"] = "Reforged's collision can hit or trap a player: new %.2f yd, lost ground %.2f yd against stock's, the realm's: stock's goes back; retail's failed" % (r["new"], r["lost_walk"])
        else:
            c["reason"] = "Reforged's collision cannot hit or trap a player past %.2f yd (new %.2f, lost ground %.2f), retail's failed: Reforged's stays" % (HIT_LIMIT, r["new"], r["lost_walk"])

    # Stream S takes back Reforged's picture of a texture where a map object goes back under it: a model of Reforged's on other coordinates than
    # stock's cannot lie on stock's picture: settled here, by each model's own coordinates. It goes back too, or to retail's if that is what stands
    world_choices = world_load("choices.pkl")
    names_by_texture = {}
    for n, c in choices.items():
        if c["kind"] == "model" and c["choice"] == "reforged":
            for t in props.get(n, {}).get("stock_textures") or ():
                names_by_texture.setdefault(t, []).append(n)
    settled = []
    for t, c in world_choices.items():
        if c.get("kind") == "texture" and c.get("bring_stock"):
            for n in names_by_texture.get(t, ()):
                a, b = files.read_stock(n), files.read_reforged(n)
                if not a or not b:
                    continue
                ca, cb = model_content(a), model_content(b)
                same = ca["nv"] == cb["nv"] and _vertices_differ(ca, cb) <= REWORK_VERTICES
                settled.append((t, n, same))
                if not same and choices[n]["choice"] == "reforged":
                    choices[n]["choice"] = "stock"
                    choices[n]["reason"] = "stock's goes back: Stream S takes back %s under a map object, and Reforged's model is on other coordinates" % t
    print("textures Stream S takes back under models of Reforged's that stood: %d models, on stock's coordinates %d" % (len(settled), sum(1 for x in settled if x[2])))

    # the textures only doodads name
    for n, r in doodad_tex.items():
        stands = "reforged" if r.get("reforged") else "stock"
        if n in ours:
            put(n, "texture", "ours", "already in Data/Atherion", placed=r["placed"])
        elif r.get("same_stock"):
            put(n, "texture", "stands", "retail's is stock's very bytes: no rework", placed=r["placed"])
        elif "retail" not in r:
            put(n, "texture", "stands", (r.get("why") or ["retail has none"])[0], placed=r["placed"])
        elif not reworked_picture(r.get("rework")):
            put(n, "texture", stands, "retail's is stock's picture saved again", placed=r["placed"])
        elif r["why"]:
            put(n, "texture", stands, "retail fails: " + "; ".join(r["why"]), placed=r["placed"], rework=r.get("rework"))
        else:
            put(n, "texture", "retail", "reworked by Blizzard, every check passes", placed=r["placed"], fdid=r["fdid"], rework=r.get("rework"), memory=(r["retail"]["memory"], (r.get("reforged") or r.get("stock") or {}).get("memory", 0)))

    # the detail doodads
    for n, m in clutter["models"].items():
        why = m.get("why", [])
        if "retail" not in m:
            put(n, "clutter", "stands", "retail has no such file", id=m["id"])
        elif why:
            put(n, "clutter", "stands", "retail fails: " + "; ".join(why[:4]), id=m["id"], changes=m.get("changes"))
        elif not m.get("changes"):
            put(n, "clutter", "stands", "retail's holds stock's content: no rework", id=m["id"])
        else:
            bare = [x for x in m["changes"] if not x.startswith("its texture")]
            reworked = bool(bare)
            if not reworked:
                pair = {"stock_textures": None}
                old, new = m.get("stock_texture_ids", [None])[0], m.get("retail_texture_ids", [None])[0]
                retail_cdn.fetch([x for x in (old, new) if x])
                if old and new and os.path.exists(retail_cdn.path(old)) and os.path.exists(retail_cdn.path(new)):
                    with open(retail_cdn.path(old), "rb") as f:
                        a = f.read()
                    with open(retail_cdn.path(new), "rb") as f:
                        reworked = reworked_picture(world.picture_difference(a, f.read()))
            if reworked:
                put(n, "clutter", "retail", "reworked (%s), every check passes" % "; ".join(m["changes"]), id=m["id"], fdid=m["fdid"], changes=m["changes"])
            else:
                put(n, "clutter", "stands", "retail's texture is stock's picture saved again", id=m["id"])
    save("choices.pkl", choices)
    summary = {}
    for c in choices.values():
        key = (c["kind"], c["choice"])
        summary[key] = summary.get(key, 0) + 1
    for key, count in sorted(summary.items()):
        print("%-8s %-9s %6d" % (key[0], key[1], count))


def cmd_list(text=""):
    text = text.lower()
    for n, c in sorted(load("choices.pkl").items()):
        if text in n or text in c["kind"] or text in c["choice"] or text in c["reason"].lower():
            print("%-8s %-8s %s  %s" % (c["kind"], c["choice"], n, c["reason"]))


# ---- what retail places and we do not -------------------------------------------------------------------------------

ADD_GROUND = 1.0        # yards: a prop's base over the ground: over this it would be seen floating (it stood on what is not ours)
ADD_BUILDING = 80.0     # yards from a map object retail added: what stands there belongs to it
LATER = ("world\\expansion03\\", "world\\expansion04\\", "world\\expansion05\\", "world\\expansion06\\", "world\\expansion07\\", "world\\expansion08\\", "world\\expansion09\\", "world\\expansion10\\", "world\\expansion11\\")


def _ground_at(heights, pos):
    """The ground at an ADT position: the nearest vertex of its chunk's 145 (rows along z, columns along x, the inner rows between)."""
    step = 33.333332 / 8.0
    ix, iy = int(pos[0] // 33.333332) % 16, int(pos[2] // 33.333332) % 16
    grid = heights.get((ix, iy))
    if grid is None:
        return None
    fx = (pos[0] % 33.333332) / step
    fz = (pos[2] % 33.333332) / step
    best, value = 1e9, None
    index = 0
    for row in range(17):
        odd = row % 2
        for col in range(8 if odd else 9):
            x, z = col + (0.5 if odd else 0.0), row / 2.0
            d = (x - fx) ** 2 + (z - fz) ** 2
            if d < best:
                best, value = d, grid[index]
            index += 1
    return float(value)


def cmd_additions():
    """Retail's placements on tiles whose ground is ours (heights within 0.05 yd, holes equal) that no stock placement answers:
    each with its source, and whether a player could get stuck on it or see it floating. Only the ones that cannot are added."""
    import math
    wait_for_memory()
    cand, ids = [], set()
    for row in iter_tiles():
        if "retail_mddf" not in row or not (row.get("ground_max", 9) <= 0.05 and row.get("holes", 1) == 0):
            continue
        stock_uid = {r[1] for r in row["stock_mddf"]}
        stock_w = {(round(r[2][0]), round(r[2][2])) for r in row["stock_modf"]}
        new_wmo = [r[2] for r in row["retail_modf"] if (round(r[2][0]), round(r[2][2])) not in stock_w]
        for name, uid, pos, rot, scale, flags in row["retail_mddf"]:
            if uid in stock_uid:
                continue
            near = [r[0] for r in row["stock_mddf"] if math.dist(r[2], pos) < 1.5]
            building = any(math.dist(w, pos) < ADD_BUILDING for w in new_wmo)
            cand.append((row["key"], name, uid, pos, rot, scale, flags, building, near))
            if isinstance(name, int):
                ids.add(name)
    # names by id: the one line each
    by_id = {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            if int(fid) in ids:
                by_id[int(fid)] = world.norm(path)
    files = source_files()
    choices = load("choices.pkl")
    models = {}

    def judge(path, fid):
        """Whether this file can be added at all, whichever file the client would serve for its path."""
        data, label = None, None
        for reader, what in ((files.read_reforged, "reforged"), (files.read_stock, "stock")):
            data = reader(path)
            if data:
                label = what
                break
        chosen = choices.get(path, {}).get("choice") == "retail"
        retail_bytes = None
        if fid:
            retail_cdn.fetch([fid])
            if os.path.exists(retail_cdn.path(fid)):
                with open(retail_cdn.path(fid), "rb") as f:
                    retail_bytes = f.read()
        out = {"serves": "retail" if chosen or not data else label, "fid": fid}
        solid = 0
        emitters, ribbons, seqs, lights, surface = 0, 0, 0, 0, 0
        for d in (data, retail_bytes):
            if not d:
                continue
            m = world.Model(d)
            solid = max(solid, len(m.collision()[0]) // 3)
            emitters, ribbons, lights = max(emitters, m.arr(296)[0]), max(ribbons, m.arr(288)[0]), max(lights, m.arr(264)[0])
            seqs = max(seqs, m.arr(28)[0])
            surface = max(surface, m.arr(60)[0])
        out.update(solid=solid, emitters=emitters, ribbons=ribbons, lights=lights, seqs=seqs, surface=surface, have=bool(data or retail_bytes))
        return out

    rows = []
    for key, name, uid, pos, rot, scale, flags, building, near in cand:
        path = by_id.get(name, "") if isinstance(name, int) else name
        fid = name if isinstance(name, int) else None
        if path in near:
            rows.append(dict(key=key, path=path, uid=uid, verdict="no", why="the same file within 1.5 yd under a new number: not an addition"))
            continue
        if not path:
            rows.append(dict(key=key, path="?%s" % name, uid=uid, verdict="no", why="no name in the listfile"))
            continue
        if path not in models:
            models[path] = judge(path, fid)
        m = models[path]
        row = dict(key=key, path=path, uid=uid, pos=pos, rot=rot, scale=scale, flags=flags & 1, fid=fid, model=m)
        if building:
            row.update(verdict="no", why="within %d yd of a map object retail added" % ADD_BUILDING)
        elif not m["have"]:
            row.update(verdict="no", why="file not in the build")
        elif m["solid"]:
            row.update(verdict="no", why="has collision (%d triangles): a player could get stuck on it" % m["solid"])
        elif path.startswith(LATER):
            row.update(verdict="no", why="a later expansion's art for a later story")
        elif "\\activedoodads\\" in path:
            row.update(verdict="no", why="an active doodad: it answers to something the realm does not place")
        elif "\\critter\\" in path:
            row.update(verdict="add", why="critter, no collision")
        elif (m["emitters"] or m["ribbons"]) and not m["surface"]:
            row.update(verdict="add", why="effect: %d emitters, no surface of its own to float, no collision" % m["emitters"])
        else:
            row.update(verdict="check_ground")
        rows.append(row)
    # the rest stand or float by the ground under them
    by_tile = {}
    for r in rows:
        if r["verdict"] == "check_ground":
            by_tile.setdefault(r["key"], []).append(r)
    for key, group in by_tile.items():
        name = "world\\maps\\%s\\%s_%d_%d.adt" % (key[0].lower(), key[0].lower(), key[1], key[2])
        heights = world._height_grid(world.adt_read(files.read_stock(name)))
        for r in group:
            ground = _ground_at(heights, r["pos"])
            if ground is None:
                r.update(verdict="no", why="no ground read")
            elif abs(r["pos"][1] - ground) > ADD_GROUND:
                r.update(verdict="no", why="%.1f yd off the ground: it stood on something not ours" % (r["pos"][1] - ground))
            else:
                r.update(verdict="add", why="prop, no collision, on the ground within %.1f yd" % abs(r["pos"][1] - ground))
    save("additions.pkl", rows)
    tally = {}
    for r in rows:
        k = (r["verdict"], r["why"].split(":")[0][:40] if r["verdict"] == "no" else r["path"])
        tally[k] = tally.get(k, 0) + 1
    print("%d candidates, %d added" % (len(rows), sum(1 for r in rows if r["verdict"] == "add")))
    for k, v in sorted(tally.items(), key=lambda kv: (kv[0][0], -kv[1])):
        print(v, k)


def additions_blob():
    """The table the client reads (MapChunk.cpp, CreateRetailAdditions): rows of map name offset, path offset, a doodad's record; then the strings."""
    rows = [r for r in load("additions.pkl") if r["verdict"] == "add"]
    strings = bytearray(b"\0")
    at = {}

    def text(value):
        if value not in at:
            at[value] = len(strings)
            strings.extend(value.encode("latin-1") + b"\0")
        return at[value]

    body = bytearray()
    for r in rows:
        body += struct.pack("<II3f3fHH", text(r["key"][0]), text(r["path"]), *r["pos"], *r["rot"], r["scale"], r["flags"])
    return struct.pack("<4sII", b"AGA1", len(rows), len(strings)) + bytes(body) + bytes(strings), rows


# ---- ground clutter's tables --------------------------------------------------------------------------------------

def clutter_choice():
    """The rows retail changed that 3.3.5's tiles use: retail's where it adds (ours empty or retail's at least as dense) and every doodad
    it names can be drawn; (rows chosen, new doodad rows, rows kept with why)."""
    data = load("clutter.pkl")
    files = source_files()
    tex, doodad = clutter_tables(files)
    choices = load("choices.pkl")
    by_id = {m["id"]: n for n, m in data["models"].items()}
    new_doodads, chosen, kept = {}, {}, {}
    for i, r in data["rows"].items():
        if not r["used"] or r["retail_doodads"] is None:
            continue
        if r["retail_doodads"] == r["doodads"] and r["retail_density"] == r["density"] and r["retail_weights"] == r["weights"]:
            continue
        ours_empty = not any(r["doodads"])
        if not any(r["retail_doodads"]):
            kept[i] = "retail's row is empty"
            continue
        if not ours_empty and r["retail_density"] < r["density"]:
            kept[i] = "retail's is sparser: density %d against %d" % (r["retail_density"], r["density"])
            continue
        bad = None
        for d in r["retail_doodads"]:
            if not d or d in by_id:
                continue
            row = data["retail_doodads"].get(d)
            if not row or not row["ModelFileID"]:
                bad = "doodad %d has no model" % d
                break
            new_doodads[d] = row
        if bad:
            kept[i] = bad
            continue
        chosen[i] = r
    return chosen, new_doodads, kept, tex, doodad


def _weights_of_16(weights):
    """3.3.5 deals a row's weights into 16 slots and laps over them (CMapChunk::CreateDetailDoodads): retail's 25, 25, 25, 25 would leave
    the last doodad alone. The same shares in 16, largest remainders first, none that retail holds lost."""
    total = sum(weights)
    if not total:
        return list(weights)
    exact = [w * 16.0 / total for w in weights]
    out = [max(int(e), 1) if w else 0 for e, w in zip(exact, weights)]
    order = sorted(range(4), key=lambda i: exact[i] - int(exact[i]), reverse=True)
    i = 0
    while sum(out) < 16:
        if weights[order[i % 4]]:
            out[order[i % 4]] += 1
        i += 1
    while sum(out) > 16:
        j = max(range(4), key=lambda k: out[k])
        out[j] -= 1
    return out


def clutter_dbcs():
    """Stock's two tables with the chosen rows: GroundEffectTexture patched in place, GroundEffectDoodad with what retail adds."""
    chosen, new_doodads, kept, tex, doodad = clutter_choice()
    files = source_files()
    _, by_id = listfile(prefix=DETAIL)
    raw = bytearray(files.read_stock("DBFilesClient\\GroundEffectTexture.dbc"))
    magic, records, fields, size, strings = struct.unpack_from("<4s4I", raw, 0)
    if fields != 11 or size != 44:
        raise SystemExit("GroundEffectTexture.dbc: %d fields, %d bytes" % (fields, size))
    for i in range(records):
        at = 20 + i * size
        row = chosen.get(struct.unpack_from("<I", raw, at)[0])
        if row:
            struct.pack_into("<4I4II", raw, at + 4, *row["retail_doodads"], *_weights_of_16(row["retail_weights"]), row["retail_density"])
    stock_doodad = files.read_stock("DBFilesClient\\GroundEffectDoodad.dbc")
    magic, records2, fields2, size2, strings2 = struct.unpack_from("<4s4I", stock_doodad, 0)
    if fields2 != 3 or size2 != 12:
        raise SystemExit("GroundEffectDoodad.dbc: %d fields, %d bytes" % (fields2, size2))
    body = bytearray(stock_doodad[20:20 + records2 * size2])
    text = bytearray(stock_doodad[20 + records2 * size2:])
    added, models = [], []
    for d, row in sorted(new_doodads.items()):
        fid = row["ModelFileID"]
        path = by_id.get(fid)
        if not path or not path.startswith(DETAIL):
            continue
        models.append((path, fid))
        offset = len(text)
        text += path[len(DETAIL):].encode("latin-1") + b"\0"
        body += struct.pack("<III", d, offset, row["Flags"] & 0xFFFF)
        added.append(d)
    head = struct.pack("<4s4I", b"WDBC", records2 + len(added), 3, 12, len(text))
    return bytes(raw), head + bytes(body) + bytes(text), chosen, added, models, kept


def cmd_clutter_tables():
    wait_for_memory()
    _, _, chosen, added, models, kept = clutter_dbcs()
    print("rows taken from retail %d, doodad rows added %d, rows kept %d" % (len(chosen), len(added), len(kept)))
    for i, r in sorted(chosen.items(), key=lambda kv: -kv[1]["used"]):
        print(" taken", i, "used", r["used"], r["doodads"], r["density"], "->", r["retail_doodads"], r["retail_weights"], r["retail_density"])
    for i, why in sorted(kept.items()):
        print(" kept", i, why)
    print(models)


# ---- the archives ------------------------------------------------------------------------------------------------

PACK_PREFIX = "retail-ground-"
ADDITIONS = "Atherion\\GroundAdditions.bin"
DOODADS = "Atherion\\GroundDoodads.bin"


def doodad_table():
    """What retail's GroundEffectDoodad holds and 3.3.5's has not: the client's RetailClutter.cpp reads it by id."""
    import retail_db2
    rows = retail_db2.Tables()["GroundEffectDoodad"]
    out = []
    for r in rows:
        out.append(struct.pack("<I6f", r["ID"], r["Animscale"], r["Pushscale"], r["Size_variation_min"], r["Size_variation_max"], r["Rotation_variation_min"], r["Rotation_variation_max"]))
    return struct.pack("<4sI", b"AGD1", len(out)) + b"".join(out)


def stock_models(choices):
    """The doodads that go back: stock's model and skins, at the path; a texture Reforged painted for its own coordinates goes back too, unless
    a model of Reforged's standing on other coordinates than stock's names it: that is listed and the texture stays."""
    files = source_files()
    props = load("props.pkl")
    back = [n for n, c in choices.items() if c["kind"] == "model" and c["choice"] == "stock" and "stock's goes back" in c["reason"]]
    standing = {}
    for n, c in choices.items():
        if c["kind"] == "model" and c["choice"] == "reforged":
            for t in props.get(n, {}).get("stock_textures") or ():
                standing.setdefault(t, []).append(n)
    out, taken, conflicts = [], set(), []

    def coordinates_differ(model):
        a, b = files.read_stock(model), files.read_reforged(model)
        if not a or not b:
            return True
        ma, mb = model_content(a), model_content(b)
        return ma["nv"] != mb["nv"] or _vertices_differ(ma, mb) > REWORK_VERTICES

    for n in sorted(back):
        data = files.read_stock(n)
        out.append((n, data))
        m = world.Model(data)
        for view in range(m.views()):
            skin = "%s%02d.skin" % (n[:-3], view)
            d = files.read_stock(skin)
            if d:
                out.append((skin, d))
        for t in m.textures():
            name = world.norm(t[2])
            if not name or name in taken:
                continue
            stock, reforged = files.read_stock(name), files.read_reforged(name)
            if not stock or not reforged:
                continue
            why = world.texture_checks(world.blp_measure(stock), world.blp_measure(reforged))
            if not why:
                continue
            others = [o for o in standing.get(name, ()) if o not in back and coordinates_differ(o)]
            if others:
                conflicts.append((name, others[:3]))
                continue
            taken.add(name)
            out.append((name, stock))
    return out, conflicts


def _write_archive(stem, files, folder):
    """One archive, written beside its place and moved in. A running client holds the old one and Windows refuses the swap: then it goes in as
    <stem>2, or 3, which sort above it ('2' over '.') and are read first, until a pack finds the old one free and takes the others away."""
    import storm
    target = os.path.join(folder, stem + ".MPQ")
    storm.write_archive(target + ".new", sorted(files))
    placed = None
    for candidate in (target, os.path.join(folder, stem + "2.MPQ"), os.path.join(folder, stem + "3.MPQ")):
        try:
            os.replace(target + ".new", candidate)
            placed = candidate
            break
        except PermissionError:
            print("%s held by a client" % os.path.basename(candidate))
    if placed is None:
        raise SystemExit("%s: every name held" % stem)
    if placed == target:
        for later in ("-2", "2", "3"):
            try:
                if os.path.exists(os.path.join(folder, stem + later + ".MPQ")):
                    os.remove(os.path.join(folder, stem + later + ".MPQ"))
            except PermissionError:
                print("%s%s held by a client: it reads as the newest until the next pack" % (stem, later))
    print("%s: %d files, %.1f MiB of file bytes, %.1f MiB on disk" % (os.path.basename(placed), len(files), sum(len(d) for _, d in files) / 1048576.0, os.path.getsize(placed) / 1048576.0), flush=True)
    return [(placed, files)]


def cmd_pack(folder=None):
    """Every file chosen, Blizzard's bytes unchanged at the path the world names, what a retail model names at FileData\\<id>.<ext>;
    read back and compared."""
    import retail_files
    import storm
    wait_for_memory()
    folder = folder or os.path.join(GAME_DATA, "Atherion")
    choices = load("choices.pkl")
    retail = world_load("retail.pkl")

    def data_of(fdid):
        with open(retail_cdn.path(fdid), "rb") as f:
            return f.read()

    textures = []
    for n, c in sorted(choices.items()):
        if c["choice"] == "retail" and c["kind"] in ("terrain", "texture"):
            d = data_of(c["fdid"])
            if not world.blp_info(d):
                raise SystemExit("not BLP2: %s" % n)
            textures.append((n, d))
    models = [n for n, c in sorted(choices.items()) if c["kind"] in ("model", "clutter") and c["choice"] == "retail"]
    closure = retail_files.Closure()
    named = []
    for n in models:
        fid = choices[n].get("fdid") or (retail.get(n) or {}).get("fdid")
        closure.add(fid, "m2")
        named.append((n, fid))
    failed = closure.fetch()
    if failed:
        print("refused by the CDN: %s" % sorted(failed)[:20])
    bad = {f for f in failed}
    held = _held_fileids()
    files_out = []
    size = 0
    for fdid, ext in sorted(closure.files.items()):
        if fdid in bad or retail_files.name(fdid, ext).lower() in held:
            continue
        cached = retail_files.source(fdid, ext)
        if cached:
            with open(cached, "rb") as f:
                files_out.append((retail_files.name(fdid, ext), f.read()))
    roots = [(n, data_of(f)) for n, f in named if f not in bad]
    written = []
    if textures:
        written += _write_archive(PACK_PREFIX + "textures", textures, folder)
    if roots or files_out:
        written += _write_archive(PACK_PREFIX + "models", roots + files_out, folder)
    gtex, gdoodad, _, _, clutter_models, _ = clutter_dbcs()
    blob, _ = additions_blob()
    tables = [("DBFilesClient\\GroundEffectTexture.dbc", gtex), ("DBFilesClient\\GroundEffectDoodad.dbc", gdoodad), (ADDITIONS, blob), (DOODADS, doodad_table())]
    stock_back, conflicts = stock_models(choices)
    tables += stock_back
    print("stock's doodads back: %d files; textures shared with a model of Reforged's that stands, on other coordinates: %s" % (len(stock_back), conflicts[:8]))
    extra = retail_files.Closure()
    extra_roots = []
    for path, fid in clutter_models:
        extra.add(fid, "m2")
        extra_roots.append((path, fid))
    for row in load("additions.pkl"):
        if row["verdict"] == "add" and row["model"]["serves"] == "retail" and row["model"]["fid"]:
            extra.add(row["model"]["fid"], "m2")
            extra_roots.append((row["path"], row["model"]["fid"]))
    failed2 = extra.fetch()
    for fdid, ext in sorted(extra.files.items()):
        if fdid in failed2 or retail_files.name(fdid, ext).lower() in held or any(n == retail_files.name(fdid, ext) for n, _ in files_out):
            continue
        cached = retail_files.source(fdid, ext)
        if cached:
            with open(cached, "rb") as f:
                tables.append((retail_files.name(fdid, ext), f.read()))
    seen = {n for n, _ in roots}
    for path, fid in extra_roots:
        if path not in seen and fid not in failed2:
            seen.add(path)
            tables.append((path, data_of(fid)))
    written += _write_archive(PACK_PREFIX + "tables", tables, folder)
    wrong = 0
    for target, chunk in written:
        with storm.Archive(target) as a:
            for name, data in chunk:
                if a.read(name) != data:
                    wrong += 1
                    print("WRONG", target, name)
    print("read back %d files, %d wrong" % (sum(len(c) for _, c in written), wrong))
    save("pack.pkl", {"written": [(t, [(n, len(d)) for n, d in c]) for t, c in written]})
    return 1 if wrong else 0


def _held_fileids():
    """FileData\\ names some other archive of ours already serves, so a model's closure does not carry a second copy."""
    path = _path("atherion_filedata.pkl")
    if os.path.exists(path):
        return load("atherion_filedata.pkl")
    index = world_load("index.pkl")
    names = {n for n in index["atherion"] if n.startswith("filedata\\")}
    del index
    save("atherion_filedata.pkl", names)
    return names


COMMANDS = {"tiles": cmd_tiles, "summary": cmd_tile_summary, "terrain": cmd_terrain, "props": cmd_props, "clutter": cmd_clutter, "textures": cmd_textures, "collision": cmd_collision, "collision2": cmd_collision2, "choose": cmd_choose, "additions": cmd_additions, "clutter_tables": cmd_clutter_tables, "list": cmd_list, "pack": cmd_pack}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        return 1
    return COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0


if __name__ == "__main__":
    sys.exit(main())

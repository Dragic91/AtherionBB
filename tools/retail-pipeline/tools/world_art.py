"""The world's art direction: an old model or terrain layer to a modern one of another path, by look, zone by zone. Same maps, placements and heights.

  python -I pipeline/tools/world_art.py placements   every doodad placement of every 3.3.5 tile and map object, with its zone; every terrain layer's use
  python -I pipeline/tools/world_art.py catalogue    retail's candidate models and tilesets: size, triangles, bones, batches, textures, colour, wind, LOD skins
  python -I pipeline/tools/world_art.py old          the same measures of every placed model of ours
  python -I pipeline/tools/world_art.py check        a walk of every placement against the mapping: resolve, scale, collision, base. --mutate shows each kind of fault fails
  python -I pipeline/tools/world_art.py cost         triangles, bones, batches, texture memory per zone and at the sample places, before and after
  python -I pipeline/tools/world_art.py pack [dir]   the named archives

Work files and packs live on E (WORK below): nothing here writes to C. Mapping rows, one per old model or layer, with a reason: pipeline/retail/world_art/*.tsv.
"""
import array
import os
import pickle
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import ROOT, WORKSPACE  # noqa: E402

WORK = os.environ.get("ATHERION_WORLD_ART", os.path.join(WORKSPACE, "downloads", "world_art"))
os.environ["TMP"] = os.environ["TEMP"] = os.path.join(WORK, "tmp")
os.makedirs(os.environ["TMP"], exist_ok=True)
import tempfile  # noqa: E402
tempfile.tempdir = os.environ["TMP"]

import retail_world_assets as world  # noqa: E402
import world_kinds  # noqa: E402

MAPPING = os.path.join(ROOT, "retail", "world_art")


def work(name):
    return os.path.join(WORK, name)


def save(name, value):
    with open(work(name) + ".tmp", "wb") as f:
        pickle.dump(value, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(work(name) + ".tmp", work(name))


def load(name):
    with open(work(name), "rb") as f:
        return pickle.load(f)


def areas(files):
    """{area id: (zone name, map id)}: a zone is the area with no parent."""
    import dbc
    t = dbc.Dbc(files.read_stock("DBFilesClient\\AreaTable.dbc"))
    rows = {}
    for i in range(t.count):
        rows[t.u32(i, 0)] = (t.u32(i, 1), t.u32(i, 2), t.str(i, 11))
    out = {}
    for a, (m, parent, name) in rows.items():
        seen = 0
        while parent and parent in rows and seen < 8:
            _, parent, name = rows[parent]
            seen += 1
        out[a] = name
    return out


def cmd_placements():
    """Reads what the realm's world holds: stock's tile, Reforged's only where stock has none."""
    t0 = time.time()
    files = world._worker_files()
    zones = areas(files)
    maps = world._maps(files)
    names, name_index = [], {}
    wmo_names, wmo_index = [], {}
    # one row a placement, in columns: compact and read by the check
    columns = {k: array.array(c) for k, c in (("name", "I"), ("map", "H"), ("zone", "H"), ("uid", "I"), ("scale", "H"), ("flags", "H"))}
    pos = array.array("f")
    rot = array.array("f")
    zone_names, zone_index = [], {}
    map_names = []
    layers = {}          # layer -> {zone: tiles}
    wmo_places = {}      # root -> {(map, zone): n}
    wdt_wmos = {}
    tiles = 0
    buildings = []

    def zone_of(name):
        if name not in zone_index:
            zone_index[name] = len(zone_names)
            zone_names.append(name)
        return zone_index[name]

    def model_of(name):
        if name not in name_index:
            name_index[name] = len(names)
            names.append(name)
        return name_index[name]

    for mid, directory in sorted(maps.items()):
        wdt = world.norm("World\\Maps\\%s\\%s.wdt" % (directory, directory))
        data = files.read_stock(wdt)
        if data is None:
            continue
        map_at = len(map_names)
        map_names.append(directory)
        flagged = []
        for tag, at, size in world.map_chunks(data):
            if tag == "MAIN":
                for i in range(size // 8):
                    if struct.unpack_from("<I", data, at + i * 8)[0] & 1:
                        flagged.append((i % 64, i // 64))
            elif tag == "MWMO":
                for root in world.strings(data[at:at + size]).values():
                    r = world.norm(root)
                    wmo_places.setdefault(r, {})
                    wmo_places[r][(directory, directory)] = wmo_places[r].get((directory, directory), 0) + 1
        for x, y in flagged:
            name = world.norm("World\\Maps\\%s\\%s_%d_%d.adt" % (directory, directory, x, y))
            data = files.read_stock(name) or files.read_reforged(name)
            if data is None:
                continue
            tile = world.adt_read(data)
            tiles += 1
            tile_zones = {}
            for a in tile["areas"].values():
                z = zones.get(a, directory)
                tile_zones[z] = tile_zones.get(z, 0) + 1
            for tex in tile["mtex"]:
                row = layers.setdefault(world.norm(tex), {})
                for z, c in tile_zones.items():
                    row[z] = row.get(z, 0) + c
            model_names = [tile["mmdx"].get(o) for o in tile.get("mmid", ())]
            wmo_list = [tile["mwmo"].get(o) for o in tile.get("mwid", ())]
            for rec in tile["mddf"]:
                n, uid, p, r, scale, flags = rec
                if n >= len(model_names) or not model_names[n]:
                    continue
                # a chunk is 33.33 yd and a tile holds 16: the placement's own chunk gives its zone
                cx = min(15, max(0, int((p[0] / 533.33333 - x) * 16)))
                cy = min(15, max(0, int((p[2] / 533.33333 - y) * 16)))
                a = tile["areas"].get((cx, cy))
                columns["name"].append(model_of(world.model_name(model_names[n])))
                columns["map"].append(map_at)
                columns["zone"].append(zone_of(zones.get(a, directory)))
                columns["uid"].append(uid)
                columns["scale"].append(scale)
                columns["flags"].append(flags)
                pos.extend(p)
                rot.extend(r)
            for rec in tile["modf"]:
                n = rec[0]
                if n >= len(wmo_list) or not wmo_list[n]:
                    continue
                p = rec[2]
                cx = min(15, max(0, int((p[0] / 533.33333 - x) * 16)))
                cy = min(15, max(0, int((p[2] / 533.33333 - y) * 16)))
                r = world.norm(wmo_list[n])
                buildings.append((map_at, rec[1]) + tuple(rec[4]))
                key = (directory, zones.get(tile["areas"].get((cx, cy)), directory))
                wmo_places.setdefault(r, {})
                wmo_places[r][key] = wmo_places[r].get(key, 0) + 1
        print("%-32s %4d tiles, %8d placements, %.0f s" % (directory, len(flagged), len(columns["uid"]), time.time() - t0), flush=True)

    # a map object's doodads: every set, each placed once per place of the map object (what a set shows is the placement's own)
    wmo_doodads = {}
    for root, places in sorted(wmo_places.items()):
        data = files.read_stock(root) or files.read_reforged(root)
        if data is None:
            continue
        r = world.wmo_root(data)
        rows = {}
        for d in r["modd"]:
            n = r["modn"].get(d[0]) if isinstance(d[0], int) else None
            if not n:
                continue
            n = world.model_name(n)
            row = rows.setdefault(n, {"count": 0, "scales": set()})
            row["count"] += 1
            if len(d) > 3:
                row["scales"].add(round(d[3], 3))
        wmo_doodads[root] = rows
    save("placements.pkl", {"names": names, "zones": zone_names, "maps": map_names, "layers": layers, "wmo_places": wmo_places, "wmo_doodads": wmo_doodads,
                            "columns": {k: v.tobytes() for k, v in columns.items()}, "pos": pos.tobytes(), "rot": rot.tobytes(), "tiles": tiles, "buildings": buildings})
    print("%d tiles, %d placements of %d models, %d zones, %d layers, %d map objects, %.0f s" % (tiles, len(columns["uid"]), len(names), len(zone_names), len(layers), len(wmo_places), time.time() - t0))


# ---- measuring a model -------------------------------------------------------------------------------------------

def trunk_xy(pos):
    """Where a tree's trunk rises from the ground: the middle of what stands over its origin's height and under an eighth of its top, the outermost 15% each way left out for a low branch. A giant's roots sprawl below the ground to one side: the lowest tenth's centre is theirs, 27 yd off for Val'sharah's great tree. Too few points: the lowest tenth's."""
    import numpy as np
    top = float(pos[:, 2].max())
    band = pos[(pos[:, 2] > 0.0) & (pos[:, 2] < 0.12 * top)]
    if len(band) < 8:
        return shape_of(pos)["base_xy"]
    return [float(np.percentile(band[:, i], 15) + np.percentile(band[:, i], 85)) / 2.0 for i in (0, 1)]


def shape_of(pos):
    """Where a model's base stands against its origin, the pivot a placement turns it on, and how far it reaches from there. A base off the origin floats or sinks on a slope; a reach past the old one's goes through what stood beside it."""
    import numpy as np
    low_z, high_z = float(pos[:, 2].min()), float(pos[:, 2].max())
    low = pos[pos[:, 2] < low_z + 0.1 * (high_z - low_z)]
    centre = low[:, :2].mean(axis=0) if len(low) else np.zeros(2)
    return {"base_xy": [float(centre[0]), float(centre[1])], "reach": float(np.hypot(pos[:, 0], pos[:, 1]).max())}


def measure_model(data, read_skin):
    """What art direction and cost need of an M2 of either format; read_skin(view) gives a skin's bytes or None. Every count is bounded by the file."""
    m = world.Model(data)
    d = m.d
    size = len(d)

    def arr(at, stride):
        n, o = struct.unpack_from("<II", d, at)
        if n and (o + n * stride > size or n > 5000000):
            raise ValueError("array at %#x runs past the file" % at)
        return n, o

    out = {"retail": m.retail, "flags": struct.unpack_from("<I", d, 0x10)[0], "sfid": list(m.sfid), "txid": list(m.txid)}
    nb, ob = arr(0x2C, 88)
    nv, ov = arr(0x3C, 48)
    out["bones"] = nb
    out["verts"] = nv
    out["views"] = struct.unpack_from("<I", d, 0x44)[0]
    nseq, oseq = arr(0x1C, 64)
    out["seqs"] = nseq
    out["seq_ids"] = sorted({struct.unpack_from("<H", d, oseq + i * 64)[0] for i in range(nseq)})[:12]
    if not nv:
        raise ValueError("no vertices")
    import numpy as np
    verts = np.frombuffer(d, dtype="<f4", count=nv * 12, offset=ov).reshape(nv, 12)
    pos = verts[:, 0:3]
    out["box"] = [float(x) for x in pos.min(axis=0)] + [float(x) for x in pos.max(axis=0)]
    out["bounds"] = m.bounds()[0]
    out["trunk_xy"] = trunk_xy(pos)
    out["radial"] = float(np.percentile(np.hypot(pos[:, 0], pos[:, 1]), 98))
    # the trunk: how far the vertices below a tenth of the height spread: roots and base
    h = out["box"][5] - out["box"][2]
    low = pos[pos[:, 2] < out["box"][2] + 0.1 * h]
    out["base_radius"] = float(np.percentile(np.hypot(low[:, 0], low[:, 1]), 90)) if len(low) else 0.0
    out.update(shape_of(pos))
    # retail's level of detail: LDV1's levels, none where the chunk is absent (0x101106520), and what skins the file holds past its profiles
    levels = 0
    if "LDV1" in m.chunks:
        at, _ = m.chunks["LDV1"]
        levels = max(struct.unpack_from("<H", data, at + 2)[0] - 1, 0)
    out["ldv1"] = min(levels, max(len(m.sfid) - out["views"], 0))
    # sway: bones whose rotation or translation has keys in a sequence
    moving = 0
    for i in range(nb):
        at = ob + i * 88
        for track in (at + 16, at + 36, at + 56):       # 16 bytes of ids, then translation, rotation, scale, 20 bytes each
            nt, ot = struct.unpack_from("<II", d, track + 4)
            if nt and ot + nt * 8 <= size:
                any_keys = False
                for s in range(min(nt, 64)):
                    keys, _ = struct.unpack_from("<II", d, ot + s * 8)
                    if keys > 1:
                        any_keys = True
                        break
                if any_keys:
                    moving += 1
                    break
    out["moving_bones"] = moving
    out["sequences_external"] = "AFID" in m.chunks
    nt, ot = arr(0x50, 16)
    textures = []
    for i in range(nt):
        kind, flags, nn, on = struct.unpack_from("<IIII", d, ot + i * 16)
        name = ""
        if nn and on + nn <= size:
            name = d[on:on + nn].split(b"\0")[0].decode("latin-1")
        fid = m.txid[i] if i < len(m.txid) else 0
        textures.append((kind, flags, name, fid))
    out["textures"] = textures
    nmat, omat = arr(0x70, 4)
    materials = [struct.unpack_from("<HH", d, omat + i * 4) for i in range(nmat)]
    ntl, otl = arr(0x80, 2)
    tex_lookup = list(struct.unpack_from("<%dH" % ntl, d, otl)) if ntl else []
    out["particles"] = struct.unpack_from("<I", d, 0x128)[0] if size > 0x130 else 0
    out["ribbons"] = struct.unpack_from("<I", d, 0x120)[0] if size > 0x130 else 0
    out["lights"] = struct.unpack_from("<I", d, 0x108)[0] if size > 0x130 else 0
    coll = m.collision()
    out["coll_tris"] = len(coll[0]) // 3
    out["coll_bounds"] = m.coll_bounds()[0]

    # skins: the first, and each level's cost
    lods = []
    shaders = set()
    key_tris = opaque_tris = blend_tris = 0
    used_textures = set()
    for view in range(max(out["views"], 1) + (len(m.sfid) - out["views"] if len(m.sfid) > out["views"] else 0)):
        skin = read_skin(view)
        if not skin or skin[:4] != b"SKIN":
            lods.append(None)
            continue
        n_ind, o_ind = struct.unpack_from("<II", skin, 12)
        n_sub, o_sub = struct.unpack_from("<II", skin, 28)
        n_bat, o_bat = struct.unpack_from("<II", skin, 36)
        lods.append({"tris": n_ind // 3, "subs": n_sub, "batches": n_bat})
        if view:
            continue
        for b in range(n_bat):
            at = o_bat + b * 24
            if at + 24 > len(skin):
                raise ValueError("a batch runs past the skin")
            shader, sub = struct.unpack_from("<HH", skin, at + 2)
            flags, prio, shader, sub, geo, color, mat, layer, count, tex_combo = struct.unpack_from("<BBHHHHHHHH", skin, at)
            shaders.add(shader)
            if sub >= n_sub:
                continue
            start, sub_count = 0, 0
            sa = o_sub + sub * 48
            if sa + 48 <= len(skin):
                _, _, _, _, start_i, count_i = struct.unpack_from("<HHHHHH", skin, sa)
                sub_count = count_i // 3
            blend = materials[mat][1] if mat < len(materials) else 0
            if blend == 1:
                key_tris += sub_count
            elif blend == 0:
                opaque_tris += sub_count
            else:
                blend_tris += sub_count
            for k in range(count):
                if tex_combo + k < len(tex_lookup):
                    used_textures.add(tex_lookup[tex_combo + k])
    out["lods"] = lods
    out["shaders"] = sorted(shaders)
    out["key_tris"], out["opaque_tris"], out["blend_tris"] = key_tris, opaque_tris, blend_tris
    out["used_textures"] = sorted(used_textures)
    return out


NATURE = ("tree", "bush", "rock", "boulder", "shrub", "flower", "fern", "plant", "grass", "stump", "vine", "mushroom", "cliff", "log", "pine", "oak", "palm", "root", "stone", "ivy", "weed", "reed", "cactus", "moss", "branch", "hedge", "leaf", "leaves", "willow", "birch", "maple", "fir", "spruce", "cedar", "thorn", "bramble", "lily", "pebble", "crag")
NOT_NATURE = ("/fx/", "artifact", "blockout", "deleteme", "playerhousing/housing_blockout", "_ph_", "/toy", "_toy", "brick", "/titan/", "cave_in", "/test/", "/template/", "/animation/", "/dungeon/", "/blockouts/")
FOLDERS = tuple("world/expansion%02d/doodads/" % i for i in range(1, 12))


def candidates():
    """{listfile path: FileDataID} of the modern models a tree, rock, bush or flower could be."""
    import retail_cdn
    out = {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            p = path.lower()
            if p.endswith(".m2") and "canopylesstree0" in p:
                out[p] = int(fid)       # a trunk Blizzard's later crowns stand on (crowns.tsv)
            if not p.endswith(".m2") or not p.startswith(FOLDERS):
                continue
            leaf = p.rsplit("/", 1)[1]
            if any(k in p for k in NOT_NATURE):
                continue
            # the kinds the owner names, fences, lamps, signs, carts and props as well as what grows (world_kinds.py)
            if any(k in leaf for k in NATURE) or world_kinds.kind_of(p) in world_kinds.LOOK_KINDS:
                out[p] = int(fid)
    return out


def cmd_catalogue(limit="0"):
    import retail_cdn
    t0 = time.time()
    cands = candidates()
    print("%d candidates" % len(cands), flush=True)
    done = load("catalogue.pkl") if os.path.exists(work("catalogue.pkl")) else {}
    todo = [p for p in sorted(cands) if p not in done]
    if int(limit):
        todo = todo[:int(limit)]
    for start in range(0, len(todo), 400):
        batch = todo[start:start + 400]
        failed = retail_cdn.fetch([cands[p] for p in batch])
        skins = []
        roots = {}
        for p in batch:
            fid = cands[p]
            if fid in failed or not os.path.exists(retail_cdn.path(fid)):
                done[p] = {"fid": fid, "error": "refused: %s" % failed.get(fid)}
                continue
            with open(retail_cdn.path(fid), "rb") as f:
                data = f.read()
            try:
                m = world.Model(data)
            except (ValueError, struct.error) as e:
                done[p] = {"fid": fid, "error": str(e)}
                continue
            roots[p] = data
            skins.extend(m.sfid)
        failed2 = retail_cdn.fetch(skins) if skins else {}
        for p, data in roots.items():
            fid = cands[p]
            m = world.Model(data)

            def read_skin(view, sfid=m.sfid, stem=p):
                if view < len(sfid) and sfid[view] not in failed2 and os.path.exists(retail_cdn.path(sfid[view])):
                    with open(retail_cdn.path(sfid[view]), "rb") as f:
                        return f.read()
                return None
            try:
                row = measure_model(data, read_skin)
                row["fid"] = fid
            except (ValueError, struct.error, IndexError) as e:
                row = {"fid": fid, "error": str(e)}
            done[p] = row
        save("catalogue.pkl", done)
        print("%d of %d, %.0f s" % (start + len(batch), len(todo), time.time() - t0), flush=True)
    bad = sum(1 for r in done.values() if "error" in r)
    print("%d measured, %d unreadable" % (len(done) - bad, bad))


def cmd_old():
    """Every model the world places, as the realm's files hold it (stock's), and what draws today."""
    t0 = time.time()
    files = world._worker_files()
    p = load("placements.pkl")
    names = set(p["names"])
    for rows in p["wmo_doodads"].values():
        names.update(rows)
    done = {}
    for n in sorted(names):
        data = files.read_stock(n) or files.read_reforged(n)
        if not data:
            done[n] = {"error": "no file"}
            continue

        def read_skin(view, stem=n[:-3]):
            return files.read_stock("%s%02d.skin" % (stem, view)) or files.read_reforged("%s%02d.skin" % (stem, view))
        try:
            done[n] = measure_model(data, read_skin)
            done[n]["stock"] = bool(files.read_stock(n))
        except (ValueError, struct.error, IndexError) as e:
            done[n] = {"error": str(e)}
    save("old.pkl", done)
    bad = sum(1 for r in done.values() if "error" in r)
    print("%d measured, %d unreadable, %.0f s" % (len(done) - bad, bad, time.time() - t0))


# ---- looking at it: the owner judges the look on a client; this is how the artist chooses among thousands -------------------

class Drawn:
    """A model's triangles as drawn: first skin, every batch's texture, read for a thumbnail. Reads a retail file by FileDataID, an old one at its path."""

    def __init__(self, path, row=None):
        import numpy as np
        import retail_cdn
        files = world._worker_files()
        retail = row is not None and row.get("fid")
        if retail:
            retail_cdn.fetch([row["fid"]] + row.get("sfid", [])[:1] + row.get("txid", []))
            data = open(retail_cdn.path(row["fid"]), "rb").read()
        else:
            data = files.read_stock(path) or files.read_reforged(path)
        m = world.Model(data)
        d = m.d
        if retail:
            skin = open(retail_cdn.path(m.sfid[0]), "rb").read()
        else:
            skin = files.read_stock(path[:-3] + "00.skin") or files.read_reforged(path[:-3] + "00.skin")
        nv, ov = struct.unpack_from("<II", d, 0x3C)
        v = np.frombuffer(d, dtype="<f4", count=nv * 12, offset=ov).reshape(nv, 12)
        n_vl, o_vl = struct.unpack_from("<II", skin, 4)
        n_i, o_i = struct.unpack_from("<II", skin, 12)
        n_s, o_s = struct.unpack_from("<II", skin, 28)
        n_b, o_b = struct.unpack_from("<II", skin, 36)
        vl = np.frombuffer(skin, dtype="<u2", count=n_vl, offset=o_vl)
        ind = np.frombuffer(skin, dtype="<u2", count=n_i, offset=o_i)
        ntl, otl = struct.unpack_from("<II", d, 0x80)
        lookup = struct.unpack_from("<%dH" % ntl, d, otl) if ntl else ()
        nm, om = struct.unpack_from("<II", d, 0x70)
        tex = m.textures()
        self.batches = []
        self.pictures = {}
        for b in range(n_b):
            flags, prio, shader, sub, geo, color, mat, layer, count, combo = struct.unpack_from("<BBHHHHHHHH", skin, o_b + b * 24)
            if layer or sub >= n_s:
                continue
            _, level, _, _, start, cnt = struct.unpack_from("<HHHHHH", skin, o_s + sub * 48)
            start += level << 16
            blend = struct.unpack_from("<HH", d, om + mat * 4)[1] if mat < nm else 0
            t = lookup[combo] if combo < len(lookup) else 0
            tris = vl[ind[start:start + cnt]].reshape(-1, 3)
            self.batches.append((tris, t, blend))
            if t not in self.pictures:
                self.pictures[t] = self._picture(m, tex, t, retail, files)
        self.v = v

    @staticmethod
    def _picture(m, tex, t, retail, files):
        import numpy as np
        import retail_cdn
        if t >= len(tex):
            return None
        name = tex[t][2]
        raw = None
        if retail and t < len(m.txid) and m.txid[t]:
            q = retail_cdn.path(m.txid[t])
            if os.path.exists(q):
                raw = open(q, "rb").read()
        elif name:
            raw = files.read_stock(world.norm(name)) or files.read_reforged(world.norm(name))
        if not raw:
            return None
        try:
            info = world.blp_info(raw)
            level = 0
            w, h = info["w"], info["h"]
            while max(w >> level, h >> level) > 256 and level + 1 < info.get("mips", 1):
                level += 1
            px = world.blp_decode(raw, info, level)
            return np.asarray(px)
        except (ValueError, IndexError, KeyError, struct.error):
            return None

    def mean_colour(self):
        """The colour the eye reads: texels that draw, by how much of the model's surface each batch covers."""
        import numpy as np
        total, weight = np.zeros(3), 0.0
        for tris, t, blend in self.batches:
            pic = self.pictures.get(t)
            if pic is None or not len(tris):
                continue
            uv = self.v[tris][:, :, 8:10].mean(axis=1)
            h, w = pic.shape[:2]
            xs = (uv[:, 0] % 1.0 * w).astype(int).clip(0, w - 1)
            ys = (uv[:, 1] % 1.0 * h).astype(int).clip(0, h - 1)
            texels = pic[ys, xs]
            if pic.shape[2] == 4 and blend == 1:
                texels = texels[texels[:, 3] > 128]
            if len(texels):
                total += texels[:, :3].sum(axis=0)
                weight += len(texels)
        return (total / weight).tolist() if weight else None

    def render(self, size):
        """A side view, the model filling its square; (size, size, 3) of bytes."""
        import numpy as np
        p = self.v[:, :3]
        box_min, box_max = p.min(axis=0), p.max(axis=0)
        span = max(float(box_max[0] - box_min[0]), float(box_max[2] - box_min[2]), 0.01)
        centre = (float(box_max[0] + box_min[0]) / 2, float(box_min[2]))
        k = (size - 2) / span
        out = np.full((size, size, 3), 60, dtype=np.uint8)
        depth = np.full((size, size), -1e9)
        sun = np.array([0.4, -0.6, 0.7])
        for tris, t, blend in self.batches:
            if blend > 1:
                continue
            pic = self.pictures.get(t)
            for a, b, c in tris[:: max(1, len(tris) // 6000)]:
                ax, ay = (p[a, 0] - centre[0]) * k + size / 2, size - 1 - (p[a, 2] - centre[1]) * k
                bx, by = (p[b, 0] - centre[0]) * k + size / 2, size - 1 - (p[b, 2] - centre[1]) * k
                cx, cy = (p[c, 0] - centre[0]) * k + size / 2, size - 1 - (p[c, 2] - centre[1]) * k
                x0, x1 = int(max(min(ax, bx, cx), 0)), int(min(max(ax, bx, cx), size - 1))
                y0, y1 = int(max(min(ay, by, cy), 0)), int(min(max(ay, by, cy), size - 1))
                area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if x1 < x0 or y1 < y0 or abs(area) < 1e-6:
                    continue
                ys, xs = np.mgrid[y0:y1 + 1, x0:x1 + 1]
                w1 = ((xs - ax) * (cy - ay) - (cx - ax) * (ys - ay)) / area
                w2 = ((bx - ax) * (ys - ay) - (xs - ax) * (by - ay)) / area
                w0 = 1 - w1 - w2
                inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
                if not inside.any():
                    continue
                z = w0 * p[a, 1] + w1 * p[b, 1] + w2 * p[c, 1]
                z = -z
                inside &= z > depth[y0:y1 + 1, x0:x1 + 1]
                if not inside.any():
                    continue
                shade = 0.65 + 0.35 * abs(float(self.v[a, 5:8] @ sun))
                if pic is None:
                    colour = np.array([200, 0, 200], dtype=float)[None, None, :] * np.ones(xs.shape + (3,))
                    alpha = np.ones(xs.shape, dtype=bool)
                else:
                    h, w = pic.shape[:2]
                    u = w0 * self.v[a, 8] + w1 * self.v[b, 8] + w2 * self.v[c, 8]
                    v = w0 * self.v[a, 9] + w1 * self.v[b, 9] + w2 * self.v[c, 9]
                    tx = (u % 1.0 * w).astype(int).clip(0, w - 1)
                    ty = (v % 1.0 * h).astype(int).clip(0, h - 1)
                    texel = pic[ty, tx]
                    colour = texel[:, :, :3].astype(float)
                    alpha = texel[:, :, 3] > 128 if pic.shape[2] == 4 and blend == 1 else np.ones(xs.shape, dtype=bool)
                inside &= alpha
                region = out[y0:y1 + 1, x0:x1 + 1]
                region[inside] = np.clip(colour[inside] * shade, 0, 255).astype(np.uint8)
                depth[y0:y1 + 1, x0:x1 + 1][inside] = z[inside]
        return out


def write_png(path, picture):
    import zlib
    h, w = picture.shape[:2]
    raw = b"".join(b"\0" + picture[y].tobytes() for y in range(h))

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def cmd_sheet(out, *patterns):
    """A contact sheet: `old:<regex>` and `new:<regex>`, in that order, each thumbnail with its row of measures printed. For the artist's eye only: no evidence of anything."""
    import re
    import numpy as np
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    rows = []
    for pattern in patterns:
        kind, _, rx = pattern.partition(":")
        rx = re.compile(rx)
        for n, r in sorted((old if kind == "old" else cat).items()):
            if "error" not in r and rx.search(n):
                rows.append((kind, n, r))
    cols, size = 8, 150
    rows = rows[:cols * 6]
    sheet = np.full(((size + 2) * ((len(rows) + cols - 1) // cols), (size + 2) * cols, 3), 20, dtype=np.uint8)
    for i, (kind, n, r) in enumerate(rows):
        b = r["box"]
        lod = r["lods"][0]["tris"] if r["lods"] and r["lods"][0] else 0
        try:
            d = Drawn(n, r if kind == "new" else None)
            pic = d.render(size)
            colour = d.mean_colour()
        except (ValueError, IndexError, struct.error, OSError) as e:
            print("%2d FAILED %s %s" % (i, n, e))
            continue
        y, x = (i // cols) * (size + 2), (i % cols) * (size + 2)
        sheet[y:y + size, x:x + size] = pic
        print("r%dc%d %s h%.0f w%.0f tris%d %s" % (i // cols, i % cols, n.replace(chr(92), "/").split("/")[-1][:-3], b[5] - b[2], max(b[3] - b[0], b[4] - b[1]), lod, [int(c) for c in colour] if colour else None), flush=True)
    write_png(out, sheet)


def texture_cost(row, retail, files=None):
    """(bytes on the card, largest side) of the textures a model names, whole mip chains, from their headers."""
    import retail_cdn
    total, largest = 0, 0
    for i, t in enumerate(row["textures"]):
        raw = None
        if retail:
            fid = t[3]
            if fid and os.path.exists(retail_cdn.path(fid)):
                raw = open(retail_cdn.path(fid), "rb").read()
        elif t[2]:
            raw = files.read_stock(world.norm(t[2])) or files.read_reforged(world.norm(t[2]))
        if raw:
            info = world.blp_info(raw)
            if info:
                total += world.blp_memory(info)
                largest = max(largest, info["w"], info["h"])
    return total, largest


def cmd_pairs(out, look, skip="0"):
    """What the artist looks at: each old file beside what the mapping draws there, most placed first, printed with its numbers. No evidence of anything."""
    import numpy as np
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    rows = sorted((r for r in load("rows.pkl") if r["look"] == look), key=lambda r: -r["placed"])[int(skip):]
    cols, size = 4, 145
    rows = rows[:cols * 3]
    sheet = np.full(((size + 3) * ((len(rows) + cols - 1) // cols), (size * 2 + 6) * cols, 3), 20, dtype=np.uint8)
    for i, r in enumerate(rows):
        y, x = (i // cols) * (size + 3), (i % cols) * (size * 2 + 6)
        try:
            sheet[y:y + size, x:x + size] = Drawn(r["old"]).render(size)
            sheet[y:y + size, x + size + 1:x + size * 2 + 1] = Drawn(r["new"], cat[r["new"]]).render(size)
        except (ValueError, IndexError, struct.error, OSError) as e:
            print("failed", r["old"], e)
        print("r%dc%d %s -> %s k%.2f lift%.1f tris %d>%d %dx" % (i // cols, i % cols, stem(r["old"]), stem(r["new"]), r["scale"], r["lift"], r["old_tris"], r["new_tris"], r["placed"]), flush=True)
    write_png(out, sheet)


def cmd_colours(kind="new"):
    import retail_cdn
    retail_cdn_error = retail_cdn.CdnError
    """The colour each model reads as, and what its textures cost: every candidate, or every placed model of ours."""
    t0 = time.time()
    name = "colours_%s.pkl" % kind
    done = load(name) if os.path.exists(work(name)) else {}
    rows = load("catalogue.pkl" if kind == "new" else "old.pkl")
    files = world._worker_files()
    for i, (n, r) in enumerate(sorted(rows.items())):
        if n in done or "error" in r:
            continue
        try:
            d = Drawn(n, r if kind == "new" else None)
            cost = texture_cost(r, kind == "new", files)
            done[n] = {"colour": d.mean_colour(), "memory": cost[0], "largest": cost[1]}
        except (ValueError, IndexError, struct.error, OSError, KeyError, retail_cdn_error) as e:
            done[n] = {"colour": None, "memory": 0, "largest": 0, "error": str(e)}
        if i % 500 == 0:
            save(name, done)
            print(i, "of", len(rows), "%.0f s" % (time.time() - t0), flush=True)
    save(name, done)
    print("done", len(done), "%.0f s" % (time.time() - t0))


# ---- the choice ---------------------------------------------------------------------------------------------------

OFFSET_LIMIT = 6.0              # yards: how far a row moves a drawn file to stand its true base under the old one
OFFSET_SHARE = 0.10             # or of the old file's reach, for a giant
SCALE_LIMITS = (0.35, 3.6)      # a drawn file past these shows its texture too coarse, or its leaves too fine: judged from Blizzard's own placements, 0.5 to 2.5 for most
WIDTH_LIMITS = (0.5, 1.9)     # the drawn width after scale against the old file's: a tree must fill the place the placement gave it
DRAW_LIMIT = 12                 # the drawn file's size against its own, the placement's scale in it
BASE_LIMIT = 1.5                # yards: the drawn base's centre from the old base's, at scale 1: past this on a slope it floats or sinks
REACH_GAIN = (2.5, 0.15)        # yards, and of the old reach: what a drawn file may reach past the old one, whichever is more: a branch through a wall
DRAW_BUDGET = 1500              # triangles a copy at its first draw: Duskwood's forest read +2.84 ms and p99 twice at 4,000: past this a row draws a level of Blizzard's own: retail's rule leaves level 0 standing over any distance a doodad is seen at (WORLD_ART.md)
ASPECT_LIMITS = (0.5, 2.0)      # height over width, against the old file's
COLOUR_LIMIT = 90.0             # of mean colour: a zone keeps its season and colour; past this it is another place
MAX_TRIANGLES = 6500            # a copy's first skin: past this a forest cannot hold its frame (world_art.py cost)
MAX_TEXTURE_SIDE = 2048
GAP_LIMIT = 1.25                # yards, at the scale most placements stand: a surface a player on foot stands on, past this from what is drawn, and his feet are in the air
GAP_REACH = 6.0                 # yards over the base: what a player on foot can reach. Over it only a flyer lands, inside the crown: GAP_HIGH then
GAP_HIGH = 7.0
TRUNK_BAND = (0.3, 3.0)         # yards over the base at which a player walks against a trunk
TRUNK_GAP = 3.5                 # yards: a wall of the old file past this from what is drawn, and something unseen stops him
TRUNK_OVER = 1.75               # yards: what is drawn past the old file's wall, and he walks into it
MAX_EMITTERS = 2                # falling petals and leaves are a modern tree's: more and it costs
WALKABLE = 0.64                 # a normal's z, as retail_ground_assets
WALK_AREA = 0.36                # square yards, a player's feet


PIECES = ("decor", "planter", "animated", "floating", "ivy", "hanging", "vine", "canopy", "treeleaves", "stump", "broken", "branch", "root", "barricade", "carved", "pile", "lumber", "trunk", "cluster", "cut", "fallen", "log", "dead", "burn", "chair", "_ph", "wmo", "lightbeam", "toy")


def read_book():
    """Rows: look, zone or * , old file's stem by regular expression, the pool's stems, the reason's words."""
    import re
    rows = []
    with open(os.path.join(MAPPING, "book.tsv"), encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) not in (5, 6):
                raise SystemExit("book.tsv line %d: %d columns" % (number, len(parts)))
            rows.append({"look": parts[0], "zone": parts[1], "old": re.compile(parts[2]), "pool": re.compile(parts[3]), "why": parts[4], "colour": float(parts[5]) if len(parts) > 5 else COLOUR_LIMIT})
    return rows


def stem(path):
    return path.replace("\\", "/").rsplit("/", 1)[1].rsplit(".", 1)[0]


def fit(old, new):
    """(scale, lift) of a drawn file in an old file's place, or (None, why): height over the origin by a computed scale, its base no higher than the old base."""
    old_box, new_box = old["box"], new["box"]
    if new_box[5] <= 0.05 or old_box[5] <= 0.0:
        return None, "no height"
    k = old_box[5] / new_box[5]
    if not SCALE_LIMITS[0] <= k <= SCALE_LIMITS[1]:
        return None, "scale %.2f" % k
    old_w = max(old_box[3] - old_box[0], old_box[4] - old_box[1])
    new_w = max(new_box[3] - new_box[0], new_box[4] - new_box[1]) * k
    if old_w > 0 and not WIDTH_LIMITS[0] <= new_w / old_w <= WIDTH_LIMITS[1]:
        return None, "width %.2f" % (new_w / old_w)
    # the same kind of shape: a column stays a column, a ball a ball
    if old_w > 0 and new_w > 0:
        aspect = (new_box[5] * k / new_w) / (old_box[5] / old_w)
        if not ASPECT_LIMITS[0] <= aspect <= ASPECT_LIMITS[1]:
            return None, "shape %.2f" % aspect
    # the base at the old base; the reach
    base_gap = ((new["base_xy"][0] * k - old["base_xy"][0]) ** 2 + (new["base_xy"][1] * k - old["base_xy"][1]) ** 2) ** 0.5
    if base_gap > BASE_LIMIT:
        return None, "base %.2f yd off" % base_gap
    if new["reach"] * k > old["reach"] + max(REACH_GAIN[0], REACH_GAIN[1] * old["reach"]):
        return None, "reach %.1f against %.1f" % (new["reach"] * k, old["reach"])
    # floating parts: a model whose lowest vertex stands well above its origin does not reach the ground
    if new_box[2] > 0.08 * new_box[5]:
        return None, "its base floats"
    lift = 0.0
    if new_box[2] * k > old_box[2]:
        lift = old_box[2] - new_box[2] * k
    if abs(lift) > 0.2 * old_box[5] + 0.5:
        return None, "lift %.2f" % lift
    return (k, lift), None


QUARTER = {0: (1.0, 0.0), 90: (0.0, 1.0), 180: (-1.0, 0.0), 270: (0.0, -1.0)}   # M2Art.cpp's m_yawCos, m_yawSin: exact


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def drawn_collision(data):
    """A drawn file's own collision, as retail reads it for a world doodad: the placed file's own header, +216 indices, +224 positions, +232 face normals (0x1010B7860, from 0x1013D9430's
    load of the doodad's own FileDataID, chunk MD21), counts of 16 bits. A doodad collides at all only if models.blob (FileDataID 764428) holds its file (0x1013D7A40, 0x1011E7B70), and the blob
    holds exactly the files with collision triangles: so a file with none, or whose counts don't hold, is None here, and its row keeps stock's. (positions n x 3, indices bytes, normals m x 3).
    One departure from retail, by the owner's "never break anything": where stock's file has no collision, the row keeps none (stock_collides). 3.3.5's maps were laid with those walkable,
    and the realm's paths and line of sight stand so: on the 8,008 table that is 769 rows, among them a bush's 46 yd and a rock's 36 yd that would rise where nothing stood."""
    import numpy as np
    m = world.Model(data)
    nt, ot = m.arr(216)
    nv, ov = m.arr(224)
    nn, on = m.arr(232)
    if nt < 3 or not nv or nt % 3 or nn != nt // 3 or max(nt, nv, nn) > 0xFFFF:
        return None
    if ot + nt * 2 > len(m.d) or ov + nv * 12 > len(m.d) or on + nn * 12 > len(m.d):
        return None
    idx = np.frombuffer(m.d, dtype="<u2", count=nt, offset=ot)
    if int(idx.max()) >= nv:
        return None
    pos = np.frombuffer(m.d, dtype="<f4", count=nv * 3, offset=ov).reshape(nv, 3).astype(np.float64)
    nor = np.frombuffer(m.d, dtype="<f4", count=nn * 3, offset=on).reshape(nn, 3).astype(np.float64)
    if not np.isfinite(pos).all() or not np.isfinite(nor).all():
        return None
    return pos, idx.tobytes(), nor


def stock_collides(model):
    """Whether stock's file stops a player at all: collision triangles. A row may take its drawn file's collision only then (drawn_collision)."""
    return model.arr(216)[0] >= 3


def moved_collision(coll, row):
    """The drawn file's collision in the old file's space, by the row's own M2ArtRow::ToOld: old = turn(new) x scale + (offset x, offset y, lift), in the table's floats. The face normals
    are the file's own turned, as retail turns them by the placement's matrix (0x1013D8CA0: each normal by the matrix's rows made unit); a scale never turns one. The bounds are the moved
    positions' box, the radius the farthest of them from its middle: the sphere the hit tests ask (M2Scene.cpp's artBounds). (positions bytes, indices bytes, normals bytes, box, radius)."""
    import numpy as np
    pos, idx, nor = coll
    c, s = QUARTER[int(round(row["yaw"])) % 360]
    k, lift, ox, oy = f32(row["scale"]), f32(row["lift"]), f32(row["ox"]), f32(row["oy"])
    moved = np.stack([(pos[:, 0] * c - pos[:, 1] * s) * k + ox, (pos[:, 0] * s + pos[:, 1] * c) * k + oy, pos[:, 2] * k + lift], axis=1).astype("<f4")
    turned_n = np.stack([nor[:, 0] * c - nor[:, 1] * s, nor[:, 0] * s + nor[:, 1] * c, nor[:, 2]], axis=1).astype("<f4")
    lo, hi = moved.min(0).astype(np.float64), moved.max(0).astype(np.float64)
    middle = (lo + hi) / 2
    radius = f32(float(np.sqrt(((moved.astype(np.float64) - middle) ** 2).sum(1)).max()) * (1 + 1e-6) + 1e-4)
    return moved.tobytes(), idx, turned_n.tobytes(), tuple(float(x) for x in lo) + tuple(float(x) for x in hi), radius


def walkable_points(model, limit=400):
    """What a player meets in an old file's collision: (points on the surfaces he can stand on, with a normal within 50 degrees of up, by area, or None; points on its walls in the band where he walks against them, or None)."""
    idx, verts = model.collision()
    return walkable_points_of(idx, verts, limit)


def walkable_points_of(idx, verts, limit=400):
    """walkable_points of a collision given by its indices and positions: stock's, or a drawn file's moved into the old file's space."""
    import numpy as np
    if not len(idx):
        return None, None
    v = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
    t = np.asarray(idx, dtype=np.int64).reshape(-1, 3)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    n = np.cross(b - a, c - a)
    length = np.linalg.norm(n, axis=1)
    area = length / 2
    up = np.where(length > 1e-9, n[:, 2] / np.maximum(length, 1e-9), 0)
    rng = np.random.default_rng(7)

    def sample(keep):
        if area[keep].sum() < WALK_AREA:
            return None
        chosen = rng.choice(np.nonzero(keep)[0], size=limit, p=area[keep] / area[keep].sum())
        r1, r2 = rng.random(limit)[:, None], rng.random(limit)[:, None]
        q = np.sqrt(r1)
        return (1 - q) * a[chosen] + q * (1 - r2) * b[chosen] + q * r2 * c[chosen]

    low = np.minimum(np.minimum(a[:, 2], b[:, 2]), c[:, 2])
    high = np.maximum(np.maximum(a[:, 2], b[:, 2]), c[:, 2])
    walls = sample((np.abs(up) < WALKABLE) & (area > 0) & (low < TRUNK_BAND[1]) & (high > TRUNK_BAND[0]))
    if walls is not None:
        walls = walls[(walls[:, 2] > TRUNK_BAND[0]) & (walls[:, 2] < TRUNK_BAND[1])]
        if not len(walls):
            walls = None
    return sample((np.abs(up) >= WALKABLE) & (area > 0)), walls


def drawn_cloud(drawn, k, lift):
    """Points on what is drawn, solid or keyed, in the old file's space: read for the gaps below."""
    import numpy as np
    samples = []
    rng = np.random.default_rng(11)
    rng = np.random.default_rng(11)
    p = drawn.v[:, :3] * k + np.array([0, 0, lift])
    for tris, t, blend in drawn.batches:
        if blend > 1 or not len(tris):
            continue
        a, b, c = p[tris[:, 0]], p[tris[:, 1]], p[tris[:, 2]]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
        n = min(6000, int(area.sum() * 12) + len(tris))
        if area.sum() <= 0:
            continue
        chosen = rng.choice(len(tris), size=n, p=area / area.sum())
        r1, r2 = rng.random(n)[:, None], rng.random(n)[:, None]
        s = np.sqrt(r1)
        samples.append((1 - s) * a[chosen] + s * (1 - r2) * b[chosen] + s * r2 * c[chosen])
    return np.concatenate(samples) if samples else None


def surface_gap(points, cloud, scale, keep=None):
    """How far the worst of some surface's points (all but 5%) lies from what is drawn, in yards, at a placement's scale. Sampled from the drawn triangles, so it reads high, never low."""
    import numpy as np
    if keep is not None:
        points = points[keep]
    if not len(points):
        return 0.0
    if cloud is None:
        return 1e9
    best = np.array([np.min(np.sum((cloud - q) ** 2, axis=1)) for q in points])
    return float(np.percentile(np.sqrt(best), 95)) * scale


def what_a_player_meets(cloud, walkable, walls, scale, own):
    """None where what is drawn stands where the old file's collision stands, else why not. `own` is the old file's own drawn surface: a limit is no tighter than what stands today, as a stock tree's collision stands off its own trunk too."""
    import numpy as np
    if walkable is not None:
        low = walkable[:, 2] * scale < GAP_REACH
        gap = surface_gap(walkable, cloud, scale, low)
        if gap > max(GAP_LIMIT, surface_gap(walkable, own, scale, low) + 0.5):
            return "a walkable surface %.2f yd from what is drawn" % gap, gap
        gap2 = surface_gap(walkable, cloud, scale, ~low)
        if gap2 > max(GAP_HIGH, surface_gap(walkable, own, scale, ~low) + 1.0):
            return "a surface high up %.2f yd from what is drawn" % gap2, gap2
    else:
        gap = None
    if walls is not None:
        gap3 = surface_gap(walls, cloud, scale)
        if gap3 > max(TRUNK_GAP, surface_gap(walls, own, scale) + 1.0):
            return "an old wall %.2f yd from what is drawn" % gap3, gap3
        radius = float(np.percentile(np.hypot(walls[:, 0], walls[:, 1]), 95))
        if cloud is not None:
            band = cloud[(cloud[:, 2] > TRUNK_BAND[0]) & (cloud[:, 2] < TRUNK_BAND[1])]
            if len(band):
                over = (float(np.percentile(np.hypot(band[:, 0], band[:, 1]), 50)) - radius) * scale
                if over > TRUNK_OVER:
                    return "what is drawn %.2f yd past the old wall" % over, over
    return None, gap


def colour_distance(a, b):
    if not a or not b:
        return 60.0
    # luminance counts less than hue: a modern texture is lit by its shader
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2) ** 0.5


def placement_table():
    """{model: {"placed", "zones": Counter, "scale": the largest}} over every tile and map object."""
    import array as ar
    from collections import Counter
    p = load("placements.pkl")
    name = ar.array("I"); name.frombytes(p["columns"]["name"])
    zone = ar.array("H"); zone.frombytes(p["columns"]["zone"])
    scale = ar.array("H"); scale.frombytes(p["columns"]["scale"])
    table = {}
    for n, z, s in zip(name, zone, scale):
        row = table.setdefault(p["names"][n], {"placed": 0, "zones": Counter(), "scale": 0.0, "scales": Counter()})
        row["placed"] += 1
        row["zones"][p["zones"][z]] += 1
        row["scale"] = max(row["scale"], s / 1024.0)
        row["scales"][s // 32] += 1
    for root, rows in p["wmo_doodads"].items():
        places = sum(p["wmo_places"][root].values())
        where = Counter()
        for (m, z), c in p["wmo_places"][root].items():
            where[z] += c
        for n, r in rows.items():
            row = table.setdefault(n, {"placed": 0, "zones": Counter(), "scale": 0.0, "scales": Counter()})
            row["placed"] += r["count"] * places
            for z, c in where.items():
                row["zones"][z] += c * r["count"]
            if r["scales"]:
                row["scale"] = max(row["scale"], max(r["scales"]))
                row["scales"][int(max(r["scales"]) * 32)] += r["count"] * places
    for row in table.values():
        # the scale most placements stand at: their median, what a player meets; the largest is reported beside it
        total, seen = sum(row["scales"].values()), 0
        row["typical"] = 1.0
        for bin_, count in sorted(row["scales"].items()):
            seen += count
            if seen * 2 >= total:
                row["typical"] = max(bin_ / 32.0, 0.25)
                break
    return table


def draw_level(row):
    """(level, triangles) a modern file draws at: its first skin within the budget, else its first level that is: Blizzard's own lighter mesh of the same tree, its shape kept."""
    lods = row.get("lods") or []
    for level, lod in enumerate(lods):
        if lod and lod["tris"] <= DRAW_BUDGET:
            return level, lod["tris"]
    good = [lod["tris"] for lod in lods if lod]
    return len(lods) - 1, min(good) if good else 0


def cmd_choose():
    """Every old file a row of the book names, each its best fit in the row's pool: shape, colour, cost, none used twice in a look while another fits. Written as pipeline/retail/world_art/mapping.tsv."""
    t0 = time.time()
    book = read_book()
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    old_colours = load("colours_old.pkl")
    new_colours = load("colours_new.pkl")
    placed = placement_table()
    files = world._worker_files()
    pools = {}
    used = {}
    rows, refused, kept = [], [], {}
    new_rows = sorted((stem(n), n, r) for n, r in cat.items() if "error" not in r and n in new_colours)
    drawn_cache = {}
    for name in sorted(placed, key=lambda n: -placed[n]["placed"]):
        o = old.get(name)
        if not o or "error" in o:
            continue
        leaf = stem(name)
        # a zone's own row first, then the model's general row: a file used in many zones may look otherwise in each
        scopes = []
        for row in book:
            if row["old"].search(leaf):
                scopes.append(row)
        if not scopes:
            continue
        if o.get("particles") or o.get("lights") or o.get("ribbons"):
            kept[name] = "it has a light, an emitter or a ribbon no drawn file would bring"
            continue
        stock = files.read_stock(name)
        if not stock:
            kept[name] = "no stock file: the realm's world has no such model to keep"
            continue
        walkable, walls = walkable_points(world.Model(stock))
        own_cloud = None
        seen_any = False
        for row in scopes:
            if row["zone"] != "*" and placed[name]["zones"].get(row["zone"], 0) == 0:
                continue
            seen_any = True
            key = id(row)
            if key not in pools:
                pools[key] = [(s, n, r) for s, n, r in new_rows if row["pool"].search(s)]
            # a piece is not a whole: a vine, a crown with no trunk, a stump or a broken branch stands only for its own kind
            words = [w for w in PIECES if w not in leaf]
            why_not = {}
            options = []
            for s, n, r in pools[key]:
                if any(w in s for w in words):
                    why_not[n] = "a piece"
                    continue
                lods = r.get("lods") or [None]
                tris = lods[0]["tris"] if lods[0] else 0
                if not tris:
                    why_not[n] = "no skin"
                    continue
                if draw_level(r)[1] > DRAW_BUDGET:
                    why_not[n] = "%d triangles at its lightest" % draw_level(r)[1]
                    continue
                if r.get("particles", 0) > MAX_EMITTERS or r.get("ribbons"):
                    why_not[n] = "brings %d emitters" % r.get("particles", 0)
                    continue
                if any(t[0] for t in r.get("textures", ())):
                    why_not[n] = "a texture slot a placed doodad never fills"
                    continue
                if new_colours[n].get("largest", 0) > MAX_TEXTURE_SIDE:
                    why_not[n] = "texture of %d" % new_colours[n]["largest"]
                    continue
                f, why = fit(o, r)
                if not f:
                    why_not[n] = why
                    continue
                if f[0] * placed[name]["scale"] > DRAW_LIMIT:
                    why_not[n] = "over %d times its file where it is placed largest" % DRAW_LIMIT
                    continue
                if o.get("moving_bones", 0) and not (r["flags"] & 0x40000) and not r.get("moving_bones", 0):
                    why_not[n] = "the old file sways, this one stands still"
                    continue
                old_w = max(o["box"][3] - o["box"][0], o["box"][4] - o["box"][1]) or 1.0
                new_w = max(r["box"][3] - r["box"][0], r["box"][4] - r["box"][1]) * f[0]
                import math
                if colour_distance(old_colours.get(name, {}).get("colour"), new_colours[n]["colour"]) > row["colour"]:
                    why_not[n] = "another colour"
                    continue
                score = abs(math.log(max(new_w / old_w, 0.01))) * 1.2
                score += colour_distance(old_colours.get(name, {}).get("colour"), new_colours[n]["colour"]) / 40.0
                score += abs(math.log(f[0])) * 0.35
                score += 0.12 * max(0.0, math.log(max(tris, 1) / 1500.0))
                score += 0.45 * used.get((row["look"], n), 0)
                options.append((score, n, r, f))
            options.sort(key=lambda x: x[0])
            chosen = None
            for score, n, r, f in options[:12]:
                gap = None
                if walkable is not None or walls is not None:
                    if n not in drawn_cache:
                        if len(drawn_cache) > 300:
                            drawn_cache.clear()
                        drawn_cache[n] = Drawn(n, r)
                    if own_cloud is None:
                        own_cloud = drawn_cloud(Drawn(name), 1.0, 0.0)
                    why, gap = what_a_player_meets(drawn_cloud(drawn_cache[n], f[0], f[1]), walkable, walls, placed[name]["typical"], own_cloud)
                    if why:
                        why_not[n] = why
                        continue
                chosen = (score, n, r, f, gap)
                break
            if not chosen:
                refused.append((name, row["look"], row["zone"], len(pools[key]), sorted(set(w.split(' ')[0] + ' ' + (w.split(' ')[1] if len(w.split(' ')) > 1 else '') for w in why_not.values()))[:5] + [min(why_not.values(), key=lambda w: float(''.join(c for c in w.split(' yd')[0].rsplit(' ', 1)[-1] if c.isdigit() or c == '.') or 999)) if why_not else '']))
                if row["zone"] == "*":
                    kept[name] = "no file of the pool fits: %s" % (sorted(why_not.values())[:1] or "an empty pool")
                continue
            score, n, r, f, gap = chosen
            used[(row["look"], n)] = used.get((row["look"], n), 0) + 1
            zones = placed[name]["zones"].most_common(3)
            rows.append({"old": name, "zone": row["zone"], "new": n, "fid": r["fid"], "scale": round(f[0], 4), "lift": round(f[1], 4), "look": row["look"], "why": row["why"],
                         "old_tris": (o["lods"][0] or {}).get("tris", 0) if o["lods"] else 0, "new_tris": draw_level(r)[1], "level": draw_level(r)[0], "first_tris": r["lods"][0]["tris"], "last_tris": ([x for x in r["lods"] if x] or [{"tris": 0}])[-1]["tris"],
                         "memory": new_colours[n]["memory"], "placed": placed[name]["placed"], "where": ", ".join("%s %d" % z for z in zones), "gap": gap,
                         "wind": bool(r["flags"] & 0x40000), "old_moving": o.get("moving_bones", 0)})
            if row["zone"] == "*":
                break       # the first general row of the book that fits a file is its look
        if not seen_any:
            kept.setdefault(name, "no row for the zones it stands in")
    # the neighbours: a kind whose drawn reach goes into a building's box the old file stood clear of, at too many of its placements, stands as it was
    reaches = {r["old"]: (cat[r["new"]]["reach"] * r["scale"], old[r["old"]]["reach"], old[r["old"]]["box"][5]) for r in rows}
    entered = neighbours(reaches)
    beside = {k for k, (c, t) in entered.items() if c > BUILDING_SHARE * t and c > 3}
    for k in beside:
        kept[k] = "%d of %d placements would reach a building's box" % entered[k]
    rows = [r for r in rows if r["old"] not in beside]
    print("%d kept for their neighbours: %s" % (len(beside), sorted(stem(k) for k in beside)[:12]))
    os.makedirs(MAPPING, exist_ok=True)
    with open(os.path.join(MAPPING, "mapping.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by world_art.py choose from book.tsv: old file, zone or *, what draws, its FileDataID, scale, lift, look, triangles old and new and at its last LOD, texture MB, wind, placed, where, the walkable gap, why\n")
        for r in sorted(rows, key=lambda x: (x["look"], -x["placed"])):
            f.write("\t".join(str(x) for x in (r["old"], r["zone"], r["new"], r["fid"], r["scale"], r["lift"], r["look"], r["old_tris"], r["new_tris"], r["last_tris"], "%.1f" % (r["memory"] / 1048576.0), int(r["wind"]), r["placed"], r["where"], "" if r["gap"] is None else "%.2f" % r["gap"], r["why"])) + "\n")
    save("rows.pkl", rows)
    save("kept.pkl", kept)
    looks = {}
    for r in rows:
        looks.setdefault(r["look"], []).append(r)
    print("%d rows of %d old files, %d placements; %d refused, %d kept, %.0f s" % (len(rows), len({r["old"] for r in rows}), sum(r["placed"] for r in rows if r["zone"] == "*"), len(refused), len(kept), time.time() - t0))
    for look, rr in sorted(looks.items()):
        print(" %-18s %4d rows, %6d placed" % (look, len(rr), sum(x["placed"] for x in rr)))
    for r in refused[:150]:
        print(" refused", stem(r[0]), r[1], "pool", r[3], r[4])


# ---- the table, the archives, the walk ------------------------------------------------------------------------------

TABLE = "Atherion\\WorldArt.bin"
TERRAIN_TABLE = "Atherion\\WorldArtTerrain.bin"
ZONES_TABLE = "Atherion\\WorldArtZones.bin"
PACKS = os.environ.get("ATHERION_WORLD_ART_PACKS") or os.path.join(WORK, "packs")      # the packs a check reads: ATHERION_WORLD_ART_PACKS names another folder, as level_skins.py and world_mix.py take it
PACK_PART = 700 << 20   # bytes of files an archive: the writer holds a part whole, a job stays under 1 GB


def retail_cdn_fetch(fids):
    import retail_cdn
    return retail_cdn.fetch(fids) if fids else {}


def drawn_name(fid, level=0):
    return "FileData\\%d_lod%d.m2" % (fid, level) if level else "FileData\\%d.m2" % fid


def root_name(name):
    """A level's name is its root's file: CM2Cache::CreateShared."""
    low = name.lower()
    if low.endswith(".m2") and low[-8:-4] == "_lod":
        return name[:-8] + ".m2"
    return name


def scale_evidence():
    """{FileDataID: the largest scale Blizzard's own tiles place the file at} of the files the rows draw: world_palette.py writes them from the later maps' placements. Past the general limit a row stands no larger than Blizzard itself stood it."""
    out = {}
    q = os.path.join(MAPPING, "scale_evidence.tsv")
    if os.path.exists(q):
        with open(q, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    a = line.split("\t")
                    out[int(a[0])] = float(a[1])
    return out


def palette_numbers():
    """{palette: its number in the table and the zones' file}, 1 up, in zones.tsv's order: 0 is none."""
    out = {}
    with open(os.path.join(MAPPING, "zones.tsv"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line and not line.startswith("#"):
                out.setdefault(line.split("\t")[1], len(out) + 1)
    return out


def row_key(r, numbers):
    """A row's name in the table: M2Art::Find's."""
    if r["zone"] == "*":
        return r["old"]
    return "%s|%d%s" % (r["old"], numbers[r["zone"]], "|s" if r.get("inset") else "")


def zones_blob():
    """Atherion\\WorldArtZones.bin: each tile's 256 chunks' palettes by the area stock's tile gives them, and a map with no tile's. What the walk reads placements by, and M2Art::PaletteAt."""
    import world_mix
    numbers = palette_numbers()
    with open(os.path.join(MAPPING, "zones.tsv"), encoding="utf-8") as f:
        zone = {a[0]: numbers[a[1]] for a in (line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#"))}
    walk = load("s42/walk.pkl")
    names = world_mix.zone_names(walk)
    grid = load("s42/grid.pkl")
    body = bytearray()
    for (mid, x, y), raw in sorted(grid.items()):
        cells = array.array("H")
        cells.frombytes(raw)
        body += struct.pack("<HBB", mid, x, y)
        fallback = zone.get(walk["maps"].get(mid), 0)
        body += bytes(zone.get(names.get(a) if a else None, fallback) if a else fallback for a in cells)
    whole = bytearray()
    count = 0
    tiled = {k[0] for k in grid}
    for mid, directory in sorted(walk["maps"].items()):
        if mid not in tiled and directory in zone:
            whole += struct.pack("<HH", mid, zone[directory])
            count += 1
    return struct.pack("<4sII", b"AWZ1", len(grid), count) + bytes(body) + bytes(whole)


def row_floats(r):
    """A row's scale, lift, offset and turn as the table holds them: what the client and the check both read."""
    return {"scale": f32(r["scale"]), "lift": f32(r["lift"]), "ox": f32(r.get("ox", 0.0)), "oy": f32(r.get("oy", 0.0)), "yaw": f32(r.get("yaw", 0))}


def drawn_bytes(fid):
    import retail_cdn
    with open(retail_cdn.path(fid), "rb") as f:
        return f.read()


def table_blob(rows, files, read_root=None, stock_only=()):
    """What M2Art.cpp reads. A row's collision is what retail collides a doodad with: its drawn file's own (drawn_collision), moved into the old file's space by the row (moved_collision),
    its bounds the moved box; a crown's row its trunk's, the file it draws at its root (a crown stands in the air). A drawn file with no collision keeps stock's, positions, triangles,
    normals and bounds, its very numbers. read_root(fid) gives a drawn file's bytes (the CDN's, the ones the pack holds); stock_only: row keys held to stock's, for the check's mutations."""
    numbers = palette_numbers()
    read_root = read_root or drawn_bytes
    strings = bytearray(b"\0")
    at = {}

    def text(value):
        if value not in at:
            at[value] = len(strings)
            strings.extend(value.encode("latin-1") + b"\0")
        return at[value]

    body, positions, normals, indices = bytearray(), bytearray(), bytearray(), bytearray()
    n_pos = n_idx = n_norm = 0
    collision = {}
    own = {}
    stock_has = {}
    for r in rows:
        if r["fid"] not in own:
            own[r["fid"]] = drawn_collision(read_root(r["fid"]))
        coll = own[r["fid"]] if row_key(r, numbers) not in stock_only else None
        if coll is not None:
            if r["old"] not in stock_has:
                stock_has[r["old"]] = stock_collides(world.Model(files.read_stock(r["old"])))
            if not stock_has[r["old"]]:
                coll = None
        if coll is not None:
            f = row_floats(r)
            key = ("drawn", r["fid"], f["scale"], f["lift"], f["ox"], f["oy"], f["yaw"])
        else:
            key = ("stock", r["old"])
        if key not in collision:
            if coll is not None:
                pos_b, idx_b, nor_b, bounds, radius = moved_collision(coll, f)
                nv, nt, nn = len(pos_b) // 12, len(idx_b) // 2, len(nor_b) // 12
            else:
                m = world.Model(files.read_stock(r["old"]))
                nt, ot = m.arr(216)
                nv, ov = m.arr(224)
                nn, on = m.arr(232)
                if nt % 3 or (nt and nn != nt // 3):
                    raise SystemExit("%s: %d indices, %d normals" % (r["old"], nt, nn))
                bounds, radius = m.coll_bounds()
                pos_b, nor_b, idx_b = m.d[ov:ov + nv * 12], m.d[on:on + nn * 12], m.d[ot:ot + nt * 2]
            collision[key] = (n_pos, nv, n_idx, nt // 3, n_norm, bounds, radius)
            positions += pos_b
            normals += nor_b
            indices += idx_b
            n_pos += nv
            n_idx += nt
            n_norm += nn
        first_p, count_p, first_i, tris, first_n, bounds, radius = collision[key]
        crown = (text(drawn_name(r["crown_fid"], r.get("crown_level", 0))), r["crown_scale"], r["crown_lift"], r["crown_x"], r["crown_y"]) + tuple(r["crown_box"]) if r.get("crown_fid") else (0,) + (0.0,) * 10
        body += struct.pack("<II5f5I6ffI10f", text(row_key(r, numbers)), text(drawn_name(r["fid"], r.get("level", 0))), r["scale"], r["lift"], r.get("ox", 0.0), r.get("oy", 0.0), r.get("yaw", 0), first_p, count_p, first_i, tris, first_n, *bounds, radius, *crown)
    while len(indices) % 4:
        indices += b"\0"
    return struct.pack("<4s5I", b"AWA2", len(rows), n_pos, n_idx, n_norm, len(strings)) + bytes(body) + bytes(positions) + bytes(normals) + bytes(indices) + bytes(strings)


def read_table(blob):
    """The table as a client reads it: every count bounded, else ValueError."""
    if blob[:4] not in (b"AWA1", b"AWA2") or len(blob) < 24:
        raise ValueError("not a table")
    second = blob[:4] == b"AWA2"
    stride = 120 if second else 64
    n_rows, n_pos, n_idx, n_norm, n_str = struct.unpack_from("<5I", blob, 4)
    rows_end = 24 + n_rows * stride
    pos_end = rows_end + n_pos * 12
    norm_end = pos_end + n_norm * 12
    idx_end = norm_end + ((n_idx * 2 + 3) & ~3)
    if idx_end + n_str != len(blob):
        raise ValueError("its counts do not fit")
    out = []

    def text(o):
        if o >= n_str:
            raise ValueError("a name past the strings")
        e = blob.index(b"\0", idx_end + o)
        return blob[idx_end + o:e].decode("latin-1")

    for i in range(n_rows):
        if second:
            f = struct.unpack_from("<II5f5I6ffI10f", blob, 24 + i * stride)
            ox, oy, yaw = f[4:7]
            crown = f[19:]
            f = f[:4] + f[7:19]
        else:
            f = struct.unpack_from("<II2f5I6ff", blob, 24 + i * stride)
            ox, oy, yaw = 0.0, 0.0, 0.0
            crown = (0,) + (0.0,) * 10
        out.append({"key": text(f[0]), "drawn": text(f[1]), "scale": f[2], "lift": f[3], "ox": ox, "oy": oy, "yaw": yaw, "crown": text(crown[0]) if crown[0] else "", "crown_scale": crown[1], "crown_lift": crown[2], "crown_x": crown[3], "crown_y": crown[4], "crown_box": crown[5:], "positions": blob[rows_end + f[4] * 12:rows_end + (f[4] + f[5]) * 12],
                    "indices": blob[norm_end + f[6] * 2:norm_end + (f[6] + f[7] * 3) * 2], "normals": blob[pos_end + f[8] * 12:pos_end + (f[8] + f[7]) * 12], "box": f[9:15], "radius": f[15]})
    return out


def closure_of(fids):
    import retail_files
    closure = retail_files.Closure()
    for fid in fids:
        closure.add(fid, "m2")
    failed = closure.fetch()
    return closure, failed


def cmd_pack(folder=None, *only):
    """Blizzard's bytes unchanged at FileData\\<id>.<ext>, and the table. Written beside the rest of the work on E, read back and compared. `folder` may name another place, `only` the looks."""
    import retail_files
    import storm
    folder = folder or PACKS
    os.makedirs(folder, exist_ok=True)
    rows = load("s42/rows.pkl") if os.path.exists(work("s42/rows.pkl")) else load("rows.pkl")
    if only:
        rows = [r for r in rows if r["look"] in only]
    files = world._worker_files()
    closure, failed = closure_of(sorted({r["fid"] for r in rows} | {r["crown_fid"] for r in rows if r.get("crown_fid")}))
    if failed:
        raise SystemExit("refused by the CDN: %s" % sorted(failed)[:20])
    terrain = load("terrain_rows.pkl") if os.path.exists(work("terrain_rows.pkl")) else []
    if only:
        terrain = [r for r in terrain if r["look"] in only]
    layers = sorted({r["fid"] for r in terrain} | {r["height"] for r in terrain if r["height"]})
    failed = retail_cdn_fetch(layers)
    if failed:
        raise SystemExit("refused by the CDN: %s" % sorted(failed)[:20])
    for fid in layers:
        closure.files.setdefault(fid, "blp")
    parts, part, size = [], [], 0
    for fdid, ext in sorted(closure.files.items()):
        path = retail_files.source(fdid, ext)
        if not path:
            raise SystemExit("no file for %d.%s" % (fdid, ext))
        length = os.path.getsize(path)
        if size + length > PACK_PART and part:
            parts.append(part)
            part, size = [], 0
        part.append((retail_files.name(fdid, ext), path))
        size += length
    if part:
        parts.append(part)
    written, wrong = 0, 0
    blob = table_blob(rows, files)
    names = [("world-art-tables.MPQ", [(TABLE, blob), (TERRAIN_TABLE, terrain_blob(terrain)), (ZONES_TABLE, zones_blob())])]
    for i, part in enumerate(parts):
        names.append(("world-art-models%s.MPQ" % ("" if i == 0 else "-%d" % (i + 1)), part))
    for stem_name, part in names:
        items = []
        for name, source in part:
            if isinstance(source, bytes):
                items.append((name, source))
            else:
                with open(source, "rb") as f:
                    items.append((name, f.read()))
        target = os.path.join(folder, stem_name)
        storm.write_archive(target + ".new", sorted(items))
        os.replace(target + ".new", target)
        with storm.Archive(target) as a:
            for name, data in items:
                if a.read(name) != data:
                    wrong += 1
                    print("WRONG", target, name)
        written += len(items)
        print("%s: %d files, %.1f MiB, %.1f MiB on disk" % (stem_name, len(items), sum(len(d) for _, d in items) / 1048576.0, os.path.getsize(target) / 1048576.0), flush=True)
        del items
    print("read back %d files, %d wrong; table %d rows, %d bytes" % (written, wrong, len(rows), len(blob)))
    return 1 if wrong else 0


class Faults(list):
    def add(self, text):
        self.append(text)


def pack_index(folder):
    """{name in lower case: archive} of the packs in a folder, by each archive's listfile."""
    import glob
    import storm
    names = {}
    for path in sorted(glob.glob(os.path.join(folder, "world-art-*.MPQ"))):
        with storm.Archive(path) as a:
            for name in a.names():
                names[name.lower()] = path
    return names


def read_terrain_table(blob):
    if blob[:4] != b"AWT1" or len(blob) < 12:
        raise ValueError("not a terrain table")
    count, n_str = struct.unpack_from("<II", blob, 4)
    if 12 + count * 24 + n_str != len(blob):
        raise ValueError("its counts do not fit")
    base = 12 + count * 24

    def text(o):
        if o >= n_str:
            raise ValueError("a name past the strings")
        return blob[base + o:blob.index(b"\0", base + o)].decode("latin-1")

    rows = []
    for i in range(count):
        f = struct.unpack_from("<III3f", blob, 12 + i * 24)
        rows.append({"old": text(f[0]), "texture": text(f[1]), "height": text(f[2]) if f[2] else "", "repeat": f[3], "scale": f[4], "offset": f[5]})
    return rows


def terrain_check(blob, names, files):
    """Every layer row: an old layer that stands, its modern file and height in the packs, BLP2 the loader takes, a repeat that gives whole repeats a chunk so no chunk's edge shows a seam, and the same row for every chunk by construction: a row is a layer's name."""
    faults = Faults()
    rows = read_terrain_table(blob)
    seen = set()
    for r in rows:
        if r["old"] in seen:
            faults.add("terrain %s: two rows" % r["old"])
        seen.add(r["old"])
        if not files.read_stock(r["old"]) and not files.read_reforged(r["old"]):
            faults.add("terrain %s: no such layer" % r["old"])
        if r["texture"].lower() not in names:
            faults.add("terrain %s: draws %s, which no pack holds" % (r["old"], r["texture"]))
        if r["height"] and r["height"].lower() not in names:
            faults.add("terrain %s: its height %s, which no pack holds" % (r["old"], r["height"]))
        if r["repeat"] not in (1.0, 0.5, 0.25, 0.125):
            faults.add("terrain %s: a repeat of %g does not close on a chunk's edge" % (r["old"], r["repeat"]))
        if not 0.0 <= r["scale"] <= 64.0 or not 0.0 <= r["offset"] <= 64.0:
            faults.add("terrain %s: height scale %g, offset %g" % (r["old"], r["scale"], r["offset"]))
    return faults, len(rows)


BUILDING_SHARE = 0.02           # of a row's placements: a few trees beside a wall are a judgement, a kind that always stands beside walls is not
ORIGIN_ADT = 17066.6666667      # a tile's placement counts from here, the world's from the middle


def neighbours(reaches):
    """{row's key: (placements whose drawn reach enters a map object's box, in x, y and height, where the old file's did not; placements)}, every tile's placement under the row against the buildings of its map. A map object's own set stands inside its box: not asked. Doodads and roads are not walked: the page says so."""
    import numpy as np
    import world_mix
    p = load("placements.pkl")
    w = world_mix.load_walk()
    by_map = {}
    for row in p.get("buildings", ()):
        by_map.setdefault(p["maps"][row[0]], []).append(row[2:])
    boxes = {m: np.array(b, dtype=np.float32) for m, b in by_map.items()}
    numbers = palette_numbers()
    with open(os.path.join(MAPPING, "zones.tsv"), encoding="utf-8") as f:
        palette = {a[0]: numbers[a[1]] for a in (line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#"))}
    zone_number = np.array([palette.get(z, 0) for z in w["zones"]], dtype=np.int32)
    index = {n: i for i, n in enumerate(w["names"])}
    tile_only = np.nonzero(w["set"] == 0)[0]
    groups = {}
    order = tile_only[np.argsort(w["name"][tile_only], kind="stable")]
    names = w["name"][order]
    edges = np.nonzero(names[1:] != names[:-1])[0] + 1
    for a, b in zip(np.concatenate([[0], edges]), np.concatenate([edges, [len(order)]])):
        groups[int(names[a])] = order[a:b]
    x, z, y = (ORIGIN_ADT - w["pos"][:, 1]), (ORIGIN_ADT - w["pos"][:, 0]), w["pos"][:, 2]
    out = {}
    for key, (new_reach, old_reach, top) in reaches.items():
        parts = key.split("|")
        if len(parts) == 3:
            continue
        i = index.get(parts[0])
        if i is None or i not in groups:
            continue
        at = groups[i]
        if len(parts) == 2:
            at = at[zone_number[w["zone"][at]] == int(parts[1])]
        count = 0
        for mid in np.unique(w["map"][at]):
            b = boxes.get(w["maps"].get(int(mid)))
            if b is None:
                continue
            here = at[w["map"][at] == mid]
            for start in range(0, len(here), 2000):
                part = here[start:start + 2000]
                s_ = w["scale"][part]
                dx = np.maximum(np.maximum(b[None, :, 0] - x[part][:, None], x[part][:, None] - b[None, :, 3]), 0)
                dz = np.maximum(np.maximum(b[None, :, 2] - z[part][:, None], z[part][:, None] - b[None, :, 5]), 0)
                d = np.hypot(dx, dz)
                height = (y[part][:, None] < b[None, :, 4]) & (y[part][:, None] + (top * s_)[:, None] > b[None, :, 1])
                newly = (d < (new_reach * s_)[:, None]) & (d >= (old_reach * s_)[:, None]) & height
                count += int(newly.any(axis=1).sum())
        out[key] = (count, len(at))
    return out


def turned(pos, r):
    """A drawn file's points in the old file's space, as M2ArtRow::ToOld: its scale, its quarter turn, its offset and lift."""
    import math
    import numpy as np
    c, s_ = math.cos(math.radians(r["yaw"])), math.sin(math.radians(r["yaw"]))
    return np.stack([(pos[:, 0] * c - pos[:, 1] * s_) * r["scale"] + r["ox"], (pos[:, 0] * s_ + pos[:, 1] * c) * r["scale"] + r["oy"], pos[:, 2] * r["scale"] + r["lift"]], axis=1)


def walk_check(blob, names, read_drawn, files, placements, stock_cache, walk_neighbours=False, limit=0):
    """Every row and every placement against what stock's files and the packs hold; the faults. read_drawn(name) gives a pack's file's bytes or None. placements: {a row's key: (placements, the largest scale)}, by the walk of positions. limit: the first rows only, for the mutated copies."""
    import retail_files
    import numpy as np
    faults = Faults()
    rows = read_table(blob)
    if limit:
        rows = rows[:limit]
    reaches = {}
    drawn_seen = {}
    own_seen = {}
    old_seen = {}
    counts = {"drawn": 0, "stock": 0, "held": 0}
    evidence = scale_evidence()

    def fid_of(drawn):
        return int(os.path.basename(root_name(drawn).replace("\\", "/")).split(".")[0]) if drawn else 0

    for r in rows:
        old = r["key"].split("|")[0]
        where = stem(old) + (" in palette " + r["key"].split("|", 1)[1] if "|" in r["key"] else "")
        if not SCALE_LIMITS[0] <= r["scale"] <= max(SCALE_LIMITS[1], evidence.get(fid_of(r["drawn"]), 0.0)):
            faults.add("%s: scale %.3f past its limits" % (where, r["scale"]))
        if r["yaw"] not in (0.0, 90.0, 180.0, 270.0):
            faults.add("%s: a turn of %g, which no matrix of the engine takes" % (where, r["yaw"]))
        data = stock_cache.get(old)
        if data is None:
            data = stock_cache[old] = files.read_stock(old) or b""
        if not data:
            faults.add("%s: no stock file to keep the collision of" % where)
            continue
        if old not in old_seen:
            m = world.Model(data)
            nt, ot = m.arr(216)
            nv, ov = m.arr(224)
            nn, on = m.arr(232)
            onv, oov = m.arr(0x3C)
            opos = np.frombuffer(m.d, dtype="<f4", count=onv * 12, offset=oov).reshape(onv, 12)[:, :3]
            old_seen[old] = (m.d[ov:ov + nv * 12], m.d[ot:ot + nt * 2], m.d[on:on + nn * 12], m.coll_bounds(), opos, shape_of(opos))
        o_pos, o_ind, o_nor, o_bounds, opos, old_shape = old_seen[old]
        if (r["ox"] ** 2 + r["oy"] ** 2) ** 0.5 > max(OFFSET_LIMIT, OFFSET_SHARE * old_shape["reach"]):
            faults.add("%s: an offset of %.1f yd" % (where, (r["ox"] ** 2 + r["oy"] ** 2) ** 0.5))
        name = root_name(r["drawn"])
        if name not in own_seen:
            raw = read_drawn(name)
            try:
                own_seen[name] = drawn_collision(raw) if raw is not None else None
            except (ValueError, struct.error):
                own_seen[name] = None
        coll = own_seen[name] if len(o_ind) >= 6 else None
        # what stops a player: the drawn file's own collision moved by the row, retail's; stock's where the drawn file has none
        if coll is not None:
            want_pos, want_ind, want_nor, want_box, want_radius = moved_collision(coll, r)
            counts["drawn"] += 1
            if r["positions"] != want_pos or r["indices"] != want_ind or r["normals"] != want_nor:
                faults.add("%s: its collision is not its drawn file's, moved by the row" % where)
            if any(abs(a - b) > 1e-3 for a, b in zip(r["box"], want_box)) or abs(r["radius"] - want_radius) > 1e-3:
                faults.add("%s: its collision bounds are not its drawn file's moved collision's" % where)
        else:
            counts["stock"] += 1
            if own_seen[name] is not None:
                counts["held"] += 1
            if r["positions"] != o_pos or r["indices"] != o_ind or r["normals"] != o_nor:
                faults.add("%s: its drawn file has no collision, and its collision is not the stock file's" % where)
            if any(abs(a - b) > 1e-3 for a, b in zip(r["box"], o_bounds[0])) or abs(r["radius"] - o_bounds[1]) > 1e-3:
                faults.add("%s: its collision bounds are not the stock file's" % where)
        if name not in drawn_seen:
            drawn = read_drawn(name)
            if drawn is None:
                drawn_seen[name] = "draws %s, which no pack holds" % r["drawn"]
            else:
                try:
                    d = world.Model(drawn)
                    problems = []
                    # everything the file names resolves
                    wanted = []
                    for tag, payload in retail_files.chunks(drawn):
                        if tag == "SFID":
                            wanted += [("skin", f) for f in retail_files.ids(payload)]
                        elif tag == "TXID":
                            wanted += [("blp", f) for f in retail_files.ids(payload)]
                        elif tag == "AFID":
                            wanted += [("anim", f) for f in retail_files.ids(payload, 8, 4)]
                        elif tag == "SKID":
                            wanted += [("skel", f) for f in retail_files.ids(payload)]
                        elif tag == "BFID":
                            wanted += [("bone", f) for f in retail_files.ids(payload)]
                    for ext, fid in wanted:
                        if fid and retail_files.name(fid, ext).lower() not in names:
                            problems.append("%s names %s.%s, which no pack holds" % (r["drawn"], fid, ext))
                        elif fid and ext == "blp" and not world.blp_info(read_drawn(retail_files.name(fid, ext)) or b""):
                            problems.append("%s names %s.blp, which the loader refuses: not BLP2" % (r["drawn"], fid))
                    nv2, ov2 = d.arr(0x3C)
                    drawn_seen[name] = (np.frombuffer(d.d, dtype="<f4", count=nv2 * 12, offset=ov2).reshape(nv2, 12)[:, :3].copy(), problems)
                except ValueError as e:
                    drawn_seen[name] = "%s unreadable: %s" % (r["drawn"], e)
        info = drawn_seen[name]
        if isinstance(info, str):
            faults.add("%s: %s" % (where, info))
            continue
        pos, problems = info
        for problem in problems:
            faults.add("%s: %s" % (where, problem))
        # what draws, in the old file's space; a crown is part of it
        placed = turned(pos, r)
        if r["crown"]:
            crown_name = root_name(r["crown"])
            if crown_name not in drawn_seen:
                raw = read_drawn(crown_name)
                if raw is None:
                    drawn_seen[crown_name] = "draws %s, which no pack holds" % r["crown"]
                else:
                    cm = world.Model(raw)
                    cn, co = cm.arr(0x3C)
                    problems2 = []
                    for tag, payload in retail_files.chunks(raw):
                        for ext, chunk_tag in (("skin", "SFID"), ("blp", "TXID")):
                            if tag == chunk_tag:
                                for fid in retail_files.ids(payload):
                                    if fid and retail_files.name(fid, ext).lower() not in names:
                                        problems2.append("%s names %s.%s, which no pack holds" % (r["crown"], fid, ext))
                    drawn_seen[crown_name] = (np.frombuffer(cm.d, dtype="<f4", count=cn * 12, offset=co).reshape(cn, 12)[:, :3].copy(), problems2)
            info2 = drawn_seen[crown_name]
            if isinstance(info2, str):
                faults.add("%s: %s" % (where, info2))
                continue
            for problem in info2[1]:
                faults.add("%s: %s" % (where, problem))
            if not SCALE_LIMITS[0] <= r["crown_scale"] <= max(SCALE_LIMITS[1], evidence.get(fid_of(r["crown"]), 0.0)):
                faults.add("%s: a crown's scale %.3f past its limits" % (where, r["crown_scale"]))
            crown_placed = info2[0] * r["crown_scale"] + np.array([r["crown_x"], r["crown_y"], r["crown_lift"]])
            if any(abs(a - b) > 0.5 for a, b in zip(list(crown_placed.min(0)) + list(crown_placed.max(0)), r["crown_box"])):
                faults.add("%s: a crown's box is not what it draws" % where)
            base_only = placed
            placed = np.concatenate([placed, crown_placed])
        old_top, new_top = float(opos[:, 2].max()), float(placed[:, 2].max())
        laid = world_kinds.kind_of(old) == "fence"
        if abs(new_top - old_top) > (0.55 * old_top + 0.1 if laid else max(0.1 * old_top, 0.1)):
            faults.add("%s: drawn top %.2f against the old file's %.2f" % (where, new_top, old_top))
        if abs(r["lift"]) > 0.2 * old_top + 0.5:
            faults.add("%s: a lift of %.2f" % (where, r["lift"]))
        new_base = float(placed[:, 2].min())
        if new_base > float(opos[:, 2].min()) + 0.02:
            faults.add("%s: drawn base %.2f above the old file's %.2f: it would float" % (where, new_base, float(opos[:, 2].min())))
        old_w = max(float(np.ptp(opos[:, 0])), float(np.ptp(opos[:, 1])))
        new_w = max(float(np.ptp(placed[:, 0])), float(np.ptp(placed[:, 1])))
        if old_w > 0 and not WIDTH_LIMITS[0] <= new_w / old_w <= WIDTH_LIMITS[1]:
            faults.add("%s: drawn width %.2f of the old file's" % (where, new_w / old_w))
        new_shape = shape_of(placed)
        if r["crown"]:
            # the base is the trunk's alone: a crown stands in the air
            new_shape["base_xy"] = shape_of(base_only)["base_xy"]
        if laid:
            # what lies end to end meets where the old one met: the ends along its length
            axis = 0 if np.ptp(opos[:, 0]) >= np.ptp(opos[:, 1]) else 1
            join = max(0.30, 0.04 * float(np.ptp(opos[:, axis])))
            if abs(float(placed[:, axis].min()) - float(opos[:, axis].min())) > join or abs(float(placed[:, axis].max()) - float(opos[:, axis].max())) > join:
                faults.add("%s: drawn ends off the old ends by over %.2f yd: the run would not meet" % (where, join))
        else:
            if world_kinds.kind_of(old) == "tree":
                # a tree's base is where its trunk rises, a crown no part of it
                near = base_only if r["crown"] else placed
                a_, b_ = trunk_xy(near), trunk_xy(opos)
                base_gap = ((a_[0] - b_[0]) ** 2 + (a_[1] - b_[1]) ** 2) ** 0.5
            else:
                base_gap = ((new_shape["base_xy"][0] - old_shape["base_xy"][0]) ** 2 + (new_shape["base_xy"][1] - old_shape["base_xy"][1]) ** 2) ** 0.5
            if base_gap > max(BASE_LIMIT, 0.02 * old_shape["reach"]):
                faults.add("%s: drawn base %.2f yd off the old base" % (where, base_gap))
        if new_shape["reach"] > old_shape["reach"] + max(REACH_GAIN[0], REACH_GAIN[1] * old_shape["reach"]):
            faults.add("%s: reach %.1f against %.1f" % (where, new_shape["reach"], old_shape["reach"]))
        reaches[r["key"]] = (new_shape["reach"], old_shape["reach"], old_top)
    # every placement the walk found under a row, and every row's: a row no placement meets is a key the engine will never ask
    by_key = {r["key"]: r for r in rows}
    met, swapped, too_big = 0, 0, 0
    for key, (count, largest) in placements.items():
        met += count
        r = by_key.get(key)
        if r is None:
            continue
        swapped += count
        if r["scale"] * largest > max(DRAW_LIMIT, evidence.get(fid_of(r["drawn"]), 0.0)):
            too_big += count
            faults.add("%s%s: %d placements draw at over %d times their file" % (stem(key.split("|")[0]), " in palette " + key.split("|", 1)[1] if "|" in key else "", count, DRAW_LIMIT))
    if not limit:
        for key in by_key:
            if "|" in key and key not in placements:
                faults.add("%s: a row no placement of the walk asks for" % key)
    entered = neighbours(reaches) if walk_neighbours else {}
    worst = sorted(entered.items(), key=lambda kv: -kv[1][0])[:6]
    for key, (count, total) in entered.items():
        if count > BUILDING_SHARE * total and count > 3:
            faults.add("%s%s: %d of %d placements reach a building's box the old file did not" % (stem(key.split("|")[0]), " in palette " + key.split("|", 1)[1] if "|" in key else "", count, total))
    return faults, {"rows": len(rows), "placements": met, "swapped": swapped, "entered": sum(c for c, _ in entered.values()), "worst": [(stem(k.split("|")[0]), v) for k, v in worst], "collision": counts}


def _walk_placements():
    """{a row's key as the engine asks it: (placements, the largest scale)} for every placement of every tile and set, by its position's palette."""
    import numpy as np
    import world_mix
    w = world_mix.load_walk()
    numbers = palette_numbers()
    with open(os.path.join(MAPPING, "zones.tsv"), encoding="utf-8") as f:
        palette = {a[0]: numbers[a[1]] for a in (line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#"))}
    zone_number = np.array([palette.get(z, 0) for z in w["zones"]], dtype=np.int64)
    pal = zone_number[w["zone"]]
    code = (w["name"].astype(np.int64) << 12) | (pal << 1) | w["set"].astype(np.int64)
    out = {}
    order = np.argsort(code, kind="stable")
    sorted_code = code[order]
    edges = np.nonzero(sorted_code[1:] != sorted_code[:-1])[0] + 1
    for a, b in zip(np.concatenate([[0], edges]), np.concatenate([edges, [len(order)]])):
        c = int(sorted_code[a])
        name, number, inset = w["names"][c >> 12], (c >> 1) & 0x7FF, c & 1
        key = "%s|%d%s" % (name, number, "|s" if inset else "") if number else name
        out[key] = (int(b - a), float(w["scale"][order[a:b]].max()))
    return out


def cmd_check(folder=None, mutate=None):
    """The walk. With --mutate, the walk on a broken copy of each kind: every one must fail, or the walk proves nothing."""
    import storm
    folder = folder if folder and folder != "--mutate" else PACKS
    mutate = mutate == "--mutate" or sys.argv[-1] == "--mutate"
    files = world._worker_files()
    names = pack_index(folder)
    handles = {}

    def read_drawn(name, drop=None):
        path = names.get(name.lower())
        if not path:
            return None
        if path not in handles:
            handles[path] = storm.Archive(path)
        return handles[path].read(name)

    with storm.Archive(os.path.join(folder, "world-art-tables.MPQ")) as a:
        blob = a.read(TABLE)
    stock_cache = {}
    placements = _walk_placements()
    faults, counts = walk_check(blob, names, read_drawn, files, placements, stock_cache, True)
    print("the walk: %d rows, %d placements, %d under a row, %d faults" % (counts["rows"], counts["placements"], counts["swapped"], len(faults)))
    print("what stops a player: %d rows collide with their drawn file's own collision, moved by the row; %d keep stock's, %d of them because stock's file has none and the drawn file has some" % (counts["collision"]["drawn"], counts["collision"]["stock"], counts["collision"]["held"]))
    with storm.Archive(os.path.join(folder, "world-art-tables.MPQ")) as a:
        zones_read = a.read(ZONES_TABLE) if a.has(ZONES_TABLE) else None
    if zones_read is None or zones_read[:4] != b"AWZ1" or 12 + struct.unpack_from("<I", zones_read, 4)[0] * 260 + struct.unpack_from("<I", zones_read, 8)[0] * 4 != len(zones_read):
        faults.add("the zones' file is missing or its counts do not fit")
    elif zones_read != zones_blob():
        faults.add("the zones' file is not what stock's tiles and zones.tsv give")
    print("reach into a building's box the old file did not: %d placements, the most %s" % (counts["entered"], counts["worst"]))
    with storm.Archive(os.path.join(folder, "world-art-tables.MPQ")) as a:
        terrain_blob_read = a.read(TERRAIN_TABLE)
    terrain_faults, terrain_rows = terrain_check(terrain_blob_read, names, files)
    print("the walk of layers: %d rows, %d faults" % (terrain_rows, len(terrain_faults)))
    faults.extend(terrain_faults)
    for f in faults:
        print(" FAULT", f)
    bad = bool(faults)
    if mutate:
        rows = read_table(blob)
        first = rows[0]
        at = blob.index(first["positions"]) if first["positions"] else -1
        tries = {}
        scale = bytearray(blob)
        struct.pack_into("<f", scale, 24 + 8, 50.0)
        tries["a row's scale 50"] = (bytes(scale), names)
        lift = bytearray(blob)
        struct.pack_into("<f", lift, 24 + 12, 40.0)
        tries["a row lifted 40 yd"] = (bytes(lift), names)
        # the first row with collision has one moved a yard
        with_collision = next((r for r in rows if r["positions"]), None)
        if with_collision:
            moved = bytearray(blob)
            at = blob.index(with_collision["positions"])
            struct.pack_into("<f", moved, at, struct.unpack_from("<f", blob, at)[0] + 1.0)
            tries["a collision vertex moved"] = (bytes(moved), names)
        box = bytearray(blob)
        struct.pack_into("<f", box, 24 + 48, 1234.0)
        tries["a collision box changed"] = (bytes(box), names)
        down = bytearray(blob)
        struct.pack_into("<f", down, 24 + 12, -40.0)
        tries["a row sunk 40 yd"] = (bytes(down), names)
        off = bytearray(blob)
        struct.pack_into("<f", off, 24 + 16, 30.0)
        tries["a row's offset of 30 yd"] = (bytes(off), names)
        far = bytearray(blob)
        struct.pack_into("<f", far, 24 + 16, 5.5)
        struct.pack_into("<f", far, 24 + 20, 0.0)
        tries["a row's base moved 5.5 yd off the old base"] = (bytes(far), names)
        turn = bytearray(blob)
        struct.pack_into("<f", turn, 24 + 24, 45.0)
        tries["a row's turn of 45"] = (bytes(turn), names)
        no_drawn = dict(names)
        no_drawn.pop(root_name(first["drawn"]).lower(), None)
        tries["a drawn file gone"] = (blob, no_drawn)
        no_texture = dict(names)
        named = world.Model(read_drawn(root_name(first["drawn"]))).txid
        victim = next(f for f in named if f)
        no_texture.pop(("FileData\\%d.blp" % victim).lower(), None)
        tries["a texture of a drawn file gone"] = (blob, no_texture)
        no_skin = dict(names)
        victim = world.Model(read_drawn(root_name(first["drawn"]))).sfid[0]
        no_skin.pop(("FileData\\%d.skin" % victim).lower(), None)
        tries["a skin gone"] = (blob, no_skin)
        for what, (data, index) in tries.items():
            def reader(name, index=index):
                return read_drawn(name) if name.lower() in index else None
            got, _ = walk_check(data, index, reader, files, placements, stock_cache, False, 40)
            print(" mutated, %s: %d faults %s" % (what, len(got), "" if got else "THE WALK DID NOT FAIL"))
            if not got:
                bad = True

        # the drawn file itself: its base moved off its place, its reach and width grown, a texture not BLP2. The checks read the bytes
        def moved(data, change):
            import numpy as np
            m = world.Model(data)
            at, _ = m.chunks["MD21"]
            nv, ov = m.arr(0x3C)
            out = bytearray(data)
            v = np.frombuffer(data, dtype="<f4", count=nv * 12, offset=at + ov).reshape(nv, 12).copy()
            change(v)
            out[at + ov:at + ov + nv * 48] = v.astype("<f4").tobytes()
            return bytes(out)

        def shift(v):
            v[:, 0] += 25.0

        def wide(v):
            v[:, 0] *= 3.0
            v[:, 1] *= 3.0
        # the drawn file's own collision against the row's: one of its vertices moved a yard, or the file's collision gone (the row must then hold stock's)
        def has_own(r):
            # a row whose collision is its drawn file's: the drawn file has some, and so has stock's
            raw = read_drawn(root_name(r["drawn"]))
            stock = files.read_stock(r["key"].split("|")[0])
            return raw is not None and stock is not None and drawn_collision(raw) is not None and stock_collides(world.Model(stock))
        own_victim = next((root_name(r["drawn"]).lower() for r in rows[:40] if has_own(r)), None)

        def coll_moved(data):
            m = world.Model(data)
            at, _ = m.chunks["MD21"]
            nv, ov = m.arr(224)
            out = bytearray(data)
            struct.pack_into("<f", out, at + ov, struct.unpack_from("<f", data, at + ov)[0] + 1.0)
            return bytes(out)

        def coll_gone(data):
            m = world.Model(data)
            at, _ = m.chunks["MD21"]
            out = bytearray(data)
            struct.pack_into("<I", out, at + 216, 0)
            return bytes(out)
        if own_victim is None:
            print(" mutated, a drawn file's collision: NOT READ, no row of the first 40 draws a file with collision")
            bad = True
        for what, change in (("a drawn file's collision vertex moved", coll_moved), ("a drawn file's collision gone, its row keeping the moved one", coll_gone)):
            if own_victim is None:
                break

            def reader(name, change=change):
                raw = read_drawn(name)
                return change(raw) if raw is not None and name.lower() == own_victim else raw
            got, _ = walk_check(blob, names, reader, files, placements, stock_cache, False, 40)
            print(" mutated, %s: %d faults %s" % (what, len(got), "" if got else "THE WALK DID NOT FAIL"))
            if not got:
                bad = True
        victim_row = root_name(first["drawn"]).lower()
        for what, change in (("a drawn base moved off its place", shift), ("a drawn file three times as wide", wide)):
            def reader(name, change=change):
                raw = read_drawn(name)
                return moved(raw, change) if raw is not None and name.lower() == victim_row else raw
            got, _ = walk_check(blob, names, reader, files, placements, stock_cache, False, 40)
            print(" mutated, %s: %d faults %s" % (what, len(got), "" if got else "THE WALK DID NOT FAIL"))
            if not got:
                bad = True
        # a part of the models left out, by the listing: each name it alone holds gone. A row that draws from the other part still fails
        parts_of = sorted({v for v in names.values() if "world-art-models" in v})
        if len(parts_of) > 1:
            short = {k: v for k, v in names.items() if v != parts_of[-1]}
            got, _ = walk_check(blob, short, read_drawn, files, placements, stock_cache, False)
            print(" mutated, a part of the models gone: %d faults %s" % (len(got), "" if got else "THE WALK DID NOT FAIL"))
            if not got:
                bad = True
        named_blp = ("FileData\\%d.blp" % next(f for f in world.Model(read_drawn(root_name(first["drawn"]))).txid if f)).lower()

        def reader(name):
            return b"not a texture" if name.lower() == named_blp else read_drawn(name)
        got, _ = walk_check(blob, names, reader, files, placements, stock_cache, False, 40)
        print(" mutated, a texture not BLP2: %d faults %s" % (len(got), "" if got else "THE WALK DID NOT FAIL"))
        if not got:
            bad = True
        # layers: a repeat that leaves a seam, a layer's file gone
        terrain = read_terrain_table(terrain_blob_read)
        broken = bytearray(terrain_blob_read)
        struct.pack_into("<f", broken, 12 + 12, 0.0625)
        gone = dict(names)
        gone.pop(terrain[0]["texture"].lower(), None)
        for what, data, index in (("a layer's repeat that leaves a seam", bytes(broken), names), ("a layer's file gone", terrain_blob_read, gone)):
            got, _ = terrain_check(data, index, files)
            print(" mutated, %s: %d faults %s" % (what, len(got), "" if got else "THE WALK DID NOT FAIL"))
            if not got:
                bad = True
    for h in handles.values():
        h.close()
    print("FAIL" if bad else "PASS")
    return 1 if bad else 0


def cmd_cost(*args):
    """Triangles, bones, batches and texture memory, what stands and what the mapping draws, per zone and at sample places."""
    import array as ar
    import numpy as np
    p = load("placements.pkl")
    old = load("old.pkl")
    cat = load("catalogue.pkl")
    old_colours = load("colours_old.pkl")
    new_colours = load("colours_new.pkl")
    rows = {r["old"]: r for r in load("rows.pkl") if r["zone"] == "*"}
    name = np.frombuffer(p["columns"]["name"], dtype=np.uint32)
    zone = np.frombuffer(p["columns"]["zone"], dtype=np.uint16)
    mapn = np.frombuffer(p["columns"]["map"], dtype=np.uint16)
    pos = np.frombuffer(p["pos"], dtype=np.float32).reshape(-1, 3)
    x = 17066.666 - pos[:, 2]
    y = 17066.666 - pos[:, 0]

    def costs(index_set):
        before = dict(tris=0, batches=0, bones=0, verts=0)
        after = dict(before)
        tex_before, tex_after = {}, {}
        ids, counts = np.unique(name[index_set], return_counts=True)
        for i, c in zip(ids, counts):
            n = p["names"][i]
            o = old.get(n)
            if not o or "error" in o:
                continue
            l0 = (o["lods"] or [None])[0] or {"tris": 0, "batches": 0}
            before["tris"] += l0["tris"] * c
            before["batches"] += l0["batches"] * c
            before["bones"] += o["bones"] * c
            tex_before[n] = old_colours.get(n, {}).get("memory", 0)
            r = rows.get(n)
            if r:
                nr = cat[r["new"]]
                l = nr["lods"][r.get("level", 0)] or nr["lods"][0]
                after["tris"] += l["tris"] * c
                after["batches"] += l["batches"] * c
                after["bones"] += nr["bones"] * c
                tex_after[r["new"]] = new_colours[r["new"]]["memory"]
            else:
                after["tris"] += l0["tris"] * c
                after["batches"] += l0["batches"] * c
                after["bones"] += o["bones"] * c
                tex_after[n] = tex_before[n]
        return before, after, sum(tex_before.values()) / 1048576.0, sum(tex_after.values()) / 1048576.0

    print("Sum over a place's placements; a client draws only what is near and not culled. Texture memory: distinct files named by the models there, whole mips, the models' own only.")
    print("| Place | Placed | Triangles | Batches | Bones | Texture MB |")
    print("|---|---:|---|---|---|---|")
    samples = [("Goldshire, 350 yd", "Azeroth", -9458, 52, 350), ("Goldshire, high view, 1000 yd", "Azeroth", -9458, 52, 1000), ("Duskwood's forest, 350 yd", "Azeroth", -10600, -500, 350), ("Duskwood from high, 1000 yd", "Azeroth", -10600, -500, 1000)]
    for label, m, cx, cy, radius in samples:
        at = np.nonzero((mapn == p["maps"].index(m)) & ((x - cx) ** 2 + (y - cy) ** 2 < radius * radius))[0]
        b, a, tb, ta = costs(at)
        print("| %s | %d | %d to %d | %d to %d | %d to %d | %.0f to %.0f |" % (label, len(at), b["tris"], a["tris"], b["batches"], a["batches"], b["bones"], a["bones"], tb, ta))
    zones = {}
    for r in rows.values():
        for part in r["where"].split(", "):
            zones.setdefault(part.rsplit(" ", 1)[0], 0)
    for z in sorted(zones):
        if z in p["zones"]:
            at = np.nonzero(zone == p["zones"].index(z))[0]
            b, a, tb, ta = costs(at)
            print("| %s | %d | %d to %d | %d to %d | %d to %d | %.0f to %.0f |" % (z, len(at), b["tris"], a["tris"], b["batches"], a["batches"], b["bones"], a["bones"], tb, ta))


# ---- terrain: what Blizzard's own later tiles do with each modern layer --------------------------------------------

def cmd_tilesets(per_map="30"):
    """Modern layers as retail's own tiles use them: each file's scale, height map, height scale and offset (MDID, MHID, MTXP), read from a sample of tiles of every later map, and its picture's colour and size."""
    import random
    from collections import Counter
    import retail_cdn
    t0 = time.time()
    by_map = {}
    paths = {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            p = path.lower()
            if p.endswith("_tex0.adt") and p.startswith("world/maps/"):
                by_map.setdefault(p.split("/")[2], []).append(int(fid))
            elif p.startswith("tileset/") and p.endswith(".blp"):
                paths[int(fid)] = p
    skip = ("leveldesign", "development", "azeroth", "kalimdor", "northrend", "expansion01")
    use = {}
    rng = random.Random(7)
    chosen = []
    for name, fids in sorted(by_map.items()):
        if any(k in name for k in skip) or len(fids) < 40:
            continue
        chosen.extend(rng.sample(fids, min(int(per_map), len(fids))))
    print("%d maps' tiles, %d read" % (len(by_map), len(chosen)), flush=True)
    for start in range(0, len(chosen), 300):
        batch = chosen[start:start + 300]
        failed = retail_cdn.fetch(batch)
        for fid in batch:
            if fid in failed or not os.path.exists(retail_cdn.path(fid)):
                continue
            with open(retail_cdn.path(fid), "rb") as f:
                data = f.read()
            mdid, mhid, mtxp = [], [], []
            for tag, at, size in world.map_chunks(data):
                if tag == "MDID":
                    mdid = struct.unpack_from("<%dI" % (size // 4), data, at)
                elif tag == "MHID":
                    mhid = struct.unpack_from("<%dI" % (size // 4), data, at)
                elif tag == "MTXP":
                    mtxp = [struct.unpack_from("<Iff", data, at + i * 16) for i in range(size // 16)]
            for i, d in enumerate(mdid):
                if not d:
                    continue
                row = use.setdefault(d, {"flags": Counter(), "height": Counter(), "tiles": 0})
                row["tiles"] += 1
                if i < len(mtxp):
                    row["flags"][mtxp[i][0]] += 1
                    row["height"][(mhid[i] if i < len(mhid) else 0, round(mtxp[i][1], 3), round(mtxp[i][2], 3))] += 1
        print(start + len(batch), "tiles,", len(use), "layers, %.0f s" % (time.time() - t0), flush=True)
    print("%d layers" % len(use), flush=True)
    retail_cdn.fetch(sorted(use))
    out = {}
    for fid, row in use.items():
        q = retail_cdn.path(fid)
        if not os.path.exists(q):
            continue
        raw = open(q, "rb").read()
        info = world.blp_info(raw)
        if not info:
            continue
        try:
            level = 0
            while max(info["w"] >> level, info["h"] >> level) > 64 and level + 1 < info["mips"]:
                level += 1
            import numpy as np
            px = np.asarray(world.blp_decode(raw, info, level))
            colour = px[:, :, :3].reshape(-1, 3).mean(axis=0).tolist()
            spread = float(px[:, :, :3].mean(axis=2).std())
            alpha = float(px[:, :, 3].mean()) if px.shape[2] == 4 else 255.0
        except (ValueError, IndexError):
            continue
        flag = row["flags"].most_common(1)[0][0] if row["flags"] else 0
        height = row["height"].most_common(1)[0][0] if row["height"] else (0, 0.0, 1.0)
        out[fid] = {"path": paths.get(fid, ""), "w": info["w"], "h": info["h"], "memory": world.blp_memory(info), "colour": colour, "spread": spread, "alpha": alpha, "flags": flag, "scale": (flag >> 4) & 0xF, "height_fid": height[0], "height_scale": height[1], "height_offset": height[2], "tiles": row["tiles"], "format": world.blp_format(info)}
    save("tilesets.pkl", out)
    print("%d layers measured, %.0f s" % (len(out), time.time() - t0))


MATERIALS = (("road", ("road", "cobble", "brick", "path", "pave", "plaza", "tile", "cityfloor", "pave")), ("grass", ("grass", "meadow", "undergrowth", "plants", "weed", "brush", "scrub", "shrub", "bushy", "fern", "vines", "bush")), ("flower", ("flower",)), ("moss", ("moss", "lichen")),
             ("rock", ("rock", "cliff", "stone", "crag", "mountain", "wall", "shale")), ("sand", ("sand", "beach", "shore", "dune", "saltflat")), ("mud", ("mud", "swamp", "muck", "bog", "wet")), ("snow", ("snow", "ice", "frost", "glacier")),
             ("leaf", ("leaf", "leaves", "needle")), ("gravel", ("gravel", "pebble", "rubble", "riverstone", "debris")), ("root", ("root", "bark", "wood")), ("dirt", ("dirt", "ground", "soil", "earth", "base", "crack", "charcoal", "steppsash", "footprint")))
# what no modern layer stands for: its own world's light, liquid and blight
NOT_LAYERS = ("lava", "web", "bones", "tgatest", "tcb_", "waterblue", "underwater", "energyrift", "corrupt", "purplebug", "slime", "crop", "blight")
KINSHIP = {"dirt": ("dirt", "gravel", "mud"), "grass": ("grass", "moss"), "moss": ("moss", "grass"), "mud": ("mud", "dirt"), "gravel": ("gravel", "dirt", "rock"), "root": ("root", "dirt"), "flower": ("flower", "grass"), "leaf": ("leaf", "moss", "dirt"), "road": ("road",), "rock": ("rock",), "sand": ("sand",), "snow": ("snow",)}
SNOW_COLOUR_LIMIT = 110.0       # a modern snow's file is darker, lit by its shader: as the snow pines' 170
LAYER_COLOUR_LIMIT = 62.0       # a zone keeps its colour: past this distance of mean colour a layer stays what it is


def material(name):
    """The layer's material by its file name, the first the list names: None where the name says nothing."""
    leaf = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for kind, words in MATERIALS:
        if any(w in leaf for w in words):
            return kind
    return None


def layer_colour(raw):
    import numpy as np
    info = world.blp_info(raw)
    if not info:
        return None
    level = 0
    while max(info["w"] >> level, info["h"] >> level) > 64 and level + 1 < info["mips"]:
        level += 1
    px = np.asarray(world.blp_decode(raw, info, level))
    return px[:, :, :3].reshape(-1, 3).mean(axis=0).tolist()


def cmd_choose_terrain():
    """Every old layer a row of the terrain book names, its modern layer of the same material nearest its colour, at the repeat and height Blizzard's own later tiles give it."""
    import re
    book = []
    with open(os.path.join(MAPPING, "terrain_book.tsv"), encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line and not line.startswith("#"):
                a = line.split("\t")
                book.append({"look": a[0], "old": re.compile(a[1]), "pool": re.compile(a[2]), "why": a[3]})
    files = world._worker_files()
    placements = load("placements.pkl")
    tilesets = load("tilesets.pkl")
    modern = []
    for fid, r in tilesets.items():
        leaf = r["path"].rsplit("/", 1)[-1] if r["path"] else ""
        if not leaf or not leaf.endswith("_s.blp") and "_s" not in leaf and r["format"] not in ("DXT5", "DXT3"):
            continue
        if r["scale"] > 3:
            continue
        modern.append((leaf, fid, r, material(leaf)))
    rows, stayed = [], {}
    used = {}
    for name, zones in sorted(placements["layers"].items(), key=lambda kv: -sum(kv[1].values())):
        row = next((b for b in book if b["old"].search(name)), None)
        if not row:
            continue
        kind = material(name)
        if any(w in name.rsplit("\\", 1)[-1] for w in NOT_LAYERS):
            stayed[name] = "a layer of its own world's light, liquid or blight"
            continue
        if not kind:
            stayed[name] = "its name says no material"
            continue
        raw = files.read_stock(name) or files.read_reforged(name)
        if not raw:
            stayed[name] = "no file"
            continue
        colour = layer_colour(raw)
        options = []
        for leaf, fid, r, m in modern:
            if not row["pool"].search(leaf) or m not in KINSHIP.get(kind, (kind,)):
                continue
            d = colour_distance(colour, r["colour"])
            rank = KINSHIP.get(kind, (kind,)).index(m)
            options.append((d + 10 * rank + 8 * used.get((row["look"], fid), 0), d, leaf, fid, r))
        options.sort(key=lambda x: x[0])
        if not options or options[0][1] > (SNOW_COLOUR_LIMIT if kind == "snow" else LAYER_COLOUR_LIMIT):
            stayed[name] = "none of its material within the colour limit" + (": %.0f" % options[0][1] if options else "")
            continue
        _, d, leaf, fid, r = options[0]
        used[(row["look"], fid)] = used.get((row["look"], fid), 0) + 1
        rows.append({"old": name, "fid": fid, "height": r["height_fid"], "repeat": 1.0 / (1 << r["scale"]), "height_scale": r["height_scale"], "height_offset": r["height_offset"], "look": row["look"], "why": row["why"],
                     "new": r["path"], "colour": d, "old_colour": colour, "new_colour": r["colour"], "kind": kind, "uses": sum(zones.values()), "memory": r["memory"], "w": r["w"]})
    with open(os.path.join(MAPPING, "terrain_mapping.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("# Written by world_art.py choose_terrain: old layer, what draws, FileDataID, height's FileDataID, repeat, height's scale and offset, look, material, colour distance, chunks using it, why\n")
        for r in sorted(rows, key=lambda x: (x["look"], -x["uses"])):
            f.write("\t".join(str(x) for x in (r["old"], r["new"], r["fid"], r["height"], r["repeat"], r["height_scale"], r["height_offset"], r["look"], r["kind"], "%.0f" % r["colour"], r["uses"], r["why"])) + "\n")
    save("terrain_rows.pkl", rows)
    print("%d layers mapped, %d stayed of those the book names; of %d layers" % (len(rows), len(stayed), len(placements["layers"])))
    from collections import Counter
    print(Counter(r["look"] for r in rows).most_common())
    print(Counter(stayed.values()).most_common(6))


def cmd_roads(tile="azeroth_32_48", layer="cobble", unmapped=""):
    """The shader's lines on a tile's real alpha maps and height maps: where an old road's layer shows today, its share with the art, and that share at retail's own numbers. Fails if a road goes under."""
    import numpy as np
    import retail_cdn
    files = world._worker_files()
    name = world.norm("World\\Maps\\%s\\%s.adt" % (tile.split("_")[0], tile))
    data = files.read_stock(name)
    rows = {r["old"]: r for r in load("terrain_rows.pkl")}
    if unmapped:     # the case 3.3.5's tiles can hold: the road's own layer has no row, the base under it has
        rows = {k: v for k, v in rows.items() if layer not in k}
    tex = world.adt_read(data)["mtex"]
    heights = {}

    def height_of(row):
        if not row or not row["height"]:
            return None
        if row["height"] not in heights:
            raw = retail_cdn.read(row["height"])
            info = world.blp_info(raw)
            px = np.asarray(world.blp_decode(raw, info, 0))
            heights[row["height"]] = px[:, :, 3].astype(np.float32) / 255.0
        return heights[row["height"]]

    old_share, new_share, raw_share, pixels = [], [], [], 0
    for tag, at, size in world.map_chunks(data):
        if tag != "MCNK":
            continue
        n_layers = struct.unpack_from("<I", data, at + 12)[0]
        o_mcly = struct.unpack_from("<I", data, at + 28)[0]
        o_mcal = struct.unpack_from("<I", data, at + 36)[0]
        layers = [struct.unpack_from("<IIII", data, at - 8 + o_mcly + 8 + i * 16) for i in range(min(n_layers, 4))]
        names = [world.norm(tex[l[0]]) if l[0] < len(tex) else "" for l in layers]
        road = [i for i, n in enumerate(names) if layer in n and i]
        if not road:
            continue
        alpha = [np.ones((64, 64), dtype=np.float32)]
        for i in range(1, len(layers)):
            raw = data[at - 8 + o_mcal + 8 + layers[i][2]:at - 8 + o_mcal + 8 + layers[i][2] + 2048]
            nib = np.frombuffer(raw, dtype=np.uint8)
            a = np.zeros(4096, dtype=np.float32)
            a[0::2] = (nib & 15) / 15.0
            a[1::2] = (nib >> 4) / 15.0
            alpha.append(a.reshape(64, 64))
        while len(alpha) < 4:
            alpha.append(np.zeros((64, 64), dtype=np.float32))
        # the alpha maps lie over one another: retail's weights, the shader's first lines
        w3 = alpha[3]
        w2 = alpha[2] * (1 - alpha[3])
        w1 = alpha[1] * (1 - alpha[2]) * (1 - alpha[3])
        weights = np.stack([1 - np.clip(w1 + w2 + w3, 0, 1), w1, w2, w3])

        def blend(w):
            top = w.max(axis=0)
            pct = w * (1 - np.clip(top - w, 0, 1))
            return pct / np.maximum(pct.sum(axis=0), 1e-5)

        before = blend(weights)
        for mode in ("art", "retail"):
            h = np.ones_like(weights)
            for i, n in enumerate(names):
                row = rows.get(n)
                hm = height_of(row)
                if hm is None:
                    continue
                ys, xs = np.mgrid[0:64, 0:64]
                repeat = 8.0 * row["repeat"]
                tx = ((xs / 64.0 * repeat) % 1.0 * hm.shape[1]).astype(int)
                ty = ((ys / 64.0 * repeat) % 1.0 * hm.shape[0]).astype(int)
                sample = hm[ty, tx]
                if mode == "art":
                    middle = row["height_scale"] * 0.5 + row["height_offset"]
                    h[i] = sample * row["height_scale"] / middle + row["height_offset"] / middle
                else:
                    h[i] = sample * row["height_scale"] + row["height_offset"]
            after = blend(weights * h)
            for r_ in road:
                showing = before[r_] > 0.5
                if showing.any():
                    (new_share if mode == "art" else raw_share).append(float(after[r_][showing].mean()))
                    if mode == "art":
                        old_share.append(float(before[r_][showing].mean()))
                        pixels += int(showing.sum())
    if not old_share:
        print("no road on %s" % tile)
        return 1
    print("%s, %s: %d chunks' roads, %d pixels where it shows today: its share %.3f today, %.3f with the art, %.3f at retail's own numbers" % (tile, layer, len(old_share), pixels, np.mean(old_share), np.mean(new_share), np.mean(raw_share)))
    if unmapped:
        print("at retail's own numbers the road would go under" if np.mean(raw_share) < 0.75 * np.mean(old_share) else "at retail's own numbers it holds too")
    fail = np.mean(new_share) < 0.75 * np.mean(old_share)
    print("FAIL: the road goes under" if fail else "PASS")
    return 1 if fail else 0


def cmd_blends(every="6", mutate=""):
    """The shader's lines on a sample of every map's tiles: every layer over the first, where it shows today (over half the pixel), its share with the art, by the old layer's material. Roads and blends hold, or this fails: a material's share under 3/4 of today's. Arithmetic on the data, not pixels. `road` as a second argument: a road layer's height doubled, which must fail."""
    import numpy as np
    import retail_cdn
    files = world._worker_files()
    rows = {r["old"]: r for r in load("terrain_rows.pkl")}
    heights = {}

    def height_of(row):
        if not row or not row["height"]:
            return None
        if row["height"] not in heights:
            raw = retail_cdn.read(row["height"])
            info = world.blp_info(raw)
            level = 0
            while max(info["w"] >> level, info["h"] >> level) > 256 and level + 1 < info["mips"]:
                level += 1
            px = np.asarray(world.blp_decode(raw, info, level))
            heights[row["height"]] = px[:, :, 3].astype(np.float32) / 255.0
        return heights[row["height"]]

    tally = {}
    per_layer = {}
    tiles = 0
    ys, xs = np.mgrid[0:64, 0:64]
    for directory in ("Azeroth", "Kalimdor", "Expansion01", "Northrend"):
        wdt = files.read_stock(world.norm("World\\Maps\\%s\\%s.wdt" % (directory, directory)))
        flagged = []
        for tag, at, size in world.map_chunks(wdt):
            if tag == "MAIN":
                flagged = [(i % 64, i // 64) for i in range(size // 8) if struct.unpack_from("<I", wdt, at + i * 8)[0] & 1]
        for x, y in flagged:
            if (x + y) % int(every):
                continue
            data = files.read_stock(world.norm("World\\Maps\\%s\\%s_%d_%d.adt" % (directory, directory, x, y)))
            if not data:
                continue
            tex = [world.norm(t) for t in world.adt_read(data)["mtex"]]
            tiles += 1
            for tag, at, size in world.map_chunks(data):
                if tag != "MCNK":
                    continue
                n_layers = struct.unpack_from("<I", data, at + 12)[0]
                if n_layers < 2:
                    continue
                o_mcly = struct.unpack_from("<I", data, at + 28)[0]
                o_mcal = struct.unpack_from("<I", data, at + 36)[0]
                flags = struct.unpack_from("<I", data, at)[0]
                layers = [struct.unpack_from("<IIII", data, at - 8 + o_mcly + 8 + i * 16) for i in range(min(n_layers, 4))]
                names = [tex[l[0]] if l[0] < len(tex) else "" for l in layers]
                if not any(n in rows for n in names):
                    continue
                alpha = [np.ones((64, 64), dtype=np.float32)]
                fine = True
                for i in range(1, len(layers)):
                    if layers[i][1] & 0x200:        # a compressed map: read as not asked here
                        fine = False
                        break
                    raw = data[at - 8 + o_mcal + 8 + layers[i][2]:at - 8 + o_mcal + 8 + layers[i][2] + 2048]
                    if len(raw) < 2048:
                        fine = False
                        break
                    nib = np.frombuffer(raw, dtype=np.uint8)
                    a = np.zeros(4096, dtype=np.float32)
                    a[0::2] = (nib & 15) / 15.0
                    a[1::2] = (nib >> 4) / 15.0
                    alpha.append(a.reshape(64, 64))
                if not fine:
                    continue
                while len(alpha) < 4:
                    alpha.append(np.zeros((64, 64), dtype=np.float32))
                w3 = alpha[3]
                w2 = alpha[2] * (1 - alpha[3])
                w1 = alpha[1] * (1 - alpha[2]) * (1 - alpha[3])
                weights = np.stack([1 - np.clip(w1 + w2 + w3, 0, 1), w1, w2, w3])

                def blend(w_):
                    top = w_.max(axis=0)
                    pct = w_ * (1 - np.clip(top - w_, 0, 1))
                    return pct / np.maximum(pct.sum(axis=0), 1e-5)

                before = blend(weights)
                h = np.ones_like(weights)
                for i, n in enumerate(names):
                    row = rows.get(n)
                    hm = height_of(row)
                    if hm is None:
                        continue
                    repeat = 8.0 * row["repeat"]
                    tx = ((xs / 64.0 * repeat) % 1.0 * hm.shape[1]).astype(int)
                    ty = ((ys / 64.0 * repeat) % 1.0 * hm.shape[0]).astype(int)
                    middle = row["height_scale"] * 0.5 + row["height_offset"]
                    sample = hm[ty, tx]
                    h[i] = sample * row["height_scale"] / middle + row["height_offset"] / middle
                    if mutate == "road" and material(n) == "road":
                        h[i] = h[i] * 0.2
                after = blend(weights * h)
                for i in range(1, len(layers)):
                    showing = before[i] > 0.5
                    if showing.any():
                        t = tally.setdefault(material(names[i]) or "unnamed", [0.0, 0.0, 0])
                        s0, s1, n = float(before[i][showing].sum()), float(after[i][showing].sum()), int(showing.sum())
                        t[0] += s0
                        t[1] += s1
                        t[2] += n
                        # each layer alone and each chunk alone: an average over a material can hide a road gone under
                        q = per_layer.setdefault(names[i], [0.0, 0.0, 0, 0, 0, None])
                        q[0] += s0
                        q[1] += s1
                        q[2] += n
                        q[3] += 1
                        if n >= 64 and s1 < 0.5 * s0:
                            q[4] += 1
                            q[5] = q[5] or "%s_%d_%d" % (directory, x, y)
    print("blends: %d tiles sampled, one in %s" % (tiles, every))
    bad = False
    for kind, (b, a, n) in sorted(tally.items(), key=lambda kv: -kv[1][2]):
        print(" %-8s %9d pixels where it shows today: its share %.3f today, %.3f with the art" % (kind, n, b / n, a / n))
        if a < 0.75 * b:
            bad = True
            print(" FAULT %s goes under" % kind)
    # a layer alone, a road above all: 3/4 of today's for a road, 1/2 for any other. A chunk under half today's is counted, and names its tile
    roads = sorted((n for n in per_layer if material(n) == "road"), key=lambda n: per_layer[n][1] / max(per_layer[n][0], 1))
    for n in roads[:12]:
        b, a, c, chunks, under, where = per_layer[n]
        print(" road %-60s %6d chunks, share %.3f to %.3f, %d chunks under half today's %s" % (n.rsplit(chr(92), 1)[-1], chunks, b / c, a / c, under, where or ""))
    for n, (b, a, c, chunks, under, where) in per_layer.items():
        limit = 0.75 if material(n) == "road" else 0.5
        if c >= 2000 and a < limit * b:
            bad = True
            print(" FAULT layer %s: %.3f to %.3f over %d pixels, %s" % (n, b / c, a / c, c, where or ""))
    under_total = sum(v[4] for v in per_layer.values())
    print(" chunks where a layer stands under half today's: %d of %d, roads %d" % (under_total, sum(v[3] for v in per_layer.values()), sum(per_layer[n][4] for n in roads)))
    save("s42/blends.pkl", per_layer)
    print("FAIL" if bad else "PASS")
    return 1 if bad else 0


def terrain_blob(rows):
    strings = bytearray(b"\0")
    at = {}

    def text(value):
        if value not in at:
            at[value] = len(strings)
            strings.extend(value.encode("latin-1") + b"\0")
        return at[value]

    body = bytearray()
    for r in rows:
        body += struct.pack("<III3f", text(r["old"]), text("FileData\\%d.blp" % r["fid"]), text("FileData\\%d.blp" % r["height"]) if r["height"] else 0, r["repeat"], r["height_scale"], r["height_offset"])
    return struct.pack("<4sII", b"AWT1", len(rows), len(strings)) + bytes(body) + bytes(strings)


def cmd_trunks():
    """Each model's trunk (trunk_xy), read once into the catalogue and the old files' table."""
    import numpy as np
    import retail_cdn
    files = world._worker_files()
    for pickle_name, reader in (("catalogue.pkl", lambda n, r: open(retail_cdn.path(r["fid"]), "rb").read() if os.path.exists(retail_cdn.path(r["fid"])) else None), ("old.pkl", lambda n, r: files.read_stock(n) or files.read_reforged(n))):
        rows = load(pickle_name)
        done = 0
        for n, r in rows.items():
            if "error" in r:
                continue
            data = reader(n, r)
            if not data:
                continue
            m = world.Model(data)
            nv, ov = m.arr(0x3C)
            r["trunk_xy"] = trunk_xy(np.frombuffer(m.d, dtype="<f4", count=nv * 12, offset=ov).reshape(nv, 12)[:, :3])
            done += 1
        save(pickle_name, rows)
        print(pickle_name, done)


def cmd_wmos():
    """Buildings: every map object the world places against every retail map object of another path: the same groups, portals, doodad sets and box within a yard. Same footprint, or it stays: a census of what could draw in a building's place at all."""
    import retail_cdn
    t0 = time.time()
    files = world._worker_files()
    placements = load("placements.pkl")
    roots = {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        import re
        group = re.compile(r"_\d{3}\.wmo$|_lod\d\.wmo$")
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            q = path.lower()
            if q.startswith("world/wmo/") and q.endswith(".wmo") and not group.search(q):
                roots[q] = int(fid)
    print("%d retail roots" % len(roots), flush=True)
    done = load("wmo_roots.pkl") if os.path.exists(work("wmo_roots.pkl")) else {}
    todo = [q for q in sorted(roots) if q not in done]
    for start in range(0, len(todo), 500):
        batch = todo[start:start + 500]
        try:
            failed = retail_cdn.fetch([roots[q] for q in batch])
        except retail_cdn.CdnError:
            failed = {}
        for q in batch:
            path = retail_cdn.path(roots[q])
            if not os.path.exists(path):
                done[q] = None
                continue
            with open(path, "rb") as f:
                data = f.read()
            try:
                h = world.wmo_root(data)["mohd"]
                done[q] = h and {"groups": h[3] if False else h[1], "portals": h[2], "sets": h[-1] if False else h[6], "box": h[9:15], "fid": roots[q]}
            except (ValueError, struct.error, IndexError):
                done[q] = None
        save("wmo_roots.pkl", done)
        print(start + len(batch), "of", len(todo), "%.0f s" % (time.time() - t0), flush=True)
    measured = {q: r for q, r in done.items() if r}
    same, stock_roots = [], 0
    for root in sorted(placements["wmo_places"]):
        data = files.read_stock(root)
        if not data:
            continue
        h = world.wmo_root(data)["mohd"]
        if not h:
            continue
        stock_roots += 1
        mine = root.replace("\\", "/")
        for q, r in measured.items():
            if q == mine or r["groups"] != h[1] or r["portals"] != h[2]:
                continue
            if all(abs(a - b) <= 1.0 for a, b in zip(r["box"], h[9:15])):
                same.append((root, q, r["sets"] == h[6]))
    save("wmo_census.pkl", same)
    print("%d retail roots read; %d placed map objects; another path of the same groups, portals and box within a yard: %d" % (len(measured), stock_roots, len(same)))
    for row in same[:40]:
        print(" ", row)


COMMANDS = {"trunks": cmd_trunks, "blends": cmd_blends, "roads": cmd_roads, "wmos": cmd_wmos, "choose_terrain": cmd_choose_terrain, "placements": cmd_placements, "catalogue": cmd_catalogue, "old": cmd_old, "sheet": cmd_sheet, "pairs": cmd_pairs, "colours": cmd_colours, "choose": cmd_choose, "pack": cmd_pack, "check": cmd_check, "cost": cmd_cost, "tilesets": cmd_tilesets}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        return 1
    return COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0


if __name__ == "__main__":
    sys.exit(main())

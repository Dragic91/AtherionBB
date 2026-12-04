"""Retail's world files in place of ours, file by file: every building and world object the 3.3.5 world loads.

  python -I pipeline/tools/retail_world_assets.py index      every archive's names and which one the client reads each from
  python -I pipeline/tools/retail_world_assets.py walk       what the world reaches, from every map's WDT and tiles, ranked
  python -I pipeline/tools/retail_world_assets.py retail     each file's FileDataID by the listfile, in the pinned build; fetch
  python -I pipeline/tools/retail_world_assets.py terrain    every tile Reforged changed against stock's ground
  python -I pipeline/tools/retail_world_assets.py check      every check per file: texture, model, map object
  python -I pipeline/tools/retail_world_assets.py choose     the choice for every file, with its reason
  python -I pipeline/tools/retail_world_assets.py pack [folder]  Data/Atherion/retail-world-*.MPQ, or a test folder
  python -I pipeline/tools/retail_world_assets.py list [text] every choice with its reason, filtered by text
  python -I pipeline/tools/retail_world_assets.py report     the tables of docs/verification/RETAIL_WORLD_ASSETS.md

The owner's rule, 2026-11-02: "best, always retail", resting on "if they beat us in texture and quality, we use theirs": retail's
file wins wherever Blizzard reworked it (its bytes differ from stock's) and it passes every check, even where Reforged's has more
detail. A retail file byte for byte stock's is no upgrade: what stands stays, Reforged's where it has one. "We don't want to add
anything that can break": a check that fails keeps the current file. Nothing is converted: Blizzard's bytes at the path the world
names. Worlds stay 3.3.5's: no map, no table, no terrain of retail's is taken; a tile of Reforged's whose ground leaves the realm's
goes back to stock's. This tool owns map objects, the textures they name and Reforged's tiles and groups;
retail_ground_assets.py owns terrain layers, clutter and doodads (it reads the walk and the readers here). Creatures, characters,
items, spells and interface are not touched. Results and intermediates: pipeline/work/retail_world;
docs/verification/RETAIL_WORLD_ASSETS.md is the page.
"""
import hashlib
import json
import os
import pickle
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import GAME_DATA, ROOT, SERVER, WORK as _WORK  # noqa: E402
import storm  # noqa: E402

# The CDN tool only for what the range reader cannot give; a lane's tree has no build of it
os.environ.setdefault("ATHERION_CDN_TOOL", os.path.join(os.path.dirname(GAME_DATA), "..", "AtherionWoW", "client", "out", "build", "x64-Release", "bin", "AtherionCdn.exe"))

WORK = os.path.join(_WORK, "retail_world")
STOCK_NAMES = ("common.MPQ", "common-2.MPQ", "expansion.MPQ", "lichking.MPQ", "patch.MPQ", "patch-2.MPQ", "patch-3.MPQ")
REFORGED_NAMES = ("patch-B.MPQ", "patch-D.MPQ", "patch-E.MPQ", "patch-M.MPQ", "patch-N.MPQ")
PACK_PREFIX = "retail-world-"

# never ours to choose: another stream's, or no world at all
OUT_OF_SCOPE = ("character\\", "creature\\", "item\\", "interface\\", "spells\\", "sound\\", "dbfilesclient\\", "fonts\\", "shaders\\",
                "cameras\\", "xtextures\\ocean", "xtextures\\river", "xtextures\\lake", "xtextures\\slime", "xtextures\\lava", "xtextures\\fel")

CAPITALS = {1519: "Stormwind", 1537: "Ironforge", 1657: "Darnassus", 3557: "The Exodar", 1637: "Orgrimmar", 1497: "Undercity",
            1638: "Thunder Bluff", 3487: "Silvermoon", 3703: "Shattrath", 4395: "Dalaran"}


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


def norm(name):
    """The key a file is searched by: MPQ names are case blind, either slash."""
    return name.replace("/", "\\").lower()


def stock_chain():
    """Stock's archives, first the one read: patch-3, patch-2, patch, then the base ones (PatchFiles.cpp's order without
    Reforged's and ours; the locale's hold no world file, checked by index)."""
    locale = os.path.join(GAME_DATA, "enUS")
    high = [os.path.join(GAME_DATA, n) for n in ("patch-3.MPQ", "patch-2.MPQ")]
    high += [os.path.join(locale, n) for n in ("patch-enUS-3.MPQ", "patch-enUS-2.MPQ")]
    rest = [os.path.join(GAME_DATA, "patch.MPQ"), os.path.join(locale, "patch-enUS.MPQ")]
    base = [os.path.join(locale, n) for n in sorted(os.listdir(locale), reverse=True)
            if n.lower().endswith(".mpq") and not n.lower().startswith("patch")]
    base += [os.path.join(GAME_DATA, n) for n in ("lichking.MPQ", "expansion.MPQ", "common-2.MPQ", "common.MPQ")]
    return [p for p in high + rest + base if os.path.exists(p)]


def reforged_chain():
    """Reforged's, first the one read: N, M, E, D, B (patch-?.MPQ sorted by name, descending, above the stock patches)."""
    return [os.path.join(GAME_DATA, n) for n in reversed(REFORGED_NAMES)]


def atherion_chain():
    """Ours, first the one read: by name, descending; this tool's own never count as what stood before it."""
    folder = os.path.join(GAME_DATA, "Atherion")
    names = [n for n in os.listdir(folder) if n.lower().endswith(".mpq") and not n.lower().startswith(PACK_PREFIX)]
    return [os.path.join(folder, n) for n in sorted(names, key=str.lower, reverse=True)]


class Files:
    """Stock's and the client's view of the same paths."""

    def __init__(self):
        self.stock = [storm.Archive(p) for p in stock_chain()]
        self.reforged = [storm.Archive(p) for p in reforged_chain()]
        self.atherion = [storm.Archive(p) for p in atherion_chain()]
        self.current = self.atherion + self.reforged + self.stock

    @staticmethod
    def _read(archives, name):
        for a in archives:
            d = a.read(name)
            if d is not None:
                return d
        return None

    def read_stock(self, name):
        return self._read(self.stock, name)

    def read_reforged(self, name):
        return self._read(self.reforged, name)

    def read_atherion(self, name):
        return self._read(self.atherion, name)

    def read_current(self, name):
        return self._read(self.current, name)

    def close(self):
        for a in self.current:
            a.close()


# ---- file formats ------------------------------------------------------------------------------------------------

def map_chunks(data):
    """(tag, offset, size) of a map file: tags stored reversed."""
    out, p, n = [], 0, len(data)
    while p + 8 <= n:
        tag, size = struct.unpack_from("<4sI", data, p)
        p += 8
        if size > n - p:
            size = n - p
        out.append((tag[::-1].decode("latin-1"), p, size))
        p += size
    return out


def strings(blob):
    """The zero-ended strings of a name chunk, by offset."""
    out, p = {}, 0
    n = len(blob)
    while p < n:
        e = blob.find(b"\0", p)
        if e < 0:
            e = n
        if e > p:
            out[p] = blob[p:e].decode("latin-1")
        p = e + 1
    return out


def adt_read(data):
    """The textures, models, map objects, placements and ground of a tile."""
    tile = {"mtex": [], "mmdx": {}, "mwmo": {}, "mddf": [], "modf": [], "areas": {}, "heights": {}, "holes": {}, "mh2o": 0}
    chunk_index = 0
    for tag, at, size in map_chunks(data):
        if tag == "MTEX":
            tile["mtex"] = list(strings(data[at:at + size]).values())
        elif tag == "MMDX":
            tile["mmdx"] = strings(data[at:at + size])
        elif tag == "MWMO":
            tile["mwmo"] = strings(data[at:at + size])
        elif tag == "MMID":
            tile["mmid"] = struct.unpack_from("<%dI" % (size // 4), data, at)
        elif tag == "MWID":
            tile["mwid"] = struct.unpack_from("<%dI" % (size // 4), data, at)
        elif tag == "MDDF":
            for i in range(size // 36):
                name, uid = struct.unpack_from("<II", data, at + i * 36)
                pos = struct.unpack_from("<3f", data, at + i * 36 + 8)
                rot = struct.unpack_from("<3f", data, at + i * 36 + 20)
                scale, flags = struct.unpack_from("<HH", data, at + i * 36 + 32)
                tile["mddf"].append((name, uid, pos, rot, scale, flags))
        elif tag == "MODF":
            for i in range(size // 64):
                name, uid = struct.unpack_from("<II", data, at + i * 64)
                pos = struct.unpack_from("<3f", data, at + i * 64 + 8)
                rot = struct.unpack_from("<3f", data, at + i * 64 + 20)
                ext = struct.unpack_from("<6f", data, at + i * 64 + 32)
                flags, dset, nset, scale = struct.unpack_from("<4H", data, at + i * 64 + 56)
                tile["modf"].append((name, uid, pos, rot, ext, flags, dset, nset, scale))
        elif tag == "MH2O":
            tile["mh2o"] = size
            tile["water"] = _mh2o(data[at:at + size])
        elif tag == "MCNK":
            flags, ix, iy = struct.unpack_from("<III", data, at)
            area = struct.unpack_from("<I", data, at + 0x34)[0]
            holes = struct.unpack_from("<I", data, at + 0x3C)[0]
            base = struct.unpack_from("<3f", data, at + 0x68)
            ofs_h = struct.unpack_from("<I", data, at + 0x14)[0]
            # MCVT's offset counts from the chunk's header start (8 before the payload)
            heights = None
            h_at = at - 8 + ofs_h
            if ofs_h and data[h_at:h_at + 4] == b"TVCM":
                vals = struct.unpack_from("<145f", data, h_at + 8)
                heights = (base[2], vals)
            size_liquid = struct.unpack_from('<I', data, at + 0x5C)[0]
            ofs_liquid = struct.unpack_from('<I', data, at + 0x58)[0]
            if size_liquid > 8 and flags & 0x3C:
                _mclq(tile.setdefault('old_water', {}), iy * 16 + ix, data, at - 8 + ofs_liquid + 8, flags)
            tile["areas"][(ix, iy)] = area
            tile["holes"][(ix, iy)] = holes
            tile["heights"][(ix, iy)] = heights
            chunk_index += 1
    # placements by name: the id lists point into the strings
    tile["model_names"] = _names_by_id(tile, "mmid", "mmdx")
    tile["wmo_names"] = _names_by_id(tile, "mwid", "mwmo")
    return tile


def _mclq(out, chunk, data, at, flags):
    """A chunk's old water (MCLQ: the range, 9x9 vertices of 8 bytes, height last; 8x8 tiles, 15 in the low bits for none) as _mh2o's cells."""
    kind = flags & 0x3C
    tiles = at + 8 + 81 * 8
    if tiles + 64 > len(data):
        return
    for cy in range(8):
        for cx in range(8):
            if data[tiles + cy * 8 + cx] & 0x0F == 0x0F:
                continue
            h = [struct.unpack_from('<f', data, at + 8 + ((cy + a) * 9 + cx + c) * 8 + 4)[0] for a in (0, 1) for c in (0, 1)]
            out[(chunk, cx, cy)] = (kind, sum(h) / 4)


def _mh2o(blob):
    """{(chunk, cell x, cell y): (liquid type, height)}: the water of a tile cell by cell, from its layers' existence bits and
    heights (a layer without heights stands at its minimum). A second layer over a cell is ignored: none differs in the tiles."""
    out = {}
    if len(blob) < 256 * 12:
        return out
    for i in range(256):
        inst, layers, _ = struct.unpack_from('<III', blob, i * 12)
        for l in range(layers):
            at = inst + l * 24
            if at + 24 > len(blob):
                break
            kind, lvf, lo, _hi, x, y, w, h, bits, verts = struct.unpack_from('<HHffBBBBII', blob, at)
            exists = blob[bits:bits + (w * h + 7) // 8] if bits else None
            heights = None
            count = (w + 1) * (h + 1)
            if verts and lvf != 2 and verts + count * 4 <= len(blob):       # format 2 is depth alone: flat at the minimum
                heights = struct.unpack_from('<%df' % count, blob, verts)
                if any(v != v or abs(v) > 20000 for v in heights):
                    heights = None
            for cy in range(h):
                for cx in range(w):
                    n = cy * w + cx
                    if exists is not None and n // 8 < len(exists) and not exists[n // 8] >> (n % 8) & 1:
                        continue
                    level = lo
                    if heights:
                        level = sum(heights[(cy + a) * (w + 1) + cx + c] for a in (0, 1) for c in (0, 1)) / 4
                    out.setdefault((i, x + cx, y + cy), (kind, level))
    return out


def _names_by_id(tile, ids, names):
    table = tile.get(ids, ())
    strs = tile[names]
    return [strs.get(o, "") for o in table]


def model_name(name):
    """A model's name in a map file: .mdx and .mdl are .m2 (3.3.5's loader)."""
    n = norm(name)
    for old in (".mdx", ".mdl"):
        if n.endswith(old):
            return n[:-len(old)] + ".m2"
    return n


def wmo_root(data):
    """A map object's root: 3.3.5's or retail's, by its chunks."""
    root = {"retail": False, "motx": {}, "momt": [], "mogi": [], "modn": {}, "modd": [], "mods": [], "modi": [], "gfid": [],
            "mosb": "", "portals": 0, "mopv": 0, "mopr": 0, "lights": 0, "mfog": 0, "mohd": None, "mosi": 0}
    for tag, at, size in map_chunks(data):
        if tag == "MOHD":
            root["mohd"] = struct.unpack_from("<7I", data, at) + struct.unpack_from("<II6f", data, at + 28) + \
                struct.unpack_from("<2H", data, at + 60)
        elif tag == "MOTX":
            root["motx"] = strings(data[at:at + size])
        elif tag == "MOMT":
            for i in range(size // 64):
                root["momt"].append(struct.unpack_from("<16I", data, at + i * 64))
        elif tag == "MOGI":
            for i in range(size // 32):
                root["mogi"].append((struct.unpack_from("<I", data, at + i * 32)[0], struct.unpack_from("<6f", data, at + i * 32 + 4)))
        elif tag == "MOSB":
            root["mosb"] = data[at:at + size].split(b"\0")[0].decode("latin-1")
        elif tag == "MOSI":
            root["mosi"] = struct.unpack_from("<I", data, at)[0]
        elif tag == "MOPT":
            root["portals"] = size // 20
        elif tag == "MOPV":
            root["mopv"] = size // 12
            root["portal_verts"] = struct.unpack_from("<%df" % (size // 4), data, at)
        elif tag == "MOPR":
            root["mopr"] = size // 8
        elif tag == "MOLT":
            root["lights"] = size // 48
        elif tag == "MFOG":
            root["mfog"] = size // 48
        elif tag == "MODN":
            root["modn"] = strings(data[at:at + size])
        elif tag == "MODI":
            root["modi"] = list(struct.unpack_from("<%dI" % (size // 4), data, at))
        elif tag == "GFID":
            root["gfid"] = list(struct.unpack_from("<%dI" % (size // 4), data, at))
        elif tag == "MODS":
            for i in range(size // 32):
                root["mods"].append((data[at + i * 32:at + i * 32 + 20].split(b"\0")[0].decode("latin-1"),) +
                                    struct.unpack_from("<2I", data, at + i * 32 + 20))
        elif tag == "MODD":
            for i in range(size // 40):
                packed = struct.unpack_from("<I", data, at + i * 40)[0]
                pos = struct.unpack_from("<3f", data, at + i * 40 + 4)
                rot = struct.unpack_from("<4f", data, at + i * 40 + 16)
                scale = struct.unpack_from("<f", data, at + i * 40 + 32)[0]
                root["modd"].append((packed & 0xFFFFFF, pos, rot, scale))
    root["retail"] = not root["motx"] and bool(root["momt"]) or bool(root["gfid"]) or bool(root["modi"])
    return root


def wmo_textures(root):
    """The names a 3.3.5 root's materials use."""
    names = root["motx"]
    out = []
    for m in root["momt"]:
        for at in (3, 6, 9):      # 16 words: flags, shader, blend, texture1, ..., texture2, ..., texture3
            n = names.get(m[at])
            if n:
                out.append(n)
    return out


def wmo_group(data):
    """A group's bounds, geometry and collision flags."""
    g = {}
    for tag, at, size in map_chunks(data):
        if tag == "MOGP":
            g["flags"] = struct.unpack_from("<I", data, at + 8)[0]
            g["bbox"] = struct.unpack_from("<6f", data, at + 12)
            g["fogs"] = struct.unpack_from("<4B", data, at + 48)
            g["liquid"] = struct.unpack_from("<I", data, at + 52)[0]
            g["uid"] = struct.unpack_from("<I", data, at + 56)[0]       # WMOAreaTable's WMOGroupID: the area this group is
            for tag2, at2, size2 in map_chunks(data[at + 68:at + size]):
                at2 += at + 68
                if tag2 == "MOPY":
                    g["mopy"] = data[at2:at2 + size2]
                elif tag2 == "MOVI":
                    g["movi"] = data[at2:at2 + size2]
                elif tag2 == "MOVT":
                    g["movt"] = data[at2:at2 + size2]
                elif tag2 == "MLIQ":
                    g["mliq"] = data[at2:at2 + size2]
                elif tag2 == "MODR":
                    g["modr"] = data[at2:at2 + size2]
                elif tag2 == "MOBR":
                    g["mobr"] = data[at2:at2 + size2]
                elif tag2 == "MOTV" and "motv" not in g:
                    g["motv"] = data[at2:at2 + size2]
            break
    return g


class Model:
    """An M2's header: legacy MD20, or retail's MD21 with its chunks (offsets count from MD20)."""

    def __init__(self, data):
        self.chunks = {}
        self.txid = []
        self.sfid = []
        if data[:4] == b"MD21":
            p = 0
            while p + 8 <= len(data):
                tag, size = struct.unpack_from("<4sI", data, p)
                self.chunks[tag.decode("latin-1")] = (p + 8, size)
                p += 8 + size
            at, size = self.chunks["MD21"]
            self.d = data[at:at + size]
            self.retail = True
            if "TXID" in self.chunks:
                a, s = self.chunks["TXID"]
                self.txid = list(struct.unpack_from("<%dI" % (s // 4), data, a))
            if "SFID" in self.chunks:
                a, s = self.chunks["SFID"]
                self.sfid = list(struct.unpack_from("<%dI" % (s // 4), data, a))
        elif data[:4] == b"MD20":
            self.d = data
            self.retail = False
        else:
            raise ValueError("not a model: %r" % data[:4])
        d = self.d
        self.version = struct.unpack_from("<I", d, 4)[0]

    def arr(self, at):
        return struct.unpack_from("<II", self.d, at)

    def bounds(self):
        return struct.unpack_from("<6f", self.d, 160), struct.unpack_from("<f", self.d, 184)[0]

    def coll_bounds(self):
        return struct.unpack_from("<6f", self.d, 188), struct.unpack_from("<f", self.d, 212)[0]

    def collision(self):
        nt, ot = self.arr(216)
        nv, ov = self.arr(224)
        return (struct.unpack_from("<%dH" % nt, self.d, ot) if nt else (),
                struct.unpack_from("<%df" % (nv * 3), self.d, ov) if nv else ())

    def sequences(self):
        n, o = self.arr(28)
        return sorted({struct.unpack_from("<H", self.d, o + i * 64)[0] for i in range(n)})

    def attachments(self):
        n, o = self.arr(240)
        out = []
        for i in range(n):
            ident, bone, _ = struct.unpack_from("<IHH", self.d, o + i * 40)
            out.append((ident, struct.unpack_from("<3f", self.d, o + i * 40 + 8)))
        return sorted(out)

    def pivots(self):
        n, o = self.arr(44)
        return [struct.unpack_from("<3f", self.d, o + i * 88 + 76) for i in range(n)]

    def textures(self):
        """(type, flags, name) of each texture; the name's empty where retail names it by TXID."""
        n, o = self.arr(80)
        out = []
        for i in range(n):
            kind, flags, ln, lo = struct.unpack_from("<4I", self.d, o + i * 16)
            name = self.d[lo:lo + ln].split(b"\0")[0].decode("latin-1") if ln else ""
            out.append((kind, flags, name))
        return out

    def views(self):
        return struct.unpack_from("<I", self.d, 68)[0]


# ---- index -------------------------------------------------------------------------------------------------------

def _list_archive(a):
    """{normalised name: (spelled name, size)} of one archive, sizes from its tables."""
    data = storm.SFILE_FIND_DATA()
    import ctypes
    find = storm.SFileFindFirstFile(a.handle, b"*", ctypes.byref(data), None)
    out = {}
    if not find:
        return out
    try:
        while True:
            name = data.cFileName.decode("latin-1")
            out[norm(name)] = (name, data.dwFileSize)
            if not storm.SFileFindNextFile(find, ctypes.byref(data)):
                break
    finally:
        storm.SFileFindClose(find)
    return out


def cmd_index():
    t = time.time()
    index = {"stock": {}, "reforged": {}, "atherion": {}, "archives": {}}
    for kind, chain in (("stock", stock_chain()), ("reforged", reforged_chain()), ("atherion", atherion_chain())):
        for p in chain:
            with storm.Archive(p) as a:
                listed = _list_archive(a)
            base = os.path.basename(p)
            index["archives"][base] = len(listed)
            for key, (name, size) in listed.items():
                index[kind].setdefault(key, (name, size, base))     # the first of a chain is the one read
            print("%-40s %7d" % (base, len(listed)), flush=True)
    save("index.pkl", index)
    print("stock %d, reforged %d, atherion %d, %.0f s" % (len(index["stock"]), len(index["reforged"]), len(index["atherion"]), time.time() - t))


# ---- walk --------------------------------------------------------------------------------------------------------

def _maps(files):
    import dbc
    t = dbc.Dbc(files.read_stock("DBFilesClient\\Map.dbc"))
    return {t.u32(i, 0): t.str(i, 1) for i in range(t.count)}


def _capital_zones(files):
    """{area: capital} for every area under a capital's zone (AreaTable: id, map, parent), from stock's table: Reforged's
    re-parents rows and the realm's is stock's."""
    import dbc
    t = dbc.Dbc(files.read_stock("DBFilesClient\\AreaTable.dbc"))
    parent = {t.u32(i, 0): t.u32(i, 2) for i in range(t.count)}
    out = {}
    for area in parent:
        a, n = area, 0
        while a and n < 8:
            if a in CAPITALS:
                out[area] = CAPITALS[a]
                break
            a, n = parent.get(a, 0), n + 1
    return out


def cmd_walk():
    """Reach every file from every map, stock's tiles and Reforged's, and count how much of each a player meets."""
    t0 = time.time()
    files = Files()
    index = load("index.pkl")
    maps = _maps(files)
    capitals = _capital_zones(files)
    uses = {}           # file -> {"tiles": n, "placed": n, "capitals": set, "maps": set, "via": set}

    def use(name, tile_key, placed, capital, mapname, via):
        u = uses.setdefault(name, {"tiles": 0, "placed": 0, "capitals": set(), "maps": set(), "via": set()})
        u["tiles"] += 1 if tile_key else 0
        u["placed"] += placed
        if capital:
            u["capitals"].update(capital)
        if mapname:
            u["maps"].add(mapname)
        if via:
            u["via"].add(via)

    tiles = {}
    wmos = {}       # root -> (placed, capitals, maps)
    models = {}
    for mid, directory in sorted(maps.items()):
        wdt = norm("World\\Maps\\%s\\%s.wdt" % (directory, directory))
        data = files.read_stock(wdt)
        if data is None:
            continue
        flagged = []
        wdt_wmos = []
        for tag, at, size in map_chunks(data):
            if tag == "MAIN":
                for i in range(size // 8):
                    if struct.unpack_from("<I", data, at + i * 8)[0] & 1:
                        flagged.append((i % 64, i // 64))       # row by y, column by x
            elif tag == "MWMO":
                wdt_wmos = list(strings(data[at:at + size]).values())
        for root in wdt_wmos:
            r = norm(root)
            w = wmos.setdefault(r, {"placed": 0, "capitals": set(), "maps": set()})
            w["placed"] += 1
            w["maps"].add(directory)
        for x, y in flagged:
            name = norm("World\\Maps\\%s\\%s_%d_%d.adt" % (directory, directory, x, y))
            for kind, reader in (("stock", files.read_stock), ("reforged", files.read_reforged)):
                data = reader(name)
                if data is None:
                    continue
                tile = adt_read(data)
                caps = {capitals[a] for a in tile["areas"].values() if a in capitals}
                # the terrain textures, a layer each
                for tex in tile["mtex"]:
                    use(norm(tex), name, 1, caps, directory, "tile")
                counted = {}
                for rec in tile["mddf"]:
                    if rec[0] < len(tile["model_names"]):
                        n = model_name(tile["model_names"][rec[0]])
                        counted[n] = counted.get(n, 0) + 1
                for n, c in counted.items():
                    use(n, name, c, caps, directory, "tile")
                    m = models.setdefault(n, {"placed": 0, "capitals": set(), "maps": set()})
                    m["placed"] += c
                    m["capitals"].update(caps)
                    m["maps"].add(directory)
                counted = {}
                for rec in tile["modf"]:
                    if rec[0] < len(tile["wmo_names"]):
                        n = norm(tile["wmo_names"][rec[0]])
                        counted[n] = counted.get(n, 0) + 1
                for n, c in counted.items():
                    w = wmos.setdefault(n, {"placed": 0, "capitals": set(), "maps": set()})
                    w["placed"] += c
                    w["capitals"].update(caps)
                    w["maps"].add(directory)
                tiles[(directory, x, y, kind)] = {"models": len(tile["mddf"]), "wmos": len(tile["modf"]), "caps": caps}
        print("%-32s %4d tiles, %6d files so far, %.0f s" % (directory, len(flagged), len(uses), time.time() - t0), flush=True)

    # what a game object shows, whatever the map: a world object all the same, but its placement is the realm's
    import dbc
    t = dbc.Dbc(files.read_stock("DBFilesClient\\GameObjectDisplayInfo.dbc"))
    for i in range(t.count):
        n = model_name(t.str(i, 1))
        if not n or n.startswith(OUT_OF_SCOPE):
            continue
        if n.endswith(".wmo"):
            w = wmos.setdefault(n, {"placed": 0, "capitals": set(), "maps": set()})
            w["placed"] += 1
            w["maps"].add("gameobject")
        else:
            m = models.setdefault(n, {"placed": 0, "capitals": set(), "maps": set()})
            m["placed"] += 1
            m["maps"].add("gameobject")
            use(n, None, 1, None, "gameobject", "gameobject")

    # map objects: the groups, the materials' textures, the doodads
    wmo_info = {}
    for root, w in sorted(wmos.items()):
        groups = 0
        for reader in (files.read_stock, files.read_reforged):
            data = reader(root)
            if data is None:
                continue
            r = wmo_root(data)
            groups = max(groups, len(r["mogi"]))
            for tex in set(wmo_textures(r)):
                use(norm(tex), None, w["placed"], w["capitals"], None, root)
            for at, name in r["modn"].items():
                n = model_name(name)
                placed = sum(1 for d in r["modd"] if d[0] == at)
                use(n, None, placed * w["placed"], w["capitals"], None, root)
                m = models.setdefault(n, {"placed": 0, "capitals": set(), "maps": set()})
                m["placed"] += placed * w["placed"]
                m["capitals"].update(w["capitals"])
                m["maps"].update(w["maps"])
            if r["mosb"]:
                use(model_name(r["mosb"]), None, 1, w["capitals"], None, root)
        stem = root[:-4]
        wmo_info[root] = {"placed": w["placed"], "capitals": sorted(w["capitals"]), "maps": sorted(w["maps"]), "groups": groups,
                          "group_files": ["%s_%03d.wmo" % (stem, i) for i in range(groups)]}
    print("%d map objects, %d models, %d named files, %.0f s" % (len(wmos), len(models), len(uses), time.time() - t0), flush=True)

    # models: their textures and skins, stock's and whichever stands
    model_info = {}
    for name, m in sorted(models.items()):
        names = set()
        for reader in (files.read_stock, files.read_reforged):
            data = reader(name)
            if data is None:
                continue
            try:
                md = Model(data)
                names.update(norm(tx[2]) for tx in md.textures() if tx[2])
                model_info.setdefault(name, {"retail_format": md.retail, "views": md.views()})
            except (ValueError, struct.error, IndexError):
                model_info.setdefault(name, {"retail_format": None, "views": 0})
        for tex in names:
            use(tex, None, m["placed"], m["capitals"], None, name)
        model_info.setdefault(name, {"retail_format": None, "views": 0})
        model_info[name].update({"placed": m["placed"], "capitals": sorted(m["capitals"]), "maps": sorted(m["maps"]), "textures": sorted(names)})
    save("walk.pkl", {"uses": uses, "wmos": wmo_info, "models": model_info, "tiles": tiles, "maps": maps})
    print("walk: %d files, %d map objects, %d models, %d tile reads, %.0f s" % (len(uses), len(wmo_info), len(model_info), len(tiles), time.time() - t0))
    files.close()


# ---- textures ----------------------------------------------------------------------------------------------------

LAYOUT_MIN = 0.70       # a texture's coarse picture against the file it replaces, correlation: under it the UV layout may differ
ALPHA_MIN = 0.70        # the same for its alpha
FLAT = 3.0              # under this deviation (of 255) a coarse picture is flat: compared by its mean, within FLAT_MEAN
FLAT_MEAN = 40.0
OPAQUE_AT = 250         # alpha at or over this reads as solid: DXT's and the mips' rounding
MASK_SHARE = 0.97       # alpha this much at its two ends is a cut-out, not a blend


# Rework: bytes differ for two reasons, a new picture or the old one saved again. A block compressor's noise is gone by the coarse
# picture: of the 2,956 retail textures with a stock file, 2,755 lie under 2 (of 255), then a thin tail to 45 where Blizzard
# repainted (Stormwind's mm_strmwnd_*). Under this at the same size it is the same picture, and the owner's rule asks a real upgrade.
REWORK_COARSE = 3.0
REWORK_ALPHA = 8.0


def blp_info(data):
    """A BLP's header as Engine/Source/BLPFile reads it; None where the client's loader refuses it (ValidateHeader)."""
    if len(data) < 148 or data[:4] != b"BLP2" or struct.unpack_from("<I", data, 4)[0] != 1:
        return None
    encoding, alpha_depth, pixel, has_mips = struct.unpack_from("<4B", data, 8)
    w, h = struct.unpack_from("<II", data, 12)
    offsets = struct.unpack_from("<16I", data, 20)
    sizes = struct.unpack_from("<16I", data, 84)
    mips = 0
    if has_mips & 0xF:
        while mips < 16 and sizes[mips]:
            mips += 1
    else:
        mips = 1 if sizes[0] else 0
    return {"encoding": encoding, "alpha_depth": alpha_depth, "pixel": pixel, "has_mips": has_mips & 0xF, "w": w, "h": h,
            "mips": mips, "offsets": offsets, "sizes": sizes}


def blp_format(info):
    if info["encoding"] == 1:
        return "PAL%d" % info["alpha_depth"]
    if info["encoding"] == 2:
        return {0: "DXT1", 1: "DXT3", 7: "DXT5"}.get(info["pixel"], "DXT?%d" % info["pixel"])
    if info["encoding"] == 3:
        return "BGRA"
    return "ENC%d" % info["encoding"]


def blp_memory(info):
    """Bytes the texture holds on the card, every level the file stores (the device's own format)."""
    fmt = blp_format(info)
    per = {"DXT1": 0.5, "DXT3": 1.0, "DXT5": 1.0}.get(fmt, 4.0)
    total = 0
    w, h = info["w"], info["h"]
    for _ in range(max(info["mips"], 1)):
        total += max((w + 3) // 4, 1) * max((h + 3) // 4, 1) * int(per * 16)
        w, h = max(w >> 1, 1), max(h >> 1, 1)
    return total


def _dxt_colors(np, c0, c1, four):
    """The four colours of each block, as the D3D11 specification's BC1 widens 5:6:5 by bit replication."""
    def expand(c):
        r = (c >> 11) & 31
        g = (c >> 5) & 63
        b = c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1).astype(np.int32)
    a, b = expand(c0), expand(c1)
    pal = np.zeros((len(c0), 4, 4), dtype=np.int32)
    pal[:, 0, :3], pal[:, 1, :3] = a, b
    pal[:, :, 3] = 255
    pal[:, 2, :3] = np.where(four[:, None], (2 * a + b + 1) // 3, (a + b) // 2)
    pal[:, 3, :3] = np.where(four[:, None], (a + 2 * b + 1) // 3, 0)
    pal[:, 3, 3] = np.where(four, 255, 0)
    return pal


def blp_decode(data, info, level=0):
    """One level as an RGBA array of rows, or None where it is cut short."""
    import numpy as np
    w, h = max(info["w"] >> level, 1), max(info["h"] >> level, 1)
    at, size = info["offsets"][level], info["sizes"][level]
    raw = data[at:at + size]
    enc, depth, pixel = info["encoding"], info["alpha_depth"], info["pixel"]
    if enc == 2:
        bw, bh = (w + 3) // 4, (h + 3) // 4
        stride = 8 if pixel == 0 else 16
        if len(raw) < bw * bh * stride:
            return None
        blocks = np.frombuffer(raw, dtype=np.uint8, count=bw * bh * stride).reshape(-1, stride)
        col = blocks[:, -8:]
        c0 = col[:, 0].astype(np.uint32) | (col[:, 1].astype(np.uint32) << 8)
        c1 = col[:, 2].astype(np.uint32) | (col[:, 3].astype(np.uint32) << 8)
        bits = col[:, 4].astype(np.uint32) | (col[:, 5].astype(np.uint32) << 8) | (col[:, 6].astype(np.uint32) << 16) | (col[:, 7].astype(np.uint32) << 24)
        idx = (bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
        pal = _dxt_colors(np, c0, c1, (c0 > c1) if pixel == 0 else np.ones(len(c0), dtype=bool))
        px = pal[np.arange(len(c0))[:, None], idx]
        if pixel == 1:      # DXT3: explicit 4 bits
            al = blocks[:, :8].astype(np.uint64)
            word = sum(al[:, i] << np.uint64(8 * i) for i in range(8))
            a4 = (word[:, None] >> (4 * np.arange(16, dtype=np.uint64))) & np.uint64(15)
            px[:, :, 3] = (a4 * np.uint64(17)).astype(np.int32)
        elif pixel == 7:    # DXT5: interpolated
            a0, a1 = blocks[:, 0].astype(np.int32), blocks[:, 1].astype(np.int32)
            table = np.zeros((len(a0), 8), dtype=np.int32)
            table[:, 0], table[:, 1] = a0, a1
            bigger = a0 > a1
            for i in range(1, 7):
                eight = ((7 - i) * a0 + i * a1 + 3) // 7
                six = ((5 - i) * a0 + i * a1 + 2) // 5 if i < 5 else (0 if i == 5 else 255)
                table[:, i + 1] = np.where(bigger, eight, six)
            al = blocks[:, 2:8].astype(np.uint64)
            word = sum(al[:, i] << np.uint64(8 * i) for i in range(6))
            ai = ((word[:, None] >> (3 * np.arange(16, dtype=np.uint64))) & np.uint64(7)).astype(np.int64)
            px[:, :, 3] = table[np.arange(len(a0))[:, None], ai]
        out = px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)[:h, :w]
        return out.astype(np.uint8)
    if enc == 3:
        if len(raw) < w * h * 4:
            return None
        bgra = np.frombuffer(raw, dtype=np.uint8, count=w * h * 4).reshape(h, w, 4)
        return bgra[:, :, [2, 1, 0, 3]].copy()
    if enc == 1:
        if len(raw) < w * h:
            return None
        pal = np.frombuffer(data, dtype=np.uint8, count=1024, offset=148).reshape(256, 4)
        ix = np.frombuffer(raw, dtype=np.uint8, count=w * h)
        out = pal[ix][:, [2, 1, 0, 3]].copy()
        rest = raw[w * h:]
        if depth == 8:
            out[:, 3] = np.frombuffer(rest, dtype=np.uint8, count=w * h)
        elif depth in (1, 4):
            packed = np.frombuffer(rest, dtype=np.uint8)
            if depth == 1:
                out[:, 3] = np.unpackbits(packed, bitorder="little")[:w * h] * 255
            else:
                out[:, 3] = np.stack([packed & 15, packed >> 4], 1).reshape(-1)[:w * h] * 17
        else:
            out[:, 3] = 255
        return out.reshape(h, w, 4)
    return None


def _shrink(a, size=64):
    """Box filter to at most `size` on the long side, keeping the aspect."""
    import numpy as np
    a = a.astype(np.float32)
    while max(a.shape[0], a.shape[1]) > size:
        h, w = a.shape[0], a.shape[1]
        if h > 1 and (h >= w):
            a = (a[:h // 2 * 2:2] + a[1:h // 2 * 2:2]) / 2
        if w > 1 and (w >= h):
            a = (a[:, :w // 2 * 2:2] + a[:, 1:w // 2 * 2:2]) / 2
    return a


def blp_measure(data):
    """What a texture truly holds, from its top level: bands of a Laplacian pyramid, its coarse picture and its alpha."""
    import numpy as np
    info = blp_info(data)
    if not info:
        return None
    m = {"w": info["w"], "h": info["h"], "format": blp_format(info), "mips": info["mips"], "alpha_depth": info["alpha_depth"],
         "memory": blp_memory(info), "encoding": info["encoding"], "pixel": info["pixel"], "bytes": len(data)}
    rgba = blp_decode(data, info, 0) if info["mips"] else None
    if rgba is None:
        m["cut"] = True
        return m
    m["cut"] = False
    lum = (rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114).astype(np.float32)
    # energy per octave, top first: what a level holds that the level above it does not
    bands = []
    cur = lum
    while min(cur.shape) >= 8 and len(bands) < 8:
        h, w = cur.shape[0] // 2 * 2, cur.shape[1] // 2 * 2
        cur = cur[:h, :w]
        low = (cur[:h:2, :w:2] + cur[1:h:2, :w:2] + cur[:h:2, 1:w:2] + cur[1:h:2, 1:w:2]) / 4
        up = np.repeat(np.repeat(low, 2, 0), 2, 1)
        bands.append(float(((cur - up) ** 2).mean()))
        cur = low
    m["bands"] = bands
    # the effective size: the top octaves empty against the octave under them were never painted (an upscale)
    eff = max(info["w"], info["h"])
    for k in range(len(bands) - 1):
        if bands[k] < 0.08 * bands[k + 1] or bands[k] < 0.02:
            eff //= 2
        else:
            break
    m["effective"] = max(eff, 1)
    m["hf"] = bands[0] if bands else 0.0
    m["coarse"] = _shrink(lum).astype(np.uint8)
    alpha = rgba[:, :, 3]
    solid = float((alpha >= OPAQUE_AT).mean())
    ends = float(((alpha >= OPAQUE_AT) | (alpha <= 5)).mean())
    if info["alpha_depth"] == 0 or solid >= 0.9999:
        m["alpha"] = "opaque"
    elif ends >= MASK_SHARE:
        m["alpha"] = "mask"
    else:
        m["alpha"] = "blend"
    m["alpha_solid"] = solid
    if m["alpha"] != "opaque":
        m["coarse_alpha"] = _shrink(alpha).astype(np.uint8)
    return m


def _picture_agrees(a, b, least):
    """Two coarse pictures of the same shape: correlation, or both flat at near the same value. (agrees, correlation)"""
    import numpy as np
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    if a.shape != b.shape:
        h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
        if a.shape[0] * b.shape[1] != a.shape[1] * b.shape[0]:
            return False, None
        a = _shrink(a, max(h, w))[:h, :w]
        b = _shrink(b, max(h, w))[:h, :w]
    sa, sb = float(a.std()), float(b.std())
    if sa < FLAT or sb < FLAT:
        return (sa < FLAT and sb < FLAT and abs(float(a.mean()) - float(b.mean())) <= FLAT_MEAN), None
    c = float(((a - a.mean()) * (b - b.mean())).mean() / (sa * sb))
    return c >= least, c


def picture_difference(a_bytes, b_bytes):
    """How far two files of one texture differ as pictures: same size or not, the RGB difference at full size and at the coarse
    picture (where a block compressor's noise has gone), and the same for alpha."""
    import numpy as np
    a, b = blp_info(a_bytes), blp_info(b_bytes)
    if not a or not b:
        return None
    out = {"same_size": (a["w"], a["h"]) == (b["w"], b["h"]), "top_bytes_equal": a_bytes[a["offsets"][0]:a["offsets"][0] + a["sizes"][0]] == b_bytes[b["offsets"][0]:b["offsets"][0] + b["sizes"][0]]}
    x, y = blp_decode(a_bytes, a, 0), blp_decode(b_bytes, b, 0)
    if x is None or y is None:
        return out
    cx, cy = _shrink(x[:, :, :3], 64), _shrink(y[:, :, :3], 64)
    if cx.shape == cy.shape:
        out["coarse_rmse"] = float(np.sqrt(((cx - cy) ** 2).mean()))
    if out["same_size"]:
        d = x.astype(np.int32) - y.astype(np.int32)
        out["rmse"] = float(np.sqrt((d[:, :, :3] ** 2).mean()))
        out["alpha_rmse"] = float(np.sqrt((d[:, :, 3] ** 2).mean()))
    return out


def texture_checks(ref, cand):
    """Why a texture cannot replace `ref`: an empty list when nothing can break."""
    why = []
    if cand is None:
        return ["not a BLP2 the loader reads"]
    if cand["encoding"] not in (1, 2, 3) or (cand["encoding"] == 2 and cand["pixel"] not in (0, 1, 7)):
        why.append("format %s the loader does not take" % cand["format"])
    if cand.get("cut"):
        why.append("top level cut short")
    if max(cand["w"], cand["h"]) > 4096:
        why.append("over the loader's 4096")
    if ref is None:
        return why
    if ref["w"] * cand["h"] != ref["h"] * cand["w"]:
        why.append("aspect %dx%d against %dx%d" % (cand["w"], cand["h"], ref["w"], ref["h"]))
    if ref["mips"] > 1 and cand["mips"] <= 1:
        why.append("no mips where the file it replaces has %d" % ref["mips"])
    if ref.get("alpha") and cand.get("alpha") and ref["alpha"] != cand["alpha"]:
        why.append("alpha %s against %s" % (cand["alpha"], ref["alpha"]))
    if (ref["alpha_depth"] == 0) != (cand["alpha_depth"] == 0):
        why.append("alpha depth %d against %d" % (cand["alpha_depth"], ref["alpha_depth"]))
    if "coarse" in ref and "coarse" in cand:
        ok, c = _picture_agrees(ref["coarse"], cand["coarse"], LAYOUT_MIN)
        if not ok:
            why.append("picture differs (correlation %s)" % ("%.2f" % c if c is not None else "flat"))
    if "coarse_alpha" in ref and "coarse_alpha" in cand:
        ok, c = _picture_agrees(ref["coarse_alpha"], cand["coarse_alpha"], ALPHA_MIN)
        if not ok:
            why.append("alpha shape differs (correlation %s)" % ("%.2f" % c if c is not None else "flat"))
    return why


# ---- retail's by the file's lineage ------------------------------------------------------------------------------

def in_scope(name):
    return not name.startswith(OUT_OF_SCOPE)


def _world_files(walk):
    """Every path the walk reached, by kind; a terrain texture's specular partner, which the same tile reads (MapArea.cpp)."""
    textures, models = set(), set()
    for name, use in walk["uses"].items():
        if not in_scope(name):
            continue
        if name.endswith(".blp"):
            textures.add(name)
            if "tile" in use["via"] and not name.endswith("_s.blp"):
                textures.add(name[:-4] + "_s.blp")
        elif name.endswith(".m2"):
            models.add(name)
    models.update(n for n in walk["models"] if in_scope(n))
    return sorted(textures), sorted(models)


def cmd_retail():
    """Each world file's FileDataID by the listfile's name; which the pinned build holds and with what content key."""
    import retail_cdn
    import retail_tact
    walk = load("walk.pkl")
    index = load("index.pkl")
    textures, models = _world_files(walk)
    wmos, groups = [], []
    for root, info in walk["wmos"].items():
        if in_scope(root):
            wmos.append(root)
            groups += info["group_files"]
    # map objects and models: also the files they name when a stock path is missing (the Reforged-only)
    names = set(textures) | set(models) | set(wmos) | set(groups)
    listfile = {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            key = norm(path)
            if key in names:
                listfile[key] = int(fid)
    build = retail_tact.Build()
    ckeys = build.ckeys(sorted(set(listfile.values())))
    print("%d world paths, %d named by the listfile, %d of those in build %s" % (len(names), len(listfile), sum(1 for v in listfile.values() if v in ckeys), retail_cdn.build()["version"]))
    files = Files()
    retail = {}
    t0 = time.time()
    fetch = []
    for i, name in enumerate(sorted(names)):
        row = {"fdid": listfile.get(name), "in_build": False, "same_stock": False, "same_current": False}
        fdid = row["fdid"]
        if fdid and fdid in ckeys:
            row["in_build"] = True
            key = ckeys[fdid]
            key = bytes(key)
            stock = files.read_stock(name) if name in index["stock"] else None
            row["same_stock"] = stock is not None and hashlib.md5(stock).digest() == key
            if not row["same_stock"]:
                fetch.append(fdid)
        retail[name] = row
        if i % 5000 == 0:
            print(i, len(names), "%.0f s" % (time.time() - t0), flush=True)
    save("retail.pkl", retail)
    for kind, group in (("textures", textures), ("models", models), ("map objects", wmos), ("groups", groups)):
        have = [n for n in group if retail[n]["in_build"]]
        same = [n for n in have if retail[n]["same_stock"]]
        print("%-12s %6d, retail holds %6d, of those the very bytes of stock %6d" % (kind, len(group), len(have), len(same)))
    print("to fetch: %d" % len(set(fetch)), flush=True)
    files.close()
    failed = retail_cdn.fetch(sorted(set(fetch)))
    print("fetched, %d failed" % len(failed))
    with open(_path("fetch_failed.json"), "w") as f:
        json.dump({str(k): v for k, v in failed.items()}, f, indent=0)


# ---- terrain -----------------------------------------------------------------------------------------------------

GROUND_LIMIT = 0.25     # yards: a unit stands on the realm's ground; past an ankle's height off the ground drawn, it shows
PLACE_LIMIT = 0.1       # yards a stock building or doodad may move before the realm's collision is somewhere else


def _height_grid(tile):
    """{(ix, iy): numpy array of 145 absolute heights}."""
    import numpy as np
    out = {}
    for key, h in tile["heights"].items():
        if h is not None:
            out[key] = h[0] + np.array(h[1], dtype=np.float32)
    return out


def tile_compare(stock, reforged):
    """What a tile of Reforged's changes against stock's: ground, holes, areas, placements, water."""
    import numpy as np
    row = {}
    a, b = _height_grid(stock), _height_grid(reforged)
    deltas = {}
    for key in a:
        if key in b:
            d = np.abs(a[key] - b[key])
            if d.max() > 0:
                deltas[key] = float(d.max())
    row["ground_max"] = max(deltas.values(), default=0.0)
    row["chunks_moved"] = sum(1 for v in deltas.values() if v > 0.05)
    row["chunks_over"] = sorted(k for k, v in deltas.items() if v > GROUND_LIMIT)
    row["chunk_deltas"] = deltas
    row["chunk_areas"] = dict(stock["areas"])
    row["holes"] = sorted(k for k in stock["holes"] if stock["holes"][k] != reforged["holes"].get(k))
    row["areas"] = sorted(k for k in stock["areas"] if stock["areas"][k] != reforged["areas"].get(k))
    wa, wb = dict(stock.get("old_water", {})), dict(reforged.get("old_water", {}))
    wa.update(stock.get("water", {}))
    wb.update(reforged.get("water", {}))
    row["water_converted"] = bool(stock.get("old_water")) != bool(reforged.get("old_water"))
    row["water_cells"] = sum(1 for k in set(wa) ^ set(wb))
    # old water's kinds are flags, not LiquidType rows: only a tile with one format on both sides can compare them
    row["water_type"] = 0 if row["water_converted"] else sum(1 for k in set(wa) & set(wb) if wa[k][0] != wb[k][0])
    row["water_level"] = max((abs(wa[k][1] - wb[k][1]) for k in set(wa) & set(wb)), default=0.0)
    row["textures"] = sorted({norm(x) for x in reforged["mtex"]} ^ {norm(x) for x in stock["mtex"]})

    def places(tile, list_name, names):
        out = {}
        for rec in tile[list_name]:
            n = tile[names][rec[0]] if rec[0] < len(tile[names]) else ""
            out.setdefault(rec[1], []).append((model_name(n), rec[2], rec[3], rec[4] if list_name == "mddf" else rec[8]))
        return out

    for list_name, names, label in (("mddf", "model_names", "doodads"), ("modf", "wmo_names", "wmos")):
        pa, pb = places(stock, list_name, names), places(reforged, list_name, names)
        moved, removed, renamed = [], [], []
        for uid, recs in pa.items():
            other = pb.get(uid)
            if not other:
                removed.append((recs[0][0], recs[0][1]))
                continue
            n0, p0, r0, s0 = recs[0]
            n1, p1, r1, s1 = other[0]
            dist = sum((x - y) ** 2 for x, y in zip(p0, p1)) ** 0.5
            if dist > PLACE_LIMIT or s0 != s1 or any(abs(x - y) > 0.5 for x, y in zip(r0, r1)):
                moved.append((n0, p0, p1, dist))
            if n0 != n1:
                renamed.append((n0, n1))
        row[label + "_stock"] = len(pa)
        row[label + "_now"] = len(pb)
        row[label + "_added"] = sum(1 for uid in pb if uid not in pa)
        row[label + "_moved"] = moved
        row[label + "_removed"] = removed
        row[label + "_renamed"] = renamed
    return row


def cmd_terrain():
    """Every tile of Reforged's against stock's; which stay Reforged's and which go back, and why."""
    index = load("index.pkl")
    walk = load("walk.pkl")
    files = Files()
    rows = {}
    for name in sorted(index["reforged"]):
        if not name.endswith(".adt") or name not in index["stock"]:
            continue
        rows[name] = tile_compare(adt_read(files.read_stock(name)), adt_read(files.read_reforged(name)))
    new = [n for n in index["reforged"] if n.endswith(".adt") and n not in index["stock"]]
    save("terrain.pkl", {"rows": rows, "new": sorted(new)})
    print("%d tiles override stock, %d new" % (len(rows), len(new)))
    print("%-44s %7s %6s %5s %5s %5s %s" % ("tile", "ground", "chunks", "holes", "wmo-", "wmo~", "doodads stock/now, removed, moved, added"))
    for name, r in sorted(rows.items(), key=lambda kv: -kv[1]["ground_max"]):
        print("%-44s %7.2f %6d %5d %5d %5d %d/%d %d %d %d" % (name.split(chr(92))[-1], r["ground_max"], r["chunks_moved"], len(r["holes"]),
              len(r["wmos_removed"]), len(r["wmos_moved"]), r["doodads_stock"], r["doodads_now"], len(r["doodads_removed"]), len(r["doodads_moved"]), r["doodads_added"]))
    files.close()


# ---- models ------------------------------------------------------------------------------------------------------

MODEL_EPS = 0.02        # yards: a model's bounds, collision and attachment points equal within this


def _close(a, b, eps=MODEL_EPS):
    return len(a) == len(b) and all(abs(x - y) <= eps for x, y in zip(a, b))


def model_checks(ref_bytes, cand_bytes):
    """Why a retail model cannot replace `ref`: an empty list when nothing can break, and the measure."""
    why = []
    try:
        cand = Model(cand_bytes)
    except (ValueError, struct.error, KeyError) as e:
        return ["unreadable: %s" % e], {}
    measure = {"version": cand.version, "views": cand.views()}
    try:
        measure["bounds"] = cand.bounds()
        if cand.retail and not cand.sfid:
            why.append("names no skin (SFID)")
        if cand.retail and cand.arr(80)[0] and not cand.txid and all(not t[2] and t[0] == 0 for t in cand.textures()):
            why.append("textures named nowhere (no TXID)")
        if ref_bytes is None:
            return why, measure
        ref = Model(ref_bytes)
        b0, r0 = ref.bounds()
        b1, r1 = cand.bounds()
        measure["ref_bounds"] = b0
        if not _close(b0, b1):
            why.append("bounds %s against %s" % (_fmt(b1), _fmt(b0)))
        if abs(r0 - r1) > MODEL_EPS:
            why.append("radius %.3f against %.3f" % (r1, r0))
        c0, cr0 = ref.coll_bounds()
        c1, cr1 = cand.coll_bounds()
        t0, v0 = ref.collision()
        t1, v1 = cand.collision()
        if (t0 or t1) and not _close(c0, c1):       # no mesh: the box means nothing, and retail's says so with +-1e7
            why.append("collision box %s against %s" % (_fmt(c1), _fmt(c0)))
        if len(t0) != len(t1) or len(v0) != len(v1):
            why.append("collision %d/%d triangles indices/verts against %d/%d" % (len(t1), len(v1) // 3, len(t0), len(v0) // 3))
        elif not _close(v0, v1) or t0 != t1:
            if _triangle_soup(t0, v0) != _triangle_soup(t1, v1):
                why.append("collision mesh differs")
        missing = sorted(set(ref.sequences()) - set(cand.sequences()))
        if missing:
            why.append("animations %s gone" % missing[:6])
        a0, a1 = ref.attachments(), cand.attachments()
        if [x[0] for x in a0] != [x[0] for x in a1]:
            why.append("attachments %s against %s" % ([x[0] for x in a1][:8], [x[0] for x in a0][:8]))
        elif any(not _close(x[1], y[1]) for x, y in zip(a0, a1)):
            why.append("attachment points moved")
        p0, p1 = ref.pivots(), cand.pivots()
        if p0 and p1 and not _close(p0[0], p1[0]):
            why.append("root pivot %s against %s" % (_fmt(p1[0]), _fmt(p0[0])))
        if len(p0) != len(p1):
            why.append("bones %d against %d" % (len(p1), len(p0)))
        elif any(not _close(x, y) for x, y in zip(p0, p1)):
            why.append("bone pivots moved")
        k0 = sorted(t[0] for t in ref.textures() if t[0])
        k1 = sorted(t[0] for t in cand.textures() if t[0])
        if k0 != k1:
            why.append("replaceable textures %s against %s" % (k1[:6], k0[:6]))
        measure["scale_ok"] = True
    except (struct.error, KeyError, IndexError) as e:
        why.append("unreadable: %s" % e)
    return why, measure


def _triangle_soup(indices, verts):
    tris = set()
    for i in range(0, len(indices) - 2, 3):
        tri = []
        for j in indices[i:i + 3]:
            tri.append((round(verts[j * 3], 1), round(verts[j * 3 + 1], 1), round(verts[j * 3 + 2], 1)))
        tris.add(tuple(sorted(tri)))
    return tris


def _fmt(values):
    return "(" + ",".join("%.2f" % v for v in values) + ")"


# ---- map objects -------------------------------------------------------------------------------------------------

WMO_EPS = 0.02          # yards: bounds, doodads, portals equal within this
SURFACE_LIMIT = 0.5     # yards: surface_gap's band: visible and collision surfaces truly agree at this cell (reach 0.5 to 0.87)
UNCOVERED = 0.005       # the share of a surface let off the limit: sampling's slack at seams


def group_triangles(g):
    """(triangles Nx3x3, MOPY flags, material) of a group, or empties."""
    import numpy as np
    if not g.get("movt") or not g.get("movi"):
        return np.zeros((0, 3, 3), dtype=np.float32), np.zeros(0, dtype=np.uint8), np.zeros(0, dtype=np.uint8)
    verts = np.frombuffer(g["movt"], dtype="<f4").reshape(-1, 3)
    idx = np.frombuffer(g["movi"], dtype="<u2")
    idx = idx[:len(idx) // 3 * 3]
    if len(idx) and idx.max() >= len(verts):
        return np.zeros((0, 3, 3), dtype=np.float32), np.zeros(0, dtype=np.uint8), np.zeros(0, dtype=np.uint8)
    tris = verts[idx].reshape(-1, 3, 3)
    mopy = np.frombuffer(g.get("mopy", b""), dtype=np.uint8)
    flags = mopy[0::2][:len(tris)]
    mats = mopy[1::2][:len(tris)]
    if len(flags) < len(tris):
        flags = np.pad(flags, (0, len(tris) - len(flags)))
        mats = np.pad(mats, (0, len(tris) - len(mats)), constant_values=255)
    return tris, flags, mats


def collidable(flags, mats):
    """What the realm's extractor keeps (vmap4_extractor/wmo.cpp, ConvertToVMAPGroupWmo)."""
    render = ((flags & 0x20) != 0) & ((flags & 0x04) == 0)
    return ((flags & 0x08) != 0) | render | (mats == 255)


def visible(flags, mats):
    return ((flags & 0x20) != 0) | (((flags & 0x08) == 0) & (mats != 255))


def canonical(tris):
    """Triangles as a set a different order cannot hide: each one's corners sorted, rounded to 0.02, the list sorted."""
    import numpy as np
    if not len(tris):
        return np.zeros((0, 9), dtype=np.int32)
    q = np.round(tris / 0.02).astype(np.int32)
    keys = q[:, :, 0].astype(np.int64) * 1000003 + q[:, :, 1].astype(np.int64) * 10007 + q[:, :, 2]
    order = np.argsort(keys, axis=1)
    s = np.take_along_axis(q, order[:, :, None], axis=1).reshape(-1, 9)
    return s[np.lexsort(s.T[::-1])]


def same_triangles(a, b, slack=1):
    """Equal as sets, within a step of rounding either side."""
    import numpy as np
    if len(a) != len(b):
        return False
    return bool(len(a) == 0 or np.abs(canonical(a) - canonical(b)).max() <= slack)


def _samples(tris, step=0.25, cap=40000):
    """Points on a surface: every corner and middle, then by area, from a fixed seed."""
    import numpy as np
    if not len(tris):
        return np.zeros((0, 3), dtype=np.float32)
    rng = np.random.default_rng(1)
    t = tris.astype(np.float64)
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
    want = np.minimum((area / (step * step)).astype(np.int64) + 1, 4000)
    total = int(want.sum())
    if total > cap:
        want = np.maximum((want * cap / total).astype(np.int64), 1)
    which = np.repeat(np.arange(len(t)), want)
    u = rng.random((len(which), 2))
    flip = u.sum(axis=1) > 1
    u[flip] = 1 - u[flip]
    p = t[which, 0] + (t[which, 1] - t[which, 0]) * u[:, :1] + (t[which, 2] - t[which, 0]) * u[:, 1:]
    return np.concatenate([p, t.reshape(-1, 3)]).astype(np.float32)


def _codes(p, cell):
    import numpy as np
    q = np.floor(p / cell).astype(np.int64) + (1 << 20)
    return (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]


def surface_gap(a, b):
    """How far a's surface runs from b's, in the band sampling can tell: the smallest cell at which all but UNCOVERED of a's
    points have b's within the neighbouring cells; 99.0 where they do not at 8 yards. (Neighbouring cells reach between one
    cell and 1.7 of it, so the band reads high, never low.)"""
    import numpy as np
    pa, pb = _samples(a), _samples(b)
    if not len(pa):
        return 0.0
    if not len(pb):
        return 99.0
    offsets = np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)], dtype=np.int64)
    for cell in (0.125, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0):
        have = np.unique(_codes(pb, cell))
        qa = np.floor(pa / cell).astype(np.int64) + (1 << 20)
        hit = np.zeros(len(pa), dtype=bool)
        for off in offsets:
            q = qa + off
            code = (q[:, 0] << 42) | (q[:, 1] << 21) | q[:, 2]
            hit |= np.isin(code, have)
        if 1 - hit.mean() <= UNCOVERED:
            return cell
    return 99.0


def wmo_compare(ref_root, ref_groups, cand_root, cand_groups):
    """Everything a map object's swap could move, against the file it replaces. A list of (check, detail)."""
    why = []
    h0, h1 = ref_root["mohd"], cand_root["mohd"]
    if h0[1] != h1[1]:
        why.append(("group count", "%d against %d" % (h1[1], h0[1])))
    if h0[2] != h1[2]:
        why.append(("portal count", "%d against %d" % (h1[2], h0[2])))
    if h0[6] != h1[6]:
        why.append(("doodad set count", "%d against %d" % (h1[6], h0[6])))
    if h0[8] != h1[8]:
        why.append(("WMOAreaTable id", "%d against %d" % (h1[8], h0[8])))
    if not _close(h0[9:15], h1[9:15], WMO_EPS):
        why.append(("bounds", "%s against %s" % (_fmt(h1[9:15]), _fmt(h0[9:15]))))
    if ref_root.get("portal_verts") and cand_root.get("portal_verts") and not _close(ref_root["portal_verts"], cand_root["portal_verts"], WMO_EPS):
        why.append(("portals", "corners moved"))
    if len(ref_root["mogi"]) == len(cand_root["mogi"]):
        for i, (a, b) in enumerate(zip(ref_root["mogi"], cand_root["mogi"])):
            if not _close(a[1], b[1], WMO_EPS):
                why.append(("group %d bounds" % i, "%s against %s" % (_fmt(b[1]), _fmt(a[1]))))
                break
    if [tuple(s[1:]) for s in ref_root["mods"]] != [tuple(s[1:]) for s in cand_root["mods"]]:
        why.append(("doodad sets", "ranges differ"))
    d0 = sorted((round(d[1][0], 1), round(d[1][1], 1), round(d[1][2], 1), round(d[3], 2)) for d in ref_root["modd"])
    d1 = sorted((round(d[1][0], 1), round(d[1][1], 1), round(d[1][2], 1), round(d[3], 2)) for d in cand_root["modd"])
    if len(d0) != len(d1):
        why.append(("doodads", "%d against %d" % (len(d1), len(d0))))
    elif d0 != d1:
        moved = sum(1 for a, b in zip(d0, d1) if not _close(a, b, 0.11))
        if moved:
            why.append(("doodads", "%d moved" % moved))
    counted = {"same": 0, "collision_same": 0, "agree": 0, "differ": 0}
    worst = 0.0
    if len(ref_groups) == len(cand_groups):
        for i, (a, b) in enumerate(zip(ref_groups, cand_groups)):
            if why:     # one failure keeps the file: the rest of its groups would only cost time
                break
            ta, fa, ma = group_triangles(a)
            tb, fb, mb = group_triangles(b)
            ca, cb = collidable(fa, ma), collidable(fb, mb)
            if a.get("movt") == b.get("movt") and a.get("movi") == b.get("movi") and bytes(fa.tobytes()) == bytes(fb.tobytes()):
                counted["same"] += 1
            elif same_triangles(ta, tb):
                if same_triangles(ta[ca], tb[cb]):
                    counted["same"] += 1
                else:
                    counted["collision_same"] += 0
                    counted["differ"] += 1
                    why.append(("group %d collision flags" % i, "%d collidable triangles against %d" % (int(cb.sum()), int(ca.sum()))))
            elif same_triangles(ta[ca], tb[cb]):
                counted["collision_same"] += 1
                gap = max(surface_gap(tb[visible(fb, mb)], ta[ca]), 0.0)
                worst = max(worst, gap)
                if gap > SURFACE_LIMIT:
                    counted["differ"] += 1
                    why.append(("group %d visible surface" % i, "runs %.2f from the collision" % gap))
            else:
                g1 = surface_gap(ta[ca], tb[cb])
                g2 = surface_gap(tb[cb], ta[ca])
                g3 = surface_gap(tb[visible(fb, mb)], ta[ca])
                gap = max(g1, g2, g3)
                worst = max(worst, gap)
                if gap <= SURFACE_LIMIT:
                    counted["agree"] += 1
                else:
                    counted["differ"] += 1
                    why.append(("group %d geometry" % i, "%d/%d triangles, surface gap %.2f" % (len(tb), len(ta), gap)))
            if bool(a.get("mliq")) != bool(b.get("mliq")) or len(a.get("mliq", b"")) != len(b.get("mliq", b"")):
                why.append(("group %d liquid" % i, "%d bytes against %d" % (len(b.get("mliq", b"")), len(a.get("mliq", b"")))))
            if a.get("uid") != b.get("uid"):
                why.append(("group %d area id" % i, "%s against %s" % (b.get("uid"), a.get("uid"))))
            if (a.get("flags", 0) ^ b.get("flags", 0)) & 0x2008:
                why.append(("group %d indoor/outdoor" % i, "flags %x against %x" % (b.get("flags", 0), a.get("flags", 0))))
            if a.get("bbox") and b.get("bbox") and not _close(a["bbox"], b["bbox"], WMO_EPS):
                why.append(("group %d own bounds" % i, "%s against %s" % (_fmt(b["bbox"]), _fmt(a["bbox"]))))
    return why, counted, worst


def vmo_read(path):
    """A realm's .vmo: its groups' triangle counts and vertex bounds (WorldModel::writeFile, GroupModel::writeToFile)."""
    with open(path, "rb") as f:
        d = f.read()
    out = []
    p = 8 + 4 + 4 + 4       # VMAP magic, WMOD, its size, RootWMOID
    if d[p:p + 4] != b"GMOD":
        return out
    count = struct.unpack_from("<I", d, p + 4)[0]
    p += 8
    for _ in range(count):
        flags, gid = struct.unpack_from("<II", d, p + 24)
        p += 32
        p += 8      # VERT, its size
        n = struct.unpack_from("<I", d, p)[0]
        p += 4 + 12 * n
        p += 8      # TRIM, its size
        t = struct.unpack_from("<I", d, p)[0]
        p += 4 + 12 * t
        p += 4      # MBIH
        p += 24
        tree = struct.unpack_from("<I", d, p)[0]
        p += 4 + 4 * tree
        objects = struct.unpack_from("<I", d, p)[0]
        p += 4 + 4 * objects
        p += 4      # LIQU
        size = struct.unpack_from("<I", d, p)[0]
        p += 4 + size
        out.append((gid, t, n))
    return out


# ---- the checks --------------------------------------------------------------------------------------------------

_worker = {}


def _worker_files():
    if "files" not in _worker:
        class Quick(Files):
            def __init__(self):
                self.stock = [storm.Archive(p) for p in stock_chain()]
                self.reforged = [storm.Archive(p) for p in reforged_chain()]
                self.atherion = []
                self.current = self.reforged + self.stock
        _worker["files"] = Quick()
    return _worker["files"]


def _retail_bytes(row, stock):
    import retail_cdn
    if row["same_stock"]:
        return stock
    p = retail_cdn.path(row["fdid"])
    if os.path.exists(p):
        with open(p, "rb") as f:
            return f.read()
    return None


def _texture_job(args):
    name, row = args
    files = _worker_files()
    stock = files.read_stock(name)
    reforged = files.read_reforged(name)
    out = {"name": name}
    try:
        out["stock"] = blp_measure(stock) if stock else None
        out["reforged"] = blp_measure(reforged) if reforged else None
        data = _retail_bytes(row, stock) if row and row["in_build"] else None
        out["retail"] = blp_measure(data) if data else None
        out["identical"] = bool(data) and data == reforged
        if data and stock and data != stock:
            out["rework"] = picture_difference(stock, data)
    except (ValueError, IndexError, struct.error) as e:
        out["error"] = str(e)
    return out


def _model_job(args):
    name, row = args
    files = _worker_files()
    stock = files.read_stock(name)
    reforged = files.read_reforged(name)
    out = {"name": name, "stock": bool(stock), "reforged": bool(reforged), "stock_reforged_equal": stock == reforged}
    try:
        if stock:
            out["stock_collision"] = len(Model(stock).collision()[0]) // 3
        if reforged and stock:
            out["reforged_why"], _ = model_checks(stock, reforged)
        data = _retail_bytes(row, stock) if row and row["in_build"] else None
        if data:
            out["why"], out["measure"] = model_checks(stock or reforged, data)
            if out["why"] and reforged and stock:
                # the file it would replace is Reforged's: the same size as that cannot break what stands
                out["why_reforged"], _ = model_checks(reforged, data)
            cand = Model(data)
            out["sfid"] = cand.sfid
            out["txid"] = cand.txid
    except (ValueError, IndexError, struct.error, KeyError) as e:
        out["error"] = str(e)
    return out


def _read_groups(reader, names):
    out = []
    for n in names:
        d = reader(n)
        out.append(wmo_group(d) if d else {})
    return out


def _retail_wmo(root_bytes, retail, stem, count, stock_reader):
    """A retail root's groups: by GFID where it names them, else by the listfile's names."""
    import retail_cdn
    root = wmo_root(root_bytes)
    n = len(root["mogi"])
    ids = root["gfid"][:n] if root["gfid"] else []
    out = []
    for i in range(n):
        name = "%s_%03d.wmo" % (stem, i)
        data = None
        fdid = ids[i] if i < len(ids) else (retail.get(name, {}).get("fdid"))
        if fdid:
            p = retail_cdn.path(fdid)
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
            elif retail.get(name, {}).get("fdid") == fdid and retail[name]["same_stock"]:
                data = stock_reader(name)
        out.append(wmo_group(data) if data else {})
    return root, out


def _wmo_job(args):
    name, row, group_rows = args
    import retail_cdn
    files = _worker_files()
    stem = name[:-4]
    out = {"name": name}
    try:
        stock = files.read_stock(name)
        reforged = files.read_reforged(name)
        n_stock = len(wmo_root(stock)["mogi"]) if stock else 0
        stock_root = wmo_root(stock) if stock else None
        stock_groups = _read_groups(files.read_stock, ["%s_%03d.wmo" % (stem, i) for i in range(n_stock)]) if stock else []
        out["stock"] = {"groups": n_stock, "triangles": sum(len(g.get("movi", b"")) // 6 for g in stock_groups)} if stock else None
        # what stands now, stock's root with Reforged's groups or the like
        names_now = ["%s_%03d.wmo" % (stem, i) for i in range(n_stock)]
        changed = reforged is not None or any(files.read_reforged(n) is not None for n in names_now)
        if stock and changed:
            now_bytes = reforged or stock
            now_root = wmo_root(now_bytes)
            now_names = ["%s_%03d.wmo" % (stem, i) for i in range(len(now_root["mogi"]))]
            now_groups = _read_groups(lambda n: files.read_reforged(n) or files.read_stock(n), now_names)
            why, counted, worst = wmo_compare(stock_root, stock_groups, now_root, now_groups)
            # whole surfaces, whatever the groups: the realm's against what a player sees and walks on
            import numpy as np
            sets = []
            for groups_ in (stock_groups, now_groups):
                coll, vis = [], []
                for g in groups_:
                    t, f, m = group_triangles(g)
                    if len(t):
                        coll.append(t[collidable(f, m)])
                        vis.append(t[visible(f, m)])
                sets.append((np.concatenate(coll) if coll else np.zeros((0, 3, 3), np.float32), np.concatenate(vis) if vis else np.zeros((0, 3, 3), np.float32)))
            gaps = {"realm_to_walk": surface_gap(sets[0][0], sets[1][0]), "walk_to_realm": surface_gap(sets[1][0], sets[0][0]), "seen_to_realm": surface_gap(sets[1][1], sets[0][0])}
            out["reforged"] = {"why": why, "counted": counted, "worst": worst, "gaps": gaps, "triangles": sum(len(g.get("movi", b"")) // 6 for g in now_groups)}
        elif reforged:
            out["reforged"] = {"why": [], "counted": {}, "worst": 0.0, "only": True}
        if row and row["in_build"]:
            p = retail_cdn.path(row["fdid"])
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
                retail = dict(group_rows)
                root, groups = _retail_wmo(data, retail, stem, n_stock, files.read_stock)
                out["retail_format"] = root["retail"]
                out["retail_gfid"] = root["gfid"]
                out["retail_modi"] = root["modi"]
                out["retail_momt"] = [(m[1], m[2], m[3], m[6], m[9]) for m in root["momt"]]
                out["retail_tris"] = sum(len(g.get("movi", b"")) // 6 for g in groups)
                # which doodad stands where, to compare by the file's lineage in choose
                out["retail_doodads"] = [(tuple(round(v, 1) for v in d[1]), root["modi"][d[0]] if d[0] < len(root["modi"]) else 0) for d in root["modd"]] if root["modi"] else None
                if stock_root:
                    out["stock_doodads"] = [(tuple(round(v, 1) for v in d[1]), model_name(stock_root["modn"].get(d[0], ""))) for d in stock_root["modd"]]
                missing = sum(1 for g in groups if not g)
                if missing:
                    out["why"] = [("group files", "%d not read" % missing)]
                    out["counted"], out["worst"] = {}, 0.0
                else:
                    ref_root, ref_groups = (stock_root, stock_groups) if stock else (wmo_root(reforged), _read_groups(files.read_reforged, ["%s_%03d.wmo" % (stem, i) for i in range(len(wmo_root(reforged)["mogi"]))]))
                    out["why"], out["counted"], out["worst"] = wmo_compare(ref_root, ref_groups, root, groups)
    except (ValueError, IndexError, struct.error, KeyError, TypeError) as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def _run(job, items, label, workers):
    import multiprocessing
    t0 = time.time()
    out = []
    with multiprocessing.Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(job, items, chunksize=8)):
            out.append(r)
            if i % 1000 == 0:
                print(label, i, len(items), "%.0f s" % (time.time() - t0), flush=True)
    return out


def cmd_check(which="all", workers="4"):
    """Measure every file and run every check."""
    workers = int(workers)
    walk = load("walk.pkl")
    retail = load("retail.pkl")
    textures, models = _world_files(walk)
    if which == "collision":
        import multiprocessing
        wmo = load("check_wmo.pkl")
        names = sorted(n for n, r in wmo.items() if r.get("reforged"))
        rows = []
        with multiprocessing.Pool(workers) as pool:
            for r in pool.imap_unordered(_collision_job, names):
                rows.append(r)
                print("%-48s %s" % (r["name"].split(chr(92))[-1], {k: round(v, 1) if isinstance(v, float) else v for k, v in r.items() if k in ("realm_floor_cells", "walk_floor_cells", "seen_floor_cells", "realm_wall_cells", "walk_wall_cells", "moved", "error")}), flush=True)
        save("check_collision.pkl", {r["name"]: r for r in rows})
        print("collision: %d" % len(rows), flush=True)
        return
    if which in ("all", "wmo"):
        import retail_cdn
        roots = [r for r in walk["wmos"] if in_scope(r)]
        # the groups retail's roots name: fetch those a listfile name did not bring
        need = set()
        for r in roots:
            row = retail.get(r)
            if row and row["in_build"]:
                p = retail_cdn.path(row["fdid"])
                if os.path.exists(p):
                    with open(p, "rb") as f:
                        need.update(wmo_root(f.read())["gfid"])
        same = {retail[n]["fdid"] for r in roots for n in walk["wmos"][r]["group_files"] if n in retail and retail[n]["same_stock"]}
        import retail_tact
        failed = retail_tact.fetch(sorted(need - same))
        print("group files fetched, %d failed" % len(failed), flush=True)
        items = []
        for r in roots:
            items.append((r, retail.get(r), [(n, retail[n]) for n in walk["wmos"][r]["group_files"] if n in retail]))
        rows = _run(_wmo_job, items, "wmo", workers)
        save("check_wmo.pkl", {r["name"]: r for r in rows})
        print("wmo: %d" % len(rows), flush=True)
    if which in ("all", "m2"):
        rows = _run(_model_job, [(n, retail.get(n)) for n in models], "m2", workers)
        save("check_m2.pkl", {r["name"]: r for r in rows})
        print("m2: %d" % len(rows), flush=True)
    if which in ("all", "blp"):
        named = [n for n in textures if any(v.endswith(".wmo") for v in walk["uses"].get(n, {}).get("via", ()))]
        rows = _run(_texture_job, [(n, retail.get(n)) for n in named], "blp", workers)
        save("check_blp.pkl", {r["name"]: r for r in rows})
        print("blp: %d" % len(rows), flush=True)


_vmo_cache = []


def _vmo_names(folder):
    if not _vmo_cache:
        _vmo_cache.extend(n for n in os.listdir(folder) if n.endswith(".vmo"))
    return _vmo_cache


# ---- what a player walks on and runs into ------------------------------------------------------------------------

WALKABLE = 0.64278764   # a floor by its normal's z: the client's own, Movement.cpp (CMovement_C), cos 50 degrees
FLOOR_CELLS = 1         # a floor has moved for a player where a square yard of it, a footprint, is mostly off by more than GROUND_LIMIT
WALL_CELLS = 2          # a wall where two cubic yards of it are, his height; both counts are a judgement, not a value from code


def client_walk(g):
    """The triangles a player's movement collides with, of a group: those the group's BSP names (MOBR) that CMovement_C's query does
    not ignore. GetFacetQueryFlags gives 0x100111, CMapObj::CreateWmoIgnoreFlags turns that into 0x84 (0x04 detail, 0x80 no collision)."""
    import numpy as np
    t, f, m = group_triangles(g)
    if not len(t):
        return t
    keep = np.zeros(len(t), dtype=bool)
    refs = np.frombuffer(g.get("mobr", b""), dtype="<u2")
    refs = refs[refs < len(t)]
    keep[refs] = True
    keep &= (f & 0x84) == 0
    return t[keep]


def _normals(tris):
    import numpy as np
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(n, axis=1)
    length[length == 0] = 1
    return n / length[:, None]


def split_surfaces(tris):
    """(floors, walls): by the client's walkable normal, facing either way for a floor it would stand on from above only."""
    import numpy as np
    if not len(tris):
        return tris, tris
    z = _normals(tris.astype(np.float64))[:, 2]
    return tris[z > WALKABLE], tris[(z <= WALKABLE) & (z >= -WALKABLE)]


def area_samples(tris, step=0.25, cap=60000):
    """Points on a surface, each with the area it stands for, from a fixed seed."""
    import numpy as np
    if not len(tris):
        return np.zeros((0, 3)), np.zeros(0)
    rng = np.random.default_rng(1)
    t = tris.astype(np.float64)
    area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
    live = area > 0
    t, area = t[live], area[live]
    want = np.maximum((area / (step * step)).astype(np.int64), 1)
    total = int(want.sum())
    if total > cap:
        want = np.maximum((want * cap / total).astype(np.int64), 1)
    which = np.repeat(np.arange(len(t)), want)
    u = rng.random((len(which), 2))
    flip = u.sum(axis=1) > 1
    u[flip] = 1 - u[flip]
    p = t[which, 0] + (t[which, 1] - t[which, 0]) * u[:, :1] + (t[which, 2] - t[which, 0]) * u[:, 1:]
    return p, (area / want)[which]


def vertical_gaps(points, floors, cell=2.0):
    """For each point the vertical distance to the nearest of these floors straight above or below it; inf where none."""
    import numpy as np
    gaps = np.full(len(points), np.inf)
    if not len(points) or not len(floors):
        return gaps
    keys = np.floor(points[:, :2] / cell).astype(np.int64)
    bins = {}
    order = np.lexsort((keys[:, 1], keys[:, 0]))
    sk = keys[order]
    edges = np.nonzero(np.any(sk[1:] != sk[:-1], axis=1))[0] + 1
    for chunk in np.split(order, edges):
        bins[(int(keys[chunk[0], 0]), int(keys[chunk[0], 1]))] = chunk
    t = floors.astype(np.float64)
    lo = np.floor(t[:, :, :2].min(axis=1) / cell).astype(np.int64)
    hi = np.floor(t[:, :, :2].max(axis=1) / cell).astype(np.int64)
    for i in range(len(t)):
        a, b, c = t[i]
        v0, v1 = b[:2] - a[:2], c[:2] - a[:2]
        den = v0[0] * v1[1] - v1[0] * v0[1]
        if abs(den) < 1e-9:
            continue
        for x in range(lo[i, 0], hi[i, 0] + 1):
            for y in range(lo[i, 1], hi[i, 1] + 1):
                idx = bins.get((x, y))
                if idx is None:
                    continue
                d = points[idx, :2] - a[:2]
                u = (d[:, 0] * v1[1] - v1[0] * d[:, 1]) / den
                v = (v0[0] * d[:, 1] - d[:, 0] * v0[1]) / den
                inside = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4)
                if inside.any():
                    z = a[2] + u[inside] * (b[2] - a[2]) + v[inside] * (c[2] - a[2])
                    hit = idx[inside]
                    gaps[hit] = np.minimum(gaps[hit], np.abs(z - points[hit, 2]))
    return gaps


def _point_triangle_distance(p, a, b, c):
    """Distances from points p to one triangle (Ericson's closest point, vectorised)."""
    import numpy as np
    ab, ac = b - a, c - a
    ap = p - a
    d1, d2 = ap @ ab, ap @ ac
    bp = p - b
    d3, d4 = bp @ ab, bp @ ac
    cp = p - c
    d5, d6 = cp @ ab, cp @ ac
    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4
    denom = va + vb + vc
    denom = np.where(denom == 0, 1e-12, denom)
    q = a + ab * (vb / denom)[:, None] + ac * (vc / denom)[:, None]
    def seg(cond, base, edge, w):
        nonlocal q
        with np.errstate(divide="ignore", invalid="ignore"):
            q = np.where(cond[:, None], base + edge * np.nan_to_num(w)[:, None], q)
    seg((vc <= 0) & (d1 >= 0) & (d3 <= 0), a, ab, d1 / (d1 - d3))
    seg((vb <= 0) & (d2 >= 0) & (d6 <= 0), a, ac, d2 / (d2 - d6))
    seg((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0), b, c - b, (d4 - d3) / ((d4 - d3) + (d5 - d6)))
    q = np.where(((d1 <= 0) & (d2 <= 0))[:, None], a, q)
    q = np.where(((d3 >= 0) & (d4 <= d3))[:, None], b, q)
    q = np.where(((d6 >= 0) & (d5 <= d6))[:, None], c, q)
    return np.linalg.norm(p - q, axis=1)


def covered_within(points, tris, reach, cell=2.0):
    """Which points have a triangle within `reach`, in space."""
    import numpy as np
    done = np.zeros(len(points), dtype=bool)
    if not len(points) or not len(tris):
        return done
    keys = np.floor(points / cell).astype(np.int64)
    bins = {}
    order = np.lexsort((keys[:, 2], keys[:, 1], keys[:, 0]))
    sk = keys[order]
    edges = np.nonzero(np.any(sk[1:] != sk[:-1], axis=1))[0] + 1
    for chunk in np.split(order, edges):
        bins[tuple(int(v) for v in keys[chunk[0]])] = chunk
    t = tris.astype(np.float64)
    lo = np.floor((t.min(axis=1) - reach) / cell).astype(np.int64)
    hi = np.floor((t.max(axis=1) + reach) / cell).astype(np.int64)
    for i in range(len(t)):
        for x in range(lo[i, 0], hi[i, 0] + 1):
            for y in range(lo[i, 1], hi[i, 1] + 1):
                for z in range(lo[i, 2], hi[i, 2] + 1):
                    idx = bins.get((x, y, z))
                    if idx is None:
                        continue
                    idx = idx[~done[idx]]
                    if not len(idx):
                        continue
                    d = _point_triangle_distance(points[idx], t[i, 0], t[i, 1], t[i, 2])
                    done[idx[d <= reach]] = True
    return done


def _cells_off(points, weights, off, dims):
    """Yard cells most of whose surface is off: scattered slivers along a rounded edge are no place a player stands."""
    import numpy as np
    if not len(points):
        return 0
    keys = np.floor(points[:, :dims]).astype(np.int64)
    _, inverse = np.unique(keys, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    total = np.bincount(inverse, weights)
    bad = np.bincount(inverse, weights * off)
    return int(((bad >= 0.5 * total) & (total >= 0.25)).sum())


def collision_moved(stock_groups, now_groups):
    """How far a map object of Reforged's moves what a player meets, against the realm's. Off means more than GROUND_LIMIT.
    realm_floor: the realm's floors with no walkable floor of Reforged's at that height. seen_floor: floors stock shows with nothing
    Reforged shows there. realm_wall: the realm's walls with nothing of Reforged's collision there. Each in square yards, and in yard
    cells mostly off. Those three say the realm's surface has left. walk_floor, walk_wall: Reforged's walkable floors and walls with
    none of the realm's by them, what it adds: listed, and decoration while the realm's own surfaces are still there. What only draws
    counts in none of them."""
    import numpy as np
    def gather(groups):
        realm, shown, walk, seen = [], [], [], []
        for g in groups:
            t, f, m = group_triangles(g)
            if len(t):
                realm.append(t[collidable(f, m)])
                shown.append(t[collidable(f, m) & ((f & 0x20) != 0)])
                walk.append(client_walk(g))
                seen.append(t[(f & 0x20) != 0])
        empty = np.zeros((0, 3, 3), np.float32)
        return [np.concatenate(x) if x else empty for x in (realm, shown, walk, seen)]
    realm, shown, _, _ = gather(stock_groups)
    _, _, walk, seen = gather(now_groups)
    realm_floor, realm_wall = split_surfaces(realm)
    walk_floor, walk_wall = split_surfaces(walk)
    shown_floor, _ = split_surfaces(shown)
    seen_floor, _ = split_surfaces(seen)
    out = {}

    def floor_row(name, a, b):
        p, w = area_samples(a)
        g = vertical_gaps(p, b)
        over = g > GROUND_LIMIT
        out[name] = float(w[over].sum())
        out[name + "_cells"] = _cells_off(p, w, over, 2)
        finite = g[over & np.isfinite(g)]
        out[name + "_max"] = float(finite.max()) if len(finite) else 0.0
        out[name + "_of"] = float(w.sum())

    def wall_row(name, a, b):
        p, w = area_samples(a)
        over = ~covered_within(p, b, GROUND_LIMIT)
        out[name] = float(w[over].sum())
        out[name + "_cells"] = _cells_off(p, w, over, 3)
        out[name + "_of"] = float(w.sum())

    floor_row("realm_floor", realm_floor, walk_floor)
    floor_row("walk_floor", walk_floor, realm_floor)
    floor_row("seen_floor", shown_floor, seen_floor)
    wall_row("realm_wall", realm_wall, walk)
    wall_row("walk_wall", walk_wall, realm)
    out["moved"] = bool(out["realm_floor_cells"] >= FLOOR_CELLS or out["seen_floor_cells"] >= FLOOR_CELLS or out["realm_wall_cells"] >= WALL_CELLS)
    out["tris_walk"] = len(walk)
    out["tris_realm"] = len(realm)
    return out


def _collision_job(name):
    files = _worker_files()
    stem = name[:-4]
    out = {"name": name}
    try:
        stock = files.read_stock(name)
        if not stock:
            return out
        n_stock = len(wmo_root(stock)["mogi"])
        stock_groups = _read_groups(files.read_stock, ["%s_%03d.wmo" % (stem, i) for i in range(n_stock)])
        now = files.read_reforged(name) or stock
        now_names = ["%s_%03d.wmo" % (stem, i) for i in range(len(wmo_root(now)["mogi"]))]
        now_groups = _read_groups(lambda n: files.read_reforged(n) or files.read_stock(n), now_names)
        t = time.time()
        out.update(collision_moved(stock_groups, now_groups))
        out["seconds"] = time.time() - t
    except (ValueError, IndexError, struct.error, KeyError, TypeError) as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
    return out


def cmd_vmaps():
    """Are the realm's collision files stock's? Every map object Reforged's files touch: its triangle count in server/vmaps
    against the count the realm's extractor keeps from stock's files and from Reforged's."""
    files = Files()
    walk = load("walk.pkl")
    index = load("index.pkl")
    touched = {n for n in index["reforged"] if n.endswith(".wmo")}
    roots = [r for r in walk["wmos"] if r in touched or any(g in touched for g in walk["wmos"][r]["group_files"])]
    folder = os.path.join(SERVER, "vmaps")
    same_stock, same_now, neither, absent = [], [], [], []

    def kept(root, reader):
        data = reader(root)
        if not data:
            return None
        total = 0
        r = wmo_root(data)
        for i in range(len(r["mogi"])):
            g = reader("%s_%03d.wmo" % (root[:-4], i))
            if g:
                t, f, m = group_triangles(wmo_group(g))
                total += int(collidable(f, m).sum())
        return total

    for root in roots:
        plain = root.split(chr(92))[-1] + ".vmo"
        found = next((n for n in _vmo_names(folder) if n.lower() == plain), None)
        if not found:
            absent.append(root)
            continue
        try:
            tris = sum(g[1] for g in vmo_read(os.path.join(folder, found)))
        except struct.error:
            absent.append(root)
            continue
        stock = kept(root, files.read_stock)
        now = kept(root, lambda n: files.read_reforged(n) or files.read_stock(n))
        if tris == stock:
            same_stock.append(root)
        elif tris == now:
            same_now.append(root)
        else:
            neither.append((root, tris, stock, now))
    print("%d map objects Reforged touches: vmaps' triangles equal stock's %d, Reforged's %d, neither %d, no vmo %d" % (len(roots), len(same_stock), len(same_now), len(neither), len(absent)))
    print(neither[:12])
    save("vmaps.pkl", {"stock": same_stock, "reforged": same_now, "neither": neither, "absent": absent})
    files.close()


# ---- the choice --------------------------------------------------------------------------------------------------

def tile_defects(row, m2_collision):
    """Why a player meets a defect on Reforged's tile: its ground, its holes, a building or a solid doodad not where the realm
    has them, its water. Empty where nothing a player stands on or against has moved."""
    why = []
    if row["ground_max"] > GROUND_LIMIT:
        why.append("ground moved %.2f yd on %d chunks" % (row["ground_max"], len(row["chunks_over"])))
    if row["holes"]:
        why.append("holes changed on %d chunks" % len(row["holes"]))
    moved = [m for m in row["wmos_moved"] if m[3] > GROUND_LIMIT]
    if moved:
        why.append("%d map objects moved, up to %.2f yd" % (len(moved), max(m[3] for m in moved)))
    if row["wmos_removed"]:
        why.append("%d map objects gone" % len(row["wmos_removed"]))
    if row["wmos_added"]:
        why.append("%d map objects added" % row["wmos_added"])
    solid = [m for m in row["doodads_moved"] if m[3] > GROUND_LIMIT and m2_collision.get(m[0], 0)]
    if solid:
        why.append("%d solid doodads moved, up to %.2f yd" % (len(solid), max(m[3] for m in solid)))
    gone = [m for m in row["doodads_removed"] if m2_collision.get(m[0], 0)]
    if gone:
        why.append("%d solid doodads gone" % len(gone))
    if row["water_level"] > GROUND_LIMIT:
        why.append("water level moved %.2f yd" % row["water_level"])
    if row["water_cells"] or row["water_type"]:
        why.append("water on %d cells added or gone, %d other liquid" % (row["water_cells"], row["water_type"]))
    return why


def _materials_differ(stock_root, retail_row, retail):
    """Blizzard's materials against stock's, by the texture's lineage: (differ, what)."""
    momt = retail_row.get("retail_momt", [])
    if not stock_root:
        return False, ""
    stock = stock_root["momt"]
    if len(stock) != len(momt):
        return True, "%d materials against %d" % (len(momt), len(stock))
    names = stock_root["motx"]
    shaders, textures = 0, 0
    for a, b in zip(stock, momt):
        if a[1] != b[0] or a[2] != b[1]:
            shaders += 1
        for at, got in ((3, b[2]), (6, b[3])):
            name = names.get(a[at])
            want = retail.get(norm(name), {}).get("fdid") if name else 0
            if (want or 0) != (got or 0):
                textures += 1
    if shaders or textures:
        return True, "%d shaders or blends, %d textures" % (shaders, textures)
    return False, ""


def _m(m):
    """What the page lists of a measure; the coarse pictures stay in the check's file."""
    if not m:
        return None
    return {k: m.get(k) for k in ("w", "h", "format", "mips", "alpha", "alpha_depth", "effective", "hf", "memory", "bytes")}


def _same_uvs(files, name):
    """Do Reforged's groups of this map object map textures as stock's do? Then what it draws is stock's layout."""
    stock = files.read_stock(name)
    now = files.read_reforged(name) or stock
    if not stock or not now:
        return False
    count = len(wmo_root(stock)["mogi"])
    if len(wmo_root(now)["mogi"]) != count:
        return False
    for i in range(count):
        g = "%s_%03d.wmo" % (name[:-4], i)
        a, b = files.read_stock(g), files.read_reforged(g) or files.read_stock(g)
        if not a or not b or wmo_group(a).get("motv") != wmo_group(b).get("motv"):
            return False
    return True


def cmd_choose():
    walk = load("walk.pkl")
    retail = load("retail.pkl")
    index = load("index.pkl")
    wmo = load("check_wmo.pkl")
    m2 = load("check_m2.pkl")
    blp = load("check_blp.pkl")
    terrain = load("terrain.pkl")
    collision = load("check_collision.pkl")
    files = Files()
    choices = {}

    def put(name, kind, choice, reason, **extra):
        choices[name] = dict(kind=kind, choice=choice, reason=reason, **extra)

    m2_collision = {n: r.get("stock_collision", 0) for n, r in m2.items()}
    # tiles
    for name, row in terrain["rows"].items():
        why = tile_defects(row, m2_collision)
        small = "ground within %.2f yd" % row["ground_max"]
        put(name, "tile", "stock" if why else "reforged", "; ".join(why) if why else "nothing moved a player meets: " + small,
            ground=row["ground_max"], chunks=len(row["chunks_over"]), doodads_added=row["doodads_added"], wmos_added=row["wmos_added"])
    # a tile that stays beside one gone back: its border must meet stock's, or the ground cracks along the seam
    changed = True
    while changed:
        changed = False
        for name, row in terrain["rows"].items():
            if choices[name]["choice"] != "reforged":
                continue
            stem, x, y = name[:-4].rsplit("_", 2)
            x, y = int(x), int(y)
            for (ix, iy), delta in row["chunk_deltas"].items():
                if delta <= 0.01:
                    continue
                for edge, nx, ny in ((ix == 0, x - 1, y), (ix == 15, x + 1, y), (iy == 0, x, y - 1), (iy == 15, x, y + 1)):
                    other = "%s_%d_%d.adt" % (stem, nx, ny)
                    if edge and choices.get(other, {}).get("choice") == "stock":
                        choices[name]["choice"] = "stock"
                        choices[name]["reason"] = "its border moved %.2f yd against %s, gone back: the ground would crack" % (delta, other.split(chr(92))[-1])
                        changed = True
    for name in terrain["new"]:
        put(name, "tile", "reforged", "inert: no WDT of stock flags it")
    # A capital by the tile's ground misses those over another zone's (Ironforge, Undercity, Dalaran): by the areas a map object's own
    # groups name too (WMOAreaTable: WMOID 1, AreaTableID 10), the table the client asks.
    import dbc
    capitals = _capital_zones(files)
    area_table = dbc.Dbc(files.read_stock("DBFilesClient\\WMOAreaTable.dbc"))
    wmo_capitals = {}
    for i in range(area_table.count):
        cap = capitals.get(area_table.u32(i, 10))
        if cap:
            wmo_capitals.setdefault(area_table.u32(i, 1), set()).add(cap)
    # map objects
    for name, row in wmo.items():
        info = dict(walk["wmos"][name])
        stock_head = files.read_stock(name)
        if stock_head:
            info["capitals"] = sorted(set(info["capitals"]) | wmo_capitals.get(wmo_root(stock_head)["mohd"][8], set()))
        rf = row.get("reforged")
        stands = "reforged" if rf else "stock"
        stock_bytes = files.read_stock(name)
        stock_root = wmo_root(stock_bytes) if stock_bytes else None
        extra = {"capitals": info["capitals"], "placed": info["placed"], "groups": info["groups"], "why": row.get("why", []), "reforged_why": rf["why"] if rf else [],
                 "gaps": rf.get("gaps") if rf else None, "collision": collision.get(name), "tris": (row.get("stock") or {}).get("triangles"), "tris_now": rf.get("triangles") if rf else None, "tris_retail": row.get("retail_tris")}
        reforged_agrees = True
        if rf and name in collision and "moved" in collision[name]:
            reforged_agrees = not collision[name]["moved"]
        if "error" in row:
            put(name, "wmo", "stock" if rf and not reforged_agrees else stands, "read failed: " + row["error"], bring_stock=bool(rf and not reforged_agrees), **extra)
            continue
        reason = None
        if "why" not in row:
            reason = "retail has no such file"
        elif row["why"]:
            reason = "retail fails: " + "; ".join("%s %s" % w for w in row["why"][:6])
        else:
            bad = []
            if row.get("retail_doodads") is not None and row.get("stock_doodads") is not None:
                by_place = {}
                for place, model in row["stock_doodads"]:
                    by_place.setdefault(place, set()).add(retail.get(model, {}).get("fdid"))
                for place, fdid in row["retail_doodads"]:
                    if fdid not in by_place.get(place, ()):
                        bad.append(place)
            passing = {retail[n]["fdid"] for n, r in m2.items() if n in retail and retail[n]["fdid"] and "why" in r and (not r["why"] or r.get("why_reforged") == [])}
            failing = [f for f in set(row.get("retail_modi") or ()) if f and f not in passing]
            differ, what = _materials_differ(stock_root, row, retail)
            if bad:
                reason = "retail fails: %d doodads are other models" % len(bad)
            elif failing:
                reason = "retail fails: %d of its doodads fail their own checks" % len(failing)
            elif not differ:
                reason = "retail's geometry, doodads and materials are stock's: no rework, its textures go by path"
            else:
                put(name, "wmo", "retail", "reworked materials (%s), geometry and doodads equal" % what, gfid=row["retail_gfid"], modi=row.get("retail_modi"), momt=row.get("retail_momt"), **extra)
                continue
        if rf and not reforged_agrees:
            m = collision[name]
            put(name, "wmo", "stock", "Reforged's moves what a player meets: floor cells %d, seen floor cells %d, wall cells %d; %s" % (m["realm_floor_cells"], m["seen_floor_cells"], m["realm_wall_cells"], reason), bring_stock=True, **extra)
        else:
            put(name, "wmo", stands, (("Reforged's stays: the realm's floors and walls are still there; " if rf else "") + reason), **extra)
    # the textures map objects name
    pairs = {"identical": 0, "recoded": 0, "reworked": 0, "back": 0, "unnamed": 0, "both": 0}
    # Who names a texture once the map objects are chosen. A texture of Reforged's that left stock's picture was drawn on Reforged's
    # own geometry or, where it replaced nothing else, on stock's and seen to work by them: a map object going back to stock's
    # geometry cannot keep it, an untouched one can.
    named, back_to_stock, on_reforged = set(), set(), set()
    texture_capitals = {}
    for name, c in list(choices.items()):
        if c["kind"] != "wmo" or c["choice"] == "retail":
            continue
        data = files.read_reforged(name) if c["choice"] == "reforged" else files.read_stock(name)
        data = data or files.read_stock(name) or files.read_reforged(name)
        if not data:
            continue
        texts = {norm(t) for t in wmo_textures(wmo_root(data))}
        named |= texts
        for t in texts:
            texture_capitals.setdefault(t, set()).update(c["capitals"])
        if c["choice"] == "stock" and wmo[name].get("reforged"):
            back_to_stock |= texts
        if c["choice"] == "reforged" and not _same_uvs(files, name):
            on_reforged |= texts
    # Reforged's models that stand (retail's fails its checks): what they name is drawn on their own UVs (retail_ground_assets owns them)
    reforged_models = {}
    for n, r in m2.items():
        if r.get("reforged") and not r.get("stock_reforged_equal") and "why" in r and r["why"] and r.get("why_reforged") != []:
            for t in walk["models"].get(n, {}).get("textures", ()):
                reforged_models.setdefault(t, []).append(n)

    def fall_back(name, row, stands, extra):
        """What a texture does when retail's is not taken: stands, unless a map object goes back to stock under a Reforged's that left stock."""
        if stands == "reforged" and name in back_to_stock and row.get("stock") and texture_checks(row["stock"], row["reforged"]):
            if name in on_reforged:
                pairs["both"] += 1
                return stands, "UNVERIFIED: a map object going back and one of Reforged's staying both name it"
            pairs["back"] += 1
            why = "; ".join(texture_checks(row["stock"], row["reforged"]))
            shared = reforged_models.get(name)
            return "stock", "a map object goes back to stock's geometry under a Reforged's that left stock's picture (%s)%s" % (why, "; also on %d of Reforged's models that stand" % len(shared) if shared else "")
        return stands, None

    def leave(name, row, stands, reason, extra):
        choice, why = fall_back(name, row, stands, extra)
        put(name, "texture", choice, reason + ("; " + why if why else ""), bring_stock=bool(why) and choice == "stock", **extra)

    for name, row in blp.items():
        use = walk["uses"].get(name, {})
        extra = {"capitals": sorted(set(use.get("capitals", ())) | texture_capitals.get(name, set())), "placed": use.get("placed", 0), "stock": _m(row.get("stock")), "reforged": _m(row.get("reforged")), "retail": _m(row.get("retail"))}
        stands = "reforged" if row.get("reforged") else "stock"
        if name not in named:
            pairs["unnamed"] += 1
            put(name, "texture", stands, "only Reforged's map objects named it, and they go back: not loaded", **extra)
            continue
        if name in index["atherion"]:
            put(name, "texture", "ours", "already in " + index["atherion"][name][2], **extra)
            continue
        if "error" in row:
            put(name, "texture", stands, "read failed: " + row["error"], **extra)
            continue
        r = retail.get(name) or {}
        if not row.get("retail"):
            leave(name, row, stands, "retail has no such file", extra)
            continue
        if r.get("same_stock"):
            pairs["identical"] += 1
            leave(name, row, stands, "retail's is stock's very bytes: no rework", extra)
            continue
        if row.get("identical"):
            leave(name, row, "reforged", "Reforged's is retail's very bytes", extra)
            continue
        rework = row.get("rework")
        if rework and rework.get("same_size") and rework.get("coarse_rmse", 99) < REWORK_COARSE and rework.get("alpha_rmse", 99) < REWORK_ALPHA:
            pairs["recoded"] += 1
            leave(name, row, stands, "retail's is stock's picture at stock's size, saved again (%.2f off at the coarse picture): no rework" % rework["coarse_rmse"], extra)
            continue
        why = texture_checks(row.get("stock") or row.get("reforged"), row["retail"])
        if why and row.get("stock") and row.get("reforged") and name not in back_to_stock and not texture_checks(row["reforged"], row["retail"]):
            why = []
        if not why and row.get("reforged") and name in on_reforged and texture_checks(row["reforged"], row["retail"]):
            why = ["a map object of Reforged's staying draws it on its own UVs: " + "; ".join(texture_checks(row["reforged"], row["retail"]))]
        if why:
            leave(name, row, stands, "retail fails: " + "; ".join(why), extra)
        else:
            pairs["reworked"] += 1
            put(name, "texture", "retail", "reworked by Blizzard, every check passes", **extra)
    save("choices.pkl", choices)
    summary = {}
    for name, c in choices.items():
        key = (c["kind"], c["choice"])
        summary[key] = summary.get(key, 0) + 1
    for key, n in sorted(summary.items()):
        print("%-8s %-9s %6d" % (key[0], key[1], n))
    print("textures: retail-reworked swaps %d; stock's very bytes left to what stands %d; stock's picture saved again left to what stands %d" % (pairs["reworked"], pairs["identical"], pairs["recoded"]))
    print("textures back to stock under a map object gone back %d; named by nothing loaded %d; both a gone and a staying map object name %d" % (pairs["back"], pairs["unnamed"], pairs["both"]))
    files.close()


# ---- the archives ------------------------------------------------------------------------------------------------

MAX_ARCHIVE = 1900 * 1024 * 1024    # as the pipeline's other split archives: an MPQ v2 stays well under 2 GiB


def _write_split(stem, files, folder):
    """Archives named <stem>-1.MPQ and so on, each under MAX_ARCHIVE, or <stem>.MPQ when one is enough. Written beside their
    place and moved in, so a client holding the old one loses nothing but the swap."""
    parts, part, size = [], [], 0
    for name, data in sorted(files):
        if part and size + len(data) > MAX_ARCHIVE:
            parts.append(part)
            part, size = [], 0
        part.append((name, data))
        size += len(data)
    if part:
        parts.append(part)
    written = []
    for i, chunk in enumerate(parts):
        target = os.path.join(folder, "%s%s.MPQ" % (stem, "" if len(parts) == 1 else "-%d" % (i + 1)))
        temp = target + ".new"
        storm.write_archive(temp, chunk)
        os.replace(temp, target)
        written.append((target, chunk))
        print("%s: %d files, %.1f MiB of file bytes, %.1f MiB on disk" % (os.path.basename(target), len(chunk), sum(len(d) for _, d in chunk) / 1048576.0, os.path.getsize(target) / 1048576.0), flush=True)
    return written


def _retail_file(fdid):
    import retail_cdn
    with open(retail_cdn.path(fdid), "rb") as f:
        return f.read()


def _wmo_closure(fdids):
    """The files a retail map object brings, each at FileData\\\\<id>.<ext>, and those the CDN refused."""
    import retail_files
    closure = retail_files.Closure()
    for fdid in fdids:
        closure.add(fdid, "wmo")
    failed = closure.fetch()
    return closure, failed


def cmd_pack(folder=None):
    """Every file chosen, Blizzard's or stock's bytes unchanged, read back and compared after it is written. Into Data/Atherion, or a
    test folder given."""
    folder = folder or os.path.join(GAME_DATA, "Atherion")
    import retail_files
    choices = load("choices.pkl")
    retail = load("retail.pkl")
    walk = load("walk.pkl")
    files = Files()
    textures = [(n, _retail_file(retail[n]["fdid"])) for n, c in choices.items() if c["kind"] == "texture" and c["choice"] == "retail"]
    textures += [(n, files.read_stock(n)) for n, c in choices.items() if c["kind"] == "texture" and c.get("bring_stock")]
    tiles = [(n, files.read_stock(n)) for n, c in choices.items() if c["kind"] == "tile" and c["choice"] == "stock"]
    stock_wmo = []
    for n, c in choices.items():
        if c["kind"] == "wmo" and c.get("bring_stock"):
            root = files.read_stock(n)
            if root is None:
                continue
            stock_wmo.append((n, root))
            for i in range(len(wmo_root(root)["mogi"])):
                g = "%s_%03d.wmo" % (n[:-4], i)
                d = files.read_stock(g)
                if d is not None:
                    stock_wmo.append((g, d))
    retail_roots = [n for n, c in choices.items() if c["kind"] == "wmo" and c["choice"] == "retail"]
    closure, failed = _wmo_closure([retail[n]["fdid"] for n in retail_roots])
    if failed:
        print("REFUSED", failed)
    retail_wmo = [(n, _retail_file(retail[n]["fdid"])) for n in retail_roots]
    for fdid, ext in sorted(closure.files.items()):
        cached = retail_files.source(fdid, ext)
        if cached:
            with open(cached, "rb") as f:
                retail_wmo.append((retail_files.name(fdid, ext), f.read()))
    # nothing of a pack may pass for what it is not: a BLP the loader reads, or the map object stays out of the list above
    bad = [n for n, d in textures if not blp_info(d)]
    if bad:
        raise SystemExit("not BLP2: %s" % bad[:5])
    written = []
    if textures:
        written += _write_split(PACK_PREFIX + "textures", textures, folder)
    if stock_wmo or tiles:
        written += _write_split(PACK_PREFIX + "stock", tiles + stock_wmo, folder)
    if retail_wmo:
        written += _write_split(PACK_PREFIX + "wmo", retail_wmo, folder)
    # read back: each file from the archive, byte for byte
    wrong = 0
    for target, chunk in written:
        with storm.Archive(target) as a:
            for name, data in chunk:
                if a.read(name) != data:
                    wrong += 1
                    print("WRONG", target, name)
    print("read back %d files, %d wrong" % (sum(len(c) for _, c in written), wrong))
    files.close()
    return 1 if wrong else 0


def _world_xy(name, ix, iy):
    """A chunk's north-west corner in the realm's coordinates (ADT: 533.33 yards a tile, 33.33 a chunk)."""
    stem, x, y = name[:-4].rsplit("_", 2)
    tile = 1600.0 / 3
    chunk = tile / 16
    return (32 - int(y)) * tile - iy * chunk, (32 - int(x)) * tile - ix * chunk


def _table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def _size(m):
    return "%dx%d %s %d" % (m["w"], m["h"], m["format"], m["mips"]) if m else "none"


def cmd_report():
    """The generated tables of the page, between its markers."""
    import dbc
    choices = load("choices.pkl")
    terrain = load("terrain.pkl")
    vmaps = load("vmaps.pkl")
    blp = load("check_blp.pkl")
    wmo = load("check_wmo.pkl")
    files = Files()
    areas = dbc.Dbc(files.read_stock("DBFilesClient\\AreaTable.dbc"))
    area_name = {areas.u32(i, 0): areas.str(i, 11) for i in range(areas.count)}
    files.close()
    short = lambda n: n.split(chr(92))[-1]      # noqa: E731
    L = []
    count = {}
    for c in choices.values():
        count[(c["kind"], c["choice"])] = count.get((c["kind"], c["choice"]), 0) + 1
    t = {k: v for k, v in choices.items() if v["kind"] == "texture"}
    w = {k: v for k, v in choices.items() if v["kind"] == "wmo"}
    tiles = {k: v for k, v in choices.items() if v["kind"] == "tile"}
    swaps = [n for n, c in t.items() if c["choice"] == "retail"]
    with_stock = [n for n in swaps if t[n]["stock"]]
    same = [n for n, c in t.items() if c["reason"].startswith("retail's is stock's very bytes")]
    recoded = [n for n, c in t.items() if c["reason"].startswith("retail's is stock's picture")]
    fails = [n for n, c in t.items() if c["reason"].startswith("retail fails")]
    none = [n for n, c in t.items() if c["reason"].startswith("retail has no such")]
    back = [n for n, c in t.items() if c.get("bring_stock")]
    unnamed = [n for n, c in t.items() if c["reason"].startswith("only Reforged")]
    L += ["## Counts", ""]
    L += _table(["Textures map objects name", "Files"], [
        ("Retail reworked, every check passed: **retail's**", len(swaps)),
        ("... of those with a stock file to differ from", len(with_stock)),
        ("Retail's is stock's very bytes: left to what stands, Reforged's where it has one", len(same)),
        ("Retail's is stock's picture saved again: left to what stands", len(recoded)),
        ("Retail fails a check: left to what stands (or stock's below)", len(fails)),
        ("Retail has no such file", len(none)),
        ("Reforged's left stock's picture and a map object goes back under it: **stock's**", len(back)),
        ("Named only by Reforged's map objects that go back: not loaded", len(unnamed)),
        ("Total", len(t))])
    L += [""]
    L += _table(["Map objects", "Files"], [
        ("Retail reworked its materials, every check passed: **retail's**", count.get(("wmo", "retail"), 0)),
        ("Reforged's moves a floor or wall a player meets: **stock's**", sum(1 for n, c in w.items() if c["choice"] == "stock" and wmo[n].get("reforged"))),
        ("Reforged's stays: only what it adds differs", count.get(("wmo", "reforged"), 0)),
        ("Stock's: retail's fails a check or has no rework", sum(1 for n, c in w.items() if c["choice"] == "stock" and not wmo[n].get("reforged"))),
        ("Total", len(w))])
    L += [""]
    L += _table(["Reforged's tiles over stock's", "Tiles"], [
        ("Back to **stock's**", count.get(("tile", "stock"), 0)),
        ("Reforged's, nothing a player meets has moved", sum(1 for n, c in tiles.items() if c["choice"] == "reforged" and n not in terrain["new"])),
        ("New and inert: no WDT flags them", len(terrain["new"]))])
    L += ["", "The realm's vmaps against the %d map objects Reforged touches, triangles in `server/vmaps` against what the realm's extractor keeps: stock's %d, Reforged's %d, neither %d (%s)." % (
        len(vmaps["stock"]) + len(vmaps["reforged"]) + len(vmaps["neither"]) + len(vmaps["absent"]), len(vmaps["stock"]), len(vmaps["reforged"]), len(vmaps["neither"]),
        ", ".join("%s %d, stock %d, Reforged %d" % (short(r[0]), r[1], r[2], r[3]) for r in vmaps["neither"])), ""]

    L += ["## Texture memory per capital", "", "Each capital's map objects' textures, every mip, on the card, what stands against what the choices leave. Doodads' are `retail_ground_assets.py`'s.", ""]
    mem = {}
    for n, c in t.items():
        cur = c["reforged"] or c["stock"]
        if not cur or c["reason"].startswith("only Reforged"):
            continue
        new = c["retail"] if c["choice"] == "retail" else (c["stock"] if c.get("bring_stock") else cur)
        for cap in c["capitals"]:
            m = mem.setdefault(cap, [0, 0, 0, 0])
            m[0] += cur["memory"]
            m[1] += new["memory"]
            m[2] += c["choice"] == "retail"
            m[3] += bool(c.get("bring_stock"))
    L += _table(["Capital", "Now MB", "After MB", "Added MB", "Retail's", "Back to stock's"],
                [(k, "%.1f" % (v[0] / 1048576.0), "%.1f" % (v[1] / 1048576.0), "%+.1f" % ((v[1] - v[0]) / 1048576.0), v[2], v[3]) for k, v in sorted(mem.items())])

    L += ["", "## Reforged's ground: every place", "",
          "Limit %.2f yd (`GROUND_LIMIT`): past an ankle's height a unit on the realm's ground shows in the air or in the ground. That limit is a judgement, not a value from code. X and Y are the chunk's north-west corner." % GROUND_LIMIT, ""]
    rows = []
    for name, row in sorted(terrain["rows"].items(), key=lambda kv: -kv[1]["ground_max"]):
        for key, delta in sorted(row["chunk_deltas"].items(), key=lambda kv: -kv[1]):
            if delta > 0.05:
                x, y = _world_xy(name, key[0], key[1])
                rows.append((short(name), "%d,%d" % key, "%.0f" % x, "%.0f" % y, area_name.get(row["chunk_areas"].get(key), "?"), "%.2f" % delta, choices[name]["choice"]))
    L += _table(["Tile", "Chunk", "X", "Y", "Area", "Ground moved yd", "Tile"], rows)
    L += ["", "## Reforged's tiles: the choice", ""]
    rows = [(short(n), c["choice"], c["reason"]) for n, c in sorted(tiles.items()) if n not in terrain["new"]]
    L += _table(["Tile", "Choice", "Why"], rows)

    L += ["", "## Map objects Reforged touches: what a player meets", "",
          "Off means more than %.2f yd from the realm's collision, which is stock's by the triangle count above. Floors are the client's walkable (normal z over %.8f, `Movement.cpp`) and are compared by height, walls in space; Reforged's collision is what the client's movement really tests: the triangles its BSP names, less those `CMapObj::CreateWmoIgnoreFlags` ignores for `GetFacetQueryFlags` (0x84). **Realm floor, seen floor, realm wall** say the realm's surface has left: square yards off, then yard cells mostly off. A map object goes back at %d floor cell or %d wall cells. **Added** is Reforged's floor and wall with none of the realm's by it: what it adds, decoration while the realm's own surfaces are still there, listed in yard cells. What only draws counts in none of them. Those counts are a judgement. The measure read 0 on stock against itself and read a lift of half a yard on every floor." % (GROUND_LIMIT, WALKABLE, FLOOR_CELLS, WALL_CELLS), ""]
    rows = []
    for n, c in sorted(w.items(), key=lambda kv: -kv[1]["placed"]):
        m = c.get("collision")
        if m and "moved" in m:
            rows.append((short(n), c["placed"], ", ".join(c["capitals"]) or "-", c["choice"], c["tris"], c["tris_now"],
                         "%.1f / %d" % (m["realm_floor"], m["realm_floor_cells"]), "%.1f" % m["realm_floor_max"], "%.1f / %d" % (m["seen_floor"], m["seen_floor_cells"]), "%.1f / %d" % (m["realm_wall"], m["realm_wall_cells"]),
                         "%d, %d" % (m["walk_floor_cells"], m["walk_wall_cells"])))
    L += _table(["Map object", "Placed", "Capitals", "Choice", "Stock tris", "Reforged tris", "Realm floor yd2 / cells", "Largest gap yd", "Seen floor yd2 / cells", "Realm wall yd2 / cells", "Added floor, wall cells"], rows)

    L += ["", "## Map objects: retail's", ""]
    rows = [(short(n), c["placed"], c["reason"], c["tris"], c["tris_retail"]) for n, c in sorted(w.items(), key=lambda kv: -kv[1]["placed"]) if c["choice"] == "retail"]
    L += _table(["Map object", "Placed", "Why", "Stock tris", "Retail tris"], rows)

    L += ["", "## Each capital's map objects", ""]
    caps = sorted({cap for c in w.values() for cap in c["capitals"]})
    for cap in caps:
        L += ["### " + cap, ""]
        rows = [(short(n), c["placed"], c["choice"], c["reason"][:160].replace("|", "/")) for n, c in sorted(w.items(), key=lambda kv: -kv[1]["placed"]) if cap in c["capitals"]]
        L += _table(["Map object", "Placed", "Choice", "Why"], rows) + [""]

    L += ["## Textures: retail's, each one", "", "Size, format, mips; effective is the size its image data holds (an octave with almost no energy against the one under it was never painted).", ""]
    rows = []
    for n in sorted(swaps, key=lambda n: -t[n]["placed"]):
        c = t[n]
        rework = (blp[n].get("rework") or {})
        rows.append((short(n), c["placed"], ", ".join(c["capitals"]) or "-", _size(c["stock"]), _size(c["reforged"]), _size(c["retail"]), (c["reforged"] or c["stock"] or {}).get("effective"), c["retail"]["effective"], "%.1f" % rework["coarse_rmse"] if "coarse_rmse" in rework else "-"))
    L += _table(["Texture", "Placed", "Capitals", "Stock", "Reforged", "Retail", "Effective now", "Effective retail", "Coarse RMSE"], rows)

    L += ["", "## Borderline: coarse RMSE 2 to 4", "", "The cut at %.1f is a judgement from the histogram; these lie either side of it, by name, so the choice can be checked." % REWORK_COARSE, ""]
    rows = []
    for n, c in t.items():
        rework = blp[n].get("rework") or {}
        if 2 <= rework.get("coarse_rmse", -1) < 4:
            rows.append((short(n), "%.2f" % rework["coarse_rmse"], "%.2f" % rework.get("rmse", -1), c["choice"], c["placed"]))
    L += _table(["Texture", "Coarse RMSE", "Full RMSE", "Choice", "Placed"], sorted(rows, key=lambda r: -float(r[1])))

    L += ["", "## Retail fails a check, by what a player sees most", ""]
    rows = [(short(n), t[n]["placed"], ", ".join(t[n]["capitals"]) or "-", t[n]["choice"], t[n]["reason"][14:130].replace("|", "/")) for n in sorted(fails, key=lambda n: -t[n]["placed"])[:60]]
    L += _table(["Texture", "Placed", "Capitals", "Stands", "Why"], rows)
    L += ["", "All %d, and every other choice: `retail_world_assets.py list`." % len(fails), ""]

    L += ["## Back to stock's under a map object gone back: first 60 of %d" % len(back), ""]
    rows = [(short(n), t[n]["placed"], _size(t[n]["stock"]), _size(t[n]["reforged"]), t[n]["reason"].split("left stock's picture ")[-1][:100].replace("|", "/")) for n in sorted(back, key=lambda n: -t[n]["placed"])[:60]]
    L += _table(["Texture", "Placed", "Stock", "Reforged", "Why"], rows)

    page = os.path.join(ROOT, "..", "docs", "verification", "RETAIL_WORLD_ASSETS.md")
    with open(page, encoding="utf-8") as f:
        text = f.read()
    head = text.split("<!-- tables -->")[0]
    with open(page, "w", encoding="utf-8", newline="\n") as f:
        f.write(head + "<!-- tables -->\n\n" + "\n".join(L) + "\n")
    print("page: %d lines of tables" % len(L))


def cmd_list(text=""):
    """Every choice with its reason."""
    choices = load("choices.pkl")
    needle = text.lower()
    for name, c in sorted(choices.items(), key=lambda kv: (kv[1]["kind"], -kv[1].get("placed", 0), kv[0])):
        line = "%-7s %-8s %s | %s" % (c["kind"], c["choice"], name, c["reason"])
        if needle in line.lower():
            print(line)


def expected_bounds(name):
    """What the client must hold once it loads a map object at this path: stock's root, or the file the choice leaves there,
    (groups, portals, doodad sets, area id, bounds)."""
    files = Files()
    try:
        data = files.read_stock(name) or files.read_current(name)
        if not data:
            return None
        h = wmo_root(data)["mohd"]
        return h[1], h[2], h[6], h[8], h[9:15]
    finally:
        files.close()


COMMANDS = {"index": cmd_index, "walk": cmd_walk, "retail": cmd_retail, "terrain": cmd_terrain, "check": cmd_check, "vmaps": cmd_vmaps, "choose": cmd_choose,
            "pack": cmd_pack, "list": cmd_list, "report": cmd_report}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        return 1
    return COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0


if __name__ == "__main__":
    sys.exit(main())

"""Every texture a world tile, map object, doodad, game object, spell effect, item or table names resolves to a readable BLP in the archive chain, counted; creatures, icons and reload by their streams' own tools."""
import collections
import ctypes
import json
import os
import re
import struct
import sys

import common
import check_data
import storm
from retail_db2 import Tables

BSL = common.BSL
BLP_PIXEL = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9}
# Tools of other streams this check runs and does not duplicate: file, arguments, what it covers. Each exits non-zero on a fault.
SHARED_TOOLS = [
    ("retail_npc_textures.py", [], "creatures: every texture slot of every display, as the client fills it (stream 6)"),
    ("icon_walk.py", ["all"], "icons and atlases: every sheet and member, every texture retail's Lua and XML name (stream 1)"),
    ("blp_reload_walk.py", [common.DATA], "every BLP's second read after a graphics change (stream 3)"),
]
SFILE_BEGIN = 0
# 3.3.5's M2 header, the tables whose element size retail has kept: (offset in the header, element size, name)
M2_TABLES = [(0x14, 4, "globals"), (0x1C, 64, "sequences"), (0x24, 2, "sequence lookup"), (0x2C, 88, "bones"), (0x34, 2, "key bones"), (0x3C, 48, "vertices"), (0x50, 16, "textures"),
             (0x68, 2, "replaceable lookup"), (0x70, 4, "materials"), (0x78, 2, "bone lookup"), (0x80, 2, "texture lookup"), (0x88, 2, "unit lookup"), (0x90, 2, "weight lookup"), (0x98, 2, "transform lookup"),
             (0xD8, 2, "collision indices"), (0xE0, 12, "collision vertices"), (0xE8, 12, "collision normals"), (0xF8, 2, "attachment lookup")]
setpointer = storm._storm.SFileSetFilePointer
setpointer.restype = ctypes.c_uint32
setpointer.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_uint32]


class Reader:
    """Reads of a file by parts: StormLib decompresses only the sectors asked for."""

    def __init__(self, chain):
        self.chain = chain
        self.archives = {}

    def archive(self, index):
        path = self.chain.order[index]
        if path not in self.archives:
            self.archives[path] = storm.Archive(path)
        return self.archives[path]

    def open(self, name):
        key = name.lower().replace("/", BSL)
        index = self.chain.where().get(key, -1)
        if index < 0:
            return None
        handle = storm.HANDLE()
        if not storm.SFileOpenFileEx(self.archive(index).handle, key.encode("latin-1"), 0, ctypes.byref(handle)):
            return None
        return Open(handle, index)

    def close(self):
        for a in self.archives.values():
            a.close()
        self.archives.clear()


class Open:
    def __init__(self, handle, index):
        self.handle = handle
        self.index = index
        self.size = storm.SFileGetFileSize(handle, None)

    def read(self, at, count):
        count = min(count, max(0, self.size - at))
        if count <= 0:
            return b""
        setpointer(self.handle, at, None, SFILE_BEGIN)
        buf = ctypes.create_string_buffer(count)
        got = ctypes.c_ulong()
        if not storm.SFileReadFile(self.handle, buf, count, ctypes.byref(got), None):
            if not got.value:
                return b""
        return buf.raw[:got.value]

    def close(self):
        storm.SFileCloseFile(self.handle)


def blp_problem(reader, name):
    """None when the client's CBLPFile can take the file's header and its chain stands inside the file."""
    f = reader.open(name)
    if f is None:
        return "not in the chain"
    try:
        head = f.read(0, 148)
    finally:
        f.close()
    if head[:4] != b"BLP2":
        return "not BLP2 (%r)" % head[:4]
    if len(head) < 148:
        return "shorter than its header"
    encoding, alpha, pixel, mips = struct.unpack_from("<4B", head, 8)
    w, h = struct.unpack_from("<II", head, 12)
    offsets = struct.unpack_from("<16I", head, 20)
    sizes = struct.unpack_from("<16I", head, 84)
    if encoding not in (1, 2, 3):
        return "encoding %d" % encoding
    if w == 0 or h == 0 or w > 16384 or h > 16384:
        return "size %dx%d" % (w, h)
    if not offsets[0] or not sizes[0]:
        return "no first level"
    if offsets[0] + sizes[0] > f.size:
        return "first level past the file's %d bytes" % f.size
    return None


def norm_model(name):
    name = name.strip().replace("/", BSL)
    low = name.lower()
    if low.endswith(".mdx") or low.endswith(".mdl"):
        return name[:-4] + ".m2"
    return name


def names_block(data):
    return [n.decode("latin-1") for n in data.split(b"\0") if n]


def chunks(blob):
    at = 0
    while at + 8 <= len(blob):
        tag = blob[at:at + 4]
        size = struct.unpack_from("<I", blob, at + 4)[0]
        yield tag, at + 8, size
        at += 8 + size


def m2_textures(reader, name):
    """(texture names, skins or None, problem). 3.3.5's MD20: the texture table's type 0 names. Retail's MD21: TXID's ids."""
    f = reader.open(name)
    if f is None:
        return [], None, "not in the chain"
    try:
        head = f.read(0, 8)
        if len(head) < 8:
            return [], None, "shorter than a header"
        base = 0
        out = []
        skins = None
        if head[:4] == b"MD21":
            base = 8
            size = struct.unpack_from("<I", head, 4)[0]
            at = 8 + size
            while at + 8 <= f.size:
                part = f.read(at, 8)
                tag = part[:4]
                length = struct.unpack_from("<I", part, 4)[0]
                if tag == b"TXID":
                    ids = struct.unpack("<%dI" % (length // 4), f.read(at + 8, length))
                    out.extend("FileData" + BSL + "%d.blp" % i for i in ids if i)
                elif tag == b"SFID":
                    first = f.read(at + 8, 4)
                    ids = struct.unpack("<I", first) if len(first) == 4 else ()
                    skins = ["FileData" + BSL + "%d.skin" % i for i in ids if i]
                at += 8 + length
        elif head[:4] != b"MD20":
            return [], None, "magic %r" % head[:4]
        body = f.read(base, 0x130)
        if body[:4] != b"MD20" or len(body) < 0x58:
            return out, skins, "no MD20 at %d" % base
        # AE's list of what was not scanned: an M2 body's tables. Each must stand inside the file: M2Shared takes offset + count * size as given.
        version = struct.unpack_from("<I", body, 4)[0]
        limit = f.size - base
        if len(body) >= 0x130:
            for at, elem, label in M2_TABLES:
                count_, offset_ = struct.unpack_from("<II", body, at)
                if count_ and (offset_ + count_ * elem > limit or count_ > 1 << 24):
                    return out, skins, "version %d: table %s, %d of %d bytes at %d, past the body's %d" % (version, label, count_, elem, offset_, limit)
        count, table = struct.unpack_from("<II", body, 0x50)
        if count > 4096 or table + count * 16 > f.size:
            return out, skins, "texture table past the file"
        rows = f.read(base + table, count * 16)
        for i in range(count):
            kind, flags, length, offset = struct.unpack_from("<IIII", rows, i * 16)
            if kind == 0 and length > 1:
                # the client takes the name as a C string at that offset: a length one short (Reforged's) still reads to its zero
                text = f.read(base + offset, length + 64).split(b"\0")[0].decode("latin-1")
                if text:
                    out.append(text)
        if base == 0:
            skins = [re.sub(r"\.m2$", "00.skin", name, flags=re.I)]
        return out, skins, None
    finally:
        f.close()


textures_missing_groups = []


def wmo_refs(reader, name):
    f = reader.open(name)
    if f is None:
        return [], [], "not in the chain"
    try:
        data = f.read(0, f.size if f.size < (1 << 26) else 1 << 26)
    finally:
        f.close()
    textures, doodads = [], []
    for tag, at, size in chunks(data):
        if tag == b"DHOM" and size >= 8:
            # every group file the header counts: a missing one is a hole in the building
            groups = struct.unpack_from("<I", data, at + 4)[0]
            stem = name[:-4]
            for i in range(groups):
                group = "%s_%03d.wmo" % (stem, i)
                if not reader.chain.has(group):
                    textures_missing_groups.append((group, name))
        elif tag == b"XTOM":
            textures = names_block(data[at:at + size])
        elif tag == b"NDOM":
            doodads = [n for n in names_block(data[at:at + size]) if n.lower().endswith((".mdx", ".m2", ".mdl"))]
        elif tag == b"PGOM":
            break
    return textures, doodads, None


def tile_refs(chain, name):
    data = chain.read(name)
    if data is None:
        return [], [], []
    textures, models, objects = [], [], []
    for tag, at, size in chunks(data):
        if tag == b"XETM":
            textures = names_block(data[at:at + size])
        elif tag == b"XDMM":
            models = names_block(data[at:at + size])
        elif tag == b"OMWM":
            objects = names_block(data[at:at + size])
        elif tag == b"KNCM":
            break
    return textures, models, objects


def is_stock(chain, name):
    """Whether the archive that wins a name is 3.3.5's own or Reforged's: a dead link there is not one of ours."""
    key = name.lower().replace("/", BSL)
    index = chain.where().get(key, -1)
    if index < 0:
        return True
    return "atherion" not in os.path.basename(os.path.dirname(chain.order[index])).lower()


def signature(chain):
    parts = []
    for path in chain.order:
        st = os.stat(path)
        parts.append("%s:%d:%d" % (os.path.basename(path), st.st_size, int(st.st_mtime)))
    return "|".join(parts)


def run(result, shared):
    chain = shared.chain
    reader = Reader(chain)
    recs = check_data.records()
    # the client's tables: base and appendices
    tables = {}

    def rows_of(name):
        if name in tables:
            return tables[name]
        rec = recs[name]
        out = []
        base = rec.filename.rsplit(BSL, 1)[1]
        stem = base.rsplit(".", 1)[0]
        paths = [rec.filename] + ["DBFilesClient" + BSL + "Atherion" + BSL + (base if n == 1 else "%s.%d.dbc" % (stem, n)) for n in range(1, 17)]
        for path in paths:
            data = chain.read(path)
            if data and data[:4] == b"WDBC":
                out.append(data)
        tables[name] = out
        return out

    def strings(name, member):
        """(value, who): who says the table, and for a row of our appendices says so: a dead link of a base table is Blizzard's."""
        rec = recs[name]
        field = next(f for f in rec.fields if f[2] == member)
        seen = {}
        for part, blob in enumerate(rows_of(name)):
            count, cols, size, length = struct.unpack_from("<4I", blob, 4)
            block = 20 + count * size
            for i in range(count):
                for k in range(field[3]):
                    offset = struct.unpack_from("<I", blob, 20 + i * size + field[0] + 4 * k)[0]
                    if offset < length:
                        end = blob.find(b"\0", block + offset)
                        if end > block + offset:
                            seen.setdefault(blob[block + offset:end].decode("latin-1"), name + (" appendix" if part else ""))
        return seen.items()

    missing = collections.defaultdict(lambda: collections.defaultdict(list))
    counts = collections.Counter()
    bad_blp = {}
    checked_blp = {}

    def blp(category, name, who):
        # What TextureCreate opens (OsPathFindExtensionWithDot, CreateBlpTexture): whatever follows the last dot is replaced by .blp, so
        # "sky_high.blp\t" is sky_high.blp; with no dot, .blp is added and a space stays: a row "inv_wand_1h_cataclysm_c_01 " opens
        # "inv_wand_1h_cataclysm_c_01 .blp", as retail's listfile names it
        name = name.replace("/", BSL)
        if not name.strip():
            return
        low = name.lower()
        leaf = low.rsplit(BSL, 1)[-1]
        low = (low[:low.rfind(".")] if "." in leaf else low) + ".blp"
        counts[category + " refs"] += 1
        problem = checked_blp.get(low, -1)
        if problem == -1:
            problem = blp_problem(reader, low)
            checked_blp[low] = problem
        if problem:
            missing[category][low + " (" + problem + ")"].append(who)

    models_seen = {}
    wmos_seen = {}

    def model(category, name, who):
        name = norm_model(name)
        low = name.lower()
        if not low.endswith(".m2"):
            return
        if low in models_seen:
            if models_seen[low]:
                missing[category][low + " (" + models_seen[low] + ")"].append(who)
            return
        textures, skins, problem = m2_textures(reader, low)
        models_seen[low] = problem
        counts[category + " models"] += 1
        if problem:
            missing[category][low + " (" + problem + ")"].append(who)
            return
        for texture in textures:
            blp(category, texture, low)
        for skin in skins or ():
            counts[category + " skins"] += 1
            if not chain.has(skin):
                missing[category][skin.lower() + " (a model's first skin, not in the chain)"].append(low)

    def wmo(category, name, who):
        low = name.strip().replace("/", BSL).lower()
        if low in wmos_seen:
            return
        wmos_seen[low] = True
        textures, doodads, problem = wmo_refs(reader, low)
        counts[category + " map objects"] += 1
        if problem:
            missing[category][low + " (" + problem + ")"].append(who)
            return
        for texture in textures:
            blp(category, texture, low)
        for doodad in doodads:
            model(category, doodad, low)

    # world: every map of Map.dbc, every tile its WDT lists, the map object a WDT holds whole
    maps = strings("Map", "m_directory")
    tiles = 0
    for directory, _ in sorted(maps):
        wdt = chain.read("World" + BSL + "Maps" + BSL + directory + BSL + directory + ".wdt")
        if wdt is None:
            counts["world maps without a WDT"] += 1
            continue
        for tag, at, size in chunks(wdt):
            if tag == b"OMWM":
                for name in names_block(wdt[at:at + size]):
                    wmo("world", name, directory + ".wdt")
            elif tag == b"NIAM":
                for y in range(64):
                    for x in range(64):
                        if struct.unpack_from("<I", wdt, at + (y * 64 + x) * 8)[0] & 1:
                            tile = "World" + BSL + "Maps" + BSL + directory + BSL + "%s_%d_%d.adt" % (directory, x, y)
                            if not chain.has(tile):
                                missing["world"][tile.lower() + " (the WDT's tile, not in the chain)"].append(directory)
                                continue
                            tiles += 1
                            textures, models, objects = tile_refs(chain, tile)
                            for name in textures:
                                blp("world", name, tile)
                            for name in models:
                                model("world", name, tile)
                            for name in objects:
                                wmo("world", name, tile)
    counts["world tiles"] = tiles

    # tables naming a model or a texture by path
    for name, who in strings("GameObjectDisplayInfo", "m_modelName"):
        if name.lower().endswith(".wmo"):
            wmo("game object", name, who)
        else:
            model("game object", name, who)
    for name, who in strings("SpellVisualEffectName", "m_fileName"):
        model("spell effect", name, who)
    for name, who in strings("ItemVisualEffects", "m_model"):
        model("item effect", name, who)
    for name, who in strings("GroundEffectDoodad", "m_doodadpath"):
        # MapChunk: World\\NoDXT\\Detail\\<name>
        model("ground", "World" + BSL + "NoDXT" + BSL + "Detail" + BSL + name, who)
    for name, who in strings("LightSkybox", "m_name"):
        model("sky", name, who)
    for name, who in strings("SpellIcon", "m_textureFilename"):
        blp("icon", name, who)
    for name, who in strings("CharSections", "m_textureName"):
        blp("character", name, who)
    for name, who in strings("TalentTab", "m_backgroundFile"):
        blp("interface", "Interface" + BSL + "TalentFrame" + BSL + name + "-TopLeft", who)
    for name, who in strings("LoadingScreens", "m_fileName"):
        blp("interface", name, who)

    # items: 3.3.5's rows by Unit_C.cpp's folders; a retail row (a marker "R...") by ItemDisplayLink to retail's tables
    for name, who in strings("ItemDisplayInfo", "m_inventoryIcon"):
        if name and name != "R":
            blp("item icon", "Interface" + BSL + "Icons" + BSL + name, who)
    regions = ("ArmUpperTexture", "ArmLowerTexture", "HandTexture", "TorsoUpperTexture", "TorsoLowerTexture", "LegUpperTexture", "LegLowerTexture", "FootTexture")
    rec = recs["ItemDisplayInfo"]
    tex = next(f for f in rec.fields if f[2] == "m_texture")
    mod = next(f for f in rec.fields if f[2] == "m_modelName")
    modtex = next(f for f in rec.fields if f[2] == "m_modelTexture")
    stock_textures = collections.Counter()
    stock_models = set()
    for part, blob in enumerate(rows_of("ItemDisplayInfo")):
        who_row = "ItemDisplayInfo appendix" if part else "ItemDisplayInfo"
        count, cols, size, length = struct.unpack_from("<4I", blob, 4)
        block = 20 + count * size

        def text(i, at):
            offset = struct.unpack_from("<I", blob, 20 + i * size + at)[0]
            if offset >= length:
                return ""
            end = blob.find(b"\0", block + offset)
            return blob[block + offset:end].decode("latin-1")

        for i in range(count):
            for k in range(8):
                value = text(i, tex[0] + 4 * k)
                if value and value != "R":
                    counts["item section refs"] += 1
                    folder = "Item" + BSL + "TextureComponents" + BSL + regions[k] + BSL + value
                    # the client takes the gendered file, then the unisex: _U, _M or _F
                    if not any(chain.has(folder + suffix + ".blp") for suffix in ("_U", "_M", "_F")) and not chain.has(folder + ".blp"):
                        missing["item"][folder.lower() + " (no _U, _M or _F)"].append(who_row)
            for k in range(2):
                value = text(i, mod[0] + 4 * k)
                if value and not value.startswith("R"):
                    stock_models.add(value)
                value = text(i, modtex[0] + 4 * k)
                if value and value != "R":
                    stock_textures[value] += 1
    objects = ("Head", "Shoulder", "Shield", "Ammo", "Quiver", "Weapon", "Pouch", "Cape")
    counts["item model names"] = len(stock_models)
    held = chain.where()
    for value in stock_models:
        stem = norm_model(value)
        stem = stem if stem.lower().endswith(".m2") else stem + ".m2"
        found = None
        for folder in objects:
            for candidate in (stem, re.sub(r"\.m2$", "_hu.m2", stem, flags=re.I)):
                path = "item" + BSL + "objectcomponents" + BSL + folder.lower() + BSL + candidate.lower()
                if held.get(path, -1) >= 0:
                    found = path
                    break
            if found:
                break
        if not found:
            # a helm's file names race and sex: head\\<name>_<race><sex>.m2
            base = stem.lower()[:-3]
            if not any(k.startswith("item" + BSL + "objectcomponents" + BSL + "head" + BSL + base + "_") for k in ()):
                head_prefix = "item" + BSL + "objectcomponents" + BSL + "head" + BSL + base + "_"
                shoulder = ("item" + BSL + "objectcomponents" + BSL + "shoulder" + BSL + "lshoulder_" + base.replace("lshoulder_", ""),)
                if chain.has(head_prefix + "hum.m2") or chain.has(head_prefix + "huf.m2") or any(chain.has(s + ".m2") for s in shoulder):
                    continue
                missing["item"]["item model " + value + " (in no ObjectComponents folder)"].append("ItemDisplayInfo")
            continue
        model("item", found, "ItemDisplayInfo")
    for value, n in stock_textures.items():
        hit = False
        for folder in objects:
            path = "item" + BSL + "objectcomponents" + BSL + folder.lower() + BSL + value.lower() + ".blp"
            if held.get(path, -1) >= 0:
                blp("item", path, "ItemDisplayInfo")
                hit = True
                break
        if not hit:
            counts["item model texture refs"] += 1
            missing["item"]["item model texture " + value + " (in no ObjectComponents folder)"].append("ItemDisplayInfo")

    # retail's items: the link table's displays to their files
    retail = Tables()
    link = chain.read("DBFilesClient" + BSL + "Atherion" + BSL + "ItemDisplayLink.dbc")
    if link is None:
        result.fault("ItemDisplayLink.dbc: in no archive")
    else:
        count, cols, size, length = struct.unpack_from("<4I", link, 4)
        ids = {struct.unpack_from("<I", link, 20 + i * size + 4)[0] for i in range(count)}
        display = retail["ItemDisplayInfo"]
        by_model = collections.defaultdict(list)
        for row in retail["ModelFileData"]:
            by_model[row.get("ModelResourcesID")].append(row["ID"] if "FileDataID" not in row else row["FileDataID"])
        by_texture = collections.defaultdict(list)
        for row in retail["TextureFileData"]:
            by_texture[row.get("MaterialResourcesID")].append(row["ID"] if "FileDataID" not in row else row["FileDataID"])
        mats = collections.defaultdict(list)
        for row in retail["ItemDisplayInfoMaterialRes"]:
            mats[row.get("ItemDisplayInfoID")].append(row.get("MaterialResourcesID"))
        for did in ids:
            row = display.get(did)
            if row is None:
                missing["retail item"]["retail display %d (not in the pinned ItemDisplayInfo)" % did].append("ItemDisplayLink")
                continue
            for resource in row.get("ModelResourcesID") or ():
                for fdid in by_model.get(resource, ()) if resource else ():
                    model("retail item", "FileData" + BSL + "%d.m2" % fdid, "display %d" % did)
            for resource in row.get("ModelMaterialResourcesID") or ():
                for fdid in by_texture.get(resource, ()) if resource else ():
                    blp("retail item", "FileData" + BSL + "%d.blp" % fdid, "display %d" % did)
            for resource in mats.get(did, ()):
                for fdid in by_texture.get(resource, ()):
                    blp("retail item", "FileData" + BSL + "%d.blp" % fdid, "display %d" % did)
    # retail's enchant visuals: ItemVisuals' models by id, as M2Scene asks them (Logs/MissingModels.log named FileData\\166010.m2)
    for row in retail["ItemVisuals"]:
        for fdid in row.get("ModelFileID") or ():
            if fdid:
                model("retail item", "FileData" + BSL + "%d.m2" % fdid, "display item visual %d" % row["ID"])
    reader.close()

    for group, owner in textures_missing_groups:
        missing["map object group"][group + " (a group the root counts, not in the chain)"].append(owner)
    result.note("map object groups walked with their roots: %d roots; models' tables inside their files: %d models" % (len(wmos_seen), len(models_seen)))

    # the count, as measured
    total_refs = sum(v for k, v in counts.items() if k.endswith(" refs"))
    result.note("texture references walked: %d; distinct BLP files read for their headers: %d, of which refuse: %d" % (total_refs, len(checked_blp), sum(1 for v in checked_blp.values() if v)))
    for key, value in sorted(counts.items()):
        result.note("  %-28s %d" % (key, value))
    path = os.path.join(common.PIPELINE, "out", "offline", "textures_missing.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for category, table in sorted(missing.items()):
            for name, who in sorted(table.items()):
                f.write("%s\t%s\t%d\t%s\n" % (category, name, len(who), who[0]))
    # Whose dead link: a base table's row or a file of 3.3.5's own archives names what 3.3.5 never shipped; the same in stock's client, Blizzard's, a count. A file of Reforged's or of our packs,
    # or a row of our appendices, names what it was shipped to have: a fault.
    def origin(who):
        if who.endswith(" appendix") or who.startswith("display "):
            return "ours"
        if BSL not in who:
            return "stock"
        index = chain.where().get(who.lower().replace("/", BSL), -1)
        if index < 0:
            return "stock"
        path = chain.order[index]
        if os.path.basename(os.path.dirname(path)).lower() == "atherion":
            return "ours"
        return "reforged" if re.match(r"patch-[a-z]\.mpq$", os.path.basename(path), re.I) else "stock"

    total_dead = 0
    for category, table in sorted(missing.items()):
        by = collections.Counter()
        for name, who in sorted(table.items()):
            kinds = {origin(w) for w in who[:200]}
            kind = "ours" if "ours" in kinds else "reforged" if "reforged" in kinds else "stock"
            by[kind] += 1
            if kind == "stock":
                total_dead += 1
            else:
                result.fault("%s: %s, named by %s %d times, such as %s" % (category, name, kind, len(who), who[0]))
        result.note("%s: %d files resolve to nothing or refuse: named by our packs %d, by Reforged's %d, by stock's own files or base tables %d" % (category, len(table), by["ours"], by["reforged"], by["stock"]))
    result.note("%d names of Blizzard's own, dead in the stock client too: not faults, listed in %s" % (total_dead, path))

    # the other streams' walks, each its own process and its own verdict
    tools = common.TOOLS
    for tool, args, covers in SHARED_TOOLS:
        file = os.path.join(tools, tool)
        if not os.path.exists(file):
            result.fault("%s is not in this tree yet: %s not walked" % (tool, covers))
            continue
        code, text = common.run_tool([file] + args, timeout=3600)
        lines = text.strip().split("\n")
        with open(os.path.join(common.PIPELINE, "out", "offline", "textures_" + tool.replace(".py", ".txt")), "w", encoding="utf-8", errors="replace", newline="\n") as f:
            f.write(text)
        result.note("%s, exit %d: %s" % (tool, code, " | ".join(l.strip() for l in lines[-3:])[:300]))
        if code:
            result.fault("%s exits %d: %s" % (tool, code, covers))
        # a tool that counts faults and still exits 0 (retail_npc_textures.py): its count is what it found
        counted = re.search(r"^FAULTS (\d+)", text, re.M)
        if not code and counted and int(counted.group(1)):
            result.fault("%s counts %s faults and exits 0: %s" % (tool, counted.group(1), " | ".join(l.strip() for l in lines[-3:])[:200]))
    result.cannot("A file that resolves and whose header reads is not a texture that looks right, nor is every byte of its levels decoded. A slot filled at run time from a table this walk does not name is not counted.")

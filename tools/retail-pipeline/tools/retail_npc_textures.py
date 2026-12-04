"""Every texture slot of every creature the client can show, walked as the client fills it, against the archives.

  python tools/retail_npc_textures.py [--before] [--json <path>]

What retail_creatures.py check does not ask: it walks files (a row's roots, a model's TXID) and finds each in an archive. A file
held is not a file bound: Deputy Willem's cape texture 304112 was held, named by its row, and nothing put it on the body. This
walk starts at the other end, from what a model draws:

  for each of the rows of 3.3.5's CreatureDisplayInfo (the deployed table, as the client merges it), the model it names and each of
  its visible batches' textures: type 0 is a TXID file; any other type is a replaceable slot, and the client's code (ported line by line
  below, each function naming its C++) says what fills it on that row. Nothing filling it is a fault: the batch draws the empty slot
  (0xFF707070, retail's 0x1010f8540; on an alpha or alpha-add batch 0x00707070 adds nothing, counted apart as "quiet").
  Each file a slot names must be in the chain (the name the client asks, FileData\\<id>.blp or a stock path) and be a BLP2 the loader takes.
  With them, on the same merged tables: every sound id a display or a model names has a CreatureSoundData row (no row: the unit is silent).

Bodies (a display with an extra): DressNpcBody, CustomizationLook, CustomizationBuild, FillWorn, BodyDressRetail, WornGeosets, CharacterApply's
geosets and composites, the bake, ItemCollections, BodyAttachRetail, the cape. Creatures (no extra): ReplaceMonsterSkin, RetailMonsterSkins, DisplayGeosets.
Held items: creature_equip_template through Item.dbc to ItemDisplayInfo, CCharacterComponent::AddHandItem and AddLink.

Nothing is guessed: a slot's fault is named by display, model, geoset and type. --before walks the client as it stood before ledger LR6: no cape, no body
dressed without an extra, no 3.3.5 texture on a retail weapon, no combined model by what is worn, and without the tables' packs it added. The report goes to stdout and, with --json, to a file.
"""
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctypes  # noqa: E402
from ctypes import wintypes  # noqa: E402

import retail_creatures  # noqa: E402
import retail_files  # noqa: E402
import storm  # noqa: E402
from dbc import Dbc  # noqa: E402
import retail_items  # noqa: E402

APPENDIX = "DBFilesClient\\Atherion\\"
GEOSET_GROUPS = 54
# Character.cpp s_geosetDefaults
DEFAULTS = [(1, 1), (1, 1), (1, 1), (0, 1), (1, 1), (0, 1), (1, 1), (1, 2), (1, 1), (0, 1),
            (1, 1), (0, 1), (1, 1), (0, 1), (0, 0), (1, 1), (0, 0), (0, 0), (1, 1), (1, 1),
            (0, 1), (1, 1), (1, 1), (1, 1), (0, 0), (0, 0), (1, 1), (0, 0), (1, 1), (0, 0),
            (0, 0), (0, 0), (1, 2), (0, 1), (0, 1), (0, 0), (0, 0), (0, 0), (0, 1), (0, 0),
            (0, 1), (0, 1), (0, 1), (0, 1), (0, 1), (0, 1), (0, 1), (0, 1), (0, 1), (0, 1),
            (0, 1), (0, 1), (0, 1), (0, 1)]
HEAD, SHOULDER, SHIRT, CHEST, BELT, PANTS, BOOTS, WRISTS, GLOVES, TABARD, CAPE = range(11)
ROW_GROUPS = [(27, 21), (26,), (8, 10), (8, 10, 13, 22, 28), (18,), (11, 9, 13), (5, 20), (23,), (4, 23), (15,), (12,)]
MODEL_KIND_ROW = [(1, 4), (1, 1), (4, 0), (4, 0), (1, 4), (4, 0), (4, 0), (4, 0), (4, 0), (0, 0), (6, 8)]
BLP_PIXEL_FORMATS = {0, 1, 2, 3, 4, 5, 6, 7}    # CBLPFile: DXT1, DXT3, ARGB8888, ARGB1555, ARGB4444, RGB565, A8, DXT5


class Chain:
    """The client's archives in its order, the first holding a name wins (PatchFiles.cpp, retail_items.client_archives)."""

    def __init__(self, before=False):
        # opened with no listfile, the one set of handles the tables read through: names() would cost hundreds of megabytes, a lookup by name none
        if not retail_items._client_archives:
            retail_items._client_archives.extend(retail_items.client_archives(listfile=False))
        self.archives = retail_items._client_archives
        if before:
            self.archives = [a for a in self.archives if not os.path.basename(a.path).lower().startswith(("retail-creatures-tables3", "retail-creatures-tables4", "retail-creatures-tables5", "retail-creatures-tables6"))]
        self.held = {}
        self.blp = {}

    def owner(self, name):
        key = name.lower().replace("/", "\\")
        if key in self.held:
            return self.held[key]
        self.held[key] = None
        for a in self.archives:
            if a.has(name):
                self.held[key] = a
                return a
        return None

    def read(self, name):
        a = self.owner(name)
        return a.read(name) if a else None

    def head(self, name, size=148):
        """the first bytes of a file (a sector inflated, not the file), and its whole size"""
        a = self.owner(name)
        if not a:
            return None, 0
        fh = storm.HANDLE()
        if not storm.SFileOpenFileEx(a.handle, storm._enc(name), 0, ctypes.byref(fh)):
            return None, 0
        try:
            whole = storm.SFileGetFileSize(fh, None)
            buf = ctypes.create_string_buffer(size)
            got = wintypes.DWORD()
            storm.SFileReadFile(fh, buf, size, ctypes.byref(got), None)
            return buf.raw[:got.value], whole
        finally:
            storm.SFileCloseFile(fh)

    def blp_fault(self, name):
        """None, or why the client's loader does not take the file (CBLPFile::ValidateHeader, TextureLoadBlpMips)"""
        key = name.lower()
        if key not in self.blp:
            self.blp[key] = self._blp_fault(name)
        return self.blp[key]

    def _blp_fault(self, name):
        head, whole = self.head(name)
        if head is None:
            return "not in the chain"
        if len(head) < 148 or head[:4] != b"BLP2" or struct.unpack_from("<I", head, 4)[0] != 1:
            return "not a BLP2 of version 1"
        encoding, alpha, preferred, _ = struct.unpack_from("<4B", head, 8)
        width, height = struct.unpack_from("<2I", head, 12)
        if encoding not in (1, 2, 3) or (encoding == 2 and preferred not in BLP_PIXEL_FORMATS):
            return "encoding %d, format %d the loader has no path for" % (encoding, preferred)
        if not width or not height:
            return "no size"
        # each level the header gives lies in the file: PumpBlpTextureAsync's own test on a compressed chain (its blocks, kTextureFilePadding past the end), the stored
        # size on the rest
        offsets = struct.unpack_from("<16I", head, 20)
        sizes = struct.unpack_from("<16I", head, 84)
        block = {0: 8, 1: 16, 7: 16}.get(preferred) if encoding == 2 else None
        for level in range(16):
            if not sizes[level]:
                break
            w, h = max(width >> level, 1), max(height >> level, 1)
            need = ((w + 3) >> 2) * ((h + 3) >> 2) * block if block else sizes[level]
            if offsets[level] + need > whole + (4096 if block else 0):
                return "truncated: level %d of %dx%d needs %d bytes at %d, the file has %d" % (level, w, h, need, offsets[level], whole)
            if w == 1 and h == 1:
                break
        return None


def views_of(data):
    """retail_files.chunks without copying a chunk: {tag: memoryview}"""
    out, at, view = {}, 0, memoryview(data)
    while at + 8 <= len(data):
        tag, size = struct.unpack_from("<4sI", data, at)
        at += 8
        out[tag.decode("ascii", "replace")] = view[at:at + size]
        at += size
    return out


class Slots:
    """What a model file draws: each texture's type and file, each batch's geoset and texture indices, particles' and ribbons' textures"""

    def __init__(self):
        self.textures = []      # (type, file name or "")
        self.batches = []       # (geoset id, [texture index], blend, skin section, the skin's file), of every profile the device could choose
        self.emitters = []      # texture index a particle or ribbon draws
        self.sections = set()
        self.problem = None
        self.lods = None


class Models:
    def __init__(self, chain):
        self.chain = chain
        self.cache = {}
        self.areas = {}

    def of(self, name):
        key = name.lower()
        if key not in self.cache:
            self.cache[key] = self._read(name)
        return self.cache[key]

    def _read(self, name):
        out = Slots()
        data = self.chain.read(name)
        if data is None:
            out.problem = "model not in the chain"
            return out
        try:
            if data[:4] == b"MD21":
                self._retail(data, out)
            elif data[:4] == b"MD20":
                self._stock(name, data, out)
            else:
                out.problem = "model of format %r" % data[:4]
        except (struct.error, ValueError, IndexError) as e:
            out.problem = "model unreadable: %s" % e
        return out

    def area(self, name, skin_name, section):
        """the area in square yards of a skin section, its triangles' in the bind pose: a batch of next to none is a placeholder, nothing a viewer can see"""
        key = (name.lower(), skin_name.lower(), section)
        if key not in self.areas:
            data = self.chain.read(name)
            md = views_of(data)["MD21"] if data[:4] == b"MD21" else data
            skin = self.chain.read(skin_name)
            nv, ov = struct.unpack_from("<II", md, 0x3C)
            mn, mo = struct.unpack_from("<II", skin, 4)
            tn, to = struct.unpack_from("<II", skin, 0xC)
            sn, so = struct.unpack_from("<II", skin, 0x1C)
            _, level, _, _, start, count = struct.unpack_from("<6H", skin, so + section * 48)
            start += level << 16
            total = 0.0
            point = lambda t: struct.unpack_from("<3f", md, ov + 48 * struct.unpack_from("<H", skin, mo + 2 * struct.unpack_from("<H", skin, to + 2 * t)[0])[0])
            for i in range(start, start + count, 3):
                a, b, c = point(i), point(i + 1), point(i + 2)
                u = [b[k] - a[k] for k in range(3)]
                v = [c[k] - a[k] for k in range(3)]
                x = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                total += 0.5 * (x[0] ** 2 + x[1] ** 2 + x[2] ** 2) ** 0.5
            self.areas[key] = total
            del data, md, skin      # a body's file is tens of megabytes: only the number stays
        return self.areas[key]

    def _skin(self, md, skin, skin_name, out):
        """a skin's batches, each kept once per file: the same geoset, textures and blend in another profile fills the same"""
        arr = lambda off: struct.unpack_from("<II", md, off)
        cn, co = arr(0x80)
        combos = struct.unpack_from("<%dH" % cn, md, co) if cn else ()
        mn, mo = arr(0x70)
        blends = [struct.unpack_from("<H", md, mo + i * 4 + 2)[0] for i in range(mn)]
        sn, so = struct.unpack_from("<II", skin, 0x1C)
        section_ids = [struct.unpack_from("<H", skin, so + i * 48)[0] for i in range(sn)]
        bn, bo = struct.unpack_from("<II", skin, 36)
        seen = {(b[0], tuple(b[1]), b[2]) for b in out.batches}
        for b in range(bn):
            _, _, _, section, _, _, material, _, count, combo, *_ = struct.unpack_from("<BbHHHHHHHHHHH", skin, bo + b * 24)
            where = section_ids[section] if section < len(section_ids) else 0
            indices = [combos[combo + k] for k in range(count) if combo + k < len(combos) and combos[combo + k] < len(out.textures)]
            blend = blends[material] if material < len(blends) else 0
            if (where, tuple(indices), blend) not in seen:
                seen.add((where, tuple(indices), blend))
                out.batches.append((where, indices, blend, section, skin_name))
        return set(section_ids)

    def _common(self, md, skin, skin_name, out, particle_stride):
        arr = lambda off: struct.unpack_from("<II", md, off)
        out.sections = self._skin(md, skin, skin_name, out)
        pn, po = arr(0x128)
        for i in range(pn):
            at = po + i * particle_stride
            flags = struct.unpack_from("<I", md, at + 4)[0]
            texture = struct.unpack_from("<H", md, at + 0x16)[0]
            if flags & 0x10000000:      # three textures, 5 bits each (M2RetailRender.cpp)
                out.emitters += [(texture >> s) & 0x1F for s in (0, 5, 10)]
            else:
                out.emitters.append(texture)
        rn, ro = arr(0x120)
        for i in range(rn):
            tn, to = struct.unpack_from("<II", md, ro + i * 176 + 20)
            out.emitters += [struct.unpack_from("<H", md, to + k * 2)[0] for k in range(tn)]

    def _retail(self, data, out):
        chunks = views_of(data)
        md = chunks["MD21"]
        txid = retail_files.ids(bytes(chunks["TXID"])) if "TXID" in chunks else []
        sfid = retail_files.ids(bytes(chunks["SFID"])) if "SFID" in chunks else []
        n, o = struct.unpack_from("<II", md, 0x50)
        for i in range(n):
            ttype, _, length, at = struct.unpack_from("<4I", md, o + i * 16)
            name = ""
            if ttype == 0:
                if i < len(txid) and txid[i]:
                    name = "FileData\\%d.blp" % txid[i]
                elif length > 1:
                    name = bytes(md[at:at + length]).split(b"\0")[0].decode("latin-1").strip()
            out.textures.append((ttype, name))
        views = struct.unpack_from("<I", md, 0x44)[0]
        if not sfid:
            out.problem = "model names no skin"
            return
        if views and views > len(sfid):
            out.problem = "model names %d skins of %d profiles" % (len(sfid), views)
        out.lods = len(sfid) - views
        # every skin it names, its LODs too (ModelFileData.LodCount counts those)
        for f in sfid:
            if f and not self.chain.owner("FileData\\%d.skin" % f):
                out.problem = "skin %d not in the chain" % f
        skin = self.chain.read("FileData\\%d.skin" % sfid[0])
        if skin is None:
            out.problem = "first skin %d not in the chain" % sfid[0]
            return
        self._common(md, skin, "FileData\\%d.skin" % sfid[0], out, 0x1EC)
        # CM2Shared::GetSkinProfileIndex takes another profile on a device of few bones: every profile the header counts
        for f in sfid[1:views]:
            other = self.chain.read("FileData\\%d.skin" % f)
            if other:
                self._skin(md, other, "FileData\\%d.skin" % f, out)

    def _stock(self, name, md, out):
        n, o = struct.unpack_from("<II", md, 0x50)
        for i in range(n):
            ttype, _, length, at = struct.unpack_from("<4I", md, o + i * 16)
            text = md[at:at + length].split(b"\0")[0].decode("latin-1").strip() if ttype == 0 and length > 1 else ""
            out.textures.append((ttype, text))
        stem = name.rsplit(".", 1)[0]
        skin = self.chain.read(stem + "00.skin")
        if skin is None:
            out.problem = "stock skin not in the chain"
            return
        self._common(md, skin, stem + "00.skin", out, 0x1DC)


class Walk:
    def __init__(self, before):
        self.before = before
        self.chain = Chain(before)
        self.plan = retail_creatures.Plan(self._appendix_displays(), self._links().values(), names=False)
        self.t = self.plan.t
        self.bodies = self.plan.bodies
        self.models = Models(self.chain)
        self.faults = collections.Counter()
        self.displays_of = collections.defaultdict(set)
        self.examples = collections.defaultdict(list)
        self.counts = collections.Counter()
        self.quiet = collections.Counter()
        t = self.t
        self.textures_by_material = self.bodies.textures_by_material
        self.modelmat = self.bodies.material_rows
        self.matres = collections.defaultdict(list)
        items = t["ItemDisplayInfo"].rows
        for r in t.rows_where("ItemDisplayInfoMaterialRes", "ItemDisplayInfoID", items):
            self.matres[r["ItemDisplayInfoID"]].append(r)
        self.helm_rows = collections.defaultdict(list)
        for r in t["HelmetGeosetData"]:
            self.helm_rows[r["HelmetGeosetVisDataID"]].append(r)
        self.options_by_model = collections.defaultdict(list)
        for r in t["ChrCustomizationOption"]:
            self.options_by_model[r["ChrModelID"]].append(r)
        for v in self.options_by_model.values():
            v.sort(key=lambda r: (r["OrderIndex"], r["ID"]))
        self.choices_by_option = collections.defaultdict(list)
        for r in t["ChrCustomizationChoice"]:
            self.choices_by_option[r["ChrCustomizationOptionID"]].append(r)
        for v in self.choices_by_option.values():
            v.sort(key=lambda r: (r["OrderIndex"], r["ID"]))
        self.elements = collections.defaultdict(list)
        for r in t["ChrCustomizationElement"]:
            self.elements[r["ChrCustomizationChoiceID"]].append(r)
        for v in self.elements.values():
            v.sort(key=lambda r: r["ID"])
        self.layers = collections.defaultdict(list)
        for r in t["ChrModelTextureLayer"]:
            self.layers[r["CharComponentTextureLayoutsID"]].append(r)
        self.sections = collections.defaultdict(list)
        for r in t["CharComponentTextureSections"]:
            self.sections[r["CharComponentTextureLayoutID"]].append(r)
        self.canvases = collections.defaultdict(list)
        for r in t["ChrModelMaterial"]:
            self.canvases[r["CharComponentTextureLayoutsID"]].append(r)
        self.texture_by_usage = {}
        for r in t["TextureFileData"]:
            self.texture_by_usage.setdefault((r["MaterialResourcesID"], r["UsageType"]), r["FileDataID"])
        t.forget("TextureFileData")
        self.race_bit = {r["ID"]: r["PlayableRaceBit"] for r in t["ChrRaces"]}
        self.body_of_file = {}
        for r in t["ChrRaceXChrModel"]:
            m = self.bodies.chr_models.get(r["ChrModelID"])
            f = self.bodies.body_file(m) if m else 0
            if f:
                self.body_of_file.setdefault(f, (r["ChrModelID"], r["ChrRacesID"], r["Sex"]))
        # CustomizationRacelessModel: a ChrModel's own display, of no race
        self.raceless = {r["DisplayID"]: r["ID"] for r in t["ChrModel"]}
        for r in t["ChrRaceXChrModel"]:
            m = self.bodies.chr_models.get(r["ChrModelID"])
            if m:
                self.raceless.pop(m["DisplayID"], None)
        self.classes = {r["ID"]: r for r in t["ChrClasses"]}
        self.allowed = {}
        for r in t["ChrRaceXChrModel"]:
            self.allowed.setdefault((r["ChrRacesID"], r["Sex"]), r["AllowedTransmogSlots"] & 0xFFFFFFFF)
        self.np_slots = self.bodies.slots
        self._deployed()

    def _links(self):
        """ItemDisplayLink and its classic: our item display -> retail's"""
        link = {}
        for name in ("ItemDisplayLink.dbc", "ItemDisplayLinkClassic.dbc"):
            d = self._table(APPENDIX + name)
            for i in range(d.count if d else 0):
                link[d.u32(i, 0)] = d.u32(i, 1)
        return link

    def _appendix_displays(self):
        """the retail display of each row of the deployed appendices"""
        remap = {}
        d = self._table(APPENDIX + "RetailCreatureDisplay.dbc")
        for i in range(d.count):
            remap[d.u32(i, 0)] = d.u32(i, 1)
        shown = set()
        for suffix in (".3.dbc", ".2.dbc", ".dbc"):
            displays = self._table(APPENDIX + "CreatureDisplayInfo" + suffix)
            shown.update(remap.get(own, own) for own in (displays.ids() if displays else ()))
        return shown

    # ---- the deployed tables, as the client merges them

    def _table(self, name):
        data = None
        for a in self.chain.archives:
            data = a.read(name)
            if data is not None:
                break
        return Dbc(data) if data is not None else None

    def _deployed(self):
        self.d_displays = self._table(APPENDIX + "CreatureDisplayInfo.3.dbc")
        self.d_models = self._table(APPENDIX + "CreatureModelData.3.dbc")
        self.d_display_row = self.d_displays.index()
        self.d_model_row = self.d_models.index()
        self.link = self._links()
        # later appendices win, base first
        self.d_item = {}
        self.item_rows = {}
        for name in ("DBFilesClient\\Item.dbc", APPENDIX + "Item.dbc", APPENDIX + "Item.2.dbc"):
            d = self._table(name)
            for i in range(d.count if d else 0):
                self.item_rows[d.u32(i, 0)] = (d.u32(i, 5), d.u32(i, 6))
        self.item_displays = {}
        for name in ("DBFilesClient\\ItemDisplayInfo.dbc", APPENDIX + "ItemDisplayInfo.dbc", APPENDIX + "ItemDisplayInfo.2.dbc"):
            d = self._table(name)
            for i in range(d.count if d else 0):
                self.item_displays[d.u32(i, 0)] = (d.str(i, 1), d.str(i, 3))

    # ---- bookkeeping

    def fault(self, kind, display, what):
        self.faults[kind] += 1
        self.displays_of[kind].add(display)
        if len(self.examples[kind]) < 12:
            self.examples[kind].append("display %s: %s" % (display, what))

    def need_file(self, kind, display, name):
        why = self.chain.blp_fault(name)
        self.counts["texture files asked"] += 1
        if why:
            self.fault("%s: file %s" % (kind, why), display, name)

    def check_model(self, kind, display, name, filled, visible=None, own_only=False):
        """Every batch of `name` its geometry shows: a type 0 file in the chain, any other type in `filled`.
        visible: None every geoset; else a predicate of the geoset id. Returns the model's Slots."""
        slots = self.models.of(name)
        self.counts["models walked"] += 1
        if slots.problem:
            self.fault("%s: %s" % (kind, slots.problem), display, name)
        for geoset, indices, blend, section, skin_name in slots.batches:
            if visible and not visible(geoset):
                continue
            self.counts["batches walked"] += 1
            for index in indices:
                ttype, text = slots.textures[index]
                self.counts["slots walked"] += 1
                if ttype == 0:
                    if text:
                        self.need_file(kind + " own texture", display, text)
                    else:
                        self.fault("%s: a batch's texture of type 0 names no file" % kind, display, "%s geoset %d" % (name, geoset))
                elif ttype not in filled:
                    if blend in (2, 4):
                        self.quiet["%s: type %d on a blend %d batch" % (kind, ttype, blend)] += 1
                    elif self.models.area(name, skin_name, section) < 0.001:
                        self.quiet["%s: type %d on a placeholder under 0.001 square yards" % (kind, ttype)] += 1
                    else:
                        self.fault("%s: slot of type %d empty on visible geometry (blend %d)" % (kind, ttype, blend), display, "%s geoset %d" % (name, geoset))
        for index in slots.emitters:
            if index < len(slots.textures):
                ttype, text = slots.textures[index]
                if ttype == 0 and text:
                    self.need_file(kind + " emitter's texture", display, text)
                elif ttype != 0 and ttype not in filled:
                    self.fault("%s: emitter's slot of type %d empty" % (kind, ttype), display, name)
        return slots

    # ---- ItemDisplays.cpp

    def pick_texture(self, files, race, sex, cls):
        """PickFile on a texture (0x10005b2b0)"""
        b = self.bodies
        f = b._pick_for(files, b.texture_components, race, sex, cls, -1, False)
        rec = b.races.get(race) if not f and race else None
        for _ in range(16):
            if not rec:
                break
            male, female = rec["MaleTextureFallbackRaceID"], rec["FemaleTextureFallbackRaceID"]
            nxt = male if sex == 0 else female if sex == 1 else (male if male == female else 0)
            nsex = rec["MaleTextureFallbackSex"] if sex == 0 else rec["FemaleTextureFallbackSex"] if sex == 1 else sex
            if not nxt:
                return 0
            f = b._pick_for(files, b.texture_components, nxt, nsex, cls, -1, False)
            if f:
                return f
            rec = b.races.get(nxt)
        return f

    def model_kind(self, slot, k, item):
        t = item["ModelType"][k]
        if t == -1:
            return 4
        if 1 <= t <= 4:
            return t - 1
        return 0 if 0 <= slot < 11 and MODEL_KIND_ROW[slot][k] & 4 else 4

    def item_filled(self, item, k):
        """ModelMaterial on type 2 and ModelTextureMaterial on the rest: {type: file}, HangOn and ItemCollections"""
        out = {}
        material = item["ModelMaterialResourcesID"][k] or item["ModelMaterialResourcesID"][0]
        files = self.textures_by_material.get(material, []) if material else []
        f = self.bodies.model_texture(material) if files else 0
        if f:
            out[2] = f
        for r in self.modelmat.get(item["ID"], []):
            if r["ModelIndex"] == k and r["TextureType"] != 2:
                f = self.bodies.model_texture(r["MaterialResourcesID"])
                if f:
                    out[r["TextureType"]] = f
        return out

    # ---- Customization.cpp

    def choice_allowed(self, choice, race, cls):
        req = self.t["ChrCustomizationReq"].get(choice["ChrCustomizationReqID"])
        if not req:
            return True
        if not (req["ReqType"] & 1):
            return False
        mask = req["ClassMask"] & 0xFFFFFFFF
        if mask and 0 < cls <= 32 and not mask & (1 << (cls - 1)):
            return False
        race_mask = (req["RaceMasks"][0] & 0xFFFFFFFF) | (req["RaceMasks"][1] & 0xFFFFFFFF) << 32
        if race_mask and race_mask != (1 << 64) - 1:
            bit = self.race_bit.get(race, -1)
            if bit < 0 or bit >= 64 or not race_mask & (1 << bit):
                return False
        return True

    def look(self, chr_model, race, cls, extra_id):
        """CustomizationLook: retail's defaults, the display's named choices over them. {option: choice id}"""
        out = collections.OrderedDict()
        for option in self.options_by_model.get(chr_model, []):
            for choice in self.choices_by_option.get(option["ID"], []):
                if self.choice_allowed(choice, race, cls):
                    out[option["ID"]] = choice["ID"]
                    break
        for o in self.bodies.options.get(extra_id, []):
            out[o["ChrCustomizationOptionID"]] = o["ChrCustomizationChoiceID"]
        return out

    def layer_rect_ok(self, layout, layer, canvas):
        if layer["TextureSectionTypeBitMask"] == -1:
            return True
        mask = layer["TextureSectionTypeBitMask"] & 0xFFFFFFFF
        return any(0 <= s["SectionType"] < 32 and mask >> s["SectionType"] & 1 for s in self.sections.get(layout, []))

    def recipe(self, chr_model, look, race, cls):
        """CustomizationBuild: canvases, layers by type, geosets, collections"""
        t = self.t
        model = self.bodies.chr_models.get(chr_model)
        layout = model["CharComponentTextureLayoutID"]
        canvases = {c["TextureType"]: c for c in self.canvases.get(layout, [])}
        out = {"layout": layout, "canvases": set(canvases), "layers": collections.defaultdict(list), "geosets": [], "collections": [], "modify": []}
        taken = set(look.values())
        for option_id, choice_id in look.items():
            choice = t["ChrCustomizationChoice"].get(choice_id)
            option = t["ChrCustomizationOption"].get(choice["ChrCustomizationOptionID"]) if choice else None
            if not option or option["ChrModelID"] != chr_model:
                continue
            elements = self.elements.get(choice_id, [])
            fallback = set()
            if not self.choice_allowed(choice, race, cls):
                variants = collections.defaultdict(list)
                for e in elements:
                    target = self._variant_target(e)
                    if e["RelatedChrCustomizationChoiceID"] and target:
                        variants[target].append(e)
                for v in variants.values():
                    related = [self._related_option(e) for e in v]
                    if len(v) >= 2 and related[0] and all(r == related[0] for r in related) and \
                            not any(e["RelatedChrCustomizationChoiceID"] in taken for e in v):
                        fallback.add(v[0]["RelatedChrCustomizationChoiceID"])
            for e in elements:
                related = e["RelatedChrCustomizationChoiceID"]
                if related and related not in taken and related not in fallback:
                    continue
                g = t["ChrCustomizationGeoset"].get(e["ChrCustomizationGeosetID"]) if e["ChrCustomizationGeosetID"] else None
                if g:
                    out["geosets"].append((g["GeosetType"] & 0xFF, g["GeosetID"], g["Modifier"]))
                s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"]) if e["ChrCustomizationSkinnedModelID"] else None
                if s:
                    out["collections"].append((s["CollectionsFileDataID"], s["GeosetType"] & 0xFF, s["GeosetID"], s["Modifier"]))
                m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"]) if e["ChrCustomizationMaterialID"] else None
                if m:
                    file = self.texture_by_usage.get((m["MaterialResourcesID"], 0), 0)
                    for layer in self.layers.get(layout, []):
                        if m["ChrModelTextureTargetID"] not in layer["ChrModelTextureTargetID"]:
                            continue
                        canvas = canvases.get(layer["TextureType"])
                        if canvas and self.layer_rect_ok(layout, layer, canvas):
                            out["layers"][layer["TextureType"]].append((file, m["ChrModelTextureTargetID"]))
                mod = t["ChrCustItemGeoModify"].get(e["ChrCustItemGeoModifyID"]) if e["ChrCustItemGeoModifyID"] else None
                if mod:
                    out["modify"].append((mod["GeosetType"] & 0xFF, mod["Original"], mod["Override"]))
        return out

    def _variant_target(self, e):
        t = self.t
        m = t["ChrCustomizationMaterial"].get(e["ChrCustomizationMaterialID"]) if e["ChrCustomizationMaterialID"] else None
        if m:
            return 1 << 24 | m["ChrModelTextureTargetID"]
        g = t["ChrCustomizationGeoset"].get(e["ChrCustomizationGeosetID"]) if e["ChrCustomizationGeosetID"] else None
        if g:
            return 2 << 24 | (g["GeosetType"] & 0xFF)
        s = t["ChrCustomizationSkinnedModel"].get(e["ChrCustomizationSkinnedModelID"]) if e["ChrCustomizationSkinnedModelID"] else None
        if s:
            return 3 << 24 | (s["GeosetType"] & 0xFF)
        return 0

    def _related_option(self, e):
        c = self.t["ChrCustomizationChoice"].get(e["RelatedChrCustomizationChoiceID"])
        return c["ChrCustomizationOptionID"] if c else 0

    # ---- Character.cpp

    def worn_state(self, worn_ids, race, sex, cls, chr_model):
        """FillWorn"""
        t = self.t
        model = self.bodies.chr_models.get(chr_model)
        cl = self.classes.get(cls)
        allowed = self.allowed.get((race, sex), 0)
        state = {"allowed": allowed, "model_flags": model["Flags"] & 0xFFFFFFFF if model else 0, "class_flags": cl["Flags"] & 0xFFFFFFFF if cl else 0, "race": race,
                 "slots": [], "hide_legs": False, "helm_shown": False, "helm_rows": []}
        state["slots_only"] = bool(state["model_flags"] & 32 and state["model_flags"] & 64)
        for slot in range(11):
            w = {"held": False, "shown": False, "gg": [0] * 6, "flags": 0, "kind": [4, 4], "sections": 0}
            state["slots"].append(w)
            display = worn_ids.get(slot, 0)
            if not display:
                continue
            w["held"] = True
            w["shown"] = allowed != 0xFFFFFFFF and (not allowed or bool(allowed >> slot & 1))
            item = t["ItemDisplayInfo"].get(display)
            if not item:
                continue
            w["gg"] = list(item["GeosetGroup"])
            w["flags"] = item["Flags"] & 0xFFFFFFFF
            w["kind"] = [self.model_kind(slot, 0, item), self.model_kind(slot, 1, item)]
            for m in self.matres.get(item["ID"], []):
                w["sections"] |= 1 << m["ComponentSection"]
            if w["flags"] & 4:
                state["hide_legs"] = True
            if slot == HEAD and w["shown"]:
                for k in range(2):
                    if state["helm_shown"]:
                        break
                    res = item["ModelResourcesID"][k]
                    state["helm_shown"] = (k == 0 or item["ModelType"][1] == 1) and bool(res) and \
                        bool(self.bodies.pick_model(self.bodies.models_by_resource.get(res, []), race, sex, cls, -1))
                for r in self.helm_rows.get(item["HelmetGeosetVis"][sex & 1], []):
                    if r["RaceID"] == race:
                        unless = struct.unpack("<b", struct.pack("<B", r["Field_10_0_0_46047_003"] & 0xFF))[0]
                        state["helm_rows"].append((r["HideGeosetGroup"] & 0xFF, unless))
                    elif not r["RaceID"] and r["RaceBitSelection"] == 3:
                        state["helm_rows"].append((r["HideGeosetGroup"] & 0xFF, -1))
        return state

    @staticmethod
    def effective(group, value, modifier):
        if value == -2:
            return DEFAULTS[group][1]
        if value == -1:
            return modifier if modifier != -1 else DEFAULTS[group][0]
        return value

    def worn_geosets(self, values, modifiers, owners, worn, has_geoset):
        """WornGeosets, its order"""
        slots = worn["slots"]
        NO = 0xFF

        def put(group, value, owner):
            values[group] = value
            owners[group] = owner
        gg = lambda s, i: slots[s]["gg"][i] if slots[s]["shown"] else 0
        flag = lambda s, m: slots[s]["shown"] and bool(slots[s]["flags"] & m)
        textured = lambda s, sec: slots[s]["held"] and bool(slots[s]["sections"] >> sec & 1)
        robe_a = any(flag(i, 0x200) for i in range(11))
        robe_b = any(flag(i, 0x200000) for i in range(11))
        tabard_shows = chest_robe = legs_robe = False
        if worn["helm_shown"]:
            for group, _ in worn["helm_rows"]:
                if 0 <= group < GEOSET_GROUPS:
                    put(group, -1, NO)
            for group, unless in worn["helm_rows"]:
                if 0 <= group < GEOSET_GROUPS and 0 <= unless < GEOSET_GROUPS and \
                        self.effective(unless, values[unless], modifiers[unless]) == DEFAULTS[unless][0]:
                    put(group, -3, NO)
        for i in range(11):
            row = 10 if i == TABARD else 9 if i == CAPE else i
            if slots[i]["held"]:
                for group in ROW_GROUPS[row]:
                    put(group, -2, row)
        if worn["slots_only"]:
            if slots[TABARD]["shown"] or worn["allowed"] == 0:
                if not gg(TABARD, 0):
                    if robe_a:
                        put(14, -1, NO)
                    else:
                        put(12, 0, 10)
                else:
                    put(14, -1, NO)
                    put(6, -1, NO)
                    put(12, 1 if robe_a else 2, 10)
            return
        if gg(CHEST, 4):
            put(28, gg(CHEST, 4) + 1, CHEST)
        glove_look = gg(GLOVES, 0) != 0
        chest_sleeves = gg(CHEST, 0) != 0 or flag(CHEST, 0x1000000)
        if glove_look or flag(GLOVES, 0x2000000):
            if glove_look:
                put(4, gg(GLOVES, 0) + 1, GLOVES)
            put(8, -1, NO)
        elif chest_sleeves:
            put(4, -1, NO)
            put(8, gg(CHEST, 0) + 1, CHEST)
        elif textured(GLOVES, 1):
            put(4, -2, GLOVES)
            put(8, -1, NO)
        elif textured(CHEST, 1):
            put(4, -1, NO)
            put(8, -2, CHEST)
        elif gg(SHIRT, 0):
            put(4, -1, NO)
            put(8, gg(SHIRT, 0) + 1, SHIRT)
        if gg(GLOVES, 1):
            put(23, gg(GLOVES, 1), GLOVES)
        wrists_skinned = slots[WRISTS]["held"] and 0 in slots[WRISTS]["kind"]
        gloves_skinned = slots[GLOVES]["held"] and 0 in slots[GLOVES]["kind"]
        if wrists_skinned and not gg(GLOVES, 0) and not gloves_skinned:
            if chest_sleeves:
                put(23, 1, CHEST)
            elif values[8] in (-1, -3):
                put(23, 1, WRISTS)
        tabard_over = textured(TABARD, 3) and slots[TABARD]["shown"] and not flag(TABARD, 0x100000)
        if slots[CHEST]["shown"]:
            if tabard_over:
                put(22, 2, CHEST)
            elif gg(CHEST, 3):
                put(22, gg(CHEST, 3) + 1, CHEST)
        elif tabard_over:
            put(22, 2, NO)

        def robe(value, owner):
            put(13, value, owner)
            for g in (5, 9, 11, 30):
                put(g, -1, NO)
        put(13, -2, NO)
        if gg(CHEST, 2):
            robe(gg(CHEST, 2) + 1, CHEST)
            chest_robe = True
        elif gg(PANTS, 2) and not worn["hide_legs"]:
            robe(gg(PANTS, 2) + 1, PANTS)
            legs_robe = True
        elif gg(BOOTS, 0):
            put(5, gg(BOOTS, 0) + 1, BOOTS)
        elif gg(PANTS, 1) and not worn["hide_legs"]:
            put(9, gg(PANTS, 1) + 1, PANTS)
        if gg(BOOTS, 1):
            top = gg(BOOTS, 1) + 1 if gg(BOOTS, 1) >= 2 else ((2 if gg(BOOTS, 0) else 1) if chest_robe or legs_robe else gg(BOOTS, 1))
            if has_geoset(2000 + top):
                put(20, top, BOOTS)
                if (chest_robe or legs_robe) and top >= 3:
                    put(13, 3, owners[13] if owners[13] != NO else CHEST)
        elif textured(BOOTS, 7) and slots[BOOTS]["shown"] and not flag(BOOTS, 0x100000):
            put(20, 2, BOOTS)
        if not chest_robe and not legs_robe and not worn["hide_legs"] and gg(PANTS, 0):
            look = gg(PANTS, 0)
            if has_geoset(1101 + look):
                if look == 4 and gg(BOOTS, 0) and gg(BOOTS, 0) != 2:
                    put(9, gg(PANTS, 1) + 1, PANTS)
                if look in (3, 4):
                    put(13, -1, NO)
                elif look == 1:
                    robe_a = robe_b = True
                put(11, look + 1, PANTS)
        if not chest_robe and not legs_robe and gg(TABARD, 0):
            if robe_a != robe_b or not robe_a:
                tabard_shows = True
                put(12, 3 if robe_a else 4 if robe_b else gg(TABARD, 0) + 1, 10)
        if not chest_robe and not gg(TABARD, 0):
            if gg(CHEST, 1):
                put(10, gg(CHEST, 1) + 1, CHEST)
            elif gg(SHIRT, 1):
                put(10, gg(SHIRT, 1) + 1, SHIRT)
        if gg(CAPE, 0):
            put(15, gg(CAPE, 0) + 1, 9)
        if gg(BELT, 0):
            put(18, gg(BELT, 0) + 1, BELT)
        elif textured(TABARD, 5):
            put(18, 4, BELT)
        group14 = -1
        if (not slots[PANTS]["shown"] or flag(PANTS, 0x100000)) and not chest_robe and not tabard_shows and not legs_robe and not robe_a and \
                (worn["model_flags"] & 4 or worn["class_flags"] & 1):
            group14 = 1
        put(14, group14, NO)
        if worn["race"] == 37:
            for g in (8, 9, 11, 28):
                put(g, -1, NO)
            if values[18] != -2 and self.effective(18, values[18], modifiers[18]) in (2, 3):
                put(18, 1, 4)

    # ---- the walk of a body: ModelSceneApi.cpp DressNpcBody

    def walk_body(self, row, extra, file_name, raceless=0):
        """extra None: a character model's display with no extra, dressed in the defaults (RetailMonsterSkins)"""
        d = row["display"]
        b = self.bodies
        race, sex, cls = (extra["DisplayRaceID"], extra["DisplaySexID"], extra["DisplayClassID"]) if extra else (0, 0, 0)
        chr_model = b.race_models.get((race, sex), 0)
        body = b.chr_models.get(chr_model)
        if not body or b.body_file(body) != row["file"]:
            found = self.body_of_file.get(row["file"]) if not raceless else (raceless, 0, 0)
            chr_model = found[0] if found else 0
            if found:
                race, sex = found[1], found[2]
        material = 0 if not extra else extra["HDBakeMaterialResourcesID"] if extra["HDBakeMaterialResourcesID"] > 0 else extra["BakeMaterialResourcesID"]
        bake = self.pick_texture(b.textures_by_material.get(material, []), race, sex, cls) if material > 0 else 0
        worn = {}
        for s in b.slots.get(extra["ID"], []) if extra else []:
            if 0 <= s["ItemSlot"] < 11:
                worn[s["ItemSlot"]] = s["ItemDisplayInfoID"]
        filled = {}
        if bake:
            filled[1] = "FileData\\%d.blp" % bake
            self.need_file("body bake", d, filled[1])
        self.counts["bodies"] += 1
        self.counts["bodies baked"] += 1 if bake else 0
        if not chr_model:
            self.counts["bodies with no ChrModel"] += 1
            self.fault("body: its file is no ChrModel's, nothing dressed", d, file_name)
            self.check_model("body", d, file_name, set(filled))
            return
        look = self.look(chr_model, race, cls, extra["ID"] if extra else 0)
        recipe = self.recipe(chr_model, look, race, cls)
        state = self.worn_state(worn, race, sex, cls, chr_model)
        # BodyDressRetail: items' section textures on the skin, not on a bake
        layers = collections.defaultdict(list)
        for ttype, entries in recipe["layers"].items():
            if not (bake and ttype == 1):
                layers[ttype] = list(entries)
        if not bake:
            for slot, display in worn.items():
                if not state["slots"][slot]["shown"]:
                    continue
                for m in self.matres.get(display, []):
                    if any(s["SectionType"] == m["ComponentSection"] and s["Width"] > 0 and s["Height"] > 0 for s in self.sections.get(recipe["layout"], [])):
                        f = self.pick_texture(self.textures_by_material.get(m["MaterialResourcesID"], []), race, sex, cls)
                        if f:
                            layers[1].append((f, -slot))
        canvases = set(recipe["canvases"])
        if bake:
            canvases.discard(1)
        # the composites: a canvas with layers gives a texture to every model drawn (CompositeBuild, CharacterApply)
        composites = set()
        for ttype in canvases:
            entries = layers.get(ttype, [])
            drawn = False
            for f, target in entries:
                if not f:
                    self.fault("body composite: a layer names no file", d, "type %d target %d" % (ttype, target))
                    continue
                name = "FileData\\%d.blp" % f
                self.need_file("body composite layer", d, name)
                drawn = True
            if drawn:
                composites.add(ttype)
        # geosets: CharacterApply
        values = [-2] * GEOSET_GROUPS
        modifiers = [-1] * GEOSET_GROUPS
        owners = [0xFF] * GEOSET_GROUPS
        for group, value, modifier in recipe["geosets"]:
            if group < GEOSET_GROUPS:
                values[group] = -1 if value >= 0x8000 or value < 0 else value
                if modifier >= 0:
                    modifiers[group] = modifier
        for _, group, value, modifier in recipe["collections"]:
            if group < GEOSET_GROUPS:
                values[group] = -1 if value >= 0x8000 or value < 0 else value
                if modifier >= 0:
                    modifiers[group] = modifier
        head = self.t["ItemDisplayInfo"].get(worn.get(HEAD, 0)) if worn.get(HEAD) else None
        if head:    # HelmHides: BodyDressRetail's hidden
            for r in self.helm_rows.get(head["HelmetGeosetVis"][sex & 1], []):
                if (r["RaceID"] == race or (not r["RaceID"] and r["RaceBitSelection"] == 3)) and (r["HideGeosetGroup"] & 0xFF) < GEOSET_GROUPS:
                    values[r["HideGeosetGroup"] & 0xFF] = -1
        body_slots = self.models.of(file_name)
        self.worn_geosets(values, modifiers, owners, state, lambda g: g in body_slots.sections)
        for group, original, override in recipe["modify"]:
            if group < GEOSET_GROUPS and values[group] not in (-1, -3) and owners[group] != 0xFF and \
                    self.effective(group, values[group], modifiers[group]) == original:
                values[group] = override
                owners[group] = 0xFF
        shown = {0}
        for group in range(GEOSET_GROUPS):
            value = self.effective(group, values[group], modifiers[group])
            if 0 < value < 100:
                shown.add(group * 100 + value)
        visible = lambda g: g in shown
        # the body: the bake, its composites, the cape (0x10006C900: the display's rows of model 0 on their types)
        body_filled = set(filled) | composites
        cape = self.t["ItemDisplayInfo"].get(worn.get(CAPE, 0)) if worn.get(CAPE) and state["slots"][CAPE]["shown"] else None
        cape_rows = {}
        if cape:
            for r in self.modelmat.get(cape["ID"], []):
                if r["ModelIndex"] == 0:
                    f = self.bodies.model_texture(r["MaterialResourcesID"])
                    if f:
                        cape_rows[r["TextureType"]] = f
            if not self.before:
                for f in cape_rows.values():
                    self.need_file("body cape", d, "FileData\\%d.blp" % f)
                body_filled |= set(cape_rows)
        self.check_model("body", d, file_name, body_filled, visible)
        # collections, the look's and the items': the canvases' composites go on each (CharacterApply); the bake on the body alone
        child_filled = set(composites)
        if bake and self._bake_reaches_children():
            child_filled.add(1)
        for file, *_ in recipe["collections"]:
            if file:
                self.check_model("look collection", d, "FileData\\%d.m2" % file, child_filled, visible)
        for slot, display in worn.items():
            item = self.t["ItemDisplayInfo"].get(display)
            if not item:
                continue
            for k in range(2):
                res = item["ModelResourcesID"][k]
                if self.model_kind(slot, k, item) != 0 or not res:
                    continue
                f = b.pick_model(b.models_by_resource.get(res, []), race, sex, cls, -1)
                if f:
                    given = self.item_filled(item, k)
                    for x in given.values():
                        self.need_file("item collection", d, "FileData\\%d.blp" % x)
                    worn_with = [x for s2, x in worn.items() if s2 != slot and self.t["ItemDisplayInfo"].get(x) and res in self.t["ItemDisplayInfo"].get(x)["ModelResourcesID"]]
                    self.check_model("item collection (slot %d)" % slot, d, "FileData\\%d.m2" % f, child_filled | set(given), self._item_visible(slot, item, self.before or not worn_with))
        self.walk_hung(d, worn, state, race, sex, cls)

    def _bake_reaches_children(self):
        return False

    def _item_visible(self, slot, item, others):
        """ItemCollections and CharacterApply on an item's model: geosets under 100, every group but the slot's own, of those x01 + AttachmentGeosetGroup"""
        rows = {0: ((27, 0), (21, 1)), 1: ((26, 0),), 2: ((8, 0), (10, 1)), 3: ((8, 0), (10, 1), (13, 2), (22, 3), (28, 4)), 4: ((18, 0),), 5: ((11, 0), (9, 1), (13, 2)),
                6: ((5, 0), (20, 1)), 7: ((23, 0),), 8: ((4, 0), (23, 1)), 9: ((12, 0),), 10: ((15, 0),)}.get(slot, ())
        owned = {group for group, _ in rows}
        shown = {group * 100 + 1 + item["AttachmentGeosetGroup"][column] for group, column in rows if item["AttachmentGeosetGroup"][column] >= 0}
        return lambda g: g < 100 or (others and g // 100 not in owned) or g in shown

    def walk_hung(self, d, worn, state, race, sex, cls):
        """BodyAttachRetail"""
        b = self.bodies
        t = self.t

        def hang(slot_name, item, res, k, position):
            f = b.pick_model(b.models_by_resource.get(res, []), race, sex, cls, position) if res else 0
            if not f:
                return
            given = self.item_filled(item, k)
            for x in given.values():
                self.need_file(slot_name, d, "FileData\\%d.blp" % x)
            self.check_model(slot_name, d, "FileData\\%d.m2" % f, set(given))

        def rec(slot):
            return t["ItemDisplayInfo"].get(worn[slot]) if worn.get(slot) and state["slots"][slot]["shown"] else None
        helm = rec(HEAD)
        if helm and self.model_kind(HEAD, 0, helm) != 0:
            hang("helm", helm, helm["ModelResourcesID"][0], 0, -1)
        shoulders = rec(SHOULDER)
        if shoulders:
            hang("shoulder", shoulders, shoulders["ModelResourcesID"][0], 0, 0)
            hang("shoulder", shoulders, shoulders["ModelResourcesID"][1], 1, 1)
        belt = rec(BELT)
        if belt:
            bare = any(worn.get(s) and state["slots"][s]["flags"] & 0x40004 for s in range(11))
            if not bare and self.model_kind(BELT, 0, belt) != 0:
                hang("belt", belt, belt["ModelResourcesID"][0], 0, -1)
        for slot in range(11):
            item = rec(slot)
            for k in range(2):
                if item and item["ModelType"][k] in (2, 3, 4):
                    hang("attached", item, item["ModelResourcesID"][k], k, -1)

    # ---- a creature with no extra: ReplaceMonsterSkin, RetailMonsterSkins, DisplayGeosets

    def walk_creature(self, row, file_name, table, i):
        d = row["display"]
        filled = {}
        for k in range(3):
            text = table.str(i, 6 + k) if table.u32(i, 6 + k) else ""
            if text:
                filled[11 + k] = "FileData\\%s.blp" % text
        r = self.plan.retail_of(row)
        if r and r["TextureVariationFileDataID"][3]:
            filled[5] = "FileData\\%d.blp" % r["TextureVariationFileDataID"][3]
        for name in filled.values():
            self.need_file("creature skin", d, name)
        self.counts["creatures"] += 1
        m = self.plan.retail_model_of(row) if r else None
        visible = None
        if m and m["CreatureGeosetDataID"]:
            shown = {}
            for g in self.geoset_rows.get(r["ID"], []):
                shown[g[0]] = g[1]
            visible = lambda s: s == 0 or s >= 3300 or (s // 100 - 1 in shown and s % 100 == shown[s // 100 - 1])
        self.check_model("creature", d, file_name, set(filled), visible)

    # ---- what a creature holds: CCharacterComponent::AddHandItem, AddLink

    def walk_held(self):
        import world_sql
        seen = set()
        # the realm's world as AzerothCore's updater leaves it: the base dump alone lacks what its updates add (items 25228, 27769)
        for r in world_sql.current("creature_equip_template")["creature_equip_template"]:
            for col in ("ItemID1", "ItemID2", "ItemID3"):
                item = r.get(col)
                if item and item not in seen:
                    seen.add(item)
                    self.walk_held_item(item)
        self.counts["held items"] = len(seen)

    def walk_held_item(self, entry):
        d = "item %d" % entry
        row = self.item_rows.get(entry)
        if not row:
            self.fault("held item: not in Item.dbc", d, "")
            return
        display = row[0]
        stock = self.item_displays.get(display)
        if not stock:
            self.fault("held item: display not in ItemDisplayInfo", d, str(display))
            return
        folder = "Item\\ObjectComponents\\Shield\\" if row[1] == 14 else "Item\\ObjectComponents\\Weapon\\"
        model = folder + stock[0] if stock[0] else ""
        texture = folder + stock[1] + ".blp" if stock[1] else ""
        filled = set()
        retail_id = self.link.get(display)
        item = self.t["ItemDisplayInfo"].get(retail_id) if retail_id else None
        if item:
            res = item["ModelResourcesID"][0]
            f = self.bodies.pick_model(self.bodies.models_by_resource.get(res, []), 0, 0, 0, -1) if res else 0
            if f:
                model = "FileData\\%d.m2" % f
                material = item["ModelMaterialResourcesID"][0]
                x = self.bodies.model_texture(material) if material else 0
                # AddHandItem: no retail material, the display's 3.3.5 texture where the chain holds it, else the model's own
                texture = "FileData\\%d.blp" % x if x else texture if texture and self.chain.owner(texture) and not self.before else ""
            for r in self.modelmat.get(item["ID"], []):
                if r["ModelIndex"] == 0 and r["TextureType"] != 2:
                    x = self.bodies.model_texture(r["MaterialResourcesID"])
                    if x:
                        filled.add(r["TextureType"])
                        self.need_file("held item", d, "FileData\\%d.blp" % x)
        if not model:
            self.counts["held items with no model"] += 1
            return
        model = model.rsplit(".", 1)[0] + ".m2" if model.lower().endswith((".mdx", ".mdl")) else model
        if texture:
            filled.add(2)
            self.need_file("held item", d, texture)
        self.check_model("held item", d, model, filled)

    # ---- all of it

    def run(self):
        self.geoset_rows = collections.defaultdict(list)
        for g in self.t["CreatureDisplayInfoGeosetData"]:
            self.geoset_rows[g["CreatureDisplayInfoID"]].append((g["GeosetIndex"], g["GeosetValue"]))
        for row in self.plan.rows:
            d = row["display"]
            if d not in self.d_display_row:
                self.fault("deployed table: display has no row", d, "")
                continue
            i = self.d_display_row[d]
            m = self.d_displays.u32(i, 1)
            if m not in self.d_model_row:
                self.fault("deployed table: display names no model row", d, str(m))
                continue
            name = self.d_models.str(self.d_model_row[m], 2)
            if self.before:
                row = dict(row, file=int(name[9:].split(".")[0]))
            if name.lower() != "filedata\\%d.m2" % row["file"]:
                self.fault("deployed table: model is not the map's", d, "%s, map %d" % (name, row["file"]))
            self.walk_row(row, name, self.d_displays, i)
        self.walk_appendices()
        self.walk_held()
        self.walk_sounds()
        # retail's ModelFileData.LodCount against the LOD skins each walked model's SFID names: the client reads the file, the table is compared for the record
        lod_count = {r["FileDataID"]: r["LodCount"] for r in self.t["ModelFileData"]}
        for name, slots in self.models.cache.items():
            if slots.lods is not None and name.startswith("filedata\\"):
                f = int(name[9:].split(".")[0])
                self.counts["models against ModelFileData"] += 1 if f in lod_count else 0
                self.counts["models whose LOD skins are not ModelFileData's LodCount"] += 1 if f in lod_count and lod_count[f] != slots.lods else 0

    def walk_sounds(self):
        """every sound id of the merged display and model tables against the merged CreatureSoundData"""
        sounds = set()
        for name in ("DBFilesClient\\CreatureSoundData.dbc", APPENDIX + "CreatureSoundData.dbc"):
            d = self._table(name)
            sounds.update(d.ids() if d else ())
        self.counts["sound rows"] = len(sounds)
        for table, column in (("CreatureModelData", 13), ("CreatureDisplayInfo", 2)):
            rows = {}
            for name in ("DBFilesClient\\", APPENDIX):
                for suffix in ((".dbc",) if name != APPENDIX else (".dbc", ".2.dbc", ".3.dbc")):
                    d = self._table(name + table + suffix)
                    for i in range(d.count if d else 0):
                        rows[d.u32(i, 0)] = d.u32(i, column)
            self.counts[table + " rows' sounds walked"] = len(rows)
            for own, sound in rows.items():
                if sound and sound not in sounds:
                    self.fault("%s names sound %d, no CreatureSoundData row" % (table, sound), "%s %d" % (table, own), "")

    def walk_row(self, row, name, table, i):
        extra = self.plan.extra_of(row)
        if row["display"] in self.plan.native:
            self.counts["a race's own display: the component's, not walked"] += 1
        elif extra:
            self.walk_body(row, extra, name)
        elif row["retail"] in self.raceless and not self.before:
            self.counts["a customizable mount's own display, dressed in the defaults"] += 1
            self.walk_body(row, None, name, self.raceless[row["retail"]])
        elif row["file"] in self.body_of_file and not self.before:
            self.counts["bodies with no extra, dressed in the defaults"] += 1
            self.walk_body(row, None, name)
        else:
            self.walk_creature(row, name, table, i)

    def walk_appendices(self):
        """the displays of the mounts' and the transforms' tables no row of 3.3.5's names: retail's own, RetailDisplayOf naming the row"""
        remap = {}
        d = self._table(APPENDIX + "RetailCreatureDisplay.dbc")
        for i in range(d.count):
            remap[d.u32(i, 0)] = d.u32(i, 1)
        done = {r["display"] for r in self.plan.rows}
        merged = {}     # the client merges the tables, a later appendix winning by id
        for suffix in (".dbc", ".2.dbc", ".3.dbc"):
            models = self._table(APPENDIX + "CreatureModelData" + suffix)
            for i in range(models.count if models else 0):
                merged[models.u32(i, 0)] = models.str(i, 2)
        for suffix in (".3.dbc", ".2.dbc", ".dbc"):
            displays = self._table(APPENDIX + "CreatureDisplayInfo" + suffix)
            for i in range(displays.count if displays else 0):
                own = displays.u32(i, 0)
                if own in done:
                    continue
                done.add(own)
                self.counts["displays of the other appendices"] += 1
                name = merged.get(displays.u32(i, 1))
                if not name:
                    self.fault("appendix display names no model row", own, str(displays.u32(i, 1)))
                    continue
                if not name.lower().startswith("filedata\\"):
                    self.counts["appendix displays on a stock path"] += 1
                    self.check_model("appendix stock model", own, name.rsplit(".", 1)[0] + ".m2", set())
                    continue
                row = {"display": own, "retail": remap.get(own, own), "file": int(name[9:].split(".")[0])}
                self.walk_row(row, name, displays, i)

    def report(self, path=None):
        print(dict(self.counts))
        print("quiet (an empty slot on an alpha or alpha-add batch adds nothing, as retail):", dict(self.quiet))
        total = 0
        for kind in sorted(self.faults):
            print("%7d slots, %6d displays  %s" % (self.faults[kind], len(self.displays_of[kind]), kind))
            for e in self.examples[kind][:6]:
                print("          ", e)
            total += self.faults[kind]
        print("FAULTS", total, "displays", len(set().union(*self.displays_of.values())) if self.displays_of else 0)
        if path:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"counts": self.counts, "faults": self.faults, "quiet": self.quiet,
                           "displays": {k: sorted(map(str, v)) for k, v in self.displays_of.items()},
                           "examples": self.examples}, f, indent=0)


def peak_bytes():
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), ("peak", ctypes.c_size_t), ("now", ctypes.c_size_t)] + \
            [("x%d" % i, ctypes.c_size_t) for i in range(6)]
    c = Counters()
    c.cb = ctypes.sizeof(c)
    process = ctypes.windll.kernel32.GetCurrentProcess
    process.restype = ctypes.c_void_p
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(Counters), wintypes.DWORD]
    ctypes.windll.psapi.GetProcessMemoryInfo(process(), ctypes.byref(c), c.cb)
    return c.peak


def main():
    args = sys.argv[1:]
    before = "--before" in args
    path = args[args.index("--json") + 1] if "--json" in args else None
    walk = Walk(before)
    walk.run()
    walk.report(path)
    print("peak working set: %.0f MiB" % (peak_bytes() / 1048576.0))


if __name__ == "__main__":
    main()

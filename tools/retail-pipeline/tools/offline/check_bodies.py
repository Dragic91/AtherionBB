"""Every byte count the client takes on trust stands inside its file: each world tile's chunks, each map object and group, each 3.3.5 model's skin profiles, read as the client's own parsers read them."""
# The list AE left: "tiles' chunk bodies" and the bodies of models and map objects were never scanned for a hidden overrun. check_textures walks names and M2 tables; this walks what
# CMapArea::ProcessIffChunks, CMapChunk::ProcessIffChunks, CMapChunk::CreateRefs, CMapObj's readers, CMapObjGroup::CreateDataPointers and CM2Shared::InitializeSkinProfile believe with no test.
# A retail file (FileData\..., a root with GFID, an MD21 model) goes through CreateRetailDataPointers, ProcessRetailChunks or M2Retail::PrepareSkin, which test as they go: not walked here.
import array
import collections
import os
import re
import struct

import check_textures

BSL = "\\"
TILE = re.compile(r"world\\maps\\[^\\]+\\[^\\]+_\d+_\d+\.adt$")
GROUP = re.compile(r"_\d{3}\.wmo$")
SMCHUNK = 128
HEADER_TAGS = [(0x04, b"NICM", "MCIN"), (0x08, b"XETM", "MTEX"), (0x0C, b"XDMM", "MMDX"), (0x10, b"DIMM", "MMID"), (0x14, b"OMWM", "MWMO"), (0x18, b"DIWM", "MWID"), (0x1C, b"FDDM", "MDDF"), (0x20, b"FDOM", "MODF")]


def u32(data, at):
    return struct.unpack_from("<I", data, at)[0]


def words(blob):
    a = array.array("H")
    a.frombytes(blob[:len(blob) & ~1])
    return a


def longs(blob):
    a = array.array("I")
    a.frombytes(blob[:len(blob) & ~3])
    return a


def tile_faults(data, big_alpha):
    """What CMapArea::ProcessIffChunks and CMapChunk::ProcessIffChunks would read past, or read as something else. The first of each kind."""
    size = len(data)
    if size < 20 + 64 or data[:4] != b"REVM":
        return ["no MVER first"]
    ver = u32(data, 4)
    base = 8 + ver + 8  # the client's header: past MVER and MHDR's own eight
    if base + 64 > size or data[base - 8:base - 4] != b"RDHM":
        return ["no MHDR after MVER"]
    flags = u32(data, base)
    found = {}
    out = []
    for at, tag, label in HEADER_TAGS:
        offset = u32(data, base + at)
        where = base + offset
        if where + 8 > size or data[where:where + 4] != tag:
            out.append("header's %s lands on no %s" % (label, label))
            continue
        length = u32(data, where + 4)
        if where + 8 + length > size:
            out.append("%s runs past the file" % label)
            continue
        found[label] = (where + 8, length)
    if out:
        return out
    if flags & 1:
        offset = u32(data, base + 0x24)
        where = base + offset
        if not offset or where + 8 + 36 > size or data[where:where + 4] != b"OBFM":
            out.append("header's flag 1 and no MFBO")
    mh2o = u32(data, base + 0x28)
    if mh2o:
        where = base + mh2o
        if where + 8 > size or data[where:where + 4] != b"O2HM":
            out.append("header's MH2O lands on no MH2O")
        else:
            length = u32(data, where + 4)
            if where + 8 + length > size:
                out.append("MH2O runs past the file")
            elif length:
                out.extend(mh2o_faults(data, where + 8, length))
    at, length = found["MTEX"]
    if length and data[at + length - 1]:
        out.append("MTEX's last name has no end")
    textures = len([n for n in data[at:at + length].split(b"\0")]) - 1 if length else 0
    mtxf = u32(data, base + 0x2C)
    if mtxf:
        where = base + mtxf
        if where + 8 > size or data[where:where + 4] != b"FXTM":
            out.append("header's MTXF lands on no MTXF")
        elif u32(data, where + 4) < textures * 4 or where + 8 + textures * 4 > size:
            out.append("MTXF shorter than MTEX's names")
    for names, ids, label in (("MMDX", "MMID", "model"), ("MWMO", "MWID", "map object")):
        at, length = found[names]
        idat, idlength = found[ids]
        if length and data[at + length - 1]:
            out.append("%s's last name has no end" % names)
        for value in longs(data[idat:idat + idlength]):
            if value >= length:
                out.append("%s points past %s" % (ids, names))
                break
    model_ids = found["MMID"][1] // 4
    object_ids = found["MWID"][1] // 4
    at, length = found["MDDF"]
    doodads = length // 36
    if length % 36:
        out.append("MDDF not whole rows")
    for i in range(doodads):
        if u32(data, at + i * 36) >= model_ids:
            out.append("MDDF names past MMID")
            break
    at, length = found["MODF"]
    objects = length // 64
    if length % 64:
        out.append("MODF not whole rows")
    for i in range(objects):
        if u32(data, at + i * 64) >= object_ids:
            out.append("MODF names past MWID")
            break
    at, length = found["MCIN"]
    if length < 256 * 16:
        out.append("MCIN short")
        return out
    for i in range(256):
        offset = u32(data, at + i * 16)
        if offset + 8 + SMCHUNK > size or data[offset:offset + 4] != b"KNCM":
            out.append("MCIN's row lands on no MCNK")
            continue
        out.extend(chunk_faults(data, offset, textures, doodads, objects, big_alpha))
    return sorted(set(out))


def chunk_faults(data, offset, textures, doodads, objects, big_alpha):
    """CMapChunk::ProcessIffChunks on first use: MCNR is 448 whatever it says, MCLQ and MCAL are the header's sizes less eight; CreateRefs, CMapRenderChunk's layers."""
    total = u32(data, offset + 4)
    size = len(data)
    head = offset + 8
    if head + total > size:
        return ["an MCNK runs past the file"]
    out = []
    flags, _x, _y, layers, nrefs = struct.unpack_from("<5I", data, head)
    mrefs = u32(data, head + 0x38)
    alpha_size = u32(data, head + 0x28)
    liquid_size = u32(data, head + 0x64)
    emitters = u32(data, head + 0x5C)
    at = head + SMCHUNK
    end = head + total
    seen = {}
    while at < end:
        if at + 8 > end:
            out.append("an MCNK's sub chunk header crosses its end")
            break
        tag = data[at:at + 4]
        length = u32(data, at + 4)
        if tag == b"RNCM":
            length = 448
        elif tag == b"QLCM" and liquid_size > 8:
            length = liquid_size - 8
        elif tag == b"LACM":
            length = alpha_size - 8 if alpha_size >= 8 else length
        if at + 8 + length > size:
            out.append("%s runs past the file" % tag[::-1].decode("latin-1"))
            break
        seen[tag] = (at + 8, length)
        at += 8 + length
    if at > end and at - end > 16:
        out.append("an MCNK's sub chunks cross its end")
    for tag, need, label in ((b"TVCM", 145 * 4, "MCVT"), (b"RNCM", 145 * 3, "MCNR")):
        if tag not in seen:
            out.append("no %s in a chunk" % label)
        elif seen[tag][1] < need:
            out.append("%s short" % label)
    if layers > 4:
        out.append("more than four layers")
    if layers:
        if b"YLCM" not in seen or seen[b"YLCM"][1] < layers * 16:
            out.append("MCLY shorter than the header's layers")
        else:
            at, _ = seen[b"YLCM"]
            mcal = seen.get(b"LACM")
            for i in range(min(layers, 4)):
                texture, lflags, inalpha, _effect = struct.unpack_from("<4I", data, at + i * 16)
                if texture >= textures:
                    out.append("a layer names past MTEX")
                if lflags & 0x100:
                    if mcal is None:
                        out.append("a layer with alpha and no MCAL")
                    elif lflags & 0x200:
                        if not rle_inside(data, mcal[0] + inalpha, mcal[0] + mcal[1]):
                            out.append("a compressed alpha map runs past MCAL")
                    elif inalpha + (4096 if big_alpha else 2048) > mcal[1]:
                        out.append("an alpha map runs past MCAL")
    if nrefs or mrefs:
        if b"FRCM" not in seen or seen[b"FRCM"][1] < (nrefs + mrefs) * 4:
            out.append("MCRF shorter than the header's references")
        else:
            refs = longs(data[seen[b"FRCM"][0]:seen[b"FRCM"][0] + (nrefs + mrefs) * 4])
            if nrefs and max(refs[:nrefs]) >= doodads:
                out.append("MCRF names past MDDF")
            if mrefs and max(refs[nrefs:]) >= objects:
                out.append("MCRF names past MODF")
    elif b"FRCM" not in seen:
        out.append("no MCRF in a chunk")
    if emitters and (b"ESCM" not in seen or seen[b"ESCM"][1] < emitters * 28):
        out.append("MCSE shorter than the header's emitters")
    liquids = bin(flags & 0x3C).count("1")
    if liquids and liquid_size > 8 and (b"QLCM" not in seen or seen[b"QLCM"][1] < liquids * 804):
        out.append("MCLQ shorter than its flags' liquids")
    return out


def rle_inside(data, at, end):
    """MCAL's compressed form, 4096 samples: every run's bytes inside the chunk."""
    written = 0
    while written < 4096:
        if at >= end:
            return False
        control = data[at]
        at += 1
        count = control & 0x7F
        if control & 0x80:
            at += 1
        else:
            at += count
        if at > end:
            return False
        written += count
        if not count:
            return False
    return True


def mh2o_faults(data, at, length):
    """Liquid::CAreaData: offsets from MH2O's data."""
    if length < 256 * 12:
        return ["MH2O shorter than its 256 rows"]
    out = []
    for i in range(256):
        instances, count, attributes = struct.unpack_from("<3I", data, at + i * 12)
        if count:
            if instances + count * 24 > length:
                out.append("an MH2O row's instances run past it")
                continue
            for k in range(count):
                _kind, _lvf, _low, _high, x, y, w, h, exists, vertices = struct.unpack_from("<HHff4BII", data, at + instances + k * 24)
                if x + w > 8 or y + h > 8:
                    out.append("an MH2O instance past its chunk's eight tiles")
                if exists > length or vertices > length:
                    out.append("an MH2O instance's data past it")
        if attributes and attributes + 16 > length:
            out.append("an MH2O row's attributes past it")
    return out


def root_facts(data):
    """(facts, problems) of a 3.3.5 map object root: what its groups may name, by CMapObj's chunks."""
    parts = {}
    for tag, at, length in check_textures.chunks(data):
        if at + length > len(data):
            return None, ["a chunk runs past the file"]
        parts.setdefault(tag, (at, length))
    if b"DIFG" in parts or b"DHOM" not in parts:
        return None, []  # retail's root: LoadRetail
    out = []
    at, length = parts[b"DHOM"]
    if length < 64:
        return None, ["MOHD short"]
    _materials, groups, portals = struct.unpack_from("<3I", data, at)
    # the client counts materials, doodads and lights by their chunks' sizes (CMapObj::ReadChunks), groups and portals by the header too
    materials = parts[b"TMOM"][1] // 64 if b"TMOM" in parts else 0
    lights = parts[b"TLOM"][1] // 48 if b"TLOM" in parts else 0
    actual_doodads = parts[b"DDOM"][1] // 40 if b"DDOM" in parts else 0
    for tag, count, row, label in ((b"IGOM", groups, 32, "MOGI"), (b"TPOM", portals, 20, "MOPT")):
        if count and (tag not in parts or parts[tag][1] < count * row):
            out.append("%s shorter than MOHD's count" % label)
    if b"NDOM" in parts and b"DDOM" in parts:
        names = parts[b"NDOM"][1]
        at, length = parts[b"DDOM"]
        for i in range(length // 40):
            if (u32(data, at + i * 40) & 0xFFFFFF) >= names:
                out.append("MODD names past MODN")
                break
    if b"SDOM" in parts:
        at, length = parts[b"SDOM"]
        for i in range(length // 32):
            start, count = struct.unpack_from("<II", data, at + i * 32 + 20)
            if start + count > actual_doodads:
                out.append("MODS's set past MODD")
                break
    if b"TPOM" in parts and b"VPOM" in parts:
        at, length = parts[b"TPOM"]
        vertices = parts[b"VPOM"][1] // 12
        for i in range(length // 20):
            start, count = struct.unpack_from("<HH", data, at + i * 20)
            if start + count > vertices:
                out.append("MOPT's portal past MOPV")
                break
    if b"RPOM" in parts:
        at, length = parts[b"RPOM"]
        for i in range(length // 8):
            portal, group = struct.unpack_from("<HH", data, at + i * 8)
            if portal >= portals or group >= groups:
                out.append("MOPR names past its portals or groups")
                break
    if b"XTOM" in parts and b"TMOM" in parts:
        names = parts[b"XTOM"][1]
        at, length = parts[b"TMOM"]
        for i in range(length // 64):
            # CMapObj::CreateMaterial: m_texture1 always, m_texture2 for shaders 3, 5, 6 and above 6; m_texture3 is not read
            shader, first, second = u32(data, at + i * 64 + 4), u32(data, at + i * 64 + 0x0C), u32(data, at + i * 64 + 0x18)
            if first > names or (shader not in (0, 1, 2, 4) and second > names):
                out.append("MOMT's texture past MOTX")
                break
    return {"materials": materials, "groups": groups, "doodads": actual_doodads, "lights": lights}, out


def group_faults(data, facts):
    """CMapObjGroup::CreateDataPointers takes six chunks in order by their sizes alone, CreateOptionalDataPointers the rest by flags; tags here say whether that walk stays on them."""
    size = len(data)
    if size < 20 + 68 or data[:4] != b"REVM" or data[12:16] != b"PGOM":
        return ["no MVER, MOGP"]
    flags = u32(data, 20 + 8)
    at = 20 + 68
    out = []
    parts = {}

    def take(tag, label):
        nonlocal at
        if at + 8 > size or data[at:at + 4] != tag:
            out.append("the walk by sizes lands on no %s" % label)
            return None
        length = u32(data, at + 4)
        if at + 8 + length > size:
            out.append("%s runs past the file" % label)
            return None
        part = (at + 8, length)
        at += 8 + length
        return part

    for tag, label in ((b"YPOM", "MOPY"), (b"IVOM", "MOVI"), (b"TVOM", "MOVT"), (b"RNOM", "MONR"), (b"VTOM", "MOTV"), (b"ABOM", "MOBA")):
        part = take(tag, label)
        if part is None:
            return out
        parts[label] = part
    vertices = parts["MOVT"][1] // 12
    indices = parts["MOVI"][1] // 2
    faces = indices // 3
    if parts["MOPY"][1] // 2 != faces:
        out.append("MOPY's rows are not MOVI's triangles")
    if parts["MONR"][1] // 12 != vertices:
        out.append("MONR's rows are not MOVT's")
    if parts["MOTV"][1] // 8 != vertices:
        out.append("MOTV's rows are not MOVT's")
    if indices:
        table = words(data[parts["MOVI"][0]:parts["MOVI"][0] + indices * 2])
        if max(table) >= vertices:
            out.append("MOVI names past MOVT")
    bat, blen = parts["MOBA"]
    for i in range(blen // 24):
        start, count, first, last, _f, texture = struct.unpack_from("<IHHHBB", data, bat + i * 24 + 12)
        if start + count > indices:
            out.append("a batch runs past MOVI")
        if count and last >= vertices:
            out.append("a batch's vertices run past MOVT")
        if facts and texture != 255 and texture >= facts["materials"]:
            out.append("a batch names past MOMT")
    # flag order, CreateOptionalDataPointers
    if flags & 0x200:
        part = take(b"RLOM", "MOLR")
        if part is None:
            return sorted(set(out))
        if facts and part[1] and max(words(data[part[0]:part[0] + part[1]])) >= facts["lights"]:
            out.append("MOLR names past MOLT")
    if flags & 0x800:
        part = take(b"RDOM", "MODR")
        if part is None:
            return sorted(set(out))
        if facts and part[1] and max(words(data[part[0]:part[0] + part[1]])) >= facts["doodads"]:
            out.append("MODR names past MODD")
    if flags & 0x1:
        nodes = take(b"NBOM", "MOBN")
        leaves = take(b"RBOM", "MOBR") if nodes else None
        if leaves is None:
            return sorted(set(out))
        count = nodes[1] // 16
        total = leaves[1] // 2
        for i in range(count):
            _f, negative, positive, nfaces, first = struct.unpack_from("<HhhHI", data, nodes[0] + i * 16)
            if negative >= count or positive >= count:
                out.append("a BSP node names past MOBN")
            if first + nfaces > total:
                out.append("a BSP node's faces run past MOBR")
        if total and max(words(data[leaves[0]:leaves[0] + leaves[1]])) >= faces:
            out.append("MOBR names past MOVI's triangles")
    if flags & 0x400:
        for label in ("first", "second", "third", "fourth"):
            if at + 8 > size or at + 8 + u32(data, at + 4) > size:
                out.append("a portal's %s chunk runs past the file" % label)
                return sorted(set(out))
            at += 8 + u32(data, at + 4)
    if flags & 0x4:
        part = take(b"VCOM", "MOCV")
        if part is None:
            return sorted(set(out))
        if part[1] // 4 < vertices:
            out.append("MOCV shorter than MOVT")
    if flags & 0x1000:
        if at + 8 + 30 > size or data[at:at + 4] != b"QILM":
            out.append("the walk by sizes lands on no MLIQ")
            return sorted(set(out))
        vx, vy, tx, ty = struct.unpack_from("<4I", data, at + 8)
        following = at + 8 + 30 + 8 * vx * vy + tx * ty
        if following > size:
            out.append("MLIQ's verts and tiles run past the file")
            return sorted(set(out))
        at = following
    if flags & 0x20000:
        return sorted(set(out))  # MORI, MORB: triangle strips, s_enableTriangleStrips; the client's walk leaves the chunks here
    if flags & 0x2000000:
        part = take(b"VTOM", "the second MOTV")
        if part is None:
            return sorted(set(out))
    if flags & 0x1000000:
        part = take(b"VCOM", "the second MOCV")
        if part is None:
            return sorted(set(out))
    return sorted(set(out))


def skin_faults(skin, model):
    """CM2Shared::FinishLoadingSkinProfile's M2Init tests the arrays' ends and no value; InitializeSkinProfile and what follows index with every one."""
    size = len(skin)
    if size < 48 or skin[:4] != b"SKIN":
        return ["no SKIN"]
    out = []
    tables = {}
    for at, row, label in ((4, 2, "vertices"), (12, 2, "indices"), (20, 4, "bones"), (28, 48, "sections"), (36, 24, "batches")):
        count, offset = struct.unpack_from("<II", skin, at)
        if count and offset + count * row > size:
            return ["%s past the file: the client refuses the profile, the model does not draw" % label]
        tables[label] = (count, offset)
    nverts, overts = tables["vertices"]
    if nverts and max(words(skin[overts:overts + nverts * 2])) >= model["vertices"]:
        out.append("a skin vertex names past the model's")
    nindex, oindex = tables["indices"]
    if nindex and max(words(skin[oindex:oindex + nindex * 2])) >= nverts:
        out.append("an index names past the skin's vertices")
    nbones, obones = tables["bones"]
    if nbones < nverts:
        out.append("the skin's bones shorter than its vertices")
    nsections, osections = tables["sections"]
    for i in range(nsections):
        ident, vstart, vcount, istart, icount, _bcount, combo, influences = struct.unpack_from("<IHHHHHHH", skin, osections + i * 48)
        if vstart + vcount > nverts:
            out.append("a section's vertices run past the skin's")
            continue
        wide = (ident & 0xFFFF0000) | istart
        start = wide if wide != istart and wide <= nindex and icount <= nindex - wide else istart
        if start + icount > nindex:
            out.append("a section's indices run past the skin's")
        if influences > 4:
            out.append("a section of more than four influences")
        elif vcount and nbones >= vstart + vcount and influences:
            for k in range(influences):
                if combo + max(skin[obones + vstart * 4 + k:obones + (vstart + vcount) * 4:4]) >= model["combos"]:
                    out.append("a vertex's bone names past the model's lookup")
                    break
    nbatches, obatches = tables["batches"]
    for i in range(nbatches):
        section, _geoset, color, material, layer, textures, texture, coord, weight, transform = struct.unpack_from("<10H", skin, obatches + i * 24 + 4)
        if section >= nsections:
            out.append("a batch names past the sections")
        if layer > i:
            out.append("a batch's layer goes before the first batch")
        if material >= model["materials"]:
            out.append("a batch names past the materials")
        # Each lookup is read at index + i for i below the count with no test (CM2SceneRender, M2Shared); what it answers is tested against its table where it is used.
        # Past the lookup and inside the file reads the next table's bytes, Blizzard's own files do it: past the file reads what is not ours.
        if texture + textures > model["texture combos room"]:
            out.append("a batch's textures read past the file")
        if coord != 0xFFFF and coord + textures > model["coord combos room"]:
            out.append("a batch's coords read past the file")
        if transform != 0xFFFF and transform + textures > model["transform combos room"]:
            out.append("a batch's transforms read past the file")
        # m_textureWeights[m_textureWeightCombos[index]], M2Model.cpp 2310 and its copies, for any batch with a texture: no test on either
        if textures:
            combos = model["weight table"]
            if weight >= len(combos):
                out.append("a batch's weight reads past the file")
            elif combos[weight] >= model["weights"]:
                out.append("a batch's weight lookup names past the weights")
    return sorted(set(out))


def run(result, shared):
    chain = shared.chain
    reader = check_textures.Reader(chain)
    where = chain.where()
    faults = collections.defaultdict(lambda: collections.defaultdict(list))
    walked = collections.Counter()

    def layer(key):
        path = chain.order[where[key]]
        parent = os.path.basename(os.path.dirname(path)).lower()
        if parent == "atherion":
            return "ours"
        return "reforged" if re.match(r"patch-[a-z]\.mpq$", os.path.basename(path), re.I) else "stock"

    def read(key):
        handle = reader.open(key)
        if handle is None:
            return None
        try:
            return handle.read(0, handle.size)
        finally:
            handle.close()

    def report(kind, key, problems):
        who = layer(key)
        for problem in problems:
            faults[who][kind + ": " + problem].append(key)

    # the big-alpha rule of a map: its WDT's MPHD flags, CMap::LoadWdt; 0x4 is 4096 samples
    big = {}

    def big_alpha(key):
        folder = key.rsplit(BSL, 1)[0]
        if folder not in big:
            stem = folder.rsplit(BSL, 1)[1]
            wdt = chain.read(folder + BSL + stem + ".wdt")
            flags = 0
            if wdt:
                for tag, at, length in check_textures.chunks(wdt):
                    if tag == b"DHPM" and length >= 4:
                        flags = u32(wdt, at)
                        break
            big[folder] = bool(flags & 0x84)
        return big[folder]

    def listed_by_wdt(key):
        folder, leaf = key.rsplit(BSL, 1)
        wdt = chain.read(folder + BSL + folder.rsplit(BSL, 1)[1] + ".wdt")
        x, y = leaf[:-4].split("_")[-2:]
        for tag, at, length in check_textures.chunks(wdt or b""):
            if tag == b"NIAM":
                return bool(u32(wdt, at + (int(y) * 64 + int(x)) * 8) & 1)
        return False

    keys = sorted(where)
    for key in keys:
        if TILE.search(key):
            data = read(key)
            if data is None:
                # Patch-3 lays delete markers on old tiles the WDT no longer lists: gone for the client too
                if listed_by_wdt(key):
                    report("tile", key, ["its WDT lists it and it does not open"])
                else:
                    walked["tiles a patch's marker deleted, no WDT lists them"] += 1
                continue
            walked[layer(key) + " tiles"] += 1
            report("tile", key, tile_faults(data, big_alpha(key)))
    for key in keys:
        if key.endswith(".wmo") and not key.startswith("filedata" + BSL) and not GROUP.search(key):
            data = read(key)
            if data is None:
                report("map object", key, ["does not open"])
                continue
            facts, problems = root_facts(data)
            report("map object", key, problems)
            if facts is None:
                if not problems:
                    walked["retail map object roots, by LoadRetail: not walked"] += 1
                continue
            walked[layer(key) + " map object roots"] += 1
            stem = key[:-4]
            for i in range(facts["groups"]):
                group = "%s_%03d.wmo" % (stem, i)
                if group not in where:
                    continue
                body = read(group)
                if body is None:
                    report("group", group, ["does not open"])
                    continue
                walked[layer(group) + " map object groups"] += 1
                report("group", group, group_faults(body, facts))
    for key in keys:
        if key.endswith(".m2") and not key.startswith("filedata" + BSL):
            handle = reader.open(key)
            if handle is None:
                continue
            try:
                head = handle.read(0, 0xA0)
                if head[:4] != b"MD20" or len(head) < 0xA0:
                    walked["retail models, by M2Retail::PrepareSkin: not walked"] += 1
                    continue
                room = lambda at: max(0, handle.size - u32(head, at + 4)) // 2
                model = {"vertices": u32(head, 0x3C), "materials": u32(head, 0x70), "combos": u32(head, 0x78), "weights": u32(head, 0x58), "texture combos room": room(0x80), "coord combos room": room(0x88), "transform combos room": room(0x98),
                         "weight table": words(handle.read(u32(head, 0x94), handle.size))}
            finally:
                handle.close()
            walked[layer(key) + " models"] += 1
            for i in range(min(u32(head, 0x44), 8)):
                skin = "%s%02d.skin" % (key[:-3], i)
                if skin not in where:
                    continue
                data = read(skin)
                if data is None:
                    report("skin", skin, ["does not open"])
                    continue
                walked[layer(skin) + " skin profiles"] += 1
                report("skin", skin, skin_faults(data, model))
    reader.close()

    for key, value in sorted(walked.items()):
        result.note("%-54s %d" % (key, value))
    path = os.path.join(check_textures.common.PIPELINE, "out", "offline", "bodies_found.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for who, table in sorted(faults.items()):
            for problem, names in sorted(table.items()):
                f.write("%s\t%s\t%d\t%s\n" % (who, problem, len(names), " ".join(names[:50])))
                # Stock's files are what the 32-bit client read for years: the kind is counted, its file is listed. Reforged's and ours were never read by the client they were made for in this form.
                if who == "stock":
                    result.note("stock's own %s: %d files, such as %s" % (problem, len(names), names[0]))
                else:
                    result.fault("%s, %s: %d files, such as %s" % (who, problem, len(names), names[0]))
    result.cannot("Retail's formats are tested as the client reads them and not walked here. A value inside its bounds and wrong (a bone that exists, the wrong one) is not seen. MCLQ's and MH2O's vertices are bounded by their offsets, not their formats' sizes.")

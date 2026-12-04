"""Retail's M3: every chunk of every file, every material to its textures and programs, as retail's loader reads them (LR28).

  python tools/retail_m3_check.py            walk all of them, one line each, and the totals; exit 1 on a fault
  python tools/retail_m3_check.py --mutate   the same walk over mutated copies: each mutation must fail, or exit 1

Addresses are macOS 12.1.0.69933, Engine/Source/Model3 and ShaderEffect:
  0x1011289a0 ParseChunksPreLoad, 0x10112bc40 LoadMeshData, 0x1011290f0 Initialize, 0x10120c170 the library,
  0x1010a7380 a shader record, 0x1010a4990 a material record, 0x1010a66d0 a parameter block, 0x1010a6120 a layout,
  0x10121aae0 what a layout binds, 0x101191bf0 a particle chunk.

A chunk this tool does not know is a fault: nothing passes by being skipped. What a file does not hold (M3ST, M3VS, M3EP, M3PT, VWTS,
VIBP, VCL0, VCL1, UV past those used) is counted as held by no file: a reader of those has no retail data to be proven on.
"""
import collections
import ctypes
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402

MODELS = (5916032, 6648661, 6655655, 7267179, 7267181, 7267182, 7267183, 7267184, 7879846)
UNLISTED_LIBRARIES = (4549878, 4852496, 5846319, 6022682)
# 0x103522e20 by the tag's place in 0x103522de0
FORMATS = {b"1F32": 4, b"2F32": 8, b"3F32": 12, b"4F32": 16, b"2F16": 4, b"4F16": 8, b"U10N": 4, b"1U32": 4, b"1U16": 2, b"4U16": 8,
           b"4U08": 4, b"4U8N": 4}
STREAMS = {b"VPOS": 0, b"VNML": 1, b"VTAN": 2, b"VUV0": 3, b"VUV1": 4, b"VUV2": 5, b"VUV3": 6, b"VUV4": 7, b"VUV5": 8, b"VCL0": 9, b"VCL1": 10}
MESH_OTHER = {b"M3VR", b"VWTS", b"VIBP", b"VSTR", b"VINX", b"LODS", b"VGEO", b"RBAT"}
TOP = {b"M3DT", b"M3SI", b"MES3", b"M3CL", b"M3XF", b"M3ST", b"M3VS", b"M3EP", b"M3PT"}
PARTICLE = {b"P3DT", b"SHDR", b"MALS", b"MALI", b"MAIN", b"EMIS", b"BURS"}
# 0x103522010: a parameter's bytes by the low five bits of its type
TYPE_SIZE = [4, 8, 12, 16, 32, 48, 64, 4, 8, 12, 16, 32, 48, 64, 4, 8, 12, 16, 32, 48]
# 0x1035220c0: an element's bytes in an array of that type
TYPE_ELEMENT = [16, 16, 16, 16, 32, 48, 64, 16, 16, 16, 16, 32, 48, 64, 16, 16, 16, 16, 32, 48]
BLEND = [0, 2, 4, 7, 1, 0, 0, 0, 1, 1, 1, 2, 2, 3, 4, 2, 0, 0, 2, 3, 4, 5, 6, 7, 0, 1, 2, 3, 4, 5, 6, 7]    # dword_103522570


class Fault(Exception):
    pass


def need(ok, why):
    if not ok:
        raise Fault(why)


def u32(data, at):
    need(0 <= at and at + 4 <= len(data), "a word past the end at %d" % at)
    return struct.unpack_from("<I", data, at)[0]


def u64(data, at):
    need(0 <= at and at + 8 <= len(data), "a quad past the end at %d" % at)
    return struct.unpack_from("<Q", data, at)[0]


def chunks16(data, known, where):
    """0x1011289a0: {magic, size past the header, word, word}, each inside the whole; a chunk past the end stops retail's walk with a fail"""
    p, out = 0, []
    while p < len(data):
        need(p + 16 <= len(data), "%s: a torn header at %d" % (where, p))
        magic, size, a, b = struct.unpack_from("<4sIII", data, p)
        need(p + 16 + size <= len(data), "%s: %r runs past the end" % (where, magic))
        need(magic in known, "%s: unknown chunk %r" % (where, magic))
        out.append((magic, data[p + 16:p + 16 + size], a, b))
        p += 16 + size
    return out


def table(block, at, count, size, base):
    """Bytes of count records of a size, at a word offset from the base; every one inside it"""
    start = 4 * at
    need(start + count * size <= len(base), "a table of %d at word %d runs past %d bytes" % (count * size, at, len(base)))
    return base[start:start + count * size]


def param_block(data, at, base, size=72):
    """0x1010a66d0. size 64 is an m3IS record before version 4: no flags word"""
    need(at + size <= len(data), "a parameter block past the end")
    state, mask, count, total = struct.unpack_from("<QQII", data, at)
    hashes, types, offsets, values = struct.unpack_from("<4I", data, at + 24)
    tex_count, tex_hashes, tex_values = struct.unpack_from("<3I", data, at + 40)
    samp_count, samp_hashes, samp_values = struct.unpack_from("<3I", data, at + 52)
    flags = struct.unpack_from("<I", data, at + 64)[0] if size >= 72 else 0
    params = {}
    for i in range(count):
        h = struct.unpack_from("<Q", table(None, hashes, count, 8, base), i * 8)[0]
        t = struct.unpack_from("<H", table(None, types, count, 2, base), i * 2)[0]
        o = struct.unpack_from("<I", table(None, offsets, count, 4, base), i * 4)[0]
        kind, array = t & 31, t >> 5
        need(kind < len(TYPE_SIZE), "a parameter of type %d" % kind)
        n = TYPE_ELEMENT[kind] * array if array else TYPE_SIZE[kind]
        need(4 * (values + o) + n <= len(base), "a parameter's value past the end")
        params[h] = (kind, array, base[4 * (values + o):4 * (values + o) + n])
    textures = {}
    for i in range(tex_count):
        h = struct.unpack_from("<Q", table(None, tex_hashes, tex_count, 8, base), i * 8)[0]
        textures[h] = struct.unpack_from("<I", table(None, tex_values, tex_count, 4, base), i * 4)[0]
    samplers = {}
    for i in range(samp_count):
        h = struct.unpack_from("<Q", table(None, samp_hashes, samp_count, 8, base), i * 8)[0]
        samplers[h] = struct.unpack_from("<I", table(None, samp_values, samp_count, 4, base), i * 4)[0]
    return {"state": state, "mask": mask, "params": params, "textures": textures, "samplers": samplers, "flags": flags}


def layout(data, at, base):
    """0x1010a6120, and 0x10121aae0 for what its pairs mean: (slot, index) for the vertex and pixel programs"""
    n, cb_at, vs_cb, ps_cb, vs_n, ps_n = struct.unpack_from("<IIIIHH", data, at)
    buffers = []
    for i in range(n):
        need(4 * cb_at + 24 * (i + 1) <= len(base), "a constant buffer record past the end")
        count, size, hashes, types, offsets, zero = struct.unpack_from("<6I", base, 4 * cb_at + 24 * i)
        names = {}
        for k in range(count):
            h = struct.unpack_from("<Q", table(None, hashes, count, 8, base), k * 8)[0]
            t = struct.unpack_from("<H", table(None, types, count, 2, base), k * 2)[0]
            o = struct.unpack_from("<I", table(None, offsets, count, 4, base), k * 4)[0]
            need(t & 31 < len(TYPE_SIZE), "a constant of type %d" % (t & 31))
            need(4 * o + TYPE_SIZE[t & 31] <= size or t >> 5, "a constant outside its buffer")
            names[h] = (t & 31, t >> 5, 4 * o)
        buffers.append({"size": size, "names": names})
    tex_n, tex_hashes = struct.unpack_from("<II", data, at + 20)
    vs_t, ps_t, vs_t_n, ps_t_n = struct.unpack_from("<IIHH", data, at + 32)
    samp_n, samp_hashes = struct.unpack_from("<II", data, at + 44)
    vs_s, ps_s, vs_s_n, ps_s_n = struct.unpack_from("<IIHH", data, at + 56)

    def pairs(where, count, limit):
        raw = table(None, where, count, 2, base)
        out = [(raw[i], raw[i + 1]) for i in range(0, len(raw), 2)]
        need(all(index < limit for _, index in out), "a binding of an index past %d" % limit)
        return out

    def names(where, count):
        return [struct.unpack_from("<Q", table(None, where, count, 8, base), i * 8)[0] for i in range(count)]

    return {"buffers": buffers, "vs_cb": pairs(vs_cb, vs_n, max(n, 1)), "ps_cb": pairs(ps_cb, ps_n, max(n, 1)),
            "textures": names(tex_hashes, tex_n), "vs_t": pairs(vs_t, vs_t_n, max(tex_n, 1)), "ps_t": pairs(ps_t, ps_t_n, max(tex_n, 1)),
            "samplers": names(samp_hashes, samp_n), "vs_s": pairs(vs_s, vs_s_n, max(samp_n, 1)), "ps_s": pairs(ps_s, ps_s_n, max(samp_n, 1))}


def library(data):
    """0x10120c170: {magic, version, size in words}"""
    shaders, materials, p = {}, {}, 0
    seen = collections.Counter()
    while p < len(data):
        need(p + 12 <= len(data), "library: a torn header")
        magic, version, words = struct.unpack_from("<4sII", data, p)
        need(words and p + 4 * words <= len(data), "library: %r past the end" % magic)
        base = data[p:p + 4 * words]
        seen[magic] += 1
        count, first = struct.unpack_from("<2I", base, 16)
        if magic == b"m3S2":
            # 0x1010a7800 widens a record of version 3 or less, 168 bytes with no flags in its block, to the 176 of today
            stride, block = (176, 72) if version > 3 else (168, 64)
            for i in range(count):
                at = 4 * first + stride * i
                need(at + stride <= len(base), "library: a shader past the end")
                guid = base[at:at + 16]
                vs, ps = struct.unpack_from("<2I", base, at + 16)
                shaders[guid] = {"vs": vs, "ps": ps, "state": u64(base, at + 24), "layout": layout(base, at + 32, base),
                                 "defaults": param_block(base, at + 104, base, block)}
        elif magic == b"m3M2":
            # 0x10120c590: 96 bytes to version 3, 104 after
            stride, block = (104, 72) if version > 3 else (96, 64)
            for i in range(count):
                at = 4 * first + stride * i
                need(at + stride <= len(base), "library: a material past the end")
                materials[base[at:at + 16]] = {"shader": base[at + 16:at + 32], "block": param_block(base, at + 32, base, block)}
        else:
            raise Fault("library: unknown chunk %r" % magic)
        p += 4 * words
    need(shaders and materials, "library: no shader or no material")
    for guid, m in materials.items():
        need(m["shader"] in shaders, "library: material %s names no shader" % guid.hex())
    return shaders, materials


def instances(body):
    """M3SI: an m3IS block, 88 bytes a record to version 3 and 96 after; 0x1011289a0 widens the older"""
    need(body[:4] == b"m3IS", "M3SI without m3IS")
    version, words, _, count, first = struct.unpack_from("<5I", body, 4)
    need(4 * words <= len(body), "m3IS past its chunk")
    stride = 96 if version > 3 else 88
    out = []
    for i in range(count):
        at = 4 * first + stride * i
        need(at + stride <= len(body), "m3IS: a record past the end")
        lib, guid = u32(body, at), body[at + 4:at + 20]
        out.append({"library": lib, "guid": guid, "block": param_block(body, at + 24, body, 72 if version > 3 else 64)})
    return out


def mesh(body):
    """0x10112bc40. Every count against what it counts."""
    parts = chunks16(body, set(STREAMS) | MESH_OTHER, "MES3")
    tags = collections.Counter(m for m, *_ in parts)
    need(all(n == 1 for n in tags.values()), "MES3: a chunk twice, which 0x10112bc40 refuses")
    get = {m: (b, a, w) for m, b, a, w in parts}
    version = get[b"M3VR"][1]
    need(2 <= version <= 4, "M3VR %d" % version)
    vertices = len(get[b"VPOS"][0]) // 12
    need(struct.pack("<I", get[b"VPOS"][1]) == b"3F32" and len(get[b"VPOS"][0]) % 12 == 0, "VPOS not 3F32")
    streams = {}
    for tag in STREAMS:
        if tag in get:
            fmt = struct.pack("<I", get[tag][1])
            need(fmt in FORMATS, "%r of format %r" % (tag, fmt))
            need(len(get[tag][0]) == vertices * FORMATS[fmt], "%r: %d bytes for %d vertices" % (tag, len(get[tag][0]), vertices))
            streams[tag] = fmt
    need(b"VWTS" not in get or (struct.pack("<I", get[b"VWTS"][1]) in FORMATS and struct.pack("<I", get[b"VWTS"][2]) in FORMATS), "VWTS's formats")
    fmt = struct.pack("<I", get[b"VINX"][1])
    need(fmt == b"1U16", "VINX of format %r" % fmt)
    indices = struct.unpack("<%dH" % (len(get[b"VINX"][0]) // 2), get[b"VINX"][0])
    levels, per = get[b"LODS"][1] + 1, get[b"LODS"][2]
    need(1 <= levels <= 4, "LODS: %d levels" % levels)
    need(len(get[b"LODS"][0]) >= 8 * levels, "LODS: short")
    pairs = struct.unpack_from("<%dI" % (2 * levels), get[b"LODS"][0], 0)
    lods = list(zip(pairs[0::2], pairs[1::2]))
    need(sum(v for v, _ in lods) == vertices, "LODS against VPOS")
    need(0 <= len(indices) - sum(i for _, i in lods) <= 1, "LODS against VINX")
    geo = get[b"VGEO"]
    count = geo[1]
    record = 76 if version > 3 else 36
    need(count == levels * per, "VGEO %d against %d levels of %d" % (count, levels, per))
    need(len(geo[0]) == count * record, "VGEO: %d bytes for %d records of %d" % (len(geo[0]), count, record))
    names = get[b"VSTR"][0]
    geosets, index_base, vertex_base = [], 0, 0
    for i in range(count):
        level = i // per
        _, name, name_size, first_index, index_count, first_vertex, vertex_count = struct.unpack_from("<7I", geo[0], i * record)
        instance = struct.unpack_from("<H", geo[0], i * record + (48 if record == 76 else 28))[0]    # 0x1011290f0 widens +28 to +48
        need(name + name_size <= len(names), "VGEO: a name past VSTR")
        need(first_index + index_count <= lods[level][1], "VGEO %d: indices past its level" % i)
        need(first_vertex + vertex_count <= lods[level][0], "VGEO %d: vertices past its level" % i)
        need(index_count % 3 == 0, "VGEO %d: %d indices" % (i, index_count))
        top = max(indices[index_base + first_index:index_base + first_index + index_count], default=0)
        need(top < lods[level][0], "VGEO %d: index %d past its level's %d vertices" % (i, top, lods[level][0]))
        geosets.append((names[name:name + name_size].decode("latin1"), first_index, index_count, first_vertex, vertex_count, instance))
        if (i + 1) % per == 0:
            index_base += lods[level][1]
            vertex_base += lods[level][0]
    batch = get[b"RBAT"]
    need(len(batch[0]) == batch[1] * 8, "RBAT: %d bytes for %d" % (len(batch[0]), batch[1]))
    batches = [struct.unpack_from("<4H", batch[0], 8 * i) for i in range(batch[1])]
    need(all(b[2] < count for b in batches), "RBAT: a geoset past VGEO")
    return {"version": version, "vertices": vertices, "indices": len(indices), "lods": lods, "per": per, "geosets": geosets, "batches": batches,
            "streams": streams, "skinned": b"VWTS" in get, "binds": b"VIBP" in get, "positions": get[b"VPOS"][0]}


def collision(body):
    """0x10112baf0: {magic, size}: CPOS 12 a piece, CNML 12, CINX u16"""
    p, got = 0, {}
    while p < len(body):
        need(p + 8 <= len(body), "M3CL: a torn header")
        tag, n = struct.unpack_from("<4sI", body, p)
        need(tag in (b"CPOS", b"CNML", b"CINX"), "M3CL: unknown %r" % tag)
        need(p + 8 + n <= len(body), "M3CL: %r past the end" % tag)
        got[tag] = body[p + 8:p + 8 + n]
        p += 8 + n
    need(set(got) == {b"CPOS", b"CNML", b"CINX"}, "M3CL: %s" % sorted(got))
    need(len(got[b"CPOS"]) % 12 == 0 and len(got[b"CNML"]) % 12 == 0 and len(got[b"CINX"]) % 2 == 0, "M3CL: sizes")
    positions = len(got[b"CPOS"]) // 12
    index = struct.unpack("<%dH" % (len(got[b"CINX"]) // 2), got[b"CINX"])
    need(not index or max(index) < positions, "M3CL: an index past CPOS")
    need(len(index) % 3 == 0 and len(got[b"CNML"]) // 12 == len(index) // 3, "M3CL: a normal a triangle")
    return positions, len(index) // 3


def model(data, libraries_read):
    parts = chunks16(data, TOP, "file")
    tags = collections.Counter(m for m, *_ in parts)
    need(tags[b"M3DT"] == 1 and tags[b"M3SI"] == 1 and tags[b"MES3"] == 1, "file: %s" % dict(tags))
    get = {m: (b, a, w) for m, b, a, w in parts}
    header = get[b"M3DT"]
    need(header[1] == 1, "M3DT version %d" % header[1])
    need(len(header[0]) == 88, "M3DT of %d bytes" % len(header[0]))
    flags = u32(header[0], 24)
    box = struct.unpack_from("<6f", header[0], 28)
    second = struct.unpack_from("<6f", header[0], 56)
    emitters = header[0][84]
    need(not emitters or flags & 8, "M3DT: particles but no flag, 0x1011289a0's failure")
    need(all(box[i] <= box[i + 3] for i in range(3)), "M3DT: an inside-out box")
    m = mesh(get[b"MES3"][0])
    mats = instances(get[b"M3SI"][0])
    need(all(b[3] < len(mats) for b in m["batches"]), "RBAT: a material past M3SI")
    transforms = [(1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)]
    if b"M3XF" in get:
        n = get[b"M3XF"][1]
        need(n >= 1 and len(get[b"M3XF"][0]) == 64 * n, "M3XF: %d bytes for %d" % (len(get[b"M3XF"][0]), n))
        transforms = [struct.unpack_from("<16f", get[b"M3XF"][0], 64 * i) for i in range(n)]
    need(max((g[5] for g in m["geosets"]), default=0) < len(transforms), "VGEO: a transform past M3XF")
    # M3DT's box is LOD 0's positions through the transforms: this is how a changed coordinate shows
    lo = [1e30] * 3
    hi = [-1e30] * 3
    positions = struct.unpack("<%df" % (3 * m["lods"][0][0]), m["positions"][:12 * m["lods"][0][0]])
    per = m["per"]
    for g in m["geosets"][:per]:
        t = transforms[g[5]]
        for v in range(g[3], g[3] + g[4]):
            x, y, z = positions[3 * v:3 * v + 3]
            for k in range(3):
                w = x * t[k] + y * t[4 + k] + z * t[8 + k] + t[12 + k]
                lo[k], hi[k] = min(lo[k], w), max(hi[k], w)
    need(all(abs(lo[k] - box[k]) < 0.01 and abs(hi[k] - box[3 + k]) < 0.01 for k in range(3)),
         "M3DT's box %s against the first level's %s" % (["%.3f" % v for v in box], ["%.3f" % v for v in lo + hi]))
    need(bool(flags & 2) == (b"M3CL" in get), "M3DT's flag 2 against M3CL")
    collide = collision(get[b"M3CL"][0]) if b"M3CL" in get else (0, 0)
    resolved = []
    for inst in mats:
        lib = libraries_read(inst["library"])
        need(inst["guid"] in lib[1], "material %s not in library %d" % (inst["guid"].hex(), inst["library"]))
        material = lib[1][inst["guid"]]
        shader = lib[0][material["shader"]]
        # 0x1010a3dd0: the shader's defaults, then the material, then the instance, each over the last
        texture_names = dict(shader["defaults"]["textures"])
        texture_names.update(material["block"]["textures"])
        texture_names.update(inst["block"]["textures"])
        state = shader["defaults"]["state"]
        for block in (material["block"], inst["block"]):
            state = state ^ (block["mask"] & (state ^ block["state"]))
        textures = [texture_names.get(h, 0) for h in shader["layout"]["textures"]]
        need(all(h in shader["layout"]["textures"] for h in texture_names), "a texture parameter no layout holds")
        resolved.append({"vs": shader["vs"], "ps": shader["ps"], "state": state, "blend": state & 31, "cull": (state & 0x300) == 0x100,
                         "textures": textures, "layout": shader["layout"], "library": inst["library"]})
    return {"flags": flags, "box": box, "second": second, "emitters": emitters, "mesh": m, "materials": resolved, "transforms": len(transforms),
            "collision": collide, "tags": tags}


def d3d():
    return ctypes.WinDLL("d3dcompiler_47.dll")


def tafg(data):
    """A shader file: TAFG {tag, first byte, end} of GXSH archives, 05XD the SM5 one"""
    need(data[:4] == b"TAFG", "a program without TAFG")
    count = u32(data, 8)
    need(count < 16, "TAFG: %d archives" % count)
    out = {}
    for i in range(count):
        tag, off, end = struct.unpack_from("<4sII", data, 12 + 12 * i)
        need(off <= end <= len(data), "TAFG: %r past the end" % tag)
        out[tag] = data[off:end]
    return out


def programs(archive):
    """Every DXBC of a GXSH: its zlib blocks inflated, each program cut at its own size, each read back by D3DDisassemble"""
    need(archive[:4] == b"HSXG", "a GXSH without its magic")
    plain, i = bytearray(), 0
    while i < len(archive) - 2:
        if archive[i] == 0x78 and archive[i + 1] in (0x01, 0x5E, 0x9C, 0xDA):
            z = zlib.decompressobj()
            try:
                c = z.decompress(archive[i:])
                if len(c) > 16:
                    plain += c
                    i += len(archive) - i - len(z.unused_data)
                    continue
            except zlib.error:
                pass
        i += 1
    out, p = [], 0
    plain = bytes(plain)
    while True:
        i = plain.find(b"DXBC", p)
        if i < 0:
            return out
        size = u32(plain, i + 24)
        need(size > 32 and i + size <= len(plain), "a DXBC cut short")
        out.append(plain[i:i + size])
        p = i + size


def disassembles(lib, code):
    out = ctypes.c_void_p()
    return lib.D3DDisassemble(code, ctypes.c_size_t(len(code)), 0, None, ctypes.byref(out)) == 0


def walk(read, log=print):
    faults, totals = [], collections.Counter()
    libs, program_counts, textures, blends, formats = {}, {}, collections.Counter(), collections.Counter(), collections.Counter()
    compiler = d3d()
    refused = set()

    def read_library(fid):
        if fid not in libs:
            libs[fid] = library(read(fid))
        return libs[fid]

    for fid in MODELS:
        try:
            m = model(read(fid), read_library)
        except (Fault, struct.error, KeyError, IndexError, retail_cdn.CdnError) as e:
            # a library not in the build: "failed to load mtl3lib" in 0x1011290f0, the model does not Initialize
            faults.append("%d: %s" % (fid, e))
            log("FAULT %d: %s" % (fid, e))
            continue
        totals["models"] += 1
        totals["vertices"] += m["mesh"]["vertices"]
        totals["geosets"] += len(m["mesh"]["geosets"])
        totals["batches"] += len(m["mesh"]["batches"])
        totals["materials"] += len(m["materials"])
        totals["particles"] += m["emitters"]
        totals["skinned"] += m["mesh"]["skinned"]
        totals["collision triangles"] += m["collision"][1]
        for tag, n in m["tags"].items():
            totals["chunk " + tag.decode()] += n
        for tag, f in m["mesh"]["streams"].items():
            formats[(tag.decode(), f.decode())] += 1
        for mat in m["materials"]:
            blends[(mat["blend"], BLEND[mat["blend"]], mat["cull"])] += 1
            for pid in (mat["vs"], mat["ps"]):
                if pid not in program_counts:
                    try:
                        code = programs(tafg(read(pid))[b"05XD"])
                        need(code, "no program in %d" % pid)
                        need(all(disassembles(compiler, c) for c in code), "a program of %d D3DDisassemble refuses" % pid)
                        program_counts[pid] = len(code)
                    except retail_cdn.CdnError as e:
                        if "not in the build" not in str(e):
                            raise Fault("program %d cannot be read: %s" % (pid, e))
                        # 0x1011290f0 asks 0x10003dcf0 for both programs: "missing shader files VS:%d PS:%d", the model fails to Initialize.
                        # Retail refuses this model at this build, so this is counted and is no fault of the walk
                        program_counts[pid] = -1
                    except (Fault, KeyError, struct.error) as e:
                        faults.append("program %d: %s" % (pid, e))
                        program_counts[pid] = 0
                if program_counts[pid] == -1:
                    refused.add(fid)
            for t in mat["textures"]:
                textures[t] += 1
        log("%d: version %d, %d levels, %d vertices, %d geosets, %d batches, %d materials, %d transforms, %d collision triangles, flags %#x" % (
            fid, m["mesh"]["version"], len(m["mesh"]["lods"]), m["mesh"]["vertices"], len(m["mesh"]["geosets"]), len(m["mesh"]["batches"]),
            len(m["materials"]), m["transforms"], m["collision"][1], m["flags"]))
    for fid in UNLISTED_LIBRARIES:
        try:
            read_library(fid)
            totals["unlisted libraries"] += 1
        except (Fault, struct.error, retail_cdn.CdnError) as e:
            log("library %d, named by no model: %s" % (fid, e))
    missing_textures = []
    for t in sorted(textures):
        try:
            if t and read(t)[:4] != b"BLP2":
                faults.append("texture %d is no BLP2" % t)
        except retail_cdn.CdnError:
            missing_textures.append(t)
    if missing_textures:
        faults.append("textures not in the build: %s" % missing_textures)
    log("models retail itself refuses for a program not in the build (0x1011290f0): %s" % sorted(refused))
    log("totals: %s" % dict(totals))
    log("libraries %d; programs %s" % (len(libs), program_counts))
    log("streams: %s" % sorted(formats.items()))
    log("blend (state, table, cull): %s" % sorted(blends.items()))
    log("textures named %d, unset %d: %s" % (len(textures), textures.get(0, 0), sorted(t for t in textures if t)))
    return faults, totals, libs, program_counts, sorted(t for t in textures if t)


def mutations():
    """Each must fail: (name, file, a change to its bytes)"""
    def poke(data, at, value, fmt="<I"):
        out = bytearray(data)
        struct.pack_into(fmt, out, at, value)
        return bytes(out)

    def find(data, tag, skip=0):
        return data.find(tag) + skip

    model0 = MODELS[1]
    yield "chunk size past the end", model0, lambda d: poke(d, 4, 0x7fffffff)
    yield "M3DT version", model0, lambda d: poke(d, 8, 2)
    yield "unknown chunk", model0, lambda d: poke(d, find(d, b"M3CL"), 0x58585858)
    yield "VPOS shortened by format", model0, lambda d: poke(d, find(d, b"VPOS", 8), struct.unpack("<I", b"2F32")[0])
    yield "VNML's format unknown", model0, lambda d: poke(d, find(d, b"VNML", 8), 0x58585858)
    yield "LODS levels", model0, lambda d: poke(d, find(d, b"LODS", 8), 9)
    yield "LODS's first vertex count", model0, lambda d: poke(d, find(d, b"LODS", 16), 7)
    yield "VGEO first index past its level", model0, lambda d: poke(d, find(d, b"VGEO", 16 + 12), 0x100000)
    yield "VGEO count", model0, lambda d: poke(d, find(d, b"VGEO", 8), 500)
    yield "RBAT geoset past VGEO", model0, lambda d: poke(d, find(d, b"RBAT", 16 + 4), 9999, "<H")
    yield "RBAT material past M3SI", model0, lambda d: poke(d, find(d, b"RBAT", 16 + 6), 99, "<H")
    yield "an index past its vertices", model0, lambda d: poke(d, find(d, b"VINX", 16), 0xFFFF, "<H")
    yield "a coordinate moved past the box", model0, lambda d: poke(d, find(d, b"VPOS", 16), 1000.0, "<f")
    yield "M3XF count", model0, lambda d: poke(d, find(d, b"M3XF", 8), 3)
    yield "M3CL index", model0, lambda d: poke(d, find(d, b"CINX", 8), 0xFFFF, "<H")
    yield "a material naming another library", model0, lambda d: poke(d, find(d, b"m3IS", 24), 5916032 + 1)
    yield "a material's GUID", model0, lambda d: poke(d, find(d, b"m3IS", 28), 0x12345678)
    yield "particles without the flag", model0, lambda d: poke(d, 16 + 84, 3, "<B")
    yield "M3CL flag cleared", model0, lambda d: poke(d, 16 + 24, 0x11)


def library_mutations():
    lib0 = 6649074
    def poke(data, at, value, fmt="<I"):
        out = bytearray(data)
        struct.pack_into(fmt, out, at, value)
        return bytes(out)
    yield "library chunk words", lib0, lambda d: poke(d, 8, 0x7fffffff)
    yield "library: material's shader", lib0, lambda d: poke(d, d.find(b"m3M2") + 40, 0x77777777)
    yield "library: a shader's layout past the end", lib0, lambda d: poke(d, 0x18 + 32 + 4, 0x7ffffff)
    yield "library: a parameter block past the end", lib0, lambda d: poke(d, 0x18 + 104 + 24, 0x7ffffff)
    yield "library: an unknown chunk", lib0, lambda d: poke(d, d.find(b"m3M2"), 0x58585858)


def program_mutations():
    prog = 6311225
    def poke(data, at, value, fmt="<I"):
        out = bytearray(data)
        struct.pack_into(fmt, out, at, value)
        return bytes(out)
    yield "program: TAFG's magic", prog, lambda d: poke(d, 0, 0x58585858)
    yield "program: 05XD past the end", prog, lambda d: poke(d, 20, 0x7fffffff)
    yield "program: GXSH's magic", prog, lambda d: poke(d, 36, 0x58585858)


def main():
    cache = {}

    def read(fid):
        if fid not in cache:
            cache[fid] = retail_cdn.read(fid)
        return cache[fid]

    if "--mutate" in sys.argv:
        survived = []
        for name, fid, change in list(mutations()) + list(library_mutations()) + list(program_mutations()):
            def changed(f, fid=fid, change=change):
                return change(read(f)) if f == fid else read(f)
            faults, *_ = walk(changed, log=lambda *_: None)
            print("%-45s %s" % (name, "fails: %s" % faults[0][:90] if faults else "SURVIVED"))
            if not faults:
                survived.append(name)
        print("mutations that survived: %d" % len(survived))
        return 1 if survived else 0
    faults, *_ = walk(read)
    for f in faults:
        print("FAULT", f)
    print("faults: %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

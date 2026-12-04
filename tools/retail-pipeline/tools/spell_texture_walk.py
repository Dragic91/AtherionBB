"""What every texture slot of every model a realm spell reaches is painted with, resolved the way the client resolves it, each fall back, gap and
difference from retail counted by its cause and ranked by the spells it reaches. docs/ledger/LR45.md.

  python -I pipeline/tools/spell_texture_walk.py [--out <file>] [--check]     the counts by cause, rows named; --check exits 1 on a fault
  python -I pipeline/tools/spell_texture_walk.py --fast                        no self-test. Each run walks again on mutated input (every TXID gone,
                                                                              every TXID moved, the client's fixes taken out) and must see each

Reach: spell_flat_walk.reach(): the deployed rule's visuals of 3.3.5's Spell.dbc and what a cast may swap to, each kit and missile, then GPID and RPID children.
For every model: its texture table (type, flags, TXID or name), each batch's slots (the first skin, its texture count), each emitter's textures (one, or three
5-bit indices under flag 0x10000000), each ribbon's. Each slot is resolved as the client does it:
  type 0         TXID's FileDataID as FileData\\<id>.blp (M2Retail.cpp), else the name; the file in the archive chain, its BLP header as Texture.cpp takes it
  type 2, 11-13  filled by the effect names that make the model (SpellVisuals.cpp EffectName and DressEffectModel: a display's skins on 11 to 13, TextureFileDataID
                 on 2 and 11, an item's texture on 2), else empty
  any other      empty: nothing in a spell's path fills it
What an empty slot draws is the user's: a batch retail's solid (M2RetailRender.cpp EmptySlotTexture, 0x1010f8540), an emitter or ribbon the engine's white
(M2Shared.cpp: TextureCreateSolid white for a slot with no file).
"""
import argparse
import collections
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import common  # noqa: E402

BSL = common.BSL
R_TEXTURE, R_RIBBON = 16, 176
FLOOR_MODELS, FLOOR_SLOTS = 2000, 15000      # as walked 2026-11-06: fewer read is a pass that read nothing
PIXEL = {0: "DXT1", 1: "DXT3", 2: "ARGB8888", 3: "ARGB1555", 4: "ARGB4444", 5: "RGB565", 6: "A8", 7: "DXT5", 8: "unspecified", 9: "ARGB2565", 11: "BC5"}


def u16(b, at):
    return struct.unpack_from("<H", b, at)[0]


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


def array(b, at, stride):
    if at + 8 > len(b):
        return 0, 0
    count, offset = struct.unpack_from("<II", b, at)
    if count > 2000000 or offset + count * stride > len(b):
        return 0, 0
    return count, offset


def chunks_of(data):
    found = {}
    at = 0
    while at + 8 <= len(data):
        size = u32(data, at + 4)
        if at + 8 + size > len(data):
            break
        found[data[at:at + 4]] = data[at + 8:at + 8 + size]
        at += 8 + size
    return found


class Model:
    """A model's textures and their users, by the fields the client reads. Bounded: an array past the body is empty."""

    def __init__(self, data, read_skin, fid):
        self.ok = False
        self.retail = data[:4] == b"MD21"
        self.chunks = chunks_of(data) if self.retail else {}
        body = self.chunks.get(b"MD21", b"") if self.retail else data
        if body[:4] != b"MD20" or len(body) < 0x130:
            return
        self.body = body
        self.version = u32(body, 4)
        n, o = array(body, 0x50, R_TEXTURE)
        self.textures = [struct.unpack_from("<IIII", body, o + i * 16) for i in range(n)]
        self.names = []
        for kind, flags, length, offset in self.textures:
            name = ""
            if length > 1 and offset < len(body):
                name = body[offset:offset + length + 64].split(b"\0")[0].decode("latin-1")
            self.names.append(name)
        txid = self.chunks.get(b"TXID", b"")
        self.txid = list(struct.unpack_from("<%dI" % (len(txid) // 4), txid)) if txid else []
        n, o = array(body, 0x70, 4)
        self.materials = [(u16(body, o + i * 4), u16(body, o + i * 4 + 2)) for i in range(n)]
        n, o = array(body, 0x80, 2)
        self.texture_combos = [u16(body, o + i * 2) for i in range(n)]
        sfid = self.chunks.get(b"SFID", b"")
        skin = None
        if self.retail and len(sfid) >= 4:
            skin = read_skin("FileData\\%d.skin" % u32(sfid, 0))
        elif not self.retail:
            skin = read_skin("FileData\\%d00.skin" % fid)
        self.batches = []
        if skin and skin[:4] == b"SKIN" and len(skin) >= 48:
            n, o = array(skin, 36, 24)
            self.batches = [struct.unpack_from("<BBHHHHHHHHHHH", skin, o + i * 24) for i in range(n)]
        self.has_skin = bool(skin)
        stride = 0x1EC if self.retail else 0x1DC
        n, o = array(body, 0x128, stride)
        self.emitters = [body[o + i * stride:o + (i + 1) * stride] for i in range(n)]
        self.emitter_at = [o + i * stride for i in range(n)]
        n, o = array(body, 0x120, R_RIBBON)
        self.ribbons = []
        for i in range(n):
            rec = body[o + i * R_RIBBON:o + (i + 1) * R_RIBBON]
            tn, to = array(body, o + i * R_RIBBON + 0x14, 2)
            self.ribbons.append([u16(body, to + k * 2) for k in range(tn)])
        self.ribbon_at = [o + i * R_RIBBON for i in range(n)]
        self.ok = True

    def users(self):
        """(user, slot index in the texture table, what it is): every place a texture is drawn from"""
        out = []
        for b, row in enumerate(self.batches):
            count, combo = row[8], row[9]
            for k in range(min(count, 4)):
                index = self.texture_combos[combo + k] if combo + k < len(self.texture_combos) else 0xFFFF
                out.append(("batch", "b%d.t%d" % (b, k), index))
        for e, rec in enumerate(self.emitters):
            flags = u32(rec, 4)
            texture = u16(rec, 0x16)
            if self.retail and flags & 0x10000000:
                for k in range(3):
                    out.append(("emitter" if k == 0 else "emitter layer", "e%d.t%d" % (e, k), (texture >> (5 * k)) & 0x1F))
            else:
                out.append(("emitter", "e%d.t0" % e, texture))
        for r, indices in enumerate(self.ribbons):
            for k, index in enumerate(indices[:3]):
                out.append(("ribbon", "r%d.t%d" % (r, k), index))
        return out


def blp_header(chain, name, cache):
    """(problem or None, format tag) of a BLP as the client's Texture.cpp takes its header"""
    key = name.lower()
    if key in cache:
        return cache[key]
    data = chain.read(name)
    if data is None:
        result = ("not in the chain", "")
    elif data[:4] != b"BLP2" or len(data) < 148:
        result = ("not BLP2", "")
    else:
        encoding, alpha, pixel, mips = struct.unpack_from("<4B", data, 8)
        w, h = struct.unpack_from("<II", data, 12)
        offsets = struct.unpack_from("<16I", data, 20)
        sizes = struct.unpack_from("<16I", data, 84)
        tag = "enc%d a%d %s%s" % (encoding, alpha, PIXEL.get(pixel, "p%d" % pixel) if encoding == 2 else "", "" if not (w & (w - 1) or h & (h - 1)) else " npot")
        problem = None
        if encoding not in (1, 2, 3):
            problem = "encoding %d" % encoding
        elif encoding == 2 and pixel not in (0, 1, 7, 11):
            problem = "DXT of pixel format %d" % pixel
        elif not w or not h or w > 16384 or h > 16384:
            problem = "size %dx%d" % (w, h)
        elif not offsets[0] or not sizes[0] or offsets[0] + sizes[0] > len(data):
            problem = "first level past the file"
        result = (problem, tag)
    cache[key] = result
    return result


class Suppliers:
    """What the effect names that make a model put on its replaceable types (SpellVisuals.cpp EffectName, DressEffectModel)"""

    def __init__(self, t):
        self.t = t
        self.by_model = collections.defaultdict(list)     # fdid: [name rows]

    def record(self, name, files):
        for fdid, ext in files.items():
            if ext == "m2":
                self.by_model[fdid].append(name)

    def fills(self, fdid):
        """{type: set of FileDataIDs or a tag} over every name making the model; a name that fills nothing is counted by 'names'"""
        out = collections.defaultdict(set)
        for name in self.by_model.get(fdid, ()):
            if name["Type"] == 2:
                display = self.t["CreatureDisplayInfo"].get(name["GenericID"])
                for i, texture in enumerate(display["TextureVariationFileDataID"] if display else ()):
                    if texture:
                        out[11 + i].add(texture)
            if name["Type"] == 1:
                out[2].add("item")
            if name["TextureFileDataID"]:
                out[2].add(name["TextureFileDataID"])
                out[11].add(name["TextureFileDataID"])
        return out

    def names_without(self, fdid, kind):
        """the names that make this model and leave type `kind` empty"""
        out = []
        for name in self.by_model.get(fdid, ()):
            got = set()
            if name["Type"] == 2:
                display = self.t["CreatureDisplayInfo"].get(name["GenericID"])
                got |= {11 + i for i, x in enumerate(display["TextureVariationFileDataID"] if display else ()) if x}
            if name["Type"] == 1:
                got.add(2)
            if name["TextureFileDataID"]:
                got |= {2, 11}
            if kind not in got:
                out.append(name["ID"])
        return out


def reach_with_names():
    """spell_flat_walk.reach(), each effect name it passes recorded by the models it makes"""
    import retail_spell_walk as w
    import spell_flat_walk
    from retail_db2 import Tables
    holder = {}
    original = w.Chain.name

    def name(self, row, out):
        files = {}
        self.v.name_files(row, files)
        if "suppliers" not in holder:
            holder["suppliers"] = Suppliers(self.t)
        holder["suppliers"].record(row, files)
        return original(self, row, out)

    w.Chain.name = name
    try:
        models, by_spell, kits, chain, shared = spell_flat_walk.reach()
    finally:
        w.Chain.name = original
    return models, by_spell, chain, shared, holder.get("suppliers") or Suppliers(Tables())


def walk(models, by_spell, shared, suppliers, mutate=None):
    counts = collections.Counter()
    fixed = fixed_in(sources())
    if mutate == "nofix":
        fixed = {k: False for k in fixed}
    rows = collections.defaultdict(list)
    spells_of = collections.defaultdict(set)    # cause: spells
    models_of = collections.defaultdict(set)
    formats = collections.Counter()
    blp_cache = {}
    chain = shared.chain

    def read_skin(name):
        return chain.read(name) if chain.has(name) else None

    def note(cause, fid, extra=""):
        counts[cause] += 1
        spells_of[cause] |= spell_set.get(fid, set())
        models_of[cause].add(fid)
        if len(rows[cause]) < 60:
            rows[cause].append("%d%s" % (fid, extra))

    spell_set = {fid: set(s) for fid, s in by_spell.items()}
    stack = list(models)
    seen = set()
    while stack:
        fid = stack.pop()
        if fid in seen:
            continue
        seen.add(fid)
        counts["models"] += 1
        name = "FileData\\%d.m2" % fid
        if not chain.has(name):
            note("model not in the chain", fid)
            continue
        data = chain.read(name)
        m = Model(data or b"", read_skin, fid)
        if mutate == "txid" and m.ok and m.txid:
            m.txid = [0] * len(m.txid)
        if mutate == "missing" and m.ok and m.txid:
            m.txid = [x + 900000000 if x else 0 for x in m.txid]
        if not m.ok:
            note("model unreadable", fid)
            continue
        counts["models, retail form" if m.retail else "models, 3.3.5 form"] += 1
        for tag in (b"GPID", b"RPID"):
            ids = m.chunks.get(tag, b"")
            for at in range(0, len(ids) - 3, 4):
                child = u32(ids, at)
                if child:
                    spell_set.setdefault(child, set()).update(spell_set.get(fid, set()))
                    stack.append(child)
        if not m.has_skin:
            note("model with no skin", fid)
        fills = suppliers.fills(fid)
        # M2Retail.cpp: a type 0 texture with neither a TXID entry nor a name refuses the whole model
        refused = False
        for i, (kind, flags, length, offset) in enumerate(m.textures):
            if m.retail and kind == 0 and not (i < len(m.txid) and m.txid[i]) and length <= 1:
                refused = True
        if m.retail and m.txid and len(m.txid) != len(m.textures):
            refused = True
            note("model refused: TXID's count is not the texture table's", fid)
        if refused and not (m.txid and len(m.txid) != len(m.textures)):
            note("model refused: a texture with no TXID and no name", fid)
        if refused:
            continue
        for user, where, index in m.users():
            counts["slots"] += 1
            counts["slots of a %s" % user] += 1
            if index >= len(m.textures):
                # the client: a batch's lookup past the table is the empty slot (0x1010f8540); an emitter's reads past the table
                note("%s: texture index past the table" % user, fid, ":%s=%d/%d" % (where, index, len(m.textures)))
                continue
            kind, flags = m.textures[index][:2]
            counts["%s: texture flags 0x%x" % (user, flags)] += 1
            if kind == 0:
                fdid = m.txid[index] if index < len(m.txid) else 0
                file = "FileData\\%d.blp" % fdid if fdid else m.names[index]
                if not file:
                    note("%s: type 0 with no file" % user, fid, ":%s" % where)
                    continue
                problem, tag = blp_header(chain, file, blp_cache)
                if problem:
                    note("%s: file %s" % (user, problem), fid, ":%s=%s" % (where, file))
                    continue
                counts["%s: file read" % user] += 1
                formats["%s %s" % (user, tag)] += 1
                continue
            counts["%s: replaceable type %d" % (user, kind)] += 1
            filled = fills.get(kind)
            if not filled:
                note("%s: type %d, no name fills it" % (user, kind), fid, ":%s" % where)
                continue
            empty = suppliers.names_without(fid, kind)
            if empty:
                note("%s: type %d, filled by some names, empty under others" % (user, kind), fid, ":%s names %s" % (where, empty[:4]))
            for texture in filled:
                if texture == "item":
                    continue
                problem, tag = blp_header(chain, "FileData\\%d.blp" % texture, blp_cache)
                if problem:
                    note("%s: type %d's file %s" % (user, kind, problem), fid, ":%s=%d" % (where, texture))
                else:
                    counts["%s: type %d filled, file read" % (user, kind)] += 1
        cells(m, fid, note, counts, fixed)
        ribbons(m, fid, note, counts, fixed)
        blend_add(m, fid, note, counts, fixed)
    return counts, rows, spells_of, models_of, formats


def fake_track(body, at):
    """(times, values) of a particle's FakeAnimBlock<uint16>: bounded, empty past the body"""
    tn, to = array(body, at, 2)
    vn, vo = array(body, at + 8, 2)
    return [u16(body, to + i * 2) for i in range(tn)], [u16(body, vo + i * 2) for i in range(vn)]


def cell_at(times, values, t):
    """The engine's and retail's sample of a cell track at life t (ParticleSystem2.cpp PartTrackSample; 0x1011936A0): truncated"""
    if len(values) == 1 or len(times) < 2:
        return values[0]
    ts = [x / 32767.0 for x in times]
    i = 0
    while i + 2 < len(ts) and ts[i + 1] <= t:
        i += 1
    span = ts[i + 1] - ts[i]
    f = (t - ts[i]) / span if span > 0 else 0.0
    nxt = values[i + 1] if i + 1 < len(values) else values[i]
    return int(values[i] + (nxt - values[i]) * f)


def life_past(times, values, n, steps=200):
    """The share of a particle's life its cell track stands at or past the sheet's n cells, sampled; the last instant left out"""
    if not values or max(values) < n:
        return 0.0
    return sum(1 for k in range(steps) if cell_at(times, values, k / float(steps)) >= n) / float(steps)


def cells(m, fid, note, counts, fixed):
    """Each retail emitter's flipbook against retail's cell rule: 0x101194E10 and 0x101194C20 take (track + the emitter's start, +440) & (rows * cols - 1),
    the start 0x101199F20's random cell under file flag 0x200000, set once at 0x1010c4bf5. Without the rule the engine took the track's cell alone, no start"""
    if not m.retail:
        return
    for e, rec in enumerate(m.emitters):
        flags = u32(rec, 4)
        rows_, cols = u16(rec, 0x30), u16(rec, 0x32)
        n = max(rows_ * cols, 1)
        head = fake_track(m.body, m.emitter_at[e] + 0x13C)
        tail = fake_track(m.body, m.emitter_at[e] + 0x14C)
        if n == 1:
            # one cell: retail's mask is 0 (0x1011977D0), so any cell a track names is that cell; the engine drew rows under it
            for label, (times, values) in (("head", head), ("tail", tail)):
                share = life_past(times, values, 1)
                if share > 0:
                    note("emitter of one cell: the %s cell past it for part of the life" % label + ("" if fixed["mask"] and fixed["one"] else ", the client draws past the sheet: FAULT"),
                         fid, ":e%d to %d, %.0f%%" % (e, max(values), share * 100))
            continue
        counts["emitter flipbooks"] += 1
        if flags & 0x200000:
            note("emitter flipbook: a random start cell (file flag 0x200000)" + ("" if fixed["start"] else ", the client starts at 0: FAULT"), fid, ":e%d %dx%d" % (e, rows_, cols))
        for label, (times, values) in (("head", head), ("tail", tail)):
            share = life_past(times, values, n)
            if share > 0:
                note("emitter flipbook: the %s cell past the sheet for part of the life" % label + ("" if fixed["mask"] else ", the client draws past the sheet: FAULT"),
                     fid, ":e%d %dx%d to %d, %.0f%%" % (e, rows_, cols, max(values), share * 100))
            elif values and max(values) >= n:
                counts["emitter flipbook: %s cell reaches the sheet's end at the last instant only" % label] += 1


def ribbons(m, fid, note, counts, fixed):
    """Each retail ribbon's textures against 0x1010D9900: under header flag 0x20000 texture k's transform (the lookup at the ribbon's +0xAF plus k) gives its scale
    and a scroll rate, drawn as uv * scale - offset (gpuribbon's cb0[8 + k]). The second and third only while the ribbon has a second texture."""
    if not m.retail or not m.ribbons:
        return
    body = m.body
    flags = u32(body, 0x10)
    tn, to = array(body, 0x60, 60)
    cn, co = array(body, 0x98, 2)
    for r, indices in enumerate(m.ribbons):
        counts["ribbons"] += 1
        if not flags & 0x20000:
            continue
        counts["ribbons under header flag 0x20000"] += 1
        first = body[m.ribbon_at[r] + 175]
        moves = []
        for k in range(3 if len(indices) >= 2 else 1):
            if first + k >= cn:
                continue
            xf = u16(body, co + (first + k) * 2)
            if xf >= tn:
                continue
            for label, off, rest in (("scroll", 0, 0.0), ("scale", 40, 1.0)):
                vn, vo = array(body, to + xf * 60 + off + 12, 8)
                for seq in range(vn):
                    kn, ko = array(body, vo + seq * 8, 12)
                    if any(abs(struct.unpack_from("<f", body, ko + q * 12 + c * 4)[0] - rest) > 1e-6 for q in range(kn) for c in range(2)):
                        moves.append("t%d %s" % (k, label))
                        break
        for what in sorted(set(x.split()[1] for x in moves)):
            note("ribbon: a texture that %ss in retail" % what + ("" if fixed["ribbon"] else ", drawn still by the client: FAULT"),
                 fid, ":r%d %s" % (r, ",".join(x for x in moves if x.endswith(what))))


def blend_add(m, fid, note, counts, fixed):
    """Retail's combiners_mod and particle_3colortex_3alphatex scale the colour under BlendAdd (cb0[24].x 4, the engine's 13) by the alpha without
    the texture's (a batch's v2.x * cb0[5].x; an emitter's visibility, its depth fade and EXP2's cutoff); the texture's alpha only darkens what is behind"""
    if not m.retail:
        return
    for b in m.batches:
        if b[6] < len(m.materials) and m.materials[b[6]][1] == 7:
            note("BlendAdd batch: its colour by its fade" + ("" if fixed["blendadd"] else ", drawn whole by the client: FAULT"), fid)
    for r in range(len(m.ribbons)):
        mn, mo = array(m.body, m.ribbon_at[r] + 0x1C, 2)
        material = u16(m.body, mo) if mn else 0xFFFF
        if material < len(m.materials) and m.materials[material][1] == 7:
            note("BlendAdd ribbon: its colour by its vertex alpha" + ("" if fixed["blendadd"] else ", drawn whole by the client: FAULT"), fid, ":r%d" % r)
        # 0x1011D8F50, 0x1011DC630: a strip's state is the engine's 13 for every M2 blend but Alpha (2) and Add (4), its colour by its alpha
        # (v117 is the material's M2 blend, 0x1010C2810); Add premultiplies with its alpha at 255, which composes as the engine's Add (LR45 round 2)
        elif material < len(m.materials) and m.materials[material][1] not in (2, 4):
            note("ribbon of M2 blend %d: retail's strip draws it as 13, its colour by its alpha" % m.materials[material][1]
                 + ("" if fixed["strip"] else ", drawn by the client under its own blend: FAULT"), fid, ":r%d" % r)
    exp2 = m.chunks.get(b"EXP2", b"")
    n = u32(exp2, 0) if len(exp2) >= 8 else 0
    o = u32(exp2, 4) if len(exp2) >= 8 else 0
    for e, rec in enumerate(m.emitters):
        if rec[0x28] != 7:
            continue
        cutoff = e < n and o + e * 28 + 28 <= len(exp2) and u32(exp2, o + e * 28 + 12) > 0
        note("BlendAdd emitter%s: its colour by its visibility" % (" with a cutoff track" if cutoff else "") + ("" if fixed["blendadd"] else ", drawn whole by the client: FAULT"), fid, ":e%d" % e)


# What the client does, read from the lines that decide it: a mutated source must change the counts
PARTICLES = os.path.join(common.CLIENT, "Engine", "Source", "Services", "ParticleSystem2.cpp")
RENDER = os.path.join(common.CLIENT, "Engine", "Source", "Model2", "Retail", "M2RetailRender.cpp")
MODEL = os.path.join(common.CLIENT, "Engine", "Source", "Model2", "M2Model.cpp")
FIX_LINES = {
    "mask": [(PARTICLES, r"\*headCell = \(\*headCell \+ this->m_retailParticle\.m_cellStart\) & this->m_retailParticle\.m_cellMask;"),
             (PARTICLES, r"\*tailCell = \(\*tailCell \+ this->m_retailParticle\.m_cellStart\) & this->m_retailParticle\.m_cellMask;"),
             (PARTICLES, r"\*headCell = \(\*headCell \+ own\.m_cellStart\) & own\.m_cellMask;"),
             (PARTICLES, r"\*tailCell = \(\*tailCell \+ own\.m_cellStart\) & own\.m_cellMask;"),
             (RENDER, r"own\.m_cellMask = uint16_t\(cells - 1\);")],
    "blendadd": [(RENDER, r"if \(cDepthOpacity\.z > 0\.0\) \{\s*color \*= i\.col\.a \* edge;"),
                 (RENDER, r"opacity\[2\] = this->m_curMaterial->m_blendMode == M2BLEND_BLEND_ADD"),
                 (RENDER, r"if \(cFlags\.z > 0\.0\) \{\s*albedo \*= visibility \* cDepthFade\.y;"),
                 (RENDER, r"blend == M2BLEND_BLEND_ADD && !g_texAnimOld \? 1\.0f : 0\.0f, CShaderEffect::s_fogParams\.z"),
                 (RENDER, r"const float soft\[4\] = \{ depth \? 1\.0f : 0\.0f, blendAdd \? 1\.0f : 0\.0f"),
                 (RENDER, r"col \* 4\.0;\s*c\.rgb \*= cSoft\.y > 0\.0 \? col\.a : 1\.0;"),
                 (RENDER, r"uv\.xy\) \* col;\s*c\.rgb \*= cSoft\.y > 0\.0 \? col\.a : 1\.0;")],
    "one": [(RENDER, r"own\.m_cells = cells >= 1;")],
    "strip": [(RENDER, r"const bool stripState = materialBlend != GxBlend_Alpha && materialBlend != GxBlend_Add && materialBlend != GxBlend_BlendAdd && !g_texAnimOld;"),
              (RENDER, r"if \(stripState\) \{\s*g_theGxDevicePtr->RsSet\(GxRs_BlendingMode, GxBlend_BlendAdd\);"),
              (RENDER, r"const bool blendAdd = \(materialBlend == GxBlend_BlendAdd \|\| stripState\) && !g_texAnimOld;")],
    "start": [(RENDER, r"own\.m_cellStart = own\.m_cells && \(own\.m_flags & 0x200000\) \? uint16_t\(\(uint64_t\(cells\) \* CRandom::uint32_\(emitter->m_random\)\) >> 32\) : 0;")],
    "ribbon": [(MODEL, r"if \(data->m_flags & 0x20000\) \{\s*uint32_t first = ribbonData->unused_00AE >> 8;"),
               (MODEL, r"ribbon->m_retailRate\[k\]\[0\] = moved \? state\.m_translation\.m_currentValue\.x : 0\.0f;"),
               (MODEL, r"ribbon->m_retailScale\[k\]\[0\] = scaled \? state\.m_scaling\.m_currentValue\.x : 1\.0f;"),
               (MODEL, r"fmodf\(rate \* deltaTime \+ ribbon->m_retailOffset\[k\]\[c\], 1\.0f\)"),
               (MODEL, r"if \(this->m_shared->m_retail\) \{\s*this->UpdateRetailRibbonTextures\(i, deltaTime\);"),
               (RENDER, r"o\.uv = float4\(uv \* cUv\[0\]\.xy \+ cUv\[0\]\.zw, uv \* cUv\[1\]\.xy \+ cUv\[1\]\.zw\);"),
               (RENDER, r"o\.uv2 = uv \* cUv\[2\]\.xy \+ cUv\[2\]\.zw;"),
               (RENDER, r"GxShaderConstantsSet\(GxSh_Vertex, 10, &s_ribbonUv\[0\]\[0\], 3\);"),
               (RENDER, r"s_ribbonUv\[i\]\[2 \+ c\] = -offset;")],
}


def fixed_in(texts):
    """{fix: True when every line of it stands}"""
    return {name: all(re.search(pattern, texts[path], re.S) for path, pattern in lines) for name, lines in FIX_LINES.items()}


def sources():
    return {path: common.read_text(path) for path in (PARTICLES, RENDER, MODEL)}


def judge(counts):
    """Faults: any cause marked FAULT, a file or model gap, too little read"""
    out = []
    if counts.get("models", 0) < FLOOR_MODELS or counts.get("slots", 0) < FLOOR_SLOTS:
        out.append("too little read: %d models, %d slots" % (counts.get("models", 0), counts.get("slots", 0)))
    for key, n in sorted(counts.items()):
        if n and (key.endswith("FAULT") or key.startswith(("model not", "model unreadable", "model refused")) or re.search(r"(: |'s )file (?!read)", key)
                  or "index past the table" in key or "type 0 with no file" in key):
            out.append("%s: %d" % (key, n))
    return out


def mutations(models, by_spell, shared, suppliers, counts):
    """Each must be seen; returns those that were not"""
    unseen = []
    texts = sources()
    standing = fixed_in(texts)
    if not all(standing.values()):
        unseen.append("the tree itself lacks a fix: %s" % [k for k, v in standing.items() if not v])
    for name, lines in FIX_LINES.items():
        for path, pattern in lines:
            broken = dict(texts)
            broken[path] = re.sub(pattern, "", broken[path], count=1, flags=re.S)
            if fixed_in(broken)[name]:
                unseen.append("a source without its line: " + name)
    if life_past([0, 32767], [0, 40], 8) < 0.5 or life_past([0, 32767], [0, 16], 16) != 0.0 or life_past([0, 32767], [0, 7], 8) != 0.0:
        unseen.append("the share of life past the sheet")
    clean = collections.Counter({"models": FLOOR_MODELS, "slots": FLOOR_SLOTS, "batch: file read": 1, "emitter flipbook: a random start cell (file flag 0x200000)": 1})
    if judge(clean):
        unseen.append("a clean count judged faulty: %s" % judge(clean)[:3])
    for key in ("model refused: a texture with no TXID and no name", "emitter: file not in the chain", "model not in the chain"):
        changed = collections.Counter(clean)
        changed[key] += 1
        if not judge(changed):
            unseen.append("a count moved: " + key)
    # the walk on mutated input: every TXID gone refuses models, every TXID moved loses files, the source's fixes taken out names the faults
    for mutate, key in (("txid", "model refused"), ("missing", ": file not in the chain"), ("nofix", "FAULT")):
        got = walk(models, by_spell, shared, suppliers, mutate)[0]
        if not any(key in k and v for k, v in got.items()):
            unseen.append("the walk on mutated input: " + mutate)
    return unseen


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.path.join(common.PIPELINE, "out", "offline", "spell_texture_walk.json"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--fast", action="store_true", help="no self-test")
    args = parser.parse_args()
    models, by_spell, chain_of, shared, suppliers = reach_with_names()
    print("models reached", len(models), "made by names", len(suppliers.by_model))
    counts, rows, spells_of, models_of, formats = walk(models, by_spell, shared, suppliers)
    for key in sorted(counts):
        print("%-100s %7d  spells %5d  models %5d" % (key, counts[key], len(spells_of.get(key, ())), len(models_of.get(key, ()))))
    print()
    for key, n in sorted(formats.items(), key=lambda x: -x[1]):
        print("format %-50s %d" % (key, n))
    print()
    for key in sorted(rows, key=lambda k: -len(spells_of.get(k, ()))):
        print(key, "| spells", len(spells_of[key]), "|", rows[key][:12])
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"counts": counts, "rows": rows, "formats": formats, "spells": {k: sorted(v) for k, v in spells_of.items()},
                   "models": {k: sorted(v) for k, v in models_of.items()}}, f, indent=0, sort_keys=True)
    faults = judge(counts)
    if not args.fast:
        unseen = mutations(models, by_spell, shared, suppliers, counts)
        print("self-test: %s" % ("all seen" if not unseen else "NOT SEEN " + ", ".join(unseen)))
        faults += ["the check's own test did not see: " + x for x in unseen]
    for fault in faults:
        print("FAULT " + fault)
    shared.close()
    return 1 if faults and args.check else 0


if __name__ == "__main__":
    sys.exit(main())

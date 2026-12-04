"""Every way a spell effect's texture can show on a flat quad, over every model a realm's spell or a class preview reaches. docs/ledger/LR37.md.

  python -I pipeline/tools/spell_flat_walk.py [--out <file>] [--check]    the counts by reason, rows named; --check exits 1 on a fault. Each run makes its mutations and fails if one is not seen
  python -I pipeline/tools/spell_flat_walk.py --baseline                   writes offline/spell_flat_baseline.json

Reach: the deployed rule's visuals of 3.3.5's Spell.dbc and what a cast may swap to (retail_spell_walk.prepare), each kit and missile, then GPID and RPID children; a class preview's kits: ChrClasses' creation columns.
This reads files and source, the first skin only: what a client holds is client/Tools/Parity/rendering/flat_read.py's.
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

SCENE = os.path.join(common.CLIENT, "Engine", "Source", "Model2", "M2Scene.cpp")
RETAIL = os.path.join(common.CLIENT, "Engine", "Source", "Model2", "Retail", "M2Retail.cpp")
PREVIEW_COLUMNS = ("MaleCharacterCreationVisualFallback", "MaleCharacterCreationIdleVisualFallback", "FemaleCharacterCreationVisualFallback", "FemaleCharacterCreationIdleVisualFallback",
                   "CharacterCreationIdleGroundVisualFallback", "CharacterCreationGroundVisualFallback", "CharacterCreationAnimLoopWaitTimeMsFallback")
SKIN_VERTEX = 48
BASELINE = os.path.join(HERE, "offline", "spell_flat_baseline.json")
VISUALS = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp")
LIGHTNING = os.path.join(common.CLIENT, "WoW", "Common", "Lightning.cpp")
DEVICE_BLENDS = set(range(13))     # EGxBlend, GxBlends_Last: IGetBlendState reads past it as opaque
SPELL_VISUALS = {}                 # reach() keeps each spell's visuals for chain_rows
FLOOR_MODELS, FLOOR_BATCHES, FLOOR_EMITTERS = 2000, 3000, 7000    # as walked 2026-11-04: fewer read is a pass that read nothing


def u16(b, at):
    return struct.unpack_from("<H", b, at)[0]


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


def array(b, at, stride):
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
    """A retail file's batches and emitters, by the fields a draw reads. Bounded: an array past the body is empty."""

    def __init__(self, data, read_skin):
        self.ok = False
        self.chunks = chunks_of(data)
        body = self.chunks.get(b"MD21", b"")
        if body[:4] != b"MD20" or len(body) < 0x130:
            return
        self.body = body
        self.version = u32(body, 4)
        self.flags = u32(body, 0x10)
        n, o = array(body, 0x70, 4)
        self.materials = [(u16(body, o + i * 4), u16(body, o + i * 4 + 2)) for i in range(n)]
        n, o = array(body, 0x50, 16)
        self.textures = [struct.unpack_from("<II", body, o + i * 16) for i in range(n)]
        n, o = array(body, 0x80, 2)
        self.texture_combos = [u16(body, o + i * 2) for i in range(n)]
        n, o = array(body, 0x98, 2)
        self.transform_combos = [u16(body, o + i * 2) for i in range(n)]
        n, o = array(body, 0x88, 2)
        self.coord_combos = [u16(body, o + i * 2) for i in range(n)]
        self.vertices = array(body, 0x3C, SKIN_VERTEX)
        self.bones = array(body, 0x2C, 88)
        self.bone_combos = array(body, 0x78, 2)
        self.txid = self.chunks.get(b"TXID", b"")
        sfid = self.chunks.get(b"SFID", b"")
        self.skin = read_skin(u32(sfid, 0)) if len(sfid) >= 4 else None
        self.sections = []
        self.batches = []
        s = self.skin
        if s and s[:4] == b"SKIN" and len(s) >= 48:
            n, o = array(s, 36, 24)
            self.batches = [struct.unpack_from("<BBHHHHHHHHHHH", s, o + i * 24) for i in range(n)]
            n, o = array(s, 28, 48)
            self.sections = [s[o + i * 48:o + (i + 1) * 48] for i in range(n)]
        self.ok = True

    def emitters(self):
        n, o = array(self.body, 0x128, 0x1EC)
        return [self.body[o + i * 0x1EC:o + (i + 1) * 0x1EC] for i in range(n)]

    def section_bones(self, index):
        """The flags of the bones the section's palette names"""
        section = self.sections[index]
        count, first = u16(section, 12), u16(section, 14)
        n_combo, o_combo = self.bone_combos
        n_bones, o_bones = self.bones
        out = []
        for i in range(first, first + count):
            if i < n_combo:
                bone = u16(self.body, o_combo + i * 2)
                if bone < n_bones:
                    out.append(u32(self.body, o_bones + bone * 88 + 4))
        return out

    def section_box(self, index):
        """The first skin's section as the file holds it, before any bone: (x, y, z) extents; None when its table can't be read."""
        s = self.skin
        if index >= len(self.sections):
            return None
        section = self.sections[index]
        start, count = u16(section, 4), u16(section, 6)
        n_look, o_look = array(s, 4, 2)
        n_vertices, o_vertices = self.vertices
        if not count or start + count > n_look:
            return None
        low = [1e30] * 3
        high = [-1e30] * 3
        for i in range(start, start + count):
            vertex = u16(s, o_look + i * 2)
            if vertex >= n_vertices:
                return None
            p = struct.unpack_from("<3f", self.body, o_vertices + vertex * SKIN_VERTEX)
            for k in range(3):
                low[k] = min(low[k], p[k])
                high[k] = max(high[k], p[k])
        return tuple(high[k] - low[k] for k in range(3))


def reach():
    """{fdid: set of 'spell', 'preview'}, the kits of a preview by class, the spells of a model"""
    import retail_spell_walk as w
    from retail_db2 import Tables
    from retail_items import game_table
    from retail_mounts import Visuals
    t = Tables()
    visuals = Visuals(t)
    table = game_table("Spell")
    shared = common.Shared(None)
    prepared = w.prepare(t, visuals, table, shared)
    engine = w.engine_cases()
    chain = w.Chain(t, visuals, w.Files(shared.chain) if hasattr(w, "Files") else None, engine)
    models = collections.defaultdict(set)
    by_spell = collections.defaultdict(set)
    rule = prepared["rule"]
    shown = prepared["shown"]
    for sid, row in rule.items():
        if not isinstance(sid, int) or not isinstance(row, (tuple, list)) or not row[0]:
            continue
        for visual in {row[0]} | set(shown.get(sid, ())):
            SPELL_VISUALS.setdefault(sid, set()).add(visual)
            for fdid, ext in chain.visual(visual)["files"]:
                if ext == "m2":
                    models[fdid].add("spell")
                    by_spell[fdid].add(sid)
    preview_kits = collections.defaultdict(set)
    for row in t["ChrClasses"]:
        for column in PREVIEW_COLUMNS:
            kit = row.get(column) or 0
            if kit and "AnimLoop" not in column:
                preview_kits[kit].add(row.get("Name_lang") or str(row["ID"]))
    for kit in preview_kits:
        for fdid, ext in chain.kit(kit)["files"]:
            if ext == "m2":
                models[fdid].add("preview")
    return models, by_spell, preview_kits, chain, shared


def by_visual(chain):
    return SPELL_VISUALS


def walk_models(models, by_spell, shared):
    counts = collections.Counter()
    rows = collections.defaultdict(list)

    def read_skin(fid):
        name = "FileData\\%d.skin" % fid
        if not shared.chain.has(name):
            return None
        return shared.chain.read(name)

    def note(key, fid, extra=""):
        counts[key] += 1
        if len(rows[key]) < 40:
            rows[key].append("%d%s" % (fid, extra))

    stack = list(models)
    seen = set()
    reach_of = {k: set(v) for k, v in models.items()}
    while stack:
        fid = stack.pop()
        if fid in seen:
            continue
        seen.add(fid)
        name = "FileData\\%d.m2" % fid
        counts["models"] += 1
        if not shared.chain.has(name):
            note("missing from the chain", fid)
            continue
        data = shared.chain.read(name)
        if not data or data[:4] != b"MD21":
            counts["not MD21 (3.3.5's form)"] += 1
            continue
        m = Model(data, read_skin)
        if not m.ok:
            note("unreadable", fid)
            continue
        where = reach_of.get(fid, {"spell"})
        for tag in (b"GPID", b"RPID"):
            ids = m.chunks.get(tag, b"")
            for at in range(0, len(ids) - 3, 4):
                child = u32(ids, at)
                if child:
                    reach_of.setdefault(child, set()).update(where)
                    stack.append(child)
        if not m.batches:
            note("no skin or no batches", fid)
        projected_here = 0
        for b in m.batches:
            flags, plane, shader, section, flags2, color, material, layer, count, combo, coord, weight, transform = b
            counts["batches"] += 1
            by4 = bool(flags & 4)
            # M2Shared.cpp: +6 bit 2 is flag 4 at version 0x112 and up (0x101109340 zeroes the word below it)
            by2 = bool(flags2 & 2) and m.version >= 0x112
            if by4:
                counts["batches projected, flag 4"] += 1
            if by2:
                counts["batches projected, +6 bit 2"] += 1
            if by2 and not by4:
                counts["batches +6 bit 2 alone, flag 4 by M2Shared"] += 1
            if by4 or by2:
                projected_here += 1
                if "preview" in where:
                    note("preview model's projected batches", fid)
            if flags & 0x40:
                counts["batches flag 0x40, no weight"] += 1
            if material < len(m.materials):
                mflags, blend = m.materials[material]
                for bit in (0x100, 0x200, 0x400, 0x2000, 0x4000, 0x8000):
                    if mflags & bit:
                        counts["material flag 0x%x" % bit] += 1
                box = m.section_box(section)
                if box and not (by4 or by2):
                    big = max(box)
                    if big > 0.01 and min(box) < big * 0.01:
                        moving = at_or(m.transform_combos, transform, 0xFFFF) != 0xFFFF
                        bones = m.section_bones(section)
                        facing = [b for b in bones if b & 0x78]
                        odd = 0
                        for b in bones:
                            odd |= b & ~0x78
                        kind = "faces the camera" if facing else "fixed plane"
                        note("flat batch, %s, %s" % (kind, "moving texture" if moving else "texture still"), fid, ":sec%d:%.2f:a%d:b%d" % (section, big, min(box), blend))
                        for bit in range(32):
                            if odd >> bit & 1:
                                counts["flat batch's bones carry 0x%x" % (1 << bit)] += 1
            for k in range(min(count, 4)):
                index = at_or(m.texture_combos, combo + k, 0xFFFF)
                if index < len(m.textures):
                    kind, _ = m.textures[index]
                    if kind:
                        note("kit batch naming a texture type %d" % kind, fid)
                else:
                    note("batch past its textures", fid)
        if projected_here:
            counts["models with a projected batch"] += 1
        for record in m.emitters():
            counts["emitters"] += 1
            flags = u32(record, 4)
            kind = record[0x29]
            if kind == 4:
                note("emitter shape 4", fid)
            rows_, cols = u16(record, 0x30), u16(record, 0x32)
            if flipbook_fault(rows_, cols):
                note("emitter flipbook not a power of two", fid, ":%dx%d" % (rows_, cols))
            elif rows_ * cols > 1:
                counts["emitter flipbook, power of two"] += 1
            if flags & 0x1000:
                counts["emitter flag 0x1000: no billboard"] += 1
                if flags & 4:
                    note("emitter 0x1000 and 0x4: along its velocity, in its plane", fid)
            if flags & 0x40000:
                counts["emitter with a tail"] += 1
            for bit in (0x2000000, 0x4000000, 0x8000000, 0x80000000):
                if flags & bit:
                    counts["emitter flag 0x%x" % bit] += 1
    return counts, rows, seen


def at_or(values, index, default):
    return values[index] if 0 <= index < len(values) else default


# StartAttached, each line that makes a Type 2 name the display's and not the stand-in: a string somewhere in the file is no proof, so each is read in its place
TYPE_TWO_LINES = (
    ("the display by the name's GenericID", r"if \(name->m_type == 2\) \{\s*display = g_creatureDisplayInfoDB\.GetRecord\(name->m_genericID\);"),
    ("the path from the display's model", r"if \(modelData && modelData->m_fileDataID\) \{\s*snprintf\(path, sizeof\(path\), \"FileData\\\\%u\.m2\", modelData->m_fileDataID\);"),
    ("the stand-in only where no display gave a path", r"if \(!\*path && name->m_modelFileDataID > 0\)"),
    ("the model made from that path", r"m_scene->CreateModel\(path, 0\)"),
    ("the display's skins on types 11 to 13", r"for \(int32_t i = 0; display && i < 3; i\+\+\) \{.*?wear\(uint32_t\(11 \+ i\), display->m_textureVariationFileDataID\[i\]\);"),
    ("the skin put on the model", r"auto wear = .*?m_model->ReplaceTexture\(type, texture\);"),
    ("the display's scale", r"typeScale = display->m_creatureModelScale.*?float scale = .*?\* typeScale;"),
    ("the display's alpha", r"alpha = display->m_creatureModelAlpha / 255\.0f;.*?m_baseAlpha = alpha;"),
    ("the name's own texture", r"if \(name->m_textureFileDataID\) \{\s*wear\(2, name->m_textureFileDataID\);\s*wear\(11, name->m_textureFileDataID\);"),
)


def source_faults(scene, shared_source, glue, visuals=None, lightning=None):
    """What the draw code does, read from the lines that decide it"""
    out = []
    visuals = common.read_text(VISUALS) if visuals is None else visuals
    lightning = common.read_text(LIGHTNING) if lightning is None else lightning
    if not re.search(r"out\.m_blendMode = rec->m_blendMode == 13 \? int8_t\(GxBlend_BlendAdd\)", visuals):
        out.append("SpellVisuals.cpp ChainEffect: retail's blend 13 no longer goes to BlendAdd: the device draws it opaque, a flat strip of the whole texture")
    if not re.search(r"premultiplied = chainBlend == GxBlend_BlendAdd;.*?vertexColor\.r = .*?this->m_color\.r \* a / 255", lightning, re.S):
        out.append("Lightning.cpp Render: a chain of BlendAdd no longer multiplies its colour by its alpha (0x1011E56F0)")
    if "(batch->m_flags & 4) && this->m_projectTextureCallback" in scene or not re.search(r"if \(projected && !this->m_projectTextureCallback\) \{[^}]*continue;", scene):
        out.append("M2Scene.cpp: a projected batch in a scene with no ground callback is no longer left out: it draws as a flat quad (retail's 0x1010F69D0 lays nothing)")
    if not re.search(r"m_version >= 0x112.*?m_geosetIndex & 2\).*?m_flags \|= 4", shared_source, re.S):
        out.append("M2Shared.cpp: a retail batch's +6 bit 2 is no longer flag 4 (0x1010ECEA0): it draws as a flat quad in the world")
    out += ["GlueKits.cpp: a kit name of Type 2 is no longer the creature display's: " + what for what, pattern in TYPE_TWO_LINES if not re.search(pattern, glue, re.S)]
    return out


def chain_blend_faults(rows, mapped):
    """Every chain the realm reaches: its blend a mode of the device's, or one ChainEffect maps. {blend: chains}, {retail's: the engine's}. None read is a pass that read nothing"""
    if not rows:
        return ["no chain read"]
    return ["%d chains of blend %d: past the device's table of 13, drawn opaque" % (n, blend) for blend, n in sorted(rows.items()) if blend not in DEVICE_BLENDS and blend not in mapped]


def chain_rows(t, chain_of, spells):
    """The chains a spell's kits reach, layers too: {chain id: spells}"""
    beams = t["BeamEffect"]
    procedures = t["SpellProceduralEffect"]
    kits = collections.defaultdict(set)
    for effect in t["SpellVisualKitEffect"]:
        if effect["EffectType"] == 13:
            beam = beams.get(effect["Effect"])
            if beam:
                kits[effect["ParentSpellVisualKitID"]].add(beam["BeamID"])
        elif effect["EffectType"] == 1:
            procedure = procedures.get(effect["Effect"])
            if procedure and procedure["Type"] in (0, 26):
                kits[effect["ParentSpellVisualKitID"]].add(int(procedure["Value"][0]))
    who = collections.defaultdict(set)
    for spell, visuals in spells.items():
        for visual in visuals:
            for kit in chain_of.visual(visual)["kits"]:
                for row in kits.get(kit, ()):
                    who[row].add(spell)
    stack = list(who)
    seen = set(stack)
    while stack:
        row = t["SpellChainEffects"].get(stack.pop())
        for layer in (row["SpellChainEffectID"] if row else ()):
            if layer:
                who[layer] |= who[row["ID"]]
                if layer not in seen:
                    seen.add(layer)
                    stack.append(layer)
    return who


def flipbook_fault(rows_, cols):
    """SetTextureDimensions refuses anything else, and the emitter stays 1 by 1: the whole sheet on one quad"""
    return not rows_ or not cols or bool(rows_ & (rows_ - 1)) or bool(cols & (cols - 1))


def preview_names(t, chain_has):
    """A preview's kit names of Type 2: each display's model and skins in the chain. Faults by name; how many read"""
    out, read = [], 0
    kits = {row.get(c) for row in t["ChrClasses"] for c in PREVIEW_COLUMNS if "AnimLoop" not in c and row.get(c)}
    for effect in t["SpellVisualKitEffect"]:
        if effect["ParentSpellVisualKitID"] not in kits or effect["EffectType"] != 2:
            continue
        attach = t["SpellVisualKitModelAttach"].get(effect["Effect"])
        name = t["SpellVisualEffectName"].get(attach["SpellVisualEffectNameID"]) if attach else None
        if not name or name["Type"] != 2:
            continue
        read += 1
        display = t["CreatureDisplayInfo"].get(name["GenericID"])
        model = t["CreatureModelData"].get(display["ModelID"]) if display else None
        if not model or not chain_has("FileData\\%d.m2" % model["FileDataID"]):
            out.append("name %d: display %d has no model in the chain" % (name["ID"], name["GenericID"]))
            continue
        for texture in display["TextureVariationFileDataID"]:
            if texture and not chain_has("FileData\\%d.blp" % texture):
                out.append("name %d: display %d's skin %d is not in the chain" % (name["ID"], name["GenericID"], texture))
    return out, read


def judge(counts, baseline):
    """Rows held: a count moved is a fault until the baseline is written. Too few read is a pass that read nothing"""
    out = []
    if counts.get("models", 0) < FLOOR_MODELS or counts.get("batches", 0) < FLOOR_BATCHES or counts.get("emitters", 0) < FLOOR_EMITTERS:
        out.append("too little read: %d models, %d batches, %d emitters" % (counts.get("models", 0), counts.get("batches", 0), counts.get("emitters", 0)))
    for key in sorted(set(counts) | set(baseline)):
        if counts.get(key, 0) != baseline.get(key, 0):
            out.append("%s: %d, the baseline holds %d" % (key, counts.get(key, 0), baseline.get(key, 0)))
    for key in ("emitter flipbook not a power of two", "emitter shape 4", "missing from the chain"):
        if counts.get(key, 0):
            out.append("%s: %d" % (key, counts[key]))
    return out


def sources():
    engine = os.path.join(common.CLIENT, "Engine", "Source", "Model2")
    glue = os.path.join(common.CLIENT, "WoW", "Source", "Retail", "Glue", "GlueKits.cpp")
    return common.read_text(SCENE), common.read_text(os.path.join(engine, "M2Shared.cpp")), common.read_text(glue)


def mutations(counts):
    """Each must be seen; returns those that were not"""
    unseen = []
    scene, shared_source, glue = sources()
    if source_faults(scene, shared_source, glue):
        unseen.append("the tree itself fails")
    for what, args in (("the old projected test", (scene.replace("int32_t projected = batch->m_flags & 4;", "int32_t projected = (batch->m_flags & 4) && this->m_projectTextureCallback;"), shared_source, glue)),
                       ("no left out", (scene.replace("if (projected && !this->m_projectTextureCallback)", "if (false)"), shared_source, glue)),
                       ("+6 bit 2 unread", (scene, shared_source.replace("m_geosetIndex & 2", "m_geosetIndex & 0"), glue)),
                       ("Type 2 stand-in", (scene, shared_source, glue.replace("name->m_type == 2", "name->m_type == 99"))),
                       ("the display's path dropped", (scene, shared_source, re.sub(r'snprintf\(path, sizeof\(path\), "FileData\\\\%u\.m2", modelData->m_fileDataID\);', "", glue))),
                       ("the stand-in over the display's", (scene, shared_source, glue.replace("if (!*path && name->m_modelFileDataID > 0)", "if (name->m_modelFileDataID > 0)"))),
                       ("no skins worn", (scene, shared_source, glue.replace("wear(uint32_t(11 + i), display->m_textureVariationFileDataID[i]);", ""))),
                       ("no ReplaceTexture", (scene, shared_source, glue.replace("attached.m_model->ReplaceTexture(type, texture);", ""))),
                       ("the display's scale dropped", (scene, shared_source, glue.replace(" * typeScale;", ";"))),
                       ("the display's alpha dropped", (scene, shared_source, glue.replace("attached.m_model->m_baseAlpha = alpha;", ""))),
                       ("blend 13 passed through", (scene, shared_source, glue, common.read_text(VISUALS).replace("rec->m_blendMode == 13 ? int8_t(GxBlend_BlendAdd) : ", ""))),
                       ("no premultiply", (scene, shared_source, glue, None, common.read_text(LIGHTNING).replace("this->m_color.r * a / 255", "this->m_color.r")))):
        if not source_faults(*args):
            unseen.append(what)
    if chain_blend_faults({13: 1}, {13: 12}) or not chain_blend_faults({13: 1}, {}) or not chain_blend_faults({14: 1}, {13: 12}) or not chain_blend_faults({}, {}):
        unseen.append("a chain's blend past the device's table")
    if flipbook_fault(4, 8) or not flipbook_fault(3, 3) or not flipbook_fault(0, 1):
        unseen.append("a flipbook of 3 by 3")
    baseline = dict(counts)
    if judge(counts, baseline):
        unseen.append("the walk against its own counts")
    for key, value in (("batches projected, flag 4", 1), ("emitter flipbook not a power of two", 1), ("emitter shape 4", 1), ("models", -counts.get("models", 0))):
        changed = dict(counts)
        changed[key] = changed.get(key, 0) + value
        if not judge(changed, baseline):
            unseen.append("a count moved: " + key)
    return unseen


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=os.path.join(common.PIPELINE, "out", "offline", "spell_flat_walk.json"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--baseline", action="store_true", help="write offline/spell_flat_baseline.json")
    args = parser.parse_args()
    models, by_spell, kits, chain, shared = reach()
    chains = chain_rows(chain.t, chain, by_visual(chain))
    blends = collections.Counter(chain.t["SpellChainEffects"].get(c)["BlendMode"] for c in chains if chain.t["SpellChainEffects"].get(c))
    print("chains reached by blend:", sorted(blends.items()))
    print("models reached", len(models), "preview kits", len(kits), "preview models", sum(1 for v in models.values() if "preview" in v))
    counts, rows, seen = walk_models(models, by_spell, shared)
    for key in sorted(counts):
        print("%-46s %d" % (key, counts[key]))
    for key in sorted(rows):
        print(key, rows[key][:14])
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"counts": counts, "rows": rows}, f, indent=0, sort_keys=True)
    # every chain a realm spell reaches, for rendering/flat_chains.py to read each on a client
    with open(os.path.join(os.path.dirname(args.out), "spell_chains.json"), "w", encoding="utf-8") as f:
        json.dump({str(c): {"blend": r["BlendMode"], "layer": r["RenderLayer"], "textures": [x for x in r["TextureFileDataID"]], "flipU": r["NumFlipFramesU"], "flipV": r["NumFlipFramesV"], "start": r["StartWidth"], "end": r["EndWidth"], "spell": min(chains[c])}
                   for c, r in ((c, chain.t["SpellChainEffects"].get(c)) for c in sorted(chains)) if r}, f)
    faults = source_faults(*sources())
    faults += chain_blend_faults(blends, {13: 12})
    counts["chains reached"] = len(chains)
    for blend, n in blends.items():
        counts["chains of blend %d" % blend] = n
    for c in chains:
        row = chain.t["SpellChainEffects"].get(c)
        if row and sum(1 for x in row["TextureFileDataID"] if x) > 1:
            counts["chains of two or three textures"] += 1
        if row and (row["NumFlipFramesU"] > 1 or row["NumFlipFramesV"] > 1):
            counts["chains of flip frames"] += 1
        if row and row["EndWidth"] != row["StartWidth"]:
            counts["chains of an end width"] += 1
    named, read = preview_names(chain.t, shared.chain.has)
    print("a preview's names of Type 2 read:", read)
    faults += named
    if not read:
        faults.append("no preview name of Type 2 read: a pass that read nothing")
    unseen = mutations(counts)
    print("self-test: %s" % ("all seen" if not unseen else "NOT SEEN " + ", ".join(unseen)))
    faults += ["the check's own test did not see: " + x for x in unseen]
    if args.baseline:
        with open(BASELINE, "w", encoding="utf-8", newline="\n") as f:
            json.dump(counts, f, indent=0, sort_keys=True)
    with open(BASELINE, encoding="utf-8") as f:
        faults += judge(counts, json.load(f))
    for fault in faults:
        print("FAULT " + fault)
    shared.close()
    return 1 if faults and args.check else 0


if __name__ == "__main__":
    sys.exit(main())

"""Every M2 the client can load, and what each of its batches, emitters and ribbons is drawn by: retail's own program, a fallback of ours, or nothing. Docs: docs/ledger/LR29.md.

  python -I pipeline/tools/m2_render_census.py [--limit N] [--check]

Reads the archives in the client's order (retail_items.client_archives) and the client's own tables from the source, so a change there changes the count: kRows, kRecipes and ModeTextures from
M2RetailRender.cpp. A 3.3.5 file's batches take the shader id M2Shared.cpp gives them at load (SubstituteSimpleShaders, then the merge), ported below line by line. A file is one of:

  spell      retail's SpellVisualEffectName rows' model, or a 3.3.5 SpellVisualEffectName row's model (the whole table, not only what a realm's spell reaches: the spell walk is lane move's)
  character  character\\, or a pack of retail's bodies; gear: item\\, or a pack of retail's items; mount: a pack of retail's mounts; creature: creature\\ or a pack of retail's; world: the rest

Paths by batch, as SetupRetail decides:
  retail     retail's row or combiner program: M2RetailRender.cpp's for that row
  folded     a 3.3.5 batch the merge took into the one before it: its picture is its base's (M2Shared.cpp 1343)
  engine     the engine's old program. A drop until it is retail's own
  norow      a shader id past retail's table: the engine's
  proj       a batch asking for the projected draw (M2Batch flags & 4, or +6 bit 2 at version 0x112 and up, M2Shared.cpp): retail's BatchProj

--check fails when the source no longer answers the data: kRows against retail's table; a 3.3.5 merged batch, a 3.3.5 file's emitter, a ribbon, a GPID or RPID model the draw code does not take to retail's program (each is read
from the code, by the line that decides it, so a mutated source fails); a pixel or vertex program of M2RetailRender.cpp no precompile list holds. With --limit a sample only.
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
ROOT = os.path.dirname(os.path.dirname(HERE))
RENDER = os.path.join(ROOT, "client", "Engine", "Source", "Model2", "Retail", "M2RetailRender.cpp")
SEP = chr(92)

# Retail's own table, 0x103522880, 12.1.0.69933: (pixel, vertex) by row. Its non-row tables, 0x1035229A8 and 0x1035229C8.
RETAIL_ROWS = [(12, 3), (13, 3), (14, 3), (15, 6), (16, 3), (13, 7), (16, 7), (17, 3), (18, 3), (19, 6), (20, 7), (21, 3), (22, 3), (23, 3), (23, 7), (20, 2), (24, 3), (25, 6), (26, 0), (33, 8), (27, 10), (6, 11),
               (28, 2), (29, 7), (25, 10), (33, 12), (30, 13), (31, 2), (32, 13), (34, 7), (35, 14), (35, 15), (0, 0), (7, 11), (1, 8), (36, 11)]
RETAIL_LOW = [5, 2, 2, 13, 3, 2, 4, 13]
RETAIL_MOD = [11, 6, 6, 8, 7, 6, 9, 10]
# Retail's vertex ids to kRecipes' names, each read against its program (ledger): 0 T1, 1 T2, 2 Env... as M2GetVertexShaderID numbers them
RETAIL_VERTEX = {0: "R_T1", 2: "R_T1_T2", 3: "R_T1_ENV", 6: "R_T1_ENV_T1", 7: "R_T1_T1", 8: "R_EDGE_T1", 10: "R_T1_ENV_T2", 11: "R_EDGE_T1_T2", 12: "R_EDGE_ENV", 13: "R_T1_T2_T1", 14: "R_T1_T2_T3", 15: "R_COLOR_T1_T2_T3"}
BLENDS = ["opaque", "key", "alpha", "add", "add_na", "mod", "mod2x", "blendadd"]


def source_tables():
    with open(RENDER, encoding="utf-8", errors="replace") as f:
        text = f.read()
    modes = {m.group(1): int(m.group(2)) for m in re.finditer(r"(M_\w+) = (\d+)", text)}
    recipes = re.search(r"enum RecipeId : uint8_t \{(.*?)\};", text, re.S).group(1)
    recipe_names = [x.strip() for x in recipes.replace("\n", " ").split(",") if x.strip() and x.strip() != "R_COUNT"]
    rows_text = re.search(r"const Row kRows\[(\d+)\] = \{(.*?)\n\};", text, re.S)
    rows = [(a, b) for a, b in re.findall(r"\{ (R_\w+), (M_\w+) \}", rows_text.group(2))]
    tex = {}
    body = re.search(r"uint32_t ModeTextures\(uint32_t mode\) \{(.*?)\n\}", text, re.S).group(1)
    for block in re.finditer(r"((?:case M_\w+:\s*)+)return (\d);", body):
        for name in re.findall(r"case (M_\w+):", block.group(1)):
            tex[modes[name]] = int(block.group(2))
    default = int(re.search(r"default:\s*return (\d);", body).group(1))
    return modes, recipe_names, rows, tex, default, text


def source_paths(render):
    """What the draw code does, read from the lines that decide it: names the fault when one goes"""
    engine = os.path.join(os.path.dirname(os.path.dirname(RENDER)))
    with open(os.path.join(engine, "M2Model.cpp"), encoding="utf-8", errors="replace") as f:
        model = f.read()
    with open(os.path.join(engine, "CM2SceneRender.cpp"), encoding="utf-8", errors="replace") as f:
        scene = f.read()
    with open(os.path.join(engine, "Retail", "M2Retail.cpp"), encoding="utf-8", errors="replace") as f:
        parser = f.read()
    paths = {}
    # the merge's base takes retail's row only by this line of Describe, and SetupRetail stops only at the merged-out batch
    paths["merged"] = "uint16_t(batch.m_shader - 1)" in render and "batch->m_shader == 0x8000)) || !Describe(*batch, draw, engineFile, batchTextures)" in render
    paths["legacy emitter"] = "M2RetailSetupLegacyEmitter(emitter);" in model and "emitter->m_retailParticle.m_program && this->SetupRetailParticle(emitter)" in scene
    paths["ribbon one"] = "s_ribbonThree ? s_ribbonPixelShader : s_ribbonOnePixelShader" in render and "ribbon.m_textureIndices.m_count != 3" not in render
    paths["ribbon three"] = "s_ribbonThree = this->m_curShared->m_retail && ribbon.m_textureIndices.m_count >= 3" in render
    paths["gpid"] = "M2Retail::MakeFileName(geometryFile, \"m2\", fileName, sizeof(fileName));" in model and "chunk.m_tag == GPID ? model.m_particleGeometry" in parser
    paths["rpid"] = "M2Retail::MakeFileName(recursionFile, \"m2\", fileName, sizeof(fileName));" in model
    # the shape past the engine's: drawn as a plane
    paths["mesh emitter"] = "retail emitter shapes past the engine's (drawn as planes)" not in parser
    # every program of the file in the first use's list, as an ask of the pool
    head = render[render.index("void M2RetailPrecompileShaders()"):]
    names = set(re.findall(r"const char (k\w+(?:VertexShader|PixelShader|Shader))\[\]", render))
    named = set(re.findall(r"\bk\w+Shader\b", head))
    paths["precompile"] = sorted(names - named)
    paths["third texture"] = "RetailTextures(this->m_curShared, *batch)" in render and "m_batchesOverTwo" in parser
    paths["depth opacity"] = "(RetailMaterialFlags(this->m_curShared, batch->m_materialIndex) & 0x1000)" in render and "cDepthOpacity.x > 0.0" in render
    paths["skin"] = "draw.m_mode = M_SKIN;" in render and "#elif MODE == 37" in render and "PixelDefines(R_T1_T2_T1, M_SKIN" in render and "(this->m_data->m_flags & 0x80)" in render
    effect = re.search(r"for \(uint32_t effect : \{ ([^}]*) \}\)", head)
    used = {0, 1, 2, 7}
    listed = {int(x.strip().rstrip("u")) for x in effect.group(1).split(",")} if effect else set()
    paths["precompile effects"] = sorted(used - listed)
    return paths


class Tables:
    def __init__(self):
        self.modes, self.recipes, self.rows, self.tex, self.default, self.text = source_tables()
        self.mode_name = {v: k for k, v in self.modes.items()}

    def mode_textures(self, mode):
        return self.tex.get(mode, self.default)

    def describe(self, shader, textures):
        """M2RetailRender.cpp Describe: (recipe name, mode number, textures bound), None past the table"""
        if shader & 0x8000:
            row = shader & 0x7FFF
            if row >= len(self.rows):
                return None
            recipe, mode = self.rows[row][0], self.modes[self.rows[row][1]]
        elif textures == 1:
            recipe = "R_ENV" if shader & 0x80 else "R_T2" if shader & 0x4000 else "R_T1"
            mode = self.modes["M_MOD"] if shader & 0x70 else self.modes["M_OPAQUE"]
        else:
            if shader & 0x80:
                recipe = "R_ENV_ENV" if shader & 8 else "R_ENV_T1"
            else:
                recipe = "R_T1_ENV" if shader & 8 else "R_T1_T2" if shader & 0x4000 else "R_T1_T1"
            lower = shader & 7
            if shader & 0x70:
                mode = RETAIL_MOD[lower]
            else:
                mode = RETAIL_LOW[lower]
        return recipe, mode, min(min(self.mode_textures(mode), textures if textures else 1), 4)


def u32(b, at):
    return struct.unpack_from("<I", b, at)[0]


def u16(b, at):
    return struct.unpack_from("<H", b, at)[0]


def array(b, at, stride):
    """Bounded: a table past the body is empty"""
    count, offset = struct.unpack_from("<II", b, at)
    if count > 200000 or offset + count * stride > len(b):
        return 0, 0
    return count, offset


class M2:
    """A file's body and chunks, by what a draw reads"""

    def __init__(self, data):
        self.ok = False
        self.chunks = {}
        self.retail = False
        body = data
        if data[:4] == b"MD21":
            self.retail = True
            at = 0
            while at + 8 <= len(data):
                tag = data[at:at + 4]
                size = u32(data, at + 4)
                if at + 8 + size > len(data):
                    break
                self.chunks[tag.decode("latin1")] = data[at + 8:at + 8 + size]
                at += 8 + size
            body = self.chunks.get("MD21", b"")
        if body[:4] != b"MD20" or len(body) < 0x130:
            return
        self.body = body
        self.version = u32(body, 4)
        self.flags = u32(body, 0x10)
        self.retail = self.retail or self.version > 264
        n, o = array(body, 0x70, 4)
        self.materials = [(u16(body, o + i * 4), u16(body, o + i * 4 + 2)) for i in range(n)]
        n, o = array(body, 0x88, 2)
        self.coord_combos = [u16(body, o + i * 2) for i in range(n)]
        n, o = array(body, 0x90, 2)
        self.weight_combos = [u16(body, o + i * 2) for i in range(n)]
        n, o = array(body, 0x80, 2)
        self.texture_combos = [u16(body, o + i * 2) for i in range(n)]
        n, o = array(body, 0x98, 2)
        self.transform_combos = [u16(body, o + i * 2) for i in range(n)]
        self.transforms = u32(body, 0x60)
        self.colors = u32(body, 0x48)
        self.alphas = u32(body, 0x58)
        n, o = array(body, 0x50, 16)
        self.textures = [struct.unpack_from("<II", body, o + i * 16) for i in range(n)]
        self.combiners = []
        if self.flags & 8 and len(body) >= 0x138:
            n, o = array(body, 0x130, 2)
            self.combiners = [u16(body, o + i * 2) for i in range(n)]
        self.ok = True

    def emitters(self):
        stride = 0x1EC if self.retail else 0x1DC
        n, o = array(self.body, 0x128, stride)
        return [self.body[o + i * stride:o + (i + 1) * stride] for i in range(n)]

    def ribbons(self):
        n, o = array(self.body, 0x120, 176)
        return [self.body[o + i * 176:o + (i + 1) * 176] for i in range(n)]


class Batch:
    __slots__ = ("flags", "plane", "shader", "section", "geoset", "color", "material", "layer", "count", "combo", "coord", "weight", "transform", "state")

    def __init__(self, s, at):
        self.flags = s[at]
        self.plane = s[at + 1]
        self.shader, self.section, self.geoset, self.color, self.material, self.layer, self.count, self.combo, self.coord, self.weight, self.transform = struct.unpack_from("<11H", s, at + 2)
        self.state = 0


def skin_batches(s):
    if len(s) < 48 or s[:4] != b"SKIN":
        return None
    n, o = array(s, 36, 24)
    return [Batch(s, o + i * 24) for i in range(n)]


def at(values, index, default=0):
    return values[index] if 0 <= index < len(values) else default


def legacy_shaders(m, batches):
    """M2Shared.cpp 799 SubstituteSimpleShaders and 1317 the merge: what a 3.3.5 file's batches hold when the draw asks"""
    OPAQUE, MOD2X, MOD2X_NA, ENVMAP = 0, 4, 6, 8
    for b in batches:
        if b.shader & 0x8000 or b.material >= len(m.materials):
            continue
        blend = m.materials[b.material][1]
        if not m.flags & 8:
            coord = at(m.coord_combos, b.coord)
            op = 1 if blend != 0 else 0
            if coord > 2:
                op |= ENVMAP
            b.shader = op << 4
            if coord == 1:
                b.shader |= 0x4000
        else:
            combiner = b.shader
            ops = [0, 0]
            b.shader = 0
            for j in range(min(b.count, 2)):
                op = at(m.combiners, combiner + j)
                if j == 0 and blend == 0:
                    op = OPAQUE
                coord = at(m.coord_combos, b.coord + j)
                ops[j] = op | ENVMAP if coord > 2 else op
                if coord == 1 and j + 1 == b.count:
                    b.shader |= 0x4000
            b.shader |= ops[1] | (ops[0] << 4)
    # the merge
    layered = any(b.layer for b in batches)
    if not layered:
        return
    base = None
    material_index = 0xFFFFFFFF
    state0 = state1 = 0
    combo_value = lambda b: at(m.texture_combos, b.combo)
    for b in batches:
        if b.material == material_index:
            continue
        op = b.shader & 7
        if b.material >= len(m.materials):
            continue
        flags, blend = m.materials[b.material]
        material_index = b.material
        if not b.layer:
            state0 = state1 = 0
            if b.count and blend == 0:
                b.shader &= 0xFF8F
            base = b
        if base is None:
            continue
        base_flags = m.materials[base.material][0] if base.material < len(m.materials) else 0
        same_weight = at(m.weight_combos, base.weight) == at(m.weight_combos, b.weight)
        if state0 == 1:
            if blend in (2, 1) and b.count == 1 and not ((flags ^ base_flags) & 1) and combo_value(b) == combo_value(base) and same_weight:
                b.shader = 0x8000
                base.shader = 0x8001
                state0 = 3
                continue
            state0 = 0
        if state0 == 0:
            if blend == 0 and b.count == 2 and op in (MOD2X, MOD2X_NA):
                if not at(m.coord_combos, b.coord) and at(m.coord_combos, b.coord + 1) > 2:
                    state0 = 1
        if state1 == 1:
            if blend in (3, 6) and b.count == 1 and at(m.coord_combos, b.coord) > 2 and same_weight:
                b.shader = 0x8000
                base.shader = 0xE if blend != 3 else 0x8002
                base.count = 2
                state1 = 2
                continue
            state1 = 0
        elif state1 == 2:
            if blend in (2, 1) and b.count == 1 and not ((flags ^ base_flags) & 1) and combo_value(base) == combo_value(b) and same_weight:
                b.shader = 0x8000
                state1 = 3
                base.shader = 0x8003 if base.shader == 0x8002 else 0x8001
                continue
            state1 = 0
        elif state1 not in (0,):
            continue
        if blend == 0 and b.count == 1 and not at(m.coord_combos, b.coord):
            state1 = 1


def walk(limit, progress=True):
    import retail_items
    archives = retail_items.client_archives()
    owner = {}
    for archive in archives:
        try:
            names = archive.names()
        except Exception:  # noqa: BLE001 -- an archive with no list holds none by name
            continue
        pack = os.path.basename(getattr(archive, "path", "") or "").lower()
        for name in names:
            low = name.lower()
            if low.endswith(".m2") and low not in owner:
                owner[low] = (archive, pack)
            elif low.endswith(".skin") and low not in owner:
                owner[low] = (archive, pack)
    models = sorted(n for n in owner if n.endswith(".m2"))
    if limit:
        models = models[:: max(1, len(models) // limit)]
    return models, owner


def spell_models():
    """Which files a spell's effects name"""
    found = set()
    try:
        from retail_db2 import Tables as Db2
        for row in Db2()["SpellVisualEffectName"]:
            fid = row.get("ModelFileDataID") or 0
            if fid:
                found.add("filedata" + SEP + "%d.m2" % fid)
    except Exception as error:  # noqa: BLE001
        print("retail's SpellVisualEffectName not read:", error)
    try:
        from retail_items import game_table
        table = game_table("SpellVisualEffectName")
        for i in range(table.count):
            value = table.str(i, 2)
            if value and value.lower().endswith((".mdx", ".m2", ".mdl")):
                found.add(value.lower().replace("/", SEP).rsplit(".", 1)[0] + ".m2")
    except Exception as error:  # noqa: BLE001
        print("3.3.5's SpellVisualEffectName not read:", error)
    return found


def group_of(name, pack, spells):
    if name in spells:
        return "spell"
    if name.startswith("character" + SEP) or pack.startswith("retail-races"):
        return "character"
    if name.startswith("item" + SEP) or pack.startswith("retail-items") or pack.startswith("retail-wardrobe"):
        return "gear"
    if pack.startswith("retail-mounts"):
        return "mount"
    if name.startswith("creature" + SEP) or pack.startswith("retail-creatures"):
        return "creature"
    if pack.startswith("retail-spellvisuals") or name.startswith("spells" + SEP):
        return "spell"
    return "world"


# Rows known and written down, each with its reason, so the exit code means something: a new fault fails the run, a row here that no longer matches fails it too. They stay counted as drops in the output and in docs/ledger/LR29.md.
WAIVED = {
    "FAULT spell: 3 emitters: shape past the engine's": "filedata 647843, retail's bone emitter 0x10118F9E0 drawn as a plane: kits 28175, 34576, 36386, no spell of the realm's pairs reaches them. A drop, not built",
    "FAULT world: 1 emitters: shape past the engine's": "filedata 1361769, as above, in the journal's models",
    "FAULT world: 1 batches: material past the table": "world\\generic\\dwarf\\passive doodads\\excavationcrane: 3.3.5's own file, a batch of no texture naming no material",
}


def row_faults(tables):
    faults = []
    if len(tables.rows) != len(RETAIL_ROWS):
        faults.append("FAULT kRows holds %d rows, retail's table %d" % (len(tables.rows), len(RETAIL_ROWS)))
    for i, (recipe, mode) in enumerate(tables.rows):
        if i < len(RETAIL_ROWS):
            pixel, vertex = RETAIL_ROWS[i]
            if tables.modes[mode] != pixel:
                faults.append("FAULT kRows[%d] mode %s is %d, retail's pixel program %d" % (i, mode, tables.modes[mode], pixel))
            if RETAIL_VERTEX.get(vertex) != recipe:
                faults.append("FAULT kRows[%d] recipe %s, retail's vertex program %d is %s" % (i, recipe, vertex, RETAIL_VERTEX.get(vertex)))
    return faults


def self_test(tables):
    """The check's own test: each decision taken out of the source, the check must say so. Returns the lines it could not see"""
    text = tables.text
    unseen = []
    for name, old, new, key in (("the merged row", "uint16_t(batch.m_shader - 1)", "batch.m_shader", "merged"),
                                ("ribbon's program", "s_ribbonThree ? s_ribbonPixelShader : s_ribbonOnePixelShader", "s_ribbonPixelShader", "ribbon one")):
        if old not in text or source_paths(text.replace(old, new))[key]:
            unseen.append(name)
    head = text.index("void M2RetailPrecompileShaders()")
    without = text[:head] + text[head:].replace("kRefractionPixelShader", "kRibbonPixelShader")
    if "kRefractionPixelShader" not in source_paths(without)["precompile"]:
        unseen.append("a program no first use list holds")
    without = text[:head] + text[head:].replace("{ 0u, 1u, 2u, 7u }", "{ 0u, 2u, 7u }")
    if 1 not in source_paths(without)["precompile effects"]:
        unseen.append("a model effect no first use list holds")
    swapped = Tables.__new__(Tables)
    swapped.__dict__.update(tables.__dict__)
    swapped.rows = [tables.rows[1], tables.rows[0]] + tables.rows[2:]
    if row_faults(tables) or not row_faults(swapped):
        unseen.append("kRows against retail's table")
    return unseen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--out", default=os.path.join(ROOT, "retail-pipeline", "out", "offline", "m2_render_census.json"))
    args = parser.parse_args()
    tables = Tables()
    faults = row_faults(tables)
    unseen = self_test(tables)
    if unseen:
        print("the check's own test: it did not see:", unseen)
        return 1
    print("self-test: 5 mutations of the source seen")
    paths = source_paths(tables.text)
    models, owner = walk(args.limit)
    spells = spell_models()
    print("models %d, a spell's names %d, of them in our archives %d" % (len(models), len(spells), sum(1 for s in spells if s in owner)))
    ByGroup = lambda: collections.defaultdict(collections.Counter)
    batch_paths, combos, blends, material_flags, batch_flags, emitter_kinds, emitter_flags, ribbons, chunks, examples, tracks = ByGroup(), ByGroup(), ByGroup(), ByGroup(), ByGroup(), ByGroup(), ByGroup(), ByGroup(), ByGroup(), {}, ByGroup()
    files = collections.Counter()
    missing = collections.Counter()

    def example(key, name):
        examples.setdefault(key, [])
        if len(examples[key]) < 6:
            examples[key].append(name)

    for number, name in enumerate(models):
        archive, pack = owner[name]
        try:
            data = archive.read(name)
        except Exception:  # noqa: BLE001
            data = None
        if not data:
            missing["unreadable"] += 1
            continue
        m = M2(data)
        group = group_of(name, pack, spells)
        if not m.ok:
            missing["not an m2"] += 1
            continue
        files[group] += 1
        files["retail " + group if m.retail else "3.3.5 " + group] += 1
        for tag in m.chunks:
            if tag not in ("MD21",):
                chunks[group][tag] += 1
        # the first skin, as a draw takes it
        if m.retail:
            sfid = m.chunks.get("SFID", b"")
            skin_name = "filedata" + SEP + "%d.skin" % u32(sfid, 0) if len(sfid) >= 4 else None
        else:
            skin_name = name[:-3] + "00.skin"
        skin = None
        if skin_name and skin_name in owner:
            try:
                skin = owner[skin_name][0].read(skin_name)
            except Exception:  # noqa: BLE001
                skin = None
        batches = skin_batches(skin) if skin else None
        if batches is None:
            batch_paths[group]["no skin"] += 1
            example("no skin " + group, name)
            batches = []
        if not m.retail:
            legacy_shaders(m, batches)
        for b in batches:
            count = b.count
            if b.material >= len(m.materials):
                batch_paths[group]["material past the table"] += 1
                continue
            mflags, blend = m.materials[b.material]
            blends[group][BLENDS[blend] if blend < 8 else "past:%d" % blend] += 1
            if blend >= 8:
                example("blend past the table", name)
            for bit in range(16):
                if mflags & (1 << bit):
                    material_flags[group]["0x%x" % (1 << bit)] += 1
            for bit in range(8):
                if b.flags & (1 << bit):
                    batch_flags[group]["0x%x" % (1 << bit)] += 1
            if at(m.transform_combos, b.transform, 0xFFFF) != 0xFFFF:
                tracks[group]["a texture transform"] += 1
            if b.color != 0xFFFF:
                tracks[group]["a colour track"] += 1
            if at(m.weight_combos, b.weight, 0xFFFF) != 0xFFFF:
                tracks[group]["a transparency track"] += 1
            types = [at(m.textures, at(m.texture_combos, b.combo + k), (0, 0))[0] for k in range(min(b.count, 4))]
            if 1 in types and m.retail and m.flags & 0x80:
                batch_paths[group]["a body's skin: retail's Skin on a merged body" if paths["skin"] else "engine: a body's skin, Skin not drawn"] += 1
            elif 6 in types and m.retail and m.flags & 0x80:
                batch_paths[group]["a body's hair: retail's Skin or its own on a merged body"] += 1
            if m.retail and b.count > 2:
                batch_paths[group]["over two textures, all drawn" if paths["third texture"] else "engine: over two textures, the first two drawn"] += 1
            if m.retail and mflags & 0x1000:
                batch_paths[group]["depth-based opacity" if paths["depth opacity"] else "engine: depth-based opacity not drawn"] += 1
            if b.flags & 4:
                batch_paths[group]["proj"] += 1
                if blend == 5 and b.count >= 2:
                    batch_paths[group]["proj, Mod blend, two textures or more"] += 1
                combos[group]["projected %d" % b.count] += 1
                continue
            if not m.retail and b.shader == 0x8000:
                batch_paths[group]["folded"] += 1
                continue
            if not m.retail and b.shader & 0x8000:
                if not paths["merged"]:
                    batch_paths[group]["engine merged 0x%x" % b.shader] += 1
                    example("engine merged 0x%x" % b.shader, name)
                    continue
                batch_paths[group]["3.3.5 merged, retail row %d" % ((b.shader & 0x7FFF) - 1)] += 1
                b.shader = 0x8000 | ((b.shader & 0x7FFF) - 1)
            if m.retail and not b.shader & 0x8000 and m.flags & 8 and m.combiners:
                batch_paths[group]["retail flag 8 by combos"] += 1
                example("retail flag 8 by combos", name)
            d = tables.describe(b.shader, count)
            if d is None:
                batch_paths[group]["norow"] += 1
                example("norow 0x%x" % b.shader, name)
                continue
            batch_paths[group]["retail row" if b.shader & 0x8000 else "retail combiner"] += 1
            combos[group]["%s %s t%d" % (d[0], tables.mode_name[d[1]], d[2])] += 1
            if count < tables.mode_textures(d[1]):
                batch_paths[group]["fewer textures than its mode reads"] += 1
                example("fewer %s %d" % (tables.mode_name[d[1]], count), name)
        # emitters
        for record in m.emitters():
            flags = u32(record, 4)
            blend = record[0x28]
            kind = record[0x29]
            multi = bool(m.retail and flags & 0x10000000)
            refraction = bool(m.retail and not multi and flags & 0x100000)
            program = ("3.3.5 file: t1" if paths["legacy emitter"] else "3.3.5 file: the engine's") if not m.retail else "multi+txac" if multi and "TXAC" in m.chunks else "multi" if multi else "refraction" if refraction else "t1"
            emitter_kinds[group]["program " + program] += 1
            emitter_kinds[group]["type %d" % kind] += 1
            if kind > 3 or kind == 0:
                emitter_kinds[group]["shape past the engine's" if not paths["mesh emitter"] else "mesh shape"] += 1
                example("emitter shape %d" % kind, name)
            emitter_kinds[group]["blend %s" % (BLENDS[blend] if blend < 8 else "past:%d" % blend)] += 1
            if blend >= 8:
                example("emitter blend past the table", name)
            if u32(record, 0x18) > 1:
                emitter_kinds[group]["a model particle (name)"] += 1
                example("model particle", name)
            if u32(record, 0x20) > 1:
                emitter_kinds[group]["recursion (name)"] += 1
                example("recursion", name)
            for bit in range(32):
                if flags & (1 << bit):
                    emitter_flags[group]["0x%x" % (1 << bit)] += 1
            if not multi and record[0x2C] if m.retail else False:
                emitter_kinds[group]["multi param without multi"] += 1
        for key, tag, label, have in (("gpid", "GPID", "a model particle (GPID)", paths["gpid"]), ("rpid", "RPID", "recursion (RPID)", paths["rpid"])):
            ids = m.chunks.get(tag, b"")
            for at_ in range(0, len(ids) - 3, 4):
                fid = u32(ids, at_)
                if fid:
                    file = "filedata" + SEP + "%d.m2" % fid
                    emitter_kinds[group][label + (" drawn" if have else " DROPPED")] += 1
                    if file not in owner:
                        emitter_kinds[group][label + " file not in the archives"] += 1
                        example(label + " file missing", file)
        for record in m.ribbons():
            textures = u32(record, 0x14)
            program = ("gpuribbon" if paths["ribbon three"] else "the engine's") if m.retail and textures >= 3 else "ribbon" if paths["ribbon one"] else "the engine's"
            ribbons[group]["%s, %d textures, %s" % ("retail" if m.retail else "3.3.5", textures, program)] += 1
        if number and number % 5000 == 0:
            print("  ...", number, flush=True)

    result = {"files": files, "missing": missing, "batch_paths": batch_paths, "combos": combos, "blends": blends, "material_flags": material_flags, "batch_flags": batch_flags, "emitters": emitter_kinds,
              "emitter_flags": emitter_flags, "ribbons": ribbons, "chunks": chunks, "tracks": tracks, "examples": examples}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=0, sort_keys=True)
    print("files", dict(files), "unread", dict(missing))
    for title, table in (("batches", batch_paths), ("emitters", emitter_kinds), ("ribbons", ribbons)):
        print(title)
        for group in sorted(table):
            print(" ", group, dict(table[group].most_common(24)))
    print("written", args.out)
    # what the data asks of the source: each is a count of rows drawn other than by retail's program
    for group in sorted(set(batch_paths) | set(emitter_kinds) | set(ribbons)):
        for key, value in batch_paths[group].items():
            if key.startswith(("engine", "norow", "material past")):
                faults.append("FAULT %s: %d batches: %s" % (group, value, key))
        for key, value in emitter_kinds[group].items():
            if "the engine's" in key or "DROPPED" in key:
                faults.append("FAULT %s: %d emitters: %s" % (group, value, key))
        for key, value in ribbons[group].items():
            if "the engine's" in key:
                faults.append("FAULT %s: %d ribbons: %s" % (group, value, key))
    if paths["precompile"]:
        faults.append("FAULT programs no first-use list holds: %s" % ", ".join(paths["precompile"]))
    if paths["precompile effects"]:
        faults.append("FAULT model effects no first-use list holds: %s" % paths["precompile effects"])
    if args.check:
        full = not args.limit
        left = []
        seen = set()
        for line in faults:
            if line in WAIVED:
                seen.add(line)
                print("WAIVED", line, "--", WAIVED[line])
            else:
                left.append(line)
        if full:
            left.extend("FAULT a waiver matches nothing: " + line for line in WAIVED if line not in seen)
        for line in left:
            print(line)
        print("%d faults, %d waived, drops still counted" % (len(left), len(seen)))
        return 1 if left else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

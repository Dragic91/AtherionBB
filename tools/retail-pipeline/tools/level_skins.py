"""Blizzard's lighter levels of a model, as the client must read them. docs/ledger/LR35.md.

  python -I pipeline/tools/level_skins.py [pack.MPQ]            every level of every file of the art's models pack, and the client's reader in this tree. Exit 1 on any fault
  python -I pipeline/tools/level_skins.py --source-at <rev>     the same, the reader as it stood at a commit: f4053ed3, the build of 2026-11-04 06:48, fails
  python -I pipeline/tools/level_skins.py --mutate              each mutation of the data and of the reader must fail
  python -I pipeline/tools/level_skins.py --edges <fid> <level> the median triangle edge of a level as the file means it, and as a reader without its base gets it

A file with flag 0x2000 at +16 holds each level's vertices after the last's, and a skin's table counts from its own +44. Retail: vertices + 48 * skin[+44] under that flag, else 0 (0x1010DC350, 0x1010DE380, 0x1010E21D0, 0x1011A4D60; the skin of a level at
shared + 88 * level + 624). Read with no base, a level's triangles join points across the whole model: the blob of the owner's picture 109, 2026-11-04. This reads files and source. What a client holds is proofs/world_art.py's, ATHERION_DEV_WORLDART_LEVELEDGES.
"""
import csv
import os
import re
import struct
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
READER = "client/Engine/Source/Model2/Retail/M2Retail.cpp"
WORKSPACE = os.path.dirname(os.path.dirname(ROOT)) if os.path.basename(os.path.dirname(ROOT)) == "lanes" else os.path.dirname(ROOT)
DEFAULT_PACKS = os.path.join(WORKSPACE, "downloads", "world_art", "packs")
EDGE_LIMIT = 10.0   # a level's median edge over its first skin's, as read: 8.1 at most in all the art's levels read with their base, 24.8 without
VERTEX = [("p", "<3f4"), ("w", "<4u1"), ("b", "<4u1"), ("n", "<3f4"), ("uv", "<2f4"), ("uv2", "<2f4")]


def median_edge(positions, look, tris):
    """What ATHERION_DEV_WORLDART_LEVELEDGES reads: the first two corners of each triangle, the middle of the sorted lengths."""
    if not len(tris):
        return 0.0
    corners = tris.reshape(-1, 3)
    a = positions[look[corners[:, 0]]]
    b = positions[look[corners[:, 1]]]
    lengths = np.sort(np.sqrt(((a - b) * (a - b)).sum(1)))
    return float(lengths[len(lengths) // 2])


def skin_view(skin):
    n_look, o_look, n_tris, o_tris = struct.unpack_from("<IIII", skin, 4)
    look = np.frombuffer(skin, dtype="<u2", count=n_look, offset=o_look).astype(np.int64)
    tris = np.frombuffer(skin, dtype="<u2", count=n_tris, offset=o_tris).astype(np.int64)
    return look, tris, struct.unpack_from("<I", skin, 44)[0]


def walk_file(name, model, read_skin, based=True):
    """(levels, wrong to a reader with no base, the worst of those, faults) of one model. The art's rule: each level's vertices right after the last's, as all of its files hold them. based: what the reader takes, the one under test: each level's edges against the first skin's as that reader gets them."""
    faults = []
    d = model.d
    n_vertices, o_vertices = model.arr(60)
    flag = bool(struct.unpack_from("<I", d, 16)[0] & 0x2000)
    vertices = np.frombuffer(d, dtype=VERTEX, count=n_vertices, offset=o_vertices)["p"]
    before = 0
    levels = wrong = 0
    worst = 0.0
    first_edge = 0.0
    for index, skin_id in enumerate(model.sfid):
        skin = read_skin(skin_id)
        if not skin or skin[:4] != b"SKIN":
            faults.append("%s skin %d: %d is not in the archives" % (name, index, skin_id))
            continue
        look, tris, word = skin_view(skin)
        base = word if flag else 0
        if not flag and word > 256:
            faults.append("%s skin %d: no flag 0x2000 and +44 is %d, no bone count" % (name, index, word))
        if index == 0 and base:
            faults.append("%s first skin: its vertices start at %d" % (name, base))
        if len(look) and base + int(look.max()) >= n_vertices:
            faults.append("%s skin %d: base %d + table %d past the %d vertices" % (name, index, base, int(look.max()), n_vertices))
            continue
        if len(look) and base + int(look.max()) > 0xFFFF:
            faults.append("%s skin %d: past what a table of 16 bits names" % (name, index))
        if len(tris) and int(tris.max()) >= len(look):
            faults.append("%s skin %d: a triangle past its table" % (name, index))
            continue
        if flag and base != before:
            faults.append("%s skin %d: starts at %d, the levels before hold %d" % (name, index, base, before))
        if not index:
            first_edge = median_edge(vertices, look + base, tris)
        if index:
            levels += 1
            right = median_edge(vertices, look + base, tris)
            bare = median_edge(vertices, look, tris)
            as_read = right if based else bare
            if as_read > EDGE_LIMIT * max(first_edge, 1e-3):
                faults.append("%s level %d: edges %.2f, %.1f times its first skin's %.2f" % (name, index, as_read, as_read / max(first_edge, 1e-3), first_edge))
            if base and abs(bare - right) > 0.01 * max(right, 1e-3):
                wrong += 1
                worst = max(worst, bare / max(right, 1e-3))
        before += len(look)
    return levels, wrong, worst, faults


def walk_pack(path, mutate=None, based=True):
    import retail_world_assets as world
    import storm
    faults = []
    files = levels = wrong = 0
    worst = 0.0
    # the packs are parts: a file in one may name a skin in the next
    import glob
    parts = [storm.Archive(q) for q in sorted({os.path.normpath(path)} | {os.path.normpath(q) for q in glob.glob(os.path.join(os.path.dirname(path), "world-art-models*.MPQ"))})]
    try:
        def read_any(name):
            for pack in parts:
                data = pack.read(name)
                if data:
                    return data
            return None

        def read_skin(skin_id):
            data = read_any("filedata\\%d.skin" % skin_id)
            return mutate(skin_id, data) if mutate and data else data

        for pack in parts:
            for name in [n for n in pack.names() if n.lower().endswith(".m2")]:
                model = world.Model(pack.read(name))
                if not model.retail or not model.sfid:
                    continue
                files += 1
                a, b, c, found = walk_file(name, model, read_skin, based)
                levels += a
                wrong += b
                worst = max(worst, c)
                faults += found
    finally:
        for pack in parts:
            pack.close()
    if not files or not levels:
        faults.append("nothing walked: %d files, %d levels" % (files, levels))
    return files, levels, wrong, worst, faults


def check_reader(text):
    """The reader takes a skin's base under the file's flag, checks it within the model and 16 bits, and everything after it reads the based table."""
    faults = []
    start = text.find("bool PrepareSkin(")
    body = text[start:start + 6000] if start >= 0 else ""
    if not body:
        faults.append("no PrepareSkin")
    if "data.m_flags & 0x2000" not in body:
        faults.append("the reader does not ask the file's flag 0x2000")
    if not re.search(r"vertexBase = vertexBaseFile \? U32\(skin, 44\) : 0;", body):
        faults.append("the reader takes no vertex base from +44")
    if "uint64_t(U16(skinVertices, size_t(i) * 2)) + vertexBase" not in body:
        faults.append("the reader does not add the base to a skin's table")
    if "vertex >= data.m_vertices.m_count || vertex > 0xFFFF" not in body:
        faults.append("the based vertex is not bounded")
    if "skinVertices = baseVertices.data();" not in body:
        faults.append("what follows does not read the based table")
    return faults


def check_stock_path(shared):
    """3.3.5's own files never reach the reader: both ways to PrepareSkin stand under this->m_retail."""
    faults = []

    def encloses(guard_text, at):
        # the guard's own brace still open at the call: every block between them closed again
        guard = shared.rfind(guard_text, 0, at) if at >= 0 else -1
        if guard < 0:
            return False
        between = shared[shared.find("{", guard) + 1:at]
        depth = 1
        for character in between:
            depth += 1 if character == "{" else -1 if character == "}" else 0
            if depth <= 0:
                return False
        return True

    if not encloses("if (this->m_retail) {", shared.find(" ok = M2Retail::PrepareSkin(")):
        faults.append("the main thread's PrepareSkin is not under this->m_retail")
    if not encloses("if (this->m_retail && ", shared.find("this->m_asyncObject->m_readWork = M2RetailPrepareSkinOnRead;")):
        faults.append("the reader thread's PrepareSkin is not under this->m_retail")
    return faults


def shared_source(rev=None):
    name = "client/Engine/Source/Model2/M2Shared.cpp"
    if rev:
        return subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (rev, name)], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def source_at(rev):
    if rev:
        return subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (rev, READER)], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    with open(os.path.join(ROOT, READER), encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


def repo_source(name, rev=None):
    if rev:
        return subprocess.run(["git", "-C", ROOT, "show", "%s:%s" % (rev, name)], capture_output=True, check=True).stdout.decode("utf-8", "replace")
    with open(os.path.join(ROOT, name), encoding="utf-8", errors="replace", newline="") as f:
        return f.read()


NEAR_FILES = {"lod": "client/WoW/Source/WorldClient/MapDoodadDef.cpp", "shared": "client/Engine/Source/Model2/M2Shared.h", "scene": "client/Engine/Source/Model2/M2Scene.cpp", "model": "client/Engine/Source/Model2/M2Model.cpp"}


def near_sources(rev=None):
    return {key: repo_source(name, rev) for key, name in NEAR_FILES.items()}


def check_near(texts):
    """LR43: a row at a level draws the file's first skin beside the camera, and a retail batch of flag 0x40 keeps its weight out of its alpha, in every place an alpha is read."""
    faults = []
    lod = texts["lod"]
    body = lod[lod.find("void CMapDoodadDef::SelectLod()"):lod.find("void CMapDoodadDef::ExtendBounds")]
    band = lod[lod.find("uint32_t CMapDoodadDef::RowNearLevel"):lod.find("bool CMapDoodadDef::RowNearLevelsOn")]
    if "RowNearLevelsOn() ? RowNearLevel(" not in body:
        faults.append("SelectLod takes no level by distance under a row at a level")
    if "this->m_lodModels[rowLevel] = model;" not in body or "this->m_lod = uint8_t(rowLevel);" not in body:
        faults.append("SelectLod does not seat a row's own model at its level: the first switch would lose it")
    if 'wanted ? "_lod%u.m2" : ".m2"' not in body:
        faults.append("SelectLod does not name the root for level 0 under a row: `_lod0` opens the wrong skin (M2Shared.cpp LoadSkinProfile)")
    if "std::min(level, rowLevel)" not in band:
        faults.append("the band can draw a level lighter than its row's")
    if "distance <= band ? 0u" not in band:
        faults.append("no first skin inside the band")
    if "!(shared->m_retail && (batch->m_flags & 0x40))" not in texts["shared"]:
        faults.append("M2BatchAlphaByWeight does not take flag 0x40 of a retail batch alone")
    for key, want in (("scene", 2), ("model", 4)):
        if texts[key].count("M2BatchAlphaByWeight(") != want:
            faults.append("%s: %d reads of the weight by the rule, %d expected" % (NEAR_FILES[key], texts[key].count("M2BatchAlphaByWeight("), want))
        if re.search(r"if \(batch->m_textureCount\) \{\r?\n\s+alpha \*=", texts[key]):
            faults.append("%s: an alpha takes the weight past the rule" % NEAR_FILES[key])
    return faults


def placements_of_level_rows(packs):
    """Rows of the art's table that stand at a level at every distance, and how many placements they hold, by mapping.tsv's own count."""
    import storm
    import world_art
    with storm.Archive(os.path.join(packs, "world-art-tables.MPQ")) as a:
        rows = world_art.read_table(a.read(world_art.TABLE))
    drawn = {r["key"]: r["drawn"] for r in rows}
    numbers = world_art.palette_numbers()
    total = 0
    named = []
    with open(os.path.join(ROOT, "retail-pipeline", "retail", "world_art", "mapping.tsv"), encoding="utf-8", newline="") as f:
        for line in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if not line or line[0].startswith("#") or len(line) < 13:
                continue
            key = world_art.row_key({"old": line[0], "zone": line[1], "inset": int(line[19]) if len(line) > 19 else 0}, numbers)
            if "_lod" in drawn.get(key, "").lower():
                total += int(line[12])
                named.append((int(line[12]), line[0], drawn[key]))
    named.sort(reverse=True)
    return sum(1 for v in drawn.values() if "_lod" in v.lower()), len(rows), total, named


def with_word(skin, word):
    out = bytearray(skin)
    struct.pack_into("<I", out, 44, word)
    return bytes(out)


def mutate(models):
    reader = source_at(None)
    assert not check_reader(reader), check_reader(reader)
    mutations = [
        ("the flag not asked", reader.replace("data.m_flags & 0x2000", "data.m_flags & 0x4000")),
        ("no base read", reader.replace("vertexBaseFile ? U32(skin, 44) : 0;", "0;")),
        ("the base not added", reader.replace("uint64_t(U16(skinVertices, size_t(i) * 2)) + vertexBase", "uint64_t(U16(skinVertices, size_t(i) * 2))")),
        ("no bound", reader.replace("vertex >= data.m_vertices.m_count || vertex > 0xFFFF", "false")),
        ("the based table not used", reader.replace("skinVertices = baseVertices.data();", "")),
        ("the reader of the 06:48 build", source_at("f4053ed3")),
    ]
    shared = shared_source()
    assert not check_stock_path(shared), check_stock_path(shared)
    caught = 0
    opened = re.sub(r"if \(this->m_retail\) \{(\r?\n\s+uint32_t maxBones = 256;)", r"if (true) {\1", shared)
    for label, text in (("the main thread's way open to any file", opened), ("the reader's way open to any file", shared.replace("if (this->m_retail && !(g_gxPerfOff & 1024)", "if (!(g_gxPerfOff & 1024)"))):
        found = check_stock_path(text) if text != shared else []
        print("  caught" if found else "  NOT CAUGHT", label, found[:1])
        caught += 1 if found else 0
    total = 2
    for label, text in mutations:
        found = check_reader(text)
        print("  caught" if found else "  NOT CAUGHT", label, found[:1])
        caught += 1 if found else 0
    total += len(mutations)

    import retail_world_assets as world
    import storm
    first = second = None
    with storm.Archive(models) as pack:
        for name in pack.names():
            if name.lower().endswith(".m2"):
                candidate = world.Model(pack.read(name))
                if candidate.retail and len(candidate.sfid) > 1 and struct.unpack_from("<I", candidate.d, 16)[0] & 0x2000:
                    first, second = candidate.sfid[0], candidate.sfid[1]
                    break
    assert first is not None, "no file with levels"
    changes = [
        ("a level's base one too many", lambda i, s: with_word(s, struct.unpack_from("<I", s, 44)[0] + 1) if i == second else s),
        ("a level's base past the vertices", lambda i, s: with_word(s, 0x7FFFFFF) if i == second else s),
        ("a first skin with a base", lambda i, s: with_word(s, 1) if i == first else s),
        ("a level's base taken away", lambda i, s: with_word(s, 0) if i == second else s),
    ]
    for label, change in changes:
        found = walk_pack(models, change)[4]
        print("  caught" if found else "  NOT CAUGHT", label, len(found), found[:1])
        caught += 1 if found else 0
        total += 1
    found = walk_pack(models, based=False)[4]
    print("  caught" if found else "  NOT CAUGHT", "the walk as a reader with no base gets it", len(found), found[:1])
    caught += 1 if found else 0
    total += 1
    texts = near_sources()
    assert not check_near(texts), check_near(texts)
    near = [
        ("no level by distance", "lod", "RowNearLevelsOn() ? RowNearLevel(", "RowNearLevelsOn() ? rowLevel + 0 * RowNearLevel("),
        ("a row's model not seated", "lod", "this->m_lodModels[rowLevel] = model;", ""),
        ("level 0 named _lod0", "lod", 'wanted ? "_lod%u.m2" : ".m2"', '"_lod%u.m2"'),
        ("a level lighter than the row", "lod", "std::min(level, rowLevel)", "level"),
        ("no first skin", "lod", "distance <= band ? 0u", "distance <= 0.0f ? 0u"),
        ("flag 0x40 read on any file", "shared", "!(shared->m_retail && (batch->m_flags & 0x40))", "!(batch->m_flags & 0x40)"),
        ("flag 0x40 not read", "shared", "(batch->m_flags & 0x40)", "(batch->m_flags & 0x20)"),
        ("the draw's alpha past the rule", "scene", "if (M2BatchAlphaByWeight(model->m_shared, batch)) {", "if (batch->m_textureCount) {"),
        ("the shadow's alpha past the rule", "model", "if (M2BatchAlphaByWeight(this->m_shared, batch)) {", "if (batch->m_textureCount) {"),
    ]
    for label, key, old, new in near:
        changed = dict(texts)
        changed[key] = texts[key].replace(old, new)
        found = check_near(changed) if changed[key] != texts[key] else []
        print("  caught" if found else "  NOT CAUGHT", label, found[:1])
        caught += 1 if found else 0
        total += 1
    print("mutations %d, caught %d" % (total, caught))
    return 0 if caught == total else 1


def main():
    args = sys.argv[1:]
    packs = os.environ.get("ATHERION_WORLD_ART_PACKS", DEFAULT_PACKS)
    models = os.path.join(packs, "world-art-models.MPQ")
    if args[:1] == ["--edges"]:
        import retail_world_assets as world
        import storm
        with storm.Archive(models) as pack:
            model = world.Model(pack.read("filedata\\%s.m2" % args[1]))
            n, at = model.arr(60)
            look, tris, base = skin_view(pack.read("filedata\\%d.skin" % model.sfid[int(args[2])]))
            positions = np.frombuffer(model.d, dtype=VERTEX, count=n, offset=at)["p"]
            print("as the file means it %.4f, without its base %.4f" % (median_edge(positions, look + base, tris), median_edge(positions, look, tris)))
        return 0
    if args[:1] == ["--mutate"]:
        return mutate(models)
    rev = args[1] if args[:1] == ["--source-at"] else None
    path = args[0] if args and not args[0].startswith("--") else models
    reader = check_reader(source_at(rev))
    files, levels, wrong, worst, faults = walk_pack(path, based=not reader)
    faults += check_stock_path(shared_source(rev))
    faults += check_near(near_sources(rev))
    level_rows, rows, placements, named = placements_of_level_rows(packs)
    print("the walk: %d files, %d levels, %d of them wrong to a reader with no base, worst %.1f times the edge" % (files, levels, wrong, worst))
    print("the table: %d of %d rows stand at a level at every distance, %d placements" % (level_rows, rows, placements))
    for count, old, drawn in named[:12]:
        print("   %6d %s -> %s" % (count, old, drawn))
    bad = faults + ["the reader: " + f for f in reader]
    print("faults by the edges and the rest: %d" % len(faults))
    if reader:
        bad.append("with this reader %d levels and %d placements draw triangles across the whole model" % (wrong, placements))
    for fault in bad[:40]:
        print(" FAULT", fault)
    print("FAIL %d" % len(bad) if bad else "holds")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

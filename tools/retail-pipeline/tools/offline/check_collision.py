"""Collision data as the world's queries believe it: every model's collision arrays, every map object group's BSP, 3.3.5's and retail's alike. It reaches the same intersect in both forms or it is counted here.
# CM2Scene::HitTestCollision and EndHitTestCollisionWorld index the positions by the indices with no test; CM2Model::GetCollisionFacets walks the normals' count and reads the indices three by each. CMapObjGroup::Intersect and GetTris
# walk MOBN, take faces from MOBR, and take three indices of MOVI for each. A retail file's body comes through M2Retail's or CreateRetailDataPointers' token walk, which test the arrays' extents and not these.
# check_bodies walks 3.3.5's groups; a retail group (MPY2, MOVX, chunks in any order) and every model's collision is walked here. docs/ledger/LR34.md.
"""
import collections
import os
import re
import struct

import check_textures

BSL = "\\"
HEAD = 0x138
BOUNDS_RADIUS = 0xD4
INDICES = 0xD8
POSITIONS = 0xE0
NORMALS = 0xE8


def u32(data, at):
    return struct.unpack_from("<I", data, at)[0]


def collision_faults(head, size, read):
    """head: the MD20 body's first HEAD bytes. read(at, count): bytes of the body. Returns (faults, facts)."""
    out = []
    indices_count, indices_at = struct.unpack_from("<II", head, INDICES)
    positions_count, positions_at = struct.unpack_from("<II", head, POSITIONS)
    normals_count, normals_at = struct.unpack_from("<II", head, NORMALS)
    radius = struct.unpack_from("<f", head, BOUNDS_RADIUS)[0]
    extent = struct.unpack_from("<6f", head, 0xBC)
    facts = {"triangles": indices_count // 3, "radius": radius, "normals": normals_count, "positions": positions_count}

    if indices_at + indices_count * 2 > size:
        out.append("the collision indices run past the body")
    if positions_at + positions_count * 12 > size:
        out.append("the collision positions run past the body")
    if normals_at + normals_count * 12 > size:
        out.append("the collision normals run past the body")
    if out:
        return out, facts
    if indices_count % 3:
        out.append("the collision indices are not triangles")
    if normals_count and normals_count * 3 > indices_count:
        out.append("more collision normals than triangles: GetCollisionFacets reads past the indices")
    if indices_count:
        table = struct.unpack_from("<%dH" % indices_count, read(indices_at, indices_count * 2))
        if max(table) >= positions_count:
            out.append("a collision index names past the positions")
        if positions_count and (radius == 0.0 or abs(radius) < 0.00000023841858):
            out.append("triangles and no radius: SphereTestModels never asks them")
        elif positions_count:
            floats = struct.unpack_from("<%df" % (positions_count * 3), read(positions_at, positions_count * 12))
            cx, cy, cz = (extent[0] + extent[3]) * 0.5, (extent[1] + extent[4]) * 0.5, (extent[2] + extent[5]) * 0.5
            limit = (radius * 1.01 + 0.01) ** 2
            facts["outside"] = sum(1 for i in range(0, len(floats), 3) if (floats[i] - cx) ** 2 + (floats[i + 1] - cy) ** 2 + (floats[i + 2] - cz) ** 2 > limit)
    return out, facts


def retail_group_faults(data):
    """A group by tokens, as CreateRetailDataPointers. Returns (faults, facts)."""
    if len(data) < 20 + 68 or data[12:16] != b"PGOM":
        return ["no MOGP"], {}
    flags = u32(data, 20 + 8)
    at = 20 + 68
    end = min(len(data), 20 + u32(data, 16))
    parts = {}
    while at + 8 <= end:
        tag = data[at:at + 4]
        length = u32(data, at + 4)
        if at + 8 + length > end:
            return ["%s runs past MOGP" % tag[::-1].decode("latin-1")], {}
        parts.setdefault(tag, (at + 8, length))
        at += 8 + length
    out = []
    facts = {"movx": b"XVOM" in parts, "mpy2": b"2YPM" in parts, "bsp": b"NBOM" in parts}
    if b"XVOM" in parts and b"IVOM" not in parts:
        out.append("MOVX and no MOVI: 32-bit indices, CreateRetailDataPointers takes only MOVI: no triangles for any query")
    indices = parts.get(b"IVOM", (0, 0))[1] // 2
    faces = indices // 3
    vertices = parts.get(b"TVOM", (0, 0))[1] // 12
    polys = parts[b"2YPM"][1] // 4 if b"2YPM" in parts else parts.get(b"YPOM", (0, 0))[1] // 2
    # A LOD group of retail's (MOBS, MOPB, no MOPY, no MOBN) is drawn only: no query walks a tree it hasn't, as retail's (0x10137C2C0 asks the node count). With a tree, its faces would be read off a null table
    facts["drawn only"] = polys == 0 and b"NBOM" not in parts and faces > 0
    if polys != faces and not facts["drawn only"]:
        out.append("a face row for each triangle: MOPY or MPY2 %d, MOVI %d" % (polys, faces))
    if indices and vertices:
        at0 = parts[b"IVOM"][0]
        if max(struct.unpack_from("<%dH" % indices, data, at0)) >= vertices:
            out.append("MOVI names past MOVT")
    if (flags & 1) and b"NBOM" not in parts and faces:
        out.append("the group's flag says it has a BSP and it has none: no collision")
    if b"NBOM" in parts:
        at0, length = parts[b"NBOM"]
        count = length // 16
        leaves = parts.get(b"RBOM", (0, 0))
        total = leaves[1] // 2
        for i in range(count):
            _f, negative, positive, nfaces, first = struct.unpack_from("<HhhHI", data, at0 + i * 16)
            if negative >= count or positive >= count:
                out.append("a BSP node names past MOBN")
                break
            if first + nfaces > total:
                out.append("a BSP node's faces run past MOBR")
                break
        if total and max(struct.unpack_from("<%dH" % total, data, leaves[0])) >= max(faces, 1):
            out.append("MOBR names past the triangles")
    return sorted(set(out)), facts


def md20_of(handle):
    """The MD20 body of a model file: (offset, size) or None. An MD21 file holds it as a chunk (M2Retail::IsRetail, PrepareModel)."""
    head = handle.read(0, 8)
    if head[:4] == b"MD20":
        return 0, handle.size
    at = 0
    while at + 8 <= handle.size:
        tag, length = struct.unpack("<4sI", handle.read(at, 8))
        if tag == b"MD21":
            return at + 8, length
        at += 8 + length
    return None


def self_test(result):
    """The walk must fail on a mutated file: a real shape, then each rule broken."""
    head = bytearray(HEAD)
    body = bytearray(HEAD + 600)
    struct.pack_into("<f", head, BOUNDS_RADIUS, 10.0)
    struct.pack_into("<II", head, INDICES, 6, HEAD)
    struct.pack_into("<II", head, POSITIONS, 4, HEAD + 12)
    struct.pack_into("<II", head, NORMALS, 2, HEAD + 60)
    struct.pack_into("<6H", body, HEAD, 0, 1, 2, 1, 2, 3)

    def read(at, count):
        return bytes(body[at:at + count])

    faults, _ = collision_faults(bytes(head), len(body), read)
    if faults:
        result.fault("the walk's own test: a sound model read as faulty: %s" % faults)
    struct.pack_into("<H", body, HEAD + 10, 4)
    faults, _ = collision_faults(bytes(head), len(body), read)
    if not any("names past the positions" in f for f in faults):
        result.fault("the walk's own test: an index past the positions went unseen")
    struct.pack_into("<H", body, HEAD + 10, 3)
    bad = bytearray(head)
    struct.pack_into("<II", bad, NORMALS, 3, HEAD + 60)
    faults, _ = collision_faults(bytes(bad), len(body), read)
    if not any("more collision normals" in f for f in faults):
        result.fault("the walk's own test: more normals than triangles went unseen")
    bad = bytearray(head)
    struct.pack_into("<f", bad, BOUNDS_RADIUS, 0.0)
    faults, _ = collision_faults(bytes(bad), len(body), read)
    if not any("no radius" in f for f in faults):
        result.fault("the walk's own test: triangles with no radius went unseen")
    # A group: MOVX and no MOVI
    group = bytearray(b"REVM" + struct.pack("<II", 4, 17) + b"PGOM" + struct.pack("<I", 68 + 8 + 12 + 8 + 12))
    group += bytes(68)
    group += b"XVOM" + struct.pack("<I", 12) + struct.pack("<3I", 0, 1, 2)
    group += b"TVOM" + struct.pack("<I", 12) + bytes(12)
    faults, facts = retail_group_faults(bytes(group))
    if not any("MOVX" in f for f in faults) or not facts.get("movx"):
        result.fault("the walk's own test: MOVX with no MOVI went unseen: %s" % faults)
    # A tree and triangles, no face rows: what would read a null table
    tree = bytearray(b"REVM" + struct.pack("<II", 4, 17) + b"PGOM" + struct.pack("<I", 68 + 8 + 6 + 8 + 16 + 8 + 2))
    tree += bytes(68)
    tree += b"IVOM" + struct.pack("<I", 6) + struct.pack("<3H", 0, 0, 0)
    tree += b"NBOM" + struct.pack("<I", 16) + bytes(16)
    tree += b"RBOM" + struct.pack("<I", 2) + bytes(2)
    faults, _ = retail_group_faults(bytes(tree))
    if not any("face row" in f for f in faults):
        result.fault("the walk's own test: a tree with no face rows went unseen: %s" % faults)


def run(result, shared):
    self_test(result)
    chain = shared.chain
    reader = check_textures.Reader(chain)
    where = chain.where()
    walked = collections.Counter()
    faults = collections.defaultdict(list)
    keys = sorted(where)

    def layer(key):
        path = chain.order[where[key]]
        parent = os.path.basename(os.path.dirname(path)).lower()
        if parent == "atherion":
            return "ours"
        return "reforged" if re.match(r"patch-[a-z]\.mpq$", os.path.basename(path), re.I) else "stock"

    for key in keys:
        if not key.endswith(".m2"):
            continue
        handle = reader.open(key)
        if handle is None:
            continue
        try:
            where_body = md20_of(handle)
            if where_body is None:
                walked["models with no MD20 body"] += 1
                continue
            base, size = where_body
            head = handle.read(base, HEAD)
            if len(head) < HEAD or head[:4] != b"MD20":
                walked["models under a header's size"] += 1
                continue
            problems, facts = collision_faults(head, size, lambda at, count: handle.read(base + at, count))
            form = "retail" if base else "3.3.5"
            walked["%s models, %s" % (form, layer(key))] += 1
            if facts.get("triangles"):
                walked["%s models with collision" % form] += 1
                walked["%s collision triangles" % form] += facts["triangles"]
            if facts.get("outside"):
                walked["%s models with a collision vertex outside their sphere" % form] += 1
                faults["note: collision vertices outside the sphere SphereTestModels asks: those triangles are out of a ray's reach, in retail's way too (0x1010BA700)"].append(key)
            for problem in problems:
                faults[layer(key) + " " + form + ": " + problem].append(key)
        finally:
            handle.close()

    for key in keys:
        if not key.endswith(".wmo"):
            continue
        handle = reader.open(key)
        if handle is None:
            continue
        try:
            head = handle.read(0, 16)
            if head[12:16] != b"PGOM":
                continue
            data = handle.read(0, handle.size)
        finally:
            handle.close()
        problems, facts = retail_group_faults(data)
        form = "retail" if facts.get("mpy2") or key.startswith("filedata") else "3.3.5"
        walked["%s groups, %s" % (form, layer(key))] += 1
        if facts.get("movx"):
            walked["%s groups with MOVX" % form] += 1
        if facts.get("mpy2"):
            walked["%s groups with MPY2" % form] += 1
        if facts.get("bsp"):
            walked["%s groups with a BSP" % form] += 1
        if facts.get("drawn only"):
            walked["groups drawn only, no face rows, no BSP: %s" % layer(key)] += 1
        for problem in problems:
            faults[layer(key) + " " + form + " group: " + problem].append(key)

    reader.close()

    for key, value in sorted(walked.items()):
        result.note("%-60s %d" % (key, value))
    path = os.path.join(check_textures.common.PIPELINE, "out", "offline", "collision_found.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for problem, names in sorted(faults.items()):
            f.write("%s\t%d\t%s\n" % (problem, len(names), " ".join(names[:50])))
            if problem.startswith("note:") or problem.startswith("stock"):
                result.note("%s: %d files, such as %s" % (problem, len(names), names[0]))
            else:
                result.fault("%s: %d files, such as %s" % (problem, len(names), names[0]))
    result.cannot("Whether a collision mesh matches what's drawn, or the realm's vmaps: only that the engine's walk stays inside the file. That's the two-files rule's job for a swapped model.")

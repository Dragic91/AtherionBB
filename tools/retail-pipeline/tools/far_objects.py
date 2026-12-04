"""Far objects: every placed doodad and map object of a far land map, drawn past where its own model ends, by one merged draw a tile. Baked from the archives the client reads, nothing of WoW Forever's.

  python -I pipeline/tools/far_objects.py <out.MPQ> [map,map]     Azeroth, Kalimdor, Northrend, retail's far land maps (far_colors.LOD_MAPS)
  python -I pipeline/tools/far_objects.py --check <pack.MPQ>      each of the three maps' file against its ADTs: fails on a map missing, a placement left out for no reason the bake names, a copy outside its model's box, a place not the ADT's, a tile past the file
  python -I pipeline/tools/far_objects.py --mutate <pack.MPQ>     the check on mutated copies of the pack's Azeroth: each must fail
  python -I pipeline/tools/far_objects.py --test                  the math and the format on made-up data, then one line of each mutated: must fail

Retail reaches past its full terrain with placed objects by the same far distance as the low mesh's start (0x1014744b0, +1212, what 0x1012fbb90's doodads and 0x101370ea0's map objects test), with a second list of placements a tile
(_obj1: MLED, MLMD, 0x101333a50) and level of detail art this world does not have. So here, what 3.3.5's files do hold: a clustered copy of each model, its colours from its own textures, placed by the ADT's own lists. Written as
World\\Maps\\<map>\\<map>_farobj.bin, read whole at the map's load (CMapLowDetail::LoadFarObjects), merged one tile at a time as a tile comes into view:

  'AFO1', uint32 prototypes, uint32 vertices of all prototypes, uint32 indices of all prototypes
  4096 uint32 (y * 64 + x): the offset of that tile's instances, 0 for none
  prototypes x (uint32 first vertex, uint32 vertex count, uint32 first index, uint32 triangle count, float size, float 1 for a map object, float 1 + the prototype of its far level of detail or 0 for none, float pad)
  vertices x (3 x float position, 3 x int8 normal, int8 pad, B, G, R, uint8 pad)   20 bytes
  indices x uint16, within the prototype
  a tile: uint32 count, then count x (uint32 prototype, 3 x float place, 9 x float rows of the rotation and scale, float size), largest size first   56 bytes

size is the largest side of the placed box, what CWorldScene::RetailDoodadCulled reads, in yards. numpy only; below normal priority; one model at a time, the whole under 1 GB.
"""
import ctypes
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HEADER = 16 + 4096 * 4
SIZE_FLOOR = 4.0        # a placed object under this many yards is under 3 pixels past the near range at 1440p, left out
WORLD = 17066.666       # CMap::CreateDoodadDef's centre
ADDITIVE = {2, 3, 4, 5, 6, 7}  # M2 blend modes that do not cover what lies behind (alpha, additive, modulate): 1 is alpha key and kept


def triangles_for(size, is_map_object):
    """A prototype's budget by its size: enough for the shape at the distance it takes over from its own model. Map objects are seen close to the far clip and from above: more."""
    if is_map_object:
        return int(np.clip(100 + size * 5.0, 100, 12000))
    return int(np.clip(16 + size * 3.0, 24, 160))


def cluster(positions, indices, colors, weights, budget):
    """Vertex clustering: every vertex to the mean of a grid cell of the box, the grid fine enough for the budget; triangles that keep three cells kept, the largest first up to the budget.
    positions n x 3, indices m x 3, colors n x 3, weights n (a texel's alpha: what shows of it). Returns positions, normals (unit), colors, indices."""
    if not len(indices) or not len(positions):
        return None
    if len(indices) <= budget:      # small enough as it is: its own shape
        used = np.unique(indices)
        remap = np.zeros(len(positions), dtype=np.int64)
        remap[used] = np.arange(len(used))
        faces = np.cross(positions[indices[:, 1]] - positions[indices[:, 0]], positions[indices[:, 2]] - positions[indices[:, 0]])
        normals = np.zeros((len(positions), 3))
        for corner in range(3):
            np.add.at(normals, indices[:, corner], faces)
        length = np.sqrt((normals * normals).sum(1))
        normals = np.where(length[:, None] > 1e-9, normals / np.maximum(length, 1e-9)[:, None], np.array([0.0, 0.0, 1.0]))
        return positions[used], normals[used], colors[used], remap[indices]
    low = positions.min(0)
    span = np.maximum(positions.max(0) - low, 1e-3)
    grid = 2
    best = None
    # a closed shape keeps about 2 g^2 triangles: start from what the budget allows, go down until it fits or the shape falls apart
    for grid in (int(max(2, np.sqrt(budget) * 1.2)), int(max(2, np.sqrt(budget) * 0.9)), int(max(2, np.sqrt(budget) * 0.65)), int(max(2, np.sqrt(budget) * 0.45))):
        cell = np.maximum(span.max() / grid, 1e-3)
        cells = np.floor((positions - low) / cell).astype(np.int64)
        keys = cells[:, 0] * 1048576 + cells[:, 1] * 1024 + cells[:, 2]
        unique, inverse = np.unique(keys, return_inverse=True)
        tris = inverse[indices]
        keep = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
        tris = tris[keep]
        if not len(tris):
            continue
        canonical = np.sort(tris, axis=1)
        _, first = np.unique(canonical, axis=0, return_index=True)
        tris = tris[np.sort(first)]
        best = (unique, inverse, tris)
        if len(tris) <= budget * 1.4:
            break
    if best is None:
        # a thin object, a fence, a pole: its cells by each side's own length, so its shape does not fall to a line
        for grid in (int(max(2, np.sqrt(budget) * 1.2)), int(max(2, np.sqrt(budget)))):
            cell = np.maximum(span / grid, 1e-3)
            cells = np.floor((positions - low) / cell).astype(np.int64)
            keys = cells[:, 0] * 1048576 + cells[:, 1] * 1024 + cells[:, 2]
            unique, inverse = np.unique(keys, return_inverse=True)
            tris = inverse[indices]
            keep = (tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])
            tris = tris[keep]
            if len(tris):
                canonical = np.sort(tris, axis=1)
                _, first = np.unique(canonical, axis=0, return_index=True)
                tris = tris[np.sort(first)]
                best = (unique, inverse, tris)
                break
    if best is None:
        return None
    unique, inverse, tris = best
    count = len(unique)
    sums = np.zeros((count, 3))
    np.add.at(sums, inverse, positions)
    number = np.maximum(np.bincount(inverse, minlength=count), 1)
    out_positions = sums / number[:, None]
    color_sums = np.zeros((count, 3))
    np.add.at(color_sums, inverse, colors * weights[:, None])
    weight_sums = np.maximum(np.bincount(inverse, weights, minlength=count), 1e-6)
    out_colors = color_sums / weight_sums[:, None]
    a = out_positions[tris[:, 1]] - out_positions[tris[:, 0]]
    b = out_positions[tris[:, 2]] - out_positions[tris[:, 0]]
    faces = np.cross(a, b)
    area = np.sqrt((faces * faces).sum(1))
    if len(tris) > budget:
        order = np.argsort(-area)[:budget]
        tris = tris[np.sort(order)]
        faces = faces[np.sort(order)]
    normals = np.zeros((count, 3))
    for corner in range(3):
        np.add.at(normals, tris[:, corner], faces)
    length = np.sqrt((normals * normals).sum(1))
    normals = np.where(length[:, None] > 1e-9, normals / np.maximum(length, 1e-9)[:, None], np.array([0.0, 0.0, 1.0]))
    used = np.unique(tris)
    remap = np.zeros(count, dtype=np.int64)
    remap[used] = np.arange(len(used))
    return out_positions[used], normals[used], out_colors[used], remap[tris]


def rotation(rot_x, rot_y, rot_z, scale):
    """CMap::CreateDoodadDef's matrix with no place: RotateAroundZ(z + pi), RotateAroundY(y), RotateAroundX(x), Scale. Rows as C44Matrix holds them: a world point = x * row 0 + y * row 1 + z * row 2 + place."""
    def about_x(a):
        c, s = np.cos(a), np.sin(a)
        return np.array([[1, 0, 0], [0, c, s], [0, -s, c]])

    def about_y(a):
        c, s = np.cos(a), np.sin(a)
        return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]])

    def about_z(a):
        c, s = np.cos(a), np.sin(a)
        return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])

    # C44Matrix::RotateAround*: this = rotation * this, so the last asked is applied to a point first
    return scale * (about_x(rot_x) @ about_y(rot_y) @ about_z(rot_z + np.pi))


def placed(row_rotation, row_position, scale):
    """The file's rotation (degrees, as stored: x, y, z) and position to the client's rows and place, by CMap::CreateDoodadDef."""
    rows = rotation(row_rotation[2] * 0.017453292, row_rotation[0] * 0.017453292, row_rotation[1] * 0.017453292, scale)
    place = np.array([WORLD - row_position[2], WORLD - row_position[0], row_position[1]])
    return rows, place


def tile_of(place):
    """The tile whose ground holds a place: an ADT can list what stands past its edge, and a tile's box is read from its own instances."""
    return (int(np.clip((WORLD - place[1]) / 533.33333, 0, 63)), int(np.clip((WORLD - place[0]) / 533.33333, 0, 63)))


def box_after(low, high, rows, place):
    corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1]) for z in (low[2], high[2])])
    world_points = corners @ rows + place
    return world_points.min(0), world_points.max(0)


class Textures:
    """The mean colour of a texture by a small mip, and a small picture to sample, alpha weighted, once each."""

    def __init__(self, chain, world):
        self.chain = chain
        self.world = world
        self.cache = {}

    def get(self, name):
        key = name.lower().replace("/", "\\")
        if key in self.cache:
            return self.cache[key]
        out = None
        at = key.rfind(".")
        path = (key[:at] if at >= 0 else key) + ".blp"
        data = self.chain.read(path)
        if data:
            try:
                info = self.world.blp_info(data)
                count = info["mips"]
                level = 0
                width = info["w"]
                while width > 32 and level + 1 < count:
                    width //= 2
                    level += 1
                rgba = self.world.blp_decode(data, info, level)
                out = None if rgba is None else rgba.astype(np.float32)
            except Exception:
                out = None
        self.cache[key] = out
        return out

    def sample(self, name, uv):
        """rgb n x 3 (0 to 255), alpha n (0 to 1) of a texture at n coordinates, wrapping. No texture: mid grey, seen."""
        picture = self.get(name) if name else None
        if picture is None:
            return np.full((len(uv), 3), 128.0), np.ones(len(uv))
        height, width = picture.shape[:2]
        xs = np.floor(uv[:, 0] * width).astype(np.int64) % width
        ys = np.floor(uv[:, 1] * height).astype(np.int64) % height
        texel = picture[ys, xs]
        return texel[:, :3], texel[:, 3] / 255.0


def model_mesh(chain, world, textures, name):
    """Positions, triangles, colours, weights of an M2 as drawn: its first skin, its opaque and alpha keyed batches, each vertex coloured by its batch's texture at its own coordinate. None if it holds nothing that covers."""
    data = chain.read(name)
    if not data:
        return None, "no file"
    try:
        model = world.Model(data)
    except ValueError as e:
        return None, "not a model"
    d = model.d
    n_vertices, o_vertices = model.arr(60)
    if not n_vertices:
        return None, "no vertices"
    vertices = np.frombuffer(d, dtype=[("p", "<3f4"), ("w", "<4u1"), ("b", "<4u1"), ("n", "<3f4"), ("uv", "<2f4"), ("uv2", "<2f4")], count=n_vertices, offset=o_vertices)
    # a retail model names its skins and textures by number (CM2Shared::LoadSkinProfile, M2Retail::MakeFileName); "FileData\%u.%s" in the archives
    skin = chain.read("filedata\\%u.skin" % model.sfid[0]) if model.retail and model.sfid else chain.read(name[:-3] + "00.skin")
    if not skin or skin[:4] != b"SKIN":
        return None, "no skin"
    n_look, o_look = struct.unpack_from("<II", skin, 4)
    n_tris, o_tris = struct.unpack_from("<II", skin, 12)
    n_sections, o_sections = struct.unpack_from("<II", skin, 28)
    n_batches, o_batches = struct.unpack_from("<II", skin, 36)
    look = np.frombuffer(skin, dtype="<u2", count=n_look, offset=o_look)
    tris = np.frombuffer(skin, dtype="<u2", count=n_tris, offset=o_tris)
    names = [(kind, flags, texture or ("filedata\\%u.blp" % model.txid[i] if i < len(model.txid) and model.txid[i] else "")) for i, (kind, flags, texture) in enumerate(model.textures())]
    n_flags, o_flags = model.arr(112)
    n_combo, o_combo = model.arr(128)
    combos = struct.unpack_from("<%dH" % n_combo, d, o_combo) if n_combo else ()
    # the header of 3.3.5's M2: materials at 112 (flags, blend mode), the texture lookup at 128
    positions, triangle_rows, colors, weights = [], [], [], []
    base = 0
    seen_sections = set()
    for b in range(n_batches):
        flags, priority, shader, section, geoset, color, material, layer, texture_count, combo = struct.unpack_from("<BBHHHHHHHH", skin, o_batches + b * 24)
        if section in seen_sections or section >= n_sections or layer != 0 and section in seen_sections:
            continue
        blend = struct.unpack_from("<HH", d, o_flags + material * 4)[1] if material < n_flags else 0
        if blend in ADDITIVE:
            continue
        seen_sections.add(section)
        # M2SkinSection: id, level, vertex start, vertex count, index start, index count ...; 3.3.5's is 48 bytes
        _, level, v_start, v_count, i_start, i_count = struct.unpack_from("<HHHHHH", skin, o_sections + section * 48)
        i_start += level << 16
        if not v_count or not i_count:
            continue
        section_look = look[v_start:v_start + v_count]
        section_vertices = vertices[section_look]
        kind, _, texture = names[combos[combo]] if combo < len(combos) and combos[combo] < len(names) else (1, 0, "")
        rgb, alpha = textures.sample(texture if kind == 0 else "", section_vertices["uv"])
        positions.append(section_vertices["p"].astype(np.float64))
        colors.append(rgb)
        weights.append(alpha + 0.02)
        triangle_rows.append(tris[i_start:i_start + i_count].astype(np.int64).reshape(-1, 3) - v_start + base)
        base += v_count
    if not positions:
        return None, "nothing covers"
    bounds = model.bounds()[0]
    return (np.concatenate(positions), np.concatenate(triangle_rows), np.concatenate(colors), np.concatenate(weights), np.array(bounds[:3]), np.array(bounds[3:])), None


def wmo_mesh(chain, world, textures, name):
    """Positions, triangles, colours, weights of a map object's outer groups, in its own space: what is seen from outside. Each triangle by its own material."""
    data = chain.read(name)
    if not data:
        return None, "no file"
    root = world.wmo_root(data)
    by_number = root["retail"] and not root["motx"]     # a retail root names its groups by GFID and its textures by number in the material
    positions, triangle_rows, colors, weights = [], [], [], []
    base = 0
    stem = name[:-4]
    for index, (flags, _) in enumerate(root["mogi"]):
        # 0x8 outer, 0x40 outer lit (Stormwind's streets, drawn from outside through CullThroughPortal); 0x80 unreachable: its show is its own, as RenderHorizon's list
        if not flags & 0x48:
            continue
        if by_number and index >= len(root["gfid"]):
            continue
        group_data = chain.read("filedata\\%u.wmo" % root["gfid"][index]) if by_number else chain.read("%s_%03d.wmo" % (stem, index))
        if not group_data:
            continue
        group = world.wmo_group(group_data)
        if "movi" not in group or "movt" not in group or "mopy" not in group:
            continue
        points = np.frombuffer(group["movt"], dtype="<f4").reshape(-1, 3).astype(np.float64)
        indices = np.frombuffer(group["movi"], dtype="<u2").astype(np.int64).reshape(-1, 3)
        mopy = np.frombuffer(group["mopy"], dtype="<u1").reshape(-1, 2)
        count = min(len(indices), len(mopy))
        indices, mopy = indices[:count], mopy[:count]
        keep = mopy[:, 1] != 0xFF
        indices, materials = indices[keep], mopy[keep, 1]
        if not len(indices):
            continue
        uv = np.frombuffer(group["motv"], dtype="<f4").reshape(-1, 2) if "motv" in group else np.zeros((len(points), 2))
        color = np.full((len(points), 3), 128.0)
        weight = np.full(len(points), 0.02)
        for material in np.unique(materials):
            if material >= len(root["momt"]):
                continue
            m = root["momt"][material]
            used = np.unique(indices[materials == material])
            texture = ("filedata\\%u.blp" % m[3] if m[3] else "") if by_number else root["motx"].get(m[3], "")
            # a material's blend mode at word 2: 0 opaque, 1 alpha key, more do not cover
            if m[2] > 1:
                continue
            rgb, alpha = textures.sample(texture, uv[used])
            color[used] = rgb
            weight[used] = alpha + 0.02
        covering = np.array([m < len(root["momt"]) and root["momt"][m][2] <= 1 for m in materials])
        positions.append(points)
        triangle_rows.append(indices[covering] + base)
        colors.append(color)
        weights.append(weight)
        base += len(points)
    if not positions:
        return None, "no outer group"
    points = np.concatenate(positions)
    return (points, np.concatenate(triangle_rows), np.concatenate(colors), np.concatenate(weights), points.min(0), points.max(0)), None


class Prototypes:
    def __init__(self):
        self.rows = []
        self.vertices = []
        self.indices = []
        self.vertex_count = 0
        self.index_count = 0

    def add(self, mesh, size, is_map_object):
        positions, normals, colors, indices = mesh
        vertices = np.zeros(len(positions), dtype=[("p", "<3f4"), ("n", "<3i1"), ("pad", "<i1"), ("c", "<3u1"), ("pad2", "<u1")])
        vertices["p"] = positions
        vertices["n"] = np.clip(np.rint(normals * 127.0), -127, 127)
        vertices["c"] = np.clip(np.rint(colors[:, ::-1]), 0, 255)   # B, G, R
        flat = indices.astype("<u2").ravel()
        self.rows.append([self.vertex_count, len(positions), self.index_count, len(indices), float(size), 1.0 if is_map_object else 0.0, 0.0])
        self.vertices.append(vertices.tobytes())
        self.indices.append(flat.tobytes())
        self.vertex_count += len(positions)
        self.index_count += len(flat)
        return len(self.rows) - 1


def write_file(prototypes, tiles):
    """The format above. tiles: {(x, y): [(prototype, place, rows, size)]}"""
    body = bytearray()
    table = bytearray()
    for first_vertex, vertex_count, first_index, triangles, size, mark, far_level in prototypes.rows:
        table += struct.pack("<4If3f", first_vertex, vertex_count, first_index, triangles, size, mark, far_level, 0.0)
    verts = b"".join(prototypes.vertices)
    idx = b"".join(prototypes.indices)
    if len(idx) % 4:
        idx += b"\0\0"
    start = HEADER + len(table) + len(verts) + len(idx)
    offsets = [0] * 4096
    for (x, y), instances in sorted(tiles.items()):
        if not instances:
            continue
        offsets[y * 64 + x] = start + len(body)
        instances = sorted(instances, key=lambda row: -row[3])
        body += struct.pack("<I", len(instances))
        for prototype, place, rows, size in instances:
            body += struct.pack("<I3f9ff", prototype, place[0], place[1], place[2], *rows.ravel().tolist(), size)
    head = b"AFO1" + struct.pack("<3I", len(prototypes.rows), prototypes.vertex_count, prototypes.index_count) + struct.pack("<4096I", *offsets)
    return head + bytes(table) + verts + idx + bytes(body)


def read_file(data):
    """The format back. Raises on anything that does not hold."""
    if data[:4] != b"AFO1":
        raise ValueError("not AFO1")
    proto_count, vertex_count, index_count = struct.unpack_from("<3I", data, 4)
    offsets = struct.unpack_from("<4096I", data, 16)
    table_at = HEADER
    verts_at = table_at + proto_count * 32
    idx_at = verts_at + vertex_count * 20
    protos = []
    for i in range(proto_count):
        protos.append(struct.unpack_from("<4If", data, table_at + i * 32))
    end = idx_at + index_count * 2 + (index_count * 2 % 4)
    tiles = {}
    for i, offset in enumerate(offsets):
        if not offset:
            continue
        if offset < end or offset + 4 > len(data):
            raise ValueError("tile %d lies at %d, the tables end at %d, the file at %d" % (i, offset, end, len(data)))
        count = struct.unpack_from("<I", data, offset)[0]
        if offset + 4 + count * 56 > len(data):
            raise ValueError("tile %d runs past the file" % i)
        tiles[(i % 64, i // 64)] = (offset + 4, count)
    return {"protos": protos, "verts_at": verts_at, "idx_at": idx_at, "tiles": tiles, "vertex_count": vertex_count, "index_count": index_count}


def instances_of(data, at, count):
    return np.frombuffer(data, dtype=[("proto", "<u4"), ("place", "<3f4"), ("rows", "<9f4"), ("size", "<f4")], count=count, offset=at)


def check_map(data, mddf, modf):
    """The file against its placements: each one kept or left out for a reason the bake names, each proxy within its object's box by more than a yard's slack is a fault. Returns (kept, faults)."""
    book = read_file(data)
    faults = []
    kept = 0
    vertices = np.frombuffer(data, dtype=[("p", "<3f4"), ("n", "<3i1"), ("pad", "<i1"), ("c", "<3u1"), ("pad2", "<u1")], count=book["vertex_count"], offset=book["verts_at"])
    indices = np.frombuffer(data, dtype="<u2", count=book["index_count"], offset=book["idx_at"])
    for row, proto in enumerate(book["protos"]):
        first_vertex, vertex_count, first_index, triangles, size = proto
        far_level = struct.unpack_from("<f", data, HEADER + row * 32 + 24)[0]
        if far_level < 0 or far_level > len(book["protos"]):
            faults.append("prototype %d: a far level past the table" % row)
        elif far_level and book["protos"][int(far_level) - 1][3] > triangles:
            faults.append("prototype %d: its far level has more triangles than it" % row)
        chunk = indices[first_index:first_index + triangles * 3]
        if len(chunk) and chunk.max() >= vertex_count:
            faults.append("prototype %d: an index past its %d vertices" % (row, vertex_count))
        if first_vertex + vertex_count > book["vertex_count"]:
            faults.append("prototype %d runs past the vertices" % row)
    for key, (at, count) in book["tiles"].items():
        rows = instances_of(data, at, count)
        kept += count
        if count > 1 and np.any(rows["size"][1:] > rows["size"][:-1]):
            faults.append("tile %s: instances are not largest first" % (key,))
        if count and rows["proto"].max() >= len(book["protos"]):
            faults.append("tile %s: a prototype past the table" % (key,))
        # the tile's own ground: a place elsewhere is a transform gone wrong
        left = WORLD - (key[1] + 1) * 533.33333 - 0.5
        right = WORLD - key[1] * 533.33333 + 0.5
        low_y = WORLD - (key[0] + 1) * 533.33333 - 0.5
        high_y = WORLD - key[0] * 533.33333 + 0.5
        out = rows[(rows["place"][:, 0] < left) | (rows["place"][:, 0] > right) | (rows["place"][:, 1] < low_y) | (rows["place"][:, 1] > high_y)]
        if len(out):
            faults.append("tile %s: %d instances not on its ground" % (key, len(out)))
    return kept, faults


def self_test():
    # a cube cut down stays within its box, and its faces point out
    grid = np.linspace(0.0, 2.0, 11)
    points = []
    tris = []
    for axis in range(3):
        for side in (0.0, 2.0):
            start = len(points)
            for a in grid:
                for b in grid:
                    p = [a, b]
                    p.insert(axis, side)
                    points.append(p)
            for i in range(10):
                for j in range(10):
                    q = start + i * 11 + j
                    flip = (axis == 1) == (side == 2.0)
                    pair = ((q, q + 11, q + 1), (q + 1, q + 11, q + 12))
                    tris.extend((c, b, a) if flip else (a, b, c) for a, b, c in pair)
    points = np.array(points, dtype=np.float64)
    tris = np.array(tris, dtype=np.int64)
    colors = np.tile(np.array([10.0, 20.0, 30.0]), (len(points), 1))
    out = cluster(points, tris, colors, np.ones(len(points)), 64)
    assert out is not None
    positions, normals, shades, indices = out
    assert len(indices) <= 64, len(indices)
    assert len(indices) >= 12, len(indices)
    assert positions.min() >= -1e-6 and positions.max() <= 2.0 + 1e-6
    assert abs(shades - np.array([10.0, 20.0, 30.0])).max() < 1e-6
    # a placement: unrotated, the model's x is the client's -x (rotZ + pi), place by the centre
    rows, place = placed((0.0, 0.0, 0.0), (100.0, 5.0, 200.0), 1.0)
    assert abs(place[0] - (WORLD - 200.0)) < 1e-4 and abs(place[1] - (WORLD - 100.0)) < 1e-4 and abs(place[2] - 5.0) < 1e-6
    assert abs((np.array([1.0, 0.0, 0.0]) @ rows)[0] + 1.0) < 1e-6
    # the format there and back; each mutation of it fails
    protos = Prototypes()
    protos.add(out, 2.0, False)
    tile = {(3, 4): [(0, np.array([WORLD - 4 * 533.33 - 10.0, WORLD - 3 * 533.33 - 10.0, 0.0]), rows, 2.0), (0, np.array([WORLD - 4 * 533.33 - 20.0, WORLD - 3 * 533.33 - 20.0, 0.0]), rows, 9.0)]}
    data = write_file(protos, tile)
    kept, faults = check_map(data, None, None)
    assert kept == 2 and not faults, faults
    book = read_file(data)
    at, count = book["tiles"][(3, 4)]
    sizes = instances_of(data, at, count)["size"]
    assert sizes[0] == 9.0 and sizes[1] == 2.0
    caught = 0
    mutations = []
    bad = bytearray(data); bad[0] = 0x58; mutations.append(bad)                                                            # the magic
    bad = bytearray(data); struct.pack_into("<I", bad, HEADER + 0, 1 << 30); mutations.append(bad)                           # a prototype's first vertex past the file
    bad = bytearray(data); struct.pack_into("<I", bad, 16 + (4 * 64 + 3) * 4, len(data) + 16); mutations.append(bad)         # a tile past the file
    bad = bytearray(data); struct.pack_into("<f", bad, at + 52, 0.5); struct.pack_into("<f", bad, at + 56 + 52, 90.0); mutations.append(bad)     # not largest first
    bad = bytearray(data); struct.pack_into("<I", bad, at, 7); mutations.append(bad)                                         # an instance of no prototype
    bad = bytearray(data); struct.pack_into("<f", bad, at + 4, WORLD - 4 * 533.33 + 3000.0); mutations.append(bad)           # a place off its tile
    bad = bytearray(data); struct.pack_into("<H", bad, book["idx_at"], 60000); mutations.append(bad)                         # an index past its prototype
    bad = bytearray(data); struct.pack_into("<f", bad, HEADER + 24, 9.0); mutations.append(bad)                              # a far level past the table
    for mutated in mutations:
        try:
            _, found = check_map(bytes(mutated), None, None)
            caught += 1 if found else 0
        except ValueError:
            caught += 1
    assert caught == len(mutations), "%d of %d mutations caught" % (caught, len(mutations))
    print("self test: ok, %d of %d mutations caught" % (caught, len(mutations)))


def check_source(cpp, world_cpp):
    """The client's reader against this file: the same three strides, the same three maps, a tile's size rows largest first, and the hand-off the very rule the doodad's own model goes by. Returns faults."""
    import re
    faults = []
    sizes = re.search(r"sizeof\(FileProto\) == (\d+) && sizeof\(FileVertex\) == (\d+) && sizeof\(FileInstance\) == (\d+)", cpp)
    if not sizes or tuple(int(v) for v in sizes.groups()) != (32, 20, 56):
        faults.append("the reader's strides are not 32, 20, 56")
    if 'memcmp(data, "AFO1", 4)' not in cpp:
        faults.append("the reader's magic is not AFO1")
    if not all('SStrCmpI(mapName, "%s", 256)' % m in cpp for m in ("Azeroth", "Kalimdor", "Northrend")):
        faults.append("the reader's maps are not retail's three")
    rows = re.search(r"kLevelSize\[kLevels\] = \{ ([^}]*) \}", cpp)
    values = [float(v.replace("f", "")) for v in rows.group(1).split(",")] if rows else []
    if len(values) != 8 or values != sorted(values, reverse=True) or values[-1] != SIZE_FLOOR:
        faults.append("the reader's size rows do not run down to the bake's floor: %s" % values)
    # the doodad's own model goes at 3 size < cull size * 0.01 * (d - cull dist); its copy comes at size * x + y, x = 3 / (cull size * 0.01), y = cull dist
    if "3.0f * size < s_lodObjectCullSize->m_floatValue * 0.0099999998f * (past > 0.0f ? past : 0.0f)" not in world_cpp or "const float past = d - s_lodObjectCullDist->m_floatValue;" not in world_cpp:
        faults.append("RetailDoodadCulled is not the rule the hand-off is written against")
    if "3.0f / (cullSize * 0.01f)" not in cpp or "CWorldScene::LodObjectCullDist()" not in cpp or "const float start = size * cRule.x + cRule.y;" not in cpp:
        faults.append("the hand-off is not that rule")
    # the size byte and its reader: 4 * 500 ^ a
    if "4.0 * pow(500.0, v.col.a)" not in cpp or "6.2146080984f" not in cpp:
        faults.append("the size's byte and the vertex program do not agree")
    return faults


def check_ring(chunk_cpp, low_cpp):
    """Retail's ring as the source holds it (terrain.bls, 0x1013ff130): the low mesh's fan by the program's own four lines, evaluated: it must take each corner and the centre to their heights, agree along the diagonals and edges, and the constants start 83.33 under the far clip at 0.06. Returns faults."""
    import re
    from fog_curve import parse
    faults = []
    lines = re.findall(r"low = (h\.[^;]*);", chunk_cpp)
    if len(lines) != 4:
        return ["the fan's four lines are not there: %d" % len(lines)]
    fan = [parse(line) for line in lines]
    heights = {"h.x": 10.0, "h.y": 37.0, "h.z": -5.0, "h.w": 71.0, "centre": 123.0}
    area = lambda i, x, y: float(fan[i](dict(heights, **{"f.x": x, "f.y": y})))
    # which triangle holds a point, as the program's own tests
    def low(x, y):
        if y <= x and y <= 1.0 - x:
            return area(0, x, y)
        if y >= x and y >= 1.0 - x:
            return area(1, x, y)
        if x <= y:
            return area(2, x, y)
        return area(3, x, y)
    want = {(0.0, 0.0): 10.0, (1.0, 0.0): 37.0, (0.0, 1.0): -5.0, (1.0, 1.0): 71.0, (0.5, 0.5): 123.0}
    for (x, y), value in want.items():
        if abs(low(x, y) - value) > 1e-3:
            faults.append("the fan at %s reads %.2f, not %.2f" % ((x, y), low(x, y), value))
    # linear along each edge of the chunk, and each triangle's value on a shared diagonal the same from both sides
    for t in np.linspace(0.0, 1.0, 9):
        if abs(area(0, t, 0.0) - (10.0 + 27.0 * t)) > 1e-3 or abs(area(1, t, 1.0) - (-5.0 + 76.0 * t)) > 1e-3 or abs(area(2, 0.0, t) - (10.0 - 15.0 * t)) > 1e-3 or abs(area(3, 1.0, t) - (37.0 + 34.0 * t)) > 1e-3:
            faults.append("the fan's edge at %.2f is not the WDL's" % t)
        d = t * 0.5
        if abs(area(0, d, d) - area(2, d, d)) > 1e-3 or abs(area(0, 1.0 - d, d) - area(3, 1.0 - d, d)) > 1e-3 or abs(area(1, d, 1.0 - d) - area(2, d, 1.0 - d)) > 1e-3 or abs(area(1, 1.0 - d, 1.0 - d) - area(3, 1.0 - d, 1.0 - d)) > 1e-3:
            faults.append("the fan's triangles part along a diagonal at %.2f" % t)
    if "const float start = World::s_farClip - 83.333328f;" not in low_cpp or "constants[2][3] = 0.06f;" not in low_cpp:
        faults.append("the ring's start or rate is not retail's")
    for line in ("row[0] = float(area->m_heights[r * 17 + c]) - origin.z;", "row[1] = float(area->m_heights[r * 17 + c + 1]) - origin.z;", "row[2] = float(area->m_heights[(r + 1) * 17 + c]) - origin.z;", "row[3] = float(area->m_heights[(r + 1) * 17 + c + 1]) - origin.z;", "centre = float(area->m_heights[289 + r * 16 + c]) - origin.z;"):
        if line not in low_cpp:
            faults.append("the ring's heights are not the WDL's by row and column: " + line)
    return faults


def source_test():
    here = os.path.dirname(os.path.abspath(__file__))
    root = os.path.join(here, "..", "..", "client", "WoW", "Source", "WorldClient")
    with open(os.path.join(root, "MapFarObjects.cpp"), encoding="utf-8", errors="replace", newline="") as f:
        cpp = f.read()
    with open(os.path.join(root, "World.cpp"), encoding="utf-8", errors="replace", newline="") as f:
        world_cpp = f.read()
    faults = check_source(cpp, world_cpp)
    assert not faults, faults
    mutations = [
        (cpp.replace("sizeof(FileInstance) == 56", "sizeof(FileInstance) == 60"), world_cpp),
        (cpp.replace('"AFO1"', '"AFO2"'), world_cpp),
        (cpp.replace('SStrCmpI(mapName, "Northrend", 256)', 'SStrCmpI(mapName, "Outland", 256)'), world_cpp),
        (cpp.replace("100.0f, 50.0f", "50.0f, 100.0f"), world_cpp),
        (cpp, world_cpp.replace("3.0f * size < s_lodObjectCullSize", "2.0f * size < s_lodObjectCullSize")),
        (cpp, world_cpp.replace("const float past = d - s_lodObjectCullDist->m_floatValue;", "const float past = d;")),
        (cpp.replace("3.0f / (cullSize * 0.01f)", "2.0f / (cullSize * 0.01f)"), world_cpp),
        (cpp.replace("4.0 * pow(500.0, v.col.a)", "4.0 * pow(400.0, v.col.a)"), world_cpp),
    ]
    caught = sum(1 for a, b in mutations if a != cpp or b != world_cpp if check_source(a, b))
    assert caught == len(mutations), "%d of %d of the source's mutations caught" % (caught, len(mutations))
    print("the client's reader: holds, %d of %d of its mutations caught" % (caught, len(mutations)))
    with open(os.path.join(root, "Retail", "MapRenderChunkRetail.cpp"), encoding="utf-8", errors="replace", newline="") as f:
        chunk_cpp = f.read()
    with open(os.path.join(root, "MapLowDetail.cpp"), encoding="utf-8", errors="replace", newline="") as f:
        low_cpp = f.read()
    faults = check_ring(chunk_cpp, low_cpp)
    assert not faults, faults
    ring = [
        (chunk_cpp.replace("h.y * (f.x - f.y) + h.w * (f.x + f.y - 1.0)", "h.y * (f.x - f.y) + h.w * (f.x + f.y)"), low_cpp),
        (chunk_cpp.replace("h.x * (1.0 - f.x - f.y) + h.y * (f.x - f.y) + centre * 2.0 * f.y", "h.x * (1.0 - f.x - f.y) + h.y * (f.x - f.y) + centre * f.y"), low_cpp),
        (chunk_cpp.replace("h.z * (f.y - f.x)", "h.w * (f.y - f.x)"), low_cpp),
        (chunk_cpp, low_cpp.replace("World::s_farClip - 83.333328f", "World::s_farClip - 50.0f")),
        (chunk_cpp, low_cpp.replace("constants[2][3] = 0.06f;", "constants[2][3] = 0.6f;")),
        (chunk_cpp, low_cpp.replace("(r + 1) * 17 + c + 1", "(r + 1) * 17 + c")),
        (chunk_cpp, low_cpp.replace("289 + r * 16 + c", "289 + c * 16 + r")),
    ]
    caught = sum(1 for a, b in ring if (a != chunk_cpp or b != low_cpp) and check_ring(a, b))
    assert caught == len(ring), "%d of %d of the ring's mutations caught" % (caught, len(ring))
    print("retail's ring: holds, %d of %d of its mutations caught" % (caught, len(ring)))


def wdl_object_ids(world, wdl_data):
    for tag, at, size in world.map_chunks(wdl_data):
        if tag == "MODF":
            return {struct.unpack_from("<I", wdl_data, at + i * 64 + 4)[0] for i in range(size // 64)}
    return set()


class AdtCheck:
    """A map's file against the ADTs themselves. Each model's mesh read once, across the mutations too."""

    def __init__(self, chain, world):
        self.chain = chain
        self.world = world
        self.textures = Textures(chain, world)
        self.meshes = {}
        self.tiles = {}

    def mesh(self, file_name, is_map_object, art=None):
        key = (file_name, art["key"]) if art else file_name
        if key not in self.meshes:
            found, reason = (wmo_mesh if is_map_object else model_mesh)(self.chain, self.world, self.textures, root_of(art["drawn"]).lower() if art else file_name)
            self.textures.cache.clear()
            if found and art:
                found = art_crowned(self.chain, self.world, self.textures, found, art)
            self.meshes[key] = (found[4], found[5], found[0].min(0), found[0].max(0)) if found else None
        return self.meshes[key]

    def placements(self, name):
        if name not in self.tiles:
            from far_colors import wdl_tiles
            wdl_data = self.chain.read("World\\Maps\\%s\\%s.wdl" % (name, name))
            seen_doodads, seen_objects = set(), set(wdl_object_ids(self.world, wdl_data))
            rows = []
            for (x, y) in sorted(wdl_tiles(wdl_data)):
                data = self.chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
                if data is None:
                    continue
                tile = self.world.adt_read(data)
                for nid, uid, pos, rot, scale, flags in tile["mddf"]:
                    if uid not in seen_doodads and nid < len(tile["model_names"]):
                        seen_doodads.add(uid)
                        rows.append((self.world.model_name(tile["model_names"][nid]), False, pos, rot, scale / 1024.0))
                for nid, uid, pos, rot, ext, flags, dset, nset, scale in tile["modf"]:
                    if uid not in seen_objects and nid < len(tile["wmo_names"]):
                        seen_objects.add(uid)
                        rows.append((self.world.norm(tile["wmo_names"][nid]), True, pos, rot, 1.0))
            self.tiles[name] = rows
        return self.tiles[name]

    def check(self, name, data):
        """Faults: a placement that should be there and is not, an instance no ADT placed, a copy outside the box of what it copies."""
        faults = check_map(data, None, None)[1]
        book = read_file(data)
        vertices = np.frombuffer(data, dtype=[("p", "<3f4"), ("n", "<3i1"), ("pad", "<i1"), ("c", "<3u1"), ("pad2", "<u1")], count=book["vertex_count"], offset=book["verts_at"])
        held = {}
        for key, (at, count) in book["tiles"].items():
            for row in instances_of(data, at, count):
                held.setdefault(tuple(np.round(row["place"].astype(np.float64), 2)), []).append(row)
        missing = unknown = outside = small = no_model = 0
        boxes = {}
        used = 0
        for file_name, is_map_object, pos, rot, scale in self.placements(name):
            orient, place = placed(rot, pos, scale)
            mesh = self.mesh(file_name, is_map_object, None if is_map_object else art_row(file_name, name, pos))
            key = tuple(np.round(place.astype(np.float32).astype(np.float64), 2))
            rows = held.get(key)
            if mesh is None:
                no_model += 1
                continue
            low, high = box_after(mesh[0], mesh[1], orient, place)
            size = float((high - low).max())
            if not rows:
                if size >= SIZE_FLOOR or is_map_object:
                    missing += 1
                else:
                    small += 1
                continue
            # Placements can share a spot: this one's is the row nearest its size. Under the floor, with others at its spot: it is not among them
            best = min(range(len(rows)), key=lambda i: abs(float(rows[i]["size"]) - size))
            if size < SIZE_FLOOR and not is_map_object:
                small += 1
                continue
            row = rows.pop(best)
            if not rows:
                del held[key]
            used += 1
            if abs(float(row["size"]) - size) > max(0.01 * size, 0.05):
                outside += 1
                continue
            proto = book["protos"][int(row["proto"])]
            points = vertices["p"][proto[0]:proto[0] + proto[1]].astype(np.float64)
            # the copy within its model's own points' box, a yard's slack; the rows as the placement's
            box_low, box_high = mesh[2], mesh[3]
            slack = max(1.0, 0.02 * float((box_high - box_low).max()))
            if len(points) and ((points.min(0) < box_low - slack).any() or (points.max(0) > box_high + slack).any()):
                outside += 1
        for rows in held.values():
            unknown += len(rows)
        if missing:
            faults.append("%d placements of the ADTs are not in the file, with a model and over the floor" % missing)
        if unknown:
            faults.append("%d instances of the file are no ADT's placement" % unknown)
        if outside:
            faults.append("%d copies lie outside their model's box, or their size is not the placement's" % outside)
        print("  %-10s placements %d, held %d, under the floor %d, no covering model %d" % (name, len(self.placements(name)), used, small, no_model), flush=True)
        return faults


def mutation_test(pack_path, chain, world, storm):
    """The check on the real pack's Azeroth, mutated: each must fail. And a pack short of a map."""
    with storm.Archive(pack_path) as pack:
        names = {n.split(chr(92))[2]: n for n in pack.names() if n.lower().endswith(("_farobj.bin", "_farobj_art.bin"))}
        data = pack.read(names["Azeroth"])
    checker = AdtCheck(chain, world)
    faults = checker.check("Azeroth", data)
    assert not faults, faults
    book = read_file(data)
    biggest = max(book["tiles"].items(), key=lambda kv: kv[1][1])
    (x, y), (at, count) = biggest
    table = HEADER
    mutations = []
    bad = bytearray(data); struct.pack_into("<I", bad, 16 + (y * 64 + x) * 4, 0); mutations.append(("a whole tile's instances taken away", bad))
    bad = bytearray(data); struct.pack_into("<I", bad, at - 4, count - 1); mutations.append(("the last, smallest instance of a tile taken away", bad))
    bad = bytearray(data); struct.pack_into("<f", bad, at + 4, struct.unpack_from("<f", data, at + 4)[0] + 0.3); mutations.append(("an instance moved 0.3 yards along x, on its tile", bad))
    bad = bytearray(data); struct.pack_into("<f", bad, at + 52, struct.unpack_from("<f", data, at + 52)[0] * 1.2); struct.pack_into("<f", bad, at + 56 + 52, 0.0); mutations.append(("an instance's size 20% off", bad))
    proto = struct.unpack_from("<I", data, at)[0]
    first = struct.unpack_from("<I", data, table + proto * 32)[0]
    bad = bytearray(data); at_vertex = book["verts_at"] + first * 20; struct.pack_into("<f", bad, at_vertex, struct.unpack_from("<f", data, at_vertex)[0] + 5000.0); mutations.append(("a copy's vertex out of its model's box", bad))
    caught = 0
    for label, mutated in mutations:
        found = checker.check("Azeroth", bytes(mutated))
        print("  caught" if found else "  NOT CAUGHT", label, found[:1], flush=True)
        caught += 1 if found else 0
    short = check_pack_names({"Azeroth", "Kalimdor"})
    print("  caught" if short else "  NOT CAUGHT", "a pack with no Northrend", short, flush=True)
    empty = check_pack_names(set())
    print("  caught" if empty else "  NOT CAUGHT", "a pack with no file at all", empty, flush=True)
    caught += (1 if short else 0) + (1 if empty else 0)
    print("mutations %d, caught %d" % (len(mutations) + 2, caught), flush=True)
    return 0 if caught == len(mutations) + 2 else 1


def check_pack_names(names):
    return ["the pack has no %s_farobj.bin" % m for m in ("Azeroth", "Kalimdor", "Northrend") if m not in names]


_art_rows = None
_art_zones = {}


def root_of(name):
    """A row may draw a level: its name is the root's file (CM2Cache::CreateShared); the far bake clusters the first skin."""
    return name[:-8] + ".m2" if name.lower().endswith(".m2") and name[-8:-4].lower() == "_lod" else name


def art_archives():
    """The art packs first, for a bake or a check with them: the client reads them above the rest."""
    folder = os.environ.get("ATHERION_WORLD_ART_PACKS")
    if not folder:
        return []
    import glob
    import storm
    return [storm.Archive(q) for q in sorted(glob.glob(os.path.join(folder, "world-art-*.MPQ")))]


def art_table():
    """{a row's key: its row} of ATHERION_WORLD_ART, the folder of the art packs, for a bake with them; empty without."""
    global _art_rows, _art_zones
    if _art_rows is None:
        _art_rows = {}
        _art_zones = {}
        folder = os.environ.get("ATHERION_WORLD_ART_PACKS")
        if folder:
            import storm
            import world_art
            with storm.Archive(os.path.join(folder, "world-art-tables.MPQ")) as a:
                _art_rows = {r["key"]: r for r in world_art.read_table(a.read(world_art.TABLE))}
                zones = a.read(world_art.ZONES_TABLE)
            if zones and zones[:4] == b"AWZ1":
                tiles = struct.unpack_from("<I", zones, 4)[0]
                for i in range(tiles):
                    at = 12 + i * 260
                    m, x, y = struct.unpack_from("<HBB", zones, at)
                    _art_zones[(m, x, y)] = zones[at + 4:at + 260]
    return _art_rows


MAP_IDS = {"Azeroth": 0, "Kalimdor": 1, "Northrend": 571, "Expansion01": 530}


def art_row(file_name, map_name, pos):
    """The row that draws a tile's placement, as M2Art::Find asks: its chunk's palette, else the file's general row. pos as a tile holds it."""
    table = art_table()
    if not table:
        return None
    tx, ty = pos[0] / 533.3333333, pos[2] / 533.3333333
    if 0 <= tx < 64 and 0 <= ty < 64:
        cells = _art_zones.get((MAP_IDS.get(map_name, -1), int(tx), int(ty)))
        if cells:
            palette = cells[min(int((ty - int(ty)) * 16), 15) * 16 + min(int((tx - int(tx)) * 16), 15)]
            if palette:
                row = table.get("%s|%d" % (file_name, palette))
                if row:
                    return row
    return table.get(file_name)


def art_crowned(chain, world, textures, found, art):
    """What draws under a row: the trunk as it places it, and a crown hung on it, one mesh. A crown that won't read is the trunk alone, as the client would stand it."""
    placed_mesh = art_placed(found, art)
    if not art.get("crown"):
        return placed_mesh
    crown, _ = model_mesh(chain, world, textures, root_of(art["crown"]).lower())
    if crown is None:
        return placed_mesh
    lift = np.array([art["crown_x"], art["crown_y"], art["crown_lift"]])
    points = crown[0] * art["crown_scale"] + lift
    low = np.minimum(placed_mesh[4], crown[4] * art["crown_scale"] + lift).astype(np.float32)
    high = np.maximum(placed_mesh[5], crown[5] * art["crown_scale"] + lift).astype(np.float32)
    return (np.concatenate([placed_mesh[0], points.astype(np.float32)]), np.concatenate([placed_mesh[1], crown[1] + len(placed_mesh[0])]), np.concatenate([placed_mesh[2], crown[2]]), np.concatenate([placed_mesh[3], crown[3]]), low, high)


def art_placed(found, art):
    """A mesh of what draws, in the old file's space, as M2ArtRow::ToOld: scale, a quarter turn, offset, lift. A box's corners anew: a turn swaps them."""
    c, s_ = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}[art["yaw"]]

    def moved(p):
        return np.stack([(p[..., 0] * c - p[..., 1] * s_) * art["scale"] + art["ox"], (p[..., 0] * s_ + p[..., 1] * c) * art["scale"] + art["oy"], p[..., 2] * art["scale"] + art["lift"]], axis=-1).astype(np.float32)

    a, b = moved(found[4]), moved(found[5])
    return (moved(found[0]), found[1], found[2], found[3], np.minimum(a, b), np.maximum(a, b))


def bake_map(chain, world, name, stats):
    from far_colors import wdl_tiles
    wdl_data = chain.read("World\\Maps\\%s\\%s.wdl" % (name, name))
    tiles_wdl = wdl_tiles(wdl_data)
    # what the WDL lists the engine draws past the far clip itself, in its own groups (CWorldScene::RenderHorizon): no copy of it, or two lie in one depth range. Northrend's 4
    wdl_objects = wdl_object_ids(world, wdl_data)
    textures = Textures(chain, world)
    protos = Prototypes()
    built = {}
    tiles = {}
    seen_doodads, seen_objects = set(), set(wdl_objects)
    left = {}

    def prototype(file_name, is_map_object, art=None):
        key = (file_name, art["key"]) if art else file_name
        if key in built:
            return built[key]
        # the world's art direction (world_art.py): a far copy shows what the near model draws, as its row places it
        meshed, reason = (wmo_mesh if is_map_object else model_mesh)(chain, world, textures, root_of(art["drawn"]).lower() if art else file_name)
        if meshed is not None and art:
            meshed = art_crowned(chain, world, textures, meshed, art)
        row = None
        if meshed is None:
            left[reason] = left.get(reason, 0) + 1
            stats.setdefault("why", {}).setdefault(reason, []).append(file_name)
        else:
            points, triangles, shades, weights, box_low, box_high = meshed
            size = float((box_high - box_low).max())
            mesh = cluster(points, triangles, shades, weights, triangles_for(size, is_map_object))
            if mesh is None or len(mesh[0]) > 65000:
                left["falls apart"] = left.get("falls apart", 0) + 1
                stats.setdefault("why", {}).setdefault("falls apart", []).append(file_name)
            else:
                index = protos.add(mesh, size, is_map_object)
                row = (index, box_low, box_high)
                # its far level of detail, for a tile past 2600 yards: an eighth of the triangles, retail's second level of art as this world can hold it
                far_budget = max(triangles_for(size, is_map_object) // 8, 6)
                if len(mesh[3]) > far_budget:
                    far_mesh = cluster(points, triangles, shades, weights, far_budget)
                    if far_mesh is not None and len(far_mesh[3]):
                        protos.rows[index][6] = float(protos.add(far_mesh, size, is_map_object) + 1)
        built[key] = row
        return row

    for (x, y) in sorted(tiles_wdl):
        data = chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
        if data is None:
            continue
        tile = world.adt_read(data)
        for nid, uid, pos, rot, scale, flags in tile["mddf"]:
            if uid in seen_doodads or nid >= len(tile["model_names"]):
                continue
            seen_doodads.add(uid)
            model = world.model_name(tile["model_names"][nid])
            found = prototype(model, False, art_row(model, name, pos))
            stats["doodads"] = stats.get("doodads", 0) + 1
            if not found:
                stats["doodads_no_model"] = stats.get("doodads_no_model", 0) + 1
                continue
            row, low, high = found
            orient, place = placed(rot, pos, scale / 1024.0)
            box_low, box_high = box_after(low, high, orient, place)
            size = float((box_high - box_low).max())
            if size < SIZE_FLOOR:
                stats["doodads_small"] = stats.get("doodads_small", 0) + 1
                continue
            tiles.setdefault(tile_of(place), []).append((row, place, orient, size))
        for nid, uid, pos, rot, ext, flags, dset, nset, scale in tile["modf"]:
            if uid in seen_objects or nid >= len(tile["wmo_names"]):
                continue
            seen_objects.add(uid)
            found = prototype(world.norm(tile["wmo_names"][nid]), True)
            stats["objects"] = stats.get("objects", 0) + 1
            if not found:
                stats["objects_no_model"] = stats.get("objects_no_model", 0) + 1
                continue
            row, low, high = found
            orient, place = placed(rot, pos, 1.0)
            box_low, box_high = box_after(low, high, orient, place)
            tiles.setdefault(tile_of(place), []).append((row, place, orient, float((box_high - box_low).max())))
        textures.cache.clear() if len(textures.cache) > 4000 else None
    stats["left"] = left
    stats["wdl_objects"] = len(wdl_objects)
    stats["prototypes"] = len(protos.rows)
    stats["vertices"] = protos.vertex_count
    stats["triangles"] = protos.index_count // 3
    per_tile = [len(r) for r in tiles.values()]
    stats["instances"] = sum(per_tile)
    stats["tile_most"] = max(per_tile) if per_tile else 0
    merged = [sum(protos.rows[i[0]][3] for i in r) for r in tiles.values()]
    far_merged = [sum(protos.rows[int(protos.rows[i[0]][6]) - 1][3] if protos.rows[i[0]][6] else protos.rows[i[0]][3] for i in r) for r in tiles.values()]
    stats["far_level_triangles_of_near"] = round(sum(far_merged) / max(sum(merged), 1), 3)
    stats["tile_triangles_p50"] = int(np.median(merged)) if merged else 0
    stats["tile_triangles_most"] = int(max(merged)) if merged else 0
    return write_file(protos, tiles)


def main():
    args = sys.argv[1:]
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    self_test()
    source_test()
    if args[:1] == ["--test"]:
        return 0
    import retail_items
    import retail_world_assets as world
    import storm
    from water_fields import SearchOrder

    if args[:1] == ["--mutate"]:
        chain = SearchOrder(art_archives() + retail_items.client_archives())
        try:
            return mutation_test(args[1], chain, world, storm)
        finally:
            chain.close()
    if args[:1] == ["--check"]:
        bad = 0
        chain = SearchOrder(art_archives() + retail_items.client_archives())
        checker = AdtCheck(chain, world)
        try:
            with storm.Archive(args[1]) as pack:
                names = {n.split(chr(92))[2]: n for n in pack.names() if n.lower().endswith(("_farobj.bin", "_farobj_art.bin"))}
                short = check_pack_names(set(names))
                print(short or "all three maps are in the pack")
                bad += len(short)
                for name, n in sorted(names.items()):
                    faults = checker.check(name, pack.read(n))
                    print(n, "faults", len(faults), faults[:5])
                    bad += len(faults)
        finally:
            chain.close()
        print("FAIL %d" % bad if bad else "the pack holds")
        return 1 if bad else 0
    names = args[1].split(",") if len(args) > 1 else ["Azeroth", "Kalimdor", "Northrend"]
    chain = SearchOrder(art_archives() + retail_items.client_archives())
    files = []
    try:
        for name in names:
            stats = {}
            data = bake_map(chain, world, name, stats)
            why = stats.pop("why", {})
            print(name, {k: v for k, v in stats.items()}, "bytes", len(data), flush=True)
            for reason, models in why.items():
                print("  ", reason, len(models), models[:6], flush=True)
            # the art's own name: read while the art is on, the old bake stands beside it (MapFarObjects.cpp)
            files.append(("World\\Maps\\%s\\%s_farobj%s.bin" % (name, name, "_art" if art_table() else ""), data))
    finally:
        chain.close()
    storm.write_archive(args[0], files)
    print("wrote", args[0], sum(len(d) for _, d in files), "bytes", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

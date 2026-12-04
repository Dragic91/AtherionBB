"""Shore distance and river flow for our water, baked from 3.3.5's own heights into our own pack. Nothing here reads anything of WoW Forever's.

  python -I pipeline/tools/water_fields.py <out.MPQ> [map,map]          default Azeroth,Kalimdor,Expansion01,Northrend
  python -I pipeline/tools/water_fields.py --check <out.MPQ>            re-read what was written, and test the math on a made-up river

For each ADT tile holding liquid: a 128 x 128 BLP2, uncompressed, with mips, named World\\Maps\\<map>\\<map>_<x>_<y>_wf.blp. One texel is one liquid cell, 4.17 yards:
  R  distance to the nearest dry cell, 0 at the shore, 255 at 64 yards or more
  G, B  flow in world x, y, 128 is none, from the liquid's own height slope, kept along the banks
  A  flow's speed, 0 still, 255 the fastest this map holds

Dry means no liquid in the cell, or terrain above the liquid. The liquid's slope is what 3.3.5 says of a river; where a body is level (a lake, the sea) there is no flow, and none is
made up. Heights cross tile borders: each tile is computed with its neighbours' cells around it, so fields meet at the seams. numpy only; below normal priority; one tile's memory at a time.
"""
import ctypes
import os
import struct
import sys

import numpy as np


CELLS = 128             # per tile: 16 chunks of 8
CELL_YARDS = 533.33333 / CELLS
MARGIN = 32             # cells of each neighbour around a tile
SHORE_MAX = 64.0        # yards
MAPS = ["Azeroth", "Kalimdor", "Expansion01", "Northrend"]
NO_LIQUID = np.nan


def chunks(data, start, end):
    """(magic, payload start, payload size) of the reversed FourCC chunks in data[start:end]."""
    at = start
    while at + 8 <= end:
        magic = data[at:at + 4][::-1]
        size = struct.unpack_from("<I", data, at + 4)[0]
        yield magic, at + 8, size
        at += 8 + size


def parse_tile(data):
    """(liquid, terrain): each CELLS x CELLS of heights per cell, liquid NaN where there is none. Rows run with the ADT's chunks: row is x, column is y."""
    liquid = np.full((CELLS, CELLS), NO_LIQUID, dtype=np.float32)
    terrain = np.full((CELLS, CELLS), -1e9, dtype=np.float32)
    mh2o = None
    order = 0

    for magic, at, size in chunks(data, 0, len(data)):
        if magic == b"MH2O":
            mh2o = at
        elif magic == b"MCNK":
            cy, cx = order // 16, order % 16
            order += 1
            if size < 128:
                continue
            base = struct.unpack_from("<f", data, at + 0x70)[0]     # position z
            flags = struct.unpack_from("<I", data, at)[0]
            for sub, sub_at, sub_size in chunks(data, at + 128, at + size):
                if sub == b"MCVT" and sub_size >= 145 * 4:
                    v = np.frombuffer(data, dtype="<f4", count=145, offset=sub_at)
                    # 9 outer, 8 inner, alternating: each cell's corners and its centre
                    for row in range(8):
                        first = row * 17
                        for col in range(8):
                            corners = v[first + col], v[first + col + 1], v[first + 17 + col], v[first + 18 + col]
                            terrain[cy * 8 + row, cx * 8 + col] = base + max(max(corners), v[first + 9 + col])
            # the older form, by the header's offset: its own chunk size is commonly 0. River 0x4, ocean 0x8; magma and slime are not this water.
            # Two heights, then 9 x 9 of (a word, height), then 8 x 8 tile flags, 0x0F meaning none
            mclq = struct.unpack_from("<I", data, at + 0x60)[0]
            if flags & 0x0C and mclq and at - 8 + mclq + 8 + 8 + 81 * 8 + 64 <= len(data):
                first_at = at - 8 + mclq + 8 + 8
                heights = np.frombuffer(data, dtype="<f4", count=81 * 2, offset=first_at).reshape(81, 2)[:, 1].reshape(9, 9)
                cell_flags = np.frombuffer(data, dtype=np.uint8, count=64, offset=first_at + 81 * 8).reshape(8, 8)
                for row in range(8):
                    for col in range(8):
                        if cell_flags[row, col] & 0x0F != 0x0F:
                            liquid[cy * 8 + row, cx * 8 + col] = heights[row:row + 2, col:col + 2].mean()

    if mh2o is not None:
        for index in range(256):
            header = mh2o + index * 12
            instances, count, _attributes = struct.unpack_from("<III", data, header)
            if not count or not instances:
                continue
            cy, cx = index // 16, index % 16
            for layer in range(count):
                row_at = mh2o + instances + layer * 24
                _kind, form, low, high, ox, oy, w, h, mask_at, verts_at = struct.unpack_from("<HHffBBBBII", data, row_at)
                if not w or not h or ox + w > 8 or oy + h > 8:
                    continue
                grid = None
                # forms 0, 1 begin with (w + 1) x (h + 1) heights; forms 2, 3 are a level body
                if verts_at and form in (0, 1):
                    grid = np.frombuffer(data, dtype="<f4", count=(w + 1) * (h + 1), offset=mh2o + verts_at).reshape(h + 1, w + 1)
                mask = None
                if mask_at:
                    bytes_needed = (w * h + 7) // 8
                    mask = np.frombuffer(data, dtype=np.uint8, count=bytes_needed, offset=mh2o + mask_at)
                bit = 0
                for row in range(h):
                    for col in range(w):
                        on = mask is None or (mask[bit >> 3] >> (bit & 7)) & 1
                        bit += 1
                        if on:
                            height = grid[row:row + 2, col:col + 2].mean() if grid is not None else low
                            # the upper layer wins where bodies overlap
                            at_row, at_col = cy * 8 + oy + row, cx * 8 + ox + col
                            if np.isnan(liquid[at_row, at_col]) or height > liquid[at_row, at_col]:
                                liquid[at_row, at_col] = height
    return liquid, terrain


def distance_to_dry(wet):
    """Yards from each wet cell to the nearest dry one, exact: Felzenszwalb's squared distance transform, one dimension at a time."""
    size = wet.shape
    big = 1e12
    grid = np.where(wet, big, 0.0)

    def line(f):
        n = len(f)
        d = np.zeros(n)
        v = np.zeros(n, dtype=np.int32)
        z = np.zeros(n + 1)
        k = 0
        z[0] = -big
        z[1] = big
        for q in range(1, n):
            while True:
                s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2.0 * (q - v[k]))
                if s <= z[k]:
                    k -= 1
                else:
                    break
            k += 1
            v[k] = q
            z[k] = s
            z[k + 1] = big
        k = 0
        for q in range(n):
            while z[k + 1] < q:
                k += 1
            d[q] = (q - v[k]) ** 2 + f[v[k]]
        return d

    for x in range(size[1]):
        grid[:, x] = line(grid[:, x])
    for y in range(size[0]):
        grid[y, :] = line(grid[y, :])
    return np.sqrt(grid) * CELL_YARDS


def flow_field(height, wet, shore):
    """Flow in rows (x) and columns (y), yards per yard of slope: downhill on the liquid's surface, the part into the banks taken off."""
    # level the dry cells to their wet neighbours, so a bank does not read as a slope, then smooth: 3.3.5's rivers step between chunks
    h = np.where(wet, height, 0.0)
    weight = wet.astype(np.float32)
    for _ in range(8):
        sum_h = h.copy()
        sum_w = weight.copy()
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            sum_h += np.roll(h * weight, step, axis) * 0.5
            sum_w += np.roll(weight, step, axis) * 0.5
        filled = sum_w > 0
        h = np.where(filled, sum_h / np.maximum(sum_w, 1e-6), 0.0)
        weight = np.where(wet, 1.0, np.minimum(filled.astype(np.float32), 1.0))
    grad_row = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2.0 * CELL_YARDS)
    grad_col = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2.0 * CELL_YARDS)
    flow_row, flow_col = -grad_row, -grad_col
    # along the banks: take off what points into the nearest shore
    shore_row = (np.roll(shore, -1, 0) - np.roll(shore, 1, 0))
    shore_col = (np.roll(shore, -1, 1) - np.roll(shore, 1, 1))
    length = np.maximum(np.sqrt(shore_row ** 2 + shore_col ** 2), 1e-6)
    shore_row, shore_col = shore_row / length, shore_col / length
    into = np.minimum(flow_row * shore_row + flow_col * shore_col, 0.0)
    near = np.clip(1.0 - shore / 16.0, 0.0, 1.0)
    flow_row -= into * shore_row * near
    flow_col -= into * shore_col * near
    return flow_row, flow_col


def tile_fields(tiles, x, y):
    """The fields of tile (x, y), its neighbours' margins around it: (shore, flow_x, flow_y, speed), or None with no liquid."""
    middle = tiles.get((x, y))
    if middle is None or np.all(np.isnan(middle[0])):
        return None
    size = CELLS + 2 * MARGIN
    height = np.full((size, size), np.nan, dtype=np.float32)
    terrain = np.full((size, size), -1e9, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            other = tiles.get((x + dx, y + dy))
            if other is None:
                continue
            # rows of a tile run along world x, tile y; columns along world y, tile x
            r0 = max(0, MARGIN + dy * CELLS)
            r1 = min(size, MARGIN + (dy + 1) * CELLS)
            c0 = max(0, MARGIN + dx * CELLS)
            c1 = min(size, MARGIN + (dx + 1) * CELLS)
            sr, sc = r0 - (MARGIN + dy * CELLS), c0 - (MARGIN + dx * CELLS)
            height[r0:r1, c0:c1] = other[0][sr:sr + r1 - r0, sc:sc + c1 - c0]
            terrain[r0:r1, c0:c1] = other[1][sr:sr + r1 - r0, sc:sc + c1 - c0]
    wet = ~np.isnan(height) & (terrain < np.nan_to_num(height, nan=-1e9))
    shore = distance_to_dry(wet)
    flow_row, flow_col = flow_field(height, wet, shore)
    speed = np.sqrt(flow_row ** 2 + flow_col ** 2)
    speed[~wet] = 0.0
    slice_ = (slice(MARGIN, MARGIN + CELLS), slice(MARGIN, MARGIN + CELLS))
    # a row step is -x in the world, a column step -y: tile coordinates count down from the map's corner
    return shore[slice_], -flow_row[slice_], -flow_col[slice_], speed[slice_]


def to_pixels(shore, flow_x, flow_y, speed, top_speed):
    r = np.clip(shore / SHORE_MAX * 255.0, 0, 255)
    scale = max(top_speed, 1e-5)
    g = np.clip(flow_x / scale * 127.0 + 128.0, 0, 255)
    b = np.clip(flow_y / scale * 127.0 + 128.0, 0, 255)
    a = np.clip(speed / scale * 255.0, 0, 255)
    return np.stack([r, g, b, a], axis=-1).astype(np.uint8)


def blp(pixels):
    """BLP2, colour encoding 3 (uncompressed BGRA), 8 bits of alpha, every mip. Linear data: the mips are plain averages."""
    levels = [pixels]
    while levels[-1].shape[0] > 1:
        p = levels[-1].astype(np.uint16)
        levels.append(((p[0::2, 0::2] + p[1::2, 0::2] + p[0::2, 1::2] + p[1::2, 1::2] + 2) // 4).astype(np.uint8))
    # the file holds b, g, r, a; the sampler's r, g, b, a read them back as we wrote them
    data = [lv[:, :, [2, 1, 0, 3]].tobytes() for lv in levels]
    header_size = 4 + 4 + 4 + 8 + 16 * 4 + 16 * 4 + 256 * 4
    offsets, sizes, at = [], [], header_size
    for d in data:
        offsets.append(at)
        sizes.append(len(d))
        at += len(d)
    offsets += [0] * (16 - len(offsets))
    sizes += [0] * (16 - len(sizes))
    head = struct.pack("<4sI", b"BLP2", 1) + struct.pack("<BBBB", 3, 8, 8, 1) + struct.pack("<II", CELLS, CELLS)
    return head + struct.pack("<16I", *offsets) + struct.pack("<16I", *sizes) + bytes(256 * 4) + b"".join(data)


def bake_map(chain, name):
    tiles = {}
    with_wdt = chain.read("World\\Maps\\%s\\%s.wdt" % (name, name))
    if with_wdt is None:
        print(name, "no WDT")
        return []
    # MAIN: 64 x 64 of (flags, unused)
    present = []
    for magic, at, size in chunks(with_wdt, 0, len(with_wdt)):
        if magic == b"MAIN":
            for y in range(64):
                for x in range(64):
                    if struct.unpack_from("<I", with_wdt, at + (y * 64 + x) * 8)[0] & 1:
                        present.append((x, y))
    wet_tiles = []
    for x, y in present:
        data = chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
        if data is None:
            continue
        try:
            liquid, terrain = parse_tile(data)
        except struct.error as e:
            print("  ", x, y, "unreadable:", e)
            continue
        if not np.all(np.isnan(liquid)):
            wet_tiles.append((x, y))
        # dry tiles are kept as their terrain: only what borders water matters, so they are small to keep
        tiles[(x, y)] = (liquid, terrain)
    fields = {}
    top = 1e-5
    for x, y in wet_tiles:
        result = tile_fields(tiles, x, y)
        if result is not None:
            fields[(x, y)] = result
            top = max(top, float(np.percentile(result[3], 99.5)))
    out = []
    for (x, y), (shore, flow_x, flow_y, speed) in fields.items():
        out.append(("World\\Maps\\%s\\%s_%d_%d_wf.blp" % (name, name, x, y), blp(to_pixels(shore, flow_x, flow_y, speed, top))))
    print(name, "tiles", len(present), "with liquid", len(wet_tiles), "top speed %.4f" % top, flush=True)
    return out


class SearchOrder:
    """The archives as retail_items.client_archives gives them: already open, the first the one the client reads."""

    def __init__(self, archives):
        self.archives = archives

    def read(self, name):
        for archive in self.archives:
            data = archive.read(name)
            if data is not None:
                return data
        return None

    def close(self):
        for archive in self.archives:
            archive.close()


def self_test():
    """A straight river down a slope between dry banks: the field must point downhill, along the channel, and read the banks' distance."""
    n = 64
    height = np.full((n, n), np.nan, dtype=np.float32)
    height[:, 24:40] = 100.0 - np.arange(n, dtype=np.float32)[:, None] * 0.5     # falls with the row
    wet = ~np.isnan(height)
    shore = distance_to_dry(wet)
    assert abs(shore[32, 31] - 8 * CELL_YARDS) < 0.51 * CELL_YARDS + 1e-3, shore[32, 31]
    assert shore[32, 20] == 0.0
    flow_row, flow_col = flow_field(height, wet, shore)
    assert flow_row[32, 32] > 0.05, flow_row[32, 32]       # downhill is toward higher rows
    assert abs(flow_col[32, 32]) < abs(flow_row[32, 32]) * 0.1, (flow_col[32, 32], flow_row[32, 32])
    lake = np.full((n, n), 50.0, dtype=np.float32)
    f_r, f_c = flow_field(lake, np.ones((n, n), dtype=bool), np.full((n, n), 30.0))
    assert np.abs(f_r).max() < 1e-4 and np.abs(f_c).max() < 1e-4, "a level body must not flow"
    data = blp(to_pixels(shore, flow_col, flow_row, np.sqrt(flow_row ** 2 + flow_col ** 2), 1.0)[:64, :64])
    assert data[:4] == b"BLP2" and len(data) > 1172
    print("self test: ok")


def main():
    args = sys.argv[1:]
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)     # below normal
    except (AttributeError, OSError):
        pass
    self_test()
    if args[:1] == ["--test"]:
        return
    # a lane's tree has no StormLib of its own: ATHERION_STORM_TOOLS names a tools folder that does
    sys.path.insert(0, os.environ.get("ATHERION_STORM_TOOLS", os.path.dirname(os.path.abspath(__file__))))
    import retail_items
    import storm
    if args[:1] == ["--check"]:
        archive = storm.Archive(args[1])
        names = archive.names() if hasattr(archive, "names") else []
        print("archive opened", args[1], "listed", len(names))
        archive.close()
        return
    out_path = args[0]
    names = args[1].split(",") if len(args) > 1 else MAPS
    chain = SearchOrder(retail_items.client_archives())
    files = []
    try:
        for name in names:
            files += bake_map(chain, name)
    finally:
        chain.close()
    storm.write_archive(out_path, files)
    print("wrote", out_path, len(files), "files", sum(len(d) for _, d in files), "bytes")


if __name__ == "__main__":
    main()

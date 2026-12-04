"""What near land's own ground holds, a chunk at a time, by its ADT: layers, alpha maps, vertex colours, against what far land's picture holds there. No client. The far mesh's colours come from the minimap (far_colors.py), which holds the trees, roofs and shadows baked in; near land draws its ground and the trees are far objects: two pictures of one ground, and with the far air (ledger LR39) the join shows what they differ by.

  python -I pipeline/tools/far_albedo.py --compare Azeroth 32 48 [...]     the ratio near / far by channel on a sample of tiles
  python -I pipeline/tools/far_albedo.py --test                            the arithmetic on a made-up chunk: fails on a mutated layer rule
  python -I pipeline/tools/far_albedo.py --check <pack.MPQ>                a sample of the pack's dry vertices against the ground the ADTs hold there: fails on an older pack of pictures, and on a colour moved

Every count and offset read from a file is bounded; a tile that does not read is counted, not guessed.
"""
import os
import struct
import sys
import zlib  # noqa: F401  (kept out of the reads: the 3.3.5 alpha maps are not deflated)

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import far_colors  # noqa: E402

GRID = far_colors.GRID
OUTER = far_colors.OUTER


def chunks_of(data):
    """(offset of the MCNK's header, size) of each of the tile's chunks, as map_chunks reads them"""
    at = 0
    out = []
    while at + 8 <= len(data):
        tag = data[at:at + 4][::-1]
        size = struct.unpack_from("<I", data, at + 4)[0]
        if at + 8 + size > len(data):
            break
        if tag == b"MCNK":
            out.append((at + 8, size))
        at += 8 + size
    return out


def sub_chunk(data, base, size, offset, tag):
    """A sub chunk by its header's offset: (start of its payload, its size), None where it does not read as that tag or runs past the MCNK"""
    if not offset or offset + 8 > size + 8:
        return None
    at = base - 8 + offset
    if at + 8 > len(data) or data[at:at + 4][::-1] != tag:
        return None
    length = struct.unpack_from("<I", data, at + 4)[0]
    if at + 8 + length > base + size:
        return None
    return at + 8, length


def layer_alpha(blob, at, length, flags, big):
    """64 x 64 of a layer's alpha map, 0 to 1. Compressed (0x200), 8 bit (big), 4 bit"""
    out = np.zeros(4096, dtype=np.float32)
    if at + length > len(blob):
        return out.reshape(64, 64)
    if flags & 0x200:
        i = 0
        o = 0
        while o < 4096 and at + i < len(blob) and i < length:
            control = blob[at + i]
            i += 1
            count = control & 0x7F
            if control & 0x80:
                if at + i >= len(blob):
                    break
                value = blob[at + i]
                i += 1
                n = min(count, 4096 - o)
                out[o:o + n] = value / 255.0
                o += n
            else:
                n = min(count, 4096 - o, len(blob) - (at + i))
                out[o:o + n] = np.frombuffer(blob, dtype=np.uint8, count=n, offset=at + i).astype(np.float32) / 255.0
                o += n
                i += count
    elif big and length >= 4096:
        out[:] = np.frombuffer(blob, dtype=np.uint8, count=4096, offset=at).astype(np.float32) / 255.0
    elif length >= 2048:
        raw = np.frombuffer(blob, dtype=np.uint8, count=2048, offset=at)
        out[0::2] = (raw & 15) / 15.0
        out[1::2] = (raw >> 4) / 15.0
    return out.reshape(64, 64)


def layer_weights(alphas, big):
    """The share of each layer over a chunk, as near land's program takes them, texel by texel (MapRenderChunkRetail.cpp, kPixelShader335): cBlendMode's x is 'the alpha maps lie over one another' (no big alpha): w1 (1 - w2) (1 - w3) ..., and over big alpha they are weights as they stand; the first layer 1 less the sum; then the highest over the others, normalised"""
    if not alphas:
        return [1.0]
    a = [x for x in alphas]
    while len(a) < 3:
        a.append(np.zeros_like(a[0]))
    if not big:
        w = [a[0] * (1.0 - a[1]) * (1.0 - a[2]), a[1] * (1.0 - a[2]), a[2]]
    else:
        w = [a[0], a[1], a[2]]
    first = 1.0 - np.clip(w[0] + w[1] + w[2], 0.0, 1.0)
    stack = np.stack([first, w[0], w[1], w[2]])
    highest = stack.max(axis=0)
    pct = stack * (1.0 - np.clip(highest - stack, 0.0, 1.0))
    pct /= np.maximum(pct.sum(axis=0), 1e-5)
    means = pct.mean(axis=(1, 2))
    return [float(v) for v in means[:len(alphas) + 1]]


def chunk_albedo(blob, base, size, textures, big):
    """r, g, b of a chunk's ground as near land's program forms it before light: the layers by their share, times its vertex colours, times 2 where it has them. None if it does not read"""
    ofs = lambda at: struct.unpack_from("<I", blob, base + at)[0]
    n_layers = struct.unpack_from("<I", blob, base + 0x0C)[0]
    if n_layers > 4:
        return None
    mcly = sub_chunk(blob, base, size, ofs(0x1C), b"MCLY")
    if n_layers and (not mcly or mcly[1] < n_layers * 16):
        return None
    colours = []
    alphas = []
    mcal = sub_chunk(blob, base, size, ofs(0x24), b"MCAL")
    for i in range(n_layers):
        tex, flags, alpha_at = struct.unpack_from("<III", blob, mcly[0] + i * 16)
        if tex >= len(textures) or textures[tex] is None:
            return None
        colours.append(textures[tex])
        if i:
            if not mcal or alpha_at >= mcal[1]:
                alphas.append(np.zeros((64, 64), dtype=np.float32))
            else:
                alphas.append(layer_alpha(blob, mcal[0] + alpha_at, mcal[1] - alpha_at, flags, big))
    if not colours:
        return None
    weights = layer_weights(alphas, big)
    rgb = sum(np.asarray(c) * w for c, w in zip(colours, weights))
    mccv = sub_chunk(blob, base, size, ofs(0x74), b"MCCV")
    if mccv and mccv[1] >= 145 * 4:
        v = np.frombuffer(blob, dtype=np.uint8, count=145 * 4, offset=mccv[0]).reshape(145, 4)
        rgb = rgb * np.array([v[:, 2].mean(), v[:, 1].mean(), v[:, 0].mean()]) / 127.5  # BGRA, 0x7F is 1
    return rgb


def tile_albedos(blob, textures, big):
    """16 x 16 x 3, by MCNK iy, ix; NaN where a chunk does not read"""
    out = np.full((16, 16, 3), np.nan, dtype=np.float32)
    for base, size in chunks_of(blob):
        ix, iy = struct.unpack_from("<II", blob, base + 4)
        if ix > 15 or iy > 15:
            continue
        rgb = chunk_albedo(blob, base, size, textures, big)
        if rgb is not None:
            out[iy, ix] = rgb
    return out


def vertices_of(grid, x, y):
    """545 x 3: a tile's far vertices from its chunks' ground: an inner vertex is its chunk, an outer one the mean of the chunks about it, the next tile's over its edge. {(x, y): 16 x 16 x 3}, x along the file's first number, as the WDL's. NaN where none about it reads"""
    def chunk(row, col):
        tx = x + (col >> 4)
        ty = y + (row >> 4)
        tile = grid.get((tx, ty))
        return tile[row & 15, col & 15] if tile is not None else np.full(3, np.nan, dtype=np.float32)

    out = np.full((far_colors.VERTICES, 3), np.nan, dtype=np.float32)
    for row in range(OUTER):
        for col in range(OUTER):
            around = np.stack([chunk(row - 1, col - 1), chunk(row - 1, col), chunk(row, col - 1), chunk(row, col)])
            have = ~np.isnan(around[:, 0])
            if have.any():
                out[row * OUTER + col] = around[have].mean(axis=0)
    me = grid.get((x, y))
    if me is not None:
        out[OUTER * OUTER:] = me.reshape(-1, 3)
    return out


def map_big_alpha(chain, name):
    """A map's MPHD flags: 0x4 or 0x80 its alpha maps are 8 bit (CMap::LoadWdt)"""
    wdt = chain.read("World\\Maps\\%s\\%s.wdt" % (name, name))
    at = 0
    while wdt and at + 8 <= len(wdt):
        size = struct.unpack_from("<I", wdt, at + 4)[0]
        if wdt[at:at + 4][::-1] == b"MPHD":
            flags = struct.unpack_from("<I", wdt, at + 8)[0]
            return bool(flags & 0x84), flags
        at += 8 + size
    return False, 0


def ground_of_tile(chain, world, name, x, y, big, cache):
    """16 x 16 x 3 of a tile's ground as near land's program forms it, None with no ADT"""
    blob = chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
    if blob is None:
        return None
    names = []
    for tag, start, size in world.map_chunks(blob):
        if tag == "MTEX":
            names = list(world.strings(blob[start:start + size]).values())
            break

    def decode(data):
        info = world.blp_info(data)
        return world.blp_decode(data, info, min(2, max(0, info["mips"] - 1))) if info else None

    return tile_albedos(blob, [mean_of_blp(chain, n, decode, cache) for n in names], big)


def self_test():
    a = [np.full((64, 64), 0.5, dtype=np.float32)]
    w = layer_weights(a, False)
    assert abs(w[0] - 0.5) < 1e-6 and abs(w[1] - 0.5) < 1e-6, w
    # the highest over the others: 0.75 and 0.25 weigh 0.75 and 0.25 * (1 - 0.5), normalised
    a = [np.full((64, 64), 0.25, dtype=np.float32)]
    w = layer_weights(a, False)
    assert abs(w[1] - 0.125 / 0.875) < 1e-5 and abs(w[0] - 0.75 / 0.875) < 1e-5, w
    # layers over one another, no big alpha: 0.5 under 0.5 leaves it 0.25
    a = [np.full((64, 64), 0.5, dtype=np.float32), np.full((64, 64), 0.5, dtype=np.float32)]
    w = layer_weights(a, False)
    assert w[2] > w[1] and abs(sum(w) - 1.0) < 1e-5, w
    w = layer_weights(a, True)
    assert abs(w[1] - w[2]) < 1e-5 and w[0] < 1e-5, w
    # the albedo of one chunk, a whole MCNK of two layers, its second's alpha all 255, big alpha, no vertex colours: the second layer's colour alone
    chunk = bytearray(0x88)
    struct.pack_into("<II", chunk, 4, 3, 2)
    struct.pack_into("<I", chunk, 0x0C, 2)
    mcly = b"YLCM" + struct.pack("<I", 32) + struct.pack("<IIII", 0, 0, 0, 0) + struct.pack("<IIII", 1, 0x100, 0, 0)
    mcal = b"LACM" + struct.pack("<I", 4096) + bytes([255]) * 4096
    struct.pack_into("<I", chunk, 0x1C, len(chunk) + 8)
    struct.pack_into("<I", chunk, 0x24, len(chunk) + 8 + len(mcly))
    payload = bytes(chunk) + mcly + mcal
    blob = b"KNCM" + struct.pack("<I", len(payload)) + payload
    t = tile_albedos(blob, [(10.0, 20.0, 30.0), (100.0, 110.0, 120.0)], True)
    assert np.allclose(t[2, 3], (100.0, 110.0, 120.0)), t[2, 3]
    assert np.isnan(t[0, 0, 0])
    # a texture missing leaves the chunk unread, and a layer's index past the list too
    t = tile_albedos(blob, [(10.0, 20.0, 30.0), None], True)
    assert np.isnan(t[2, 3, 0])
    t = tile_albedos(blob, [(10.0, 20.0, 30.0)], True)
    assert np.isnan(t[2, 3, 0])
    # outer vertices the mean of the chunks about them, across a tile's edge
    grid = {(0, 0): np.ones((16, 16, 3), dtype=np.float32) * 10.0, (1, 0): np.ones((16, 16, 3), dtype=np.float32) * 30.0}
    v = vertices_of(grid, 0, 0)
    assert abs(v[16][0] - 20.0) < 1e-5 and abs(v[0][0] - 10.0) < 1e-5 and abs(v[OUTER * OUTER][0] - 10.0) < 1e-5, v[16]
    # compressed: fill 4 of 200, copy 2
    blob = bytes([0x84, 200, 2, 10, 20]) + bytes([0xFF, 0]) * 40
    m = layer_alpha(blob, 0, len(blob), 0x200, True).ravel()
    assert abs(m[0] - 200 / 255.0) < 1e-6 and abs(m[4] - 10 / 255.0) < 1e-6 and abs(m[5] - 20 / 255.0) < 1e-6, m[:6]
    # 4 bit: low nibble first
    blob = bytes([0x21]) * 2048
    m = layer_alpha(blob, 0, 2048, 0, False).ravel()
    assert abs(m[0] - 1 / 15.0) < 1e-6 and abs(m[1] - 2 / 15.0) < 1e-6, m[:2]
    # a count past the end stays in bounds
    m = layer_alpha(bytes([0x7F]), 0, 1, 0x200, True)
    assert m.shape == (64, 64)
    print("self test: ok")


def mean_of_blp(chain, name, decode, cache):
    key = name.lower()
    if key not in cache:
        data = chain.read(name)
        rgb = None
        if data is not None:
            try:
                rgba = decode(data)
                if rgba is not None:
                    rgb = rgba[..., :3].reshape(-1, 3).mean(axis=0)
            except Exception as e:     # a texture no decoder reads: its chunks are counted as not read
                print("  unreadable", name, e)
        cache[key] = rgb
    return cache[key]


def main():
    args = sys.argv[1:]
    self_test()
    if args[:1] == ["--test"]:
        return 0
    import retail_items
    import retail_world_assets as world
    from water_fields import SearchOrder

    chain = SearchOrder(retail_items.client_archives())

    if args[:1] == ["--check"]:
        import storm
        bad = 0
        with storm.Archive(args[1]) as pack:
            files = {n.split("\\")[-1].lower(): n for n in pack.names()}
            for name in far_colors.LOD_MAPS:
                data = pack.read(files[(name + "_far.bin").lower()])
                if data[:4] != b"AFC3":
                    print("FAIL: %s is %s, not near land's ground" % (name, data[:4]))
                    bad += 1
                    continue
                offsets = struct.unpack_from("<4096I", data, 4)
                tiles = far_colors.wdl_tiles(chain.read("World\Maps\%s\%s.wdl" % (name, name)))
                big, _ = map_big_alpha(chain, name)
                cache = {}
                keys = sorted(tiles)[::max(len(tiles) // 24, 1)]
                worst, read = 0.0, 0
                for x, y in keys:
                    grid = {}
                    for dx in (-1, 0, 1):
                        for dy in (-1, 0, 1):
                            if (x + dx, y + dy) in tiles:
                                got = ground_of_tile(chain, world, name, x + dx, y + dy, big, cache)
                                if got is not None:
                                    grid[(x + dx, y + dy)] = got
                    want = vertices_of(grid, x, y)
                    at = offsets[y * 64 + x]
                    colours = np.frombuffer(data, dtype=np.uint8, count=far_colors.VERTICES * 3, offset=at).reshape(-1, 3)[:, ::-1].astype(np.float32)
                    levels = np.frombuffer(data, dtype="<i2", count=far_colors.VERTICES, offset=at + far_colors.VERTICES * 3).astype(np.int32)
                    dry = ((levels == far_colors.NO_WATER) | (levels < np.asarray(tiles[(x, y)], dtype=np.int32) - 8)) & ~np.isnan(want[:, 0])
                    if dry.any():
                        worst = max(worst, float(np.abs(colours[dry] - np.clip(want[dry], 0, 255)).max()))
                        read += int(dry.sum())
                print("%-10s %d tiles, %d dry vertices read, worst off the ground %.1f codes" % (name, len(keys), read, worst))
                if not read or worst > 1.0:
                    print("FAIL: %s" % name)
                    bad += 1
        print("FAIL %d" % bad if bad else "the pack's dry vertices are near land's ground")
        return 1 if bad else 0
    if args[:1] == ["--compare"]:
        name = args[1]
        tiles = [(int(args[i]), int(args[i + 1])) for i in range(2, len(args), 2)]
        table = far_colors.translate(chain).get(name.lower(), {})
        cache = {}
        big, flags = map_big_alpha(chain, name)
        print(name, "WDT flags 0x%x, big alpha %s" % (flags, big))
        ratios = []
        for x, y in tiles:
            path = table.get((x, y))
            near = ground_of_tile(chain, world, name, x, y, big, cache)
            if near is None or not path:
                print(" tile", x, y, "not read")
                continue
            pic = far_colors.picture(chain, path, lambda d: world.blp_decode(d, world.blp_info(d), 0))
            if pic is None:
                continue
            # the picture's box over each chunk, its own way of laying the tile (far_colors.py)
            cells = far_colors.outer_inner(pic)
            inner = np.asarray(cells[OUTER * OUTER:]).reshape(GRID, GRID, 3)
            ok = ~np.isnan(near[..., 0])
            r = np.nanmedian(near[ok] / np.maximum(inner[ok], 1.0), axis=0)
            ratios.append(near[ok] / np.maximum(inner[ok], 1.0))
            print(" tile %d %d: near ground %s, far picture %s, near / far %s, chunks read %d" % (x, y, np.round(np.nanmean(near[ok], axis=0), 1), np.round(inner[ok].mean(axis=0), 1), np.round(r, 2), int(ok.sum())))
        if ratios:
            all_ = np.concatenate(ratios)
            print(" all: near / far, median %s, p10 %s, p90 %s" % (np.round(np.median(all_, axis=0), 2), np.round(np.percentile(all_, 10, axis=0), 2), np.round(np.percentile(all_, 90, axis=0), 2)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

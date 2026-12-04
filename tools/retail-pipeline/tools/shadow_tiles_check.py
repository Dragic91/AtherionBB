"""The shadow maps' tiles can only give the soft kernel's own answer: docs/ledger/LR17.md, client/Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11ShadowTiles.cpp.

  python -I pipeline/tools/shadow_tiles_check.py

Everything the proof rests on is read from the source and run as read: from ShaderTranslator.cpp the taps, the kernel's reach, its loop and weight, ShadowRead's compare and filter, the two early answers with their comparison and their value,
which channel each block is gathered from, the nibble's shift; from CGxD3d11ShadowTiles.cpp the tile program's two loops, its gather's place, min and max, what it returns, the array's width; from CGxD3d11State.cpp the nibble's shift. It runs the kernel over a
map of random casters at each cascade against what the tiles answer, and fails if any point differs at all.

Then it changes a copy of the SOURCE TEXT, one line at a time, and runs the whole of it again on that: each must fail. "measured" is a point that differed; "refused" is a source this reader will not read, which fails closed but measures nothing, and the two
are counted apart. (A first form of this file mutated its own Python values: the source could change and it would still pass. An independent review found that.)
"""
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GX = os.path.join(ROOT, "client", "Engine", "Source", "Gx", "CGxDeviceD3d11")
FILES = {"translator": "ShaderTranslator.cpp", "tiles": "CGxD3d11ShadowTiles.cpp", "state": "CGxD3d11State.cpp"}
SIZE = 512       # a map's texels here: the rule does not depend on it but for the edges, which it reaches
POINTS = 25000   # a cascade


class Refused(Exception):
    pass


def need(pattern, text, what):
    m = re.search(pattern, text)
    if not m:
        raise Refused(what)
    return m


def compare(op, a, b):
    return {"<=": a <= b, "<": a < b, ">=": a >= b, ">": a > b}[op]


def read_source(src):
    t = src["translator"]
    p = src["tiles"]
    block = t[t.index("gx_softTaps[32]"):t.index("float4 ShadowSoft")]
    out = {}
    out["taps"] = [(float(a), float(b)) for a, b in re.findall(r"float2\((-?[0-9.]+), (-?[0-9.]+)\)", block)]
    out["reach"] = float(need(r"float2 scale = ([0-9.]+) / \(float\(cascade\) \+ 1\.0\)", t, "the reach").group(1))
    out["loop"] = int(need(r"for \(int i = 0; i < (\d+); i\+\+\) \{\\n\"\s*\n\s*\"\s*sum \+= ShadowRead", t, "the kernel's loop").group(1))
    out["weight"] = float(need(r"sum \*= ([0-9.]+);", t, "the kernel's weight").group(1))
    out["half"] = float(need(r"float2 f = frac\(uv \* float2\(w, h\) - ([0-9.]+)\);", t, "the read's half texel").group(1))
    need(r"float4 near = step\(z, t\.GatherRed\(s, uv\)\);", t, "the read's compare")
    need(r"float v = lerp\(lerp\(near\.w, near\.z, f\.x\), lerp\(near\.x, near\.y, f\.x\), f\.y\);", t, "the read's filter")
    m = need(r"if \(coord\.z (<=|<|>=|>) min\(min\(lo\.x, lo\.y\), min\(lo\.z, lo\.w\)\)\) return float4\(([0-9.]+),", t, "the lit answer")
    out["lit"] = (m.group(1), float(m.group(2)))
    m = need(r"if \(coord\.z (<=|<|>=|>) max\(max\(hi\.x, hi\.y\), max\(hi\.z, hi\.w\)\)\) return float4\(([0-9.]+),", t, "the dark answer")
    out["dark"] = (m.group(1), float(m.group(2)))
    out["lo_channel"] = need(r"float4 lo = gx_tiles\.Gather(Red|Green)\(s, tile\);", t, "the lit block's channel").group(1)
    out["hi_channel"] = need(r"float4 hi = gx_tiles\.Gather(Red|Green)\(s, tile\);", t, "the dark block's channel").group(1)
    out["shift_read"] = int(need(r"uint\(gx_keyed\.y\) >> \(cascade \* (\d+)\)\) & (?:15|0xF)", t, "the nibble read").group(1))
    out["shift_write"] = int(need(r"<< \(depthOrder \* (\d+)\)", src["state"], "the nibble written").group(1))
    out["y"] = int(need(r"for \(int y = 0; y < (\d+); y\+\+\)", p, "the tile's rows").group(1))
    out["x"] = int(need(r"for \(int x = 0; x < (\d+); x\+\+\)", p, "the tile's columns").group(1))
    m = need(r"GatherRed\(gx_point, \(float2\(tile \* (\d+) \+ int2\(x, y\) \* (\d+)\) \+ ([0-9.]+)\) \* texel\)", p, "the tile's gather")
    out["tile"], out["step"], out["offset"] = int(m.group(1)), int(m.group(2)), float(m.group(3))
    out["lo_fn"] = need(r"lo = (min|max)\(lo,", p, "the tile's nearest").group(1)
    out["hi_fn"] = need(r"hi = (min|max)\(hi,", p, "the tile's farthest").group(1)
    m = need(r"return float4\((lo|hi), (lo|hi), 0\.0, 0\.0\);", p, "what the tile returns")
    out["channels"] = {"Red": m.group(1), "Green": m.group(2)}
    m = need(r"const uint32_t width = \(data->m_width \+ (\d+)\) / (\d+);", p, "the array's width")
    out["width_add"], out["width_div"] = int(m.group(1)), int(m.group(2))
    return out


def make_map(rng):
    """Casters: flat sheet at 1, boxes at random depths, some tiny, some larger than a tile."""
    depth = [[1.0] * SIZE for _ in range(SIZE)]
    for _ in range(420):
        w, h = rng.randint(1, 40), rng.randint(1, 40)
        x, y = rng.randint(0, SIZE - 1), rng.randint(0, SIZE - 1)
        d = rng.random()
        for j in range(y, min(y + h, SIZE)):
            row = depth[j]
            for i in range(x, min(x + w, SIZE)):
                row[i] = min(row[i], d)
    return depth


def read(depth, x, y):
    x = min(max(x, 0), SIZE - 1)
    y = min(max(y, 0), SIZE - 1)
    return depth[y][x]


def shadow_read(depth, u, v, z, half):
    fx = u * SIZE - half
    fy = v * SIZE - half
    ix = int(fx // 1)
    iy = int(fy // 1)
    tx = fx - ix
    ty = fy - iy
    # a gather's order: x (0,1), y (1,1), z (1,0), w (0,0); step(z, d) is d >= z
    nx = 1.0 if read(depth, ix, iy + 1) >= z else 0.0
    ny = 1.0 if read(depth, ix + 1, iy + 1) >= z else 0.0
    nz = 1.0 if read(depth, ix + 1, iy) >= z else 0.0
    nw = 1.0 if read(depth, ix, iy) >= z else 0.0
    top = nw + (nz - nw) * tx
    low = nx + (ny - nx) * tx
    return top + (low - top) * ty


def kernel(depth, u, v, z, cascade, s):
    scale = s["reach"] / (cascade + 1.0) / SIZE
    total = 0.0
    for i in range(s["loop"]):
        a, b = s["taps"][i % len(s["taps"])]
        total += shadow_read(depth, u + a * scale, v + b * scale, z, s["half"])
    return total * s["weight"]


def make_tiles(depth, s):
    """kTilePs as the source has it, at each tile of the array's width."""
    n = (SIZE + s["width_add"]) // s["width_div"]
    fn = {"min": min, "max": max}
    tiles = {"lo": [[0.0] * n for _ in range(n)], "hi": [[0.0] * n for _ in range(n)]}
    for ty in range(n):
        for tx in range(n):
            lo = 1.0e30
            hi = -1.0e30
            for y in range(s["y"]):
                for x in range(s["x"]):
                    # the gather at this corner: the two texels either side of it, each way
                    cx = int((tx * s["tile"] + x * s["step"] + s["offset"]) - 0.5)
                    cy = int((ty * s["tile"] + y * s["step"] + s["offset"]) - 0.5)
                    for d in (read(depth, cx, cy), read(depth, cx + 1, cy), read(depth, cx, cy + 1), read(depth, cx + 1, cy + 1)):
                        lo = fn[s["lo_fn"]](lo, d)
                        hi = fn[s["hi_fn"]](hi, d)
            tiles["lo"][ty][tx] = lo
            tiles["hi"][ty][tx] = hi
    return n, tiles


def early(n, tiles, u, v, z, s):
    fx = int((u * n - 0.5) // 1)
    fy = int((v * n - 0.5) // 1)
    cells = [(fx, fy), (fx + 1, fy), (fx, fy + 1), (fx + 1, fy + 1)]
    lows = []
    highs = []
    for x, y in cells:
        x = min(max(x, 0), n - 1)
        y = min(max(y, 0), n - 1)
        lows.append(tiles[s["channels"][s["lo_channel"]]][y][x])
        highs.append(tiles[s["channels"][s["hi_channel"]]][y][x])
    if compare(s["lit"][0], z, min(lows)):
        return s["lit"][1]
    if compare(s["dark"][0], z, max(highs)):
        return s["dark"][1]
    return None


def run(src, seed=1):
    """The whole check on these texts: (points, answered, differing)."""
    s = read_source(src)
    if len(s["taps"]) != 32:
        raise Refused("the taps")
    if s["shift_read"] != s["shift_write"]:
        # which map a program's nibble names: a program would read another map's tiles
        return 1, 1, 1
    rng = random.Random(seed)
    depth = make_map(rng)
    n, tiles = make_tiles(depth, s)
    points = answered = wrong = 0
    for cascade in range(4):
        for _ in range(POINTS):
            u = rng.uniform(-0.01, 1.01)
            v = rng.uniform(-0.01, 1.01)
            # often exactly a stored depth: the comparison's own edge
            z = read(depth, int(u * SIZE), int(v * SIZE)) if rng.random() < 0.3 else rng.random()
            answer = early(n, tiles, u, v, z, s)
            points += 1
            if answer is None:
                continue
            answered += 1
            if kernel(depth, u, v, z, cascade, s) != answer:
                wrong += 1
    return points, answered, wrong


# each one changes a line of the real text; the review's four are the first four
MUTATIONS = [
    ("translator", "ShadowSoft's dark: > to >=", "if (coord.z > max(max(hi.x", "if (coord.z >= max(max(hi.x"),
    ("tiles", "the tile's columns: x < 8 to x < 4", "for (int x = 0; x < 8; x++)", "for (int x = 0; x < 4; x++)"),
    ("tiles", "the tile's gather: offset 1 to 0", "int2(x, y) * 2) + 1.0) * texel", "int2(x, y) * 2) + 0.0) * texel"),
    ("tiles", "the array's width: / 16 to / 8", "(data->m_width + 15) / 16", "(data->m_width + 15) / 8"),
    ("translator", "ShadowSoft's lit: <= to >=", "if (coord.z <= min(min(lo.x", "if (coord.z >= min(min(lo.x"),
    ("translator", "ShadowSoft's dark answers 1", "max(hi.z, hi.w))) return float4(0.0,", "max(hi.z, hi.w))) return float4(1.0,"),
    ("tiles", "the tile's rows: y < 8 to y < 6", "for (int y = 0; y < 8; y++)", "for (int y = 0; y < 6; y++)"),
    ("tiles", "the tile's width: tile * 16 to tile * 8", "tile * 16 + int2(x, y)", "tile * 8 + int2(x, y)"),
    ("tiles", "the gather's step: * 2 to * 1", "int2(x, y) * 2) + 1.0", "int2(x, y) * 1) + 1.0"),
    ("tiles", "lo and hi returned swapped", "return float4(lo, hi, 0.0, 0.0);", "return float4(hi, lo, 0.0, 0.0);"),
    ("translator", "the kernel's reach: 4 to 16", "float2 scale = 4.0 /", "float2 scale = 16.0 /"),
    ("translator", "the kernel's weight", "sum *= 0.03125;", "sum *= 0.03;"),
    ("translator", "the nibble read: * 4 to * 8", "uint(gx_keyed.y) >> (cascade * 4)", "uint(gx_keyed.y) >> (cascade * 8)"),
    ("state", "the nibble written: * 4 to * 8", "<< (depthOrder * 4)", "<< (depthOrder * 8)"),
    ("translator", "the read's compare removed", "float4 near = step(z, t.GatherRed(s, uv));", "float4 near = t.GatherRed(s, uv);"),
]


def main():
    src = {k: open(os.path.join(GX, v), encoding="utf-8").read().replace("\r\n", "\n") for k, v in FILES.items()}
    s = read_source(src)
    print("from the source: %d taps, loop %d, weight %g, reach %g / (cascade + 1); tiles of %d texels, %d x %d gathers, step %d, offset %g; width (w + %d) / %d; lit %s, dark %s" % (
        len(s["taps"]), s["loop"], s["weight"], s["reach"], s["tile"], s["x"], s["y"], s["step"], s["offset"], s["width_add"], s["width_div"], s["lit"], s["dark"]))
    points, answered, wrong = run(src)
    print("the source:      %d points, %d answered by the tiles, %d differ" % (points, answered, wrong))
    bad = wrong != 0
    if answered * 5 < points:
        print("FAIL: under a fifth answered: the map proves little")
        bad = True
    measured = refused = 0
    for where, name, old, new in MUTATIONS:
        if src[where].count(old) < 1:
            print("FAIL: the mutation's text is gone from the source: %s" % name)
            bad = True
            continue
        copy = dict(src)
        copy[where] = src[where].replace(old, new)
        try:
            row = run(copy)
        except Refused as why:
            refused += 1
            print("mutation %-42s refused: %s" % (name, why))
            continue
        if row[2]:
            measured += 1
            print("mutation %-42s %6d differ: caught" % (name, row[2]))
        else:
            print("mutation %-42s %6d differ of %d answered: NOT CAUGHT" % (name, row[2], row[1]))
            bad = True
    print("%d of %d mutations caught by a measured difference, %d refused by the reader" % (measured, len(MUTATIONS), refused))
    print("FAIL" if bad else "PASS")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

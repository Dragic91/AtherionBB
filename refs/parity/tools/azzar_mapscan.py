"""Terrain of an extracted map (server maps/*.map, AzerothCore GridTerrainData format): area id, ground height and
liquid level per point, for placing and checking spawns.

  python3 azzar_mapscan.py <maps dir> <map id> areas              -> cells per area id (count, z range, centre)
  python3 azzar_mapscan.py <maps dir> <map id> at <x> <y>         -> area, ground z, liquid z at a point
  python3 azzar_mapscan.py <maps dir> <map id> cells <area> [n]   -> n dry cells of an area (x y z), spread out
"""
import collections
import math
import os
import struct
import sys

GRID = 533.3333333
CENTER = 32


class Tile:
    def __init__(self, path):
        d = open(path, "rb").read()
        (self.magic, ver, build, area_off, area_size, h_off, h_size, l_off, l_size, holes_off, holes_size) = struct.unpack_from("<4s10I", d, 0)
        self.area = None
        fourcc, flags, grid_area = struct.unpack_from("<IHH", d, area_off)
        self.grid_area = grid_area
        if not flags & 1:
            self.area = struct.unpack_from("<256H", d, area_off + 8)
        fourcc, hflags, gh, gmax = struct.unpack_from("<IIff", d, h_off)
        o = h_off + 16
        self.v9 = None
        self.flat = gh
        if not hflags & 1:
            if hflags & 2:
                mult = (gmax - gh) / 65535
                raw = struct.unpack_from("<16641H", d, o)
                self.v9 = [gh + v * mult for v in raw]
            elif hflags & 4:
                mult = (gmax - gh) / 255
                raw = struct.unpack_from("<16641B", d, o)
                self.v9 = [gh + v * mult for v in raw]
            else:
                self.v9 = list(struct.unpack_from("<16641f", d, o))
        self.liquid = None
        if l_off:
            fourcc, lflags, lliq, ltype, ox, oy, w, hgt, level = struct.unpack_from("<IBBHBBBBf", d, l_off)
            p = l_off + 16
            entries = None
            if not lflags & 1:
                entries = struct.unpack_from("<256H", d, p)
                p += 512 + 256
            heights = None
            if not lflags & 2:
                heights = struct.unpack_from("<%df" % (w * hgt), d, p)
            self.liquid = (lflags, ox, oy, w, hgt, level, entries, heights)

    def local(self, x, y, gx, gy):
        lx = (CENTER - x / GRID - gx) * 128
        ly = (CENTER - y / GRID - gy) * 128
        return min(max(lx, 0), 127.999), min(max(ly, 0), 127.999)

    def area_at(self, lx, ly):
        if self.area is None:
            return self.grid_area
        return self.area[int(lx / 8) * 16 + int(ly / 8)]

    def z_at(self, lx, ly):
        if self.v9 is None:
            return self.flat
        xi, yi = int(lx), int(ly)
        fx, fy = lx - xi, ly - yi
        v = lambda a, b: self.v9[a * 129 + b]
        top = v(xi, yi) * (1 - fy) + v(xi, yi + 1) * fy
        bot = v(xi + 1, yi) * (1 - fy) + v(xi + 1, yi + 1) * fy
        return top * (1 - fx) + bot * fx

    def liquid_at(self, lx, ly):
        if not self.liquid:
            return None
        lflags, ox, oy, w, hgt, level, entries, heights = self.liquid
        if entries is not None and not entries[int(lx / 8) * 16 + int(ly / 8)]:
            return None
        cx, cy = int(lx) - oy, int(ly) - ox
        if heights is None:
            return level
        if 0 <= cx < hgt and 0 <= cy < w:
            return heights[cx * w + cy]
        return None


class Map:
    def __init__(self, maps_dir, map_id):
        self.tiles = {}
        for f in os.listdir(maps_dir):
            if f.startswith("%03d" % map_id) and f.endswith(".map") and len(f) == 11:
                gx, gy = int(f[3:5]), int(f[5:7])
                self.tiles[(gx, gy)] = Tile(os.path.join(maps_dir, f))

    def probe(self, x, y):
        gx, gy = int(CENTER - x / GRID), int(CENTER - y / GRID)
        t = self.tiles.get((gx, gy))
        if not t:
            return None
        lx, ly = t.local(x, y, gx, gy)
        return t.area_at(lx, ly), t.z_at(lx, ly), t.liquid_at(lx, ly)

    def cells(self):
        for (gx, gy), t in self.tiles.items():
            for cx in range(16):
                for cy in range(16):
                    lx, ly = cx * 8 + 4, cy * 8 + 4
                    x = (CENTER - gx - lx / 128) * GRID
                    y = (CENTER - gy - ly / 128) * GRID
                    yield x, y, t.area_at(lx, ly), t.z_at(lx, ly), t.liquid_at(lx, ly)


def main():
    maps_dir, map_id, cmd = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    m = Map(maps_dir, map_id)
    if cmd == "areas":
        acc = collections.defaultdict(list)
        for x, y, a, z, liq in m.cells():
            acc[a].append((x, y, z, liq))
        for a, cs in sorted(acc.items()):
            dry = [c for c in cs if c[3] is None or c[3] < c[2]]
            zs = [c[2] for c in cs]
            cx = sum(c[0] for c in cs) / len(cs)
            cy = sum(c[1] for c in cs) / len(cs)
            print("%6d cells %4d dry %4d z %.1f..%.1f centre %.1f %.1f" % (a, len(cs), len(dry), min(zs), max(zs), cx, cy))
    elif cmd == "at":
        print(m.probe(float(sys.argv[4]), float(sys.argv[5])))
    elif cmd == "cells":
        area, n = int(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 10
        dry = [(x, y, z) for x, y, a, z, liq in m.cells() if a == area and (liq is None or liq < z)]
        dry.sort()
        step = max(1, len(dry) // n)
        for x, y, z in dry[::step][:n]:
            print("%.2f %.2f %.2f" % (x, y, z))


if __name__ == "__main__":
    main()

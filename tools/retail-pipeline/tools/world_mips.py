"""Terrain and buildings' textures against what sharp and steady needs: each file the client would read for every layer and map object our tiles name, by its header.

  python -I pipeline/tools/world_mips.py [map,map]        default Azeroth,Kalimdor,Expansion01,Northrend

A texture with no mips under a surface that shrinks shimmers; a mip chain cut short blurs or aliases at its end. Counted per file, not per surface: size, format, levels against the full chain.
Reads headers only, below normal priority, under 500 MB.
"""
import collections
import ctypes
import os
import struct
import sys

MAPS = ["Azeroth", "Kalimdor", "Expansion01", "Northrend"]


def chunks(data, start, end):
    at = start
    while at + 8 <= end:
        size = struct.unpack_from("<I", data, at + 4)[0]
        yield data[at:at + 4][::-1], at + 8, size
        at += 8 + size


def names(block):
    return [n.decode("latin-1").replace("/", "\\").lower() for n in block.split(b"\0") if n]


def header(chain, path):
    data = chain.read(path)
    if data is None or data[:4] != b"BLP2":
        return None
    encoding, alpha, pixel, mips = struct.unpack_from("<BBBB", data, 8)
    w, h = struct.unpack_from("<II", data, 12)
    offsets = struct.unpack_from("<16I", data, 20)
    sizes = struct.unpack_from("<16I", data, 84)
    levels = sum(1 for o, s in zip(offsets, sizes) if o and s)
    return {"w": w, "h": h, "encoding": encoding, "pixel": pixel, "flag": mips, "levels": levels}


def full_chain(w, h):
    n = 1
    while w > 1 or h > 1:
        w, h, n = max(w >> 1, 1), max(h >> 1, 1), n + 1
    return n


def main():
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    sys.path.insert(0, os.environ.get("ATHERION_STORM_TOOLS", os.path.dirname(os.path.abspath(__file__))))
    import retail_items
    from water_fields import SearchOrder
    maps = sys.argv[1].split(",") if len(sys.argv) > 1 else MAPS
    chain = SearchOrder(retail_items.client_archives())
    layers, buildings = set(), set()
    try:
        for name in maps:
            wdt = chain.read("World\\Maps\\%s\\%s.wdt" % (name, name))
            for magic, at, size in chunks(wdt, 0, len(wdt)):
                if magic != b"MAIN":
                    continue
                for y in range(64):
                    for x in range(64):
                        if not struct.unpack_from("<I", wdt, at + (y * 64 + x) * 8)[0] & 1:
                            continue
                        adt = chain.read("World\\Maps\\%s\\%s_%d_%d.adt" % (name, name, x, y))
                        if adt is None:
                            continue
                        for m, a, s in chunks(adt, 0, len(adt)):
                            if m == b"MTEX":
                                layers.update(names(adt[a:a + s]))
                            elif m == b"MWMO":
                                buildings.update(names(adt[a:a + s]))
                            elif m == b"MCNK":
                                break
            print(name, "layers", len(layers), "map objects", len(buildings), flush=True)
        textures = set()
        for wmo in sorted(buildings):
            data = chain.read(wmo)
            if data is None:
                continue
            for m, a, s in chunks(data, 0, len(data)):
                if m == b"MOTX":
                    textures.update(n for n in names(data[a:a + s]) if n.endswith(".blp"))
                    break
        for label, group in (("terrain layers", sorted(layers)), ("map objects' textures", sorted(textures))):
            sizes = collections.Counter()
            formats = collections.Counter()
            missing, short, none, small = [], [], [], []
            for path in group:
                h = header(chain, path)
                if h is None:
                    missing.append(path)
                    continue
                sizes[max(h["w"], h["h"])] += 1
                formats["%s" % {1: "palette", 2: "dxt", 3: "raw"}.get(h["encoding"], h["encoding"])] += 1
                want = full_chain(h["w"], h["h"])
                if h["levels"] <= 1:
                    none.append((path, h["w"], h["h"]))
                elif h["levels"] < want:
                    short.append((path, h["w"], h["h"], h["levels"], want))
                if max(h["w"], h["h"]) < 256:
                    small.append((path, h["w"], h["h"]))
            print("\n%s: %d files, %d missing" % (label, len(group), len(missing)))
            print("  largest side:", dict(sorted(sizes.items())))
            print("  formats:", dict(formats))
            print("  no mips at all: %d  %s" % (len(none), none[:12]))
            print("  chain cut short: %d  %s" % (len(short), short[:12]))
            print("  under 256: %d" % len(small))
            if missing:
                print("  missing:", missing[:20])
    finally:
        chain.close()


if __name__ == "__main__":
    main()

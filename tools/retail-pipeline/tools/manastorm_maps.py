"""Ascension's own maps (main's decision, MANASTORM_PROGRESS.md 2026-11-07 21:25: 821, 908 and 1760-1806 come across whole), measured
offline for the pack, our client and the server's extractors (S3 review finding 4).

  python -I pipeline/tools/manastorm_maps.py     writes docs/manastorm/data/maps_own.tsv, maps_minimap.tsv, maps_coordinates.tsv

maps_own.tsv          each map: its Map.dbc row, its WDT (flags, tiles, a map object of its own), its tiles in the CoA client, the files
                      and bytes the walk gives it (assets_files.tsv, roots), whether our client's archives hold anything under its folder,
                      and whether a Manastorm row names it or only main's range does;
maps_minimap.tsv      each map's minimap names in Ascension's Textures\\Minimap\\md5translate.trs against ours: our client reads one such
                      table (client/WoW/Source/Ui/MinimapFrame.cpp:1154, MapLowDetail.cpp:486), so what an appendix read must add;
maps_coordinates.tsv  each map's tiles against the same tile of our client's continents (Azeroth 0, Kalimdor 1, Expansion01 530,
                      Northrend 571): a 3.3.5 tile's index fixes its world rectangle (533.33 yards a side, from 32 * 533.33 at tile 0), so a
                      map whose terrain equals a continent's at the same tiles stands at that continent's world coordinates -- a start
                      teleport of the zone carries over as it is. Compared: every chunk's base position (MCNK +0x68) and its 145 heights
                      (MCVT), and the chunks' area IDs (MCNK +0x34).
"""
import collections
import csv
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
DATA = os.path.join(REPO, "docs", "manastorm", "data")
FULL = os.path.join(paths.ROOT, "work", "manastorm", "out")
BSL = "\\"
CONTINENTS = ((0, "Azeroth"), (1, "Kalimdor"), (530, "Expansion01"), (571, "Northrend"))


def tsv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write(name, cols, rows):
    with open(os.path.join(DATA, name), "w", encoding="utf-8", newline="\n") as f:
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ") for c in cols) + "\n")


def chunks(data):
    """token -> [(offset of data, size)] of a chunked file."""
    out, i = collections.defaultdict(list), 0
    while i + 8 <= len(data):
        tok = data[i:i + 4][::-1].decode("latin-1")
        size = struct.unpack_from("<I", data, i + 4)[0]
        out[tok].append((i + 8, size))
        i += 8 + size
    return out


def wdt_info(data):
    c = chunks(data)
    flags = struct.unpack_from("<I", data, c["MPHD"][0][0])[0] if c.get("MPHD") else None
    tiles = []
    if c.get("MAIN"):
        at = c["MAIN"][0][0]
        for y in range(64):
            for x in range(64):
                if struct.unpack_from("<I", data, at + 8 * (64 * y + x))[0] & 1:
                    tiles.append((x, y))
    return flags, tiles, bool(c.get("MODF"))


def tile_terrain(data):
    """256 (base position, heights, area) of a 3.3.5 ADT, by MCIN."""
    if not data or data[12:16][::-1] != b"MHDR":
        return None
    mcin = 20 + struct.unpack_from("<I", data, 24)[0] + 8
    out = []
    for c in range(256):
        off = struct.unpack_from("<I", data, mcin + 16 * c)[0]
        h = off + 8
        area = struct.unpack_from("<I", data, h + 0x34)[0]
        pos = struct.unpack_from("<3f", data, h + 0x68)
        ofs_h = struct.unpack_from("<I", data, h + 0x14)[0]
        heights = struct.unpack_from("<145f", data, off + ofs_h + 8) if ofs_h else ()
        out.append((pos, heights, area))
    return out


def liquids(data):
    """The LiquidType IDs a 3.3.5 ADT's MH2O names (each chunk's instances: u16 type at +0 of each 24-byte instance)."""
    out = set()
    if not data or data[12:16][::-1] != b"MHDR":
        return out
    off = struct.unpack_from("<I", data, 20 + 4 * 10)[0]
    if not off:
        return out
    base = 20 + off + 8
    for c in range(256):
        ofs_inst, layers, _ = struct.unpack_from("<3I", data, base + 12 * c)
        for k in range(layers):
            at = base + ofs_inst + 24 * k
            if at + 2 <= len(data):
                out.add(struct.unpack_from("<H", data, at)[0])
    return out


def compare(a, b):
    """(max |base position difference|, mean |absolute height difference|) over the 256 chunks."""
    dp, dh, n = 0.0, 0.0, 0
    for (pa, ha, _), (pb, hb, _) in zip(a, b):
        dp = max(dp, max(abs(x - y) for x, y in zip(pa, pb)))
        for x, y in zip(ha, hb):
            dh += abs((x + pa[2]) - (y + pb[2]))
            n += 1
    return dp, dh / max(n, 1)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    coa, ours = mc.chain("coa"), mc.chain("ours")
    cmap, omap = mc.dbc("coa", "Map"), mc.dbc("ours", "Map")
    our_ids = set(omap.ids())
    our_liquids = set(mc.dbc("ours", "LiquidType").ids())
    coa_liquid = mc.dbc("coa", "LiquidType")
    seeds = [r for r in tsv(os.path.join(DATA, "assets_seeds.tsv")) if r["kind"] == "map" and r["own"] == "1" and int(r["id"]) not in our_ids]
    full = tsv(os.path.join(FULL, "assets_files.tsv")) if os.path.exists(os.path.join(FULL, "assets_files.tsv")) else tsv(os.path.join(DATA, "assets_files.tsv"))
    missing = tsv(os.path.join(DATA, "assets_missing.tsv"))
    ours_where = ours.where()
    ours_dirs = collections.Counter(k.split(BSL)[2] for k in ours_where if k.startswith("world\\maps\\") and k.count(BSL) >= 3)
    by_map_files, by_map_bytes = collections.Counter(), collections.Counter()
    only_files, only_bytes = collections.Counter(), collections.Counter()
    for r in full:
        if r["own"] != "1":
            continue
        ids = {int(t[4:]) for t in r.get("roots", "").split(",") if t.startswith("map:") and t[4:].isdigit()}
        mine = {i for i in ids if i not in our_ids}
        for i in mine:
            by_map_files[i] += 1
            by_map_bytes[i] += int(r["size"] or 0)
        if len(mine) == 1 and mine == ids:
            only_files[next(iter(mine))] += 1
            only_bytes[next(iter(mine))] += int(r["size"] or 0)
    maps_rows, mini_rows, coord_rows = [], [], []
    # minimaps: Ascension's table and ours, by section
    def trs(chain):
        out, cur = collections.defaultdict(dict), None
        for line in (chain.read("Textures\\Minimap\\md5translate.trs") or b"").decode("latin-1").splitlines():
            if line.startswith("dir:"):
                cur = line[4:].strip().lower()
            elif "\t" in line and cur:
                plain, hashed = line.split("\t", 1)
                out[cur][plain.strip().lower()] = hashed.strip()
        return out
    a_trs, o_trs = trs(coa), trs(ours)
    stock_tiles = {}
    for mid, d in CONTINENTS:
        w = ours.read("World\\Maps\\%s\\%s.wdt" % (d, d))
        stock_tiles[mid] = set(wdt_info(w)[1]) if w else set()
    done_dirs = {}
    for s in sorted(seeds, key=lambda r: int(r["id"])):
        mid = int(s["id"])
        i = cmap.row(mid)
        d = cmap.str(i, 1)
        named = "Manastorm row" if any(not x.strip().startswith("main 21:25") for x in s["sources"].split(" | ")) else "main's range only"
        w = coa.read("World\\Maps\\%s\\%s.wdt" % (d, d))
        flags, tiles, wmo_only = wdt_info(w) if w else (None, [], False)
        present = [t for t in tiles if ("world\\maps\\%s\\%s_%d_%d.adt" % (d, d, t[0], t[1])).lower() in coa.where()]
        miss = sum(1 for m in missing if (" > map %d " % mid) in m["referenced_by"] + " " and m["reference"].lower().endswith(".adt"))
        liq = set()
        for t in present:
            liq |= liquids(coa.read("World\\Maps\\%s\\%s_%d_%d.adt" % (d, d, t[0], t[1])))
        absent_liq = sorted(x for x in liq if x not in our_liquids)
        maps_rows.append({"liquid_types": ",".join(map(str, sorted(liq))),
                          "liquid_types_ours_lacks": ",".join("%d%s" % (x, " (%s)" % coa_liquid.str(coa_liquid.row(x), 1) if coa_liquid.row(x) is not None else " (in neither table)")
                                                              for x in absent_liq) or "none",
                          "map": mid, "directory": d, "name": cmap.str(i, 5), "instance_type": cmap.u32(i, 2), "named_by": named,
                          "wdt": "yes" if w else "NO (the map cannot load)", "mphd_flags": "0x%x" % flags if flags is not None else "",
                          "wdt_tiles": len(tiles), "tiles_in_coa": len(present), "tiles_missing": len(tiles) - len(present),
                          "map_object_only": "yes" if wmo_only and not tiles else "no",
                          "files": by_map_files[mid], "bytes": by_map_bytes[mid], "files_only_this_map": only_files[mid], "bytes_only_this_map": only_bytes[mid],
                          "our_client_has_folder": ("%d files under World\\Maps\\%s" % (ours_dirs[d.lower()], d)) if ours_dirs.get(d.lower()) else "no",
                          "shares_folder_with": ",".join(str(x) for x in sorted(cmap.u32(j, 0) for j in range(cmap.count)
                                                                                if cmap.str(j, 1).lower() == d.lower() and cmap.u32(j, 0) != mid))})
        a = a_trs.get(d.lower(), {})
        o = o_trs.get(d.lower(), {})
        add = {k: v for k, v in a.items() if k not in o}
        differ = {k: v for k, v in a.items() if k in o and o[k] != v}
        have = sum(1 for v in a.values() if ("textures\\minimap\\" + v).lower() in coa.where())
        if d.lower() not in done_dirs:
            mini_rows.append({"directory": d, "maps": mid, "ascension_entries": len(a), "our_entries": len(o), "entries_to_add": len(add),
                              "entries_naming_another_file": len(differ), "hashed_files_in_coa": have,
                              "first_to_add": ";".join("%s=%s" % kv for kv in sorted(add.items())[:3])})
            done_dirs[d.lower()] = mini_rows[-1]
        else:
            done_dirs[d.lower()]["maps"] = "%s,%d" % (done_dirs[d.lower()]["maps"], mid)
        # coordinates: the same tiles of each continent
        best = None
        for cid, cd in CONTINENTS:
            common = [t for t in present if t in stock_tiles[cid]]
            if not common:
                continue
            same, n, dps, dhs, areas = 0, 0, [], [], collections.Counter()
            for t in common:
                ta = tile_terrain(coa.read("World\\Maps\\%s\\%s_%d_%d.adt" % (d, d, t[0], t[1])))
                tb = tile_terrain(ours.read("World\\Maps\\%s\\%s_%d_%d.adt" % (cd, cd, t[0], t[1])))
                if not ta or not tb:
                    continue
                n += 1
                dp, dh = compare(ta, tb)
                dps.append(dp)
                dhs.append(dh)
                if dp < 0.01 and dh < 0.5:
                    same += 1
                areas.update(c[2] for c in ta)
            if n and (best is None or same > best["tiles_equal"] or (same == best["tiles_equal"] and n > best["tiles_compared"])):
                best = {"map": mid, "directory": d, "continent": "%d %s" % (cid, cd), "tiles": len(present), "tiles_on_continent": len(common),
                        "tiles_compared": n, "tiles_equal": same, "max_base_offset": "%.3f" % max(dps), "mean_height_diff": "%.3f" % (sum(dhs) / n),
                        "area_ids": ",".join("%d" % a_ for a_, _ in areas.most_common(4))}
        if best is None:
            ta = None
            for t in present[:1]:
                ta = tile_terrain(coa.read("World\\Maps\\%s\\%s_%d_%d.adt" % (d, d, t[0], t[1])))
            best = {"map": mid, "directory": d, "continent": "none: no tile of it is a tile of a continent", "tiles": len(present),
                    "tiles_on_continent": 0, "tiles_compared": 0, "tiles_equal": 0, "max_base_offset": "", "mean_height_diff": "",
                    "area_ids": ",".join(sorted({"%d" % c[2] for c in ta})[:4]) if ta else ""}
        if best["tiles_compared"]:
            frac = best["tiles_equal"] / best["tiles_compared"]
            best["verdict"] = ("same world coordinates as %s: %d of %d tiles equal (the zone's own positions and heights): a start teleport "
                               "of the zone carries over" % (best["continent"], best["tiles_equal"], best["tiles_compared"])) if frac >= 0.5 else (
                               "terrain of its own (%d of %d tiles equal %s's at the same index): a tile's index fixes its x and y on any "
                               "map, its heights are its own, so a teleport takes its z from this map" % (
                                   best["tiles_equal"], best["tiles_compared"], best["continent"]))
        else:
            best["verdict"] = "a map of its own: its tiles are none of a continent's, so its coordinates come from its own spawns or teleports"
        coord_rows.append(best)
    write("maps_own.tsv", ["map", "directory", "name", "instance_type", "named_by", "wdt", "mphd_flags", "wdt_tiles", "tiles_in_coa",
                           "tiles_missing", "map_object_only", "files", "bytes", "files_only_this_map", "bytes_only_this_map",
                           "our_client_has_folder", "shares_folder_with", "liquid_types", "liquid_types_ours_lacks"], maps_rows)
    write("maps_minimap.tsv", ["directory", "maps", "ascension_entries", "our_entries", "entries_to_add", "entries_naming_another_file",
                               "hashed_files_in_coa", "first_to_add"], mini_rows)
    write("maps_coordinates.tsv", ["map", "directory", "continent", "tiles", "tiles_on_continent", "tiles_compared", "tiles_equal",
                                   "max_base_offset", "mean_height_diff", "area_ids", "verdict"], coord_rows)
    print("maps %d (%d named by a Manastorm row); tiles %d in the CoA client, %d missing; minimap entries to add %d (%d naming another file)" % (
        len(maps_rows), sum(1 for r in maps_rows if r["named_by"] == "Manastorm row"), sum(r["tiles_in_coa"] for r in maps_rows),
        sum(r["tiles_missing"] for r in maps_rows), sum(r["entries_to_add"] for r in mini_rows), sum(r["entries_naming_another_file"] for r in mini_rows)))
    for r in coord_rows:
        print("%5s %-22s %s" % (r["map"], r["directory"], r["verdict"][:120]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

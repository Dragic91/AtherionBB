"""What Blizzard itself put where our files stand: every stock placement against retail's own tile of the same place, by its unique id and by its place. The book's best evidence: a pair here is Blizzard's own choice of a later file for an old one, not a fit of ours.

  python -I pipeline/tools/world_pairs.py walk       retail's _obj0 of every stock tile: s42/pairs.pkl on E
  python -I pipeline/tools/world_pairs.py show [regex]   the pairs, most placed first
"""
import os
import pickle
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world_art as art  # noqa: E402
from world_art import world, load, save  # noqa: E402
import retail_cdn  # noqa: E402

NEAR = 1.0      # yards: a retail placement this near a stock one, of another file, stands in its place


def listfile():
    by_name, by_id = {}, {}
    with open(os.path.join(retail_cdn.WORK, "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fid, _, path = line.rstrip("\n").partition(";")
            p = path.lower()
            if p.endswith("_obj0.adt"):
                by_name[p] = int(fid)
            if p.endswith(".m2"):
                by_id[int(fid)] = p
    return by_name, by_id


def obj0(data):
    """Doodads of a retail _obj0: (fid or name, uid, pos, rot, scale, flags); bounded by the chunk's size."""
    out = []
    mmdx, mmid = {}, ()
    for tag, at, size in world.map_chunks(data):
        if tag == "MMDX":
            mmdx = world.strings(data[at:at + size])
        elif tag == "MMID":
            mmid = struct.unpack_from("<%dI" % (size // 4), data, at)
        elif tag == "MDDF":
            for i in range(size // 36):
                name, uid = struct.unpack_from("<II", data, at + i * 36)
                pos = struct.unpack_from("<3f", data, at + i * 36 + 8)
                rot = struct.unpack_from("<3f", data, at + i * 36 + 20)
                scale, flags = struct.unpack_from("<HH", data, at + i * 36 + 32)
                if flags & 0x40:
                    out.append((name, uid, pos, rot, scale))
                else:
                    text = mmdx.get(mmid[name], "") if name < len(mmid) else ""
                    out.append((world.model_name(text), uid, pos, rot, scale))
    return out


def cmd_walk():
    t0 = time.time()
    files = world._worker_files()
    maps = {"Azeroth": 0, "Kalimdor": 1, "Expansion01": 530, "Northrend": 571}
    by_name, by_id = listfile()
    tiles = []
    for directory in maps:
        wdt = files.read_stock(world.norm("World\\Maps\\%s\\%s.wdt" % (directory, directory)))
        for tag, at, size in world.map_chunks(wdt):
            if tag == "MAIN":
                for i in range(size // 8):
                    if struct.unpack_from("<I", wdt, at + i * 8)[0] & 1:
                        tiles.append((directory, i % 64, i // 64))
    wanted = {}
    for d, x, y in tiles:
        fid = by_name.get("world/maps/%s/%s_%d_%d_obj0.adt" % (d.lower(), d.lower(), x, y))
        if fid:
            wanted[(d, x, y)] = fid
    print("%d stock tiles, %d with a retail _obj0 in the listfile" % (len(tiles), len(wanted)), flush=True)
    failed = retail_cdn.fetch(sorted(wanted.values()))
    print("fetched, %d refused, %.0f s" % (len(failed), time.time() - t0), flush=True)
    pairs = {}      # (old name, new fid or name) -> {"same_id": n, "near": n, "ratio": sum, "zones": {}}
    additions = {}  # new -> count: retail placements with no stock id, on the tile
    same_file = kept_id = lost_id = 0
    for key, fid in sorted(wanted.items()):
        q = retail_cdn.path(fid)
        d, x, y = key
        name = world.norm("World\\Maps\\%s\\%s_%d_%d.adt" % (d, d, x, y))
        stock_data = files.read_stock(name) or files.read_reforged(name)
        if not stock_data or not os.path.exists(q):
            continue
        stock = world.adt_read(stock_data)
        names = stock["model_names"]
        with open(q, "rb") as f:
            retail = obj0(f.read())
        by_uid = {r[1]: r for r in retail}
        cells = {}
        for r in retail:
            cells.setdefault((int(r[2][0] / 4), int(r[2][2] / 4)), []).append(r)
        used = set()
        for rec in stock["mddf"]:
            n = world.model_name(names[rec[0]]) if rec[0] < len(names) else ""
            if not n:
                continue
            match = by_uid.get(rec[1])
            how = "same_id"
            if match is None or (abs(match[2][0] - rec[2][0]) > NEAR or abs(match[2][2] - rec[2][2]) > NEAR):
                match = None
                how = "near"
                cx, cy = int(rec[2][0] / 4), int(rec[2][2] / 4)
                best = NEAR * NEAR
                for ax in (cx - 1, cx, cx + 1):
                    for ay in (cy - 1, cy, cy + 1):
                        for r in cells.get((ax, ay), ()):
                            dist = (r[2][0] - rec[2][0]) ** 2 + (r[2][2] - rec[2][2]) ** 2
                            if dist <= best:
                                best = dist
                                match = r
            if match is None:
                lost_id += 1
                continue
            used.add(match[1])
            new = match[0]
            new_name = by_id.get(new, new) if isinstance(new, int) else new.replace("\\", "/")
            if new_name == n.replace("\\", "/"):
                same_file += 1
                continue
            row = pairs.setdefault((n, new_name), {"same_id": 0, "near": 0, "ratio": 0.0, "areas": {}})
            row[how] += 1
            row["ratio"] += (match[4] / 1024.0) / max(rec[4] / 1024.0, 0.001)
            cx = min(15, max(0, int((rec[2][0] / 533.33333 - x) * 16)))
            cy = min(15, max(0, int((rec[2][2] / 533.33333 - y) * 16)))
            a = stock["areas"].get((cx, cy), 0)
            row["areas"][a] = row["areas"].get(a, 0) + 1
            kept_id += 1
        for r in retail:
            if r[1] not in used:
                new_name = by_id.get(r[0], r[0]) if isinstance(r[0], int) else r[0].replace("\\", "/")
                additions[new_name] = additions.get(new_name, 0) + 1
    save("s42/pairs.pkl", {"pairs": pairs, "additions": additions})
    print("the same file %d; another file in its place %d; no retail placement there %d; %d pairs; %.0f s" % (same_file, kept_id, lost_id, len(pairs), time.time() - t0))


def cmd_show(rx=".", top="120"):
    d = load("s42/pairs.pkl")
    rx = re.compile(rx)
    rows = sorted(d["pairs"].items(), key=lambda kv: -(kv[1]["same_id"] + kv[1]["near"]))
    shown = 0
    for (o, n), r in rows:
        if rx.search(o) or rx.search(n):
            c = r["same_id"] + r["near"]
            print("%6d %6d %.2f %s -> %s" % (r["same_id"], r["near"], r["ratio"] / max(c, 1), o.rsplit("\\", 1)[-1], n))
            shown += 1
            if shown >= int(top):
                break
    print(sum(1 for _ in rows), "pairs")


COMMANDS = {"walk": cmd_walk, "show": cmd_show}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(1)
    sys.exit(COMMANDS[sys.argv[1]](*sys.argv[2:]) or 0)

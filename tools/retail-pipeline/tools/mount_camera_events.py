"""The mounts whose model holds the camera event $CMA, read from the client's archives and retail's tables.

  python tools/mount_camera_events.py [out.md]

Prints the counts, and writes the list as a Markdown section. The event's z by the display's scale is where 3.3.5's
CGCamera::UpdateMountHeightOrOffset put the eye: docs/verification/MOUNT_EYE.md.
"""
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_items  # noqa: E402
from retail_db2 import Tables  # noqa: E402

FLOOR = 0.8333
NEAR = 0.2


def main(out):
    archives = retail_items.client_archives()
    tables = Tables()

    def read(name):
        for a in archives:
            d = a.read(name)
            if d is not None:
                return d
        return None

    def parse(fid):
        d = read("FileData\\%d.m2" % fid)
        if d is None:
            return None
        md = d
        if d[:4] == b"MD21":
            md = d[8:8 + struct.unpack_from("<I", d, 4)[0]]
        na, oa = struct.unpack_from("<II", md, 0xF0)
        ne, oe = struct.unpack_from("<II", md, 0x100)
        seat = None
        for k in range(na):
            o = oa + k * 40
            if o + 20 <= len(md) and struct.unpack_from("<I", md, o)[0] == 0:
                seat = struct.unpack_from("<3f", md, o + 8)
                break
        for k in range(ne):
            o = oe + k * 36
            if o + 36 <= len(md) and md[o:o + 4] == b"$CMA":
                return struct.unpack_from("<3f", md, o + 12), seat
        return None, seat

    displays = collections.defaultdict(list)
    for row in tables["MountXDisplay"]:
        displays[row["MountID"]].append(row)
    caps = {row["ID"]: row for row in tables["MountCapability"]}
    flies = collections.defaultdict(bool)
    for row in tables["MountTypeXCapability"]:
        cap = caps.get(row["MountCapabilityID"])
        if cap and cap["Flags"] & 2:
            flies[row["MountTypeID"]] = True

    rows = []
    cache = {}
    for mount in sorted(tables["Mount"], key=lambda r: r["ID"]):
        shown = sorted(displays.get(mount["ID"], []), key=lambda r: (r["PlayerConditionID"] != 0, r["ID"]))
        display = tables["CreatureDisplayInfo"].get(shown[0]["CreatureDisplayInfoID"]) if shown else None
        model = tables["CreatureModelData"].get(display["ModelID"]) if display else None
        if not model or not model["FileDataID"]:
            continue
        fid = model["FileDataID"]
        if fid not in cache:
            cache[fid] = parse(fid)
        found = cache[fid]
        if not found or not found[0] or not flies[mount["MountTypeID"]] or mount["MountFlyRideHeight"]:
            continue
        event, seat = found
        scale = display["CreatureModelScale"] or 1.0
        rows.append((event[2] * scale, mount["ID"], mount["Name_lang"], fid, scale, event[0] * scale, seat[2] * scale if seat else None))

    rows.sort()
    low = [r for r in rows if r[0] < FLOOR]
    print("flying mounts with $CMA and no MountFlyRideHeight, in the client:", len(rows))
    print("under the floor", FLOOR, ":", len(low), "; under the near plane", NEAR, ":", sum(1 for r in rows if r[0] < NEAR), "; negative:", sum(1 for r in rows if r[0] < 0))

    if out:
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write("| Eye (yd) | Ahead (yd) | Seat (yd) | Mount | Id | Model |\n|---|---|---|---|---|---|\n")
            for z, mid, name, fid, scale, x, seat in rows:
                f.write("| %.2f | %.2f | %s | %s | %d | %d |\n" % (z, x, "%.2f" % seat if seat is not None else "none", name, mid, fid))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

"""Every lamp-like model in the client's archives and retail's own file of the same path: the point lights each holds, as the engine reads them.

  python -I pipeline/tools/lamp_lights_survey.py [--fetch]     (--fetch asks the CDN for retail's files not yet cached)

Stream LR5, the owner's "the lighting from torches and other stuff is so strong". Retail's rule (0x1010ACE80, 0x101465F00, 0x1014674E0): a model's enabled point light goes into the
light buffer as colour x intensity with its own start and end. So this prints what retail lights a lamp with, against what we have. Per lamp a line, and the medians.
"""
import csv
import os
import statistics
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retail_cdn  # noqa: E402
import retail_items  # noqa: E402
from paths import WORKSPACE  # noqa: E402

KEYS = ("TORCH", "LAMP", "LANTERN", "CANDLE", "SCONCE", "CHANDELIER", "BRAZIER", "CAMPFIRE", "BONFIRE", "STREETLIGHT", "LIGHTPOST", "CANDELABRA", "FIREPIT", "FIREPLACE")


def track_first(data, base, off, count_values):
    """An M2Track's first key of the first sequence that has one; off points at its interpolation word."""
    n_seq, o_seq = struct.unpack_from("<II", data, base + off + 12)
    for i in range(min(n_seq, 64)):
        n, o = struct.unpack_from("<II", data, base + o_seq + i * 8)
        if n:
            return struct.unpack_from("<%df" % count_values, data, base + o)
    return None


def lights(raw):
    """Point lights of an M2, chunked (MD21) or not."""
    base = 0
    if raw[:4] == b"MD21":
        base = 8
    elif raw[:4] != b"MD20":
        pos = 0
        while pos + 8 <= len(raw):
            tag, size = struct.unpack_from("<4sI", raw, pos)
            if tag == b"MD21":
                base = pos + 8
                break
            pos += 8 + size
        else:
            return None
    n, o = struct.unpack_from("<II", raw, base + 0x108)
    out = []
    for i in range(n):
        at = o + i * 0x9C
        kind = struct.unpack_from("<H", raw, base + at)[0]
        colour = track_first(raw, base, at + 0x10 + 40, 3)
        intensity = track_first(raw, base, at + 0x10 + 60, 1)
        start = track_first(raw, base, at + 0x10 + 80, 1)
        end = track_first(raw, base, at + 0x10 + 100, 1)
        out.append((kind, colour, intensity[0] if intensity else None, start[0] if start else None, end[0] if end else None))
    return out


def close(a, b):
    """Two lights the same, by the values read."""
    if not (a[1] and b[1]) or None in (a[2], a[3], a[4], b[2], b[3], b[4]):
        return False
    return all(abs(x - y) < 0.01 for x, y in zip(a[1], b[1])) and abs(a[2] - b[2]) < 0.01 and abs(a[3] - b[3]) < 0.05 and abs(a[4] - b[4]) < 0.05


def main():
    fetch = "--fetch" in sys.argv
    with open(os.path.join(WORKSPACE, "retail", "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        ids = {row[1].lower(): int(row[0]) for row in csv.reader(f, delimiter=";") if len(row) >= 2 and row[1].lower().endswith(".m2")}
    archives = retail_items.client_archives()
    seen = set()
    paths = []
    for a in archives:
        for name in a.names("*.m2"):
            low = name.lower().replace("\\", "/")
            stem = os.path.basename(low).upper()
            if low in seen or not any(k in stem for k in KEYS) or "creature/" in low or "item/" in low or "spells/" in low:
                continue
            seen.add(low)
            paths.append((low, name, a))
    print("%d lamp-like models" % len(paths))
    ours_points = retail_points = both = missing = retail_with = ours_with = 0
    same_over = same_count = over_count = 0
    ours_rows = []
    retail_rows = []
    missing_ids = []
    for low, name, a in sorted(paths):
        raw = a.read(name)
        ours = lights(raw) if raw else None
        ours_p = [x for x in (ours or []) if x[0] == 1]
        fid = ids.get(low)
        file_path = retail_cdn.path(fid) if fid else None
        theirs_p = None
        if fid and (os.path.exists(file_path) or fetch):
            try:
                data = retail_cdn.read(fid) if fetch else open(file_path, "rb").read()
                got = lights(data)
                theirs_p = [x for x in (got or []) if x[0] == 1] if got is not None else None
            except Exception as e:
                print("  %s: %s" % (low, e))
        elif fid:
            missing_ids.append(fid)
        if theirs_p is None:
            missing += 1
        else:
            both += 1
            retail_points += len(theirs_p)
            retail_with += 1 if theirs_p else 0
            for t in theirs_p:
                retail_rows.append((low,) + t)
        for o in ours_p:
            over = o[1] and o[2] is not None and o[3] is not None and o[4] is not None and o[4] > 0 and (max(o[1]) * o[2] > 1.18 or o[3] > 5.33 or o[4] > 8.81)
            if o[1] and o[2] is not None and o[3] is not None and o[4]:
                ours_rows.append((low,) + o[1:] + (over,))
            same = theirs_p is not None and any(close(o, t) for t in theirs_p)
            same_over += 1 if over and same else 0
            same_count += 1 if same else 0
            over_count += 1 if over else 0
        ours_points += len(ours_p)
        ours_with += 1 if ours_p else 0
        fmt = lambda rows: " ".join("[%s x%s %s..%s]" % (tuple(round(v, 2) for v in r[1]) if r[1] else None, None if r[2] is None else round(r[2], 2), None if r[3] is None else round(r[3], 1), None if r[4] is None else round(r[4], 1)) for rows_ in [rows] for r in rows_)
        print("%s | ours %d %s | retail %s %s" % (low, len(ours_p), fmt(ours_p), "?" if theirs_p is None else len(theirs_p), fmt(theirs_p or [])))
    print("ours: %d models hold a point light, %d lights. retail: of %d files read, %d hold one, %d lights; %d not read (%d by id not cached)" % (ours_with, ours_points, both, retail_with, retail_points, missing, len(missing_ids)))
    print("the ceiling in M2Model.cpp (1.18, start 5.33, end 8.81): of our lights %d are over it, %d equal retail's file, of those %d over it (must be 0)" % (over_count, same_count, same_over))
    good = [r for r in retail_rows if r[2] and r[3] is not None and r[5] is not None and r[5] > 0]
    if good:
        strength = [max(r[2]) * r[3] for r in good]
        ends = [r[5] for r in good]
        starts = [r[4] for r in good if r[4] is not None]
        print("retail's lights with an end: %d; colour x intensity median %.2f (min %.2f, max %.2f); end median %.1f (min %.1f, max %.1f); start median %.1f" % (len(good), statistics.median(strength), min(strength), max(strength), statistics.median(ends), min(ends), max(ends), statistics.median(starts)))
    strength_table(retail_rows, ours_rows)


def buffer_at(colour, intensity, start, end, d):
    """What retail's falloff leaves in the buffer at d yards, the brightest channel: ((1 - saturate((d - start) / (end - start))) * colour)^2, lightbufferomni."""
    t = max(0.0, min(1.0, (d - start) / max(end - start, 1e-5)))
    return ((1.0 - t) * max(colour) * intensity) ** 2


def placed():
    """Retail's own placed lights: azeroth_lgt.wdt and kalimdor_lgt.wdt, MPL3 (0x10135b1c0)."""
    rows = []
    for fid in (1100798, 1100658):
        d = retail_cdn.read(fid)
        pos = 0
        while pos + 8 <= len(d):
            tag, size = struct.unpack_from("<4sI", d, pos)
            if tag[::-1] == b"MPL3":
                for i in range(size // 56):
                    at = pos + 8 + i * 56
                    colour = struct.unpack_from("<I", d, at + 4)[0]
                    x, y, z, start, end, intensity = struct.unpack_from("<6f", d, at + 8)
                    rows.append((((colour >> 16) & 255) / 255.0, ((colour >> 8) & 255) / 255.0, (colour & 255) / 255.0, start, end, intensity))
            pos += 8 + size
    return rows


def strength_table(retail_rows, ours_rows):
    """Reforged's real rows, as they stand and after the ceiling, inside retail's range at 3 and 6 yards or not."""
    rows = placed()

    def quantiles(values):
        values = sorted(values)
        return values[len(values) // 10], values[len(values) // 2], values[len(values) * 9 // 10], values[-1]

    for d in (3.0, 6.0):
        place = quantiles([buffer_at(r[:3], r[5], r[3], r[4], d) for r in rows])
        files = quantiles([buffer_at(r[2], r[3], r[4], r[5], d) for r in retail_rows if r[2] and r[3] is not None and r[4] is not None and r[5]])
        raw = quantiles([buffer_at(r[1], r[2], r[3], r[4], d) for r in ours_rows])
        after = []
        for r in ours_rows:
            if r[5]:
                colour = tuple(c * r[2] / max(max(r[1]) * r[2], 1.0) for c in r[1])
                after.append(buffer_at(colour, 1.0, 0.0, 10.0, d))
            else:
                after.append(buffer_at(r[1], r[2], r[3], r[4], d))
        done = quantiles(after)
        print("at %.0f yards, the brightest channel, p10 p50 p90 max:" % d)
        print("  retail's %d placed lights %.2f %.2f %.2f %.2f" % ((len(rows),) + place))
        print("  retail's lamp files      %.2f %.2f %.2f %.2f" % files)
        print("  ours as authored         %.2f %.2f %.2f %.2f" % raw)
        print("  ours after the ceiling   %.2f %.2f %.2f %.2f; over retail's placed p90: %d of %d" % (done + (sum(1 for a in after if a > place[2]), len(after))))


if __name__ == "__main__":
    main()

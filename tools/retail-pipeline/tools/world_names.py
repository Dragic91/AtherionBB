"""Every texture name in the world's models and map objects, as the client would read it: what no file can answer.

  python -I pipeline/tools/world_names.py [--all] [--show model]

Each .m2 and .wmo in the game's archives, by the file the client reads (the first archive holding it). Default: under world\\ only; --all: every .m2 and .wmo. A name is bad where the file TextureCreate would open for it is in no archive, or where it is no name: The kind Reforged's aszharapvp_walls_03.m2 showed, a name pointing at offset 0 and so reading the file's own magic "MD20", is one of these.
A texture of a replaceable type names nothing the client opens, and a chunked retail model (MD21 with TXID) names by FileDataID: both are counted apart, not as bad. Each bad row says whether a batch of the model's first view draws it: an unused row shows nothing.
--show prints one model's table. Headers only in memory, below normal priority, one file at a time.
"""
import collections
import ctypes
import os
import struct
import sys

PRINTABLE = set(range(32, 127))


def resolved(raw):
    """The file TextureCreate opens for this C string: what lies before its last dot, .blp after it; no dot, .blp added (Texture.cpp, OsPathFindExtensionWithDot, TextureLoadBlpMips). None: bytes no path holds."""
    # the dot is the last one, and what follows it is overwritten by .blp: junk after the extension does no harm
    text = raw
    dot = text.rfind(b".")
    head = text[:dot] if dot >= 0 else text
    if not head or any(b not in PRINTABLE for b in head):
        return None
    name = head.decode().replace("/", "\\")
    return name.lower() + ".blp"


def used_rows(data, skin):
    """Which texture rows a batch of this view draws, through the texture lookup."""
    body, _ = m2_body(data)
    count, table = struct.unpack_from("<II", body, 0x80)
    if table + count * 2 > len(body) or len(skin) < 44 or skin[:4] != b"SKIN":
        return None
    look = struct.unpack_from("<%dH" % count, body, table)
    batches, at = struct.unpack_from("<II", skin, 36)
    rows = set()
    for i in range(batches):
        texture_count, combo = struct.unpack_from("<HH", skin, at + i * 24 + 14)
        for k in range(texture_count):
            if combo + k < count:
                rows.add(look[combo + k])
    return rows


def m2_body(data):
    """The MD20 inside (a chunked file holds it in MD21), and whether the file names textures by id."""
    if data[:4] == b"MD20":
        return data, False
    if data[:4] != b"MD21":
        return None, False
    at = 0
    body = None
    txid = False
    while at + 8 <= len(data):
        magic = data[at:at + 4]
        size = struct.unpack_from("<I", data, at + 4)[0]
        if magic == b"MD21":
            body = data[at + 8:at + 8 + size]
        elif magic == b"TXID":
            txid = True
        at += 8 + size
    return body, txid


def m2_textures(data):
    """[(index, type, flags, length, offset, raw name)]"""
    body, txid = m2_body(data)
    if body is None or len(body) < 0x58:
        return None, txid
    count, table = struct.unpack_from("<II", body, 0x50)
    out = []
    for i in range(count):
        at = table + i * 16
        if at + 16 > len(body):
            out.append((i, None, None, None, None, None))
            continue
        kind, flags, length, offset = struct.unpack_from("<IIII", body, at)
        # as the client reads it: a C string from the offset, whatever the length says
        raw = body[offset:].split(bytes(1), 1)[0] if length > 1 and offset < len(body) else None
        out.append((i, kind, flags, length, offset, raw.rstrip(b"\0\r\n ") if raw is not None else None))
    return out, txid


def wmo_names(data):
    at = 0
    while at + 8 <= len(data):
        magic = data[at:at + 4][::-1]
        size = struct.unpack_from("<I", data, at + 4)[0]
        if magic == b"MOTX":
            return [n for n in data[at + 8:at + 8 + size].split(b"\0") if n.strip(b"\0")]
        at += 8 + size
    return []


def main():
    args = sys.argv[1:]
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    sys.path.insert(0, os.environ.get("ATHERION_STORM_TOOLS", os.path.dirname(os.path.abspath(__file__))))
    import retail_items
    from water_fields import SearchOrder
    archives = retail_items.client_archives()
    chain = SearchOrder(archives)
    try:
        everything = "--all" in args
        names = {}
        for archive in archives:
            try:
                listed = archive.names("*")
            except Exception as e:
                print("no list:", e)
                continue
            for name in listed:
                low = name.lower().replace("/", "\\")
                if low.endswith((".m2", ".wmo", ".mdx")) and (everything or low.startswith("world\\")):
                    names.setdefault(low, name)
        if "--show" in args:
            want = args[args.index("--show") + 1].lower()
            for low in sorted(names):
                if want in low:
                    data = chain.read(low)
                    owner = next((getattr(a, "path", "?") for a in archives if a.has(low)), "?")
                    table, txid = m2_textures(data)
                    print(low, len(data), "bytes, from", owner, "txid", txid)
                    for row in table or []:
                        print("  ", row)
            return
        print("files", len(names), flush=True)
        known = set()
        for archive in archives:
            try:
                known.update(n.lower().replace("/", "\\") for n in archive.names("*"))
            except Exception:
                pass
        counts = collections.Counter()
        bad = []
        tally = collections.Counter()
        for low in sorted(names):
            data = chain.read(low)
            if data is None:
                counts["unreadable"] += 1
                continue
            if low.endswith(".wmo"):
                if len(data) > 12 and data[:4][::-1] == b"MVER" and data[12:16][::-1] == b"MOGP":
                    continue    # a group
                counts["wmo"] += 1
                for raw in wmo_names(data):
                    raw = raw.rstrip(b"\r\n ")
                    counts["wmo names"] += 1
                    if resolved(raw) is None or resolved(raw) not in known:
                        bad.append((low, "motx", "drawn", 0, raw[:90]))
                        tally[(low.split("\\")[0], "motx", "drawn")] += 1
                continue
            table, txid = m2_textures(data)
            if table is None:
                counts["no MD20: %s" % ("empty file" if not data else data[:4].decode("latin-1"))] += 1
                continue
            counts["m2"] += 1
            used = None
            for i, kind, flags, length, offset, raw in table:
                counts["m2 textures"] += 1
                if kind is None:
                    what = "past the file"
                elif kind != 0:
                    counts["m2 replaceable"] += 1
                    continue
                elif txid:
                    counts["m2 by id"] += 1
                    continue
                elif length <= 1:
                    what = "no name"
                elif offset == 0:
                    what = "reads the file's head"
                elif not raw:
                    what = "an empty string"
                elif resolved(raw) is None:
                    what = "not a path"
                elif resolved(raw) not in known:
                    what = "in no archive"
                else:
                    continue
                if used is None:
                    skin = chain.read(low[:-3] + "00.skin")
                    used = used_rows(data, skin) if skin else None
                state = "unknown" if used is None else ("drawn" if i in used else "unused")
                bad.append((low, what, state, i, raw[:90] if raw else raw))
                tally[(low.split("\\")[0], what, state)] += 1
        print(dict(counts))
        print("bad names: %d in %d files" % (len(bad), len({b[0] for b in bad})))
        for key, value in sorted(tally.items()):
            print("  ", key, value)
        for row in bad:
            print("  BAD", row)
    finally:
        chain.close()


if __name__ == "__main__":
    main()

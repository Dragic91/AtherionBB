"""The pack that answers what world_names.py found: every texture row a model of the game's archives draws and no file answers, and the rows that hold the file's own header as a name.

  python -I pipeline/tools/world_names_fix.py <out.MPQ>

A row is mended by what can be shown, in this order, and each choice printed with its reason:
  1. A row no batch draws, holding the file's head or an empty string: its name taken away (length 0). No file is looked for, and the row stays, so no index moves.
  2. Two names run together: the first, where it is a file.
  3. A name in no archive, whose file retail has (by the listfile's name, or by the FileDataID a name ends in): retail's file at that path. Nothing of the model changes.
  4. A drawn row with no name:
     a. one file beside the model, named by its own stem and a FileDataID: that name;
     b. retail's model of the same name with the same vertices, so the same coordinates: retail's texture of that row, at its listfile path;
     c. stock's model, whole, with its skins: stock's own names, and the realm's collision (the realm is cut from stock).
What none of these answers stays, and is listed: nothing is invented. Reads the game's archives and retail's CDN cache, writes one archive; below normal priority.
"""
import ctypes
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.environ.get("ATHERION_STORM_TOOLS", os.path.dirname(os.path.abspath(__file__))))
import world_names as wn  # noqa: E402


class Listfile:
    """The community listfile, only what is asked of it: two million rows do not fit the machine's rule for a job."""

    def __init__(self):
        import retail_cdn
        self.path = os.path.join(retail_cdn.WORK, "community-listfile.csv")
        self.names = {}
        self.ids = {}

    def load(self, names, ids):
        names = {n.lower() for n in names} - set(self.names)
        ids = set(ids) - set(self.ids)
        if not names and not ids:
            return
        with open(self.path, encoding="utf-8", errors="replace") as f:
            for line in f:
                head, _, tail = line.strip().partition(";")
                if not tail:
                    continue
                if tail.lower() in names:
                    self.names[tail.lower()] = int(head)
                if int(head) in ids:
                    self.ids[int(head)] = tail


def retail_file(fdid):
    import retail_cdn
    retail_cdn.fetch([fdid], lenient=True)
    try:
        with open(retail_cdn.path(fdid), "rb") as f:
            return f.read()
    except OSError:
        return None


def retail_model(data):
    """Vertices and TXID of a chunked retail model."""
    body, _ = wn.m2_body(data)
    at = 0
    txid = None
    while data[:4] == b"MD21" and at + 8 <= len(data):
        size = struct.unpack_from("<I", data, at + 4)[0]
        if data[at:at + 4] == b"TXID":
            txid = struct.unpack_from("<%dI" % (size // 4), data, at + 8)
        at += 8 + size
    return struct.unpack_from("<I", body, 0x3C)[0], txid


def set_row(data, row, length, offset):
    table = struct.unpack_from("<I", data, 0x54)[0]
    struct.pack_into("<II", data, table + row * 16 + 8, length, offset)


def main():
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    except (AttributeError, OSError):
        pass
    import retail_items
    import storm
    from water_fields import SearchOrder
    out_path = sys.argv[1]
    archives = retail_items.client_archives()
    # what the pack itself once mended is read as it stands in the rest
    archives = [a for a in archives if os.path.basename(a.path).lower() != os.path.basename(out_path).lower()]
    chain = SearchOrder(archives)
    known = set()
    models = {}
    for archive in archives:
        for name in archive.names("*"):
            low = name.lower().replace("/", "\\")
            known.add(low)
            if low.endswith(".m2"):
                models.setdefault(low, name)
    print("files", len(known), "models", len(models), flush=True)
    listfile = Listfile()
    files = {}
    stay = []
    counts = {}

    def note(kind, model, row, why):
        counts[kind] = counts.get(kind, 0) + 1
        print("%-12s %s row %s: %s" % (kind, model, row, why), flush=True)

    def add_retail(path, fdid):
        data = retail_file(fdid)
        if data is None or data[:4] != b"BLP2":
            return False
        key = path.replace("/", "\\").lower()
        files[key] = data
        known.add(key)
        return True

    # the walk first, the listfile after it, for the few it found
    todo = []
    for low in sorted(models):
        data = chain.read(low)
        if not data or data[:4] != b"MD20":
            continue
        table, _ = wn.m2_textures(data)
        if not table:
            continue
        for r in table:
            if r[1] == 0 and (r[3] <= 1 or r[4] == 0 or not r[5] or wn.resolved(r[5]) is None or wn.resolved(r[5]) not in known):
                todo.append(low)
                break
    print("models with a fault:", len(todo), flush=True)
    wanted = {low.replace("\\", "/") for low in todo}
    for low in todo:
        for r in wn.m2_textures(chain.read(low))[0]:
            if r[1] == 0 and r[5]:
                wanted.add(r[5].decode("latin-1").replace("\\", "/").lower())
    listfile.load(wanted, [])
    by_name = listfile.names
    for low in todo:
        data = chain.read(low)
        table, _ = wn.m2_textures(data)
        rows = [r for r in table if r[1] == 0]
        faults = []
        for i, kind, flags, length, offset, raw in rows:
            if length <= 1:
                faults.append((i, "no name", raw, length, offset))
            elif offset == 0:
                faults.append((i, "head", raw, length, offset))
            elif not raw:
                faults.append((i, "empty", raw, length, offset))
            elif wn.resolved(raw) is None or wn.resolved(raw) not in known:
                faults.append((i, "missing", raw, length, offset))
        if not faults:
            continue
        skin = chain.read(low[:-3] + "00.skin")
        used = wn.used_rows(data, skin) if skin else None
        mended = bytearray(data)
        changed = False
        back_to_stock = False
        for i, what, raw, length, offset in faults:
            drawn = used is None or i in used
            if not drawn:
                if what in ("head", "empty"):
                    set_row(mended, i, 0, 0)
                    changed = True
                    note("cleared", low, i, "%s, no batch draws it" % what)
                continue
            if what == "missing":
                text = raw.decode("latin-1")
                # two names run together
                first = text.lower().find(".blp")
                if first >= 0 and first + 4 < len(text):
                    head = text[:first + 4]
                    if head.lower().replace("/", "\\") in known:
                        mended[offset + first + 4] = 0
                        set_row(mended, i, first + 5, offset)
                        changed = True
                        note("cut", low, i, "two names run together, the first is a file: " + head)
                        continue
                path = text.replace("\\", "/").lower()
                digits = re.search(r"_(\d{5,8})\.blp$", path)
                fdid = by_name.get(path) or (int(digits.group(1)) if digits else None)
                if fdid and add_retail(path, fdid):
                    note("retail file", low, i, "%s, FileDataID %d" % (path, fdid))
                    continue
            # a drawn row with no answer yet: a file beside the model, named by its own stem and a FileDataID, as Blizzard's later exports name them; anything looser would be a guess
            stem = low.split("\\")[-1][:-3]
            folder = low[:low.rfind("\\") + 1]
            shape = re.compile(re.escape(folder + stem) + r"_\d{5,8}\.blp$")
            candidates = sorted(n for n in known if shape.match(n))
            if len(candidates) == 1:
                name = candidates[0].encode() + b"\0"
                if what == "empty" and length >= len(name):
                    mended[offset:offset + len(name)] = name
                    set_row(mended, i, len(name), offset)
                else:
                    at = len(mended)
                    mended += name
                    set_row(mended, i, len(name), at)
                changed = True
                note("named", low, i, "%s, the one file by the model's own stem" % candidates[0])
                continue
            # retail's model, the same vertices, so the same coordinates
            retail_id = by_name.get(low.replace("\\", "/"))
            rd = retail_file(retail_id) if retail_id else None
            if rd and rd[:4] == b"MD21":
                vertices, txid = retail_model(rd)
                own = struct.unpack_from("<I", data, 0x3C)[0]
                if txid and i < len(txid):
                    listfile.load([], [txid[i]])
                if vertices == own and txid and i < len(txid) and txid[i] in listfile.ids:
                    path = listfile.ids[txid[i]]
                    key = path.replace("/", "\\").lower()
                    if key in known or add_retail(path, txid[i]):
                        name = path.replace("/", "\\").encode() + b"\0"
                        at = len(mended)
                        mended += name
                        set_row(mended, i, len(name), at)
                        changed = True
                        note("retail name", low, i, "retail's model holds the same %d vertices: %s" % (vertices, path))
                        continue
            back_to_stock = True
            note("to stock?", low, i, "%s, no file shown to be its own" % what)
        if back_to_stock:
            base = next((a for a in reversed(archives) if a.has(low)), None)
            stock = base.read(low) if base else None
            stock_rows = wn.m2_textures(stock)[0] if stock else None
            whole = stock_rows is not None and all(r[1] != 0 or (r[5] and wn.resolved(r[5]) in known) for r in stock_rows)
            if whole and bytes(stock) != bytes(data) and "patch-" not in os.path.basename(base.path).lower():
                files[low] = stock
                views = struct.unpack_from("<I", stock, 0x44)[0]
                for v in range(views):
                    name = "%s%02d.skin" % (low[:-3], v)
                    if base.has(name):
                        files[name] = base.read(name)
                note("stock", low, "-", "the model whole, %d skins, from %s" % (views, os.path.basename(base.path)))
                continue
            stay.append(low)
            note("stays", low, "-", "no stock model to go back to")
        if changed and low not in files:
            files[low] = bytes(mended)
    storm.write_archive(out_path, sorted(files.items()))
    print("counts", counts)
    print("wrote", out_path, len(files), "files", sum(len(d) for d in files.values()), "bytes")
    print("stays, nothing shown to answer it:", len(stay))
    for low in stay:
        print("  ", low)
    chain.close()


if __name__ == "__main__":
    main()

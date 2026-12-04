"""A retail client's Cache/ADB/<locale>/DBCache.bin, read from a copy: which tables its hotfix records touch, and its TactKeys.

  python tools/retail_dbcache.py <copy of DBCache.bin>         -> out/retail_dbcache.md, and the keys it holds

A copy only, taken while no game client runs: this tool never opens the install. The file: "XFTH", version, build,
32-byte hash, then records of a 32-byte header {"XFTH", region, push id, unique id, table hash, record id, size, status}
and `size` bytes of row. Status 1 is a row, others carry none. A table is named by the table hash in its DB2 header.
"""
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
from paths import OUT  # noqa: E402

MAGIC = b"XFTH"
RECORD = struct.Struct("<4sIIIIIII")
HEADER_SIZE = 44


def records(data):
    """(region, push, unique, table hash, record id, status, row bytes) of each record; the walk must end on the file's end."""
    if data[:4] != MAGIC:
        raise ValueError("not a DBCache")
    p = HEADER_SIZE
    while p < len(data):
        magic, region, push, unique, table, record, size, status = RECORD.unpack_from(data, p)
        if magic != MAGIC:
            raise ValueError("record at %d: %r" % (p, magic))
        p += RECORD.size
        yield region, push, unique, table, record, status, data[p:p + size]
        p += size


def table_names():
    """{table hash: name} from each DB2's header, the pinned build's files."""
    out = {}
    for name, fdid in retail_cdn.db2_ids().items():
        path = retail_cdn.path(fdid) if os.path.exists(retail_cdn.path(fdid)) else retail_cdn.partial_path(fdid)
        if os.path.exists(path):
            with open(path, "rb") as f:
                head = f.read(retail_db2.HEADER.size)
            if len(head) == retail_db2.HEADER.size:
                out[retail_db2.HEADER.unpack_from(head, 0)[7]] = name
    return out


def main(path):
    with open(path, "rb") as f:
        data = f.read()
    version, build = struct.unpack_from("<II", data, 4)
    rows = list(records(data))
    names = table_names()
    tables = collections.Counter()
    status = collections.Counter()
    for r in rows:
        status[r[5]] += 1
        tables[(names.get(r[3], "%08X" % r[3]), r[5])] += 1
    with open(os.path.join(retail_cdn.root(), "storage", "keys.txt")) as f:
        published = {line.split()[0].upper(): line.split()[1].upper() for line in f if len(line.split()) == 2}
    lookup = {r["ID"]: bytes(r["TACTID"])[::-1].hex().upper() for r in retail_db2.Tables()["TactKeyLookup"]}
    locked = {k for k in retail_cdn.locked_quiet()}
    keys = {}
    for r in rows:
        if names.get(r[3]) == "tactkeylookup" and r[5] == 1 and len(r[6]) >= 8:
            lookup[r[4]] = r[6][:8][::-1].hex().upper()
    for r in rows:
        if names.get(r[3]) == "tactkey" and r[5] == 1 and len(r[6]) >= 16:
            keys[r[4]] = r[6][:16].hex().upper()
    lines = ["# DBCache.bin", "", "Written by `pipeline/tools/retail_dbcache.py` from a copy: version %d, build %d, %d bytes, %d records, status %s." % (
        version, build, len(data), len(rows), dict(status)), "",
        "Tables' hashes named %d of %d." % (len({r[3] for r in rows if r[3] in names}), len({r[3] for r in rows})), "",
        "## TactKey rows", ""]
    fresh = {}
    for rid, key in sorted(keys.items()):
        name = lookup.get(rid, "no lookup row")
        state = "published" if name in published else "NEW"
        wanted = " LOCKS RECORDS" if name in locked else ""
        lines.append("- record %d, %s: %s%s" % (rid, name, state, wanted))
        if name not in published and name in lookup.values():
            fresh[name] = key
    lines += ["", "## Records per table", "", "| Table | Status | Records |", "|---|---:|---:|"]
    lines += ["| %s | %d | %d |" % (t, s, n) for (t, s), n in sorted(tables.items(), key=lambda kv: -kv[1])]
    with open(os.path.join(OUT, "retail_dbcache.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:24]))
    print("keys found", len(keys), "new", len(fresh), "locking", sorted(k for k in fresh if k in locked))
    return fresh


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
    else:
        main(sys.argv[1])

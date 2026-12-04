"""Prove the client's WDC5 decoder (client/WoW/Source/DB/Retail): every table the client reads, decoded by the
very C++ Atherion.exe compiles (the AtherionDb2Check tool), compared with wago.tools' CSV export of the same build
row by row, field by field.

  python tools/retail_db2_cpp_check.py [Table ...]        (no argument: every table in retail_db2_records.TABLES)

The tool is found beside AtherionCdn.exe (ATHERION_DB2CHECK overrides). Exits 1 on any difference.
"""
import csv
import math
import os
import subprocess
import sys
import tempfile
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_db2_check  # noqa: E402
import retail_db2_records  # noqa: E402

ROOT = retail_db2_records.ROOT
TOOL = os.environ.get("ATHERION_DB2CHECK") or os.path.join(os.path.dirname(retail_cdn.TOOL), "AtherionDb2Check.exe")


def ours(table, fdid, scratch):
    retail_cdn.read(fdid, lenient=True)  # fetched once into the cache
    source = retail_cdn.path(fdid) if os.path.exists(retail_cdn.path(fdid)) else retail_cdn.partial_path(fdid)
    out = os.path.join(scratch, table + ".csv")
    run = subprocess.run([TOOL, table, source, out], capture_output=True, text=True)
    if run.returncode:
        raise SystemExit("%s: %s" % (table, (run.stderr or run.stdout).strip()))
    with open(out, encoding="utf-8", errors="surrogateescape", newline="") as f:
        return list(csv.DictReader(f)), run.stdout.strip()


def same(mine, theirs):
    try:
        return int(mine) == int(theirs)
    except ValueError:
        pass
    try:
        return math.isclose(float(mine), float(theirs), rel_tol=1e-6, abs_tol=1e-6)
    except ValueError:
        return retail_db2_check.same(mine, theirs)


def reference(table, version):
    """wago.tools' rows of the table, or where wago does not carry it, the pipeline's own reader's (retail_db2.py:
    another implementation, itself proven against wago), flattened as wago writes them."""
    try:
        with open(retail_db2_check.wago_csv(table, version), encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f)), "wago"
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
    rows = []
    for row in retail_db2.Tables()[table]:
        flat = {}
        for key, value in row.items():
            values = value if isinstance(value, list) else [value]
            for i, v in enumerate(values):
                text = v.encode("utf-8", "surrogateescape").decode("utf-8", "replace") if isinstance(v, str) else repr(v)
                flat["%s_%d" % (key, i) if isinstance(value, list) else key] = text
        rows.append(flat)
    return rows, "retail_db2.py (not on wago)"


def check(table, version, scratch):
    ids = retail_cdn.db2_ids()
    rows, note = ours(table, ids[table.lower()], scratch)
    theirs, against = reference(table, version)
    _, fields = retail_db2.layout(table, version)
    id_name = next(f.name for f in fields if f.is_id)
    mine = {int(r[id_name]): r for r in rows}
    wago = {int(r[id_name]): r for r in theirs}
    problems = []
    for rid in sorted(set(mine) ^ set(wago))[:5]:
        problems.append("row %d only in %s" % (rid, against if rid in wago else "ours"))
    if len(mine) != len(rows):
        problems.append("%d records share an id" % (len(rows) - len(mine)))
    for rid, row in wago.items():
        r = mine.get(rid)
        if r is None:
            continue
        for key, value in row.items():
            if key not in r and key.startswith("_"):
                key = key[1:]  # wago escapes a column named like a keyword (Order -> _Order)
            if key not in r:
                problems.append("column %s missing" % key)
            elif not same(r[key], value):
                problems.append("row %d %s: ours %r, wago %r" % (rid, key, r[key], value))
            if len(problems) > 20:
                break
        if len(problems) > 20:
            break
    print("%-32s %8d rows  %-9s vs %-6s %s" % (table, len(mine), "identical" if not problems else "DIFFERENT", against, note))
    for p in problems[:20]:
        print("    " + p)
    return not problems


def main():
    csv.field_size_limit(1 << 30)
    version = retail_cdn.build()["version"]
    tables = sys.argv[1:] or retail_db2_records.TABLES
    with tempfile.TemporaryDirectory() as scratch:
        results = [check(t, version, scratch) for t in tables]
    print("%d of %d tables identical" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()

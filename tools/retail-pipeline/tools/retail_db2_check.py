"""Prove the DB2 reader: compare our tables with wago.tools' CSV export of the same build, row by row, field by field.

  python tools/retail_db2_check.py ItemDisplayInfo ItemSparse ...     (no argument: the tables the pipeline uses)

wago.tools reads the same Blizzard files with its own reader (DBCD), so two independent readers must agree on every
value. Exits 1 on any difference. The CSVs are kept beside the download cache.
"""
import csv
import math
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402

TABLES = ["ChrRaces", "ChrModel", "ItemDisplayInfo", "ItemDisplayInfoMaterialRes", "ItemSparse",
          "ItemModifiedAppearance", "TransmogSet", "TransmogSetItem", "ModelFileData", "TextureFileData",
          "ComponentModelFileData", "ComponentTextureFileData", "CreatureDisplayInfo", "Mount", "MountXDisplay"]


def wago_csv(table, version):
    path = os.path.join(retail_cdn.WORK, version, "wago", table + ".csv")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        url = "https://wago.tools/db2/%s/csv?build=%s" % (table, version)
        # wago.tools refuses Python's default agent; the pipeline names itself.
        request = urllib.request.Request(url, headers={"User-Agent": "AtherionPipeline/1.0"})
        data = urllib.request.urlopen(request, timeout=600).read()
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    return path


def same(ours, theirs):
    if isinstance(ours, float):
        return math.isclose(ours, float(theirs), rel_tol=1e-6, abs_tol=1e-6)
    if isinstance(ours, int):
        return ours == int(theirs)
    # Blizzard's text is UTF-8 with the odd stray byte (kept as is by our reader); wago shows such a byte as Latin-1.
    raw = ours.encode("utf-8", "surrogateescape")
    return ours == theirs or raw.decode("utf-8", "replace") == theirs or raw.decode("latin-1") == theirs


def check(tables, name, version):
    csv.field_size_limit(1 << 30)
    ours = tables[name]
    _, fields = retail_db2.layout(name, version)
    id_name = next(f.name for f in fields if f.is_id)
    with open(wago_csv(name, version), encoding="utf-8", newline="") as f:
        theirs = {int(r[id_name]): r for r in csv.DictReader(f)}
    problems = []
    for rid in sorted(set(theirs) ^ set(ours.rows))[:5]:
        problems.append("row %d only in %s" % (rid, "wago" if rid in theirs else "ours"))
    for rid, row in theirs.items():
        mine = ours.get(rid)
        if mine is None:
            continue
        flat = {}
        for key, value in mine.items():
            if isinstance(value, list):
                flat.update(("%s_%d" % (key, i), v) for i, v in enumerate(value))
            else:
                flat[key] = value
        for key, value in row.items():
            if key not in flat:
                problems.append("column %s missing" % key)
            elif not same(flat[key], value):
                problems.append("row %d %s: ours %r, wago %r" % (rid, key, flat[key], value))
        if len(problems) > 20:
            break
    print("%-28s %7d rows  %s" % (name, len(ours), "identical" if not problems else "DIFFERENT"))
    for p in problems[:20]:
        print("    " + p)
    return not problems


def main():
    version = retail_cdn.build()["version"]
    tables = retail_db2.Tables()
    results = [check(tables, name, version) for name in (sys.argv[1:] or TABLES)]
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()

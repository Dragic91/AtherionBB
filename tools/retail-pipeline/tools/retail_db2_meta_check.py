"""Prove our table layouts against retail's own: Records.cpp's fields beside the DB2 metadata compiled into the client.

  python pipeline/tools/retail_db2_meta_check.py <metas.json>

metas.json is a dump of the DB2Meta structures of the offline macOS client 12.1.0.69933, read through IDA:
+0 name, +8 FileDataID, +0xc fields in the record, +0x10 record size, +0x14 fields with the relation, +0x18 id's field
index or -1, +0x20 offsets, +0x28 array sizes, +0x30 types (0 int32, 1 int64, 2 string, 3 float, 4 int8, 5 int16),
+0x38 flags (4 unsigned), +0x64 layout hash. Every table of ours is compared field by field: width, array size, sign,
float or string. The names stay WoWDBDefs'; the client's metadata holds none. Exits 1 on any unexplained difference.
"""
import json
import re
import sys

WIDTH = {0: 4, 1: 8, 2: 0, 3: 4, 4: 1, 5: 2, 6: 8}


def ours(path):
    src = open(path, encoding="utf-8").read()
    tables = {}
    for rec, count, body in re.findall(r"const Db2Field (\w+)::s_fields\[(\d+)\] = \{\n(.*?)\n\};", src, re.S):
        fields = []
        for name, kind, size, array, flags in re.findall(
                r'\{ "(\w+)", offsetof\(\w+, \w+\), (DB2_\w+), (\d+), (\d+), ([^}]*?) \}', body):
            fields.append((name, kind, int(size), int(array), flags))
        meta = re.search(r'\b%s::s_meta = \{ "(\w+)", (\d+), 0x([0-9A-F]+)' % rec, src)
        tables[meta.group(1)] = dict(fd=int(meta.group(2)), hash=int(meta.group(3), 16), fields=fields)
    return tables


def main():
    retail = json.load(open(sys.argv[1]))
    tables = ours("client/WoW/Source/DB/Retail/Records.cpp")
    same = 0
    bad = []
    absent = []
    for name, t in sorted(tables.items()):
        r = retail.get(name)
        if not r:
            absent.append(name)
            continue
        if r["hash"] != t["hash"]:
            bad.append((name, "layout hash %08X in 12.1.0, ours %08X" % (r["hash"], t["hash"])))
            continue
        fields = [f for f in t["fields"] if "DB2_NONINLINE" not in f[4] or "DB2_RELATION" in f[4]]
        row = []
        total = len(r["typ"])
        if len(fields) != total:
            bad.append((name, "%d fields of ours, %d of retail" % (len(fields), total)))
            continue
        for i, (fname, kind, size, array, flags) in enumerate(fields):
            typ, arr, flg = r["typ"][i], r["arr"][i], r["flg"][i]
            want = {0: "DB2_INT", 1: "DB2_INT", 2: "DB2_STRING", 3: "DB2_FLOAT", 4: "DB2_INT", 5: "DB2_INT", 6: "DB2_INT"}.get(typ)
            if kind != want:
                row.append("%s kind %s, retail type %d" % (fname, kind, typ))
            if typ in (0, 1, 4, 5) and WIDTH[typ] != size:
                row.append("%s width %d, retail %d" % (fname, size, WIDTH[typ]))
            if arr != array:
                row.append("%s array %d, retail %d" % (fname, array, arr))
            if typ in (0, 1, 4, 5) and bool(flg & 4) != ("DB2_UNSIGNED" in flags):
                row.append("%s %s, retail %s" % (fname, "unsigned" if "DB2_UNSIGNED" in flags else "signed", "unsigned" if flg & 4 else "signed"))
        if row:
            bad.append((name, "; ".join(row)))
        else:
            same += 1
    print("%d tables of ours, %d same field by field, %d differ, %d not in the client's metadata" % (len(tables), same, len(bad), len(absent)))
    print("absent:", ", ".join(absent))
    for name, why in bad:
        print(name + ": " + why)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

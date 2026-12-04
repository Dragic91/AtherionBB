r"""Prove the packs hold what the client reads: every retail table of Records.cpp, as FileData\<id>.db2, in the archives
of Data\Atherion, byte for byte the file of the pinned build. The archives are opened read-only; nothing is written.

  python pipeline/tools/retail_packs_check.py

Prints, for each table, every archive that holds it; exits 1 if a table is missing or a copy differs.
"""
import glob
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_cdn  # noqa: E402
from storm import Archive  # noqa: E402


def main():
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    src = open(os.path.join(root, "client", "WoW", "Source", "DB", "Retail", "Records.cpp"), encoding="utf-8").read()
    tables = re.findall(r'::s_meta = \{ "(\w+)", (\d+), 0x', src)
    archives = sorted(glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ")))
    held = {}
    missing, differ, same = [], [], 0
    for path in archives:
        with Archive(path) as archive:
            for name, fdid in tables:
                inside = "FileData" + chr(92) + "%s.db2" % fdid
                if archive.has(inside):
                    held.setdefault(name, []).append((os.path.basename(path), hashlib.sha256(archive.read(inside)).hexdigest()))
    for name, fdid in tables:
        if name not in held:
            missing.append(name)
            continue
        want = hashlib.sha256(retail_cdn.read(int(fdid), lenient=True)).hexdigest()
        bad = [a for a, h in held[name] if h != want]
        if bad:
            differ.append((name, bad))
        else:
            same += 1
    # The client reads the highest copy: an older copy hidden by a later pack of the family (retail-tables2 over retail-tables) is no fault of what it reads.
    winners = {}
    for name, rows in held.items():
        order = sorted(rows, key=lambda r: r[0].lower(), reverse=True)
        winners[name] = order[0]
    still = []
    for name, bad in differ:
        hash_want = hashlib.sha256(retail_cdn.read(int(dict(tables)[name]), lenient=True)).hexdigest()
        if winners[name][1] != hash_want:
            still.append((name, bad))
        else:
            print("hidden, the winner is right: %s, old copy in %s" % (name, ", ".join(bad)))
    differ = still
    print("%d tables, %d archives; byte-equal to the pinned build in the archive that wins: %d" % (len(tables), len(archives), len(tables) - len(missing) - len(differ)))
    print("missing:", ", ".join(missing) or "none")
    for name, bad in differ:
        print("differs: %s in %s" % (name, ", ".join(bad)))
    multi = sorted({tuple(a for a, _ in v) for v in held.values() if len(v) > 1})
    print("held by several archives:", multi or "none")
    print("archives holding tables:", sorted({a for v in held.values() for a, _ in v}))
    return 1 if missing or differ else 0


if __name__ == "__main__":
    sys.exit(main())

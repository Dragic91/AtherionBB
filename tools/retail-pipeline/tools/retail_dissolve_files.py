"""The textures of DissolveEffect: every TextureBlendSet its rows name, which no pack held.

  python tools/retail_dissolve_files.py <archive>

0x10007C470 reads the set by field 8; 0x1010DE380 loads its three files, and 0x1010F8710 binds them at t3, t4 and t17. Bytes unchanged,
at FileData\\<id>.blp, as retail_files.py packs everything.
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from paths import GAME_DATA  # noqa: E402
from retail_db2 import Tables  # noqa: E402
from retail_items import held_names  # noqa: E402


def main():
    archive = sys.argv[1]
    t = Tables()
    sets = {r["ID"]: r for r in t["TextureBlendSet"]}
    files = set()
    for row in t["DissolveEffect"]:
        chosen = sets.get(row["TextureBlendSetID"])
        if chosen:
            files.update(f for f in chosen["TextureFileDataID"] if f)
    held = held_names(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ")))
    closure = retail_files.Closure()
    for fdid in sorted(files):
        if retail_files.name(fdid, "blp").lower() not in held:
            closure.add(fdid, "blp")
    failed = closure.fetch()
    count, size = retail_files.pack(archive, closure)
    print("%d files named, %d already held, packed %d, %.1f MiB%s" % (len(files), len(files) - len(closure.files), count, size / 1048576.0,
                                                                     "; failed %s" % sorted(failed.items())[:12] if failed else ""))


main()

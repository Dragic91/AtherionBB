"""LitSphere's texture, which no pack held.

  python tools/retail_litsphere_files.py <archive>

0x1010E5EB0 loads 449495 at the renderer's +0x14490; 0x1010F8710 binds it at t0 or t3 for the model effect of kind 1. Bytes unchanged, at
FileData\<id>.blp, as retail_files.py packs everything.
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from paths import GAME_DATA  # noqa: E402
from retail_items import held_names  # noqa: E402

FILES = (449495,)


def main():
    archive = sys.argv[1]
    held = held_names(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ")))
    closure = retail_files.Closure()
    for fdid in FILES:
        if retail_files.name(fdid, "blp").lower() not in held:
            closure.add(fdid, "blp")
    failed = closure.fetch()
    count, size = retail_files.pack(archive, closure)
    print("%d files named, %d already held, packed %d, %.3f MiB%s" % (len(FILES), len(FILES) - len(closure.files), count, size / 1048576.0,
                                                                      "; failed %s" % sorted(failed.items())[:12] if failed else ""))


main()

"""Retail's interface art, and the archives that carry it.

  python tools/retail_interface.py list               every atlas texture the tables name, fetched
  python tools/retail_interface.py pack <folder>      fetch them and pack <folder>\\retail-interface-N.MPQ

Every texture retail's atlases draw from (UiTextureAtlas.FileDataID), all of them: the screens name atlases by
pieces of text built at run time ("raceicon128-" .. race), so a subset chosen from the code would miss some. Packed
at FileData\\<FileDataID>.blp, Blizzard's bytes unchanged, as every retail file (AGENTS.md, "Retail content").
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
import retail_files  # noqa: E402

ARCHIVE_LIMIT = 1536 << 20  # bytes of files per archive, as the race archives


def closure():
    t = retail_db2.Tables()
    c = retail_files.Closure()
    for atlas in t["UiTextureAtlas"]:
        c.add(atlas["FileDataID"], "blp")
    # Every race's screens: its creation and selection backgrounds (and the low-resolution one), retail's own scene
    # models, with every file they name; and the creatures retail stands in them (ChrSelectBackgroundCDI).
    for race in t["ChrRaces"]:
        for field in ("CreateScreenFileDataID", "SelectScreenFileDataID", "LowResScreenFileDataID"):
            c.add(race[field], "m2")
    displays = {d["ID"]: d for d in t["CreatureDisplayInfo"]}
    models = {m["ID"]: m for m in t["CreatureModelData"]}
    for entry in t["ChrSelectBackgroundCDI"]:
        display = displays.get(entry["CreatureDisplayInfoID"])
        model = models.get(display["ModelID"]) if display else None
        if model:
            c.add(model["FileDataID"], "m2")
        for texture in (display or {}).get("TextureVariationFileDataID", []) or []:
            c.add(texture, "blp")
    return c


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("list", "pack") or (args[0] == "pack" and len(args) != 2):
        print(__doc__)
        return
    c = closure()
    failed = c.fetch()
    size = sum(os.path.getsize(retail_files.source(f, e)) for f, e in c.files.items() if retail_files.source(f, e))
    print("atlas textures: %d, %.1f MiB" % (len(c.files), size / 1048576.0))
    for fdid, reason in failed.items():
        print("  FAIL", fdid, reason)
    if args[0] == "pack":
        n, batch, total = 1, retail_files.Closure(), 0
        for fdid, ext in sorted(c.files.items()):
            path = retail_files.source(fdid, ext)
            if not path:
                continue
            length = os.path.getsize(path)
            if batch.files and total + length > ARCHIVE_LIMIT:
                count, packed = retail_files.pack(os.path.join(args[1], "retail-interface-%d.MPQ" % n), batch)
                print("packed %d files (%.1f MiB) into retail-interface-%d.MPQ" % (count, packed / 1048576.0, n))
                n, batch, total = n + 1, retail_files.Closure(), 0
            batch.files[fdid] = ext
            total += length
        if batch.files:
            count, packed = retail_files.pack(os.path.join(args[1], "retail-interface-%d.MPQ" % n), batch)
            print("packed %d files (%.1f MiB) into retail-interface-%d.MPQ" % (count, packed / 1048576.0, n))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

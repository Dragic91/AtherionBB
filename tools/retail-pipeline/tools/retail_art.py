"""Retail's art in place of the game's: every interface texture the game's own archives hold that retail ships at the
same path, retail's bytes at that path.

  python tools/retail_art.py list               what retail replaces, by folder
  python tools/retail_art.py pack <archive>     fetch them and pack them at their own paths

Atherion's archives are read before the game's (PatchFiles.cpp), so each of these is the file the client draws.
Kept the game's: the world map's tiles (they draw this realm's world, 3.3.5's, where retail's are Cataclysm's), and
the textures the client itself draws by a fixed grid that retail laid out anew (KEEP). Textures only (.blp): a retail
model is not a 3.3.5 model.
"""
import collections
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_glue  # noqa: E402

# The game's own world map: its zones' tiles and overlays as 3.3.5 shaped the world.
KEEP_FOLDERS = ("interface/worldmap/",)
# Textures the client draws by a fixed grid (MinimapFrame.cpp's blips, the 3.3.5 nameplate's border) that retail
# laid out anew (256x64 -> 256x256, 128x32 -> 256x32).
KEEP = {"interface/minimap/objecticons.blp", "interface/tooltips/nameplate-border.blp"}


def game_interface_textures():
    """Every interface texture of the game's own archives (Data\\*.MPQ and Data\\enUS\\*.MPQ), lower case, '/'."""
    from storm import Archive
    data = os.path.join(retail_glue.CLIENT, "Data")
    out = set()
    for path in glob.glob(os.path.join(data, "*.MPQ")) + glob.glob(os.path.join(data, "enUS", "*.MPQ")):
        for name in Archive(path).names():
            name = name.replace("\\", "/").lower()
            if name.startswith("interface/") and name.endswith(".blp"):
                out.add(name)
    return out


def reforged_paths():
    """Every path of Project Reforged's archives (Data\\patch-<letter>.MPQ, DEPLOY.md), lower case, '/'. Theirs win: an
    archive of ours is read before them, so nothing they ship is packed here (their loading screens, their glue textures)."""
    from storm import Archive
    data = os.path.join(retail_glue.CLIENT, "Data")
    out = set()
    for path in glob.glob(os.path.join(data, "patch-[A-Za-z].MPQ")):
        out.update(name.replace("\\", "/").lower() for name in Archive(path).names())
    return out


def closure():
    listfile = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    retail = {}
    with open(listfile, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if name.startswith("interface/") and name.endswith(".blp") and fdid.isdigit():
                retail[name] = int(fdid)
    chosen = {}
    reforged = reforged_paths()
    for name in sorted(game_interface_textures() & set(retail)):
        if name.startswith(KEEP_FOLDERS) or name in KEEP or name in reforged:
            continue
        chosen[name] = retail[name]
    return retail_glue.in_build(chosen)


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("list", "pack") or (args[0] == "pack" and len(args) != 2):
        print(__doc__)
        return
    chosen = closure()
    failed = retail_cdn.fetch(chosen.values(), lenient=True)
    size = sum(os.path.getsize(retail_cdn.path(f)) for f in chosen.values() if os.path.exists(retail_cdn.path(f)))
    folders = collections.Counter("/".join(n.split("/")[:2]) for n in chosen)
    print("retail textures over the game's: %d, %.1f MiB" % (len(chosen), size / 1048576.0))
    print(", ".join("%s %d" % (k, v) for k, v in folders.most_common()))
    for fdid, reason in failed.items():
        print("  FAIL", fdid, reason)
    if args[0] == "pack":
        import storm
        out = []
        for name, fdid in sorted(chosen.items()):
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append((name.replace("/", "\\"), f.read()))
        storm.write_archive(args[1], out)
        print("packed %d files into %s" % (len(out), args[1]))


if __name__ == "__main__":
    main()

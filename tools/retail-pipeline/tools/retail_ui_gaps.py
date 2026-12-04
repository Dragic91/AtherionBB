"""Retail's interface files its own Lua and XML name by a .png: Interface\\Transmogrify\\Textures.png, for one. Retail's client reads the
file as .blp whatever extension is written (so does ours, TextureCreate), and retail's listfile holds it so; retail_filedata.py
looks a named extension up as written and finds nothing, so these never came across. The EtherealFrameTemplate of
UIPanelTemplates.xml, among them, draws with them.

  python -I tools/retail_ui_gaps.py          write Data\\Atherion\\retail-ui-gaps.MPQ

A small archive of its own, as the game's folder is read by clients that may be running.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import icon_walk  # noqa: E402
import paths  # noqa: E402
import retail_cdn  # noqa: E402
from storm import write_archive  # noqa: E402

ARCHIVE = os.path.join(paths.GAME_DATA, "Atherion", "retail-ui-gaps.MPQ")


def main():
    files = icon_walk.Files()
    by_path = {}
    with open(icon_walk.LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if fdid.isdigit() and name:
                by_path[name.replace("/", "\\").lower()] = int(fdid)
    refs, _ = icon_walk.source_references()
    wanted = {}
    for kind, value, where in refs:
        if kind != "file" or not value.lower().endswith(".png"):
            continue
        name = re.sub(r"\.png$", ".blp", icon_walk.norm(value))
        if not files.has(name) and name in by_path:
            wanted[name] = by_path[name]
        elif not files.has(name):
            print("in no listfile:", value, where)
    failed = retail_cdn.fetch(sorted(wanted.values()), lenient=True) or []
    packed = []
    for name, fdid in sorted(wanted.items()):
        if fdid in failed or not os.path.exists(retail_cdn.path(fdid)):
            print("not fetched:", name, fdid)
            continue
        with open(retail_cdn.path(fdid), "rb") as f:
            packed.append((name, f.read()))
        print("%s  %d  %d bytes" % (name, fdid, len(packed[-1][1])))
    write_archive(ARCHIVE, packed)
    print("%d files -> %s" % (len(packed), ARCHIVE))


if __name__ == "__main__":
    main()

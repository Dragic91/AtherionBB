r"""The sounds of retail's glue screens: the login's music and ambience (UIExpansionDisplayInfo's row for the level the
client displays, GlueParent_UpdateScreenSound), the credits' music, and each warband camp's ambience (WarbandScene
SoundAmbienceID -> SoundAmbience AmbienceID, day and night: retail's 0x1017bf5f0). Packed at FileData\<id>.<ext>.

  python tools/retail_glue_sounds.py <archive> [--skip <archive> ...]    those already held by --skip left out
  python tools/retail_glue_sounds.py rows                                the rows the client carries: MapScene.cpp and
                                                                         InterfaceApi.cpp hold them
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from retail_db2 import Tables  # noqa: E402

DISPLAYED_LEVEL = 11    # LE_EXPANSION_LEVEL_CURRENT, the client's displayed expansion


def kits():
    t = Tables()
    out = {}
    for row in t["UIExpansionDisplayInfo"]:
        if row["ExpansionLevel"] == DISPLAYED_LEVEL:
            out[row["GlueAmbianceSoundKit"]] = "ambience"
            out[row["GlueMusicSoundKit"]] = "music"
            out[row["GlueCreditsSoundKit"]] = "credits"
    scenes = {row["SoundAmbienceID"] for row in t["WarbandScene"] if row["SoundAmbienceID"]}
    for row in t["SoundAmbience"]:
        if row["ID"] in scenes:
            for kit in row["AmbienceID"]:
                if kit:
                    out[kit] = "camp %d" % row["ID"]
    return out


def main():
    args = sys.argv[1:]
    t = Tables()
    if args[:1] == ["rows"]:
        for row in sorted(t["UIExpansionDisplayInfo"], key=lambda r: r["ExpansionLevel"]):
            print(row["ExpansionLevel"], row["GlueAmbianceSoundKit"], row["GlueMusicSoundKit"], row["GlueCreditsSoundKit"])
        scenes = {row["SoundAmbienceID"] for row in t["WarbandScene"]}
        for row in sorted(t["SoundAmbience"], key=lambda r: r["ID"]):
            if row["ID"] in scenes:
                print(row["ID"], row["AmbienceID"])
        return
    if not args:
        print(__doc__)
        return
    from retail_items import held_names, listfile_names
    want = kits()
    names = listfile_names("sound/")
    held = held_names(args[args.index("--skip") + 1:] if "--skip" in args else [])
    closure = retail_files.Closure()
    for row in t["SoundKitEntry"]:
        if row["SoundKitID"] in want:
            path = names.get(row["FileDataID"], "")
            ext = os.path.splitext(path)[1][1:].lower() if path else "ogg"
            if retail_files.name(row["FileDataID"], ext).lower() not in held:
                closure.add(row["FileDataID"], ext)
    failed = closure.fetch()
    count, size = retail_files.pack(args[0], closure)
    print("%s: %d files, %.1f MiB, %d kits%s" % (args[0], count, size / 1048576.0, len(want), "; failed %s" % sorted(failed.items())[:3] if failed else ""))


if __name__ == "__main__":
    main()

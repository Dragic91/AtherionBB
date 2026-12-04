"""Retail's interface sounds: every SoundKit retail's interface plays, its files fetched and packed at
FileData\\<id>.<ext> (the client plays a retail kit from its SoundKitEntry files: SI2::RetailSoundKit).

  python tools/retail_ui_sounds.py kits                 the kits and their files -> out/retail_ui/sounds.md
  python tools/retail_ui_sounds.py pack <archive> [--skip <glob> ...]
                                                        the files into <archive> (those the --skip archives hold
                                                        already left out)

The kits: SOUNDKIT's every constant (Blizzard_SharedXML SoundKitConstants.lua), every number the interface's Lua and
XML give a field or attribute named for a sound (soundKitID = 12345, celebrationSoundKit = ...), the game errors'
kits (pipeline/retail/game_errors.tsv), the kits of retail's scripted interface effects (UiScriptedAnimationEffect
start, finish and looping sounds) and the pings' (PingType: the client plays a ping's kit as it arrives). Without its files C_Sound.PlaySound plays nothing and returns nothing, as retail's
does for a kit it cannot play.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UI = os.path.join(__import__("paths").WORKSPACE, "retail", "wow-ui-source", "Interface")
ERRORS = os.path.join(ROOT, "retail-pipeline", "retail", "game_errors.tsv")
REPORT = os.path.join(ROOT, "retail-pipeline", "out", "retail_ui", "sounds.md")
CONSTANT = re.compile(r"^\s*(\w+)\s*=\s*(\d+)\s*,", re.M)
SOUND_FIELD = re.compile(r"\b(\w*[Ss]ound\w*)\s*=\s*\"?(\d+)\"?")


def interface_kits():
    """kit -> where the interface names it (the first place)"""
    kits = {}
    constants = os.path.join(UI, "AddOns", "Blizzard_SharedXML", "Mainline", "SoundKitConstants.lua")
    with open(constants, encoding="utf-8", errors="replace") as f:
        for name, kit in CONSTANT.findall(f.read()):
            if int(kit):
                kits.setdefault(int(kit), "SOUNDKIT." + name)
    for path in glob.glob(os.path.join(UI, "**", "*.lua"), recursive=True) + \
            glob.glob(os.path.join(UI, "**", "*.xml"), recursive=True):
        if "APIDocumentation" in path or path == constants:
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for field, kit in SOUND_FIELD.findall(f.read()):
                if int(kit):
                    kits.setdefault(int(kit), "%s (%s)" % (field, os.path.relpath(path, UI)))
    with open(ERRORS, encoding="utf-8") as f:
        for line in list(f)[1:]:
            _, name, _, kit, _, _ = line.rstrip("\n").split("\t")
            if int(kit):
                kits.setdefault(int(kit), name)
    from retail_db2 import Tables
    for row in Tables()["UiScriptedAnimationEffect"]:
        for column in ("StartSoundKitID", "FinishSoundKitID", "LoopingSoundKitID"):
            if row[column]:
                kits.setdefault(row[column], "UiScriptedAnimationEffect %d %s" % (row["ID"], column))
    for row in Tables()["PingType"]:
        if row["SoundKitID"]:
            kits.setdefault(row["SoundKitID"], "PingType %d SoundKitID" % row["ID"])
    return kits


def kit_files(kits):
    """(files fdid -> ext, kits with no SoundKit row, kits with no entry)"""
    from collections import defaultdict
    from retail_db2 import Tables
    from retail_items import listfile_names
    t = Tables()
    known = {r["ID"] for r in t["SoundKit"]}
    entries = defaultdict(list)
    for r in t["SoundKitEntry"]:
        entries[r["SoundKitID"]].append(r["FileDataID"])
    names = listfile_names("sound/")
    files, unknown, empty = {}, [], []
    for kit in sorted(kits):
        if kit not in known:
            unknown.append(kit)
        elif not entries.get(kit):
            empty.append(kit)
        for fdid in entries.get(kit, []):
            path = names.get(fdid, "")
            files[fdid] = os.path.splitext(path)[1][1:].lower() if path else "ogg"
    return files, unknown, empty


def report(kits, files, unknown, empty):
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Retail's interface sounds\n\n")
        f.write("%d kits named by the interface; %d sound files. Kits retail's SoundKit table has not got (the "
                "interface names them, retail plays nothing): %d. Kits with no file: %d.\n\n" % (
                    len(kits), len(files), len(unknown), len(empty)))
        for title, rows in (("No SoundKit row", unknown), ("No SoundKitEntry file", empty)):
            f.write("## %s\n\n" % title)
            for kit in rows:
                f.write("- %d: %s\n" % (kit, kits[kit]))
            f.write("\n")
    print("%d kits, %d files; %d with no SoundKit row, %d with no file -> %s" % (
        len(kits), len(files), len(unknown), len(empty), REPORT))


def main():
    args = sys.argv[1:]
    if args[:1] == ["kits"]:
        kits = interface_kits()
        report(kits, *kit_files(kits))
    elif args[:1] == ["pack"] and len(args) >= 2:
        from retail_items import held_names
        kits = interface_kits()
        files, unknown, empty = kit_files(kits)
        report(kits, files, unknown, empty)
        held = held_names(args[args.index("--skip") + 1:] if "--skip" in args else [])
        closure = retail_files.Closure()
        for fdid, ext in files.items():
            if retail_files.name(fdid, ext).lower() not in held:
                closure.add(fdid, ext)
        failed = closure.fetch()
        count, size = retail_files.pack(args[1], closure)
        print("%s: %d files, %.1f MiB%s" % (args[1], count, size / 1048576.0,
              "; %d the CDN could not give (first: %s)" % (len(failed), sorted(failed.items())[:3]) if failed else ""))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

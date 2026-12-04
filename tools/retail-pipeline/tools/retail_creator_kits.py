"""The creator's class animations: every file their kits name, in their own archive.

  python tools/retail_creator_kits.py list              what is needed and not yet in an archive of ours
  python tools/retail_creator_kits.py pack <archive>    fetch them and pack them at FileData\\<id>.<ext>

The kits: ChrClasses' character creation columns, those Blizzard_CharacterCreate.lua names (PerformAnimAction), and the ground's. Each kit's
attached models (SpellVisualKitEffect type 2) with their closure, its sounds (type 5, SoundKitEntry); the aux models' displays (their model and skins).
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_files  # noqa: E402
import retail_glue  # noqa: E402

# the retail folder beside the repository, wherever this tree stands under it
LUA = next(os.path.join(root, "retail", "wow-ui-source", "Interface", "AddOns", "Blizzard_CharacterCreate", "Blizzard_CharacterCreate.lua")
           for root in (os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * n) for n in (3, 4, 5))
           if os.path.isdir(os.path.join(root, "retail", "wow-ui-source")))
COLUMNS = ("MaleCharacterCreationVisualFallback", "MaleCharacterCreationIdleVisualFallback", "FemaleCharacterCreationVisualFallback",
           "FemaleCharacterCreationIdleVisualFallback", "CharacterCreationIdleGroundVisualFallback", "CharacterCreationGroundVisualFallback",
           "AlteredFormCharacterCreationIdleVisualFallback")


def needed():
    t = retail_db2.Tables()
    lua = open(LUA, encoding="utf-8").read()
    kits = {r[c] for r in t["ChrClasses"] for c in COLUMNS if r[c]}
    kits |= {int(n) for n in re.findall(r"(?:spellVisualKitID|playerModelSpellVisualKitID) = (\d+)", lua)}
    kits |= {int(n) for n in re.findall(r"\[(\d+)\] = \{", lua)}
    displays = {int(n) for n in re.findall(r"displayID = (\d+)", lua)}
    attach = {r["ID"]: r for r in t["SpellVisualKitModelAttach"]}
    names = {r["ID"]: r for r in t["SpellVisualEffectName"]}
    entries = {}

    for row in t["SoundKitEntry"]:
        entries.setdefault(row["SoundKitID"], []).append(row["FileDataID"])

    models, sounds = set(), set()

    for effect in t["SpellVisualKitEffect"]:
        if effect["ParentSpellVisualKitID"] not in kits:
            continue

        if effect["EffectType"] == 2 and effect["Effect"] in attach:
            name = names.get(attach[effect["Effect"]]["SpellVisualEffectNameID"])

            if name and name["ModelFileDataID"]:
                models.add(name["ModelFileDataID"])
        elif effect["EffectType"] == 5:
            sounds.update(entries.get(effect["Effect"], []))

    display = {r["ID"]: r for r in t["CreatureDisplayInfo"]}
    data = {r["ID"]: r for r in t["CreatureModelData"]}
    textures = set()

    for did in displays:
        row = display.get(did)

        if row and row["ModelID"] in data and data[row["ModelID"]]["FileDataID"]:
            models.add(data[row["ModelID"]]["FileDataID"])
            textures.update(v for v in row["TextureVariationFileDataID"] if v)

    return models, textures, sounds


def present():
    from storm import Archive
    out = set()

    for path in glob.glob(os.path.join(retail_glue.CLIENT, "Data", "Atherion", "*.MPQ")):
        if os.path.basename(path).lower() != "retail-creator-kits.mpq":
            out.update(name.replace("\\", "/").lower() for name in Archive(path).names())

    return out


def main():
    models, textures, sounds = needed()
    have = present()
    closure = retail_files.Closure()

    for fdid in sorted(models):
        closure.add(fdid, "m2")

    for fdid in sorted(textures):
        closure.add(fdid, "blp")

    failed = closure.fetch()
    wanted = {fdid: ext for fdid, ext in closure.files.items() if "filedata/%d.%s" % (fdid, ext) not in have}
    # the kits' sounds: FileData\\<id>.ogg or .mp3 as the bytes say (SI2::RetailSoundKit reads either), those no archive holds
    retail_cdn.fetch(sorted(s for s in sounds if "filedata/%d.ogg" % s not in have and "filedata/%d.mp3" % s not in have))

    for fdid in sorted(sounds):
        if "filedata/%d.ogg" % fdid in have or "filedata/%d.mp3" % fdid in have:
            continue

        path = retail_cdn.path(fdid)

        if os.path.exists(path):
            with open(path, "rb") as f:
                wanted[fdid] = "ogg" if f.read(4) == b"OggS" else "mp3"

    print("models %d, textures %d, sounds %d; closure %d files, %d not packed, %d failed" % (len(models), len(textures), len(sounds), len(closure.files), len(wanted), len(failed)))

    if sys.argv[1:2] == ["pack"]:
        closure.files = wanted
        count, size = retail_files.pack(sys.argv[2], closure)
        print("packed %d files (%.1f MiB) into %s" % (count, size / 1048576.0, sys.argv[2]))


if __name__ == "__main__":
    main()

"""Every file a flight's kits play that the game's archives lack: the sounds of GlideEvent's kits (the wind) and of the abilities' kits, and any model the glide's pack left out.

  python tools/retail_flight_files.py <archive>

The kits: GlideEventData.inc's rows, and what Skyriding.cpp plays by id (SkyridingKits). retail_glide_events.py packs the models of the rows alone.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_files  # noqa: E402
from paths import GAME_DATA  # noqa: E402
from retail_db2 import Tables  # noqa: E402
from retail_items import held_names, listfile_names  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "..", "..", "client", "WoW", "Source", "Retail", "Game", "World")


def flight_kits():
    data = open(os.path.join(SOURCE, "GlideEventData.inc"), encoding="ascii").read()
    kits = set()
    for row in re.findall(r"^\s*\{ \d+, [\d.]+f, \d+, \d+, (\d+), (\d+), (\d+), \d+, \d+, \d+ \},", data, re.M):
        kits.update(int(k) for k in row if k != "0")
    code = open(os.path.join(SOURCE, "Skyriding.cpp"), encoding="utf-8").read()
    block = code[code.index("std::vector<int32_t> SkyridingKits()"):]
    kits.update(int(k) for k in re.findall(r"\b(\d{6})\b", block[:block.index("for (const GlideRow")]))
    for group in re.findall(r"const AbilityKits kKits\w+ = \{ ([\d, ]+) \};", code):
        kits.update(int(k) for k in group.split(", "))
    return kits


def main():
    archive = sys.argv[1]
    t = Tables()
    kits = flight_kits()
    effects = [r for r in t["SpellVisualKitEffect"] if r["ParentSpellVisualKitID"] in kits]
    attaches = {r["ID"]: r for r in t["SpellVisualKitModelAttach"]}
    names = {r["ID"]: r for r in t["SpellVisualEffectName"]}
    sounds = {r["Effect"] for r in effects if r["EffectType"] == 5}
    paths = listfile_names("sound/")
    held = held_names(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ")))
    closure = retail_files.Closure()
    for r in t["SoundKitEntry"]:
        if r["SoundKitID"] in sounds:
            path = paths.get(r["FileDataID"], "")
            ext = os.path.splitext(path)[1][1:].lower() if path else "ogg"
            if retail_files.name(r["FileDataID"], ext).lower() not in held:
                closure.add(r["FileDataID"], ext)
    models = 0
    for r in effects:
        if r["EffectType"] == 2 and r["Effect"] in attaches:
            effect = names.get(attaches[r["Effect"]]["SpellVisualEffectNameID"])
            if effect and effect["ModelFileDataID"]:
                closure.add(effect["ModelFileDataID"], "m2")
                models += 1
    failed = closure.fetch()
    closure.files = {k: v for k, v in closure.files.items() if retail_files.name(k, v).lower() not in held}
    count, size = retail_files.pack(archive, closure)
    print("%d kits, %d sound kits, %d models: %d files, %.1f MiB%s" % (len(kits), len(sounds), models, count, size / 1048576.0,
                                                                     "; failed %s" % sorted(failed.items())[:12] if failed else ""))


main()

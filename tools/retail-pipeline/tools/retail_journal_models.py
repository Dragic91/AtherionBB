"""F134: the model of every Adventure Guide creature, retail's, against what the game's archives hold.

  python tools/retail_journal_models.py              -> counts, and the first missing
  python tools/retail_journal_models.py pack <mpq>   the missing models with their skins and textures into <mpq>

A journal creature names a CreatureDisplayInfo; its model is CreatureModelData.FileDataID, its skins TextureVariationFileDataID.
"""
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
import retail_files  # noqa: E402
from paths import GAME_DATA  # noqa: E402
from retail_items import held_names  # noqa: E402


def wanted():
    t = retail_db2.Tables()
    models = t["CreatureModelData"]
    displays = t["CreatureDisplayInfo"]
    out = {}

    for creature in t["JournalEncounterCreature"]:
        display = displays.get(creature["CreatureDisplayInfoID"])

        if not display:
            out[creature["CreatureDisplayInfoID"]] = (0, [], "no retail display")
            continue

        model = models.get(display["ModelID"])
        out[display["ID"]] = (model["FileDataID"] if model else 0, [f for f in display.get("TextureVariationFileDataID", []) if f], "")

    return out


def main():
    held = held_names(glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ")))
    rows = wanted()
    missing = {}

    for display, (fdid, skins, why) in sorted(rows.items()):
        files = [fdid] + skins if fdid else []
        lacking = [f for f in files if ("filedata\\%d.m2" % f).lower() not in held and ("filedata\\%d.blp" % f).lower() not in held]

        if lacking or why:
            missing[display] = (lacking, why)

    no_row = sum(1 for m in missing.values() if m[1])
    print("%d journal displays; %d lack a file in the game's archives, %d of those no retail display" % (len(rows), len(missing), no_row))
    print(list(missing.items())[:12])

    if len(sys.argv) > 2 and sys.argv[1] == "pack":
        models = {fdid for fdid, _, _ in rows.values()}
        files = sorted({f for lacking, _ in missing.values() for f in lacking})
        closure = retail_files.Closure()
        for f in files:
            closure.add(f, "m2" if f in models else "blp")
        failed = closure.fetch()
        count, size = retail_files.pack(sys.argv[2], closure)
        print("%d files, %.1f MiB, %d not given" % (count, size / 1048576.0, len(failed)))


if __name__ == "__main__":
    main()

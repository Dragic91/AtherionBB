"""The realm's items a weapon camera frames as another subclass: ItemModifiedAppearanceExtra.DisplayWeaponSubclassID.

  python tools/retail_weapon_subclass.py     writes client/WoW/Source/Retail/Wardrobe/WeaponCameraSubclass.inc

Retail's 0x100115490: an item of class 2 takes its appearance's Extra row, that row's DisplayWeaponSubclassID when it is not
negative, else the item's own subclass. The realm has an item per appearance (pipeline/ledger/items.tsv: `retail:<item>` the
appearance it drops as, `retail:<item>:<ItemModifiedAppearanceID>` each other), so the row is written by the realm's item.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
from paths import ROOT  # noqa: E402

LEDGER = os.path.join(ROOT, "ledger", "items.tsv")
OUT = os.path.join(os.path.dirname(ROOT), "client", "WoW", "Source", "Retail", "Wardrobe", "WeaponCameraSubclass.inc")


def main():
    tables = retail_db2.Tables()
    ledger = {}

    with open(LEDGER, encoding="utf-8") as f:
        for line in f:
            if line.startswith("retail:"):
                key, ours = line.rstrip("\n").split("\t")[:2]
                ledger[key] = int(ours)

    by_item = {}

    for row in tables["ItemModifiedAppearance"]:
        by_item.setdefault(row["ItemID"], []).append(row)

    written = {}
    skipped = 0

    for extra in tables["ItemModifiedAppearanceExtra"]:
        subclass = extra["DisplayWeaponSubclassID"]
        appearance = tables["ItemModifiedAppearance"].get(extra["ID"])

        if subclass < 0 or not appearance:
            continue

        item = tables["Item"].get(appearance["ItemID"])

        if not item or item["ClassID"] != 2:
            continue

        ours = ledger.get("retail:%d:%d" % (appearance["ItemID"], extra["ID"]))

        if ours is None:
            # the appearance the realm's item drops as: modifier 0 first, then OrderIndex
            first = min(by_item[appearance["ItemID"]], key=lambda r: (r["ItemAppearanceModifierID"] != 0, r["OrderIndex"]))
            ours = ledger.get("retail:%d" % appearance["ItemID"]) if first["ID"] == extra["ID"] else None

        if ours is None:
            skipped += 1
            continue

        if subclass != item["SubclassID"]:
            written[ours] = subclass

    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("// pipeline/tools/retail_weapon_subclass.py: the realm's item, the subclass its weapon camera takes (0x100115490)\n")

        for ours in sorted(written):
            f.write("{ %d, %d },\n" % (ours, written[ours]))

    print("%d items written, %d rows no realm's item has" % (len(written), skipped))


if __name__ == "__main__":
    main()

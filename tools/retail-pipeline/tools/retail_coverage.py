"""How much of retail's items, transmog sets and mounts the realm has, from the ledgers and retail's tables (TASKS 16, ISSUES 74).

  python tools/retail_coverage.py          -> out/retail_coverage.md

An item counts as retail's wearable when an ItemModifiedAppearance gives it an ItemAppearance with a display and its
ItemSparse row (or Item row, when it has none: a sparse section may be encrypted) has an equippable InventoryType. Ported:
the ledger's `retail:<item>` keys, with the ledger's `retail:<item>:<ima>` split items counted for their item. A set is
ported when every item it lists is. Numbers only: what a number means for the game is written where it is used.
"""
import collections
import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
from paths import OUT, ROOT, WORK  # noqa: E402

# the shirt-to-ranged slots a body can show (Item.db2's InventoryType): no bags (18), ammo (24), quivers (27), relics (28)
WEARABLE = {1, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15, 16, 17, 19, 20, 21, 22, 23, 25, 26}


def ported_items():
    out = set()
    with open(os.path.join(ROOT, "ledger", "items.tsv"), encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            if row and row[0].startswith("retail:"):
                out.add(int(row[0].split(":")[1]))
    return out


def game_ids(name):
    from retail_items import game_table
    table = game_table(name)
    return {table.u32(i, 0) for i in range(table.count)}


def main():
    t = retail_db2.Tables()
    ported = ported_items()
    # the realm's own 3.3.5 items and spells: the same ids, drawn through ItemDisplayLinkClassic, never ported
    ported |= game_ids("Item")
    own_spells = game_ids("Spell")
    sparse = {r["ID"]: r for r in t["ItemSparse"]}
    item = {r["ID"]: r for r in t["Item"]}
    appearance = t["ItemAppearance"]
    wearable = {}
    for r in t["ItemModifiedAppearance"]:
        a = appearance.get(r["ItemAppearanceID"])
        i = item.get(r["ItemID"])
        if not a or not a["ItemDisplayInfoID"] or not i or i.get("InventoryType") not in WEARABLE:
            continue
        wearable.setdefault(r["ItemID"], r)
    by_expansion = collections.Counter()
    missing_by_expansion = collections.Counter()
    no_sparse = missing_no_sparse = 0
    examples = collections.defaultdict(list)
    for iid in wearable:
        s = sparse.get(iid)
        if not s:
            no_sparse += 1
            if iid not in ported:
                missing_no_sparse += 1
            continue
        e = s["ExpansionID"]
        by_expansion[e] += 1
        if iid not in ported:
            missing_by_expansion[e] += 1
            if len(examples[e]) < 5:
                examples[e].append("%d %s" % (iid, s.get("Display_lang", "")))

    sets = collections.defaultdict(set)
    for r in t["TransmogSetItem"]:
        ima = t["ItemModifiedAppearance"].get(r["ItemModifiedAppearanceID"])
        if ima:
            sets[r["TransmogSetID"]].add(ima["ItemID"])
    whole = sum(1 for s in sets.values() if s and s <= ported)
    part = sum(1 for s in sets.values() if s and s & ported and not s <= ported)
    none = sum(1 for s in sets.values() if s and not s & ported)

    with open(os.path.join(WORK, "retail_mounts.json"), encoding="utf-8") as f:
        mounts = {m["mount"] for m in json.load(f)["mounts"]}
    rows = list(t["Mount"])
    left = [m for m in rows if m["ID"] not in mounts]
    xdisplay = collections.Counter()
    for r in t["MountXDisplay"]:
        xdisplay[r["MountID"]] += 1
    no_display = [m for m in left if not xdisplay[m["ID"]]]
    spells = {r["ID"] for r in t["SpellName"]}
    no_spell = [m for m in left if m["SourceSpellID"] not in spells]
    own = [m for m in left if m["SourceSpellID"] in own_spells]
    left_new = [m for m in left if m["SourceSpellID"] not in own_spells]

    lines = ["# Retail coverage", "", "Written by `pipeline/tools/retail_coverage.py` from `pipeline/ledger` and retail's tables.", "",
             "## Items", "", "%d wearable retail items with a display, %d on the realm (ported, or the same id in 3.3.5's Item.dbc)." % (len(wearable), len(ported & set(wearable))), "",
             "| ExpansionID | retail | not ported | examples |", "|---:|---:|---:|---|"]
    for e in sorted(by_expansion):
        lines.append("| %d | %d | %d | %s |" % (e, by_expansion[e], missing_by_expansion[e], "; ".join(examples[e])))
    lines.append("| no ItemSparse row | %d | %d | |" % (no_sparse, missing_no_sparse))
    lines += ["", "## Transmog sets", "", "%d sets with items: %d whole, %d in part, %d with none." % (whole + part + none, whole, part, none),
              "", "## Mounts", "",
              "%d Mount rows, %d ported, %d not: %d are 3.3.5's own spell, %d retail's and absent; of all not ported %d have no "
              "MountXDisplay row, %d a spell in no SpellName row." % (
                  len(rows), len(rows) - len(left), len(left), len(own), len(left_new), len(no_display), len(no_spell)), ""]
    lines += ["Retail's, absent:", ""]
    lines.append(", ".join("%d %s" % (m["ID"], m["Name_lang"]) for m in sorted(left_new, key=lambda m: m["ID"])))
    with open(os.path.join(OUT, "retail_coverage.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:40])[:3000])


if __name__ == "__main__":
    main()

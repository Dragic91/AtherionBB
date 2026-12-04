"""Bronzebeard (D-046): link the realm's item displays that no retail item names, by their content.

  python tools/classic_content_links.py            reads work/retail_items_classic_all.json (retail_items.py build
                                                   classic:all), writes work/retail_items_classic_content.json

retail_items.py links a display through its item: retail kept the 3.3.5 items under their ids. Ascension's own items
(and stock items retail dropped) have no retail item, but most of their displays reuse a stock display's art: the same
models, model textures and section textures. Such a display draws exactly what that stock display draws, so it takes
the stock display's retail link. Matching is exact on the art (case-insensitive paths); a display whose art no linked
display shares keeps no link and is drawn as 3.3.5 draws it, with the body's model fallbacks (client, Phase 4).

ItemDisplayInfo.dbc (3.3.5): 0 ID, 1-2 ModelName, 3-4 ModelTexture, 5-6 InventoryIcon, 7-9 GeosetGroup, 10 Flags,
11 SpellVisualID, 12 GroupSoundIndex, 13-14 HelmetGeosetVis, 15-22 Texture (arm upper .. foot), 23 ItemVisual,
24 ParticleColorID.
"""
import json
import os
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_items  # noqa: E402
from paths import WORK  # noqa: E402

SOURCE = os.path.join(WORK, "retail_items_classic_all.json")
OUT = os.path.join(WORK, "retail_items_classic_content.json")
ART_COLUMNS = [1, 2, 3, 4] + list(range(15, 23))
ECLIPSE_BASE = 2000000


def links_of(table_hex):
    data = bytes.fromhex(table_hex)
    count = struct.unpack_from("<I", data, 4)[0]
    return dict(struct.unpack_from("<2I", data, 20 + 8 * k) for k in range(count))


def art_key(dbc, i):
    key = tuple(dbc.str(i, c).strip().lower().replace("/", "\\") for c in ART_COLUMNS)
    return key if any(key) else None


def main():
    with open(SOURCE, encoding="utf-8") as f:
        source = json.load(f)
    links = links_of(source["tables"]["ItemDisplayLinkClassic"])
    displays = retail_items.game_table("ItemDisplayInfo")
    items = retail_items.game_table("Item")
    slots = {s for v in retail_items.CLASSIC_SLOTS.values() for s in v}
    worn = set()
    for item_id, i in items.index().items():
        display, inventory_type = items.u32(i, 5), items.u32(i, 6)
        if inventory_type in slots and display:
            worn.add(display)

    index = displays.index()
    by_art = defaultdict(lambda: defaultdict(int))
    for ours, retail in links.items():
        i = index.get(ours)
        key = art_key(displays, i) if i is not None else None
        if key:
            by_art[key][retail] += 1

    # the Eclipse port's displays (work/transmog bb_export.py: ItemDisplayInfo 2,000,000 + retail's display id) are
    # retail's displays converted to 3.3.5: each is linked straight back to the retail display it came from
    from retail_db2 import Tables
    retail_displays = Tables()["ItemDisplayInfo"]
    eclipse = {}
    for ours in sorted(worn - set(links)):
        if ours >= ECLIPSE_BASE and retail_displays.get(ours - ECLIPSE_BASE):
            eclipse[ours] = ours - ECLIPSE_BASE
    links = dict(links)
    links.update(eclipse)

    added = {}
    no_art = 0
    for ours in sorted(worn - set(links)):
        i = index.get(ours)
        key = art_key(displays, i) if i is not None else None
        if not key:
            no_art += 1
            continue
        votes = by_art.get(key)
        if votes:
            added[ours] = max(votes, key=lambda r: (votes[r], -r))

    merged = dict(links)
    merged.update(added)
    out = dict(source)
    # every file the newly linked retail displays draw on any body (retail_items.display_files), beside classic:all's
    tables = Tables()
    file_index = retail_items.build_index(tables)
    files = dict(source["files"])
    before = len(files)
    for retail in sorted(set(eclipse.values()) | set(added.values())):
        for fdid, ext in retail_items.display_files(tables, file_index, retail).items():
            files.setdefault(str(fdid), ext)
    out["files"] = files
    print("files: %d from classic:all, %d added for the new links" % (before, len(files) - before))
    out["tables"] = dict(source["tables"])
    rows = [struct.pack("<2I", ours, retail) for ours, retail in sorted(merged.items())]
    out["tables"]["ItemDisplayLinkClassic"] = retail_items.build(8, rows).hex()
    out["content_links"] = {str(k): v for k, v in sorted(added.items())}
    out["eclipse_links"] = {str(k): v for k, v in sorted(eclipse.items())}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f)
    unlinked = len(worn - set(merged))
    print("worn displays %d: linked by item %d, by Eclipse id %d, by art %d, unlinked %d (of them %d with no art at all)" % (
        len(worn), len(worn & set(links)) - len(eclipse), len(eclipse), len(added), unlinked, no_art))


if __name__ == "__main__":
    main()

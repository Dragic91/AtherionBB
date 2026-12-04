"""Retail's items, their displays and their files for the realm: the one command for retail sets.

  python tools/retail_items.py plan <request>            what the request brings: sets, items, displays, files
  python tools/retail_items.py build <request>           ids through the ledger; the client's tables, the world's
                                                         items, the files' list (work/retail_items_<request>.json)
  python tools/retail_items.py pack <request> <archive>  the tables (and the items' icons) into <archive>
  python tools/retail_items.py files <request> <archive-stem>
                                                         every file the displays draw, fetched and packed under
                                                         4 GiB per archive: <stem>-1.MPQ, <stem>-2.MPQ, ...

Requests: `midnight` (every transmog set of Midnight, TransmogSet.ExpansionID 11), `set:<TransmogSetID>,...`,
`classic:<slot>,...` (the realm's own items of those slots -- head, shoulder, ... -- drawn as retail draws them).

A classic request adds no item and no display: retail kept the realm's items under their ids, and draws each with its
own display of the item (its ItemModifiedAppearance as it drops); the realm's display of the item is linked to it
(DBFilesClient\\Atherion\\ItemDisplayLinkClassic.dbc, the realm's display id -> retail's), so a classic helm on a
retail body is retail's helm for that race and sex, set on the head as retail sets it. A display several items share
takes the retail display most of them have.

What a display becomes (AGENTS.md, "Retail content"): the client keeps retail's own ItemDisplayInfo and draws it
natively (Retail/ItemDisplays.cpp) -- its section textures, models and their textures chosen per race, sex and class
from retail's tables. The realm's records only name it:
  * ItemDisplayInfo (the client's 3.3.5 table, appendix DBFilesClient\\Atherion\\ItemDisplayInfo.dbc): one row per
    retail display under our id -- its geoset groups (retail's first three), its icon, a marker name where it has a
    model ("R<retail id>") or a section texture ("R"), so 3.3.5's dressing goes to the slots retail's has;
  * ItemDisplayLink (DBFilesClient\\Atherion\\ItemDisplayLink.dbc): our display id -> retail's;
  * Item (appendix DBFilesClient\\Atherion\\Item.dbc) and item_template (out/sql/world_retail_items_<request>.sql):
    every item under our id (retail's own id when the realm has no item of it), its class, slot and display.
An item of the request is every one a set of it names. Retail draws an item as each of its appearances
(ItemModifiedAppearance: as it drops, its Heroic, Mythic, Raid Finder ... looks) and its wardrobe collects each; a
3.3.5 item has one display, so the realm's item is retail's item as it drops (its first appearance the wardrobe
collects: modifier 0 first, then OrderIndex) and each other such appearance is an item of its own, the same item
drawn that way (item_variants; retail_wardrobe.py makes each the source of its appearance).
Ids come from the ledger (pipeline/ledger/*.tsv, `retail:<item>` -> ours, `retail:<item>:<ItemModifiedAppearanceID>`
-> ours for an item's other appearances): a display gets the next id above every display in use; an id is never
reused or renumbered. The files are Blizzard's, unchanged, at FileData\\<id>.<ext>.
"""
import json
import os
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_files  # noqa: E402
from dbc import Dbc, StringBlock, build  # noqa: E402
from paths import GAME_DATA, OUT, ROOT, WORK  # noqa: E402

LEDGER = os.path.join(ROOT, "ledger")
SQL_OUT = os.path.join(OUT, "sql")
APPENDIX = "DBFilesClient\\Atherion\\"
EXPANSIONS = {"midnight": 11}
# a classic request's slots: Item.dbc InventoryType values (chest and robe one slot)
CLASSIC_SLOTS = {"head": (1,), "shoulder": (3,), "shirt": (4,), "chest": (5, 20), "waist": (6,), "legs": (7,),
                 "feet": (8,), "wrist": (9,), "hands": (10,), "back": (16,), "tabard": (19,),
                 # one-hand, shield, ranged, two-hand, main hand, off hand, held in the off hand, thrown, wand / gun
                 "weapon": (13, 14, 15, 17, 21, 22, 23, 25, 26)}
ITEM_DISPLAY_COLUMNS = 25   # 3.3.5 ItemDisplayInfo
ITEM_COLUMNS = 8            # 3.3.5 Item
RETAIL_INVALID = (6, 9)     # Enum.TransmogSource CantCollect, NotValidForTransmog: retail's wardrobe collects none


# --- the ledger -----------------------------------------------------------------------------------------------------

class Ledger:
    """source key -> our id, kept in pipeline/ledger/<name>.tsv; new ids are dense above `floor`."""

    def __init__(self, name):
        self.path = os.path.join(LEDGER, name + ".tsv")
        self.ids = {}
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    if line.strip() and not line.startswith("#"):
                        key, value = line.rstrip("\n").split("\t")
                        self.ids[key] = int(value)
        self.added = []

    def get(self, key, floor, taken, prefer=None):
        if key in self.ids:
            return self.ids[key]
        used = set(self.ids.values()) | taken
        if prefer and prefer not in used:
            value = prefer
        else:
            value = max([floor] + [v for v in used if v >= floor]) + 1
        self.ids[key] = value
        self.added.append(key)
        return value

    def save(self):
        os.makedirs(LEDGER, exist_ok=True)
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            f.write("# source\tour id (pipeline/tools/retail_items.py; never renumber, never reuse)\n")
            for key, value in sorted(self.ids.items(), key=lambda kv: kv[1]):
                f.write("%s\t%d\n" % (key, value))


# --- the realm's current tables (the game's archives, the appendix excluded) -------------------------------------

def client_archives(listfile=True):
    """The game's archives as the client searches them, first the one it reads (Client.cpp OpenArchives, PatchFiles.cpp): retail-game.MPQ, opened
    last at the highest priority; Atherion's own, Data\\Atherion\\*.MPQ, sorted by path, descending; then the patches Data\\patch-?.MPQ and
    Data\\enUS\\patch-enUS-?.MPQ sorted the same way; then Data\\patch.MPQ and Data\\enUS\\patch-enUS.MPQ; then the base archives of s_archives, in its
    order. An archive of neither list (backup-enUS, base-enUS) the client never opens."""
    from storm import Archive
    data = GAME_DATA
    locale = os.path.join(data, "enUS")

    def matching(folder, prefix, single):
        names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
        return [os.path.join(folder, n) for n in names if n.lower().endswith(".mpq") and n.lower().startswith(prefix)
                and (not single or len(n) == len(prefix) + len("?.mpq"))]

    def client_name(p):
        """The string PatchFiles.cpp sorts: Data\\... for the game's own, the full path as given for ATHERION_EXTRA_ARCHIVES' (so a folder on E: sorts
        above Data\\, one on C: below it, as the client's). Not relpath: across drives it raises, and a pack was skipped (LR45)"""
        full = os.path.abspath(p)
        root = os.path.abspath(data)
        if full.lower().startswith(root.lower() + os.sep):
            return ("Data" + full[len(root):]).replace("/", "\\").lower()
        return full.replace("/", "\\").lower()

    def by_path(paths):
        return sorted(paths, key=client_name, reverse=True)

    own = by_path(matching(os.path.join(data, "Atherion"), "", False))
    # Bronzebeard (coa64 PatchFiles.cpp): Data\patch-*.MPQ, multi-letter names included (patch-CA, patch-ZYBB)
    patches = by_path(matching(data, "patch-", False) + matching(locale, "patch-enus-", True))
    rest = [os.path.join(data, "patch.MPQ"), os.path.join(locale, "patch-enUS.MPQ")]
    game = [p for p in own if os.path.basename(p).lower() == "retail-game.mpq"]
    own = [p for p in own if p not in game]
    # Not deployed yet: a test with packs from a folder, read as Data\Atherion's (ATHERION_EXTRA_ARCHIVES, PatchFiles.cpp, is the client's same way)
    extra = os.environ.get("ATHERION_EXTRA_ARCHIVES")
    if extra and os.path.isdir(extra):
        own = by_path(own + matching(extra, "", False))
    base = [os.path.join(data, n) for n in ("interface.MPQ", "misc.MPQ", "model.MPQ", "texture.MPQ", "terrain.MPQ", "wmo.MPQ", "sound.MPQ", "fonts.MPQ", "dbc.MPQ",
                                            "speech.MPQ", "expansionloc.MPQ", "lichkingloc.MPQ", "expansionspeech.MPQ", "lichkingspeech.MPQ", "expansion.MPQ",
                                            "lichking.MPQ", "common.MPQ", "common-2.MPQ")] + \
        [os.path.join(locale, n) for n in ("locale-enUS.MPQ", "speech-enUS.MPQ", "expansion-locale-enUS.MPQ", "lichking-locale-enUS.MPQ",
                                           "expansion-speech-enUS.MPQ", "lichking-speech-enUS.MPQ")] + [os.path.join(data, "development.MPQ")]
    # Bronzebeard (coa64 Client.cpp OpenArchives): Data\Atherion opens under the base archives, the game's files win
    opened = []
    for p in game + patches + rest + base + own:
        if not os.path.exists(p):
            continue
        try:
            opened.append(Archive(p, listfile))
        except OSError as e:  # an archive being written (a pack in progress) is not the client's yet
            print("  (skipped %s: %s)" % (p, e))
    return opened


_client_archives = []


def game_table(name):
    """The table the client reads (its own, never the appendix DBFilesClient\\Atherion\\)."""
    if not _client_archives:
        _client_archives.extend(client_archives(listfile=False))
    for archive in _client_archives:
        data = archive.read("DBFilesClient\\" + name + ".dbc")
        if data is not None:
            return Dbc(data)
    raise SystemExit("the game's archives hold no %s.dbc" % name)


def world_item_entries():
    """Every item_template entry of the world database; None when it is not asked (only with ATHERION_WORLD_DB=1:
    the pipeline does not read the database's credentials on its own)."""
    if os.environ.get("ATHERION_WORLD_DB") != "1":
        print("  (world database not read; new item ids go above every id the ledger and the client know)")
        return None
    try:
        import pymysql
        conn = pymysql.connect(host="127.0.0.1", port=3308, user="root", password=__import__("os").environ["ATHERION_DB_PASSWORD"], database="ale_world")
        with conn.cursor() as cur:
            cur.execute("SELECT entry FROM item_template")
            return {row[0] for row in cur.fetchall()}
    except Exception as e:  # noqa: BLE001 -- the world is optional: the ledger still avoids the client's ids
        print("  (world database not read: %s; item ids avoid the client's Item.dbc only)" % e)
        return set()


# --- retail's side --------------------------------------------------------------------------------------------------

def listfile_names(prefix, suffixes=None):
    """fileDataID -> name of the community listfile, those under `prefix`; with `suffixes` (a tuple) only those endings: the whole file holds millions of rows"""
    path = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    out = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if name.startswith(prefix) and fdid.isdigit() and (not suffixes or name.endswith(suffixes)):
                out[int(fdid)] = name
    return out


def item_variants(tables, item_ids=None):
    """retail item id -> its appearances the wardrobe collects (ItemModifiedAppearance rows), as the item drops first:
    modifier 0, then OrderIndex, then id. Only those of `item_ids` when given. An item none of whose appearances the
    wardrobe collects (NotValidForTransmog, CantCollect) is drawn as it drops all the same: its first appearance, alone
    (an item to wear, no source of the wardrobe's)."""
    out, kept = defaultdict(list), defaultdict(list)
    for row in tables["ItemModifiedAppearance"]:
        if item_ids is None or row["ItemID"] in item_ids:
            (kept if row["TransmogSourceTypeEnum"] in RETAIL_INVALID else out)[row["ItemID"]].append(row)
    order = lambda r: (r["ItemAppearanceModifierID"] != 0, r["OrderIndex"], r["ID"])
    for rows in out.values():
        rows.sort(key=order)
    if item_ids is not None:
        for item, rows in kept.items():
            if item not in out:
                out[item] = sorted(rows, key=order)[:1]
    return out


def variant_key(item_id, ima, first):
    """the ledger's key of an item's appearance: the item's own for its first, its own for every other"""
    return "retail:%d" % item_id if first else "retail:%d:%d" % (item_id, ima["ID"])


# Legion Remix's items and sets: ItemNameDescription "Legion Remix" and its chapters (retail's item labels)
REMIX_LABELS = ("Legion Remix",)
TRANSMOG_SOURCE_TRADING_POST = 10   # Enum.TransmogSource.TradingPost


def drawn_items(tables):
    """retail item id -> True for every item with an appearance the wardrobe collects that has a display"""
    ia = tables["ItemAppearance"]
    out = set()
    for row in tables["ItemModifiedAppearance"]:
        a = ia.get(row["ItemAppearanceID"])
        if a and a["ItemDisplayInfoID"] and row["TransmogSourceTypeEnum"] not in RETAIL_INVALID:
            out.add(row["ItemID"])
    return out


def resolve(tables, request):
    """sets, their items (retail item id -> set ids) and every item's appearances (item_variants) that have a
    display. A request is one or more selectors joined by '+':
      midnight             every transmog set of an expansion named in EXPANSIONS
      set:<id>,...         those transmog sets
      expansion:<id>       every item of that expansion (ItemSparse.ExpansionID) with an appearance, and every set
                           of the expansion (TransmogSet.ExpansionID) with all its pieces
      expansion-items:<id> every item of that expansion with an appearance the realm has not got (neither the game's
                           nor one the ledger has ported), without sets: what set requests left out
      named-items          every armour and weapon retail names (an ItemSparse record) and draws (an appearance with a
                           display) that the realm has not got, whatever retail's wardrobe says of its appearance --
                           the pieces it keeps from the wardrobe (NotValidForTransmog, CantCollect) are items all the
                           same, some of them named by retail's sets; the wardrobe still collects as retail's does
      tradingpost          every item the Trading Post sells (an appearance of TransmogSource TradingPost)
      legionremix          every item and set labelled Legion Remix (its ItemNameDescription)"""
    set_rows = {s["ID"]: s for s in tables["TransmogSet"]}
    ima, ia = tables["ItemModifiedAppearance"], tables["ItemAppearance"]
    set_ids, chosen = set(), set()
    drawn = None
    for selector in request.split("+"):
        if selector in EXPANSIONS:
            set_ids |= {s["ID"] for s in set_rows.values() if s["ExpansionID"] == EXPANSIONS[selector]}
        elif selector.startswith("set:"):
            set_ids |= {int(x) for x in selector[4:].split(",")}
        elif selector.startswith("expansion-items:"):
            expansion = int(selector[len("expansion-items:"):])
            drawn = drawn if drawn is not None else drawn_items(tables)
            have = set(game_table("Item").ids()) | {int(k.split(":")[1]) for k in Ledger("items").ids
                                                     if k.startswith("retail:")}
            chosen |= {r["ID"] for r in tables["ItemSparse"]
                       if r["ExpansionID"] == expansion and r["ID"] in drawn and r["ID"] not in have}
        elif selector == "named-items":
            have = set(game_table("Item").ids()) | {int(k.split(":")[1]) for k in Ledger("items").ids
                                                     if k.startswith("retail:")}
            kinds = {r["ID"]: r for r in tables["Item"]}
            displayed = {r["ItemID"] for r in ima
                         if ia.get(r["ItemAppearanceID"]) and ia.get(r["ItemAppearanceID"])["ItemDisplayInfoID"]}
            chosen |= {r["ID"] for r in tables["ItemSparse"]
                       if r["ID"] not in have and r["ID"] in displayed and r["ID"] in kinds
                       and kinds[r["ID"]]["ClassID"] in (2, 4) and kinds[r["ID"]]["InventoryType"]}
        elif selector.startswith("expansion:"):
            expansion = int(selector[len("expansion:"):])
            drawn = drawn if drawn is not None else drawn_items(tables)
            chosen |= {r["ID"] for r in tables["ItemSparse"] if r["ExpansionID"] == expansion and r["ID"] in drawn}
            # and every set of the expansion, whatever expansion its pieces' items name
            set_ids |= {s["ID"] for s in set_rows.values() if s["ExpansionID"] == expansion}
        elif selector == "tradingpost":
            chosen |= {r["ItemID"] for r in ima if r["TransmogSourceTypeEnum"] == TRANSMOG_SOURCE_TRADING_POST}
        elif selector == "legionremix":
            labels = {r["ID"] for r in tables["ItemNameDescription"]
                      if any(str(r.get("Description_lang", "")).startswith(l) for l in REMIX_LABELS)}
            drawn = drawn if drawn is not None else drawn_items(tables)
            chosen |= {r["ID"] for r in tables["ItemSparse"] if r["ItemNameDescriptionID"] in labels and r["ID"] in drawn}
            set_ids |= {s["ID"] for s in set_rows.values() if s["ItemNameDescriptionID"] in labels}
        else:
            raise SystemExit("unknown request %r" % selector)
    items = defaultdict(set)
    for item in chosen:
        items[item]
    for row in tables["TransmogSetItem"]:
        m = ima.get(row["ItemModifiedAppearanceID"])
        if not m:
            continue
        if row["TransmogSetID"] in set_ids:
            items[m["ItemID"]].add(row["TransmogSetID"])
        elif m["ItemID"] in chosen:
            # a set all of whose pieces are chosen items comes with them
            items[m["ItemID"]].add(row["TransmogSetID"])
    pieces = defaultdict(set)
    for row in tables["TransmogSetItem"]:
        m = ima.get(row["ItemModifiedAppearanceID"])
        if m:
            pieces[row["TransmogSetID"]].add(m["ItemID"])
    for item, sets_of in items.items():
        for s in list(sets_of):
            if s not in set_ids and not pieces[s] <= set(items):
                sets_of.discard(s)
    set_ids |= {s for sets_of in items.values() for s in sets_of}
    sets = [set_rows[s] for s in sorted(set_ids) if s in set_rows]
    variants = {}
    for item_id, rows in item_variants(tables, set(items)).items():
        drawn = [r for r in rows if ia.get(r["ItemAppearanceID"]) and ia.get(r["ItemAppearanceID"])["ItemDisplayInfoID"]]
        if drawn:
            variants[item_id] = drawn
    items = {i: s for i, s in items.items() if i in variants}
    return sets, items, variants


def classic_links(tables, request):
    """The realm's displays of its own items in the request's slots -> retail's display of those items (the item as
    it drops); a display several items share takes the retail display most of them have."""
    slots = set()
    names = request[len("classic:"):].split(",")
    if names == ["all"]:
        names = sorted(CLASSIC_SLOTS)
    for name in names:
        if name not in CLASSIC_SLOTS:
            raise SystemExit("unknown slot %r (%s)" % (name, ", ".join(sorted(CLASSIC_SLOTS))))
        slots.update(CLASSIC_SLOTS[name])
    items = game_table("Item")
    by_item = defaultdict(list)
    for row in tables["ItemModifiedAppearance"]:
        by_item[row["ItemID"]].append(row)
    votes = defaultdict(lambda: defaultdict(int))
    # Bronzebeard: Ascension reused item ids retail later gave other items (19,499 worn items: a cape's id is a retail
    # knife's). An item votes only when retail's item of its id is worn in the same slot group, and the display drawn
    # has a model exactly where ours has one; else its display is linked by art or not at all.
    retail_slot = {r["ID"]: r["InventoryType"] for r in tables["Item"]}
    ours_rows = game_table("ItemDisplayInfo")
    ours_index = ours_rows.index()

    def slot_group(inv):
        return {20: 5, 13: 21, 21: 21, 22: 21, 23: 21, 15: 26, 26: 26, 25: 26}.get(inv, inv)

    def has_model(display_id):
        j = ours_index.get(display_id)
        return j is not None and ours_rows.u32(j, 1) != 0 and bool(ours_rows.str(j, 1))
    for item_id, i in items.index().items():
        display, inventory_type = items.u32(i, 5), items.u32(i, 6)
        if inventory_type not in slots or not display:
            continue
        rows = sorted(by_item.get(item_id, []), key=lambda r: (r["ItemAppearanceModifierID"] != 0, r["OrderIndex"]))
        appearance = tables["ItemAppearance"].get(rows[0]["ItemAppearanceID"]) if rows else None
        retail = appearance["ItemDisplayInfoID"] if appearance else 0
        rd = tables["ItemDisplayInfo"].get(retail) if retail else None
        if not rd or slot_group(retail_slot.get(item_id, -1)) != slot_group(inventory_type):
            continue
        if inventory_type in (1, 3, 13, 14, 15, 17, 21, 22, 23, 25, 26) and bool(rd["ModelResourcesID"][0]) != has_model(display):
            continue
        votes[display][retail] += 1
    return {ours: max(counts, key=lambda r: (counts[r], -r)) for ours, counts in sorted(votes.items())}


def build_classic(request):
    from retail_db2 import Tables
    tables = Tables()
    links = classic_links(tables, request)
    index = build_index(tables)
    files = {}
    for retail in set(links.values()):
        files.update(display_files(tables, index, retail))
    os.makedirs(WORK, exist_ok=True)
    out = {
        "request": request,
        "tables": {"ItemDisplayLinkClassic": build(8, [struct.pack("<2I", ours, retail) for ours, retail in links.items()]).hex()},
        "icons": {},
        "files": {str(k): v for k, v in sorted(files.items())},
    }
    with open(os.path.join(WORK, "retail_items_%s.json" % request.replace(":", "_").replace(",", "_")), "w", encoding="utf-8") as f:
        json.dump(out, f)
    print("%s: %d of the realm's displays linked to %d of retail's, %d files (%d models)" % (
        request, len(links), len(set(links.values())), len(files), sum(1 for e in files.values() if e == "m2")))


def variant_display(tables, ima):
    return tables["ItemAppearance"].get(ima["ItemAppearanceID"])["ItemDisplayInfoID"]


def display_files(tables, index, display_id):
    """Every file a display can draw on any body: section textures, models, model textures."""
    d = tables["ItemDisplayInfo"].get(display_id)
    files = {}
    if not d:
        return files
    for material in index["materials"].get(display_id, []):
        for f in index["textures"].get(material, []):
            files[f] = "blp"
    # resource 0 is none (the rows filed under it name no display's files)
    for res in d["ModelResourcesID"]:
        for f in index["models"].get(res, []) if res else []:
            files[f] = "m2"
    for mat in d["ModelMaterialResourcesID"]:
        for f in index["textures"].get(mat, []) if mat else []:
            files[f] = "blp"
    # the models' textures of every other type (ItemDisplayInfoModelMatRes: a glow, an emissive mask, ...)
    for mat in index["model_materials"].get(display_id, []):
        for f in index["textures"].get(mat, []):
            files[f] = "blp"
    return files


def build_index(tables):
    index = {"materials": defaultdict(list), "textures": defaultdict(list), "models": defaultdict(list),
             "sections": defaultdict(set), "model_materials": defaultdict(list)}
    for r in tables["ItemDisplayInfoModelMatRes"]:
        index["model_materials"][r["ItemDisplayInfoID"]].append(r["MaterialResourcesID"])
    for r in tables["ItemDisplayInfoMaterialRes"]:
        index["materials"][r["ItemDisplayInfoID"]].append(r["MaterialResourcesID"])
        index["sections"][r["ItemDisplayInfoID"]].add(r["ComponentSection"])
    for r in tables["TextureFileData"]:
        if r["UsageType"] == 0:
            index["textures"][r["MaterialResourcesID"]].append(r["FileDataID"])
    for r in tables["ModelFileData"]:
        index["models"][r["ModelResourcesID"]].append(r["FileDataID"])
    return index


def plan(request):
    from retail_db2 import Tables
    tables = Tables()
    sets, items, variants = resolve(tables, request)
    displays = sorted({variant_display(tables, v) for rows in variants.values() for v in rows})
    index = build_index(tables)
    files = {}
    for d in displays:
        files.update(display_files(tables, index, d))
    return tables, index, sets, items, variants, displays, files


# --- build ----------------------------------------------------------------------------------------------------------

def display_row(our_id, d, sections, icon, strings):
    """A 3.3.5 ItemDisplayInfo row for retail display `d`: markers where it has models, model textures (a cape has
    only its texture: 3.3.5 puts a cape's on the body only when its row names one) and section textures."""
    models = ["R%d" % d["ID"] if res else "" for res in d["ModelResourcesID"]]
    # a pair of shoulders in one resource is two models (its positions)
    if models[0] and not models[1]:
        models[1] = models[0]
    model_textures = ["R" if mat else "" for mat in d["ModelMaterialResourcesID"]]
    geosets = [max(0, g) for g in d["GeosetGroup"][:3]]
    texture = ["R" if s in sections else "" for s in range(8)]
    values = [our_id, strings.add(models[0]), strings.add(models[1]), strings.add(model_textures[0]),
              strings.add(model_textures[1]), strings.add(icon), 0,
              geosets[0], geosets[1], geosets[2], 0, 0, 0, 0, 0] + [strings.add(t) for t in texture] + [0, 0]
    assert len(values) == ITEM_DISPLAY_COLUMNS
    return struct.pack("<%dI" % ITEM_DISPLAY_COLUMNS, *values)


def build_request(request):
    tables, index, sets, items, variants, displays, files = plan(request)
    current_displays = game_table("ItemDisplayInfo")
    current_items = game_table("Item")
    display_ledger, item_ledger = Ledger("item_displays"), Ledger("items")
    display_floor = max(current_displays.ids())
    # an id the realm's client or its world already knows is taken; unread, the world may hold any id, so no item
    # keeps retail's id (each goes above every id known)
    world = world_item_entries()
    item_taken = set(current_items.ids()) | (world or set())
    # an item 3.3.5 has (its own Item.dbc row: the Trading Post's Tabard of Frost) is 3.3.5's, drawn with retail's
    # look through the classic link (build_classic); never a second item of it. A copy an earlier build gave one is
    # removed from the realm's world.
    classic = set(current_items.ids())
    removed = sorted(item_ledger.ids[variant_key(i, ima, n == 0)] for i in items if i in classic
                     for n, ima in enumerate(variants[i]) if variant_key(i, ima, n == 0) in item_ledger.ids)

    icons = listfile_names("interface/icons/")
    item_rows = tables["Item"]
    sparse = tables["ItemSparse"]

    display_ids = {d: display_ledger.get("retail:%d" % d, display_floor, set(current_displays.ids())) for d in displays}
    # each item's appearances: (retail item, its ItemModifiedAppearance, our item id); the item as it drops keeps
    # retail's id where it is free
    realm = []
    for item_id in sorted(items):
        if item_id in classic:
            continue
        for n, ima in enumerate(variants[item_id]):
            key = variant_key(item_id, ima, n == 0)
            ours = item_ledger.get(key, max(item_taken), item_taken, prefer=item_id if n == 0 and world is not None else None)
            item_taken.add(ours)
            realm.append((item_id, ima, ours))

    # a display's icon: its first appearance's (ItemAppearance.DefaultIconFileDataID; the item's own when the
    # appearance names none), by its listfile name, else by its FileDataID
    display_icon = {}
    for item_id, ima, _ in realm:
        row = item_rows.get(item_id)
        icon = tables["ItemAppearance"].get(ima["ItemAppearanceID"])["DefaultIconFileDataID"] or (row["IconFileDataID"] if row else 0)
        if not icon:
            continue
        name = icons.get(icon, "")
        name = os.path.splitext(os.path.basename(name))[0] if name else "FileData%d" % icon
        display_icon.setdefault(variant_display(tables, ima), (name, icon))

    strings = StringBlock()
    rows = []
    for d in displays:
        rec = tables["ItemDisplayInfo"].get(d)
        if rec:
            rows.append(display_row(display_ids[d], rec, index["sections"].get(d, set()), display_icon.get(d, ("", 0))[0], strings))
    link = [struct.pack("<2I", display_ids[d], d) for d in displays if tables["ItemDisplayInfo"].get(d)]

    item_dbc, sql_rows = [], []
    for item_id, ima, ours in realm:
        row, sp = item_rows.get(item_id), sparse.get(item_id)
        if not row:
            continue
        disp = display_ids.get(variant_display(tables, ima), 0)
        item_dbc.append(struct.pack("<8i", ours, row["ClassID"], row["SubclassID"], row["Sound_override_subclassID"],
                                    row["Material"], disp, row["InventoryType"], row["SheatheType"]))
        name = (sp["Display_lang"] if sp else "") or "Item %d" % item_id
        quality = min(sp["OverallQualityID"], 7) if sp and "OverallQualityID" in sp else 4
        sql_rows.append("(%d,%d,%d,%d,%s,%d,%d,1,%d,-1,-1,1,0,1,%d,%d,'',12340)" % (
            ours, row["ClassID"], row["SubclassID"], row["Sound_override_subclassID"], sql_str(name[:255]), disp,
            quality, row["InventoryType"], row["Material"], row["SheatheType"]))

    os.makedirs(WORK, exist_ok=True)
    out = {
        "request": request,
        "tables": {
            "ItemDisplayInfo": (build(ITEM_DISPLAY_COLUMNS * 4, rows, strings.bytes())).hex(),
            "ItemDisplayLink": build(8, link).hex(),
            "Item": build(ITEM_COLUMNS * 4, item_dbc).hex(),
        },
        "icons": {name: fdid for name, fdid in display_icon.values() if name and fdid},
        "files": {str(k): v for k, v in sorted(files.items())},
    }
    with open(os.path.join(WORK, "retail_items_%s.json" % request.replace(":", "_")), "w", encoding="utf-8") as f:
        json.dump(out, f)

    os.makedirs(SQL_OUT, exist_ok=True)
    sql = os.path.join(SQL_OUT, "world_retail_items_%s.sql" % request.replace(":", "_"))
    with open(sql, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Retail's items of request %s (pipeline/tools/retail_items.py): inserted, or brought up to date.\n" % request)
        f.write("SET NAMES utf8mb4;\nSTART TRANSACTION;\n")
        for start in range(0, len(removed), 2000):
            f.write("DELETE FROM `item_template` WHERE `entry` IN (%s);\n" % ",".join(map(str, removed[start:start + 2000])))
        cols = ("(`entry`,`class`,`subclass`,`SoundOverrideSubclass`,`name`,`displayid`,`Quality`,`BuyCount`,"
                "`InventoryType`,`AllowableClass`,`AllowableRace`,`ItemLevel`,`RequiredLevel`,`stackable`,`Material`,"
                "`sheath`,`description`,`VerifiedBuild`)")
        update = ("ON DUPLICATE KEY UPDATE `class`=VALUES(`class`),`subclass`=VALUES(`subclass`),"
                  "`name`=VALUES(`name`),`displayid`=VALUES(`displayid`),`Quality`=VALUES(`Quality`),"
                  "`InventoryType`=VALUES(`InventoryType`),`Material`=VALUES(`Material`),`sheath`=VALUES(`sheath`)")
        for start in range(0, len(sql_rows), 2000):
            f.write("INSERT INTO `item_template` %s VALUES\n" % cols)
            f.write(",\n".join(sql_rows[start:start + 2000]))
            f.write("\n%s;\n" % update)
        f.write("COMMIT;\n")

    display_ledger.save()
    item_ledger.save()
    print("%s: %d sets, %d items (%d new ids; %d of 3.3.5's left to it, %d copies removed), %d displays (%d new ids), "
          "%d files; %s" % (request, len(sets), len(item_dbc), len(item_ledger.added), sum(1 for i in items if i in classic),
                            len(removed), len(rows), len(display_ledger.added), len(files), sql))


def sql_str(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "") + "'"


def load_build(request):
    with open(os.path.join(WORK, "retail_items_%s.json" % request.replace(":", "_").replace(",", "_")), encoding="utf-8") as f:
        return json.load(f)


def pack_tables(request, archive):
    import storm
    data = load_build(request)
    files = [(APPENDIX + name + ".dbc", bytes.fromhex(hexed)) for name, hexed in data["tables"].items()]
    missing = retail_cdn.fetch(list(data["icons"].values()))
    for name, fdid in sorted(data["icons"].items()):
        if fdid not in missing and os.path.exists(retail_cdn.path(fdid)):
            with open(retail_cdn.path(fdid), "rb") as f:
                files.append(("Interface\\Icons\\%s.blp" % name, f.read()))
    storm.write_archive(archive, files)
    print("%s: %d tables, %d icons" % (archive, len(data["tables"]), len(files) - len(data["tables"])))


def merge_tables(out, archives):
    """The appendix names are one per table (WowClientDB.h LoadAppendix: DBFilesClient\\Atherion\\Item.dbc, then .2 to .16) and an archive's copy
    hides the same name in an archive below it (PatchFiles.cpp), so each `pack` of its own left only the highest of retail-items-tables,
    -named-tables, -extra-tables for the client: 3,334 of the realm's items and 1,020 of its displays in no table. One archive above them all holds
    the union, first archive first; a row's id once. Offline check: pipeline/tools/offline/check_archives.py, check_realm.py."""
    import storm
    string_columns = {"ItemDisplayInfo": set(range(1, 7)) | set(range(15, 23))}
    files = []
    for table in ("Item", "ItemDisplayInfo", "ItemDisplayLink"):
        seen = {}
        block = StringBlock()
        strings = string_columns.get(table, set())
        fields = size = None
        for path in archives:
            with storm.Archive(path) as archive:
                data = archive.read(APPENDIX + table + ".dbc")
            if data is None:
                continue
            source = Dbc(data)
            if fields is None:
                fields, size = source.fields, source.record_size
            elif (fields, size) != (source.fields, source.record_size):
                raise SystemExit("%s in %s: %d columns of %d bytes, not %d of %d" % (table, path, source.fields, source.record_size, fields, size))
            for i in range(source.count):
                row_id = source.u32(i, 0)
                if row_id in seen:
                    continue
                values = list(struct.unpack_from("<%dI" % fields, source.row(i)))
                for column in strings:
                    values[column] = block.add(source.str(i, column))
                seen[row_id] = struct.pack("<%dI" % fields, *values)
        files.append((APPENDIX + table + ".dbc", build(size, [seen[k] for k in sorted(seen)], bytes(block.data))))
        print("%s: %d rows from %d archives" % (table, len(seen), len(archives)))
    storm.write_archive(out, files)
    print("%s: %d tables" % (out, len(files)))


def held_names(skip):
    """The names (lower case) every archive matching a glob of `skip` holds: files packed already are not again."""
    import glob
    import storm
    names = set()
    for pattern in skip:
        for path in glob.glob(pattern):
            with storm.Archive(path) as archive:
                names.update(n.lower().replace("/", "\\") for n in archive.names())
    return names


def pack_files(request, stem, skip=()):
    data = load_build(request)
    held = held_names(skip)
    closure = retail_files.Closure()
    for fdid, ext in data["files"].items():
        if retail_files.name(int(fdid), ext).lower() not in held:
            closure.add(int(fdid), ext)
    failed = closure.fetch()
    if failed:
        print("  %d files the CDN could not give (first: %s)" % (len(failed), sorted(failed.items())[:3]))
    import storm
    limit = 3_800_000_000
    part, batch, size = 1, [], 0
    names = sorted(closure.files.items())
    for fdid, ext in names:
        if retail_files.name(fdid, ext).lower() in held:
            continue
        src = retail_files.source(fdid, ext)
        if not src:
            continue
        length = os.path.getsize(src)
        if batch and size + length > limit:
            write_part(stem, part, batch)
            part, batch, size = part + 1, [], 0
        batch.append((fdid, ext, src))
        size += length
    if batch:
        write_part(stem, part, batch)


def write_part(stem, part, batch):
    import storm
    files = []
    for fdid, ext, src in batch:
        with open(src, "rb") as f:
            files.append((retail_files.name(fdid, ext), f.read()))
    path = "%s-%d.MPQ" % (stem, part)
    storm.write_archive(path, files)
    print("%s: %d files, %.1f MiB" % (path, len(files), sum(len(d) for _, d in files) / 1048576.0))


def main():
    args = sys.argv[1:]
    if len(args) >= 2 and args[0] == "plan":
        tables, index, sets, items, variants, displays, files = plan(args[1])
        print("%s: %d sets, %d items (%d appearances), %d displays, %d files (%d models, %d textures)" % (
            args[1], len(sets), len(items), sum(len(v) for v in variants.values()), len(displays), len(files),
            sum(1 for e in files.values() if e == "m2"), sum(1 for e in files.values() if e == "blp")))
    elif len(args) >= 2 and args[0] == "build" and args[1].startswith("classic:"):
        build_classic(args[1])
    elif len(args) >= 2 and args[0] == "build":
        build_request(args[1])
    elif len(args) >= 3 and args[0] == "pack":
        pack_tables(args[1], args[2])
    elif len(args) >= 3 and args[0] == "merge-tables":
        merge_tables(args[1], args[2:])
    elif len(args) >= 3 and args[0] == "files":
        # --skip <glob> ...: files those archives hold already are left out
        skip = args[args.index("--skip") + 1:] if "--skip" in args else []
        pack_files(args[1], args[2], skip)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

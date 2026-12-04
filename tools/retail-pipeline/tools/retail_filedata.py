"""Retail names a file by its FileDataID (a pet's icon, an item's, a texture its code sets by number); the client keeps
files by path. Atherion\\FileDataPaths.txt maps each id to its path for every interface file retail's listfile names
that the client's archives hold (Atherion's retail art or the game's own, at the path retail has it), and the client
reads FileData\\<id>.<ext> through it (System_SFile2::FindFile) when no file is kept under that name.

The retail files the realm's own data names that no archive holds -- the icons of its companions' species
(BattlePetSpecies.IconFileDataID), of the journal spells the client answers natively (the random favourite mount and
pet), of the wardrobe's hidden appearances and illusions (retail_wardrobe.icon_file_ids) and of an outfit without an
icon of its own (retail's transmogrifier icon) -- are fetched from retail's CDN and packed here at their listfile paths,
so they are among those mapped.

  python tools/retail_filedata.py          write Data\\Atherion\\retail-filedata.MPQ

One line a file, "<id> <path>" (lower case, backslashes), sorted by id.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_cdn  # noqa: E402
import retail_db2  # noqa: E402
import retail_wardrobe  # noqa: E402
from storm import Archive, write_archive  # noqa: E402

ARCHIVE = os.path.join(paths.GAME_DATA, "Atherion", "retail-filedata.MPQ")
NAME = "Atherion\\FileDataPaths.txt"
COLLECTION_DATA = os.path.join(paths.ROOT, "..", "client", "WoW", "Source", "Retail", "Wardrobe", "CollectionData.inc")

# Retail's spells whose effect the client answers itself (GameApi.cpp kInterfaceSpells: the random favourites,
# Equip Transmog Outfit): their icons
NATIVE_SPELLS = (150544, 243819, 1247613)
# An outfit's icon when it has none of its own (TransmogApi.cpp PushOutfitIcon): interface/minimap/tracking/transmogrifier
OUTFIT_ICON = 1598183


def held():
    """Every file name the client's archives hold, lower case with backslashes."""
    names = set()
    archives = (glob.glob(os.path.join(paths.GAME_DATA, "Atherion", "*.MPQ")) +
                glob.glob(os.path.join(paths.GAME_DATA, "*.MPQ")) +
                glob.glob(os.path.join(paths.GAME_DATA, "enUS", "*.MPQ")))
    for path in archives:
        if os.path.normcase(path) == os.path.normcase(ARCHIVE):
            continue
        with Archive(path) as archive:
            names.update(name.lower().replace("/", "\\") for name in archive.names())
    return names


def wanted():
    """The retail files the realm's data names by id."""
    tables = retail_db2.Tables()
    with open(COLLECTION_DATA) as f:
        text = f.read()
    companions = text[text.index("kRealmCompanions"):]
    species = {int(m.group(1)) for m in re.finditer(r"\{ \d+, (\d+),", companions) if m.group(1) != "0"}
    ids = {row["IconFileDataID"] for row in tables["BattlePetSpecies"] if row["ID"] in species}
    ids.update(row["SpellIconFileDataID"] for row in tables["SpellMisc"] if row["SpellID"] in NATIVE_SPELLS)
    ids.update(retail_wardrobe.icon_file_ids())
    ids.add(OUTFIT_ICON)
    # the professions' icons (C_TradeSkillUI.GetTradeSkillTexture: the professions window's portrait), each profession's
    # and each of its tiers'
    professions = {129, 164, 165, 171, 182, 185, 186, 197, 202, 333, 356, 393, 755, 773}
    ids.update(row["SpellIconFileID"] for row in tables["SkillLine"]
               if row["ID"] in professions or row["ParentSkillLineID"] in professions)
    ids.update(ui_referenced())
    ids.discard(0)
    return ids


UI_SOURCE = os.path.join(paths.ROOT, "..", "..", "retail", "wow-ui-source", "Interface", "AddOns")
# the prefix every icon shares: retail's icons are the spells', items' and currencies' (packed by their own ports)
UI_PREFIX_SKIPPED = ("interface\\icons\\",)


def ui_referenced():
    """The interface files retail's own Lua and XML name by path: each full path (a texture with or without its
    extension), and every listfile file under a path its code completes at run time
    ("Interface\\\\PetBattles\\\\PetIcon-" .. the pet's type, "dressupbackground-" .. the race)."""
    full, prefixes = set(), set()
    literal = re.compile(r"""["'](Interface[\\/][^"'\n]*?)["']\s*(\.\.)?""", re.I)
    for path in glob.glob(os.path.join(UI_SOURCE, "**", "*"), recursive=True):
        if not path.lower().endswith((".lua", ".xml")):
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            for m in literal.finditer(f.read()):
                name = re.sub(r"[\\/]+", lambda _: "\\", m.group(1)).lower()
                (prefixes if m.group(2) else full).add(name)
    listfile = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    by_path = {}
    with open(listfile, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if fdid.isdigit() and name.startswith("interface/"):
                by_path[name.replace("/", "\\")] = int(fdid)
    ids = set()
    for name in full:
        for candidate in ([name] if os.path.splitext(name)[1] else [name + ".blp", name + ".tga"]):
            if candidate in by_path:
                ids.add(by_path[candidate])
    for prefix in prefixes:
        if prefix.count("\\") < 2 or prefix in UI_PREFIX_SKIPPED:
            continue
        ids.update(fdid for name, fdid in by_path.items() if name.startswith(prefix) and name.endswith(".blp"))
    return ids


def generate():
    names = held()
    listfile = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")
    by_id = {}
    with open(listfile, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if fdid.isdigit() and name.startswith("interface/"):
                by_id[int(fdid)] = name.replace("/", "\\")

    packed = []
    missing = sorted(fdid for fdid in wanted() if fdid in by_id and by_id[fdid] not in names)
    failed = retail_cdn.fetch(missing, lenient=True) or []
    for fdid in missing:
        if fdid not in failed and os.path.exists(retail_cdn.path(fdid)):
            with open(retail_cdn.path(fdid), "rb") as f:
                packed.append((by_id[fdid], f.read()))
            names.add(by_id[fdid])

    lines = sorted((fdid, path) for fdid, path in by_id.items() if path in names)
    data = "".join("%d %s\n" % entry for entry in lines).encode("utf-8")
    write_archive(ARCHIVE, packed + [(NAME, data)])
    print("%d retail files packed (%d failed), %d interface files mapped -> %s" % (
        len(packed), len(failed), len(lines), ARCHIVE))


if __name__ == "__main__":
    generate()

"""Retail's panels against ours by code, with no client: python -I pipeline/tools/retail_ui_compare.py

1. Every retail .lua, .xml, .toc of Interface/AddOns in retail/wow-ui-source, byte for byte (line ends and the byte order mark aside)
   against the copy the client loads out of Data/Atherion's archives.
2. Every atlas retail's XML and Lua name by a literal, against UiTextureAtlasMember and UiTextureAtlasElement, and each atlas's file against
   the archives' FileData names.
3. Every C_ function retail's Lua calls that no native of ours names: what FillUnbackedServices answers with documented empties.
"""
import collections
import glob
import os
import re
import sys

BACKSLASH = chr(92)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))) == "AtherionWoW":
    pass
elif os.path.basename(ROOT) == "lanes":
    ROOT = os.path.dirname(ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storm  # noqa: E402
from retail_db2 import Tables  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SOURCE = os.path.join(ROOT, "retail", "wow-ui-source")
ADDONS = os.path.join(SOURCE, "Interface", "AddOns")
ARCHIVES = os.path.join(ROOT, "Azeroth Core Client", "Data", "Atherion")
UI_ARCHIVES = ("retail-game.MPQ", "retail-glue.MPQ", "retail-interface-1.MPQ", "retail-interface-2.MPQ", "retail-interface-3.MPQ")


def clean(data):
    return data.replace(b"\r\n", b"\n").lstrip(b"\xef\xbb\xbf")


def files():
    prefix = "interface" + BACKSLASH + "addons" + BACKSLASH
    held = {}
    for name in UI_ARCHIVES:
        with storm.Archive(os.path.join(ARCHIVES, name)) as archive:
            for path in archive.names():
                lower = path.lower()
                if lower.startswith(prefix) and lower.endswith((".lua", ".xml", ".toc")):
                    held.setdefault(lower, (name, path))
    opened, same, differ, absent = {}, 0, [], []
    for folder, _, names in os.walk(ADDONS):
        for name in names:
            if not name.lower().endswith((".lua", ".xml", ".toc")):
                continue
            path = os.path.join(folder, name)
            key = os.path.relpath(path, SOURCE).lower()
            if key not in held:
                absent.append(key)
                continue
            archive, inner = held[key]
            opened.setdefault(archive, storm.Archive(os.path.join(ARCHIVES, archive)))
            with open(path, "rb") as f:
                if clean(opened[archive].read(inner)) == clean(f.read()):
                    same += 1
                else:
                    differ.append(key)
    print("files: %d in the archives, %d byte for byte, %d differ, %d not shipped" % (len(held), same, len(differ), len(absent)))
    for key in differ:
        print("  differs", key)
    for addon, count in collections.Counter(key.split(BACKSLASH)[2] for key in absent).most_common():
        print("  not shipped", addon, count)


def atlases():
    tables = Tables()
    elements = {row["ID"]: str(row.get("Name") or "").lower() for row in tables["UiTextureAtlasElement"]}
    owners = {}
    for row in tables["UiTextureAtlasMember"]:
        owners[str(row.get("CommittedName") or "").lower()] = row.get("UiTextureAtlasID")
        if row.get("UiTextureAtlasElementID") in elements:
            owners[elements[row["UiTextureAtlasElementID"]]] = row.get("UiTextureAtlasID")
    file_of = {row["ID"]: row.get("FileDataID") for row in tables["UiTextureAtlas"]}
    used = collections.defaultdict(set)
    patterns = (re.compile(r'atlas="([^"]+)"'), re.compile(r'SetAtlas\(\s*"([^"]+)"'))
    for folder, _, names in os.walk(ADDONS):
        for name in names:
            if name.endswith((".xml", ".lua")):
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    text = f.read()
                for pattern in patterns:
                    for atlas in pattern.findall(text):
                        if "%" not in atlas and "{" not in atlas:
                            used[atlas.lower()].add(os.path.relpath(folder, ADDONS).split(os.sep)[0])
    held = set()
    for path in glob.glob(os.path.join(ARCHIVES, "retail-*.MPQ")):
        if os.path.basename(path).startswith(("retail-interface", "retail-art", "retail-game", "retail-filedata", "retail-glue")):
            with storm.Archive(path) as archive:
                for name in archive.names():
                    found = re.match(r".*filedata.(\d+)\.", name.lower())
                    if found:
                        held.add(int(found.group(1)))
    missing = sorted(k for k in used if k not in owners)
    gone = sorted({file_of.get(owners[k]) for k in used if k in owners and file_of.get(owners[k]) and file_of[owners[k]] not in held})
    print("atlases: %d named, %d not in the tables, %d files not held" % (len(used), len(missing), len(gone)))
    for key in missing:
        print("  no such atlas", key, sorted(used[key])[:2])
    print("  files", gone[:40])


def natives(panels):
    literal = set()
    pattern = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*)"')
    for base in ("client/WoW/Source", "client/Engine/Source"):
        for folder, _, names in os.walk(os.path.join(REPO, base)):
            for name in names:
                if name.endswith((".cpp", ".h", ".inc", ".c")):
                    with open(os.path.join(folder, name), encoding="latin-1") as f:
                        literal.update(pattern.findall(f.read()))
    for panel in panels:
        calls = set()
        for folder, _, names in os.walk(os.path.join(ADDONS, panel)):
            for name in names:
                if name.endswith(".lua"):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        text = re.sub(r"--[^\n]*", "", re.sub(r"--\[\[.*?\]\]", "", f.read(), flags=re.S))
                    calls.update(re.findall(r"\b(C_[A-Za-z0-9]+)\.([A-Za-z0-9_]+)\s*\(", text))
        empty = sorted("%s.%s" % call for call in calls if call[1] not in literal)
        print("%s: %d C_ functions, %d answered by empties: %s" % (panel, len(calls), len(empty), " ".join(empty)))


PANELS = ("Blizzard_UIPanels_Game", "Blizzard_ActionBar", "Blizzard_EditMode", "Blizzard_ObjectiveTracker", "Blizzard_UnitFrame", "Blizzard_PlayerSpells",
          "Blizzard_Professions", "Blizzard_ProfessionsBook", "Blizzard_Communities", "Blizzard_FriendsFrame", "Blizzard_GroupFinder", "Blizzard_EncounterJournal",
          "Blizzard_Collections", "Blizzard_AchievementUI", "Blizzard_Calendar", "Blizzard_MailFrame", "Blizzard_AuctionHouseUI", "Blizzard_TrainerUI",
          "Blizzard_GameTooltip", "Blizzard_ChatFrameBase", "Blizzard_ChatFrame")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    files()
    atlases()
    natives(PANELS)

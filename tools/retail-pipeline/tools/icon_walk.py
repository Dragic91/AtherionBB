"""Every icon the interface can ask for, walked against the files the client reads.

  python -I tools/icon_walk.py atlas      UiTextureAtlas: each sheet byte for byte retail's; what retail's own table holds
                                          that a port must not assume (printed, retail's data, no defect)
  python -I tools/icon_walk.py refs       every texture file and atlas named by retail's shipped Lua and XML; a file read from
                                          3.3.5's archives against retail's own at that path
  python -I tools/icon_walk.py blp        every interface BLP's header; the files retail flags for the shared block atlas,
                                          by format; the icons 3.3.5's tables name that no archive holds
  python -I tools/icon_walk.py tiled      the atlases proofs/Z_icons.lua walks
  python -I tools/icon_walk.py all

Reads the archives as the client orders them (PatchFiles.cpp: Data/Atherion by name descending, then patch-? by name
descending, the rest as listed). Prints a count per kind of defect and each entry. Exit 1 when any defect is found.
docs/ledger/LR1.md has the last run's numbers.
"""
import collections
import glob
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
from retail_db2 import Tables  # noqa: E402
from storm import Archive  # noqa: E402

CLIENT = os.path.join(__import__("paths").WORKSPACE, "Azeroth Core Client")
UI_SOURCE = os.path.join(__import__("paths").WORKSPACE, "retail", "wow-ui-source")
WANTED = ("interface", "filedata", "textures", "spells", "world")
LISTFILE = os.path.join(os.path.dirname(retail_cdn.root()), "community-listfile.csv")

# Every call that takes an atlas by name, with its first argument a literal
ATLAS_CALLS = re.compile(r"""\b(?:SetAtlas|SetNormalAtlas|SetPushedAtlas|SetHighlightAtlas|SetDisabledAtlas|SetCheckedAtlas|"""
                         r"""SetDisabledCheckedAtlas|SetThumbAtlas|SetTextureAtlas|SetStatusBarAtlas|SetColorAtlas|CreateAtlasMarkup|"""
                         r"""GetAtlasInfo|GetAtlasExists|SetSwipeAtlas)\s*\(\s*["']([^"'\n]+)["']""")
ATLAS_FIELDS = re.compile(r"""\b(?:[aA]tlas(?:Name)?|[a-zA-Z]*Atlas)\s*=\s*["']([^"'\n]+)["']""")
ATLAS_MARKUP = re.compile(r"""\|A:([^:|"'\n]+):""")
XML_ATLAS = re.compile(r"""\batlas\s*=\s*"([^"]+)\"""")
XML_FILE = re.compile(r"""\bfile\s*=\s*"([^"]+)\"""")
LITERAL_PATH = re.compile(r"""["'|T](Interface[\\/][^"'|:\n]*)""", re.I)
FILE_NUMBER = re.compile(r"""\b(?:SetTexture|SetNormalTexture|SetPushedTexture|SetHighlightTexture|SetDisabledTexture|SetCheckedTexture|"""
                         r"""SetStatusBarTexture|SetPortraitToAsset|SetMask)\s*\(\s*(\d{3,})\b""")
MARKUP_NUMBER = re.compile(r"""\|T(\d{3,})[:|]""")
# MinimapFrame.cpp's s_retailTracking: icons by number
NATIVE_FILES = (136452, 136453, 136454, 136456, 136457, 136458, 136459, 136463, 136464, 136465, 136466, 237607, 457292, 535616)
CLIENT_SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "client")
# Named by retail's Lua, with no member in retail's table, and read: nothing here reaches them. Anything else without a member is a defect.
UNREACHABLE = {
    "raid-icon-summonaccepted": "PartyMemberFrame.lua:433; SmallSystemsApi.cpp's SummonStatus answers the player's own, a party frame's unit is another's",
    "raid-icon-summondeclined": "PartyMemberFrame.lua:439; the same",
    "raid-icon-summonpending": "PartyMemberFrame.lua:427; the same",
    "motion-sickness-darkening-oval-black": "MotionSickness.lua:16; landscapeDarkeningUseOval is false and nothing calls SetLandscapeDarkeningUseOval",
}
# Called with a literal, so a name it builds can be walked: MainMenuBarMicroButtons.lua's LoadMicroButtonTextures
MICRO_STATES = ("-Up", "-Down", "-Mouseover", "-Disabled")


def client_archives():
    data = os.path.join(CLIENT, "Data")
    out = sorted(glob.glob(os.path.join(data, "Atherion", "*.MPQ")), reverse=True)
    out += sorted(glob.glob(os.path.join(data, "patch-[A-Za-z0-9].MPQ")) + glob.glob(os.path.join(data, "enUS", "patch-enUS-[A-Za-z0-9].MPQ")),
                  key=lambda p: os.path.basename(p).lower(), reverse=True)
    for name in ("patch.MPQ", "enUS/patch-enUS.MPQ", "patch-3.MPQ", "patch-2.MPQ", "enUS/lichking-locale-enUS.MPQ", "enUS/expansion-locale-enUS.MPQ",
                 "enUS/locale-enUS.MPQ", "lichking.MPQ", "expansion.MPQ", "common-2.MPQ", "common.MPQ"):
        path = os.path.join(data, name)
        if os.path.exists(path) and path not in out:
            out.append(path)
    return out


class Files:
    """lower-case, backslashed name -> the archive the client reads it from (the first holding it)."""

    def __init__(self):
        self.archives = []
        self.paths = []
        self.owner = {}
        for path in client_archives():
            archive = Archive(path)
            index = len(self.archives)
            self.archives.append(archive)
            self.paths.append(path)
            for name in archive.names():
                lower = name.lower().replace("/", "\\")
                if lower.split("\\", 1)[0] in WANTED and lower not in self.owner:
                    self.owner[lower] = index

    def has(self, name):
        return name.lower().replace("/", "\\") in self.owner

    def source(self, name):
        index = self.owner.get(name.lower().replace("/", "\\"))
        return None if index is None else os.path.basename(self.paths[index])

    def read(self, name):
        index = self.owner.get(name.lower().replace("/", "\\"))
        return None if index is None else self.archives[index].read(name)

    def blp_size(self, name):
        data = self.read(name)
        return blp_size(data)


def blp_size(data):
    if not data or data[:4] != b"BLP2" or len(data) < 20:
        return None
    return struct.unpack_from("<II", data, 12)


def atlas_walk(files, tables):
    """A defect is a sheet that is not retail's. The rest is retail's own table, the same in retail's client: 0x1006d07f0 and
    0x1006d09c0 divide by the table's size whatever the file's; a member's flags 2 and 4 are its texture's wrap (0x1006d0ff0,
    0x1006d1030), so a tiling member need not span its sheet."""
    atlases = {row["ID"]: row for row in tables["UiTextureAtlas"]}
    elements = {row["ID"]: row for row in tables["UiTextureAtlasElement"]}
    bad = {}
    notes = collections.Counter()
    same = 0

    for atlas_id, atlas in atlases.items():
        name = "FileData\\%d.blp" % atlas["FileDataID"]
        ours = files.read(name) if atlas["FileDataID"] else None
        cached = retail_cdn.path(atlas["FileDataID"])
        if ours is None:
            named = sorted(row["CommittedName"] or "" for row in tables["UiTextureAtlasMember"] if row["UiTextureAtlasID"] == atlas_id)
            notes["sheet not held (retail's CDN gives it to nobody; named by no Lua or XML)"] += 1
            print("    sheet not held: atlas %d file %d, members %s" % (atlas_id, atlas["FileDataID"], named[:4]))
            continue
        if os.path.exists(cached):
            with open(cached, "rb") as f:
                if f.read() == ours:
                    same += 1
                else:
                    bad.setdefault("sheet differs from retail's", []).append("%d file %d" % (atlas_id, atlas["FileDataID"]))
        size = blp_size(ours)
        if size != (atlas["AtlasWidth"], atlas["AtlasHeight"]):
            notes["table's size is not the file's"] += 1
    members = 0
    for member in tables["UiTextureAtlasMember"]:
        members += 1
        atlas = atlases.get(member["UiTextureAtlasID"])
        if not atlas:
            bad.setdefault("member of no atlas", []).append(str(member["ID"]))
            continue
        if not elements.get(member["UiTextureAtlasElementID"]):
            bad.setdefault("member with no element (its coordinates would not be relative)", []).append(str(member["ID"]))
        left, right, top, bottom = member["CommittedLeft"], member["CommittedRight"], member["CommittedTop"], member["CommittedBottom"]
        width, height = atlas["AtlasWidth"], atlas["AtlasHeight"]
        flags = member["CommittedFlags"]
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            notes["member's coordinates outside the table's size"] += 1
        if right - left != member["Width"] or bottom - top != member["Height"]:
            notes["member's size is not its coordinates'"] += 1
        if flags & 6:
            notes["members with the wrap flags"] += 1
            if (flags & 4 and (left != 0 or right != width)) or (flags & 2 and (top != 0 or bottom != height)):
                notes["... of them not spanning their sheet: would draw the rest of it, were they given tile bits"] += 1
    print("atlases %d, members %d, sheets byte for byte retail's %d" % (len(atlases), members, same))
    for kind, count in sorted(notes.items()):
        print("  retail's table: %s: %d" % (kind, count))
    return bad


def norm(name):
    # a space stays: the client opens "inv_wand_1h_cataclysm_c_01 .blp" for a row ending in one, and retail's listfile names it so
    return re.sub(r"[\\/]+", lambda _: "\\", name.strip("\r\n")).lower()


def texture_names(name):
    """A texture's name as the client tries it: as written, and as .blp whatever extension it has (TextureCreate)."""
    leaf = name.rsplit("\\", 1)[-1]
    return [name, (name[:name.rfind(".")] if "." in leaf else name) + ".blp"]


def source_references():
    """(kind, value, file:line) of every texture and atlas named in retail's shipped Lua and XML; names built at run time
    (holding a format or joined to a variable) are returned apart, they cannot be walked."""
    refs = []
    built = []
    root = os.path.join(UI_SOURCE, "Interface", "AddOns")
    for path in glob.glob(os.path.join(root, "**", "*"), recursive=True):
        low = path.lower()
        if not low.endswith((".lua", ".xml")):
            continue
        rel = os.path.relpath(path, root).replace("\\", "/")
        with open(path, encoding="utf-8", errors="replace") as f:
            for number, line in enumerate(f, 1):
                where = "%s:%d" % (rel, number)
                atlases = []
                texture_files = []
                if low.endswith(".xml"):
                    atlases += XML_ATLAS.findall(line)
                    if "<Script" not in line and "<Include" not in line and "<Font" not in line:
                        texture_files += XML_FILE.findall(line)
                else:
                    if line.lstrip().startswith("--"):
                        continue
                    atlases += ATLAS_CALLS.findall(line) + ATLAS_FIELDS.findall(line)
                    texture_files += FILE_NUMBER.findall(line)
                atlases += ATLAS_MARKUP.findall(line)
                texture_files += MARKUP_NUMBER.findall(line)
                texture_files += LITERAL_PATH.findall(line)
                for value in atlases:
                    (built if "%" in value or "$" in value or value.endswith(("-", "_")) else refs).append(("atlas", value, where))
                for value in texture_files:
                    if "%" in value or "$" in value or value.endswith(("\\", "/", "-", "_")):
                        built.append(("file", value, where))
                    elif value.isdigit() or value.lower().startswith("interface"):
                        refs.append(("file", value, where))
    return refs, built


def client_sources():
    for folder in (os.path.join(CLIENT_SOURCE, "WoW", "Source"), os.path.join(CLIENT_SOURCE, "Engine", "Source", "Frame")):
        for path in glob.glob(os.path.join(folder, "**", "*"), recursive=True):
            if path.lower().endswith((".cpp", ".inc", ".h")):
                with open(path, encoding="utf-8", errors="replace") as f:
                    yield os.path.relpath(path, CLIENT_SOURCE).replace("\\", "/"), f.read()


# Words of our C++ that happen to be elements' names, and are no atlas there
NOT_ATLASES = {"default", "engineering", "smash", "mixingpool-frame"}


def native_references(elements):
    """Every literal of our C++ that is an element's name, and every literal given as an atlas that is not: not a hand-written list."""
    refs = []
    atlas_context = re.compile(r"""(?:SetAtlas|SetNormalAtlas|SetPushedAtlas|SetHighlightAtlas|SetDisabledAtlas|CursorSetFromAtlas|RetailAtlas::Find|RetailAtlas::Apply)"""
                               r'\(\s*(?:[A-Za-z_>.-]+,\s*)?\\?"([^"\\\n]+)\\?"')
    field_context = re.compile(r"""lua_pushstring\(L,\s*([^;\n]*)\);\s*\n\s*lua_setfield\(L,\s*-?\w+,\s*"(?:atlasName|atlas)"\)""")
    for where, text in client_sources():
        for value in re.findall(r'''\\?"([A-Za-z!_][A-Za-z0-9_\- ]{2,70})\\?"''', text):
            if value.lower() in elements and value.lower() not in NOT_ATLASES:
                refs.append(("atlas", value, where))
        for value in atlas_context.findall(text):
            if value not in ("ADD", "BLEND"):  # SetHighlightAtlas(name, blend)
                refs.append(("atlas", value, where))
        for expression, in ((m,) for m in field_context.findall(text)):
            refs += [("atlas", value, where) for value in re.findall(r'"([^"]+)"', expression)]
    return refs


def micro_references():
    root = os.path.join(UI_SOURCE, "Interface", "AddOns", "Blizzard_MicroMenu", "Mainline", "MainMenuBarMicroButtons.lua")
    with open(root, encoding="utf-8", errors="replace") as f:
        names = set(re.findall(r'LoadMicroButtonTextures\(self, "([^"]+)"', f.read()))
    return [("atlas", "UI-HUD-MicroMenu-" + name + state, "LoadMicroButtonTextures") for name in names for state in MICRO_STATES]


def kit_as_empty_string():
    """The class of fault that drew the whole of POIIcons in a pin: no name walk finds it, as the name is built from the value."""
    shape = re.compile(r'''lua_pushstring\(L,\s*(?:[^;\n]*\?[^;\n]*:\s*)?""\);[^\n]*\n(?:\s*//[^\n]*\n)*\s*lua_setfield\(L,\s*-?\w+,\s*"(\w*[kK]it\w*)"\)''')
    found = []
    for where, text in client_sources():
        for match in shape.finditer(text):
            # under "if (kit)": a row with no name is retail's "" (0x102543dd0); it is no row that must be nil
            before = text[:match.start()].rstrip().splitlines()[-1].strip()
            if before != "if (kit) {":
                found.append((match.group(1), where))
    return found


def refs_walk(files, tables):
    bad = {}

    def report(kind, text):
        bad.setdefault(kind, []).append(text)

    # as Atlas.cpp's FindAtlasByName and FindAtlasByID ask: the element of that name, and a member of that element
    with_member = {row["UiTextureAtlasElementID"] for row in tables["UiTextureAtlasMember"]}
    elements = {row["Name"].lower(): row["ID"] in with_member for row in tables["UiTextureAtlasElement"] if row["Name"]}
    print("elements %d, with no member, so no atlas to the client %d" % (len(elements), sum(1 for v in elements.values() if not v)))
    refs, built = source_references()
    refs += native_references(elements) + [("file", str(fdid), "our native") for fdid in NATIVE_FILES]
    refs += micro_references()
    drawable = [name for name, member in elements.items() if member]
    for kind, value, where in built:
        if kind != "atlas":
            continue
        # a name built at run time: its values cannot be walked, but no drawable atlas of its shape at all is a defect
        pattern = re.escape(value.lower()).replace(re.escape("%s"), ".+").replace(re.escape("%d"), "[0-9]+").replace(re.escape("$parent"), ".*")
        shape = re.compile("^" + pattern + (".*" if value.endswith(("-", "_")) else "") + "$")
        if not any(shape.match(name) for name in drawable):
            report("built name no drawable atlas has the shape of", "%s  (%s)" % (value, where))
    for kind_field, where in kit_as_empty_string():
        report("a texture kit pushed as an empty string: true in Lua", "%s  (%s)" % (kind_field, where))
    by_id = {}
    by_path = {}
    with open(LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\r\n").partition(";")
            if fdid.isdigit() and name:
                by_id[int(fdid)] = name.replace("/", "\\")
                by_path[name.replace("/", "\\")] = int(fdid)
    counts = {}
    stock = {}
    seen = set()
    for kind, value, where in refs:
        counts[kind] = counts.get(kind, 0) + 1
        key = (kind, value.lower())
        if key in seen:
            continue
        seen.add(key)
        if kind == "atlas":
            low = value.lower()
            if low not in elements:
                print("    %s: %s  (%s)" % (RETAILS_OWN, value, where))
            elif not elements[low]:
                if low in UNREACHABLE:
                    print("    no member, not reached: %s: %s" % (value, UNREACHABLE[low]))
                else:
                    report("element with no member: the client answers no atlas", "%s  (%s)" % (value, where))
            continue
        if value.isdigit():
            name = "filedata\\%s.blp" % value
            mapped = by_id.get(int(value))
            if not files.has(name) and not (mapped and files.has(mapped)):
                report("file id not held", "%s %s (%s)" % (value, mapped or "?", where))
            continue
        name = norm(value)
        hit = next((n for n in texture_names(name) if files.has(n)), None)
        if hit is None:
            if name in READ_FILES:
                print("    not held, read: %s: %s" % (value, READ_FILES[name]))
            else:
                report("file not held", "%s  (%s)" % (value, where))
            continue
        source = files.source(hit)
        if source and not source.lower().startswith(("retail", "atherion")):
            stock[hit] = where
    print("references: %s; built at run time, not walked: %d" % (counts, len(built)))
    print("distinct files read from the game's own archives, not retail's: %d" % len(stock))
    return bad, stock, by_path


def stock_layout(files, stock, by_path):
    """A file retail's Lua names that the client reads from 3.3.5's archives: retail's own at that path, its size against
    the client's. Retail's coordinates are for retail's file."""
    bad = {}
    ids = {name: by_path[name] for name in stock if name in by_path}
    missing = [fdid for fdid in ids.values() if not os.path.exists(retail_cdn.path(fdid))]
    if missing:
        retail_cdn.fetch(missing, lenient=True)
    same = differ = absent = 0
    for name, fdid in sorted(ids.items()):
        if not os.path.exists(retail_cdn.path(fdid)):
            absent += 1
            continue
        with open(retail_cdn.path(fdid), "rb") as f:
            data = f.read()
        ours = files.read(name)
        if data == ours:
            same += 1
            continue
        differ += 1
        retail_size, our_size = blp_size(data), blp_size(ours)
        kind = "retail's file differs from 3.3.5's, sizes differ" if retail_size != our_size else "retail's file differs from 3.3.5's, same size"
        bad.setdefault(kind, []).append("%s id %d ours %s retail %s (%s)" % (name, fdid, our_size, retail_size, stock[name]))
    print("stock files: in retail's listfile %d, identical %d, different %d, retail's unreadable %d, not in retail's listfile %d" % (
        len(ids), same, differ, absent, len(stock) - len(ids)))
    return bad


# Not defects, each read. Retail's Lua naming a texture retail's listfile has not, or text that only looks like a path; files in the
# archives named by nothing. Anything else missing fails the tool.
READ_FILES = {
    "interface\\petbattles\\peticon-no_type": "Blizzard_PetCollection.lua: in no listfile",
    "interface\\glues\\models\\ui_nightelf\\ui_nightelf.mdx": "Mists' CharacterCreate.xml, not loaded here",
    "interface\\pvprankbadges\\pvprank": "Vanilla's InspectHonorFrame.lua, a prefix",
    "interface\\moneyframe": "AchievementObjectiveTracker.lua: a string.find pattern",
    "interface\\paperdollinfoframe\\spellschoolicon": "PaperDollFrame.lua, a prefix: 2 to 7 are held",
    "interface\\common\\thinborder-bottomright": "UIPanelTemplates.xml, a virtual texture: in no listfile",
}
READ_BLPS = {"filedata\\2387299.blp", "filedata\\4496066.blp", "filedata\\1571473.blp", "interface\\icons\\inv_shoulder_94.tga.blp"}
RETAILS_OWN = "atlas retail's own table has not (retail's SetAtlas refuses it too, 0x10069f130)"


def show(bad, limit=40):
    total = 0
    for kind, rows in sorted(bad.items()):
        total += len(rows)
        print("%s: %d" % (kind, len(rows)))
        for row in rows[:limit]:
            print("   ", row)
    print("defects:", total)
    return total


def tile_flagged(tables):
    """python -I tools/icon_walk.py tiled: the names proofs/Z_icons.lua walks: every drawable element a member of which has the wrap flags."""
    elements = {row["ID"]: row["Name"] for row in tables["UiTextureAtlasElement"]}
    names = set()
    for member in tables["UiTextureAtlasMember"]:
        if member["CommittedFlags"] & 6 and member["CommittedRight"] > member["CommittedLeft"] and member["CommittedBottom"] > member["CommittedTop"]:
            name = elements.get(member["UiTextureAtlasElementID"])
            if name:
                names.add(name)
    return sorted(names)


def blp_walk(files):
    """Every interface BLP's header. A mip past the end, or a file no BLP2, is a defect only if retail's Lua can name it; printed."""
    counts = collections.Counter()
    bad = {}
    flagged = collections.Counter()
    for name in files.owner:
        if not name.endswith(".blp") or not name.startswith(("interface", "filedata")):
            continue
        data = files.read(name)
        counts["files"] += 1
        if not data or len(data) < 148 or data[:4] != b"BLP2":
            if name in READ_BLPS:
                print("    no BLP2, named by nothing: %s (%s)" % (name, files.source(name)))
            else:
                bad.setdefault("not a BLP2", []).append("%s (%s)" % (name, files.source(name)))
            continue
        encoding, alpha_size, alpha_type, flags = data[8], data[9], data[10], data[11]
        width, height = struct.unpack_from("<II", data, 12)
        offsets = struct.unpack_from("<16I", data, 20)
        sizes = struct.unpack_from("<16I", data, 84)
        if not offsets[0] or not sizes[0] or offsets[0] + sizes[0] > len(data):
            bad.setdefault("first mip outside the file", []).append(name)
        elif any(o and z and o + z > len(data) for o, z in zip(offsets, sizes)):
            counts["a later mip outside the file (never read at the interface's filter, no mips)"] += 1
        if flags & 0x10 and width == height and width <= 64:
            kind = "palette" if encoding == 1 else ("raw" if encoding == 3 else {0: "DXT1", 1: "DXT1", 4: "DXT3", 8: {1: "DXT3", 7: "DXT5"}.get(alpha_type, "DXT?")}.get(alpha_size, "?"))
            flagged[kind] += 1
    print("interface BLPs %d; %s" % (counts["files"], dict((k, v) for k, v in counts.items() if k != "files")))
    print("flagged for the shared block atlas, square, 64 or less, by format (all alone now): %s" % dict(flagged))
    return bad


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what == "tiled":
        print("\n".join(tile_flagged(Tables())))
        return 0
    files = Files()
    print("archives %d, names %d" % (len(files.archives), len(files.owner)))
    total = 0
    if what in ("atlas", "refs", "all"):
        tables = Tables()
    if what in ("atlas", "all"):
        total += show(atlas_walk(files, tables))
    if what in ("refs", "all"):
        bad, stock, by_path = refs_walk(files, tables)
        total += show(bad, 400)
        total += show(stock_layout(files, stock, by_path), 1000)
    if what in ("blp", "all"):
        total += show(blp_walk(files))
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())

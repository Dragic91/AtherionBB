"""Retail's own interface code for the game (AGENTS.md, "Retail's game interface"), as retail ships it.

  python tools/retail_game.py list              the addons the game loads and their files
  python tools/retail_game.py pack <archive>    fetch them and pack them at their own paths

Retail's whole mainline game interface (every addon its tables of contents let load in the game) and the panels'
addons (ROOTS) with every addon they depend on in the game (## Dependencies, ## RequiredDep, ## Dep, read from the
tables of contents themselves), each addon's folder taken whole, Blizzard's bytes unchanged, at
Interface\\AddOns\\<addon>\\... -- the same rules as the glue's (retail_glue.py). An addon the glue's archive already
carries is left to it: every archive is the game's too.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_glue  # noqa: E402
import retail_journal  # noqa: E402

# The panels: Midnight's transmogrifier, the collections journal (its appearances), the game's own panels
# (Blizzard_UIPanels_Game: character, bags, quests, merchant, trade, loot, bank).
ROOTS = ["blizzard_transmog", "blizzard_collections", "blizzard_uipanels_game"]
# Libraries retail's FrameXML loads before itself (its ## Dep lines) that the panels use and that put nothing on the
# screen: loaded whole before the panels (GlueAddOns.cpp kGameLibraries). ObjectAPI: Item, ItemLocation, Spell.
LIBRARIES = ["blizzard_objectapi"]
# Files of an addon the game stands for that the panels need and that put nothing on the screen until asked: loaded
# after the libraries (GlueAddOns.cpp kGameHostFiles). FrameXML's custom sets: their manager and edit popups;
# ContentTracking's element mixin, which the collections' models inherit (this realm tracks no content); the pet
# battle ability tooltip's templates, which the pet journal's file names at load (this realm has no pet battles).
HOST_FILES = ["interface/addons/blizzard_framexml/wardrobecustomsets.lua",
              "interface/addons/blizzard_framexml/wardrobecustomsets.xml",
              "interface/addons/blizzard_contenttracking/contenttrackingelement.lua",
              "interface/addons/blizzard_contenttracking/contenttrackingelement.xml",
              "interface/addons/blizzard_framexml/sharedpetbattletemplates.lua",
              "interface/addons/blizzard_framexml/sharedpetbattletemplates.xml",
              "interface/addons/blizzard_framexml/equipmentflyout.lua",
              "interface/addons/blizzard_framexml/equipmentflyout.xml"]
# Retail files the client's own natives name: the icons of retail's interface spells the client has not got (GameApi.cpp
# kInterfaceSpells), at FileData\<id>.blp. 7539422: Clear Current Transmogrifications.
# The game's battlegrounds' and arenas' icons (retail's BattlemasterList IconFileDataID for the same IDs, PvpApi.cpp).
ICONS = [7539422, 136324, 136365, 136322, 525912, 460870, 311222, 525915, 460867, 460861, 460869, 460862]
# The icons of the game's currencies as retail draws them (retail's CurrencyTypes InventoryIconFileID of the game's
# currency IDs, and of retail's Honor and Conquest, which its interface asks for: CurrencyApi.cpp).
CURRENCY_ICONS = [135884, 134138, 134411, 135947, 237547, 133308, 133282, 136032, 133276, 134420, 133408, 134375,
                  133799, 135885, 236246, 135979, 133314, 334365, 1523630, 1455894]
# The minimap tracking menu's icons (retail's tracking table: CGMinimapFrame::s_retailTracking, MinimapApi.cpp).
TRACKING_ICONS = [136452, 136453, 136454, 136456, 136457, 136458, 136459, 136463, 136464, 136465, 136466, 237607,
                  457292, 535616]
# Retail's gossip option icons for the game's option types (GossipApi.cpp).
GOSSIP_ICONS = [1019848, 132060, 132057, 132058, 132054, 4955461, 132050, 132055, 132056, 132051, 528409]
# Retail's client files the game reads at their own paths: the default key bindings (bind lines over retail's
# actions, the binding contexts' too -- UIBindings.cpp, RetailBindings); the minimap's and map's POI icons (retail's
# grid, 256 by 512: MinimapFrame.cpp, C_Minimap.GetPOITextureCoords).
CLIENT_FILES = {"WTF\\DefaultBindings.wtf": 841796, "Interface\\Minimap\\POIIcons.blp": 136441}
# Addons the game's own interface stands for while it is 3.3.5's: they own screen-wide frames (retail's FrameXML
# with its UIParent, Edit Mode, the objective tracker) or a frame the game already has (the tooltip) -- loaded, they
# would put a second interface on the screen. The loader takes a dependency on one as met (GameAddOns).
HOST_PROVIDED = {"blizzard_framexml", "blizzard_editmode", "blizzard_objectivetracker", "blizzard_gametooltip",
                 "blizzard_contenttracking"}


def game_addons(directives):
    """Every addon retail's mainline game loads or may load (no AllowLoad, or Game / Both): retail's whole game
    interface, which the client boots in place of 3.3.5's FrameXML (AGENTS.md, "Retail's game interface")."""
    out = []
    for addon, d in directives.items():
        allow = d.get("allowload", "").lower()
        if addon != "blizzard_apidocumentationgenerated" and allow in ("", "game", "both"):
            out.append(addon)
    return out


def closure():
    files = retail_glue.in_build(retail_glue.listfile())
    game = retail_glue.tocs(files, "game")
    addons = retail_glue.glue_addons(game, game_addons(game) + ROOTS + LIBRARIES, "game")
    glue_addons, _ = retail_glue.closure()
    own = [a for a in addons if a not in glue_addons]
    chosen = {n: f for n, f in files.items() if n.split("/")[2] in own or n in HOST_FILES}
    return addons, own, chosen


def main():
    args = sys.argv[1:]
    if not args or args[0] not in ("list", "pack") or (args[0] == "pack" and len(args) != 2):
        print(__doc__)
        return
    addons, own, chosen = closure()
    # the adventure guide journal's art: instances, bosses, abilities (retail_journal.py)
    icons = sorted(set(ICONS) | set(CURRENCY_ICONS) | set(TRACKING_ICONS) | set(GOSSIP_ICONS) | set(retail_journal.art_ids()))
    failed = retail_cdn.fetch(chosen.values())
    loose = retail_glue.loose_files(chosen)
    failed.update(retail_cdn.fetch(loose.values(), lenient=True))
    failed.update(retail_cdn.fetch(icons, lenient=True))
    failed.update(retail_cdn.fetch(CLIENT_FILES.values()))
    size = sum(os.path.getsize(retail_cdn.path(f)) for f in chosen.values() if os.path.exists(retail_cdn.path(f)))
    print("game addons: %d (%d beyond the glue's), files: %d, %.1f MiB; loose files: %d"
          % (len(addons), len(own), len(chosen), size / 1048576.0, len(loose)))
    print(" ".join(own))
    for fdid, reason in failed.items():
        print("  FAIL", fdid, reason)
    if args[0] == "pack":
        import storm
        out = []
        for name, fdid in sorted(chosen.items()):
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append((name.replace("/", "\\"), f.read()))
        for name, fdid in sorted(loose.items()):
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append((name, f.read()))
        for fdid in icons:
            if os.path.exists(retail_cdn.path(fdid)):
                with open(retail_cdn.path(fdid), "rb") as f:
                    out.append(("FileData\\%d.blp" % fdid, f.read()))
        for name, fdid in sorted(CLIENT_FILES.items()):
            with open(retail_cdn.path(fdid), "rb") as f:
                out.append((name, f.read()))
        storm.write_archive(args[1], out)
        print("packed %d files into %s" % (len(out), args[1]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

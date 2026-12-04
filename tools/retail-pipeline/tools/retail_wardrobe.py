"""The wardrobe's catalogue over the realm (AGENTS.md, "Our own wardrobe"): every item of the realm's world retail's
wardrobe shows, under retail's ids, the sets and illusions of them, and Midnight's outfit tables.

  python tools/retail_wardrobe.py          write Data\\Atherion\\retail-wardrobe.MPQ (Atherion\\Wardrobe.bin) and
                                           out/sql/world_atherion_wardrobe.sql

  * A source is retail's ItemModifiedAppearance of the item (retail keeps the old items under their old ids; a ported
    item is retail's item under our id, pipeline/ledger/items.tsv, and each other appearance of it an item of its own,
    retail_items.py), its visual retail's ItemAppearance. An item retail gives no appearance (its NPC-only, deprecated
    and test items) has none here either.
  * Its collection is retail's TransmogCollectionType as retail's client derives it from class, subclass and
    inventory type; its display the item's own (item_template.displayid: 3.3.5's for 3.3.5's items, the appendix's
    for the ported ones), which is what the client draws.
  * An appearance retail does not let the wardrobe collect (its source CantCollect or NotValidForTransmog: NPC
    equipment, test items, the old PvP items retail re-issued) is none here either; one retail lists only once
    collected (HiddenUntilCollected) is flagged so.
  * Retail's hidden appearances (Hidden Helm ... Hidden Pants: retail's own items, which no realm item is) are sources
    flagged hidden: everyone has them, and the realm draws them as an empty slot.
  * A set is retail's TransmogSet all of whose pieces the realm has and that retail's sets UI shows.
  * A source's type (Enum.TransmogSource, the journal's source filter) is how the realm hands its item out: dropped
    by a boss retail's journal lists it for (JournalEncounter), a quest reward, sold, an achievement's reward, made by
    a profession, any other loot (WorldDrop) -- the first of these; retail's own when the realm hands it out none of
    these ways.
  * An illusion is retail's TransmogIllusion whose look 3.3.5 can draw: its enchantment's ItemVisual is one of
    3.3.5's ItemVisuals.dbc; the realm draws it with a 3.3.5 enchantment of that visual (the one of the same name
    first), and its source text names the 3.3.5 enchantments of that visual (the realm teaches no illusion items:
    an illusion is learned from a bound weapon carrying one of them). Retail's flags stand (8: the hidden one).
  * Midnight's outfit tables: TransmogOutfitEntry (the outfits a character has and buys), the transmog cost per
    level (GlobalCurve type 43, copper per cost unit), TransmogSituation / -Group / -Trigger.

Atherion\\Wardrobe.bin, little-endian:
  "ATWD", u32 version (4), u32 counts[8]: sources, sets, setItems, illusions, outfitEntries, costLevels, situations,
  situationGroups; u32 situationTriggers, u32 collectionNames, u32 stringBytes;
  sources:    u32 source, item, visual, display, allowableClass, allowableRace, name, icon (FileDataID, 0: the item's),
              i32 uiOrder (its ItemAppearance's), u32 holiday (Holidays.dbc: worn only while it runs, 0 none);
              u8 collection, inventoryType, quality, sourceType, flags (1 hidden, 2 listed once collected, 4 Horde only, 8 Alliance only), itemClass,
              itemSubclass, pad;
  sets:       u32 id, name, label, classMask, group, groupName, parent, flags, i32 uiOrder, u32 patch, u8 expansion,
              u8 pad, u16 raceRule (ConditionID's PlayerCondition.RaceMasks, 0x101A67750: 0 none, else 0x8000 and bit race - 1 of
              the realm's eleven: a rule of other races only is 0x8000);
  setItems:   u32 set, source, flags;
  illusions:  u32 id, enchantment (the realm's), visual (ItemVisual), cost, flags (Enum.TransmogIllusionFlags), name,
              sourceText, icon (FileDataID);
  outfits:    u32 id, cost, name; i32 order; u8 source, flags, setType, pad;
  cost:       u32 copper per cost unit, levels 1..costLevels;
  situations: u32 id, name; u8 situation, flags, group, order;
  groups:     u32 id, trigger; u8 order, flags, pad[2];
  triggers:   u32 id, name, description; u8 trigger, flags, pad[2];
  names:      u32 name of each Enum.TransmogCollectionType 0..collectionNames-1: a weapon kind's retail's ItemSubClass
              name (its verbose one, else its display one), "" for the armour slots (their global strings name them);
  strings:    NUL-terminated UTF-8 (offsets above; 0 is "").
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_db2  # noqa: E402
from dbc import Dbc  # noqa: E402
from storm import write_archive  # noqa: E402

import world_sql  # noqa: E402

ARCHIVE = os.path.join(paths.GAME_DATA, "Atherion", "retail-wardrobe.MPQ")
NAME = "Atherion\\Wardrobe.bin"
SQL = os.path.join(paths.OUT, "sql", "world_atherion_wardrobe.sql")
ITEMS_LEDGER = os.path.join(paths.ROOT, "ledger", "items.tsv")
ENCHANT_DBC = os.path.join(paths.SERVER, "dbc", "SpellItemEnchantment.dbc")
ITEM_VISUALS_DBC = os.path.join(paths.SERVER, "dbc", "ItemVisuals.dbc")

VERSION = 4

# Enum.TransmogCollectionType: armour by inventory type, weapons by subclass (retail's client's rules)
ARMOR = {1: 1, 3: 2, 16: 3, 5: 4, 20: 4, 4: 5, 19: 6, 9: 7, 10: 8, 6: 9, 7: 10, 8: 11, 23: 19}
# miscellaneous (shirts, tabards, hats, held items), cloth, leather, mail, plate, and retail's Cosmetic (5: any class's;
# 3.3.5's 5, the obsolete buckler, no item of the realm has)
ARMOR_SUBCLASSES = {0, 1, 2, 3, 4, 5}
SHIELD_SUBCLASS = 6
WEAPONS = {19: 12, 0: 13, 7: 14, 4: 15, 15: 16, 13: 17, 1: 20, 8: 21, 5: 22, 10: 23, 6: 24, 2: 25, 3: 26, 18: 27,
           9: 28}

# Retail's hidden appearances, one item a slot (C_TransmogCollection.IsAppearanceHiddenVisual)
HIDDEN_ITEMS = (134110, 134112, 134111, 142503, 142504, 143539, 158329, 168659, 168664, 168665, 216696)
SOURCE_HIDDEN = 1
SOURCE_HIDDEN_UNTIL_COLLECTED = 2   # retail lists it only once collected (its TransmogSource HiddenUntilCollected)
SOURCE_HORDE_ONLY = 4               # the item's FlagsExtra 1, retail's Item Flags[1] 1 (0x1023B2BB0's faction pass)
SOURCE_ALLIANCE_ONLY = 8            # the item's FlagsExtra 2
RETAIL_HIDDEN_UNTIL_COLLECTED = 5
RETAIL_INVALID = (6, 9)             # Enum.TransmogSource CantCollect, NotValidForTransmog: retail collects none
ILLUSION_HIDDEN = 8            # Enum.TransmogIllusionFlags.HiddenIllusion ("Hide Weapon Enchant")
# Enum.TransmogSource
SOURCE_JOURNAL_ENCOUNTER, SOURCE_QUEST, SOURCE_VENDOR, SOURCE_WORLD_DROP = 1, 2, 3, 4
SOURCE_ACHIEVEMENT, SOURCE_PROFESSION = 7, 8
LOOT_TABLES = ("creature", "gameobject", "item", "reference", "pickpocketing", "fishing", "mail", "disenchant",
               "prospecting", "milling", "skinning", "spell")
SPELL_DBC = os.path.join(paths.SERVER, "dbc", "Spell.dbc")
SKILL_LINE_DBC = os.path.join(paths.SERVER, "dbc", "SkillLine.dbc")
SKILL_LINE_ABILITY_DBC = os.path.join(paths.SERVER, "dbc", "SkillLineAbility.dbc")
COL_EFFECT, COL_ITEM_TYPE = 71, 107        # Spell.dbc: Effect[3], EffectItemType[3]
EFFECT_CREATE_ITEM = 24
PROFESSION_CATEGORIES = (9, 11)             # SkillLine.CategoryID: secondary skills, professions
TRANSMOG_COST_CURVE = 43       # GlobalCurve.Type: the transmog cost per level
SET_NOT_IN_UI = 0x1            # TransmogSet.Flags: not in the sets UI (0x2 hidden until collected, 0x4 Alliance only,
                               # 0x8 Horde only, 0x10 PvP)
RANGED_SLOT = 14               # Enum.TransmogOutfitSlot.WeaponRanged
RANGED_INVENTORY_SLOT = 17     # 3.3.5's ranged slot (0-based)
RANGED_OPTION = 3              # Enum.TransmogOutfitSlotOption.RangedWeapon


def set_race_rule(row, conditions):
    condition = conditions.get(row["ConditionID"])
    races = condition["RaceMasks"] if condition else (0, 0)
    low, high = races[0] & 0xFFFFFFFF, races[1] & 0xFFFFFFFF
    return 0x8000 | (low & 0x7FF) if low or high else 0


def collection_of(item_class, subclass, inventory_type):
    if item_class == 4:
        if subclass == SHIELD_SUBCLASS and inventory_type == 14:
            return 18
        if subclass in ARMOR_SUBCLASSES:
            return ARMOR.get(inventory_type, 0)
        return 0
    if item_class == 2:
        return WEAPONS.get(subclass, 0)
    return 0


class Strings:
    def __init__(self):
        self.data = bytearray(b"\0")
        self.at = {"": 0}

    def add(self, text):
        text = text or ""
        if text not in self.at:
            self.at[text] = len(self.data)
            self.data += text.encode("utf-8") + b"\0"
        return self.at[text]


def ported_items():
    """our item entry -> (retail's item id, its ItemModifiedAppearanceID: 0 for the item as it drops) of the ported
    ones (retail_items.py: `retail:<item>` and `retail:<item>:<ItemModifiedAppearanceID>`)"""
    out = {}
    if os.path.exists(ITEMS_LEDGER):
        with open(ITEMS_LEDGER, encoding="utf-8") as f:
            for line in f:
                if line.startswith("retail:"):
                    key, value = line.rstrip("\n").split("\t")
                    parts = key.split(":")
                    out[int(value)] = (int(parts[1]), int(parts[2]) if len(parts) > 2 else 0)
    return out


def realm_items():
    """(entry, class, subclass, InventoryType, displayid, Quality, AllowableClass, AllowableRace, name, FlagsExtra) of every armour
    and weapon of the realm's world with a display (world_sql: its SQL, not the database)"""
    rows = [r for r in world_sql.rows("item_template", "entry") if (r.get("displayid") or 0) > 0 and r.get("class") in (2, 4)]
    return [(r["entry"], r["class"], r["subclass"], r["InventoryType"], r["displayid"], r["Quality"],
             r.get("AllowableClass", -1), r.get("AllowableRace", -1), r["name"], r.get("FlagsExtra", 0) or 0)
            for r in sorted(rows, key=lambda r: r["entry"])]


def curve_points(tables, curve):
    return sorted((p for p in tables["CurvePoint"] if p["CurveID"] == curve), key=lambda p: p["OrderIndex"])


def cost_per_level(tables):
    """copper per cost unit at each level 1.. (GlobalCurve type 43: one point a level)"""
    curve = next(row["CurveID"] for row in tables["GlobalCurve"] if row["Type"] == TRANSMOG_COST_CURVE)
    points = [(p["Pos"][0], p["Pos"][1]) for p in curve_points(tables, curve)]
    levels = int(points[-1][0])
    out = []
    for level in range(1, levels + 1):
        value = next(v for x, v in points if x == level)
        out.append(int(round(value)))
    return out


def realm_sources(tables, entries):
    """item entry -> Enum.TransmogSource as the realm hands the item out (the first way that applies)"""
    journal = {row["ItemID"] for row in tables["JournalEncounterItem"]}
    quest, vendor, achievement, loot = set(), set(), set(), set()
    for row in world_sql.rows("quest_template"):
        quest.update(row.get(c) for c in ["RewardItem%d" % n for n in range(1, 5)] + ["RewardChoiceItemID%d" % n for n in range(1, 7)])
    vendor.update(r["item"] for r in world_sql.rows("npc_vendor"))
    vendor.update(r["item"] for r in world_sql.rows("game_event_npc_vendor"))
    achievement.update(r["ItemID"] for r in world_sql.rows("achievement_reward"))
    for table in LOOT_TABLES:
        loot.update(r["Item"] for r in world_sql.rows("%s_loot_template" % table) if r.get("Reference", 0) == 0)

    skills = Dbc.load(SKILL_LINE_DBC)
    professions = {skills.u32(i, 0) for i in range(skills.count) if skills.u32(i, 1) in PROFESSION_CATEGORIES}
    abilities = Dbc.load(SKILL_LINE_ABILITY_DBC)
    trade_spells = {abilities.u32(i, 2) for i in range(abilities.count) if abilities.u32(i, 1) in professions}
    spells = Dbc.load(SPELL_DBC)
    crafted = set()
    for i in range(spells.count):
        if spells.u32(i, 0) not in trade_spells:
            continue
        for k in range(3):
            if spells.i32(i, COL_EFFECT + k) == EFFECT_CREATE_ITEM:
                crafted.add(spells.u32(i, COL_ITEM_TYPE + k))

    out = {}
    for entry in entries:
        if entry in loot and entry in journal:
            out[entry] = SOURCE_JOURNAL_ENCOUNTER
        elif entry in quest:
            out[entry] = SOURCE_QUEST
        elif entry in vendor:
            out[entry] = SOURCE_VENDOR
        elif entry in achievement:
            out[entry] = SOURCE_ACHIEVEMENT
        elif entry in crafted:
            out[entry] = SOURCE_PROFESSION
        elif entry in loot:
            out[entry] = SOURCE_WORLD_DROP
    return out


def illusions(tables, strings):
    """the retail illusions 3.3.5 can draw, each with the realm's enchantment of its visual"""
    enchants = Dbc.load(ENCHANT_DBC)
    visuals = Dbc.load(ITEM_VISUALS_DBC)
    known_visuals = {visuals.u32(i, 0) for i in range(visuals.count)}
    by_visual = {}
    for i in range(enchants.count):
        by_visual.setdefault(enchants.u32(i, 31), []).append((enchants.u32(i, 0), enchants.str(i, 14)))
    retail_enchants = {row["ID"]: row for row in tables["SpellItemEnchantment"]}
    out = []
    for row in tables["TransmogIllusion"]:
        enchant = retail_enchants.get(row["SpellItemEnchantmentID"])
        if not enchant:
            continue
        flags = row["Flags"] & 0xFFFFFFFF
        name = enchant["Name_lang"]
        if flags & ILLUSION_HIDDEN:
            realm, visual = 0, 0
        else:
            visual = enchant["ItemVisual"]
            candidates = by_visual.get(visual) if visual in known_visuals else None
            if not candidates:
                continue
            same = [c for c in candidates if c[1] == name]
            realm = (same or candidates)[0][0]
        source_text = "" if flags & ILLUSION_HIDDEN else ", ".join(sorted({c[1] for c in by_visual[visual]}))
        out.append((row["ID"], realm, visual, row["TransmogCost"], flags, strings.add(name), strings.add(source_text),
                    enchant["IconFileDataID"]))
    return out


def icon_file_ids():
    """the retail icons the catalogue names by FileDataID (retail_filedata.py packs them)"""
    tables = retail_db2.Tables()
    appearances = {row["ID"]: row for row in tables["ItemAppearance"]}
    ids = set()
    for row in tables["ItemModifiedAppearance"]:
        if row["ItemID"] in HIDDEN_ITEMS:
            ids.add(appearances[row["ItemAppearanceID"]]["DefaultIconFileDataID"])
    strings = Strings()
    ids.update(i[7] for i in illusions(tables, strings))
    ids.discard(0)
    return ids


def generate(archive=True, sql=None):
    """archive False: the SQL alone (to `sql`, default SQL), the game's archive untouched."""
    tables = retail_db2.Tables()
    ported = ported_items()
    strings = Strings()

    # retail's sources of each item: the modifier 0 one first (the item as it drops)
    by_item = {}
    for row in tables["ItemModifiedAppearance"]:
        by_item.setdefault(row["ItemID"], []).append(row)
    for rows in by_item.values():
        rows.sort(key=lambda r: (r["ItemAppearanceModifierID"] != 0, r["OrderIndex"], r["ID"]))

    appearances = {row["ID"]: row for row in tables["ItemAppearance"]}
    holidays = {row["ID"]: row["RequiredTransmogHoliday"] for row in tables["TransmogHoliday"]}
    sources = []
    source_of_ima = {}
    items = realm_items()
    handed_out = realm_sources(tables, {row[0] for row in items})
    same_look = []   # (retail's appearance of an item, the item's source): its others of the same look
    taken = set()    # sources a realm item is already of
    shared = 0
    for entry, item_class, subclass, inventory_type, display, quality, classes, races, name, flags_extra in items:
        collection = collection_of(item_class, subclass, inventory_type)
        retail_item, variant = ported.get(entry, (entry, 0))
        # retail's hidden appearances are its own items here (below), not a ported copy of them
        if retail_item in HIDDEN_ITEMS:
            continue
        retail = by_item.get(retail_item, [])
        # retail's appearance of the item: one it lets the wardrobe collect -- the item as it drops, or the one
        # appearance a ported item's other appearances are an item each for
        valid = [r for r in retail if r["TransmogSourceTypeEnum"] not in RETAIL_INVALID and (not variant or r["ID"] == variant)]
        if not collection or not valid:
            continue
        ima = valid[0]
        # one item a source: the first by entry (3.3.5's own before any copy the realm's SQL may still hold)
        if ima["ID"] in taken:
            shared += 1
            continue
        taken.add(ima["ID"])
        source_of_ima[ima["ID"]] = ima["ID"]
        same_look.extend((each, ima) for each in retail if each["ItemAppearanceID"] == ima["ItemAppearanceID"])
        flags = SOURCE_HIDDEN_UNTIL_COLLECTED if ima["TransmogSourceTypeEnum"] == RETAIL_HIDDEN_UNTIL_COLLECTED else 0
        flags |= (SOURCE_HORDE_ONLY if flags_extra & 1 else 0) | (SOURCE_ALLIANCE_ONLY if flags_extra & 2 else 0)
        sources.append((ima["ID"], entry, ima["ItemAppearanceID"], display, classes & 0xFFFFFFFF, races & 0xFFFFFFFF,
                        strings.add(name), 0, appearances[ima["ItemAppearanceID"]]["UiOrder"], holidays.get(ima["ID"], 0),
                        collection, inventory_type, quality,
                        handed_out.get(entry, max(0, ima["TransmogSourceTypeEnum"])), flags, item_class, subclass))

    if shared:
        print("  %d realm items of a source another (lower) entry is of: left out" % shared)

    # an appearance of an item no realm item is of looks as the item's source when it has the same look (a set naming
    # it shows that source); one of another look has none, and a set naming it is not the realm's
    for each, ima in same_look:
        source_of_ima.setdefault(each["ID"], ima["ID"])

    # retail's hidden appearances: its own items, named and drawn as retail has them
    retail_item = {row["ID"]: row for row in tables["Item"]}
    sparse = {row["ID"]: row for row in tables["ItemSparse"] if row["ID"] in HIDDEN_ITEMS}
    for item in HIDDEN_ITEMS:
        ima = by_item[item][0]
        rec = retail_item[item]
        inventory_type = rec["InventoryType"]
        sources.append((ima["ID"], item, ima["ItemAppearanceID"], 0, 0xFFFFFFFF, 0xFFFFFFFF,
                        strings.add(sparse[item]["Display_lang"]),
                        appearances[ima["ItemAppearanceID"]]["DefaultIconFileDataID"],
                        appearances[ima["ItemAppearanceID"]]["UiOrder"], 0, ARMOR[inventory_type], inventory_type,
                        sparse[item]["OverallQualityID"], max(0, ima["TransmogSourceTypeEnum"]), SOURCE_HIDDEN,
                        rec["ClassID"], rec["SubclassID"]))
        source_of_ima[ima["ID"]] = ima["ID"]

    # sets all of whose pieces the realm has
    descriptions = {row["ID"]: row["Description_lang"] for row in tables["ItemNameDescription"]}
    groups = {row["ID"]: row["Name_lang"] for row in tables["TransmogSetGroup"]}
    set_items = {}
    for row in tables["TransmogSetItem"]:
        set_items.setdefault(row["TransmogSetID"], []).append(row)
    sets, items_out = [], []
    conditions = {row["ID"]: row for row in tables["PlayerCondition"]}
    for row in tables["TransmogSet"]:
        pieces = set_items.get(row["ID"], [])
        if row["Flags"] & SET_NOT_IN_UI or not pieces or any(p["ItemModifiedAppearanceID"] not in source_of_ima for p in pieces):
            continue
        sets.append((row["ID"], strings.add(row["Name_lang"]), strings.add(descriptions.get(row["ItemNameDescriptionID"], "")),
                     row["ClassMask"] & 0xFFFFFFFF, row["TransmogSetGroupID"], strings.add(groups.get(row["TransmogSetGroupID"], "")),
                     row["ParentTransmogSetID"], row["Flags"] & 0xFFFFFFFF, row["UiOrder"], row["PatchIntroduced"],
                     row["ExpansionID"], set_race_rule(row, conditions)))
        for p in pieces:
            items_out.append((row["ID"], source_of_ima[p["ItemModifiedAppearanceID"]], p["Flags"] & 0xFFFFFFFF))

    illusions_out = illusions(tables, strings)

    outfits = [(row["ID"], row["Cost"], strings.add(row["Name_lang"]), row["OrderIndex"], row["Source"], row["Flags"],
                row["SetType"]) for row in sorted(tables["TransmogOutfitEntry"], key=lambda r: r["OrderIndex"])]
    cost = cost_per_level(tables)
    situations = [(row["ID"], strings.add(row["Name_lang"]), row["SituationEnum"], row["Flags"],
                   row["TransmogSituationGroupID"], row["OrderIndex"]) for row in tables["TransmogSituation"]]
    situation_groups = [(row["ID"], row["TransmogSituationTriggerID"], row["OrderIndex"], row["Flags"])
                        for row in tables["TransmogSituationGroup"]]
    triggers = [(row["ID"], strings.add(row["Name_lang"]), strings.add(row["Description_lang"]), row["TriggerEnum"],
                 row["Flags"]) for row in tables["TransmogSituationTrigger"]]

    subclasses = {row["SubClassID"]: row for row in tables["ItemSubClass"] if row["ClassID"] in (2, 4)
                  and (row["ClassID"] == 2 or row["SubClassID"] == SHIELD_SUBCLASS)}
    names = [0] * 29
    for subclass, collection in list(WEAPONS.items()) + [(SHIELD_SUBCLASS, 18)]:
        row = subclasses.get(subclass) if collection != 18 else next(
            r for r in tables["ItemSubClass"] if r["ClassID"] == 4 and r["SubClassID"] == SHIELD_SUBCLASS)
        if row:
            names[collection] = strings.add(row["VerboseName_lang"] or row["DisplayName_lang"])

    blob = bytearray(b"ATWD")
    blob += struct.pack("<12I", VERSION, len(sources), len(sets), len(items_out), len(illusions_out), len(outfits),
                        len(cost), len(situations), len(situation_groups), len(triggers), len(names), len(strings.data))
    for s in sources:
        blob += struct.pack("<7IIiI8B", *s[:10], *s[10:17], 0)
    for s in sets:
        blob += struct.pack("<8IiIBxH", *s)
    for s in items_out:
        blob += struct.pack("<3I", *s)
    for s in illusions_out:
        blob += struct.pack("<8I", *s)
    for s in outfits:
        blob += struct.pack("<3Ii4B", s[0], s[1], s[2], s[3], s[4], s[5], s[6], 0)
    for value in cost:
        blob += struct.pack("<I", value)
    for s in situations:
        blob += struct.pack("<2I4B", *s)
    for s in situation_groups:
        blob += struct.pack("<2I2B2x", *s)
    for s in triggers:
        blob += struct.pack("<3I2B2x", *s)
    for name in names:
        blob += struct.pack("<I", name)
    blob += strings.data
    if archive:
        write_archive(ARCHIVE, [(NAME, bytes(blob))])

    write_sql(sources, illusions_out, outfits, cost, tables, items_out, sql or SQL)

    hidden = sum(1 for s in sources if s[14] & SOURCE_HIDDEN)
    print("%d sources (%d hidden), %d visuals; %d sets (%d pieces); %d illusions; %d outfit entries; cost to level %d; "
          "%d situations; %d bytes -> %s" % (len(sources), hidden, len({s[2] for s in sources}), len(sets),
                                             len(items_out), len(illusions_out), len(outfits), len(cost),
                                             len(situations), len(blob), ARCHIVE))
    print("wrote", sql or SQL)


def write_sql(sources, illusions_out, outfits, cost, tables, set_items, path=SQL):
    slots = sorted(tables["TransmogOutfitSlotInfo"], key=lambda r: r["ID"])
    options = sorted(tables["TransmogOutfitSlotOption"], key=lambda r: r["ID"])
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def table(f, name, columns, key, rows, fmt):
        f.write("DROP TABLE IF EXISTS `%s`;\n" % name)
        f.write("CREATE TABLE `%s` (\n%s,\n  PRIMARY KEY (%s)\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;\n" % (
            name, ",\n".join("  `%s` %s" % c for c in columns), key))
        for i in range(0, len(rows), 1000):
            f.write("INSERT INTO `%s` VALUES\n" % name)
            f.write(",\n".join(fmt % r for r in rows[i:i + 1000]) + ";\n")

    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Generated by pipeline/tools/retail_wardrobe.py: the wardrobe's catalogue for the server (AGENTS.md,\n"
                "-- \"Our own wardrobe\"). Do not edit.\n")
        table(f, "atherion_wardrobe_source",
              [("source", "INT UNSIGNED NOT NULL"), ("item", "INT UNSIGNED NOT NULL"), ("visual", "INT UNSIGNED NOT NULL"),
               ("collection", "TINYINT UNSIGNED NOT NULL"), ("flags", "TINYINT UNSIGNED NOT NULL"),
               ("holiday", "INT UNSIGNED NOT NULL")],
              "`source`", [(s[0], s[1], s[2], s[10], s[14] & 3, s[9]) for s in sources], "(%d,%d,%d,%d,%d,%d)")
        table(f, "atherion_wardrobe_illusion",
              [("id", "INT UNSIGNED NOT NULL"), ("enchantment", "INT UNSIGNED NOT NULL"), ("visual", "INT UNSIGNED NOT NULL"),
               ("flags", "INT UNSIGNED NOT NULL")],
              "`id`", [(i[0], i[1], i[2], i[4]) for i in illusions_out], "(%d,%d,%d,%d)")
        table(f, "atherion_wardrobe_outfit_entry",
              [("id", "INT UNSIGNED NOT NULL"), ("cost", "INT UNSIGNED NOT NULL"), ("orderIndex", "INT NOT NULL"),
               ("source", "TINYINT UNSIGNED NOT NULL"), ("flags", "TINYINT UNSIGNED NOT NULL"),
               ("setType", "TINYINT UNSIGNED NOT NULL")],
              "`id`", [(o[0], o[1], o[3], o[4], o[5], o[6]) for o in outfits], "(%d,%d,%d,%d,%d,%d)")
        table(f, "atherion_wardrobe_cost", [("level", "TINYINT UNSIGNED NOT NULL"), ("copper", "INT UNSIGNED NOT NULL")],
              "`level`", [(n + 1, c) for n, c in enumerate(cost)], "(%d,%d)")
        # 3.3.5 wears a ranged weapon in a slot of its own: retail's WeaponRanged outfit slot (its enum, which
        # retail's panel draws when the game shows a ranged slot), costed as retail's main hand "Ranged Weapon" option
        ranged_cost = next(r["ItemCostMultiplier"] for r in options if r["OptionEnum"] == RANGED_OPTION)
        table(f, "atherion_wardrobe_slot",
              [("slot", "TINYINT UNSIGNED NOT NULL"), ("inventorySlot", "TINYINT UNSIGNED NOT NULL"),
               ("collection", "TINYINT UNSIGNED NOT NULL"), ("flags", "INT UNSIGNED NOT NULL"),
               ("itemCost", "FLOAT NOT NULL"), ("illusionCost", "FLOAT NOT NULL")],
              "`slot`", [(r["TransmogOutfitSlotEnum"], r["InventorySlotEnum"], r["TransmogCollectionType"], r["Flags"],
                          r["ItemCostMultiplier"], r["IllusionCostMultiplier"]) for r in slots] +
              [(RANGED_SLOT, RANGED_INVENTORY_SLOT, 0, 0, ranged_cost, 0.0)],
              "(%d,%d,%d,%d,%r,%r)")
        slot_of_info = {r["ID"]: r["TransmogOutfitSlotEnum"] for r in slots}
        table(f, "atherion_wardrobe_slot_option",
              [("slot", "TINYINT UNSIGNED NOT NULL"), ("option", "TINYINT UNSIGNED NOT NULL"),
               ("flags", "INT UNSIGNED NOT NULL"), ("itemCost", "FLOAT NOT NULL"), ("illusionCost", "FLOAT NOT NULL")],
              "`slot`, `option`", [(slot_of_info[r["TransmogOutfitSlotInfoID"]], r["OptionEnum"], r["Flags"],
                                    r["ItemCostMultiplier"], r["IllusionCostMultiplier"]) for r in options],
              "(%d,%d,%d,%r,%r)")
        # a set's pieces, as Wardrobe.bin's setItems: collecting a set collects each piece's source (decided 2026-11-08;
        # the run engine's settlement, through mod-atherion-wardrobe's WardrobeCollect.h)
        table(f, "atherion_wardrobe_set_item",
              [("set", "INT UNSIGNED NOT NULL"), ("source", "INT UNSIGNED NOT NULL"), ("flags", "INT UNSIGNED NOT NULL")],
              "`set`, `source`", sorted(set(set_items)), "(%d,%d,%d)")


if __name__ == "__main__":
    # --sql-only <path>: the catalogue's SQL alone, to <path>; the game's archive is not written
    if len(sys.argv) == 3 and sys.argv[1] == "--sql-only":
        generate(archive=False, sql=sys.argv[2])
    else:
        generate()

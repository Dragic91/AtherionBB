"""Retail's toys as the realm's items: every Toy of retail an item of the realm, its use the toy's spell
(retail_spells.py ports the spells).

  python tools/retail_toys.py build              the client's tables (work/retail_toys.json), the world's items
                                                 (out/sql/world_retail_toys.sql), the report out/retail_toys/toys.md
  python tools/retail_toys.py pack <archive>     the client's tables and the items' icons into <archive>

A toy item 3.3.5 has too (its Item.dbc row: the Orb of Deception, a trinket in 3.3.5) is retail's item under its own
id, as retail kept it: its records become retail's (a toy, not equipped). Every other one gets retail's item id where
it is free (pipeline/ledger/items.tsv, `retail:<item>`, the ledger the retail items share). Each is retail's item as
3.3.5's records hold it:
  * Item (appendix DBFilesClient\\Atherion\\Item.<n>.dbc) and item_dbc: class, subclass, sound, material, display,
    inventory type, sheathing -- retail's;
  * ItemDisplayInfo (appendix): an item's icon is its display's in 3.3.5 -- one display per retail icon (the item's
    appearance's DefaultIconFileDataID, else the item's IconFileDataID), naming nothing but the icon;
  * item_template: name, quality, flags, faction flags, prices, classes and races, item and required level, required
    skill (a skill of an expansion's tier -- retail's 2506 "Draenor Engineering" -- as its parent line where 3.3.5 has
    only that), stack and count limits, bonding, description, duration, holiday, and the item's effects (ItemEffect
    through ItemXItemEffect, by LegacySlotIndex: spell, trigger, charges, cooldown, category and its cooldown).
What 3.3.5's records cannot hold is listed per item in the report: a trigger past 3.3.5's (retail's 5 on pickup,
7 on looted), a sixth effect, a category or skill past 3.3.5's columns, a limit category, races past 3.3.5's word.
Flags: retail's first word has 3.3.5's meanings but bit 0x100000 (retail DISABLE_AUTO_QUOTES, 3.3.5 IGNORE_FOR_AURAS),
which is left out; of the second only the faction bits (0x1 Horde, 0x2 Alliance) and 0x4 (buy price with an extended
cost) mean the same (inferred from TrinityCore's enums of both versions: ItemFlags, ItemFlags2).
Bonding: retail's 0..4 are 3.3.5's (none, on acquire, on equip, on use, quest).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dbc import StringBlock, build  # noqa: E402
from paths import OUT, WORK  # noqa: E402

REPORT_DIR = os.path.join(OUT, "retail_toys")
SQL_PATH = os.path.join(OUT, "sql", "world_retail_toys.sql")
WORK_PATH = os.path.join(WORK, "retail_toys.json")
ITEM_DISPLAY_COLUMNS = 25
FLAGS_SAME = 0xFFFFFFFF & ~0x100000
FLAGS2_SAME = 0x1 | 0x2 | 0x4
TRIGGERS = {0: 0, 1: 1, 2: 2, 6: 6}     # use, equip, on hit, learn: the same numbers in both
SMALLINT = 32767


# 3.3.5's classes' bits. An item that names none of them (143544, 143545: the Demon Hunter) goes to every class: the
# realm's item check drops it otherwise
PLAYABLE_CLASSES = 0x5FF


def allowable_class(mask):
    mask = int32(mask)
    return mask if mask == -1 or mask & PLAYABLE_CLASSES else -1


def sql_str(s):
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "") + "'"


def int32(v):
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= 0x80000000 else v


def icon_row(our_id, icon, strings):
    values = [our_id, 0, 0, 0, 0, strings.add(icon)] + [0] * (ITEM_DISPLAY_COLUMNS - 6)
    return struct.pack("<%dI" % ITEM_DISPLAY_COLUMNS, *values)


def build_toys():
    import world_sql
    from retail_db2 import Tables
    from retail_items import Ledger, game_table, listfile_names
    from retail_spells import encode, index_rows, schema
    t = Tables()
    game_items = game_table("Item")
    game_item_ids = set(game_items.ids())
    game_displays = game_table("ItemDisplayInfo")
    game_skills = set(game_table("SkillLine").ids())
    game_holidays = set(game_table("Holidays").ids())
    game_categories = set(game_table("SpellCategory").ids())
    world = {int(r["entry"]) for r in world_sql.rows("item_template")}
    item_ledger, display_ledger = Ledger("items"), Ledger("item_displays")
    taken = set(game_items.ids()) | world
    display_floor = max(game_displays.ids())
    icons = listfile_names("interface/icons/")

    effects = {}
    for r in t["ItemXItemEffect"]:
        e = t["ItemEffect"].get(r["ItemEffectID"])
        if e:
            effects.setdefault(r["ItemID"], []).append(e)
    first_appearance = {}
    for r in t["ItemModifiedAppearance"]:
        best = first_appearance.get(r["ItemID"])
        if not best or (r["ItemAppearanceModifierID"], r["OrderIndex"], r["ID"]) < (
                best["ItemAppearanceModifierID"], best["OrderIndex"], best["ID"]):
            first_appearance[r["ItemID"]] = r

    strings = StringBlock()
    item_rows, display_rows, sql_rows, dbc_sql, report = [], [], [], [], []
    display_of_icon, icon_files, categories = {}, {}, set()
    kept, unread = [], []
    toy_items = {}      # the realm's toy items (ours) -> retail's Toy.Flags
    # the items the toys' spells create (a toy's starfish, its offering kit): items of the realm as the toys are, not
    # toys themselves
    ledger_spells = json.load(open(os.path.join(OUT, "retail_spells", "toys.json"), encoding="utf-8"))
    toy_ids = {r["ItemID"] for r in t["Toy"]}
    created = sorted({e["EffectItemType"] for s in ledger_spells.values() for e in s.get("effects", [])
                      if e["Effect"] in (24, 157) and e["EffectItemType"] and e["EffectItemType"] not in toy_ids})
    entries = [(r["ItemID"], r) for r in t["Toy"]] + [(i, None) for i in created]
    created_count = 0
    for item_id, toy in sorted(entries, key=lambda x: x[0]):
        item, sparse = t["Item"].get(item_id), t["ItemSparse"].get(item_id)
        if not item or not sparse:
            unread.append(item_id)
            continue
        gaps = []
        if item_id in game_item_ids:
            kept.append(item_id)
            ours = item_id
        else:
            ours = item_ledger.get("retail:%d" % item_id, max(taken), taken, prefer=item_id)
        taken.add(ours)
        if toy:
            toy_items[ours] = toy["Flags"]
        else:
            created_count += 1

        ima = first_appearance.get(item_id)
        appearance = t["ItemAppearance"].get(ima["ItemAppearanceID"]) if ima else None
        icon = (appearance["DefaultIconFileDataID"] if appearance else 0) or item["IconFileDataID"]
        display = 0
        if icon:
            if icon not in display_of_icon:
                name = icons.get(icon)
                name = os.path.splitext(os.path.basename(name))[0] if name else "FileData%d" % icon
                display_of_icon[icon] = display_ledger.get("icon:%d" % icon, display_floor, set(game_displays.ids()))
                icon_files[name] = icon
                display_rows.append(icon_row(display_of_icon[icon], name, strings))
            display = display_of_icon[icon]
        else:
            gaps.append("no icon")

        item_rows.append(struct.pack("<8i", ours, item["ClassID"], item["SubclassID"],
                                     item["Sound_override_subclassID"], item["Material"], display,
                                     item["InventoryType"], item["SheatheType"]))
        dbc_sql.append("(%d,%d,%d,%d,%d,%d,%d,%d)" % (ours, item["ClassID"], item["SubclassID"],
                                                      item["Sound_override_subclassID"], item["Material"], display,
                                                      item["InventoryType"], item["SheatheType"]))

        flags = sparse["Flags"]
        races = sparse["AllowableRaces"]
        races = races if isinstance(races, list) else [races, 0]
        race_mask = -1 if races[0] == -1 else races[0]
        if races[0] != -1 and races[1] not in (0, -1):
            gaps.append("races past 3.3.5's word (0x%x)" % (races[1] & 0xFFFFFFFF))
        skill, rank = sparse["RequiredSkill"], sparse["RequiredSkillRank"]
        if skill and skill not in game_skills:
            parent = t["SkillLine"].get(skill)
            parent = parent["ParentSkillLineID"] if parent else 0
            if parent in game_skills:
                skill = parent
            else:
                gaps.append("required skill %d (3.3.5 has no such line)" % skill)
                skill, rank = 0, 0
        holiday = sparse["RequiredHoliday"]
        if holiday and holiday not in game_holidays:
            gaps.append("holiday %d (3.3.5 has not got it)" % holiday)
            holiday = 0
        if sparse["LimitCategory"]:
            gaps.append("limit category %d" % sparse["LimitCategory"])

        spells = []
        for e in sorted(effects.get(item_id, []), key=lambda e: (e["LegacySlotIndex"], e["ID"])):
            trigger = TRIGGERS.get(e["TriggerType"])
            if trigger is None:
                gaps.append("effect spell %d trigger %d (past 3.3.5's)" % (e["SpellID"], e["TriggerType"]))
                continue
            category = e["SpellCategoryID"]
            if category > SMALLINT:
                gaps.append("effect spell %d category %d (past 3.3.5's column)" % (e["SpellID"], category))
                category = 0
            if category and category not in game_categories:
                categories.add(category)
            spells.append((e["SpellID"], trigger, e["Charges"], e["CoolDownMSec"], category, e["CategoryCoolDownMSec"]))
        if len(spells) > 5:
            gaps.append("%d effects (3.3.5 holds five)" % len(spells))
            spells = spells[:5]
        spells += [(0, 0, 0, -1, 0, -1)] * (5 - len(spells))

        bonding = sparse["Bonding"] if sparse["Bonding"] <= 4 else 1
        if sparse["Bonding"] > 4:
            gaps.append("bonding %d" % sparse["Bonding"])
        name = sparse["Display_lang"] or "Item %d" % item_id
        values = [ours, item["ClassID"], item["SubclassID"], item["Sound_override_subclassID"], sql_str(name[:255]),
                  display, min(sparse["OverallQualityID"], 7), int32(flags[0] & FLAGS_SAME), flags[1] & FLAGS2_SAME,
                  max(1, sparse["VendorStackCount"]), sparse["BuyPrice"], sparse["SellPrice"], item["InventoryType"],
                  allowable_class(sparse["AllowableClass"]), int32(race_mask), sparse["ItemLevel"],
                  min(sparse["RequiredLevel"], 255), skill, rank, sparse["MaxCount"], max(1, sparse["Stackable"])]
        for s in spells:
            values += list(s)
        values += [bonding, sql_str(sparse["Description_lang"] or ""), item["Material"], item["SheatheType"],
                   sparse["DurationInInventory"], holiday, 12340]
        sql_rows.append("(%s)" % ",".join(str(v) for v in values))
        report.append((item_id, ours, name, toy["SourceText_lang"] if toy else "(created by a toy's spell)",
                       [s[0] for s in spells if s[0]], gaps))

    # the effects' categories 3.3.5 has not got: retail's rows (their flags) in the client's and the world's tables
    category_rows = index_rows(t, "SpellCategory", categories)
    category_blob, category_sql = encode(schema("SpellCategory"), category_rows)

    os.makedirs(WORK, exist_ok=True)
    with open(WORK_PATH, "w", encoding="utf-8") as f:
        json.dump({"tables": {"Item": build(32, item_rows).hex(),
                              "ItemDisplayInfo": build(ITEM_DISPLAY_COLUMNS * 4, display_rows, strings.bytes()).hex(),
                              "SpellCategory": category_blob.hex()},
                   "icons": icon_files}, f)

    cols = ("`entry`,`class`,`subclass`,`SoundOverrideSubclass`,`name`,`displayid`,`Quality`,`Flags`,`FlagsExtra`,"
            "`BuyCount`,`BuyPrice`,`SellPrice`,`InventoryType`,`AllowableClass`,`AllowableRace`,`ItemLevel`,"
            "`RequiredLevel`,`RequiredSkill`,`RequiredSkillRank`,`maxcount`,`stackable`,")
    cols += ",".join("`spellid_{0}`,`spelltrigger_{0}`,`spellcharges_{0}`,`spellcooldown_{0}`,`spellcategory_{0}`,"
                     "`spellcategorycooldown_{0}`".format(n) for n in range(1, 6))
    cols += ",`bonding`,`description`,`Material`,`sheath`,`duration`,`HolidayId`,`VerifiedBuild`"
    # the toys the realm cannot make work stay out of the box (retail_toys_dropped.py); their items stay the realm's
    from retail_toys_dropped import read as read_dropped
    dropped = read_dropped()
    os.makedirs(os.path.dirname(SQL_PATH), exist_ok=True)
    with open(SQL_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Retail's toys as the realm's items (pipeline/tools/retail_toys.py): inserted, or brought up to date.\n")
        f.write("SET NAMES utf8mb4;\n")
        f.write("CREATE TABLE IF NOT EXISTS `atherion_toy` (\n  `item` INT UNSIGNED NOT NULL,\n"
                "  `flags` INT UNSIGNED NOT NULL COMMENT 'retail Toy.Flags',\n  PRIMARY KEY (`item`)\n"
                ") ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='the Toy Box: retail''s toys the realm has';\n")
        f.write("START TRANSACTION;\nDELETE FROM `atherion_toy`;\n")
        f.write("INSERT INTO `atherion_toy` (`item`,`flags`) VALUES\n%s;\n" % ",\n".join(
            "(%d,%d)" % (item, flags) for item, flags in sorted(toy_items.items()) if item not in dropped))
        for start in range(0, len(sql_rows), 500):
            f.write("REPLACE INTO `item_template` (%s) VALUES\n%s;\n" % (cols, ",\n".join(sql_rows[start:start + 500])))
        for start in range(0, len(dbc_sql), 1000):
            f.write("REPLACE INTO `item_dbc` (`ID`,`ClassID`,`SubclassID`,`Sound_Override_Subclassid`,`Material`,"
                    "`DisplayInfoID`,`InventoryType`,`SheatheType`) VALUES\n%s;\n" % ",\n".join(dbc_sql[start:start + 1000]))
        if category_sql:
            f.write("REPLACE INTO `spellcategory_dbc` (%s) VALUES\n%s;\n" % (
                ",".join("`%s`" % c for c, _, _ in schema("SpellCategory")), ",\n".join(category_sql)))
        f.write("COMMIT;\n")

    whole = sum(1 for r in report if not r[5])
    lines = ["# Retail's toys as the realm's items", "",
             "%d toys and items their spells create: %d items ported (%d whole, %d with something 3.3.5's records cannot hold, below; %d of them "
             "3.3.5's items under their own ids, rewritten as retail's), %d without an item record in retail's "
             "tables (%s)." % (
                 len(report) + len(unread), len(report), whole, len(report) - whole, len(kept),
                 len(unread), ", ".join(map(str, unread))),
             "%d displays (one per icon); %d spell categories 3.3.5 had not, ported with them; %d of the items are the "
             "ones the toys' spells create." % (len(display_rows), len(category_rows), created_count), "",
             "| retail item | ours | name | source | spells | not held |", "|---|---|---|---|---|---|"]
    for item_id, ours, name, source, spells, gaps in report:
        lines.append("| %d | %d | %s | %s | %s | %s |" % (item_id, ours, name.replace("|", "/"),
                                                         (source or "").replace("\n", " ").replace("|", "/")[:120],
                                                         ", ".join(map(str, spells)), "; ".join(gaps)))
    os.makedirs(REPORT_DIR, exist_ok=True)
    with open(os.path.join(REPORT_DIR, "toys.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    item_ledger.save()
    display_ledger.save()
    print("\n".join(lines[2:4]))
    print(SQL_PATH)


def pack_toys(archive):
    import glob
    import retail_cdn
    import storm
    from paths import GAME_DATA
    from retail_items import held_names
    from retail_spells import appendix_name
    data = json.load(open(WORK_PATH, encoding="utf-8"))
    held = held_names([p for p in glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))
                       if os.path.basename(p).lower() != os.path.basename(archive).lower()])
    entries = [(appendix_name(table, held), bytes.fromhex(blob)) for table, blob in data["tables"].items()]
    for path, _ in entries:
        print("  " + path)
    icons = {name: fdid for name, fdid in data["icons"].items()
             if ("interface\\icons\\%s.blp" % name).lower() not in held}
    retail_cdn.fetch(icons.values())
    for name, fdid in sorted(icons.items()):
        entries.append(("Interface\\Icons\\%s.blp" % name, retail_cdn.read(fdid)))
    storm.write_archive(archive, entries)
    print("%s: %d tables, %d icons (%d held already)" % (archive, len(data["tables"]), len(icons),
                                                         len(data["icons"]) - len(icons)))


def main():
    args = sys.argv[1:]
    if args == ["build"]:
        build_toys()
    elif args[:1] == ["pack"] and len(args) == 2:
        pack_toys(args[1])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

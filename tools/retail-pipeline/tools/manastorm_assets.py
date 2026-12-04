"""Manastorm's client assets: every ID the port references, resolved through CoA's client tables to files, each file to its archive and the
whole dependency chain, and every DBC row checked against our tables. Read-only (S2): nothing is packed or deployed, no client runs.

  python -I pipeline/tools/manastorm_assets.py resolve [--server-data DIR]   seeds -> rows -> files; writes docs/manastorm/data/assets_*.tsv
  python -I pipeline/tools/manastorm_assets.py mutate                        the walk failing on a mutated reference (an ID with no file)
  python -I pipeline/tools/manastorm_assets.py coverage DIR                  every asset ID in agent 1's TSVs (DIR/*.tsv) is in the inventory

Sources (docs/goals/MANASTORM_PORT.md section 2, MANASTORM_PROGRESS.md S0):
  CoA server     upstream 029d5025e in E:/WOW FRESH AZEROTH CORE SERVER/manastorm-ref/coa-upstream, read with `git archive` / `git show`:
                 the module's data/sql/db-world base + updates (the updater's set, in its order) and src/*.cpp constants, and the
                 repository's data/sql/base/db_world tables (spawns, templates) for the stock rows the module points at.
  CoA client     the official client D:/COA TEST (Ascension wins), every file compared with the repack's copy; manastorm_chain.py says how
                 Ascension.exe orders its archives (read by IDA).
  Ours           the game folder's chain (offline/common.py chain_order) with every DBFilesClient\\Atherion appendix, and the ID ranges our
                 client synthesizes for retail rows (client/WoW/Source/Retail/Visuals/Visuals.h, SoundInterface/SoundInterface2.h).

Every reference that does not resolve is a row with its reason in assets_missing.tsv; nothing is skipped. Exit status: 0 when no reference of
Manastorm's own content is missing and no DBC collision is unresolved, else 1.
"""
import argparse
import collections
import csv
import glob
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import manastorm_formats as fmt  # noqa: E402
import manastorm_relocate as reloc  # noqa: E402
import manastorm_sql as msql  # noqa: E402
import paths  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
DATA_OUT = os.path.join(REPO, "docs", "manastorm", "data")
REF = os.environ.get("MANASTORM_REF", os.path.join(paths.WORKSPACE, "manastorm-ref", "coa-upstream"))
REF_COMMIT = "029d5025eddf426529485dc64932d2c27df8f431"
MODULE = "modules/mod-manastorm-endless"
BSL = "\\"

# The ID ranges our client fills at run time from retail rows (count as taken for collisions):
#   Visuals.h: RETAIL_VISUAL_BASE 200000 (SpellVisual), RETAIL_KIT_BASE 300000 (SpellVisualKit), RETAIL_KIT_GROUP_BASE 900000 (group kits),
#   RETAIL_CHAIN_BASE 0x400000; SoundInterface2.h: RETAIL_SOUNDKIT_BASE 0x01000000 (SoundEntries ids from there up are retail SoundKits).
# The bounds, from retail's own tables at the pinned build 12.1.5.70575 (retail_db2.py, read 2026-11-07): SpellVisual max ID 195626,
# SpellVisualKit max ID 286991; a group kit is RETAIL_KIT_GROUP_BASE + a counter (SpellVisuals.cpp:177 s_nextGroup), at most one per stage
# of every retail visual (7 stages), so 900000 + 7 * 195626 bounds it; SpellChainEffects 0x400000 + retail's id; SoundKit 0x01000000 up.
SYNTH = {"SpellVisual": [(200000, 200000 + 195626)],
         "SpellVisualKit": [(300000, 300000 + 286991), (900000, 900000 + 7 * 195626)],
         "SpellChainEffects": [(0x400000, 0x7FFFFFFF)],
         "SoundEntries": [(0x01000000, 0x7FFFFFFF)]}

# ---------------------------------------------------------------------------------------------------------------------------------------
# the reference


def ref_tree():
    """The module and the base world tables at REF_COMMIT, unpacked once into WORK."""
    dest = os.path.join(mc.WORK, "ref", REF_COMMIT[:12])
    stamp = os.path.join(dest, ".done")
    if not os.path.exists(stamp):
        os.makedirs(dest, exist_ok=True)
        for part in (MODULE, "data/sql/base/db_world"):
            p = subprocess.run(["git", "-C", REF, "archive", REF_COMMIT, part], capture_output=True, check=True)
            tarfile.open(fileobj=io.BytesIO(p.stdout)).extractall(dest, filter="data")
        open(stamp, "w").write(REF_COMMIT)
    return dest


def module_rows(tree):
    rows = msql.Rows()
    world = os.path.join(tree, MODULE, "data", "sql", "db-world")
    files = []
    for sub in ("base", "updates"):
        for p in sorted(glob.glob(os.path.join(world, sub, "*.sql"))):
            files.append(p)
            with open(p, encoding="utf-8", errors="replace") as f:
                rows.feed(f.read(), "%s/data/sql/db-world/%s/%s" % (MODULE, sub, os.path.basename(p)))
    return rows, files


BASE_TABLES = ("creature", "creature_template", "creature_template_model", "gameobject", "gameobject_template", "item_template", "game_tele",
               "creature_template_spell")


def base_rows(tree):
    """CoA's data/sql/base/db_world (stock AzerothCore's tables with CoA's edits): the stock rows the module points at."""
    cache = os.path.join(mc.WORK, "ref", REF_COMMIT[:12] + ".base.pickle")
    import pickle
    if os.path.exists(cache):
        with open(cache, "rb") as f:
            return pickle.load(f)
    rows = msql.Rows()
    for t in BASE_TABLES:
        p = os.path.join(tree, "data", "sql", "base", "db_world", t + ".sql")
        with open(p, encoding="utf-8", errors="replace") as f:
            rows.feed(f.read(), "data/sql/base/db_world/%s.sql" % t)
    with open(cache, "wb") as f:
        pickle.dump(rows, f)
    return rows


CONST = re.compile(r"constexpr\s+(?:uint32|ObjectGuid::LowType|int32)\s+(\w+)\s*=\s*(\d+)\s*;")
ARRAY = re.compile(r"constexpr\s+std::array<uint32,\s*\d+>\s+(\w+)\s*=\s*\{\{(.*?)\}\}", re.S)


def module_constants(tree):
    """(name, value, file, line) of every uint32 constant of the module's C++, and every std::array<uint32> (the voice pools)."""
    out = []
    for p in sorted(glob.glob(os.path.join(tree, MODULE, "src", "*.*"))):
        text = open(p, encoding="utf-8", errors="replace").read()
        rel = "%s/src/%s" % (MODULE, os.path.basename(p))
        for m in CONST.finditer(text):
            out.append((m.group(1), int(m.group(2)), rel, text.count("\n", 0, m.start()) + 1))
        for m in ARRAY.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            for v in re.findall(r"\b(\d+)\b", re.sub(r"//[^\n]*", "", m.group(2))):
                out.append((m.group(1) + "[]", int(v), rel, line))
        for m in re.finditer(r"constexpr\s+uint32\s+(\w+)\s*=\s*(\d+)\s*;", text):
            pass
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------
# seeds: every ID the port references, with where it came from

def none_id(v):
    """A DBC or SQL field's "none": 0, -1 read signed, or -1 read as an unsigned 32-bit word (0xFFFFFFFF). Never followed as an id: every
    lookup of a row goes through Walk.row, and the visual, kit, effect and sound walkers test the same before they record a visit."""
    return v is None or v == 0 or v == 0xFFFFFFFF or (isinstance(v, int) and v < 0)


# The account's run currencies (design section 3: Bedlam Bullion is an account balance, `atherion_run_account_currency`, sent in 0x07AE):
# CurrencyTypes id -> why. Its row and its category come across; 0x07AE's handler marks its bit known in the client
ACCOUNT_CURRENCIES = {603: "design section 3, 'Spending the account's currency': Bedlam Bullion (item 1297307), an account balance "
                           "shown through 0x07AE (CurrencyTypes 603, category 5, bit 61)"}
CURRENCY_BIT = 3   # CurrencyTypes' known-currency bit (3.3.5: ID, ItemID, CategoryID, BitIndex), 1-based: 1-64 (CurrencyApi.cpp:116-122,
#                    AzerothCore Player.cpp:14632 sets 1 << (BitIndex - 1))
# Currencies held as items in the currency-token bag (BagFamily 0x2000) whose rows come across, so the currency tab shows them
# (main, 2026-11-08, design section 3: Bonzo Bolts in the currency tab, CurrencyTypes 602 on the realm's DBC and our client together)
ITEM_CURRENCIES = {602: "design section 3: Bonzo Bolts (item 1297308), a currency-token item, shown in the currency tab as on Ascension "
                        "(CurrencyTypes 602, category 5; on a free bit, not 603's 61)"}
# Bits main fixed; any other appended row keeps CoA's bit when it is free, else takes the lowest free bit above our highest
FIXED_BITS = {603: 61}
TOKEN_FAMILY = 0x2000   # BAG_FAMILY_MASK_CURRENCY_TOKENS (AzerothCore ItemTemplate.h:240)


# Rows the port does not carry, so the walk does not seed them (main's decisions)
NOT_PORTED = {
    ("item", 97919): "Scroll of Fortune VII: Abilities", ("item", 97921): "Scroll of Fortune IX: Abilities",
    ("item", 97942): "Scroll of Fortune X: Talents",   # CoA's classless scrolls (39_manastorm_fortune_case_loot.sql), not ported:
    # MANASTORM_DATABASE_MIGRATIONS.md (section 1b replaces the classless scrolls); their ids are our retail toys
}


class Seeds:
    def __init__(self):
        self.ids = collections.OrderedDict()   # (kind, id) -> {"src": [..], "own": bool}
        self.not_ported = collections.Counter()

    def add(self, kind, value, src, own=True):
        if value in (None, 0, "", -1) or isinstance(value, tuple):
            return
        if (kind, value) in NOT_PORTED:
            self.not_ported[(kind, value)] += 1
            return
        if isinstance(value, int) and value < 0:
            return   # a negative npc_vendor item is a reference to another vendor's list (AzerothCore), not an item
        if isinstance(value, float):
            value = int(value)
        key = (kind, value)
        e = self.ids.setdefault(key, {"src": [], "own": False})
        if len(e["src"]) < 6 and src not in e["src"]:
            e["src"].append(src)
        e["own"] = e["own"] or own


def normpath(path):
    """Backslashes, '..' steps collapsed (a TOC's ..\\SharedXML line), as the client's file system resolves them."""
    parts = []
    for p in path.replace("/", BSL).split(BSL):
        if p == "..":
            if parts:
                parts.pop()
        elif p not in ("", "."):
            parts.append(p)
    return BSL.join(parts)


def where(row):
    return "%s:%s" % (row["_file"], row["_line"])


# table -> [(column, kind)] for module SQL rows
SEED_COLUMNS = {
    "creature_template": [("entry", "creature")],
    "creature_template_model": [("CreatureDisplayID", "display")],
    "gameobject_template": [("entry", "gameobject"), ("displayId", "godisplay")],
    "manastorm_segment": [("map_id", "map"), ("runtime_map_id", "map"), ("objective_creature_entry", "creature"),
                          ("runtime_objective_creature_entry", "creature"), ("dungeon_encounter_id", "encounter"), ("start_game_tele_id", "tele")],
    "manastorm_affix_catalog": [("root_spell_id", "spell"), ("death_trigger_spell_id", "spell"), ("secondary_death_trigger_spell_id", "spell"),
                                ("helper_creature_entry_1", "creature"), ("helper_creature_entry_2", "creature"), ("normal_message_id", "message"),
                                ("endgame_message_id", "message")],
    "manastorm_affix_rank_spell": [("spell_id", "spell")],
    "manastorm_cache_bracket": [("cache_item_entry", "item")],
    "manastorm_cache_unlock_requirement": [("item_entry", "item")],
    "manastorm_material_cache_pool": [("item_entry", "item")],
    "manastorm_greedy_demon_rule": [("creature_entry", "creature")],
    "manastorm_treasure_keeper_rule": [("creature_entry", "creature"), ("ability_case_item", "item"), ("talent_case_item", "item")],
    "manastorm_potential_reward": [("item_entry", "item")],
    "manastorm_reward_rule": [("item_entry", "item")],
    "manastorm_unlock": [("intro_message_id", "message"), ("completion_message_id", "message")],
    "manastorm_unlock_message": [("icon", "icon")],
    "manastorm_private_creature": [("id", "creature"), ("map", "map")],
    "manastorm_floor_experience": [("rdf_dungeon_id", "lfg")],
    "npc_vendor": [("entry", "creature"), ("item", "item")],
    "item_loot_template": [("Entry", "item"), ("Item", "item")],
    "reference_loot_template": [("Item", "item")],
    "spell_script_names": [("spell_id", "spell")],
    "creature": [("id1", "creature"), ("id", "creature"), ("map", "map")],
    "gameobject": [("id", "gameobject"), ("map", "map")],
}
# loot candidate pools the caches are filled from by INSERT ... SELECT (each row an item that a cache can give)
POOL_TABLES = ("manastorm_greedy_demon_loot_pool",)
CONST_KIND = (("NPC_", "creature"), ("SPELL_", "spell"), ("GO_", "gameobject"), ("ITEM_", "item"))


def collect_seeds(tree, rows, base, consts, server_data):
    s = Seeds()
    stock = {"creature": {r.get("entry") for r in base.get("creature_template")},
             "gameobject": {r.get("entry") for r in base.get("gameobject_template")},
             "item": {r.get("entry") for r in base.get("item_template")}}
    for table, cols in SEED_COLUMNS.items():
        for r in rows.get(table):
            for col, kind in cols:
                v = r.get(col)
                if v is None:
                    continue
                own = not (kind in stock and v in stock[kind])
                s.add(kind, v, "%s.%s %s" % (table, col, where(r)), own)
    for table in POOL_TABLES:
        for r in rows.get(table):
            v = r.get("item_entry")
            s.add("item", v, "%s.item_entry %s (a loot pool: scope pool, its port decided by MANASTORM_REWARDS.md)" % (table, where(r)), False)
    for table, rs in rows.tables.items():
        if table.startswith("tmp_ms_") and rs and "Item" in rs[0]:
            for r in rs:
                v = r.get("Item")
                s.add("item", v, "%s.Item %s (a cache candidate pool: scope pool, its port decided by MANASTORM_REWARDS.md)" % (table, where(r)), False)
    # manastorm_tele_owner: the game_tele rows the module owns, then their maps
    owned_tele = {r.get("id") for r in rows.get("manastorm_tele_owner")}
    for r in rows.get("game_tele"):
        if r.get("id") in owned_tele:
            s.add("map", r.get("map"), "game_tele.map %s (manastorm_tele_owner)" % where(r), True)
    # spawn GUIDs -> the stock spawn rows of CoA's base world (and the module's own spawns)
    cre = {r.get("guid"): r for r in base.get("creature")}
    cre.update({r.get("guid"): r for r in rows.get("creature")})
    gob = {r.get("guid"): r for r in base.get("gameobject")}
    gob.update({r.get("guid"): r for r in rows.get("gameobject")})
    for table in ("manastorm_segment_spawn", "manastorm_chaotic_link_spawn"):
        for r in rows.get(table):
            g = r.get("spawn_guid")
            c = cre.get(g)
            if c is None:
                s.add("missing_spawn", g, "%s.spawn_guid %s: no creature row with this guid in CoA's base world or the module" % (table, where(r)), True)
                continue
            e = c.get("id1", c.get("id"))
            s.add("creature", e, "%s.spawn_guid %d -> creature %s" % (table, g, c["_file"]), e not in stock["creature"])
    for r in rows.get("manastorm_hub_return"):
        g = gob.get(r.get("gameobject_guid"))
        if g is None:
            s.add("missing_spawn", r.get("gameobject_guid"), "manastorm_hub_return.gameobject_guid %s: no gameobject row" % where(r), True)
        else:
            s.add("gameobject", g.get("id"), "manastorm_hub_return %s -> gameobject %s" % (where(r), g["_file"]), g.get("id") not in stock["gameobject"])
    for name, value, src, line in consts:
        for prefix, kind in CONST_KIND:
            if name.startswith(prefix):
                s.add(kind, value, "%s %s:%d" % (name, src, line), not (kind in stock and value in stock[kind]))
        if src.endswith("ManastormVoiceOfMillhouse.cpp") and name.endswith("[]") or name in ("INTRO_FIRST_TIME",):
            s.add("sound", value, "%s %s:%d" % (name, src, line), True)
    # the UPDATE statements' literal ids (map / display / entry / item columns)
    for src, line, text in rows.skipped:
        if not text.upper().startswith("UPDATE"):
            continue
        for col, kind in (("runtime_map_id", "map"), ("map_id", "map"), ("displayId", "godisplay"), ("CreatureDisplayID", "display"),
                          ("objective_creature_entry", "creature"), ("runtime_objective_creature_entry", "creature"), ("cache_item_entry", "item"),
                          ("item_entry", "item"), ("spell_id", "spell"), ("root_spell_id", "spell")):
            for m in re.finditer(r"`?\b%s`?\s*=\s*(\d+)" % col, text):
                s.add(kind, int(m.group(1)), "UPDATE %s:%d (%s)" % (src, line, col), True)
    # the client's own Manastorm tables
    t = mc.dbc("coa", "Manastorm")
    for i in range(t.count):
        rid = t.u32(i, 0)
        s.add("map", t.u32(i, 1), "Manastorm.dbc %d col 1 (map)" % rid, True)
        s.add("encounter", t.u32(i, 3), "Manastorm.dbc %d col 3 (dungeon encounter)" % rid, True)
    # the account's run currencies (design section 3, "Spending the account's currency"): their CurrencyTypes rows come across, so the
    # currency frame lists them; 0x07AE carries their balance
    for cid, why in list(ACCOUNT_CURRENCIES.items()) + list(ITEM_CURRENCIES.items()):
        s.add("currency", cid, why, True)
    t = mc.dbc("coa", "ManastormMessages")
    for i in range(t.count):
        s.add("message", t.u32(i, 0), "ManastormMessages.dbc row", True)
        s.add("icon", t.str(i, 4), "ManastormMessages.dbc %d col 4 (icon)" % t.u32(i, 0), True)
    t = mc.dbc("coa", "Achievement")
    for i in range(t.count):   # 3.3.5 layout: title enUS col 4, description enUS col 21 (client/WoW/Source/DB/Rec/AchievementRec.h)
        if re.search(r"manastorm", t.str(i, 4) + " " + t.str(i, 21), re.I) and "Brawler" not in t.str(i, 21):
            s.add("achievement", t.u32(i, 0), "Achievement.dbc %d %r" % (t.u32(i, 0), t.str(i, 4)), True)
    t = mc.dbc("coa", "SpellCustomAttr")
    for i in range(t.count):
        if t.u32(i, 5) & 0x80:   # AscManastorm.cpp LoadoutErrors: SpellCustomAttr +0x14 & 0x80, a Manastorm loadout spell
            s.add("spell", t.u32(i, 1), "SpellCustomAttr.dbc %d col 5 & 0x80 (loadout spell)" % t.u32(i, 0), True)
    # the client's Manastorm files by name, and every interface file whose text names Manastorm
    coa = mc.chain("coa")
    for key, (idx, name, size) in coa.where().items():
        if idx < 0:
            continue
        low = key
        if re.search(r"manastorm|millificent", low):
            s.add("file", name, "a CoA client file named for Manastorm (%s)" % os.path.basename(coa.order[idx]), True)
    for key, (idx, name, size) in list(coa.where().items()):
        if idx >= 0 and key.startswith("interface\\") and key.endswith((".lua", ".xml", ".toc")) and size < 4 << 20:
            data = coa.read(name)
            if data and b"anastorm" in data:
                s.add("file", name, "an interface file whose text names Manastorm", True)
        if idx >= 0 and key.startswith("interface\\addons\\ascension_manastorm\\") and key.endswith(".xml"):
            text = coa.read(name).decode("latin-1")
            for m in re.finditer(r'<Attribute\s+name="item"\s+value="(\d+)"', text):
                s.add("item", int(m.group(1)), "%s:%d <Attribute name=item> (a potential reward the queue frame shows)" % (name, text.count("\n", 0, m.start()) + 1), True)
    if server_data:
        add_server_data(s, server_data, stock)
    # main's decisions (MANASTORM_PROGRESS.md, 2026-11-07 21:25 and 22:45): Ascension's own maps in 821, 908 and 1760-1806 that a Manastorm
    # row names come across whole (27); the range's other 20 are dropped
    ours_map = set(ours_ids("Map"))
    cmap = mc.dbc("coa", "Map")
    for i in range(cmap.count):
        mid = cmap.u32(i, 0)
        if mid in WHOLE_MAPS and mid not in ours_map:
            # main, 22:45: only the maps a Manastorm row names come across (27); the other 20 of the range are dropped
            if ("map", mid) in s.ids:
                s.add("map", mid, "main 21:25 / 22:45: Ascension's own map %d %s, which a Manastorm row names, comes across whole" % (
                    mid, cmap.str(i, 1)), True)
    return s, stock


WHOLE_MAPS = {821, 908} | set(range(1760, 1807))


# agent 1's TSVs: a column named like one of these carries ids of that kind
SERVER_COLUMNS = {"creature": ("entry", "creature_entry", "creature_id", "npc_entry", "objective_creature_entry", "helper_creature_entry_1",
                               "helper_creature_entry_2", "id1", "summon_entry"),
                  "display": ("modelid", "display_id", "creature_display_id", "creaturedisplayid", "modelid1", "modelid2", "modelid3", "modelid4"),
                  "gameobject": ("gameobject_entry", "go_entry"),
                  "godisplay": ("displayid_go", "go_display_id", "gameobject_display_id"),
                  "spell": ("spell_id", "spell", "spellid", "root_spell_id", "trigger_spell", "visual_spell", "spell1", "spell2", "spell3",
                            "spell4", "spell5", "spell6", "spell7", "spell8", "spellid_1", "spellid_2", "spellid_3", "spellid_4", "spellid_5"),
                  "spellvisual": ("spell_visual_id", "visual_id", "spellvisual"),
                  "item": ("item", "item_entry", "item_id", "cache_item_entry", "reward_item"),
                  "itemdisplay": ("item_display_id", "displayid_item"),
                  "map": ("map", "map_id", "runtime_map_id"),
                  "area": ("area", "area_id", "zone_id"),
                  "sound": ("sound_id", "soundid", "sound"),
                  "music": ("music_id", "zone_music_id")}


# agent 1's closure.tsv (kind, id, first_reason): its kinds that name an asset, as this walk's kinds; the others (spawn GUIDs, loot and
# reference ids, gossip menus) are server rows with no client asset of their own (their creatures and items are in the closure already)
CLOSURE_KINDS = {"creature": "creature", "display": "display", "gameobject": "gameobject", "item": "item", "map": "map", "spell": "spell",
                 "message": "message", "tele": "tele"}
CLOSURE_SKIPPED = ("spawn_guid", "creature_loot", "creature_ref", "gossip_menu", "reference", "go_guid")
# agent 1's template rows from the repack's database (gameobjects.tsv, creatures.tsv: `data` is the row as a JSON list in the table's
# column order): gameobject_template entry 0, displayId 2; creature_template_model CreatureID 0, CreatureDisplayID 2
SERVER_TEMPLATES = {"go": {}, "ctm": collections.defaultdict(list)}


def read_server_templates(folder):
    import json
    for name, table, key in (("gameobjects.tsv", "gameobject_template", "go"), ("creatures.tsv", "creature_template_model", "ctm")):
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            continue
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("table") != table:
                    continue
                try:
                    d = json.loads(row["data"])
                    entry, display = int(d[0]), int(d[2])
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if key == "go":
                    SERVER_TEMPLATES["go"][entry] = display
                elif display not in SERVER_TEMPLATES["ctm"][entry]:
                    SERVER_TEMPLATES["ctm"][entry].append(display)


SPELL_SET = "spell_append.tsv"
RENUMBER = {}   # a Manastorm spell's CoA id -> the id agent 1 appends it under (spell_append.tsv's "old id" column)
BUILT_ROWS = "mobility_rows.tsv"
# Spells the port builds rather than takes (S3 review 3, finding 1): the 36 mobility support rows 1300400-1300435, which CoA's module
# makes at run time as copies of 1300179 (ManastormMobilityClient.cpp:150-188) and sends Ascension's client by 0x092A; no Spell.dbc
# holds them. spell -> (template, {column: agent 1's client value}): spell_append.tsv's "client row" names mobility_rows.tsv and its
# source "a copy of <template>"; mobility_rows.tsv gives the client side's non-zero fields
BUILT_SPELLS = {}
# the Spell index fields: each names a row of the table the client reads for the spell (SpellRec.h; DBC column = offset / 4 before the
# strings, then 136-203 the four localised strings): category 1, focus object 18, cast time 28, duration 40, range 46, effect radius
# 92-94, totem categories 222-223, required areas 224, rune cost 226, missile 227, power display 228, description variables 232,
# difficulty 233. A value with no row in the CoA client's table is a missing row, a fault unless assets_missing.tsv lists it
SPELL_INDEX = ((1, "SpellCategory"), (18, "SpellFocusObject"), (28, "SpellCastTimes"), (40, "SpellDuration"), (46, "SpellRange"),
               (92, "SpellRadius"), (93, "SpellRadius"), (94, "SpellRadius"), (222, "TotemCategory"), (223, "TotemCategory"),
               (224, "AreaGroup"), (226, "SpellRuneCost"), (227, "SpellMissile"), (228, "PowerDisplay"), (232, "SpellDescriptionVariables"),
               (233, "SpellDifficulty"))
# every column Walk.spell follows: a built row may change none of them (its references would not be its template's)
SPELL_REF_COLUMNS = ({c for c, _ in SPELL_INDEX} | {131, 132, 133, 134} | set(range(71, 74)) | set(range(95, 98)) | set(range(107, 119)))


# the columns a built row may set apart from its template, as CoA's module builds the support rows (ManastormMobilityClient.cpp:160-186):
# the id, Attributes (| DO_NOT_DISPLAY | NO_AURA_CANCEL), AuraInterruptFlags, ProcFlags, ProcCharges, the rank text cleared (162-168
# and its locale mask 169), SpellFamilyName. The description (170) is the template's whole text: CoA copies the row's strings
# (row = originalRows[0]); a TSV cannot hold its CR LF, so agent 1's value is the text up to the first line break, read as the same
BUILT_MAY_DIFFER = {0, 4, 32, 34, 36, 208} | set(range(162, 170))
SPELL_TEXT = set(range(136, 152)) | set(range(153, 169)) | set(range(170, 186)) | set(range(187, 203))


def built_rows():
    """Each built spell's client row against its template: (rows of what it sets apart, faults)."""
    t = mc.dbc("coa", "Spell")
    out, faults = [], []
    for sid, (template, fields) in sorted(BUILT_SPELLS.items()):
        i = t.row(template)
        if i is None:
            faults.append("built spell %d: its template %d has no CoA Spell row" % (sid, template))
            continue
        for c in range(t.fields):
            mine = fields.get(c, "" if c in SPELL_TEXT else "0")
            theirs = t.str(i, c) if c in SPELL_TEXT else str(t.u32(i, c))
            if mine == theirs:
                continue
            if c in SPELL_TEXT and theirs.replace("\r", "\n").split("\n")[0] == mine and c not in BUILT_MAY_DIFFER:
                continue   # the TSV's cut of a multi-line text: the row carries the template's whole text
            out.append({"spell": sid, "template": template, "column": c,
                        "template_value": theirs.replace("\r", "\\r").replace("\n", "\\n"),
                        "client_value": mine.replace("\r", "\\r").replace("\n", "\\n"),   # whole values may hold line breaks now
                        "allowed": "yes" if c in BUILT_MAY_DIFFER else "NO"})
            if c not in BUILT_MAY_DIFFER:
                faults.append("built spell %d column %d: %r, its template %d has %r: not a column CoA's construction sets" % (
                    sid, c, mine[:40], template, theirs[:40]))
    return out, faults


def read_built(folder):
    """BUILT_SPELLS from agent 1's spell_append.tsv and mobility_rows.tsv (its client side)."""
    BUILT_SPELLS.clear()
    path, rows = os.path.join(folder, SPELL_SET), os.path.join(folder, BUILT_ROWS)
    if not (os.path.exists(path) and os.path.exists(rows)):
        return
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            m = re.search(r"a copy of (\d+)", row.get("source (why the port needs it)") or "")
            if BUILT_ROWS in (row.get("client row") or "") and m and (row.get("spell") or "").strip().isdigit():
                BUILT_SPELLS[int(row["spell"])] = (int(m.group(1)), {})
    # agent 1's writer (manastorm_walk.py) keeps each value whole, escaping backslash, tab, line feed and carriage return as \\, \t,
    # \n, \r, and says so in the value column's header, so the column is found by its leading word and the escapes undone here
    unescape = {"\\": "\\", "t": "\t", "n": "\n", "r": "\r"}
    with open(rows, encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        value = next((c for c in reader.fieldnames or [] if c == "value" or c.startswith("value ")), None)
        if value is None:
            raise SystemExit("%s has no value column: %s" % (BUILT_ROWS, reader.fieldnames))
        for row in reader:
            sid = int(row["spell"]) if row["spell"].isdigit() else None
            if sid in BUILT_SPELLS and row["side"] in ("client", "client and realm"):
                BUILT_SPELLS[sid][1][int(row["field"])] = re.sub(r"\\(.)", lambda m: unescape.get(m.group(1), m.group(0)), row[value])


def add_spell_set(s, folder, ours_spells):
    """Agent 1's spell set (spell_append.tsv: every spell the migrations append as a new row, with why): the one source of truth for
    Manastorm's spells. Each is a seed whose client chain the walk resolves; one our base table already has is stock (not appendable:
    manastorm_spell_set.py reports it)."""
    path = os.path.join(folder, SPELL_SET)
    if not os.path.exists(path):
        return
    RENUMBER.clear()
    read_built(folder)
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for n, row in enumerate(csv.DictReader(f, delimiter="\t"), 2):
            v = (row.get("spell") or "").strip()
            old = next((val.strip() for col, val in row.items() if col and col.startswith("old id") and val and val.strip().isdigit()), "")
            if v.isdigit():
                v = int(v)
                if old:
                    # a spell agent 1 renumbered (spell_renumber.tsv): listed under its new id; Ascension's row is the old one, appended under v
                    RENUMBER[int(old)] = v
                    v = int(old)
                s.add("spell", v, "agent 1 %s:%d (%s)" % (SPELL_SET, n, (row.get("source (why the port needs it)") or "")[:60]), v not in ours_spells)


def add_server_data(s, folder, stock=None):
    """Agent 1's rows as seeds. A creature, object or item of CoA's base world, a display or spell our base table already has, is stock;
    the rest is own (the same rule as this walk's own seeds)."""
    closure = os.path.join(folder, "closure.tsv")
    read_server_templates(folder)
    if os.path.exists(closure):
        base = {"display": set(mc.dbc("ours", "CreatureDisplayInfo").ids()), "spell": set(mc.dbc("ours", "Spell").ids())}
        with open(closure, encoding="utf-8", errors="replace", newline="") as f:
            for n, row in enumerate(csv.DictReader(f, delimiter="\t"), 2):
                kind = CLOSURE_KINDS.get(row.get("kind", ""))
                v = row.get("id", "")
                if not kind or not v.lstrip("-").isdigit():
                    continue
                v = int(v)
                own = True
                if stock and kind in stock and v in stock[kind]:
                    own = False
                if kind in base and v in base[kind]:
                    own = False
                s.add(kind, v, "agent 1 closure.tsv:%d %s (%s)" % (n, row.get("kind"), row.get("first_reason", "")[:60]), own)
        add_spell_set(s, folder, base["spell"])
        return
    for p in sorted(glob.glob(os.path.join(folder, "*.tsv"))):
        base = os.path.basename(p)
        if base.startswith(("assets_", "ui_", "s0_")):
            continue
        with open(p, encoding="utf-8", errors="replace", newline="") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for n, row in enumerate(reader, 2):
                for col, val in row.items():
                    if col is None or val is None:
                        continue
                    c = col.strip().lower()
                    for kind, names in SERVER_COLUMNS.items():
                        if c in names and val.strip().isdigit():
                            s.add(kind, int(val), "agent 1 %s:%d %s" % (base, n, col), True)


# ---------------------------------------------------------------------------------------------------------------------------------------
# the walk: seeds -> table rows -> files -> files


class Walk:
    def __init__(self, seeds, stock):
        self.seeds = seeds
        self.stock = stock
        self.coa = mc.chain("coa")
        self.rows = collections.OrderedDict()     # (table, id) -> {"why": [...], "own": bool}
        self.files = collections.OrderedDict()    # lower path -> {"path", "why", "own", "via"}
        self.missing = []                         # (kind, ref, reason, own, why)
        self.notes = collections.Counter()
        self.done = set()
        self.creature_dbc = mc.dbc("coa", "Creature")
        self.creature_by_entry = {}
        for i in range(self.creature_dbc.count):
            self.creature_by_entry.setdefault(self.creature_dbc.u32(i, 1), []).append(self.creature_dbc.u32(i, 19))
        self.sql_models = collections.defaultdict(list)
        self.our_maps = set(ours_ids("Map"))
        self.root = "?"
        self.siblings = collections.defaultdict(list)   # a creature model -> the texture variations its displays name beside it

    def T(self, name):
        return mc.dbc("coa", name)

    def row(self, table, rid, why, own):
        """The CoA row, recorded; None (and a missing row) when the table has no such id. A "none" value is no reference (none_id)."""
        if none_id(rid):
            return None
        t = self.T(table)
        i = t.row(rid) if t else None
        if i is None:
            self.miss("row", "%s %d" % (table, rid), "no %s row %d in the CoA client's table" % (table, rid), own, why)
            return None
        e = self.rows.setdefault((table, rid), {"why": [], "own": False})
        if len(e["why"]) < 4 and why not in e["why"]:
            e["why"].append(why)
        e["own"] = e["own"] or own
        return i

    def miss(self, kind, ref, reason, own, why):
        self.missing.append((kind, ref, reason, own, why))

    def file(self, path, why, own, optional=False, parent=None):
        """parent: the file whose bytes name this one (None: a table row or a seed names it, recorded as a root tag of the seed being walked)."""
        if not path:
            return
        path = normpath(path)
        key = path.lower()
        e = self.files.get(key)
        if e is None:
            hit = self.coa.find(path)
            if not hit and key.endswith((".blp", ".tga")):
                # the texture loader opens a .tga name as .blp and a .blp name as .tga when the first is absent (Services/Texture.cpp)
                alt = path[:-4] + (".tga" if key.endswith(".blp") else ".blp")
                hit = self.coa.find(alt)
                if hit:
                    self.notes["texture: found under the other extension (.blp <-> .tga), as the loader reads it"] += 1
            if not hit:
                if not optional:
                    self.miss("file", path, "no archive of the CoA client holds this file", own, why)
                self.files[key] = None
                return
            e = self.files[key] = {"path": hit[1], "archive": hit[0], "size": hit[2], "why": [], "own": False, "deps": [], "parents": set(),
                                   "direct": set(), "direct_why": []}
            fresh = True
        else:
            if e is None:
                return
            fresh = False
        if len(e["why"]) < 4 and why not in e["why"]:
            e["why"].append(why)
        if parent:
            e["parents"].add(parent.lower())
        else:
            if getattr(self, "cur_row", None):
                e.setdefault("rows", [])
                if self.cur_row not in e["rows"]:
                    e["rows"].append(self.cur_row)
            e["direct"].add((self.root, own))
            if len(e["direct_why"]) < 6 and why not in e["direct_why"]:
                e["direct_why"].append(why)
        became_own = own and not e["own"]
        e["own"] = e["own"] or own
        if fresh or became_own:
            self.follow(e)

    def follow(self, e):
        """A file's own dependencies, by its format."""
        path, low = e["path"], e["path"].lower()
        reader = None
        if low.endswith(".m2"):
            reader = fmt.m2
        elif low.endswith(".wmo") and not re.search(r"_\d{3}\.wmo$", low):
            reader = fmt.wmo_root
        elif low.endswith(".adt"):
            reader = fmt.adt
        elif low.endswith(".toc"):
            reader = fmt.toc
        elif low.endswith(".xml"):
            reader = fmt.xml
        elif low.endswith(".lua"):
            reader = fmt.lua
        if reader is None:
            return
        if e.get("followed"):
            # became own after it was followed as a stock file: its dependencies become own too
            for dep, why, optional in e["depwhy"]:
                self.file(dep, why, e["own"], optional=optional, parent=path)
            return
        e["followed"] = True
        e["depwhy"] = []
        data = self.coa.read(path)
        try:
            deps, notes = reader(path, data)
        except Exception as ex:   # a malformed file is a finding, never skipped
            self.miss("format", path, "its %s reader failed: %s" % (reader.__name__, ex), e["own"], e["why"][0] if e["why"] else "")
            return
        for n in notes:
            self.notes["%s: %s" % (reader.__name__, re.sub(r"\d+", "N", n))] += 1
        for dep, why in deps:
            optional = reader in (fmt.lua, fmt.xml) and why.startswith("a path in")
            e["deps"].append(dep)
            # an .anim the header names is read on demand; a sequence the art never needed may have none (recorded, optional)
            optional = optional or dep.lower().endswith(".anim")
            e["depwhy"].append((dep, "%s of %s" % (why, path), optional))
            self.file(dep, "%s of %s" % (why, path), e["own"], optional=optional, parent=path)
            if dep.lower().endswith(".anim") and not self.files.get(dep.lower()):
                self.notes["m2: sequence outside the model with no .anim file in any archive"] += 1

    # --- kinds ---------------------------------------------------------------------------------------------------------------------

    def creature(self, entry, why, own):
        if ("creature", entry, own) in self.done:
            return
        self.done.add(("creature", entry, own))
        displays = set(self.creature_by_entry.get(entry, []))
        sql = set(self.sql_models.get(entry, []))
        if displays and sql and displays != sql:
            self.notes["creature: Ascension's Creature.dbc display differs from CoA's creature_template_model (Ascension wins)"] += 1
            self.diffs.append(("creature", entry, "Creature.dbc %s, CoA SQL %s" % (sorted(displays), sorted(sql))))
        if not displays and not sql:
            self.miss("creature", "creature %d" % entry, "no display in Ascension's Creature.dbc nor in CoA's creature_template_model", own, why)
        for d in sorted(displays | sql):
            self.display(d, "%s > creature %d" % (why, entry), own)

    def display(self, did, why, own):
        if not did or ("display", did, own) in self.done:
            return
        self.done.add(("display", did, own))
        i = self.row("CreatureDisplayInfo", did, why, own)
        if i is None:
            return
        cdi = self.T("CreatureDisplayInfo")
        why2 = "%s > display %d" % (why, did)
        model_dir = ""
        mi = self.row("CreatureModelData", cdi.u32(i, 1), why2, own)
        if mi is not None:
            cmd = self.T("CreatureModelData")
            model = fmt.model_path(cmd.str(mi, 2))
            model_dir = model.rsplit(BSL, 1)[0] if BSL in model else ""
            self.file(model, why2 + " model", own)
            self.sound_data(cmd.u32(mi, 13), why2 + " model sounds", own)
        for col in (6, 7, 8):
            tex = cdi.str(i, col)
            if tex:
                tpath = "%s%s%s.blp" % (model_dir, BSL, tex)
                self.file(tpath, why2 + " texture variation %d" % (col - 5), own)
                if mi is not None:
                    self.siblings[normpath(model).lower()].append(normpath(tpath).lower())
        self.sound_data(cdi.u32(i, 2), why2 + " sounds", own)
        if cdi.u32(i, 12):
            ni = self.row("NPCSounds", cdi.u32(i, 12), why2 + " NPC sounds", own)
            if ni is not None:
                for c in range(1, 5):
                    self.sound(self.T("NPCSounds").u32(ni, c), why2 + " NPC sound", own)
        if cdi.u32(i, 3):
            xi = self.row("CreatureDisplayInfoExtra", cdi.u32(i, 3), why2, own)
            if xi is not None:
                x = self.T("CreatureDisplayInfoExtra")
                bake = x.str(xi, 20)
                if bake:
                    self.cur_row = ("CreatureDisplayInfoExtra", cdi.u32(i, 3), 20, bake)
                    self.file("Textures\\BakedNpcTextures\\" + bake, why2 + " baked texture", own)
                    self.cur_row = None
                for c in range(8, 19):
                    self.item_display(x.u32(xi, c), why2 + " worn item", own)

    def sound_data(self, sid, why, own):
        if not sid:
            return
        i = self.row("CreatureSoundData", sid, why, own)
        if i is None:
            return
        t = self.T("CreatureSoundData")
        for c in list(range(1, 14)) + list(range(14, 19)) + list(range(19, 23)) + [24, 26, 27, 28, 29, 30, 33, 34, 35, 36]:
            self.sound(t.u32(i, c), why, own)
        # main's S5 decision 2026-11-09 (references followed to their end; manastorm_dbc.py found what the walk left): m_npcsoundID 23
        # (NPCSounds) and m_creatureSoundDataIdpet 37 (the pet's sound data, Unit_C.cpp:9223)
        if t.u32(i, 23):
            ni = self.row("NPCSounds", t.u32(i, 23), why + " NPC sounds", own)
            if ni is not None:
                for c in range(1, 5):
                    self.sound(self.T("NPCSounds").u32(ni, c), why + " NPC sound", own)
        pet = t.u32(i, 37)
        if pet and pet != sid and ("pet sounds", pet, own) not in self.done:
            self.done.add(("pet sounds", pet, own))
            self.sound_data(pet, why + " pet sounds", own)

    def sound(self, sid, why, own):
        if none_id(sid) or ("sound", sid, own) in self.done:
            return
        self.done.add(("sound", sid, own))
        if sid >= 0x01000000:
            self.miss("sound", "SoundEntries %d" % sid, "an id in our retail SoundKit range (0x01000000+)", own, why)
            return
        i = self.row("SoundEntries", sid, why, own)
        if i is None:
            return
        t = self.T("SoundEntries")
        folder = t.str(i, 23)
        for c in range(3, 13):
            f = t.str(i, c)
            if f:
                self.file("%s%s%s" % (folder, BSL if folder else "", f), "%s > SoundEntries %d" % (why, sid), own)
        if t.u32(i, 29):
            self.row("SoundEntriesAdvanced", t.u32(i, 29), "%s > SoundEntries %d" % (why, sid), own)

    def godisplay(self, did, why, own):
        if not did or ("godisplay", did, own) in self.done:
            return
        self.done.add(("godisplay", did, own))
        i = self.row("GameObjectDisplayInfo", did, why, own)
        if i is None:
            return
        t = self.T("GameObjectDisplayInfo")
        self.file(fmt.model_path(t.str(i, 1)), "%s > GO display %d" % (why, did), own)
        for c in range(2, 12):
            self.sound(t.u32(i, c), "%s > GO display %d" % (why, did), own)

    def item(self, entry, why, own):
        if ("item", entry, own) in self.done:
            return
        self.done.add(("item", entry, own))
        if ("item", entry) in NOT_PORTED:
            self.notes["item not ported (NOT_PORTED): %d %s" % (entry, NOT_PORTED[("item", entry)])] += 1
            return
        i = self.row("Item", entry, why, own)
        if i is not None:
            self.item_display(self.T("Item").u32(i, 5), "%s > item %d" % (why, entry), own)

    def item_display(self, did, why, own):
        if not did or ("idi", did, own) in self.done:
            return
        self.done.add(("idi", did, own))
        i = self.row("ItemDisplayInfo", did, why, own)
        if i is None:
            return
        t = self.T("ItemDisplayInfo")
        w = "%s > item display %d" % (why, did)
        base = self.coa.by_basename()
        for c in (1, 2):
            name = t.str(i, c)
            if name:
                self.cur_row = ("ItemDisplayInfo", did, c, re.sub(r"(?i)\.(mdx|mdl|m2)$", "", name))
                self.item_model(fmt.model_path(name), w + " model", own)
                self.cur_row = None
        for c in (3, 4):
            name = t.str(i, c)
            if name:
                self.cur_row = ("ItemDisplayInfo", did, c, name)
                self.by_name(name + ".blp", "item\\objectcomponents\\", w + " model texture", own, base)
                self.cur_row = None
        for c in (5, 6):
            name = t.str(i, c)
            if name:
                self.file("Interface\\Icons\\%s.blp" % re.sub(r"(?i)\.(blp|tga)$", "", name), w + " icon", own)
        for c in range(15, 23):
            name = t.str(i, c)
            if name:
                hits = [k for suffix in ("_u.blp", "_m.blp", "_f.blp", ".blp", "_u.tga", "_m.tga", "_f.tga")
                        for k in base.get((name + suffix).lower(), []) if k.startswith("item\\texturecomponents\\")]
                if not hits:
                    self.miss("file", "Item\\TextureComponents\\*\\%s(_U|_M|_F).blp" % name, "no section texture of this name in any archive", own, w)
                self.cur_row = ("ItemDisplayInfo", did, c, name)
                for k in hits:
                    self.file(self.coa.where()[k][1], w + " section texture", own)
                self.cur_row = None
        if t.u32(i, 23):
            self.item_visual(t.u32(i, 23), w, own)
        if t.u32(i, 11):
            self.visual(t.u32(i, 11), w + " spell visual", own)

    def item_visual(self, vid, w, own):
        if none_id(vid):
            return
        vi = self.row("ItemVisuals", vid, w, own)
        if vi is not None:
            for c in range(1, 6):
                ei = self.row("ItemVisualEffects", self.T("ItemVisuals").u32(vi, c), w + " item visual", own)
                if ei is not None:
                    self.file(fmt.model_path(self.T("ItemVisualEffects").str(ei, 1)), w + " item visual", own)

    def item_model(self, name, why, own):
        """An item model as the character component opens it: <name>.m2, a helm's <name>_<race><sex>.m2 (one per body), a shoulder pair
        L<name> / R<name>; all in Item\\ObjectComponents\\<slot folder>\\."""
        stem = name[:-3].lower() if name.lower().endswith(".m2") else name.lower()
        idx = self.item_index()
        hits = idx.get(stem, []) + idx.get("l" + stem, []) + idx.get("r" + stem, []) + idx.get(("helm", stem), [])
        if not hits:
            self.miss("file", "Item\\ObjectComponents\\*\\%s (.m2, _<race><sex>.m2, L/R)" % name, "no item model of this name in any archive", own, why)
        for k in sorted(set(hits)):
            self.file(self.coa.where()[k][1], why, own)

    def item_index(self):
        if getattr(self, "_items", None) is None:
            self._items = collections.defaultdict(list)
            for k in self.coa.where():
                if k.startswith("item\\objectcomponents\\") and k.endswith(".m2"):
                    b = k.rsplit(BSL, 1)[1][:-3]
                    self._items[b].append(k)
                    m = re.match(r"(.+)_([a-z]{2})([mf])$", b)
                    if m:
                        self._items[("helm", m.group(1))].append(k)
        return self._items

    def by_name(self, name, prefix, why, own, base):
        hits = [k for k in base.get(name.lower(), []) if k.startswith(prefix)]
        if not hits:
            self.miss("file", prefix + "*\\" + name, "no archive holds this item file in any %s folder" % prefix, own, why)
        for k in hits:
            self.file(self.coa.where()[k][1], why, own)

    def spell(self, sid, why, own, depth=0):
        if ("spell", sid, own) in self.done:
            return
        self.done.add(("spell", sid, own))
        if sid in BUILT_SPELLS:
            # a row the port builds (agent 1's mobility_rows.tsv: a copy of its template with a few fields of its own); its references are
            # its template's, read where the template's row is, and the row itself is recorded as built
            template, fields = BUILT_SPELLS[sid]
            e = self.rows.setdefault(("Spell", sid), {"why": [], "own": False})
            if len(e["why"]) < 4 and why not in e["why"]:
                e["why"].append(why)
            e["own"] = e["own"] or own
            i = self.T("Spell").row(template)
            if i is None:
                self.miss("row", "Spell %d" % template, "the template of built spell %d: no Spell row %d in the CoA client's table" % (
                    sid, template), own, why)
                return
            tt = self.T("Spell")
            for c in sorted(SPELL_REF_COLUMNS):
                if fields.get(c, "0") != str(tt.u32(i, c)):
                    self.miss("row", "Spell %d column %d" % (sid, c), "built spell %d differs from its template %d in a reference column (%d: "
                              "%s, the template's %d): its references are not its template's" % (sid, template, c, fields.get(c, "0"),
                                                                                                 tt.u32(i, c)), own, why)
        else:
            i = self.row("Spell", sid, why, own)
        if i is None:
            return
        t = self.T("Spell")
        w = "%s > spell %d" % (why, sid)
        # the index fields: each names a row of another table the client reads for this spell (SpellRec.h; 0, -1 none)
        for c, table in SPELL_INDEX:
            self.row(table, t.u32(i, c), "%s %s (column %d)" % (w, table, c), own)
        for k in range(3):
            eff, aura, misc, miscb = t.u32(i, 71 + k), t.u32(i, 95 + k), t.i32(i, 110 + k), t.u32(i, 113 + k)
            if eff in (53, 54, 92, 156) and misc > 0:   # ENCHANT_ITEM, ENCHANT_ITEM_TEMPORARY, ENCHANT_HELD_ITEM, ENCHANT_ITEM_PRISMATIC
                ei = self.row("SpellItemEnchantment", misc, "%s effect %d enchantment" % (w, k), own)
                if ei is not None:
                    self.item_visual(self.T("SpellItemEnchantment").u32(ei, 31), "%s effect %d enchantment %d" % (w, k, misc), own)
            if eff == 6 and aura == 36 and misc > 0:   # APPLY_AURA MOD_SHAPESHIFT
                fi = self.row("SpellShapeshiftForm", misc, "%s effect %d form" % (w, k), own)
                if fi is not None:
                    for c in range(23, 27):
                        d = self.T("SpellShapeshiftForm").u32(fi, c)
                        if not none_id(d):
                            self.display(d, "%s effect %d form %d display" % (w, k, misc), own)
            if eff == 28:   # SUMMON: EffectMiscValueB is the SummonProperties row
                self.row("SummonProperties", miscb, "%s effect %d summon properties" % (w, k), own)
        for c in (133, 134):
            ii = self.row("SpellIcon", t.u32(i, c), w + " icon", own)
            if ii is not None:
                self.file(fmt.interface_path(self.T("SpellIcon").str(ii, 1)), w + " icon", own)
        for c in (131, 132):
            self.visual(t.u32(i, c), w, own)
        for k in range(3):
            eff, aura, misc = t.u32(i, 71 + k), t.u32(i, 95 + k), t.i32(i, 110 + k)
            trig = t.u32(i, 116 + k)
            if trig and depth < 8:
                self.spell(trig, w + " effect %d trigger" % k, own, depth + 1)
            if eff in (28, 56) or aura in (56, 78, 233):   # SUMMON, SUMMON_PET; auras TRANSFORM, MOUNTED, CHANGE_MODEL_FOR_ALL_HUMANOIDS
                if misc > 0:
                    self.creature(misc, w + " effect %d creature" % k, own)
            if eff in (50, 76, 104, 105, 106, 107) and misc > 0:   # TRANS_DOOR, SUMMON_OBJECT_WILD, SUMMON_OBJECT_SLOT1-4
                self.gameobject(misc, w + " effect %d object" % k, own)
            if eff in (24, 157) and t.u32(i, 107 + k):   # CREATE_ITEM, CREATE_ITEM_2
                self.item(t.u32(i, 107 + k), w + " effect %d item" % k, own)

    def gameobject(self, entry, why, own):
        if ("gameobject", entry, own) in self.done:
            return
        self.done.add(("gameobject", entry, own))
        d = self.go_display.get(entry)
        if d is None:
            self.miss("gameobject", "gameobject %d" % entry, "no gameobject_template row in the module SQL nor CoA's base world (its server row is "
                      "in the repack's database: agent 1)", own, why)
            return
        self.godisplay(d, "%s > gameobject %d" % (why, entry), own)

    def visual(self, vid, why, own):
        if none_id(vid) or ("visual", vid, own) in self.done:
            return
        self.done.add(("visual", vid, own))
        i = self.row("SpellVisual", vid, why, own)
        if i is None:
            return
        t = self.T("SpellVisual")
        w = "%s > visual %d" % (why, vid)
        for c, name in ((1, "precast"), (2, "cast"), (3, "impact"), (4, "state"), (5, "state done"), (6, "channel"), (14, "caster impact"),
                        (15, "target impact"), (22, "missile targeting"), (23, "instant area"), (24, "impact area"), (25, "persistent area")):
            self.kit(t.u32(i, c), "%s %s kit" % (w, name), own)
        if t.u32(i, 8):
            self.effect_name(t.u32(i, 8), w + " missile", own)
        self.sound(t.u32(i, 11), w + " missile sound", own)
        self.sound(t.u32(i, 12), w + " anim event sound", own)

    def kit(self, kid, why, own):
        if none_id(kid) or ("kit", kid, own) in self.done:
            return
        self.done.add(("kit", kid, own))
        i = self.row("SpellVisualKit", kid, why, own)
        if i is None:
            return
        t = self.T("SpellVisualKit")
        w = "%s %d" % (why, kid)
        for c in range(3, 15):   # head .. world effect: SpellVisualEffectName ids
            self.effect_name(t.u32(i, c), w, own)
        self.sound(t.u32(i, 15), w + " sound", own)
        for ai in self.kit_attach.get(kid, []):
            self.row("SpellVisualKitModelAttach", ai, w + " model attach", own)
            self.effect_name(self.T("SpellVisualKitModelAttach").u32(self.T("SpellVisualKitModelAttach").row(ai), 2), w + " model attach", own)

    def effect_name(self, eid, why, own):
        if none_id(eid) or ("effect", eid, own) in self.done:
            return
        self.done.add(("effect", eid, own))
        i = self.row("SpellVisualEffectName", eid, why, own)
        if i is not None:
            self.file(fmt.model_path(self.T("SpellVisualEffectName").str(i, 2)), "%s > effect %d" % (why, eid), own)

    def map(self, mid, why, own):
        # a map our world already has (the stock dungeons and continents) is ours: Manastorm's segments play on our copy of it
        own = own and mid not in self.our_maps
        if ("map", mid, own) in self.done:
            return
        self.done.add(("map", mid, own))
        i = self.row("Map", mid, why, own)
        if i is None:
            return
        t = self.T("Map")
        d = t.str(i, 1)
        w = "%s > map %d %s" % (why, mid, d)
        wdt = "World\\Maps\\%s\\%s.wdt" % (d, d)
        self.file(wdt, w, own)
        e = self.files.get(wdt.lower())
        if e:
            deps, _ = fmt.wdt(e["path"], self.coa.read(e["path"]), d)
            for dep, dw in deps:
                e["deps"].append(dep)
                self.file(dep, "%s %s" % (w, dw), own, optional=dep.lower().endswith(".wdl"), parent=e["path"])
                if dep.lower().endswith(".adt"):
                    xy = re.search(r"_(\d+)_(\d+)\.adt$", dep, re.I)
                    mini = self.minimap.get(("%s\\map%02d_%02d.blp" % (d, int(xy.group(1)), int(xy.group(2)))).lower())
                    if mini:
                        self.file("Textures\\Minimap\\" + mini, "%s minimap of tile %s,%s" % (w, xy.group(1), xy.group(2)), own)
                    else:
                        self.miss("file", "minimap %s %s,%s" % (d, xy.group(1), xy.group(2)), "md5translate.trs names no minimap for this tile", own, w)
        self.row("LoadingScreens", t.u32(i, 57), w + " loading screen", own)
        li = self.T("LoadingScreens").row(t.u32(i, 57)) if t.u32(i, 57) else None
        if li is not None:
            name = self.T("LoadingScreens").str(li, 2)
            self.file(fmt.interface_path(name), w + " loading screen", own)
            if self.T("LoadingScreens").u32(li, 3):
                self.file(fmt.interface_path(re.sub(r"(?i)\.blp$", "", name) + "wide"), w + " loading screen (wide)", own, optional=True)
        at = self.T("AreaTable")
        for ai in self.areas_of_map.get(mid, []):
            aid = at.u32(ai, 0)
            self.area(aid, w, own)
        wma = self.T("WorldMapArea")
        for wi in self.wma_of_map.get(mid, []):
            self.world_map(wma.u32(wi, 0), w, own)
        dm = self.T("DungeonMap")
        for di in self.dmap_of_map.get(mid, []):
            self.row("DungeonMap", dm.u32(di, 0), w + " floor", own)

    def area(self, aid, why, own):
        if ("area", aid, own) in self.done:
            return
        self.done.add(("area", aid, own))
        i = self.row("AreaTable", aid, why, own)
        if i is None:
            return
        t = self.T("AreaTable")
        w = "%s > area %d" % (why, aid)
        zm = t.u32(i, 8)
        if zm:
            zi = self.row("ZoneMusic", zm, w + " music", own)
            if zi is not None:
                for c in (6, 7):
                    self.sound(self.T("ZoneMusic").u32(zi, c), w + " music", own)
        if t.u32(i, 9):
            ii = self.row("ZoneIntroMusicTable", t.u32(i, 9), w + " intro", own)
            if ii is not None:
                self.sound(self.T("ZoneIntroMusicTable").u32(ii, 2), w + " intro", own)
        if t.u32(i, 7):
            si = self.row("SoundAmbience", t.u32(i, 7), w + " ambience", own)
            if si is not None:
                for c in (1, 2):
                    self.sound(self.T("SoundAmbience").u32(si, c), w + " ambience", own)

    def world_map(self, wid, why, own):
        if ("wma", wid, own) in self.done:
            return
        self.done.add(("wma", wid, own))
        i = self.row("WorldMapArea", wid, why, own)
        if i is None:
            return
        t = self.T("WorldMapArea")
        name = t.str(i, 3)
        w = "%s > world map %d %s" % (why, wid, name)
        mid = t.u32(i, 1)
        dm = self.T("DungeonMap")
        floors = [dm.u32(di, 2) for di in self.dmap_of_map.get(mid, [])]
        if name:
            # a map with floors (DungeonMap) draws <name><floor>_<n>; one without, <name><n> (3.3.5 WorldMapFrame)
            for n in range(1, 13):
                self.file("Interface\\WorldMap\\%s\\%s%d.blp" % (name, name, n), w, own, optional=bool(floors))
            for floor in floors:
                for n in range(1, 13):
                    self.file("Interface\\WorldMap\\%s\\%s%d_%d.blp" % (name, name, floor, n), "%s floor %d" % (w, floor), own)
        o = self.T("WorldMapOverlay")
        for oi in self.overlays_of_wma.get(wid, []):
            self.row("WorldMapOverlay", o.u32(oi, 0), w + " overlay", own)
            tex = o.str(oi, 8)
            if tex:
                # 3.3.5 cuts an overlay into 256-pixel tiles named <texture><n>, n from 1
                tiles = max(1, -(-o.u32(oi, 9) // 256)) * max(1, -(-o.u32(oi, 10) // 256))
                for n in range(1, tiles + 1):
                    self.file("Interface\\WorldMap\\%s\\%s%d.blp" % (name, tex, n), w + " overlay %s" % tex, own)

    def currency(self, cid, why, own):
        """A CurrencyTypes row (3.3.5: id, its token item, its CurrencyCategory, its known-currency bit) and the rows it names."""
        i = self.row("CurrencyTypes", cid, why, own)
        if i is None:
            return
        t = self.T("CurrencyTypes")
        w = "%s > currency %d" % (why, cid)
        self.item(t.u32(i, 1), w + " token item", own)
        self.row("CurrencyCategory", t.u32(i, 2), w + " category", own)

    def encounter(self, eid, why, own):
        self.row("DungeonEncounter", eid, why, own)

    def run(self, base, rows):
        self.diffs = []
        for r in base.get("creature_template_model") + rows.get("creature_template_model"):
            self.sql_models[r.get("CreatureID")].append(r.get("CreatureDisplayID"))
        self.go_display = {r.get("entry"): r.get("displayId") for r in base.get("gameobject_template")}
        self.go_display.update({r.get("entry"): r.get("displayId") for r in rows.get("gameobject_template")})
        # the repack's own rows (agent 1), where the module and CoA's base world have none
        for entry, display in SERVER_TEMPLATES["go"].items():
            self.go_display.setdefault(entry, display)
        for entry, displays in SERVER_TEMPLATES["ctm"].items():
            if entry not in self.sql_models:
                self.sql_models[entry] = list(displays)
        a = self.T("SpellVisualKitModelAttach")
        self.kit_attach = collections.defaultdict(list)
        for i in range(a.count):
            self.kit_attach[a.u32(i, 1)].append(a.u32(i, 0))
        at = self.T("AreaTable")
        self.areas_of_map = collections.defaultdict(list)
        for i in range(at.count):
            self.areas_of_map[at.u32(i, 1)].append(i)
        wma = self.T("WorldMapArea")
        self.wma_of_map = collections.defaultdict(list)
        for i in range(wma.count):
            self.wma_of_map[wma.u32(i, 1)].append(i)
        dm = self.T("DungeonMap")
        self.dmap_of_map = collections.defaultdict(list)
        for i in range(dm.count):
            self.dmap_of_map[dm.u32(i, 1)].append(i)
        crit = self.T("Achievement_Criteria")
        self.criteria = collections.defaultdict(list)
        for i in range(crit.count):
            self.criteria[crit.u32(i, 1)].append(i)
        o = self.T("WorldMapOverlay")
        self.overlays_of_wma = collections.defaultdict(list)
        for i in range(o.count):
            self.overlays_of_wma[o.u32(i, 1)].append(i)
        self.minimap = {}
        trs = self.coa.read("Textures\\Minimap\\md5translate.trs")
        cur = None
        for line in (trs or b"").decode("latin-1").splitlines():
            if line.startswith("dir:"):
                cur = line[4:].strip()
            elif "\t" in line:
                plain, hashed = line.split("\t", 1)
                self.minimap[plain.strip().lower()] = hashed.strip()
        if not trs:
            self.miss("file", "Textures\\Minimap\\md5translate.trs", "the CoA client has no minimap name table", True, "maps")
        for (kind, value), e in self.seeds.ids.items():
            why = e["src"][0]
            own = e["own"]
            self.root = "map:%s" % value if kind == "map" else kind
            if kind == "creature":
                self.creature(value, why, own)
            elif kind == "display":
                self.display(value, why, own)
            elif kind == "gameobject":
                self.gameobject(value, why, own)
            elif kind == "godisplay":
                self.godisplay(value, why, own)
            elif kind == "spell":
                self.spell(value, why, own)
            elif kind == "spellvisual":
                self.visual(value, why, own)
            elif kind == "item":
                self.item(value, why, own)
            elif kind == "itemdisplay":
                self.item_display(value, why, own)
            elif kind == "map":
                self.map(value, why, own)
            elif kind == "area":
                self.area(value, why, own)
            elif kind == "encounter":
                self.encounter(value, why, own)
            elif kind == "currency":
                self.currency(value, why, own)
            elif kind == "sound":
                self.sound(value, why, own)
            elif kind == "music":
                zi = self.row("ZoneMusic", value, why, own)
                if zi is not None:
                    for c in (6, 7):
                        self.sound(self.T("ZoneMusic").u32(zi, c), why, own)
            elif kind == "message":
                self.row("ManastormMessages", value, why, own)
            elif kind == "icon":
                self.file("Interface\\Icons\\%s.blp" % value, why, own)
            elif kind == "file":
                self.file(value, why, own)
            elif kind == "achievement":
                ai = self.row("Achievement", value, why, own)
                if ai is not None:
                    a = self.T("Achievement")
                    ii = self.row("SpellIcon", a.u32(ai, 42), why + " icon", own)
                    if ii is not None:
                        self.file(fmt.interface_path(self.T("SpellIcon").str(ii, 1)), why + " icon", own)
                    crit = self.T("Achievement_Criteria")
                    for ci in self.criteria.get(value, []):
                        self.row("Achievement_Criteria", crit.u32(ci, 0), "%s criterion" % why, own)
            elif kind == "lfg":
                self.row("LFGDungeons", value, why, own)
            elif kind == "tele":
                pass   # a server row (game_tele); its map is seeded from it
            elif kind == "missing_spawn":
                self.miss("spawn", "guid %d" % value, why, own, why)
            else:
                self.miss("seed", "%s %s" % (kind, value), "no resolver for this kind", own, why)


# ---------------------------------------------------------------------------------------------------------------------------------------
# DBC rows against ours: collisions and their resolution

# Tables whose own rows go in a Manastorm table of their own instead of being appended (decided 2026-11-08, MANASTORM_SERVER_PORT.md
# section 9): Manastorm's 522 encounters (Manastorm.dbc word 3) would join our stock dungeons' encounter lists (the LFG panel's boss counts,
# instance info) and share bits with our rows on three of them, so they stay out of DungeonEncounter. They keep their own ids, in
# DBFilesClient\ManastormEncounter.dbc (DungeonEncounter's layout) in manastorm-tables.MPQ, read only by the run's natives (C_Manastorm.GetBoss,
# GetEncounterInfo); Manastorm.dbc word 3 is unchanged. manastorm_encounters.py builds and checks that table.
OWN_TABLE = {"DungeonEncounter": "ManastormEncounter"}

TABLE_GROUP = {"Spell": "shared (main)", "Map": "shared (main)", "AreaTable": "shared (main)", "CreatureDisplayInfo": "shared (main)",
               "LFGDungeons": "shared (main)", "ItemDisplayInfo": "shared (main)"}


_STRING_COLS = {}


def string_columns(t):
    """The columns of a table that hold strings: every non-zero value of the column, in every row, starts a string of the table's block
    (after its NUL). A column of ids or counts fails that in some row, so it compares as a number. (S2 decided per value, so an id or a map
    number that happened to start a string read as text in one file and as a number in the other: a false difference.)"""
    key = id(t)
    if key not in _STRING_COLS:
        cols = set()
        for c in range(t.fields):
            seen = False
            for i in range(t.count):
                u = t.u32(i, c)
                if u == 0:
                    continue
                if not (u < t.string_size and t.data[t.strings_at + u - 1] == 0):
                    break
                seen = True
            else:
                if seen:
                    cols.add(c)
        _STRING_COLS[key] = (t, cols)
    return _STRING_COLS[key][1]


def decoded(t, i, cols=None):
    """A row's values with its string columns read as text, so two files' rows compare by meaning, not string offsets."""
    cols = string_columns(t) if cols is None else cols
    out = []
    for c in range(t.fields):
        u = t.u32(i, c)
        out.append(("s", t.str(i, c)) if c in cols else u)
    return out


def ours_ids(table):
    """Our table's ids: the base table, then every appendix, each id with where it is."""
    out = {}
    base = mc.dbc("ours", table)
    if base:
        for i in range(base.count):
            out.setdefault(base.u32(i, 0), ("base", base, i))
    for name, archive, d in mc.ours_appendices(table):
        for i in range(d.count):
            out.setdefault(d.u32(i, 0), (os.path.basename(archive) + ":" + name, d, i))
    return out


# The localized string blocks of the tables the walk compares: the first column of each block is enUS, the next 15 the other locales, the
# 17th the locale mask (3.3.5's DBC layout; the starts read from client/WoW/Source/DB/Rec/<Table>Rec.h, every field before the block counted).
LANG_BLOCKS = {"Spell": (136, 153, 170, 187), "DungeonEncounter": (5,), "AreaTable": (11,), "Map": (5, 23, 40), "LFGDungeons": (1, 32),
               "Achievement": (4, 21, 43), "Achievement_Criteria": (9,), "CharTitles": (2, 19), "ItemSet": (1,), "Faction": (23, 40),
               "SpellRange": (6, 23), "ManastormMessages": (5, 22),
               "SpellFocusObject": (1,), "TotemCategory": (1,), "SpellItemEnchantment": (14,), "SpellShapeshiftForm": (2,), "CurrencyCategory": (2,)}


def locale_only(table, cols):
    """True when every differing column is another locale's text or a locale mask: equal for our enUS client."""
    other = set()
    for b in LANG_BLOCKS.get(table, ()):
        other.update(range(b + 1, b + 17))
    return bool(cols) and all(c in other for c in cols)


# Tables our client also reads from retail's own copy by the same id (LootHistoryApi.cpp:426 names an encounter by retail's DungeonEncounter
# row first): a moved row's new id must be free in retail's table too, or the client shows retail's row for it
RETAIL_READ_BY_ID = {"DungeonEncounter"}
_RETAIL_IDS = {}


def retail_ids(table):
    if table not in _RETAIL_IDS:
        import retail_db2
        _RETAIL_IDS[table] = set(retail_db2.Tables()[table].rows.keys())
    return _RETAIL_IDS[table]


def free_block(n, start, taken_sets, synth):
    """The lowest start >= `start`, on a thousand, of n consecutive ids none of which is taken or synthesized."""
    def busy(i):
        return any(i in t for t in taken_sets) or any(lo <= i <= hi for lo, hi in synth)
    cand = (start // 1000 + 1) * 1000
    while True:
        bad = next((i for i in range(cand, cand + n) if busy(i)), None)
        if bad is None:
            return cand
        cand = (bad // 1000 + 1) * 1000


PLAN_DIR = os.path.join(REPO, "docs", "manastorm", "data")   # the committed plan, whatever --out says


def previous_plan():
    """The committed plan's moved rows ((table, CoA id) -> new id) and blocks (table -> (start, end)): a row the plan moved keeps its id from
    one run to the next while it still moves and the id is still free, so the ids the realm, the client and the ledgers' reservations name
    stay put when the set changes (S3 review 4); a newly moved row goes above the table's committed block."""
    moved, blocks = {}, {}
    path = os.path.join(PLAN_DIR, "assets_dbc_collisions.tsv")
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                if r["status"].startswith("collision") and r["proposed_id"] not in ("", "None") and r["proposed_id"] != r["id"]:
                    moved[(r["table"], int(r["id"]))] = int(r["proposed_id"])
    path = os.path.join(PLAN_DIR, "assets_id_ranges.tsv")
    if os.path.exists(path):
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                if r["range_start"] not in ("", "None"):
                    blocks[r["table"]] = (int(r["range_start"]), int(r["range_end"]))
    return moved, blocks


def collisions(walk):
    """Each own row against ours (the base table, every appendix, the synthesized retail ranges):
      absent      ours has no such id: added under CoA's own id;
      same        ours has the row, equal by value: nothing to add;
      kept-ours   a Spell row ours has from stock 3.3.5 that Ascension changed: ours stays (the brief, 1b: existing spells stay 3.3.5);
      collision   ours has another row there (stock, or a retail appendix row), or the id is in a synthesized range: Ascension's row is
                  added under a new id from the table's Manastorm block, and the Manastorm rows naming it are repointed (main, S5).
    A new id is taken from the lowest block above our table's top that is free in ours, in CoA's whole table (so no CoA id is ever
    shadowed, if more of CoA's rows come later) and in the synthesized ranges."""
    by_table = collections.defaultdict(list)
    for (table, rid), e in walk.rows.items():
        if e["own"]:
            by_table[table].append(rid)
    out, ranges = [], {}
    prev_moved, prev_blocks = previous_plan()
    # a table one of our ledgers hands out ids for (manastorm_ledgers.FEEDS): its block goes above every id those ledgers hold (one
    # counter may feed several tables: mounts.tsv), and clear of the blocks already given to tables sharing a ledger, so each block can be
    # reserved in its ledgers with no id held twice (S3 review 4, finding 2)
    import manastorm_ledgers as ml
    # (the ledgers' own reservations of Manastorm's rows, manastorm:<Table>:<id>, are these blocks: left out, so the plan is the same before
    # and after main writes them)
    ledger_ids = {n: {v for k, v in ml.read_ledger(ml.LEDGER_DIR, n).items() if not k.startswith("manastorm:")} for n in ml.ledger_names()}
    ledger_blocks = collections.defaultdict(set)   # ledger -> the ids of the blocks given to tables it feeds
    for table, rids in sorted(by_table.items()):
        ours = ours_ids(table)
        base = mc.dbc("ours", table)
        base_ids = set(base.ids()) if base else set()
        coa = mc.dbc("coa", table)
        coa_ids = set(coa.ids()) if coa else set()
        top = max(ours) if ours else 0
        synth = SYNTH.get(table, [])
        plan = []
        for rid in sorted(rids):
            ci = coa.row(rid)
            in_synth = any(lo <= rid <= h for lo, h in synth)
            differs = ""
            if rid in ours:
                where_, d, oi = ours[rid]
                text = string_columns(coa) & string_columns(d)   # a column is text only where both files hold text there
                va, vb = decoded(coa, ci, text), decoded(d, oi, text)
                cols = [c for c in range(min(len(va), len(vb))) if va[c] != vb[c]]
                if va == vb:
                    status = "same"
                elif locale_only(table, cols):
                    status, differs = "same (enUS equal; only other locales' text or the locale mask differ)", ",".join(map(str, cols))
                else:
                    differs = ",".join(str(c) for c in cols)
                    if table == "Spell" and rid in base_ids and where_ == "base":
                        status = "kept-ours (an existing 3.3.5 spell Ascension changed)"
                    elif table == "LFGDungeons" and rid in base_ids and where_ == "base":
                        # a system row of our own group finder (258 Random Classic Dungeon: Ascension's levels 15-59, ours 15-58), not a look
                        status = "kept-ours (a stock group-finder row Ascension changed: our LFG system's own)"
                    else:
                        status = "collision"
            elif in_synth:
                status, where_ = "collision (our synthesized retail range)", "synth"
            else:
                status, where_ = "absent", ""
            plan.append((rid, status, where_, differs))
        if table in OWN_TABLE:
            # its own table: every row under its own id, nothing moved, no block; our table at the same id is untouched
            own_name = OWN_TABLE[table]
            for rid, status, where_, differs in plan:
                ours_said = {"absent": "absent from ours"}.get(status.split(" (")[0], "ours has %s at this id, unchanged" % (
                    "the same row" if status.startswith("same") else "another row"))
                out.append({"table": own_name, "id": rid, "status": "own table (%s.dbc, not appended to %s: %s)" % (own_name, table, ours_said),
                            "ours_at": where_, "differs_at_columns": differs, "proposed_id": rid, "group": "Manastorm-only (agent 2 pack)",
                            "why": walk.rows[(table, rid)]["why"][0]})
            continue
        renumbered = RENUMBER if table == "Spell" else {}
        moving = [x for x in plan if x[1].startswith("collision") and x[0] not in renumbered]
        retail_taken = retail_ids(table) if table in RETAIL_READ_BY_ID else set()
        feeding = [n for n, _, _, _ in ml.FEEDS.get(table, [])]
        held = set().union(*(ledger_ids[n] | ledger_blocks[n] for n in feeding)) if feeding else set()
        floor = max([top] + list(held))
        taken_sets = (set(ours), coa_ids, retail_taken, set(renumbered.values()), held)
        # a row moved before keeps its id (still free); the others go above the committed block, in a free run
        keep = {}
        for rid, _, _, _ in moving:
            p = prev_moved.get((table, rid))
            if p is not None and p not in keep.values() and not any(p in t for t in taken_sets) and not any(lo <= p <= hi for lo, hi in synth):
                keep[rid] = p
        fresh = [x for x in moving if x[0] not in keep]
        if fresh:
            above = max([floor] + list(keep.values()) + ([prev_blocks[table][1]] if table in prev_blocks else []))
            start = free_block(len(fresh), above, taken_sets + (set(keep.values()),), synth)
        else:
            start = None
        new_ids = dict(keep)
        for k, (rid, _, _, _) in enumerate(fresh):
            new_ids[rid] = start + k
        for n in feeding:
            ledger_blocks[n].update(new_ids.values())
        for rid, status, where_, differs in plan:
            new = rid
            if rid in renumbered:
                # agent 1's id (spell_renumber.tsv), whatever the row's status: the client's appended row carries it
                new = renumbered[rid]
                if status.startswith("absent"):
                    status = "absent (renumbered to %d by agent 1: spell_renumber.tsv)" % new
            elif status.startswith("collision"):
                new = new_ids[rid]
            out.append({"table": table, "id": rid, "status": status, "ours_at": where_, "differs_at_columns": differs, "proposed_id": new,
                        "group": TABLE_GROUP.get(table, "Manastorm-only (agent 2 pack)" if table.startswith("Manastorm") else "client table (main merges)"),
                        "why": walk.rows[(table, rid)]["why"][0]})
        statuses = [x[1] for x in plan]
        ranges[table] = {"rows": len(rids), "rows_named": len(rids),
                         "rows_new": sum(1 for x in statuses if x.startswith(("absent", "collision"))),
                         "rows_ours": sum(1 for x in statuses if x.startswith(("same", "kept-ours"))),
                         "renumbered": sum(1 for rid in rids if rid in renumbered),
                         "moved": len(moving), "range_start": min(new_ids.values()) if moving else None,
                         "range_end": max(new_ids.values()) if moving else None,
                         "ours_top": top, "coa_top": max(coa_ids) if coa_ids else 0,
                         "synthesized": ";".join("%d-%d" % r for r in synth)}
    return out, ranges


# ---------------------------------------------------------------------------------------------------------------------------------------
# output

KIND_BY_EXT = {".m2": "model", ".skin": "model", ".anim": "model", ".wmo": "map object", ".wdt": "map", ".wdl": "map", ".adt": "map",
               ".blp": "texture", ".wav": "sound", ".ogg": "sound", ".mp3": "sound", ".lua": "interface", ".xml": "interface", ".toc": "interface",
               ".dbc": "table", ".ttf": "font"}


MAPS_ONLY = set()   # files reached only through Ascension's own maps (set by relocation()): all of them go to manastorm-maps


def e_maps_only(path):
    return path.lower() in MAPS_ONLY


def target_archive(path, kind):
    low = path.lower()
    if kind == "table":
        return "Data/Atherion/manastorm-tables.MPQ"
    if kind == "sound":
        return "Data/Atherion/manastorm-sounds.MPQ"
    if low.startswith(("interface\\", "fonts\\")):
        return "Data/Atherion/manastorm-interface.MPQ"
    if low.startswith(("world\\maps\\", "textures\\minimap\\")) or kind == "map" or e_maps_only(path):
        return "Data/Atherion/manastorm-maps.MPQ"
    return "Data/Atherion/manastorm-models.MPQ"


# Ascension's HD archives: AscRealmData.cpp's list, refused under -hd 0 (the reconstruction, FUN_102fa4c0); on by default
HD_ARCHIVES = {"patch-4.mpq", "patch-5.mpq", "patch-x.mpq", "patch-u.mpq", "patch-z.mpq", "patch-q.mpq", "patch-r.mpq", "patch-v.mpq"}
STOCK_ARCHIVES = ("patch-3.MPQ", "patch-2.MPQ", "enUS/patch-enUS-3.MPQ", "enUS/patch-enUS-2.MPQ", "patch.MPQ", "enUS/patch-enUS.MPQ", "expansion.MPQ",
                  "lichking.MPQ", "common.MPQ", "common-2.MPQ", "enUS/locale-enUS.MPQ", "enUS/speech-enUS.MPQ", "enUS/expansion-locale-enUS.MPQ",
                  "enUS/lichking-locale-enUS.MPQ", "enUS/expansion-speech-enUS.MPQ", "enUS/lichking-speech-enUS.MPQ")


def stock_chain():
    """Stock 3.3.5's own archives, as they sit in our game folder (docs/deploy/CLIENT_ASSETS.md "stock 3.3.5 client"), highest first."""
    if "stock" not in mc._chains:
        order = [os.path.join(mc.OURS, "Data", n.replace("/", os.sep)) for n in STOCK_ARCHIVES]
        mc._chains["stock"] = mc.Chain("stock", [o for o in order if os.path.exists(o)], mc.OURS)
    return mc._chains["stock"]


def classify_difference(coa, e, data, od):
    """Why our client's file at this path differs from CoA's: CoA's is stock 3.3.5's (ours replaced it), CoA's comes from an Ascension HD
    archive over a base file ours matches, or CoA's is Ascension's own (a real conflict)."""
    st = stock_chain().read(e["path"])
    if st is not None and st == data:
        return "ours replaced the stock file; CoA's is stock 3.3.5's"
    if os.path.basename(e["archive"]).lower() in HD_ARCHIVES:
        for holder, deleted in coa.holders(e["path"]):
            if os.path.basename(holder).lower() in HD_ARCHIVES or deleted:
                continue
            under = coa.read_from(holder, e["path"])
            if under == od:
                return "CoA's is an Ascension HD-archive file over a base file ours equals"
            if st is not None and under == st:
                return "CoA's is an Ascension HD-archive file over stock 3.3.5's; ours replaced the stock file"
            break
    return "CONFLICT: CoA's is Ascension's own file at a path our client uses for another file"


def compare(walk, deep):
    """For each own file: its bytes' hash, the repack's copy, our client's copy at the same path."""
    rep, ours = mc.chain("repack"), mc.chain("ours")
    coa = walk.coa
    for key, e in walk.files.items():
        if not e:
            continue
        if not e["own"] and not deep:
            h = ours.find(e["path"])
            e["ours"] = ("present, size %s" % ("equal" if h[2] == e["size"] else "differs")) if h else "absent"
            e["sha"] = ""
            e["repack"] = "not compared (a stock seed's file)"
            continue
        data = coa.read(e["path"])
        e["sha"] = mc.sha(data)[:16]
        r = rep.read(e["path"])
        rh = rep.find(e["path"])
        e["repack"] = "absent" if r is None else ("same" if r == data else "DIFFERS (%s)" % os.path.basename(rh[0]))
        h = ours.find(e["path"])
        if not h:
            e["ours"] = "absent"
        else:
            od = ours.read(e["path"])
            if od == data:
                e["ours"] = "same bytes (%s)" % os.path.basename(h[0])
            else:
                e["ours"] = "DIFFERENT bytes at this path (%s)" % os.path.basename(h[0])
                e["difference"] = classify_difference(coa, e, data, od)


FULL_OUT = os.path.join(mc.WORK, "out")
SUMMARY = []


def write_tsv(name, header, rows, keep=None):
    """The whole table to pipeline/work/manastorm/out (not committed: the stock and loot-pool rows run to 100+ MB); to docs/manastorm/data the
    rows `keep` passes (Manastorm's own content), with the full file's size and hash in assets_summary.tsv so the two are tied."""
    os.makedirs(DATA_OUT, exist_ok=True)
    os.makedirs(FULL_OUT, exist_ok=True)

    def dump(path, rs):
        h = hashlib.sha256()
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            line = "\t".join(header) + "\n"
            f.write(line)
            h.update(line.encode("utf-8"))
            for r in rs:
                line = "\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in header) + "\n"
                f.write(line)
                h.update(line.encode("utf-8"))
        return h.hexdigest()[:16]
    full = dump(os.path.join(FULL_OUT, name), rows)
    kept = [r for r in rows if keep(r)] if keep else rows
    committed = dump(os.path.join(DATA_OUT, name), kept)
    SUMMARY.append({"table": name, "rows": len(rows), "committed_rows": len(kept), "full_sha256_16": full, "committed_sha256_16": committed,
                    "full_at": "pipeline/work/manastorm/out/" + name})
    return os.path.join(DATA_OUT, name)


def own_row(r):
    return str(r.get("own")) == "1"


def usable(e, kind):
    low = e["path"].lower()
    if low.endswith(".m2"):
        return "yes: 3.3.5 MD20, our Model2 loader reads it as the stock client does", "none"
    if kind in ("texture", "map", "map object", "sound", "font", "table") or low.endswith((".skin", ".anim")):
        return "yes: a 3.3.5 format our engine reads", "none"
    if low.startswith("interface\\addons\\ascension_manastorm") or low.startswith("interface\\frameXML".lower()):
        return "no: Ascension's 3.3.5 interface code", "ported onto our retail interface (section 7c), never loaded as is"
    if kind == "interface":
        return "no: Ascension's 3.3.5 interface code", "read by the UI tables; its port runs on our retail interface"
    return "yes", "none"


def place(e, kind):
    if e.get("disposition"):
        d = e["disposition"]
        if d.startswith("relocated"):
            return "%s, in %s" % (d, target_archive(e["path"], kind))
        return d
    o = e.get("ours", "")
    low = e["path"].lower()
    if o.startswith("same bytes"):
        return "already in our client, same bytes (%s): nothing to pack" % o.split("(")[1].rstrip(")")
    if kind == "interface" and low.endswith((".lua", ".xml", ".toc")):
        return "not shipped as is: the port's own add-on on our retail interface (section 7c)"
    if o.startswith("DIFFERENT") and low.startswith("character\\"):
        return ("ours kept: our client draws characters and NPC bodies in retail bodies (docs/systems/bodies-and-races.md), "
                "so Ascension's race model files are not used by it")
    if o.startswith("DIFFERENT"):
        d = e.get("difference", "")
        if d.startswith("CONFLICT"):
            return "CONFLICT: Ascension's own file where our client has another: packed under a Manastorm path, its Manastorm rows repointed (main)"
        return "ours kept (%s): nothing to pack; recorded as an adjusted look" % d
    if o.startswith("present"):
        return "already in our client (%s)" % o
    if kind == "interface" and e["path"].lower().endswith((".lua", ".xml", ".toc")):
        return "not shipped as is: the port's own add-on on our retail interface (section 7c)"
    return "%s, at the same path" % target_archive(e["path"], kind)


def check_of(e, kind):
    if kind == "interface" and e["path"].lower().endswith((".lua", ".xml", ".toc")):
        return "S7: the ported frames' rects and textures read through GetRect / GetTexture against ui_frames.tsv; 0 Lua errors"
    return "S7: the pack's file list read back equal to this row (path, size, sha); the scripted client walk shows 0 new missing files in Errors/ and the logs"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["resolve", "mutate", "coverage", "check", "relocate-check"])
    ap.add_argument("--mutate", choices=["token", "unrewritten", "rename-path", "rename-row", "index-none", "currency-bit",
                                          "token-family"], default=None,
                    help="relocate-check only: make the plan wrong on purpose (a token that is an existing top folder, one reference left as it "
                         "was, one renamed file planned under a name its row does not build, one renamed row left unrewritten); check only: index-none, a dangling index read as one our client holds")
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--server-data", default=None, help="agent 1's docs/manastorm/data folder (its *.tsv seed the walk too)")
    ap.add_argument("--deep", action="store_true", help="also hash the files of stock seeds (minutes more)")
    ap.add_argument("--out", default=None, help="write the TSVs here instead of docs/manastorm/data")
    a = ap.parse_args()
    global DATA_OUT
    if a.out:
        DATA_OUT = a.out
    if a.server_data is None and os.path.exists(os.path.join(DATA_OUT, "closure.tsv")):
        a.server_data = DATA_OUT   # main's tree: agent 1's closure.tsv sits beside these tables, and always seeds the walk
    t0 = time.time()
    tree = ref_tree()
    rows, files = module_rows(tree)
    base = base_rows(tree)
    consts = module_constants(tree)
    print("reference %s: %d module SQL files, %d tables, %d unplaced statements, %d C++ constants (%.0f s)" % (
        REF_COMMIT[:9], len(files), len(rows.tables), len(rows.skipped), len(consts), time.time() - t0))
    seeds, stock = collect_seeds(tree, rows, base, consts, a.server_data)
    if a.command == "mutate":
        return mutate(seeds, stock, rows, base)
    walk = Walk(seeds, stock)
    walk.run(base, rows)
    print("walk: %d seeds, %d rows, %d files, %d missing (%.0f s)" % (len(seeds.ids), len(walk.rows), sum(1 for e in walk.files.values() if e),
                                                                    len(walk.missing), time.time() - t0))
    if a.command == "coverage":
        return coverage(seeds, walk, a.folder, stock)
    if a.command == "check":
        return check(walk, a.mutate)
    compare(walk, a.deep)
    p, planned, faults = relocation(walk, a.server_data, a.mutate)
    if a.command == "relocate-check":
        for f in faults[:40]:
            print("FAULT " + f)
        print("relocation: %d files placed under Manastorm paths (%d relocated, %d cloned or moved with one), %d tokens %s; faults %d" % (
            len(p["entries"]), sum(1 for v in p["entries"].values() if v["reason"].startswith("relocated")),
            sum(1 for v in p["entries"].values() if not v["reason"].startswith("relocated")), len(p["tokens"]),
            sorted(p["tokens"].items()), len(faults)))
        return 1 if faults else 0
    write_relocation(p, faults)
    return emit(seeds, walk, rows)


def emit(seeds, walk, rows):
    seed_rows = [{"kind": k, "id": v, "own": int(e["own"]), "sources": " | ".join(e["src"])} for (k, v), e in seeds.ids.items()]
    write_tsv("assets_seeds.tsv", ["kind", "id", "own", "sources"], seed_rows, own_row)
    out = []
    for key, e in walk.files.items():
        if not e:
            continue
        ext = os.path.splitext(e["path"])[1].lower()
        kind = KIND_BY_EXT.get(ext, "other")
        if ext == ".wmo" and re.search(r"_\d{3}\.wmo$", e["path"], re.I):
            kind = "map object"
        u, conv = usable(e, kind)
        out.append({"kind": kind, "path": e["path"], "archive": mc.chain("coa").rel(e["archive"]), "size": e["size"], "sha256_16": e.get("sha", ""),
                    "own": int(e["own"]), "purpose": " | ".join(e["why"][:2]), "dependencies": len(e["deps"]),
                    "usable_directly": u, "conversion": conv, "goes_to": place(e, kind), "check": check_of(e, kind),
                    "repack": e.get("repack", ""), "ours": e.get("ours", ""), "difference": e.get("difference", ""), "roots": e.get("roots", "")})
    out.sort(key=lambda r: (r["kind"], r["path"].lower()))
    write_tsv("assets_files.tsv", ["kind", "path", "archive", "size", "sha256_16", "own", "purpose", "dependencies", "usable_directly", "conversion",
                                   "goes_to", "check", "repack", "ours", "difference", "roots"], out, own_row)
    deps = []
    for key, e in walk.files.items():
        if e:
            for d in e["deps"]:
                hit = walk.files.get(d.lower())
                deps.append({"file": e["path"], "needs": d, "found": "yes" if hit else "no", "own": int(e["own"])})
    write_tsv("assets_dependencies.tsv", ["file", "needs", "found", "own"], deps, own_row)
    rws = [{"table": OWN_TABLE.get(t, t), "id": i, "own": int(e["own"]), "why": " | ".join(e["why"][:2])} for (t, i), e in walk.rows.items()]
    write_tsv("assets_dbc_rows.tsv", ["table", "id", "own", "why"], rws, own_row)
    write_tsv("assets_currency_bits.tsv", ["currency", "item", "category", "coa_bit", "our_bit", "why"],
              [dict(zip(["currency", "item", "category", "coa_bit", "our_bit", "why"], r)) for r in plan_currency_bits(walk)])
    _, tok_rows = token_family(walk)
    write_tsv("assets_token_family_items.tsv", ["item", "bag_family", "source", "client_currency", "realm_currency"], tok_rows)
    built, built_faults = built_rows()
    write_tsv("assets_built_spells.tsv", ["spell", "template", "column", "template_value", "client_value", "allowed"], built)
    for f in built_faults:
        print("FAULT " + f)
    ours = mc.chain("ours")
    miss = [{"kind": k, "reference": r, "reason": why, "own": int(o), "referenced_by": w,
             "in_repack": ("yes" if mc.chain("repack").find(r) else "no") if k == "file" else "",
             "in_our_client": ("yes" if ours.find(r) else "no") if k == "file" else ""} for k, r, why, o, w in walk.missing]
    write_tsv("assets_missing.tsv", ["kind", "reference", "reason", "own", "in_repack", "in_our_client", "referenced_by"], miss)
    col, ranges = collisions(walk)
    write_tsv("assets_dbc_collisions.tsv", ["table", "id", "status", "ours_at", "differs_at_columns", "proposed_id", "group", "why"], col)
    # rows: every own row the port names (kept for manastorm_docs.py); rows_named the same; rows_new the ones our tables lack (appended:
    # absent or collision); rows_ours the ones they already hold (same, kept-ours); moved, to the block; renumbered, by agent 1
    # (spell_renumber.tsv, under its id)
    write_tsv("assets_id_ranges.tsv", ["table", "rows", "rows_named", "rows_new", "rows_ours", "moved", "renumbered", "range_start", "range_end",
                                       "ours_top", "coa_top", "synthesized"],
              [dict(table=t, **v) for t, v in sorted(ranges.items())])
    write_tsv("assets_creature_display_diffs.tsv", ["kind", "id", "difference"], [{"kind": a, "id": b, "difference": c} for a, b, c in walk.diffs])
    write_tsv("assets_notes.tsv", ["note", "count"], [{"note": k, "count": v} for k, v in sorted(walk.notes.items())])
    unplaced = [{"source": s, "line": l, "statement": t} for s, l, t in rows.skipped]
    write_tsv("assets_sql_unplaced.tsv", ["source", "line", "statement"], unplaced)
    scope = collections.Counter()
    for (k, v), e in seeds.ids.items():
        pool = any("scope pool" in x for x in e["src"])
        scope[(k, "own" if e["own"] else ("pool" if pool else "stock"))] += 1
    for (k, sc), n in sorted(scope.items()):
        SUMMARY.append({"table": "seeds %s %s" % (k, sc), "rows": n})
    write_tsv("assets_summary.tsv", ["table", "rows", "committed_rows", "full_sha256_16", "committed_sha256_16", "full_at"], SUMMARY)
    # summary
    kinds = collections.Counter((r["kind"], r["own"]) for r in out)
    print("files by kind (own / stock):", {k: (kinds[(k, 1)], kinds[(k, 0)]) for k in sorted({k for k, _ in kinds})})
    print("ours: ", collections.Counter((r["own"], r["ours"].split(" (")[0].split(",")[0]) for r in out))
    print("repack:", collections.Counter(r["repack"].split(" (")[0] for r in out if r["own"]))
    st = collections.Counter((c["status"], c["group"]) for c in col)
    print("dbc rows (own):", dict(st))
    own_missing = [m for m in miss if m["own"]]
    print("missing: %d (own %d)" % (len(miss), len(own_missing)), collections.Counter((m["kind"], m["own"]) for m in miss))
    unresolved = [c for c in col if c["status"].startswith("collision") and not c["proposed_id"]]
    print("collisions: %d, unresolved %d" % (sum(1 for c in col if c["status"].startswith("collision")), len(unresolved)))
    return 1 if unresolved else 0


def mutate(seeds, stock, rows, base):
    """The walk must fail on a mutated reference: an ID with no file, a display with no row, a file no archive holds."""
    cases = []
    cdi = mc.dbc("coa", "CreatureDisplayInfo")
    free_display = max(cdi.ids()) + 7919
    for name, kind, value in (("a display id no row holds", "display", free_display),
                              ("a file no archive holds", "file", "Interface\\AddOns\\Ascension_Manastorm\\NoSuchFile_mutated.blp"),
                              ("a spell id no row holds", "spell", max(mc.dbc("coa", "Spell").ids()) + 1),
                              ("a map id no row holds", "map", 65000)):
        s = Seeds()
        s.add(kind, value, "MUTATION: %s" % name, True)
        w = Walk(s, stock)
        w.run(base, rows)
        got = [m for m in w.missing if m[3]]
        cases.append((name, value, len(got), got[0][2] if got else ""))
    # the sentinel: a SpellVisualKit effect column read as -1 (0xFFFFFFFF) is no reference; the same column holding an id no
    # SpellVisualEffectName row has is a missing row (main's finding of 2026-11-08: "row spellvisualeffectname 4294967295")
    kits = mc.dbc("coa", "SpellVisualKit")
    names = mc.dbc("coa", "SpellVisualEffectName")
    hit = next(((kits.u32(i, 0), c) for i in range(kits.count) for c in range(3, 15) if kits.u32(i, c) == 0xFFFFFFFF), None)
    if hit:
        for label, value in (("kit %d column %d as Ascension ships it (0xFFFFFFFF, none)" % hit, None),
                             ("kit %d column %d set to an id no SpellVisualEffectName row holds" % hit, max(names.ids()) + 1)):
            s = Seeds()
            w = Walk(s, stock)
            w.run(base, rows)   # no seed: only the walk's indexes are built
            t = w.T("SpellVisualKit")
            orig = t.u32
            if value is not None:
                t.u32 = (lambda i, c, _o=orig, _r=t.row(hit[0]), _c=hit[1], _v=value: _v if (i == _r and c == _c) else _o(i, c))
            try:
                w.kit(hit[0], "MUTATION: " + label, True)
            finally:
                t.u32 = orig
            got = [m for m in w.missing if m[3] and m[0] == "row" and m[1].lower().startswith("spellvisualeffectname")]
            if value is None:
                cases.append((label + ": must NOT be a missing row", hit[0], 0 if not got else -len(got), got[0][2] if got else "no missing row"))
            else:
                cases.append((label, value, len(got), got[0][2] if got else ""))
    # an index field (S3 review 3, finding 2): the first own spell of agent 1's set with a range, its range set in memory to an id no
    # SpellRange row holds, must be a missing row; as shipped it must not be
    spells = mc.dbc("coa", "Spell")
    ranges = mc.dbc("coa", "SpellRange")
    sid = next((v for (k, v), e in seeds.ids.items() if k == "spell" and e["own"] and v not in BUILT_SPELLS and spells.row(v) is not None
                and spells.u32(spells.row(v), 46)), None)
    if sid is not None:
        si = spells.row(sid)
        for label, value in (("spell %d's range (column 46) as Ascension ships it" % sid, None),
                             ("spell %d's range (column 46) set to an id no SpellRange row holds" % sid, max(ranges.ids()) + 1)):
            s = Seeds()
            s.add("spell", sid, "MUTATION: " + label, True)
            w = Walk(s, stock)
            orig = spells.u32
            if value is not None:
                spells.u32 = (lambda i, c, _o=orig, _v=value: _v if (i == si and c == 46) else _o(i, c))
            try:
                w.run(base, rows)
            finally:
                spells.u32 = orig
            got = [m for m in w.missing if m[3] and m[0] == "row" and m[1].lower().startswith("spellrange")]
            if value is None:
                cases.append((label + ": must NOT be a missing row", sid, 0 if not got else -len(got), got[0][2] if got else "no missing row"))
            else:
                cases.append((label, value, len(got), got[0][2] if got else ""))
    # a built row (the mobility support rows): one with its range changed from its template's must fault, since its references are read
    # where its template's are
    if BUILT_SPELLS:
        bid = sorted(BUILT_SPELLS)[0]
        template, fields = BUILT_SPELLS[bid]
        saved = dict(fields)
        fields[46] = str(max(ranges.ids()) + 1)
        try:
            s = Seeds()
            s.add("spell", bid, "MUTATION: built spell %d with its range changed from its template's" % bid, True)
            w = Walk(s, stock)
            w.run(base, rows)
        finally:
            fields.clear()
            fields.update(saved)
        got = [m for m in w.missing if m[3] and m[0] == "row" and m[1].startswith("Spell %d column" % bid)]
        cases.append(("built spell %d with its range (column 46) changed from its template %d's" % (bid, template), bid, len(got),
                      got[0][2] if got else ""))
    # the comparison of a row with ours: DungeonEncounter 161 (Rhahk'zor) differs from ours only in other locales' text, so it is the same
    # row; its map column changed in memory must make it a collision (the S2 compare read some id columns as text and found 95 such false
    # collisions; string_columns() decides per column now)
    coa_de, ours_de = mc.dbc("coa", "DungeonEncounter"), mc.dbc("ours", "DungeonEncounter")
    ci, oi = coa_de.row(161), ours_de.row(161)
    if ci is not None and oi is not None:
        text = string_columns(coa_de) & string_columns(ours_de)
        for label, value in (("DungeonEncounter 161 as shipped: must be the same row (enUS)", None),
                             ("DungeonEncounter 161 with its map changed to 999: must be a collision", 999)):
            orig = coa_de.u32
            if value is not None:
                coa_de.u32 = (lambda i, c, _o=orig, _v=value: _v if (i == ci and c == 1) else _o(i, c))
            try:
                va, vb = decoded(coa_de, ci, text), decoded(ours_de, oi, text)
            finally:
                coa_de.u32 = orig
            cols = [c for c in range(min(len(va), len(vb))) if va[c] != vb[c]]
            differs = bool(cols) and not locale_only("DungeonEncounter", cols)
            if value is None:
                cases.append((label + ": must NOT be a missing row", 161, 0 if not differs else -1, "differs at %s" % cols))
            else:
                cases.append((label, value, 1 if differs else 0, "differs at %s" % [c for c in cols if c < 5]))
    # and a real seed of the run mutated: the first own display, its model name changed in a copy of the row's string
    real = next(v for (k, v), e in seeds.ids.items() if k == "display" and e["own"])
    s = Seeds()
    s.add("display", real, "MUTATION: display %d with its model's file removed from the chain" % real, True)
    w = Walk(s, stock)
    w.coa = mc.chain("coa")
    saved = dict(w.coa.where())
    cdi_i = cdi.row(real)
    cmd = mc.dbc("coa", "CreatureModelData")
    model = fmt.model_path(cmd.str(cmd.row(cdi.u32(cdi_i, 1)), 2)).lower()
    w.coa._where[model] = (-1, model, 0)   # as a delete marker in the highest archive would
    try:
        w.run(base, rows)
    finally:
        w.coa._where = saved
    got = [m for m in w.missing if m[3]]
    cases.append(("display %d's model %s removed" % (real, model), real, len(got), got[0][2] if got else ""))
    ok = True
    for name, value, n, reason in cases:
        if name.endswith("must NOT be a missing row"):
            print("%-55s %-12s -> %s" % (name, value, "no missing row, as it must" if n == 0 else "FAULT: the sentinel was followed (%s)" % reason))
            ok = ok and n == 0
            continue
        print("%-55s %-12s -> %s" % (name, value, ("FAILS as it must (%d missing: %s)" % (n, reason)) if n else "PASSED: the check is blind"))
        ok = ok and n > 0
    write_tsv("assets_mutation.tsv", ["mutation", "value", "missing_found", "first_reason"],
              [{"mutation": a, "value": b, "missing_found": c, "first_reason": d} for a, b, c, d in cases])
    return 0 if ok else 1


def enabled_physical_maps(server_data):
    """The physical maps of every enabled segment, from agent 1's final rows (custom_manastorm_segment.tsv: the module's state after every
    UPDATE): a segment runs on runtime_map_id where its override is set or the runtime map is non-zero, else on map_id."""
    path = os.path.join(server_data or "", "custom_manastorm_segment.tsv")
    if not server_data or not os.path.exists(path):
        return None
    out = set()
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if r.get("enabled") == "1":
                rt, ro = int(r["runtime_map_id"]), int(r["runtime_map_override_enabled"])
                out.add(rt if (ro or rt) else int(r["map_id"]))
    return out


def ui_atlas_files():
    """The art the add-on draws through atlases or SetTexture, as ui_frames.tsv records it (rows of the add-on and its FrameXML util)."""
    out = set()
    path = os.path.join(DATA_OUT, "ui_frames.tsv")
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            if not re.search(r"(?i)ascension_manastorm|manastormutil", r.get("origin", "")):
                continue
            for text in (r.get("texture", ""), r.get("notes", "")):
                for m in re.finditer(r"-> (Interface\\[^ ]+)", text or ""):
                    out.add(fmt.interface_path(m.group(1)))
                m = re.match(r"(Interface\\[^ ]+)$", text or "")
                if m:
                    out.add(fmt.interface_path(m.group(1)))
    return out


def pieces_files():
    """The art the Ascension pieces of the built-in add-on name (manastorm_ui_bridge.py: the templates, mixins and functions it carries
    from Ascension's SharedXML and FrameXML): every quoted interface path in them, and the file of every atlas of Ascension's they name
    (AtlasInfo.lua; a three-slice kit's pieces by its name and "-Left" / "-Right" / "_...-Center" suffixes). The forced run of 2026-11-08
    (agent 4) showed these frames draw it: S7's rule for Ascension's interface art reached through its FrameXML ("added if S7's layout
    check shows a Manastorm frame needs it")."""
    import manastorm_ui_bridge as bridge
    lua, xml, _, faults, _, _, _ = bridge.build()
    if faults:
        raise SystemExit("manastorm_ui_bridge: %s" % "; ".join(faults))
    # Ascension's atlas table itself (a whole file of the pieces) names every atlas's file: only the atlases the rest names count
    head = r"\nxpcall\(function\(\) -- "   # a file's block of the pieces (manastorm_ui_bridge.build)
    lua, n = re.subn(head + r"Interface\\SharedXML\\AtlasInfo\.lua\n.*?(?=" + head + ")", "\n", lua, flags=re.S)
    if n != 1:
        raise SystemExit("pieces_files: Ascension's atlas table not found in the pieces (%d blocks)" % n)
    text = (lua + xml).replace("\\\\", "\\")
    quoted = {q for q in re.findall(r'"([^"\n]{4,})"', text)}
    out = {fmt.interface_path(q) for q in quoted if q.lower().startswith("interface\\")}
    atlas_src = mc.chain("coa").read("Interface\\SharedXML\\AtlasInfo.lua") or b""
    atlases = {}
    for m in re.finditer(r'\["([^"]+)"\]\s*=\s*\{\s*"([^"]+)"', atlas_src.decode("utf-8", "replace")):
        atlases[m.group(1)] = m.group(2).replace("\\\\", "\\")
    for q in quoted:
        for name, file in atlases.items():
            if name == q or name.startswith((q + "-", "_" + q + "-")):
                out.add(fmt.interface_path(file))
    return out


def relocation(walk, server_data, mutate=None):
    reloc.PIECES.clear()
    reloc.PIECES.update(k.lower() for k in pieces_files())
    status = {(c["table"], c["id"]): c["status"] for c in collisions(walk)[0]}
    enabled = enabled_physical_maps(server_data)
    if enabled is None:
        enabled = set(walk.our_maps)   # without agent 1's final rows: every map ours has counts as used (stated in the summary)
    forced = None
    if mutate == "token":
        # a token equal to an existing top folder of the same length (the check must find it)
        tops = set()
        for key in mc.chain("ours").where():
            tops.add(key.split(BSL, 1)[0])
        p0 = reloc.plan(walk, enabled, ui_atlas_files(), row_status=status)
        comp = sorted(p0["tokens"])[0]
        same = sorted(t for t in tops if len(t) == len(comp) and t != comp)
        forced = {comp: same[0]}
    p = reloc.plan(walk, enabled, ui_atlas_files(), forced, row_status=status)
    if mutate == "rename-path" and p["renamed"]:
        k = sorted(k for k in p["renamed"] if k in p["entries"])[0]
        ent = p["entries"][k]
        nn = p["renamed"][k]["new_name"]
        wrong = nn[:2] + ("Q" if nn[2:3].lower() != "q" else "Z") + nn[3:]
        ent["new"] = reloc.rename_path(ent["source"], p["renamed"][k]["old_name"], wrong)
        forced = "renamed file %s planned at %s" % (ent["source"], ent["new"])
    if mutate == "rename-row" and p["row_rewrites"]:
        key = sorted(p["row_rewrites"])[0]
        del p["row_rewrites"][key]
        forced = "row %s %d col %d left naming its old value" % key
    planned, dropped = reloc.build(walk, p, drop_one_rewrite=(mutate == "unrewritten"))
    faults = reloc.check(walk, p, planned)
    if mutate:
        print("MUTATION %s: %s" % (mutate, forced or (dropped[0] if dropped else "no reference to drop")))
    for k, d in p["disp"].items():
        if walk.files.get(k):
            walk.files[k]["disposition"] = d
    MAPS_ONLY.clear()
    MAPS_ONLY.update(p.get("maps_only", set()))
    for k, e in walk.files.items():
        if e:
            e["roots"] = ",".join(sorted(p["roots"].get(k, set())))[:160]
    p["enabled"] = enabled
    return p, planned, faults


def write_relocation(p, faults):
    def archive(v):
        # a file only Ascension's own maps use goes with them (MAPS_ONLY, set from the plan); a file rewritten in place is one of theirs
        if v.get("in_place"):
            return "Data/Atherion/manastorm-maps.MPQ"
        ext = os.path.splitext(v["source"])[1].lower()
        return target_archive(v["source"], KIND_BY_EXT.get(ext, "other"))
    rows = [{"new_path": v["new"], "source_path": v["source"], "reason": v["reason"], "source_sha256_16": v["source_sha"][:16],
             "planned_sha256_16": v["planned_sha"][:16], "rewrites": v["rewrites"], "archive": archive(v), "roots": v["roots"]}
            for v in p["entries"].values()]
    rows.sort(key=lambda r: r["new_path"].lower())
    write_tsv("assets_relocation.tsv", ["new_path", "source_path", "reason", "source_sha256_16", "planned_sha256_16", "rewrites", "archive", "roots"],
              rows)
    write_tsv("assets_relocation_tokens.tsv", ["first_path_part", "token"],
              [{"first_path_part": a, "token": b} for a, b in sorted(p["tokens"].items())])
    rn = []
    for k, r in p["renamed"].items():
        v = p["entries"].get(k)
        if v:
            rn.append({"table": r["key"][0], "row": r["key"][1], "column": r["key"][2], "row_value": r["old_name"], "new_value": r["new_name"],
                       "source_path": v["source"], "new_path": v["new"], "why": v["reason"]})
    rn.sort(key=lambda x: (x["table"], x["row"], x["column"], x["new_path"].lower()))
    write_tsv("assets_renames.tsv", ["table", "row", "column", "row_value", "new_value", "source_path", "new_path", "why"], rn)
    SUMMARY.append({"table": "relocation check faults", "rows": len(faults)})
    SUMMARY.append({"table": "enabled physical maps", "rows": len(p["enabled"]), "committed_rows": ",".join(map(str, sorted(p["enabled"])))})


# An index an own spell names that Ascension's client has no row for, but ours has (its stock row at that id): on Ascension's client the
# spell reads none there, on ours it would read our row. Each is decided here, with what the appended row carries; a new one is a fault.
INDEX_TABLES = {t for _, t in SPELL_INDEX} | {"SpellItemEnchantment", "SpellShapeshiftForm", "SummonProperties"}
# None today. (Agent 1's round 6 set first held 2102736, Berserker Leap, whose SpellMissile 621 Ascension's client lacks and ours has; its
# final set dropped the spell, so the entry went with it.)
INDEX_NONE = {}


def plan_currency_bits(walk):
    """The known-currency bit each appended CurrencyTypes row takes: main's fixed bit (603: 61), else CoA's when free, else the lowest free
    bit above our highest. Returns [(id, item, category, CoA's bit, ours, why)], ids in plan order (fixed first)."""
    coa = mc.dbc("coa", "CurrencyTypes")
    ours = ours_ids("CurrencyTypes")
    used = {d.u32(i, CURRENCY_BIT) for _, (_, d, i) in ours.items()}
    top = max(used) if used else 0
    rows = sorted((rid for (t, rid), e in walk.rows.items() if t == "CurrencyTypes" and e["own"] and rid not in ours),
                  key=lambda r: (r not in FIXED_BITS, r))
    plan, taken = [], set(used)
    for rid in rows:
        i = coa.row(rid)
        theirs = coa.u32(i, CURRENCY_BIT)
        if rid in FIXED_BITS:
            bit, why = FIXED_BITS[rid], "main's (CoA's own)"
        elif theirs not in taken and 1 <= theirs <= 64:
            bit, why = theirs, "CoA's own, free"
        else:
            bit = next((b for b in range(top + 1, 65) if b not in taken), None)
            why = "CoA's %d is taken (%s): the lowest free bit above our highest (%d)" % (
                theirs, "by an appended row" if theirs not in used else "by ours", top)
        plan.append((rid, coa.u32(i, 1), coa.u32(i, 2), theirs, bit, why))
        if bit is not None:
            taken.add(bit)
    return plan


def currency_bits(walk, mutate=False):
    """Each appended CurrencyTypes row's planned known-currency bit must be 1-64, free in ours (the base table and every appendix) and
    among the appended rows: the client keeps the known currencies as one 64-bit field (PLAYER_FIELD_KNOWN_CURRENCIES, Player.h:78)."""
    taken = collections.defaultdict(list)
    for rid, (where_, d, i) in ours_ids("CurrencyTypes").items():
        taken[d.u32(i, CURRENCY_BIT)].append("ours %d (%s)" % (rid, where_))
    faults = []
    plan = plan_currency_bits(walk)
    if mutate and plan:
        taken[plan[0][4]].append("MUTATION: ours holds this bit")
        print("MUTATION currency-bit: our CurrencyTypes read as holding bit %s" % plan[0][4])
    for rid, item, cat, theirs, bit, why in plan:
        if bit is None or not 1 <= bit <= 64:
            faults.append("CurrencyTypes %d: no free known-currency bit (planned %s)" % (rid, bit))
            continue
        if taken.get(bit):
            faults.append("CurrencyTypes %d: its known-currency bit %d is taken (%s)" % (rid, bit, ", ".join(taken[bit])))
        taken[bit].append("appended %d" % rid)
    return faults


def token_family(walk, mutate=False):
    """Every own item the realm serves with the currency-token bag family (0x2000) needs a CurrencyTypes row on both sides: without the
    realm's, AzerothCore clears the bit at load (ObjectMgr.cpp:3821-3828); with the realm's and not the client's, the item sits in the
    token slots (118-149) that only the currency tab shows, by CurrencyTypes. The client's side is this plan (CurrencyTypes rows appended
    or ours); the realm's is agent 1's (pending until its item rows and DBC plan carry the bag family and CurrencyTypes rows)."""
    fam = item_bag_families()
    client = {}
    coa = mc.dbc("coa", "CurrencyTypes")
    for (t, rid), e in walk.rows.items():
        if t == "CurrencyTypes" and e["own"]:
            client[coa.u32(coa.row(rid), 1)] = rid
    for rid, (where_, d, i) in ours_ids("CurrencyTypes").items():
        client.setdefault(d.u32(i, 1), rid)
    own_items = sorted(rid for (t, rid), e in walk.rows.items() if t == "Item" and e["own"])
    if mutate:
        victim = next((it for it in own_items if fam.get(it, (0, ""))[0] & TOKEN_FAMILY and it in client), None)
        if victim:
            client.pop(victim)
            print("MUTATION token-family: item %d's CurrencyTypes row dropped from the client's plan" % victim)
    faults, rows = [], []
    for it in own_items:
        bf, src = fam.get(it, (None, "no record in Ascension's item caches"))
        if bf is None or not bf & TOKEN_FAMILY:
            continue
        has = client.get(it)
        rows.append({"item": it, "bag_family": "0x%X" % bf, "source": src, "client_currency": has or "none",
                     "realm_currency": "pending: agent 1's item rows and DBC plan carry no bag family or CurrencyTypes rows yet"})
        if not has:
            faults.append("item %d ships with the currency-token bag family (0x%X, %s) and no CurrencyTypes row in our client's plan" % (
                it, bf, src))
    return faults, rows


_FAM = {}


def item_bag_families():
    """item -> (BagFamily, source): Ascension's own item caches (the CoA client's Cache/WDB/enUS/<realm>/itemcache.wdb, the realm's item
    query replies as its client keeps them), read in ItemStats_C::Unpack's order (client/WoW/Source/Object/ItemStats.cpp:31). The
    official realm's first, then the others."""
    if _FAM:
        return _FAM
    import struct
    root = os.path.join(mc.COA, "Cache", "WDB", "enUS")
    paths_ = sorted(glob.glob(os.path.join(root, "*", "itemcache.wdb")), key=lambda p: ("Bronzebeard" not in p, p))
    for path in paths_:
        b = open(path, "rb").read()
        off = 24
        while off + 8 <= len(b):
            k, sz = struct.unpack_from("<iI", b, off)
            off += 8
            if k == 0 and sz == 0:
                break
            rec = b[off:off + sz]
            off += sz
            if k in _FAM:
                continue
            try:
                _FAM[k] = (bag_family_of(rec), os.path.relpath(path, mc.COA).replace(os.sep, "\\"))
            except (struct.error, ValueError):
                pass
    return _FAM


def bag_family_of(rec):
    import struct
    o = [0]

    def u(n=1):
        v = struct.unpack_from("<%dI" % n, rec, o[0])
        o[0] += 4 * n
        return v[0] if n == 1 else v

    def skip_string():
        o[0] = rec.index(b"\0", o[0]) + 1

    u(3)          # class, subclass, sound override
    for _ in range(4):
        skip_string()
    u(4)          # display, quality, flags x2
    u(5)          # buy, sell, inventory type, classes, races
    u(9)          # item level .. reputation rank
    u(3)          # max count, stackable, container slots
    n = u()
    if n:
        u(2 * n)
    u(2)          # scaling stat distribution, value
    u(6)          # damage
    u(7)          # resistances
    u(3)          # delay, ammo, range
    u(30)         # spells
    u()           # bonding
    skip_string()  # description
    u(14)         # page text .. map
    return u()


def missing_key(m):
    return (m[0], m[1].lower(), int(m[3]))


def check(walk, mutate=None):
    """The S2 walk as a gate: every own reference resolves, or is in the committed list of what Ascension's own client lacks
    (docs/manastorm/data/assets_missing.tsv, each row read from both CoA clients). A missing reference not in that list is a fault; so is
    a listed one that resolves now (the list is stale)."""
    path = os.path.join(DATA_OUT, "assets_missing.tsv")
    with open(path, encoding="utf-8", newline="") as f:
        listed = {(r["kind"], r["reference"].lower(), int(r["own"])) for r in csv.DictReader(f, delimiter="\t")}
    now = {missing_key(m) for m in walk.missing}
    new = sorted(k for k in now - listed if k[2])
    gone = sorted(k for k in listed - now if k[2])
    # an index Ascension's client lacks and ours has: decided in INDEX_NONE, or a fault (and a decision that no longer occurs is stale)
    decided = INDEX_NONE
    dangling = set()
    first_index = None
    for m in walk.missing:
        if m[0] == "row" and m[3]:
            table, _, rid = m[1].partition(" ")
            if table in INDEX_TABLES and rid.isdigit():
                first_index = first_index or (table, int(rid))
                if int(rid) in ours_ids(table):
                    dangling.add((table, int(rid)))
    if mutate == "index-none" and first_index:
        # the first index Ascension's client lacks, read as one our table holds: undecided, it must fault
        print("MUTATION index-none: %s %d (no row on Ascension's client) read as a row our client holds" % first_index)
        dangling.add(first_index)
    new = new + sorted(("index Ascension's client lacks and ours has, undecided in INDEX_NONE", "%s %d" % k, 1) for k in dangling - set(decided))
    gone = gone + sorted(("INDEX_NONE entry no own spell names now", "%s %d" % k, 1) for k in set(decided) - dangling)
    built, built_faults = built_rows()
    for f in built_faults[:20]:
        print("FAULT " + f)
    bit_faults = currency_bits(walk, mutate == "currency-bit")
    tok_faults, tok_rows = token_family(walk, mutate == "token-family")
    for f in bit_faults + tok_faults:
        print("FAULT " + f)
    print("token-family items %d (%s); their realm side pending (agent 1)" % (
        len(tok_rows), ", ".join("%d -> CurrencyTypes %s" % (r["item"], r["client_currency"]) for r in tok_rows)))
    built_faults = built_faults + bit_faults + tok_faults
    for k in new[:40]:
        print("FAULT new missing reference: %s %s" % (k[0], k[1]))
    for k in gone[:40]:
        print("FAULT listed as missing, resolves now (regenerate the list): %s %s" % (k[0], k[1]))
    print("own references missing: %d, all listed: %s; new %d, stale %d; built spells %d (%d columns set apart from their templates, "
          "%d not CoA's construction)" % (sum(1 for k in now if k[2]), not new, len(new), len(gone), len(BUILT_SPELLS), len(built),
                                         len(built_faults)))
    return 1 if new or gone or built_faults else 0


def coverage(seeds, walk, folder, stock=None):
    """Every asset id of agent 1's rows (folder/closure.tsv, else its *.tsv) is a seed of this inventory: an id the inventory lacks is a fault.
    Run without --server-data to measure the walk's own seeds; resolve --server-data <folder> then folds agent 1's ids in."""
    s2 = Seeds()
    add_server_data(s2, folder, stock)
    lack = [(k, v, e["src"][0]) for (k, v), e in s2.ids.items() if (k, v) not in seeds.ids]
    for k, v, src in lack[:50]:
        print("NOT IN THE INVENTORY: %s %s (%s)" % (k, v, src))
    print("agent 1's ids: %d, in the inventory: %d, not: %d" % (len(s2.ids), len(s2.ids) - len(lack), len(lack)))
    by = collections.Counter((k, "own" if s2.ids[(k, v)]["own"] else "stock") for k, v, _ in lack)
    print("not in the inventory, by kind:", dict(by))
    return 1 if lack else 0


if __name__ == "__main__":
    sys.exit(main())

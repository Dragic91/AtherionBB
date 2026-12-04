"""Manastorm S5.4: the shared DBC rows (docs/manastorm/data/s5_dbc_rows.tsv), built as records of our own tables, for our client and our realm.

  python -I pipeline/tools/manastorm_dbc.py --check [--archive DIR] [--server DIR]
        builds every row in memory and proves it (below); with --archive, also reads DIR/manastorm-tables.MPQ back through our client's
        chain (the archive added as ATHERION_EXTRA_ARCHIVES adds it); with --server, also proves DIR/dbc/CurrencyTypes.dbc
  python -I pipeline/tools/manastorm_dbc.py --check --mutate missing | collision | server_collision | dangling | moved | count | source | archive | server_file | path | dep | open
        | item_display | item_field
        one fault each; the check must fail
  python -I pipeline/tools/manastorm_dbc.py server DIR
        DIR/dbc/CurrencyTypes.dbc: our realm's file, its stock records and strings byte for byte, the two rows after them (never the live
        server's folder: main deploys it, the old file kept as CurrencyTypes.dbc.pre-manastorm, as retail_mounts.py keeps .pre-mounts)
  The client's appendices go into manastorm-tables.MPQ: `manastorm_pack.py tables DIR` takes them from client_files() here.
  The realm's rows go into server/sql/manastorm/apply/02_dbc.sql and rollback/02_dbc.sql: `manastorm_s5_migrate.py --write` takes them
  from realm_blocks() here, so the S5 migrations' own checks (counts, column types, held keys, the driver's rollback keys) cover them.

Every row is CoA's record as Ascension's client holds it (docs/manastorm/MANASTORM_SERVER_PORT.md, `coa_client_tables`: Ascension's values
where the copies differ; on these 389 rows CoA's server DBC and Ascension's client agree field for field, which the check proves), laid out
as 3.3.5's table (the field counts are equal on all three sides, which the check proves), with:
  - its id our id (s5_dbc_rows.tsv, the asset plan's moves, pipeline/ledger reservations: all three agree, or the check fails);
  - every reference it holds to a row the plan moves rewritten to the moved id (assets_dbc_collisions.tsv proposed_id), a spell
    renumbered by spell_renumber.tsv rewritten;
  - CurrencyTypes' BitIndex the planned known-currency bit (realm_currency_types.tsv, assets_currency_bits.tsv: 602 bit 30, 603 bit 61,
    CoA's 61 for both; design section 9, main's bc0b791a);
  - its text in our string block.

How our realm reads each store (AzerothCore aa921a00a, DBCStores.cpp LoadDBC: the file in <DataDir>/dbc, then the store's *_dbc world
table, DBCDatabaseLoader.cpp, a row of the table replacing the file's row of its index):
  - every store but CurrencyTypes: its *_dbc table, INSERT only (02_dbc.sql), the rollback deleting exactly those keys;
  - CurrencyTypes: a server DBC file. Its store is indexed by ItemID (DBCfmt.h CurrencyTypesfmt "xnxi"), and DBCDatabaseLoader sizes
    the index by the first row of "ORDER BY `ID` DESC" (DBCDatabaseLoader.cpp:41, :55): row 603 (item 1297307) first sizes it to
    1297308 entries, then row 602 (item 1297308) is written one past its end (:126). The file loader sizes the index by every row.

What the check proves (each one a fault that fails it, and each mutation must make it fail):
  1. every listed row is built exactly once, with its listed id, and the counts per table equal s5_dbc_rows.tsv's;
  2. no appended id is an id of our client's table (the base file the chain gives and every DBFilesClient\\Atherion appendix: an
     appended row of an existing id replaces it, WowClientDB.h Append) nor of our realm's store (server/dbc, the live *_dbc table, every
     *_dbc row a module's SQL holds); for CurrencyTypes also its ItemID, the realm's index;
  3. every reference inside a row resolves: to a row of the set, to a row our tables hold (the plan's "same" rows, or a row the walk
     never named that ours has), or to the id the asset plan moves its row to (that row is S7's appendix, listed as "planned");
     for the realm, the reads it makes (a display's model, a difficulty's map, a cost's items, a currency's item, a difficulty's
     spells) resolve on the realm;
  4. every moved id resolves: a moved row is present under its new id, no row of the set still names a moved row's old id, and every
     display, map and cost the S5 world migrations (server/sql/manastorm/apply) name is a row of the set or of our realm;
  5. the source: CoA's server DBC and Ascension's client agree on every row; the three layouts have the field counts of our tables;
  6. (--archive) the merged client table as our client builds it (base, then appendices 1..16, each name from the highest archive)
     holds every row exactly once with its built bytes, and every row it held before is unchanged;
  7. (--server) the server file's stock records and strings are the live file's byte for byte, and its appended rows are ours.
Measured and reported, not a fault: the floats our realm reads through a *_dbc table come back as MySQL prints a FLOAT, six significant
digits (the live realm prints CreatureModelData 3193's CollisionWidth 0.6111111044883728 as 0.611111), so AzerothCore's StringTo<float>
gets the rounded value; the check counts the realm-read floats this changes.
"""
import argparse
import collections
import csv
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(REPO, "docs", "manastorm", "data")
LEDGER = os.path.join(REPO, "pipeline", "ledger")
MIG_APPLY = os.path.join(REPO, "server", "sql", "manastorm", "apply")
csv.field_size_limit(1 << 30)

# 3.3.5's layouts: field count, the text columns (each a string block offset), the float columns (our realm's *_dbc column types, read
# from the live information_schema; the check compares them)
LAYOUT = {
    "CreatureDisplayInfo": (16, (6, 7, 8, 9), (4,)),
    "CreatureModelData": (28, (2,), (4, 7, 8, 9) + tuple(range(14, 28))),
    "ItemExtendedCost": (16, (), ()),
    "MapDifficulty": (23, tuple(range(3, 19)) + (22,), ()),
    "GameObjectDisplayInfo": (19, (1,), tuple(range(12, 18))),
    "SpellCategory": (2, (), ()),
    "Map": (66, (1,) + tuple(range(5, 21)) + tuple(range(23, 39)) + tuple(range(40, 56)), (58, 60, 61)),
    "SpellDuration": (4, (), ()),
    "SpellRadius": (4, (), (1, 2, 3)),
    "SpellRange": (40, tuple(range(6, 22)) + tuple(range(23, 39)), (1, 2, 3, 4)),
    "CurrencyTypes": (4, (), ()),
    "SpellDifficulty": (5, (), ()),
    # the client-only tables S5.4's rows reach (main's S5 decision 2026-11-09: every reference followed to its end), laid out as our
    # client's records: UnitBloodLevels (m_id, m_violencelevel[3]), UnitBlood (m_id, m_combatBloodSpurtFront[2], m_combatBloodSpurtBack[2],
    # m_groundBlood[5] text), ParticleColor (m_id, m_start[3], m_mid[3], m_end[3]), LoadingScreens (m_id, m_name, m_fileName,
    # m_hasWideScreen)
    "UnitBloodLevels": (4, (), ()),
    "UnitBlood": (10, (5, 6, 7, 8, 9), ()),
    "ParticleColor": (10, (), ()),
    "LoadingScreens": (4, (1, 2), ()),
    # main's S5 decision 2026-11-09 (second): the rows the asset plan placed in other appendices, and everything they name, to the end;
    # each layout our client's record (client/WoW/Source/DB/Rec/<Table>Rec.h), its floats where a field is a float
    "CreatureDisplayInfoExtra": (21, (20,), ()),
    "CreatureSoundData": (38, (), (31, 32)),
    "NPCSounds": (5, (), ()),
    "SoundEntries": (30, (2,) + tuple(range(3, 13)) + (23,), (24, 26, 27)),
    "SoundEntriesAdvanced": (24, (23,), (2, 12, 13, 14, 15, 16, 19, 20, 21, 22)),
    "ItemDisplayInfo": (25, tuple(range(1, 7)) + tuple(range(15, 23)), ()),
    "HelmetGeosetVisData": (8, (), ()),
    "ItemGroupSounds": (5, (), ()),
    "ItemVisuals": (6, (), ()),
    "ItemVisualEffects": (2, (1,), ()),
    # Item.dbc: m_id, m_classID, m_subclassID, m_soundOverrideSubclassID, m_material, m_displayInfoID, m_inventoryType, m_sheatheType;
    # CGItem_C reads it by the item's entry for its virtual item (Item_C.cpp:301-316: class, subclass, material, inventory type, sheath)
    "Item": (8, (), ()),
}
# the tables whose rows S5.4 appends when one of its rows names an Ascension row our client lacks (main's decision 2026-11-09, items 2
# and 4); the client reads them only
DEP_TABLES = ("UnitBloodLevels", "UnitBlood", "ParticleColor", "LoadingScreens", "CreatureDisplayInfoExtra", "CreatureSoundData", "NPCSounds",
              "SoundEntries", "SoundEntriesAdvanced", "ItemDisplayInfo", "HelmetGeosetVisData", "ItemGroupSounds", "ItemVisuals",
              "ItemVisualEffects", "Item")
# the dependency tables our realm reads too: CreatureDisplayInfoExtra's DisplayRaceID (Unit::GetDisplayRaceFromModelId, Unit.cpp:16812;
# the mount check, :17081), the store creaturedisplayinfoextra_dbc (DBCStores.cpp:296); the rest only the client
DEP_REALM = {"CreatureDisplayInfoExtra"}
# the tables the closure must never reach without a layout here: a reference to one is a fault (nothing is followed by guess)
STOP_TABLES = {"SpellVisual", "SpellVisualKit", "SpellVisualEffectName"}
# AzerothCore's format string of each store (src/server/shared/DataStores/DBCfmt.h), read from our checkout
FMT_NAME = {"CreatureDisplayInfo": "CreatureDisplayInfofmt", "CreatureModelData": "CreatureModelDatafmt", "ItemExtendedCost": "ItemExtendedCostEntryfmt",
            "MapDifficulty": "MapDifficultyEntryfmt", "GameObjectDisplayInfo": "GameObjectDisplayInfofmt", "SpellCategory": "SpellCategoryfmt",
            "Map": "MapEntryfmt", "SpellDuration": "SpellDurationfmt", "SpellRadius": "SpellRadiusfmt", "SpellRange": "SpellRangefmt",
            "CurrencyTypes": "CurrencyTypesfmt", "SpellDifficulty": "SpellDifficultyfmt", "CreatureDisplayInfoExtra": "CreatureDisplayInfoExtrafmt"}
# the realm's route per store (module text above)
REALM_FILE = {"CurrencyTypes"}

# The references a row holds: (column, the table it names). The column's meaning is our client's record (client/WoW/Source/DB/Rec) and
# its reader: CreatureDisplayInfo 11 m_bloodID -> g_unitBloodLevelsDB (Unit_C.cpp:10516), 13 ParticleColor (CharacterComponent.cpp:2399),
# 15 ObjectEffectPackage (Unit_C.cpp:21955); CreatureModelData 5 m_bloodID -> UnitBloodLevels (Unit_C.cpp:10519), 6 FootprintTextures
# (Unit_C.cpp:1176), 11 / 12 CameraShakes (AddShakeById, Unit_C.cpp:22681, UnitCombat_C.cpp:303); 10 m_foleyMaterialID is a material
# (SI2::PlayFoleySound, UnitSound_C.cpp:560), not a row; CreatureDisplayInfo 10 m_sizeClass and 14 m_creatureGeosetData are values.
REFS = {
    "CreatureDisplayInfo": [(1, "CreatureModelData"), (2, "CreatureSoundData"), (3, "CreatureDisplayInfoExtra"), (11, "UnitBloodLevels"),
                            (12, "NPCSounds"), (13, "ParticleColor"), (15, "ObjectEffectPackage")],
    "CreatureModelData": [(5, "UnitBloodLevels"), (6, "FootprintTextures"), (11, "CameraShakes"), (12, "CameraShakes"), (13, "CreatureSoundData")],
    "GameObjectDisplayInfo": [(c, "SoundEntries") for c in range(2, 12)] + [(18, "ObjectEffectPackage")],
    "ItemExtendedCost": [(c, "item") for c in range(4, 9)],
    "MapDifficulty": [(1, "Map")],
    "Map": [(22, "AreaTable"), (57, "LoadingScreens"), (59, "Map")],
    "CurrencyTypes": [(1, "item"), (2, "CurrencyCategory")],
    "SpellDifficulty": [(c, "Spell") for c in range(1, 5)],
    # m_violencelevel[ViolenceGetLevel()] -> g_unitBloodDB (Unit_C.cpp:18874, :23001)
    "UnitBloodLevels": [(c, "UnitBlood") for c in range(1, 4)],
    # the blood spurt's effect (UnitCombat_C.cpp:283-288); m_groundBlood[5] is read by nothing of our client but its record
    "UnitBlood": [(c, "SpellVisualEffectName") for c in range(1, 5)],
    # m_npcitemDisplay[11] (the worn items' displays); m_bakeName a file; the race, sex and section choices are values
    "CreatureDisplayInfoExtra": [(c, "ItemDisplayInfo") for c in range(8, 19)],
    # every sound kit (UnitSound_C.cpp); m_soundFootstepID 9 is FootstepTerrainLookup's CreatureFootstepID, a key, not a row id
    # (SoundInterface2Footsteps.cpp:32-50); m_npcsoundID 23 -> NPCSounds; m_creatureImpactType 25 a value; m_creatureSoundDataIdpet 37
    # -> CreatureSoundData (Unit_C.cpp:9223)
    "CreatureSoundData": [(c, "SoundEntries") for c in list(range(1, 9)) + list(range(10, 23)) + [24, 26, 27, 28, 29, 30, 33, 34, 35, 36]] +
                         [(9, "FootstepTerrainLookup"), (23, "NPCSounds"), (37, "CreatureSoundData")],
    "NPCSounds": [(c, "SoundEntries") for c in range(1, 5)],
    "SoundEntries": [(29, "SoundEntriesAdvanced")],
    "SoundEntriesAdvanced": [(1, "SoundEntries")],
    # m_spellVisualID 11, m_groupSoundIndex 12 (Item_C.cpp:1756), m_helmetGeosetVisID 13-14, m_itemVisual 23, m_particleColorID 24
    "ItemDisplayInfo": [(11, "SpellVisual"), (12, "ItemGroupSounds"), (13, "HelmetGeosetVisData"), (14, "HelmetGeosetVisData"),
                        (23, "ItemVisuals"), (24, "ParticleColor")],
    "ItemVisuals": [(c, "ItemVisualEffects") for c in range(1, 6)],
    "ItemGroupSounds": [(c, "SoundEntries") for c in range(1, 5)],
    "Item": [(5, "ItemDisplayInfo")],
}
# the referenced tables whose every reader in our client takes a missing row as none: UnitBloodLevels (Unit_C.cpp:10516-10523, the first
# row when neither id has one), CameraShakes (Camera.cpp:5230-5232), ParticleColor (CharacterComponent.cpp:2335-2337), ObjectEffectPackage
# (CObjectEffectManager::Init, ObjectEffect.cpp:846-850: no package, no effects)
NULL_CHECKED = {"UnitBloodLevels", "CameraShakes", "ParticleColor", "ObjectEffectPackage", "SpellVisualEffectName", "SoundEntries"}
# (SoundEntries: every sound goes through SI2::GetSoundKitDef, which answers none for an id it has no kit of, SoundInterface2Internal.cpp:520-531)
# (SpellVisualEffectName: only UnitBlood's columns name it here, and CGUnit_C's spurt returns on no row, UnitCombat_C.cpp:284-288)
# The columns that name a file: (table, column) -> how the client makes the path. A model name is read as its .m2 (fmt.model_path); a
# loading screen's file is read as it is, and its "Wide" twin where m_hasWideScreen is set (LoadingScreens column 3).
PATHS = {("CreatureModelData", 2): "model", ("GameObjectDisplayInfo", 1): "model", ("LoadingScreens", 2): "file",
         ("ItemVisualEffects", 1): "model"}
# the references our realm reads (a format column it keeps, and one whose row it looks up)
REALM_REFS = {("CreatureDisplayInfo", 1), ("MapDifficulty", 1), ("CurrencyTypes", 1)} | {("ItemExtendedCost", c) for c in range(4, 9)} | \
    {("SpellDifficulty", c) for c in range(1, 5)}


def tsv(name, folder=DATA):
    with open(os.path.join(folder, name), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def none_id(v):
    return v in (0, 0xFFFFFFFF)


def as_float(u):
    return struct.unpack("<f", struct.pack("<I", u))[0]


def float_text(u):
    """the shortest text that reads back as this float's bits"""
    x = as_float(u)
    for p in range(1, 10):
        t = "%.*g" % (p, x)
        if struct.pack("<f", float(t)) == struct.pack("<I", u):
            return t
    return repr(x)


def mysql_float_roundtrip(u):
    """True when the float survives MySQL's FLOAT text (six significant digits) and StringTo<float>"""
    x = as_float(u)
    return struct.pack("<f", float("%.6g" % x)) == struct.pack("<I", u)


# ---------------------------------------------------------------------------------------------------------------------------------- inputs
class Plan:
    """everything the rows are built from, read once"""

    def __init__(self):
        self.listed = tsv("s5_dbc_rows.tsv")
        self.moves = {}            # (table, CoA id) -> (status, proposed id): the asset plan (assets_dbc_collisions.tsv)
        for r in tsv("assets_dbc_collisions.tsv"):
            if r["proposed_id"] not in ("", "None"):
                self.moves[(r["table"], int(r["id"]))] = (r["status"], int(r["proposed_id"]))
        self.renumber = {int(r["spell"]): int(r["new id"]) for r in tsv("spell_renumber.tsv")}
        self.bits = {int(r["id"]): int(r["bit"]) for r in tsv("realm_currency_types.tsv") if r["side"].startswith("appended")}
        self.pack_bits = {int(r["currency"]): int(r["our_bit"]) for r in tsv("assets_currency_bits.tsv")}
        self.ledger = {}           # (table, CoA id) -> [(ledger, our id)]
        for fn in sorted(os.listdir(LEDGER)):
            if not fn.endswith(".tsv"):
                continue
            with open(os.path.join(LEDGER, fn), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("manastorm:"):
                        k, v = line.rstrip("\n").split("\t")
                        parts = k.split(":")
                        if len(parts) != 3:   # manastorm:<spell>: a renumbered spell's key, no table row's
                            continue
                        _, t, i = parts
                        self.ledger.setdefault((t, int(i)), []).append((fn, int(v)))
        self.set_ids = {}          # (table, CoA id) -> our id, for every listed row (and, after build, every dependency row)
        for r in self.listed:
            self.set_ids[(r["dbc"], int(r["CoA's id"]))] = int(r["our id"])
        # the asset plan's files: where each goes (assets_files.tsv), and the files it moves under a Manastorm path (assets_relocation.tsv,
        # the first path part replaced by its token of equal length, assets_relocation_tokens.tsv; manastorm_relocate.py's text)
        self.files = {r["path"].lower(): r["goes_to"] for r in tsv("assets_files.tsv")}
        self.reloc = {r["source_path"].lower(): r["new_path"] for r in tsv("assets_relocation.tsv")}
        self.reloc_new = {v.lower() for v in self.reloc.values()}
        self.tokens = {r["first_path_part"].lower(): r["token"] for r in tsv("assets_relocation_tokens.tsv")}
        self.deps = []             # [(table, CoA id, our id, why, read by)] the rows build() adds (DEP_TABLES)
        # the row strings the plan renames, a file of a folder the client builds from the value (assets_renames.tsv:
        # manastorm_relocate.py's rename_for), and the files the plan's moved files name (assets_dependencies.tsv)
        self.renames = {}          # (table, CoA id, column) -> {row_value, new_value, new_paths}: one row of assets_renames.tsv a file
        for r in tsv("assets_renames.tsv"):
            rn = self.renames.setdefault((r["table"], int(r["row"]), int(r["column"])),
                                         {"row_value": r["row_value"], "new_value": r["new_value"], "new_paths": []})
            if (rn["row_value"], rn["new_value"]) != (r["row_value"], r["new_value"]):
                raise SystemExit("assets_renames.tsv: %s %s column %s renamed two ways" % (r["table"], r["row"], r["column"]))
            rn["new_paths"].append(r["new_path"])
        self.needers = collections.defaultdict(set)
        for r in tsv("assets_dependencies.tsv"):
            self.needers[r["needs"].lower()].add(r["file"].lower())


class Ours:
    """our client's tables (read-only, through the chain) and our realm's stores (server/dbc, the live *_dbc tables, the modules' SQL)"""

    def __init__(self, with_realm=True):
        import manastorm_load_checks as lc
        self.lc = lc
        self._client, self._client_rows = {}, {}
        self._server = {}
        self.db = lc.OurRealm() if with_realm else None
        self._dbc_table, self._items = {}, None
        self._module_sql = None

    def close(self):
        if self.db:
            self.db.close()

    def client_ids(self, table):
        """every id our client's table holds once loaded: the base file and every appendix"""
        if table not in self._client:
            ids = set()
            base = mc.dbc("ours", table)
            if base:
                ids |= set(base.ids())
            for _, _, d in mc.ours_appendices(table):
                ids |= set(d.ids())
            self._client[table] = ids
        return self._client[table]

    def client_row(self, table, rid):
        """our client's row of an id (the last appendix holding it wins, as Append replaces), decoded, or None"""
        if table not in self._client_rows:
            rows = {}
            base = mc.dbc("ours", table)
            tabs = ([base] if base else []) + [d for _, _, d in mc.ours_appendices(table)]
            for d in tabs:
                for i in range(d.count):
                    rows[d.u32(i, 0)] = (d, i)
            self._client_rows[table] = rows
        hit = self._client_rows[table].get(rid)
        return hit

    def server_file(self, table):
        if table not in self._server:
            p = os.path.join(str(self.lc.OUR_DBC), table + ".dbc")
            self._server[table] = mc.Dbc(open(p, "rb").read(), table) if os.path.exists(p) else None
        return self._server[table]

    def server_ids(self, table, col=0):
        f = self.server_file(table)
        return {f.u32(i, col) for i in range(f.count)} if f else set()

    def dbc_table_ids(self, table):
        """the live *_dbc table's ids, and every *_dbc row a module's SQL holds (applied by AzerothCore's updater at start)"""
        if table not in self._dbc_table:
            t = table.lower() + "_dbc"
            ids = set()
            if self.db:
                ids |= {int(r[0]) for r in self.db.query("SELECT ID FROM `%s`" % t, self.db.schema)}
            for text in self.module_sql():
                for m in re.finditer(r"(?:INSERT|REPLACE)(?: IGNORE)? INTO `?%s`?\s*(?:\([^)]*\))?\s*VALUES\s*(.*?);" % t, text, re.S | re.I):
                    for v in re.finditer(r"\(\s*'?(-?\d+)'?\s*,", m.group(1)):
                        ids.add(int(v.group(1)))
            self._dbc_table[table] = ids
        return self._dbc_table[table]

    def module_sql(self):
        if self._module_sql is None:
            self._module_sql = []
            for root, _, files in os.walk(os.path.join(REPO, "server")):
                if os.sep + "manastorm" + os.sep in root + os.sep and "sql" in root:
                    continue   # our own migrations are the rows being checked, not ours
                for fn in files:
                    if fn.endswith(".sql"):
                        with open(os.path.join(root, fn), encoding="utf-8", errors="replace") as f:
                            text = f.read()
                        if "_dbc" in text:
                            self._module_sql.append(text)
        return self._module_sql

    def realm_has(self, table, rid):
        return rid in self.server_ids(table) or rid in self.dbc_table_ids(table)

    def items(self, ids):
        """the live item_template entries among ids"""
        ids = sorted(set(ids))
        if not ids or not self.db:
            return set()
        return {int(r[0]) for r in self.db.query("SELECT entry FROM item_template WHERE entry IN (%s)" % ",".join(map(str, ids)), self.db.schema)}


def coa_server_dbc(table):
    import manastorm_load_checks as lc
    p = os.path.join(str(lc.COA_DBC), table + ".dbc")
    return mc.Dbc(open(p, "rb").read(), table) if os.path.exists(p) else None


def dbc_formats():
    import manastorm_load_checks as lc
    text = open(os.path.join(str(lc.OUR_CORE), "src", "server", "shared", "DataStores", "DBCfmt.h"), encoding="utf-8").read()
    return dict(re.findall(r'char constexpr (\w+)\[\] = "([^"]*)";', text))


# ----------------------------------------------------------------------------------------------------------------------------- the build
class Row:
    def __init__(self, table, coa_id, our_id, read_by, vals, texts):
        self.table, self.coa_id, self.our_id, self.read_by = table, coa_id, our_id, read_by
        self.vals, self.texts = vals, texts    # u32 per column; text per string column
        self.refs = []                          # (column, target, CoA's value, our value, how it resolves)


def target_id(plan, target, value):
    """our id for a CoA id of a table: the set's, else the asset plan's move, else unchanged"""
    if target == "Spell":
        return plan.renumber.get(value, value)
    if (target, value) in plan.set_ids:
        return plan.set_ids[(target, value)]
    mv = plan.moves.get((target, value))
    if mv:
        return mv[1]
    return value


def build(plan, mutate=None):
    """every listed row as our record; the faults in reading the source"""
    rows, faults = [], []
    for r in plan.listed:
        t, cid, oid = r["dbc"], int(r["CoA's id"]), int(r["our id"])
        fields, strcols, _ = LAYOUT[t]
        src = mc.dbc("coa", t)
        if src is None or src.fields != fields:
            faults.append("%s: Ascension's client table has %s fields, our layout %d" % (t, src.fields if src else "no", fields))
            continue
        i = src.row(cid)
        if i is None:
            faults.append("%s %d: Ascension's client has no such row" % (t, cid))
            continue
        vals = [src.u32(i, c) for c in range(fields)]
        texts = {c: src.str(i, c) for c in strcols}
        vals[0] = oid
        row = Row(t, cid, oid, r["read by"], vals, texts)
        for col, target in REFS.get(t, []):
            v = vals[col]
            if none_id(v):
                continue
            new = target_id(plan, target, v) if target != "item" else v
            row.refs.append([col, target, v, new, None])
            vals[col] = new
        if t == "CurrencyTypes":
            vals[3] = plan.bits[cid]
        rows.append(row)
    faults += add_dependencies(plan, rows, world_seeds(plan))
    for row in rows:
        faults += relocate_paths(plan, row)
        faults += rename_strings(plan, row)
    built = {(r.table, r.coa_id) for r in rows}
    for (t, rid, c), rn in sorted(plan.renames.items()):
        if (t, rid) in built and not any(x[0] == c for r in rows if (r.table, r.coa_id) == (t, rid) for x in r.renamed):
            faults.append("%s %d column %d: the plan renames %r to %r, and the row was not" % (t, rid, c, rn["row_value"], rn["new_value"]))
    if mutate == "item_field":
        it = next(r for r in rows if r.table == "Item")
        it.vals[6] ^= 1
        print("MUTATION: item %d's Item.dbc inventory type changed" % it.our_id)
    if mutate in ("dep", "open", "item_display"):
        # a dependency not brought: a blood level (named by a model), a creature's extra display (one the plan places: "planned" must fail),
        # an item display only a migration's item_template row names
        named = {(ref[1], ref[3]) for r in rows if r.table != "Item" for ref in r.refs}   # (an item display only an item names)
        table = {"dep": "UnitBloodLevels", "open": "CreatureDisplayInfoExtra", "item_display": "ItemDisplayInfo"}[mutate]
        gone = next(r for r in rows if r.table == table and (mutate != "item_display" or (table, r.our_id) not in named))
        rows.remove(gone)
        plan.set_ids.pop((gone.table, gone.coa_id))
        plan.deps = [d for d in plan.deps if (d[0], d[1]) != (gone.table, gone.coa_id)]
        print("MUTATION: dependency %s %d not brought" % (gone.table, gone.coa_id))
    if mutate == "missing":
        gone = rows.pop(len(rows) // 2)
        print("MUTATION: %s %d (ours %d) left out of the build" % (gone.table, gone.coa_id, gone.our_id))
    if mutate == "count":
        rows.append(rows[0])
        print("MUTATION: %s %d built twice" % (rows[0].table, rows[0].coa_id))
    if mutate == "moved":
        r_ = next(r for r in rows if r.table == "CreatureDisplayInfo" and r.vals[1] != r.refs[0][2])
        r_.vals[1] = r_.refs[0][2]
        r_.refs[0][3] = r_.refs[0][2]
        print("MUTATION: display %d keeps CoA's model id %d, which the plan moves" % (r_.our_id, r_.refs[0][2]))
    if mutate == "dangling":
        r_ = next(r for r in rows if r.table == "MapDifficulty")
        r_.vals[1] = r_.refs[0][2] = r_.refs[0][3] = 99999
        print("MUTATION: MapDifficulty %d names map 99999" % r_.our_id)
    return rows, faults


class WorldRow:
    """a row of an S5 world migration, as the closure's starting point: what our client reads of it (WORLD_CLIENT_REFS)"""

    def __init__(self, table, key):
        self.table, self.our_id = table, key


# the columns of the S5 world migrations' rows our client reads a table row by: an item's display (the item cache's displayid,
# CGItem's model and icon). The realm-read ones are WORLD_REFS (check_world).
WORLD_CLIENT_REFS = [("item_template", "displayid", "ItemDisplayInfo"), ("item_template", "entry", "Item")]
# an item's Item.dbc row against its item_template row (the realm's): the fields both hold
ITEM_FIELDS = [(1, "class"), (2, "subclass"), (3, "SoundOverrideSubclass"), (4, "Material"), (5, "displayid"), (6, "InventoryType"),
               (7, "sheath")]


def world_seeds(plan):
    """[(WorldRow, reference)] for every client-read id of the world migrations: CoA's id behind our id (the asset plan's move)"""
    back = collections.defaultdict(dict)
    for (t, i), (st, p) in plan.moves.items():
        back[t].setdefault(p, i)
    out = []
    for t, cols, vals in world_rows():
        for wt, col, target in WORLD_CLIENT_REFS:
            if t != wt or col not in cols or vals[cols.index(col)] in (None, "", "0"):
                continue
            v = int(vals[cols.index(col)])
            key = int(vals[0]) if str(vals[0]).isdigit() else 0
            out.append((WorldRow(t, key), [cols.index(col), target, back[target].get(v, v), v, None]))
    return out


def add_dependencies(plan, rows, seeds=()):
    """main's S5 decisions (2026-11-09): every reference of an appended row to a DEP_TABLES row our client lacks, or holds as another row,
    brings Ascension's row, its own references followed the same way, to the end. The id: the asset plan's (assets_dbc_collisions.tsv
    proposed_id) where it plans the row; else CoA's own where our client's table lacks it; else, where ours holds another row at CoA's id,
    an id of its own, kept from data/s5_dbc_deps.tsv once given (it never moves), new ones above every id ours, CoA's table and the set
    hold, on a thousand (manastorm_assets.free_block's rule). A row the plan calls "same", or ours holds as Ascension's, is not brought."""
    import manastorm_assets as ma
    faults = []
    ours = OursClient()
    prior = {}
    if os.path.exists(os.path.join(DATA, "s5_dbc_deps.tsv")):
        for d in tsv("s5_dbc_deps.tsv"):
            if "allocated" in d["why"]:
                prior[(d["dbc"], int(d["CoA's id"]))] = int(d["our id"])
    queue = [(r, ref) for r in rows for ref in r.refs] + list(seeds)
    alloc = collections.defaultdict(list)
    while queue:
        r, ref = queue.pop(0)
        col, target, coa_v, v, _ = ref
        if target in STOP_TABLES and mc.dbc("coa", target).row(coa_v) is not None:
            faults.append("%s %d column %d: names %s %d, a table this tool follows no further (a layout and its references first)" % (
                r.table, r.our_id, col, target, coa_v))
            continue
        if target not in DEP_TABLES or (target, coa_v) in plan.set_ids:
            continue
        src = mc.dbc("coa", target)
        i = src.row(coa_v) if src else None
        if i is None:
            continue   # Ascension has no such row either: check_refs reads it as Ascension does
        mv = plan.moves.get((target, coa_v))
        if mv and mv[0].startswith(("same", "kept-ours")):
            continue   # the plan has ours as Ascension's
        allocated = False
        if mv:
            oid = mv[1]
        elif coa_v in ours.ids(target):
            o = ours.row(target, coa_v)
            cols = ma.string_columns(src) & ma.string_columns(o[0])
            va, vb = ma.decoded(src, i, cols), ma.decoded(o[0], o[1], cols)
            if va == vb or ma.locale_only(target, [x for x in range(min(len(va), len(vb))) if va[x] != vb[x]]):
                continue   # ours holds Ascension's row: the reference reads ours
            oid, allocated = None, True
        else:
            oid = coa_v
        fields, strcols, _ = LAYOUT[target]
        if src.fields != fields:
            faults.append("%s: Ascension's client table has %d fields, our layout %d" % (target, src.fields, fields))
            continue
        why = "named by %s %d column %d (main's S5 decisions 2026-11-09: references followed to their end)" % (r.table, r.our_id, col)
        if mv:
            why += "; the asset plan's id (assets_dbc_collisions.tsv %s)" % mv[0].split(" (")[0]
        vals = [src.u32(i, c) for c in range(fields)]
        dep = Row(target, coa_v, oid, "realm and client" if target in DEP_REALM else "client", vals, {c: src.str(i, c) for c in strcols})
        dep.why = why
        if allocated:
            alloc[target].append(dep)
        else:
            dep.vals[0] = oid
            plan.set_ids[(target, coa_v)] = oid
        for c2, t2 in REFS.get(target, []):
            v2 = vals[c2]
            if none_id(v2):
                continue
            dep.refs.append([c2, t2, v2, None, None])
        rows.append(dep)
        queue += [(dep, x) for x in dep.refs]
        if allocated:
            plan.set_ids[(target, coa_v)] = -1   # placeholder until its block is given (below), so it is brought once
    # ids for the rows whose CoA id ours holds with another row
    for t, deps in sorted(alloc.items()):
        coa = mc.dbc("coa", t)
        taken = ours.ids(t) | set(coa.ids()) | {o for (tt, _), o in plan.set_ids.items() if tt == t and o >= 0} | \
            {p for (tt, _), (_, p) in plan.moves.items() if tt == t}
        for d in deps:
            p = prior.get((t, d.coa_id))
            if p is not None and p not in taken:
                d.our_id = p
                taken.add(p)
        fresh = [d for d in deps if d.our_id is None]
        if fresh:
            start = (max(taken) // 1000 + 1) * 1000
            for k, d in enumerate(sorted(fresh, key=lambda d: d.coa_id)):
                d.our_id = start + k
                taken.add(d.our_id)
        for d in deps:
            d.vals[0] = d.our_id
            plan.set_ids[(t, d.coa_id)] = d.our_id
            d.why += "; allocated: ours holds another row at CoA's id"
    for r in rows:
        if hasattr(r, "why"):
            plan.deps.append((r.table, r.coa_id, r.our_id, r.why, r.read_by))
    # every reference's value our id, now that the set holds every dependency
    for r in rows:
        for ref in r.refs:
            if ref[3] is None or ref[1] in DEP_TABLES:
                new = target_id(plan, ref[1], ref[2]) if ref[1] not in ("item", "FootstepTerrainLookup") else ref[2]
                ref[3] = new
                r.vals[ref[0]] = new
    return faults


class OursClient:
    """our client's table ids (the base file and every appendix), cached; a row as the client holds it (the last source wins)"""
    _ids = {}
    _rows = {}

    def row(self, table, rid):
        if table not in self._rows:
            out = {}
            base = mc.dbc("ours", table)
            for d in ([base] if base else []) + [d for _, _, d in mc.ours_appendices(table)]:
                for i in range(d.count):
                    out[d.u32(i, 0)] = (d, i)
            self._rows[table] = out
        return self._rows[table].get(rid)

    def ids(self, table):
        if table not in self._ids:
            ids = set()
            base = mc.dbc("ours", table)
            if base:
                ids |= set(base.ids())
            for _, _, d in mc.ours_appendices(table):
                ids |= set(d.ids())
            self._ids[table] = ids
        return self._ids[table]


def relocated(plan, text):
    """a path string as the plan moves its file: its first path part replaced by its token (equal length, the rest unchanged), or None
    when the plan does not move the file"""
    import manastorm_formats as fmt
    key = fmt.model_path(text).lower() if text.lower().endswith((".mdx", ".mdl", ".m2")) else text.lower()
    new = plan.reloc.get(key)
    if new is None:
        return None, None
    first, _, rest = text.partition("\\")
    tok = plan.tokens.get(first.lower())
    return (tok + "\\" + rest if tok else None), new


def rename_strings(plan, row):
    """a string the plan renames (a file of a client-built folder: Textures\\BakedNpcTextures, Item\\ObjectComponents,
    Item\\TextureComponents) takes the plan's new value; the row's value must be the one the plan renamed"""
    faults = []
    row.renamed = []
    for c in LAYOUT[row.table][1]:
        rn = plan.renames.get((row.table, row.coa_id, c))
        if rn is None:
            continue
        text = row.texts.get(c) or ""
        # a model name is renamed without its extension (the walk's value, manastorm_assets.item_display: .mdx / .mdl / .m2 cut)
        m = re.match(r"(?i)^(.*?)(\.(?:mdx|mdl|m2))?$", text)
        if m.group(1) != rn["row_value"]:
            faults.append("%s %d column %d: %r, the plan renamed %r" % (row.table, row.coa_id, c, text, rn["row_value"]))
            continue
        row.texts[c] = rn["new_value"] + (m.group(2) or "")
        row.renamed += [(c, p) for p in rn["new_paths"]]
    return faults


def relocate_paths(plan, row):
    """every path a row names, rewritten to where the plan moves its file (manastorm_relocate.py: "the DBC strings of our appended rows,
    S5"); the result must be the plan's new path"""
    import manastorm_formats as fmt
    faults = []
    row.moved_paths = []
    for (t, c), kind in PATHS.items():
        if t != row.table or not row.texts.get(c):
            continue
        text = row.texts[c]
        new_text, new_path = relocated(plan, text)
        if new_path is None:
            continue
        got = fmt.model_path(new_text).lower() if new_text and kind == "model" else (new_text or "").lower()
        if got != new_path.lower():
            faults.append("%s %d column %d: %r moves to %s, and its token gives %r" % (t, row.our_id, c, text, new_path, new_text))
            continue
        row.texts[c] = new_text
        row.moved_paths.append((c, text, new_text))
    return faults


def record_bytes(rows):
    """a table's WDBC bytes from its rows (sorted by id), the text in one string block"""
    rows = sorted(rows, key=lambda r: r.our_id)
    fields = LAYOUT[rows[0].table][0]
    block, at, out = bytearray(b"\0"), {"": 0}, bytearray()
    for r in rows:
        vals = list(r.vals)
        for c, s in r.texts.items():
            if s not in at:
                at[s] = len(block)
                block += s.encode("utf-8") + b"\0"
            vals[c] = at[s]
        out += struct.pack("<%dI" % fields, *vals)
    return b"WDBC" + struct.pack("<4I", len(rows), fields, fields * 4, len(block)) + bytes(out) + bytes(block)


def appendix_name(table, taken=()):
    """the first appendix name our client reads (WowClientDB.h LoadAppendix: <Table>.dbc, then .2 .. .16) no archive of the chain holds"""
    held = {n.lower() for n, _, _ in mc.ours_appendices(table)} | {n.lower() for n in taken}
    for suffix in [""] + [".%d" % n for n in range(2, 17)]:
        name = "DBFilesClient\\Atherion\\%s%s.dbc" % (table, suffix)
        if name.lower() not in held:
            return name
    raise SystemExit("%s: no free appendix name (.2 .. .16 all held)" % table)


def client_files(rows=None):
    """[(archive path, bytes, why)] of the client's appendices, for manastorm-tables.MPQ (manastorm_pack.py plan_tables)"""
    if rows is None:
        rows, faults = build(Plan())
        if faults:
            raise SystemExit("manastorm_dbc: " + "; ".join(faults))
    by = collections.defaultdict(list)
    for r in rows:
        if "client" in r.read_by:
            by[r.table].append(r)
    out = []
    for t in sorted(by):
        out.append((appendix_name(t), record_bytes(by[t]), "manastorm_dbc.py: S5.4's %d %s rows (s5_dbc_rows.tsv)" % (len(by[t]), t)))
    return out


def sql_value(u, column_type, is_float):
    if is_float:
        return float_text(u)
    if "unsigned" in column_type:
        return str(u)
    return str(struct.unpack("<i", struct.pack("<I", u))[0])


# The migration that writes each store's realm rows (s5_order.tsv's step): SpellDifficulty after the spells it names (03c, after
# 03b_spell_dbc: LoadDBCStores logs and zeroes a missing spell, DBCStores.cpp:483-487), every other store in 02
REALM_MIGRATION = {"SpellDifficulty": "03c"}


def realm_blocks(columns_of, rows=None, migration="02"):
    """[(our table, key columns, [row dicts of column -> text], source)] of the stores our realm reads from a *_dbc table that the
    migration `migration` writes (REALM_MIGRATION), in S5.4's order (s5_dbc_rows.tsv). columns_of(table) -> [(column, column_type)]
    in order (the live information_schema)."""
    if rows is None:
        rows, faults = build(Plan())
        if faults:
            raise SystemExit("manastorm_dbc: " + "; ".join(faults))
    by = collections.OrderedDict()
    for r in rows:
        if "realm" in r.read_by and r.table not in REALM_FILE and REALM_MIGRATION.get(r.table, "02") == migration:
            by.setdefault(r.table, []).append(r)
    out = []
    for t, rr in by.items():
        cols = columns_of(t.lower() + "_dbc")
        fields, strcols, floats = LAYOUT[t]
        if len(cols) != fields:
            raise SystemExit("%s_dbc: %d columns, the DBC %d" % (t.lower(), len(cols), fields))
        dicts = []
        for r in sorted(rr, key=lambda r: r.our_id):
            d = {}
            for c, (name, ctype) in enumerate(cols):
                d[name] = r.texts[c] if c in strcols else sql_value(r.vals[c], ctype, c in floats)
            dicts.append(d)
        out.append((t.lower() + "_dbc", (cols[0][0],), dicts, "manastorm_dbc.py: S5.4's %s rows (s5_dbc_rows.tsv), CoA's records as "
                    "Ascension's client holds them, ids and references ours" % t))
    return out


def server_currency_file(ours, rows):
    """our realm's CurrencyTypes.dbc: the live file's records and strings unchanged, ours after them"""
    base = ours.server_file("CurrencyTypes")
    mine = sorted((r for r in rows if r.table == "CurrencyTypes"), key=lambda r: r.our_id)
    data = bytearray(base.data[:base.strings_at])
    struct.pack_into("<I", data, 4, base.count + len(mine))
    tail = b"".join(struct.pack("<4I", *r.vals) for r in mine)   # no text column: the string block stays the stock one
    return bytes(data[:20]) + base.data[20:base.strings_at] + tail + base.data[base.strings_at:base.strings_at + base.string_size]


# -------------------------------------------------------------------------------------------------------------------------------- check
def side_of(fault):
    """which side a fault breaks: the realm's rows (02_dbc.sql, the server file), the client's appendices, or both"""
    if fault.startswith(("archive:",)) or "a dependency the plan misses" in fault or "our client's table" in fault:
        return "client"
    if fault.startswith(("server file:",)) or "our realm" in fault or fault.split(".")[0] in {t for t, _, _ in WORLD_REFS}:
        return "realm"
    return "both"


def check(args):
    plan = Plan()
    faults, notes = [], []
    rows, f_ = build(plan, args.mutate)
    faults += f_
    ours = Ours()
    try:
        faults += check_rows(plan, rows, ours, args.mutate, notes)
        faults += check_refs(plan, rows, ours, args.mutate, notes)
        faults += check_world(plan, rows, ours)
        faults += check_files(plan, rows, args.mutate, notes)
        faults += check_source(rows, args.mutate)
        faults += check_layouts(ours)
        floats_report(rows, notes)
        if args.archive:
            faults += check_archive(rows, args.archive, args.mutate)
        if args.server:
            faults += check_server_file(ours, rows, args.server, args.mutate)
        for name, text in (("s5_dbc_refs.tsv", refs_text(rows)), ("s5_dbc_deps.tsv", deps_text(plan))):
            path = os.path.join(DATA, name)
            if args.write:
                if args.mutate:
                    raise SystemExit("refused: a mutation run writes nothing")
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
                print("wrote %s" % path)
            elif not os.path.exists(path) or open(path, encoding="utf-8").read() != text:
                faults.append("data/%s differs from what the rows give: run --write" % name)
    finally:
        ours.close()
    for n in notes:
        print("note:", n)
    sides = collections.Counter()
    for f in faults:
        sides[side_of(f)] += 1
        print("FAULT [%s]" % side_of(f), f)
    by = collections.Counter(r.table for r in rows)
    print("tables: " + ", ".join("%s %d" % (t, n) for t, n in sorted(by.items(), key=lambda x: -x[1])))
    print("realm side (02_dbc.sql, the server file): %s; client side (the appendices): %s" % (
        "PASS" if not (sides["realm"] + sides["both"]) else "FAIL (%d)" % (sides["realm"] + sides["both"]),
        "PASS" if not (sides["client"] + sides["both"]) else "FAIL (%d)" % (sides["client"] + sides["both"])))
    print("manastorm_dbc --check: %d rows, %d references, faults %d -> %s" % (len(rows), sum(len(r.refs) for r in rows), len(faults),
                                                                             "PASS" if not faults else "FAIL"))
    return 1 if faults else 0


def check_rows(plan, rows, ours, mutate, notes):
    faults = []
    deps = tsv("s5_dbc_deps.tsv") if os.path.exists(os.path.join(DATA, "s5_dbc_deps.tsv")) else []
    want = collections.Counter(r["dbc"] for r in plan.listed) + collections.Counter(r["dbc"] for r in deps)
    got = collections.Counter(r.table for r in rows)
    for t in sorted(set(want) | set(got)):
        if want[t] != got[t]:
            faults.append("%s: %d rows built, s5_dbc_rows.tsv and s5_dbc_deps.tsv list %d" % (t, got[t], want[t]))
    seen = collections.Counter((r.table, r.our_id) for r in rows)
    for (t, i), n in seen.items():
        if n > 1:
            faults.append("%s %d: built %d times" % (t, i, n))
    listed = {(r["dbc"], int(r["CoA's id"]), int(r["our id"])) for r in plan.listed + deps}
    for t, cid, oid in sorted(listed - {(r.table, r.coa_id, r.our_id) for r in rows}):
        faults.append("%s %d (ours %d): listed, not built" % (t, cid, oid))
    if mutate == "collision":
        r_ = next(r for r in rows if r.table == "SpellDuration" and "client" in r.read_by)
        r_.our_id = r_.vals[0] = 21   # a stock SpellDuration row (21: -1 ms, permanent)
        print("MUTATION: SpellDuration %d appended at 21, an id our tables hold" % r_.coa_id)
    if mutate == "server_collision":
        r_ = next(r for r in rows if r.table == "CurrencyTypes")
        r_.vals[1] = 43308   # Honor Points' item: our realm's CurrencyTypes index holds it
        print("MUTATION: CurrencyTypes %d names item 43308, which our realm's CurrencyTypes.dbc indexes" % r_.coa_id)
    for r in rows:
        # the id agrees with the asset plan's and every ledger's reservation
        mv = plan.moves.get((r.table, r.coa_id))
        if mv and mv[1] != r.our_id and r.table != "SpellDifficulty":
            faults.append("%s %d: our id %d, the asset plan (assets_dbc_collisions.tsv) says %d" % (r.table, r.coa_id, r.our_id, mv[1]))
        for ledger, v in plan.ledger.get((r.table, r.coa_id), []):
            if v != r.our_id:
                faults.append("%s %d: our id %d, pipeline/ledger/%s reserves %d" % (r.table, r.coa_id, r.our_id, ledger, v))
        if "client" in r.read_by and r.our_id in ours.client_ids(r.table):
            faults.append("%s %d: our client's table already holds id %d (an appendix row would replace it)" % (r.table, r.coa_id, r.our_id))
        if "realm" in r.read_by:
            if r.table in REALM_FILE:
                if r.vals[1] in ours.server_ids(r.table, 1):
                    faults.append("%s %d: our realm's store is indexed by item, and item %d is in its file" % (r.table, r.coa_id, r.vals[1]))
                if r.our_id in ours.server_ids(r.table):
                    faults.append("%s %d: id %d is in our realm's file" % (r.table, r.coa_id, r.our_id))
            elif ours.realm_has(r.table, r.our_id):
                faults.append("%s %d: our realm already holds id %d (server/dbc or %s_dbc)" % (r.table, r.coa_id, r.our_id, r.table.lower()))
    # CurrencyTypes' bits: the pack plan's and the realm's agree, and no other row of either side holds them
    for r in rows:
        if r.table == "CurrencyTypes":
            if plan.pack_bits.get(r.coa_id) != r.vals[3]:
                faults.append("CurrencyTypes %d: bit %d, assets_currency_bits.tsv says %s" % (r.coa_id, r.vals[3], plan.pack_bits.get(r.coa_id)))
            for side, d in (("client", mc.dbc("ours", "CurrencyTypes")), ("realm", ours.server_file("CurrencyTypes"))):
                if r.vals[3] in {d.u32(i, 3) for i in range(d.count)}:
                    faults.append("CurrencyTypes %d: bit %d is our %s's" % (r.coa_id, r.vals[3], side))
    moved = [r for r in rows if r.our_id != r.coa_id]
    notes.append("%d rows keep CoA's id, %d move (%s)" % (len(rows) - len(moved), len(moved), ", ".join(
        "%s %d" % (t, n) for t, n in sorted(collections.Counter(r.table for r in moved).items()))))
    return faults


def check_refs(plan, rows, ours, mutate, notes):
    """every reference resolves; no row of the set names a moved row's old id"""
    import manastorm_assets as ma   # the plan's own row comparison (strings by text), as its statuses were decided
    faults = []
    written_items = items_written()
    spells = {int(r["spell"]) for r in tsv("spell_append.tsv")}
    item_ids = [ref[3] for r in rows for ref in r.refs if ref[1] == "item"]
    live_items = ours.items(item_ids)
    overlap = {int(r["item"]): r["disposition"] for r in tsv("item_id_overlap.tsv")}
    moved_from = {(t, i): p for (t, i), (st, p) in plan.moves.items() if p != i}
    moved_from.update({(t, i): o for (t, i), o in plan.set_ids.items() if o != i})
    kinds = collections.Counter()
    for r in rows:
        for ref in r.refs:
            col, target, coa_v, v, _ = ref
            where = "%s %d column %d" % (r.table, r.our_id, col)
            if target == "item":
                if v in written_items:
                    how = "set: item_template row of apply/05_templates.sql"
                elif v in live_items and v not in overlap:
                    how = "ours: item_template"
                elif v in live_items:
                    faults.append("%s: item %d is ours and another item than CoA's (item_id_overlap.tsv: %s)" % (where, v, overlap[v][:60]))
                    how = "FAULT: another item"
                else:
                    faults.append("%s: item %d is neither in our item_template nor written by apply/05_templates.sql" % (where, v))
                    how = "DANGLING"
            elif target == "FootstepTerrainLookup":
                # a key, not a row id: the rows of that CreatureFootstepID, Ascension's against ours (SoundInterface2Footsteps.cpp:32-50)
                a_, b_ = footstep_rows("coa", v), footstep_rows("ours", v)
                if a_ == b_:
                    how = "ours: FootstepTerrainLookup's %d rows of footstep %d, Ascension's" % (len(a_), v) if a_ else \
                        "absent: footstep %d has no FootstepTerrainLookup row in Ascension's client either (no sound, as Ascension)" % v
                else:
                    faults.append("%s: footstep %d's FootstepTerrainLookup rows differ from Ascension's (%d ours, %d Ascension's)" % (
                        where, v, len(b_), len(a_)))
                    how = "FAULT: footstep rows differ"
            elif target == "Spell":
                if v in spells:
                    how = "planned: spell_append.tsv (step 3, spell_dbc and our Spell.dbc appendix)"
                elif v in ours.server_ids("Spell"):
                    how = "ours: Spell"
                else:
                    faults.append("%s: spell %d is neither appended (spell_append.tsv) nor ours" % (where, v))
                    how = "DANGLING"
            else:
                expect = target_id(plan, target, coa_v)
                if v != expect:
                    faults.append("%s: names %s %d, its row is %s's id %d" % (where, target, v, "the set" if (target, coa_v) in plan.set_ids
                                                                                 else "the plan", expect))
                if (target, coa_v) in plan.set_ids:
                    how = "set: %s %d" % (target, v)
                elif (target, coa_v) in plan.moves and not plan.moves[(target, coa_v)][0].startswith(("same", "kept-ours")):
                    st, p = plan.moves[(target, coa_v)]
                    how = "planned: %s %d as %d (assets_dbc_collisions.tsv %s)" % (target, coa_v, p, st.split(" (")[0])
                    if target in PACK_BUILT:
                        how += ", in manastorm-tables.MPQ (manastorm_pack.py)"
                    else:
                        # main's S5 decision 2026-11-09: the S5.4 client rows ship whole; a row the plan places elsewhere and nothing builds
                        faults.append("%s: names %s %d, a row the asset plan places (as %d) and nothing in S5.4 builds" % (
                            where, target, coa_v, p))
                elif v in ours.client_ids(target):
                    st = plan.moves.get((target, coa_v), ("",))[0]
                    how = "ours: %s %d (%s)" % (target, v, "the plan: " + st.split(" (")[0] if st else "the walk did not name it; ours holds it")
                    if not st:
                        o, c = ours.client_row(target, v), mc.dbc("coa", target)
                        ci = c.row(coa_v) if c else None
                        if o and ci is not None and c.fields == o[0].fields:
                            cols = ma.string_columns(c) & ma.string_columns(o[0])
                            if ma.decoded(c, ci, cols)[1:] != ma.decoded(o[0], o[1], cols)[1:]:
                                how += ", its row differs from Ascension's"
                else:
                    c = mc.dbc("coa", target)
                    if target in NULL_CHECKED and (c is None or c.row(coa_v) is None):
                        # Ascension's own client has no such row either: the reference dangles there too, and our client reads it as
                        # Ascension's does (its reader null-checks, NULL_CHECKED)
                        how = "absent: in Ascension's client too, read as Ascension reads it (no row)"
                    elif c is None or c.row(coa_v) is None:
                        faults.append("%s: %s %d is in no table of ours, nor Ascension's, nor the set, nor the asset plan" % (where, target, v))
                        how = "DANGLING"
                    else:
                        faults.append("%s: %s %d, a row of Ascension's, is in no table of ours, not in the set and not in the asset plan "
                                      "(a dependency the plan misses)" % (where, target, v))
                        how = "MISSING: Ascension's row, not in the asset plan"
                if v == coa_v and (target, coa_v) in moved_from:
                    faults.append("%s: still names %s %d, which moves to %d" % (where, target, v, moved_from[(target, coa_v)]))
                if (r.table, col) in REALM_REFS and "realm" in r.read_by and not (how.startswith("set") or ours.realm_has(target, v)):
                    faults.append("%s: our realm reads %s %d and holds no such row" % (where, target, v))
            ref[4] = how
            kinds[how.split(":")[0] + (" (its row differs from Ascension's)" if "differs" in how else "")] += 1  # noqa: E501
    notes.append("references: " + ", ".join("%s %d" % kv for kv in sorted(kinds.items())))
    return faults


# tables whose planned rows manastorm_pack.py builds itself (its LAYOUT), in the same archive
PACK_BUILT = {"CurrencyCategory"}


def footstep_rows(chain, key):
    """FootstepTerrainLookup's rows of one CreatureFootstepID, as (terrain sound, sound, splash sound), from a client's merged table"""
    if chain == "coa":
        tabs = [mc.dbc("coa", "FootstepTerrainLookup")]
    else:
        tabs = [mc.dbc("ours", "FootstepTerrainLookup")] + [d for _, _, d in mc.ours_appendices("FootstepTerrainLookup")]
    return sorted(tuple(d.u32(i, c) for c in (2, 3, 4)) for d in tabs if d for i in range(d.count) if d.u32(i, 1) == key)


def items_written():
    """the item_template entries apply/05_templates.sql writes"""
    out = set()
    for t, cols, vals in world_rows():
        if t == "item_template":
            out.add(int(vals[cols.index("entry")]))
    return out


def world_rows():
    """(table, columns, values) of every row the S5 world migrations (server/sql/manastorm/apply) write, ours (02_dbc.sql) left out"""
    import manastorm_s5_driver as drv
    out = []
    for fn in sorted(os.listdir(MIG_APPLY)):
        if not fn.endswith(".sql") or fn.startswith("02_dbc"):
            continue
        text = open(os.path.join(MIG_APPLY, fn), encoding="utf-8").read()
        for m in re.finditer(r"INSERT INTO `(\w+)` \(([^)]*)\) VALUES\n(.*?);\n", text, re.S):
            cols = re.findall(r"`(\w+)`", m.group(2))
            for ln in m.group(3).split("\n"):
                out.append((m.group(1), cols, drv.sql_strings(ln)))
    return out


WORLD_REFS = [("creature_template_model", "CreatureDisplayID", "CreatureDisplayInfo"), ("creature_model_info", "DisplayID", "CreatureDisplayInfo"),
              ("gameobject_template", "displayId", "GameObjectDisplayInfo"), ("npc_vendor", "ExtendedCost", "ItemExtendedCost"),
              ("game_event_npc_vendor", "ExtendedCost", "ItemExtendedCost"), ("instance_template", "map", "Map"), ("creature", "map", "Map"),
              ("gameobject", "map", "Map"), ("game_tele", "map", "Map"), ("game_graveyard", "Map", "Map")]


def check_world(plan, rows, ours):
    """every display, map and cost the S5 world migrations name is a row of the set (under our id) or of our realm"""
    faults = []
    mine = {(r.table, r.our_id) for r in rows if "realm" in r.read_by}
    old = {(r.table, r.coa_id): r.our_id for r in rows if r.coa_id != r.our_id}
    n = collections.Counter()
    for t, cols, vals in world_rows():
        for wt, col, dbc in WORLD_REFS:
            if t != wt or col not in cols:
                continue
            v = vals[cols.index(col)]
            if v in (None, "", "0"):
                continue
            v = int(v)
            if (dbc, v) in mine:
                n["set"] += 1
                continue
            if (dbc, v) in old:
                faults.append("%s.%s %d: CoA's id of %s %d, which S5.4 moves to %d" % (t, col, v, dbc, v, old[(dbc, v)]))
                continue
            if ours.realm_has(dbc, v):
                n["ours"] += 1
                continue
            faults.append("%s.%s %d: our realm has no %s %d and S5.4 does not add it" % (t, col, v, dbc, v))
    print("world migrations' references: %d to S5.4's rows, %d to our realm's" % (n["set"], n["ours"]))
    # what our client reads of the same rows (WORLD_CLIENT_REFS): a row of the set or of our client's table, under our id
    client_set = {(r.table, r.our_id) for r in rows if "client" in r.read_by}
    ours_c, m = OursClient(), collections.Counter()
    for t, cols, vals in world_rows():
        for wt, col, dbc in WORLD_CLIENT_REFS:
            if t != wt or col not in cols or vals[cols.index(col)] in (None, "", "0"):
                continue
            v = int(vals[cols.index(col)])
            if (dbc, v) in client_set:
                m["set"] += 1
            elif v in ours_c.ids(dbc):
                m["ours"] += 1
            else:
                faults.append("%s.%s %d: our client has no %s %d and S5.4 does not add it" % (t, col, v, dbc, v))
    print("world migrations' client reads: %d to S5.4's rows, %d to our client's" % (m["set"], m["ours"]))
    # an item's two halves agree: our client's Item.dbc row (the set's) and the realm's item_template row (05)
    items = {r.our_id: r for r in rows if r.table == "Item"}
    agree = 0
    for t, cols, vals in world_rows():
        if t != "item_template":
            continue
        e = int(vals[cols.index("entry")])
        it = items.get(e)
        if it is None:
            continue
        diff = []
        for c, name in ITEM_FIELDS:
            want = struct.unpack("<i", struct.pack("<I", it.vals[c]))[0]
            if name in cols and int(vals[cols.index(name)] or 0) != want:
                diff.append("%s %s (realm) %d (client)" % (name, vals[cols.index(name)], want))
        if diff:
            faults.append("item %d: its Item.dbc row and its item_template row differ: %s" % (e, "; ".join(diff)))
        else:
            agree += 1
    print("items: %d Item.dbc rows agree with their item_template rows" % agree)
    return faults


def check_files(plan, rows, mutate, notes):
    """every file a row names is one our client will find: in its chain (the plan's "already in our client" or "ours kept"), packed at
    its path by the plan (assets_files.tsv: a manastorm-* archive "at the same path"), or a file the plan moves under a Manastorm path
    and the row names it there (relocate_paths). A display's texture variations are read beside its model (the walk's rule), so a moved
    model takes them along: each must be a planned file there."""
    import manastorm_formats as fmt
    faults, kinds = [], collections.Counter()
    ours = mc.chain("ours")
    models, model_moved = {}, {}
    for r in rows:
        if r.table == "CreatureModelData":
            models[r.our_id] = r.texts[2]
            model_moved[r.our_id] = bool(getattr(r, "moved_paths", None))
    missing = {r["reference"].lower() for r in tsv("assets_missing.tsv") if r["kind"] == "file"}
    unreached = []

    def resolve(path, where, kept_model=False):
        low = path.lower()
        if low in plan.reloc and kept_model and ours.find(path):
            # a texture variation is read beside its model (CCreatureDisplayInfo's path rule, the walk's): where the plan keeps the model
            # ours, the variation beside it is ours too, the one our model was made with; the plan's moved copy is reached by nothing
            unreached.append(plan.reloc[low])
            return "ours: beside a model the plan keeps ours (its moved copy unreached)"
        if low in plan.reloc:
            faults.append("%s: names %s, a file the plan moves to %s, under its old path" % (where, path, plan.reloc[low]))
            return "FAULT"
        if low in plan.reloc_new:
            return "planned: moved under a Manastorm path"
        goes = plan.files.get(low, "")
        if goes.startswith("Data/Atherion/manastorm-") and "at the same path" in goes:
            return "planned: " + goes.split(",")[0]
        if ours.find(path):
            return "ours"
        if low in missing:
            return "absent: in Ascension's client too (assets_missing.tsv), read as Ascension reads it"
        faults.append("%s: names %s, which neither our client nor the asset plan has" % (where, path))
        return "MISSING"
    for r in rows:
        if mutate == "path" and r.table == "CreatureModelData" and getattr(r, "moved_paths", None) and not kinds.get("mutated"):
            c, old, _ = r.moved_paths[0]
            r.texts[c] = old
            kinds["mutated"] = 1
            print("MUTATION: CreatureModelData %d keeps its model's old path %s" % (r.our_id, old))
        for (t, c), kind in PATHS.items():
            if t != r.table or not r.texts.get(c):
                continue
            path = fmt.model_path(r.texts[c]) if kind == "model" else r.texts[c]
            kinds[resolve(path, "%s %d column %d" % (t, r.our_id, c)).split(":")[0]] += 1
            if t == "LoadingScreens" and r.vals[3]:
                wide = re.sub(r"(?i)\.blp$", "Wide.blp", r.texts[c])
                kinds[resolve(wide, "%s %d (its wide screen)" % (t, r.our_id)).split(":")[0]] += 1
        for c, new_path in getattr(r, "renamed", []):
            kinds[resolve(new_path, "%s %d column %d (renamed)" % (r.table, r.our_id, c)).split(":")[0]] += 1
        if r.table == "CreatureDisplayInfoExtra" and r.texts.get(20) and not getattr(r, "renamed", None):
            kinds[resolve("Textures\\BakedNpcTextures\\" + r.texts[20], "CreatureDisplayInfoExtra %d's baked texture" % r.our_id).split(":")[0]] += 1
        if r.table == "ItemDisplayInfo":
            for c in (5, 6):
                if r.texts.get(c):
                    # the icon is read as Interface\\Icons\\<name>.blp (a name given with .tga is read as its .blp, the loader's rule)
                    name = re.sub(r"(?i)\.(tga|blp)$", "", r.texts[c])
                    kinds[resolve("Interface\\Icons\\%s.blp" % name, "ItemDisplayInfo %d icon %d" % (r.our_id, c - 4)).split(":")[0]] += 1
        if r.table == "SoundEntries":
            d = r.texts.get(23, "")
            for c in range(3, 13):
                if r.texts.get(c):
                    kinds[resolve((d + "\\" if d else "") + r.texts[c], "SoundEntries %d file %d" % (r.our_id, c - 2)).split(":")[0]] += 1
        if r.table == "CreatureDisplayInfo" and r.vals[1] in models:
            d = fmt.model_path(models[r.vals[1]]).rsplit("\\", 1)[0]
            for c in (6, 7, 8):
                if r.texts.get(c):
                    kinds[resolve("%s\\%s.blp" % (d, r.texts[c]), "CreatureDisplayInfo %d texture variation %d" % (r.our_id, c - 5),
                                  kept_model=not model_moved.get(r.vals[1])).split(":")[0]] += 1
    kinds.pop("mutated", None)
    moved = sum(len(getattr(r, "moved_paths", [])) for r in rows)
    notes.append("files the rows name: %s; %d path strings rewritten to the plan's Manastorm paths" % (
        ", ".join("%s %d" % kv for kv in sorted(kinds.items())), moved))
    for new in sorted(set(unreached)):
        src = next(k for k, v in plan.reloc.items() if v.lower() == new.lower())
        users = [u for u in plan.needers.get(src, ()) if u in plan.reloc]
        if users:
            notes.append("%s: the plan's moved copy of a variation our kept model reads at its old path; it serves %s, which the plan moves "
                         "and rewrites to it" % (new, ", ".join(sorted(users))))
        else:
            faults.append("%s: the plan moves a texture variation whose display's model it keeps ours, and no moved file names the moved copy "
                          "(drop it from the relocation, or move the model with it)" % new)
    return faults


def check_source(rows, mutate):
    """CoA's server DBC and Ascension's client agree on every row (text by text)"""
    faults = []
    for t in sorted({r.table for r in rows}):
        c, s = mc.dbc("coa", t), coa_server_dbc(t)
        if s is None:
            if t not in DEP_TABLES:   # a client-only table: Ascension's client is the only source
                faults.append("%s: CoA's server has no such DBC" % t)
            continue
        if s.fields != c.fields:
            faults.append("%s: CoA's server DBC has %d fields, Ascension's client %d" % (t, s.fields, c.fields))
            continue
        strcols = set(LAYOUT[t][1])
        for r in rows:
            if r.table != t:
                continue
            ci, si = c.row(r.coa_id), s.row(r.coa_id)
            if si is None:
                faults.append("%s %d: not in CoA's server DBC" % (t, r.coa_id))
                continue
            for k in range(c.fields):
                a = c.str(ci, k) if k in strcols else c.u32(ci, k)
                b = s.str(si, k) if k in strcols else s.u32(si, k)
                if mutate == "source" and r is rows[0] and k == 1:
                    b = b + 1 if isinstance(b, int) else b + "x"
                    print("MUTATION: CoA's server DBC's %s %d column 1 read as %r" % (t, r.coa_id, b))
                if a != b:
                    faults.append("%s %d column %d: Ascension's client %r, CoA's server %r" % (t, r.coa_id, k, a, b))
    return faults


def check_layouts(ours):
    """our layout's field counts are our client's, our realm's (file and *_dbc table) and AzerothCore's format's; our text and float
    columns are the *_dbc table's"""
    faults = []
    fmts = dbc_formats()
    for t, (fields, strcols, floats) in LAYOUT.items():
        if t in DEP_TABLES and t not in DEP_REALM:   # client-only: our client's record alone
            o = mc.dbc("ours", t)
            if o is None or o.fields != fields:
                faults.append("%s: our client's table has %s fields, our layout %d" % (t, o.fields if o else "no", fields))
            continue
        o = mc.dbc("ours", t)
        s = ours.server_file(t)
        f = fmts.get(FMT_NAME[t], "")
        for side, n in (("our client's", o.fields if o else None), ("our realm's file", s.fields if s else None), ("AzerothCore's format", len(f))):
            if n != fields:
                faults.append("%s: %s has %s fields, our layout %d" % (t, side, n, fields))
        cols = ours.db.query("SELECT ordinal_position - 1, data_type FROM information_schema.columns WHERE table_schema = '%s' AND table_name = "
                             "'%s_dbc' ORDER BY ordinal_position" % (ours.db.schema, t.lower()), ours.db.schema)
        if len(cols) != fields:
            faults.append("%s_dbc: %d columns, our layout %d" % (t.lower(), len(cols), fields))
        s_ = {int(a) for a, d in cols if d in ("varchar", "text", "char", "mediumtext")}
        f_ = {int(a) for a, d in cols if d in ("float", "double")}
        if s_ != set(strcols) or f_ != set(floats):
            faults.append("%s: the *_dbc table's text columns %s and floats %s, our layout's %s and %s" % (t, sorted(s_), sorted(f_), strcols, floats))
    return faults


def floats_report(rows, notes):
    fmts = dbc_formats()
    n, changed, by = 0, 0, collections.Counter()
    for r in rows:
        if "realm" not in r.read_by or r.table in REALM_FILE:
            continue
        f = fmts[FMT_NAME[r.table]]
        for c in LAYOUT[r.table][2]:
            if f[c] == "f":
                n += 1
                if not mysql_float_roundtrip(r.vals[c]):
                    changed += 1
                    by[r.table] += 1
    notes.append("realm-read floats through *_dbc tables: %d, of which %d come back rounded to six significant digits (%s): AzerothCore's "
                 "DBCDatabaseLoader reads MySQL's FLOAT text (MEASURED on the live realm: CreatureModelData 3193 CollisionWidth "
                 "0.6111111044883728 reads 0.611111); the client's appendix keeps every bit" % (
                     n, changed, ", ".join("%s %d" % kv for kv in sorted(by.items())) or "none"))


def check_archive(rows, folder, mutate=None):
    """the merged client table, as our client builds it with the archive in its chain, holds every row once with its bytes, and every row
    it held before unchanged"""
    faults = []
    arch = os.path.join(folder, "manastorm-tables.MPQ")
    if not os.path.exists(arch):
        return ["%s: no such archive (manastorm_pack.py tables %s)" % (arch, folder)]
    built = collections.defaultdict(list)
    for r in rows:
        if "client" in r.read_by:
            built[r.table].append(r)
    before = {t: merged(mc.chain("ours"), t) for t in built}
    os.environ["ATHERION_EXTRA_ARCHIVES"] = os.path.abspath(folder)
    after_chain = mc.Chain("ours+manastorm", mc.ours_order(), mc.OURS)
    for t, rr in sorted(built.items()):
        after = merged(after_chain, t)
        n_app = 0
        for r in rr:
            got = after.get(r.our_id)
            if got is None:
                faults.append("archive: %s %d not in the merged table" % (t, r.our_id))
                continue
            want = (tuple(r.vals[c] if c not in r.texts else r.texts[c] for c in range(LAYOUT[t][0])))
            if mutate == "archive" and r is rr[0]:
                want = want[:1] + (want[1] ^ 1,) + want[2:] if isinstance(want[1], int) else want[:1] + (want[1] + "x",) + want[2:]
                print("MUTATION: archive: %s %d expected with column 1 changed" % (t, r.our_id))
            if got[0] != want:
                faults.append("archive: %s %d differs from the built row" % (t, r.our_id))
            if got[1] != 1:
                faults.append("archive: %s %d held by %d rows of the merged table's sources" % (t, r.our_id, got[1]))
            n_app += 1
        for rid, (vals, _) in before[t].items():
            if after.get(rid, (None,))[0] != vals:
                faults.append("archive: %s %d, a row of ours, changed" % (t, rid))
        extra = set(after) - set(before[t]) - {r.our_id for r in rr}
        for rid in sorted(extra):
            faults.append("archive: %s %d appeared, not a row of the set" % (t, rid))
        print("archive: %s %d rows read back, %d of ours unchanged" % (t, n_app, len(before[t])))
    after_chain.close()
    del os.environ["ATHERION_EXTRA_ARCHIVES"]
    return faults


def merged(chain, table):
    """id -> (decoded values, how many sources hold it) of a client table as WowClientDB builds it: the base, then appendices 1..16"""
    out, count = {}, collections.Counter()
    strcols = set(LAYOUT[table][1])
    data = chain.read("DBFilesClient\\%s.dbc" % table)
    tabs = [mc.Dbc(data, table)] if data else []
    for suffix in [""] + [".%d" % n for n in range(2, 17)]:
        d = chain.read("DBFilesClient\\Atherion\\%s%s.dbc" % (table, suffix))
        if d:
            tabs.append(mc.Dbc(d, table))
    for d in tabs:
        for i in range(d.count):
            rid = d.u32(i, 0)
            out[rid] = tuple(d.str(i, c) if c in strcols else d.u32(i, c) for c in range(d.fields))
            count[rid] += 1
    return {k: (v, count[k]) for k, v in out.items()}


def check_server_file(ours, rows, folder, mutate=None):
    faults = []
    p = os.path.join(folder, "dbc", "CurrencyTypes.dbc")
    if not os.path.exists(p):
        return ["%s: no such file (manastorm_dbc.py server %s)" % (p, folder)]
    got = open(p, "rb").read()
    if mutate == "server_file":
        got = got[:24] + bytes([got[24] ^ 1]) + got[25:]
        print("MUTATION: server file: a byte of the first stock record changed")
    base = ours.server_file("CurrencyTypes")
    d = mc.Dbc(got, "CurrencyTypes")
    if (d.fields, d.record_size) != (base.fields, base.record_size):
        faults.append("server file: its layout differs from the live file's")
    if got[20:20 + base.count * base.record_size] != base.data[20:base.strings_at]:
        faults.append("server file: the live file's records are not unchanged at its start")
    if got[d.strings_at:] != base.data[base.strings_at:]:
        faults.append("server file: the live file's string block is not unchanged")
    mine = sorted((r for r in rows if r.table == "CurrencyTypes"), key=lambda r: r.our_id)
    if d.count != base.count + len(mine):
        faults.append("server file: %d records, the live file's %d and ours %d" % (d.count, base.count, len(mine)))
    for k, r in enumerate(mine):
        i = base.count + k
        if i >= d.count or [d.u32(i, c) for c in range(4)] != r.vals:
            faults.append("server file: CurrencyTypes %d not after the stock records as built" % r.our_id)
    print("server file: %d stock records and the string block byte for byte, %d appended" % (base.count, len(mine)))
    return faults


def deps_text(plan):
    """data/s5_dbc_deps.tsv: the rows S5.4 adds because one of its rows names them (main's S5 decision 2026-11-09)"""
    out = ["\t".join(["dbc", "CoA's id", "our id", "read by", "why"]) + "\n"]
    for t, cid, oid, why, read_by in sorted(plan.deps):
        out.append("\t".join([t, str(cid), str(oid), read_by, why]) + "\n")
    return "".join(out)


def refs_text(rows):
    """data/s5_dbc_refs.tsv: every reference of every row and how it resolves (nothing left unlisted)"""
    head = ["dbc", "our id", "column", "names", "CoA's value", "our value", "resolves to"]
    out = ["\t".join(head) + "\n"]
    for r in sorted(rows, key=lambda r: (r.table, r.our_id)):
        for col, target, coa_v, v, how in r.refs:
            out.append("\t".join([r.table, str(r.our_id), str(col), target, str(coa_v), str(v), how]) + "\n")
    return "".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["server"])
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write", action="store_true", help="with --check: write data/s5_dbc_refs.tsv")
    ap.add_argument("--archive")
    ap.add_argument("--server")
    ap.add_argument("--mutate", choices=["missing", "collision", "server_collision", "dangling", "moved", "count", "source", "archive", "server_file",
                                         "path", "dep", "open", "item_display", "item_field"])
    a = ap.parse_args()
    if a.check:
        return check(a)
    if a.command == "server" and a.folder:
        rows, faults = build(Plan())
        if faults:
            raise SystemExit("; ".join(faults))
        ours = Ours(with_realm=False)
        out = os.path.join(a.folder, "dbc", "CurrencyTypes.dbc")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        live = os.path.normcase(os.path.abspath(str(ours.lc.OUR_DBC)))
        if os.path.normcase(os.path.abspath(os.path.dirname(out))) == live:
            raise SystemExit("refused: that is the live server's dbc folder")
        with open(out, "wb") as f:
            f.write(server_currency_file(ours, rows))
        print("%s: %d bytes" % (out, os.path.getsize(out)))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())

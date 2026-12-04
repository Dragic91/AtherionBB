"""The realm's races for AzerothCore: every retail playable race, with every retail race/class pair of our classes.

  python tools/realm_races.py            writes out/sql/world_atherion_races.sql (idempotent: run it again any time)

Retail's ChrRaces names the races (PlayableRaceBit 0..31, the neutral Pandaren 24 left out: a character picks a
side) and CharBaseInfo their classes; ours are Warrior, Paladin, Hunter, Rogue, Priest, Death Knight, Shaman, Mage,
Warlock and Druid. For each race the SQL gives the server:

  chrraces_dbc          the race (3.3.5's ChrRaces row of the race it is drawn as, renamed and re-sided: its faction
                        template, Alliance / Horde, Common / Orcish -- the server's team comes from the language)
  player_race_stats     its stat modifiers (the drawn-as race's)
  playercreateinfo      where each of its classes starts: its side's (Human's or Orc's) start; Death Knights in
                        Acherus
  playercreateinfo_action  the class's first action bar, from a race that has the class
  charstartoutfit_dbc   the class's first clothes and weapons, from a race that has the class (same sex)

The 3.3.5 races get the class pairs retail added (Human Hunter, Dwarf Shaman, ...) the same way. Skills, spells and
reputations come from the server's widened race masks (RaceMgr::ExpandRaceMask): a new race has its side's
languages and reputations and every class skill; 3.3.5's racial abilities stay with their races. Until the
character renderer draws retail bodies in the world, a new race is drawn there as its drawn-as race.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dbc  # noqa: E402
import paths  # noqa: E402
import retail_db2  # noqa: E402

import subprocess  # noqa: E402
import forever_db2  # noqa: E402

# Bronzebeard (D-046): Warcraft Reborn's nine classes; classic races keep the realm's own pairs (A04)
OUR_CLASSES = [1, 2, 3, 4, 5, 7, 8, 9, 11]
# retail races whose ids are Ascension NPC races in our ChrRaces.dbc live at these realm ids (RaceMgr::RealmRaces)
REALM_ID = {34: 47, 35: 48, 36: 49, 37: 50, 52: 59}
FOREVER_RACES = (95, 96)  # Skyborne, from Forever's own tables
ALLIANCE, HORDE = 0, 1
# 3.3.5's race each retail race is drawn as on the server (display ids, sounds, stats) and its side's start race
DRAWN_AS = {
    9: 9,     # Goblin: 3.3.5 has goblin bodies
    22: 1,    # Worgen
    25: 1,    # Pandaren (Alliance)
    26: 2,    # Pandaren (Horde)
    27: 10,   # Nightborne
    28: 6,    # Highmountain Tauren
    29: 10,   # Void Elf
    30: 11,   # Lightforged Draenei
    31: 8,    # Zandalari Troll
    32: 1,    # Kul Tiran
    34: 3,    # Dark Iron Dwarf
    35: 7,    # Vulpera
    36: 2,    # Mag'har Orc
    37: 7,    # Mechagnome
    52: 4,    # Dracthyr (Alliance): the visage
    70: 10,   # Dracthyr (Horde)
    84: 3,    # Earthen (Horde)
    85: 3,    # Earthen (Alliance)
    86: 4,    # Haranir (Alliance)
    91: 8,    # Haranir (Horde)
    95: 10,   # Skyborne, High Order (Alliance)
    96: 10,   # Skyborne, Windshaper (Horde)
}
# 3.3.5's player faction templates; a retail race whose own is not among them takes its side's
FACTION_TEMPLATES = {1, 2, 3, 4, 5, 6, 115, 116, 1610, 1629}
CHRRACES_FIELDS = 69
OUT = os.environ.get("BB_RACES_SQL", "E:/Bronzebeard/wt/core-retail/data/sql/updates/pending_db_world/"
                     "zzzzz_rev_20261204_01_bb_retail_races.sql")
SERVER_DBC = os.environ.get("BB_SERVER_DBC", "D:/atherion-work/server-dbc")


def query(text):
    """Rows of a bb_world query, through the realm's own bb_mysql in WSL (no credentials in this process)."""
    cmd = "source /mnt/e/Bronzebeard/repo/server/scripts/common.sh >/dev/null 2>&1; bb_mysql \"$DB_WORLD\" -e \"$Q\""
    out = subprocess.run(["wsl.exe", "-e", "bash", "-lc", cmd], input=None, capture_output=True, text=True,
                         env=dict(os.environ, Q=text, WSLENV="Q/u"))
    if out.returncode:
        raise RuntimeError(out.stderr)
    return [line.split("\t") for line in out.stdout.splitlines() if line]


def sql(value):
    if isinstance(value, str):
        return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def insert(table, columns, rows):
    if not rows:
        return ""
    lines = ["INSERT INTO `%s` (%s) VALUES" % (table, ", ".join("`%s`" % c for c in columns))]
    lines.append(",\n".join("(" + ", ".join(sql(v) for v in row) + ")" for row in rows) + ";")
    return "\n".join(lines) + "\n"


def chrraces_row(d, index):
    """A 3.3.5 ChrRaces record as the chrraces_dbc table's columns: numbers and strings by field."""
    strings = {6, 11, 65, 66, 67} | set(range(14, 31)) | set(range(31, 48)) | set(range(48, 65))
    masks = {30, 47, 64}
    row = []
    for col in range(CHRRACES_FIELDS):
        if col in strings and col not in masks:
            row.append(d.str(index, col))
        else:
            row.append(d.u32(index, col))
    return row


def main():
    tables = retail_db2.Tables()
    races = {}
    for r in tables["ChrRaces"]:
        if 0 <= r["PlayableRaceBit"] < 32 and r["ID"] != 24:
            races[r["ID"]] = r
    classes = {}
    for b in tables["CharBaseInfo"]:
        if b["RaceID"] in races and b["ClassID"] in OUR_CLASSES:
            classes.setdefault(b["RaceID"], set()).add(b["ClassID"])
    forever_races = forever_db2.table("ChrRaces")
    for race in FOREVER_RACES:
        races[race] = forever_races[race]
    for b in forever_db2.table("CharBaseInfo").values():
        if b["RaceID"] in FOREVER_RACES and b["ClassID"] in OUR_CLASSES:
            classes.setdefault(b["RaceID"], set()).add(b["ClassID"])

    server_dbc = SERVER_DBC
    chr_races = dbc.Dbc.load(os.path.join(server_dbc, "ChrRaces.dbc"))
    chr_index = chr_races.index()
    outfits = dbc.Dbc.load(os.path.join(server_dbc, "CharStartOutfit.dbc"))

    num = lambda v: float(v) if "." in v else int(v)  # noqa: E731
    chr_columns = [c[0] for c in query("SHOW COLUMNS FROM chrraces_dbc")]
    create = {}
    for r in query("SELECT race, class, map, zone, position_x, position_y, position_z, orientation FROM playercreateinfo"):
        r = [num(v) for v in r]
        create[(r[0], r[1])] = r
    actions = {}
    for r in query("SELECT race, class, button, action, type FROM playercreateinfo_action"):
        r = [num(v) for v in r]
        actions.setdefault((r[0], r[1]), []).append(r)
    stats = {}
    for r in query("SELECT Race, Strength, Agility, Stamina, Intellect, Spirit FROM player_race_stats"):
        r = [num(v) for v in r]
        stats[r[0]] = r
    outfit_columns = [c[0] for c in query("SHOW COLUMNS FROM charstartoutfit_dbc")]

    # 3.3.5's start outfits by (race, class, sex), raw fields: ID, race/class/sex/outfit bytes, 24 items, 24 displays,
    # 24 inventory types
    outfit = {}
    max_outfit_id = 0
    for i in range(outfits.count):
        raw = outfits.row(i)
        oid = struct.unpack_from("<I", raw, 0)[0]
        race, klass, sex, outfit_id = raw[4], raw[5], raw[6], raw[7]
        items = struct.unpack_from("<24i", raw, 8)
        displays = struct.unpack_from("<24i", raw, 8 + 96)
        inv = struct.unpack_from("<24i", raw, 8 + 192)
        outfit[(race, klass, sex)] = (outfit_id, items, displays, inv)
        max_outfit_id = max(max_outfit_id, oid)

    def side(race):
        return ALLIANCE if races[race]["Alliance"] == 0 else HORDE

    def donor(table, race, klass):
        """A race whose `table` entry for `klass` this race takes: its own, its drawn-as race's, its side's, any."""
        first = [race, DRAWN_AS.get(race, race)]
        same_side = [r for r in sorted(races) if r <= 11 and side(r) == side(race)]
        others = [r for r in sorted(races) if r <= 11]
        for r in first + same_side + others:
            if (r, klass) in table:
                return r
        return None

    out = ["-- Generated by tools/retail-pipeline/tools/realm_races.py from retail %s's and Forever's ChrRaces and"
           " CharBaseInfo (D-046); do not edit." % tables.build["version"], ""]
    new_races = sorted(r for r in races if r not in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11))

    # chrraces_dbc: the new races
    chr_rows = []
    for race in new_races:
        r = races[race]
        base = chrraces_row(chr_races, chr_index[DRAWN_AS[race]])
        row = list(base)
        row[0] = REALM_ID.get(race, race)
        row[1] = 12                                              # playable, as 3.3.5's own
        faction = r["FactionID"] if r["FactionID"] in FACTION_TEMPLATES else (1 if side(race) == ALLIANCE else 2)
        row[2] = faction
        row[6] = r["ClientPrefix"]
        row[7] = 7 if side(race) == ALLIANCE else 1              # Common / Orcish: the server's team
        row[11] = r["ClientFileString"]
        row[12] = 0                                              # no 3.3.5 intro cinematic
        row[13] = side(race)
        for start, key in ((14, "Name_lang"), (31, "Name_female_lang" if r["Name_female_lang"] else "Name_lang"), (48, "Name_lang")):
            for k in range(16):
                row[start + k] = r[key] if k in (0, 1) else ""
            row[start + 16] = 0xFF01FE
        row[68] = 0                                              # Bronzebeard accounts are expansion 0 (A10)
        chr_rows.append(row)
    out.append("DELETE FROM `chrraces_dbc` WHERE `ID` IN (%s);" % ", ".join(str(REALM_ID.get(r, r)) for r in new_races))
    out.append(insert("chrraces_dbc", chr_columns, chr_rows))

    # player_race_stats
    stat_rows = [[REALM_ID.get(race, race)] + list(stats[DRAWN_AS[race]][1:]) for race in new_races if DRAWN_AS[race] in stats]
    out.append("DELETE FROM `player_race_stats` WHERE `Race` IN (%s);" % ", ".join(str(r[0]) for r in stat_rows))
    out.append(insert("player_race_stats", ["Race", "Strength", "Agility", "Stamina", "Intellect", "Spirit"], stat_rows))

    # playercreateinfo / actions / outfits for every pair the realm lacks
    create_rows, action_rows, outfit_rows = [], [], []
    pairs = []
    next_outfit = max_outfit_id + 1
    for race in new_races:
        realm = REALM_ID.get(race, race)
        for klass in sorted(classes.get(race, ())):
            if (realm, klass) in create:
                continue
            pairs.append((realm, klass))
            start_race = 1 if side(race) == ALLIANCE else 2
            start = create.get((start_race, 6 if klass == 6 else 1))
            create_rows.append([realm, klass] + list(start[2:]))
            source = donor(actions, race, klass)
            for a in actions.get((source, klass), []):
                action_rows.append([realm, klass, a[2], a[3], a[4]])
            for sex in (0, 1):
                src = next((r for r in [race, DRAWN_AS.get(race, race)] + sorted(races) if (r, klass, sex) in outfit), None)
                if src is None:
                    continue
                outfit_id, items, displays, inv = outfit[(src, klass, sex)]
                outfit_rows.append([next_outfit, realm, klass, sex, outfit_id] + list(items) + list(displays) + list(inv))
                next_outfit += 1

    where = " OR ".join("(`race` = %d AND `class` = %d)" % p for p in pairs)
    out.append("DELETE FROM `playercreateinfo` WHERE %s;" % where)
    out.append(insert("playercreateinfo", ["race", "class", "map", "zone", "position_x", "position_y", "position_z",
                                           "orientation"], create_rows))
    out.append("DELETE FROM `playercreateinfo_action` WHERE %s;" % where)
    out.append(insert("playercreateinfo_action", ["race", "class", "button", "action", "type"], action_rows))
    out.append("DELETE FROM `charstartoutfit_dbc` WHERE %s;" % where.replace("`race`", "`RaceID`").replace("`class`", "`ClassID`"))
    out.append(insert("charstartoutfit_dbc", outfit_columns, outfit_rows))

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    print("%d races, %d race/class pairs, %d outfits -> %s" % (len(new_races), len(pairs), len(outfit_rows), OUT))


if __name__ == "__main__":
    main()

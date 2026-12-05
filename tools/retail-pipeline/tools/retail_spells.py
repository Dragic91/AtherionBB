"""Retail's spells as the realm's: each one 3.3.5's Spell record (the client's appendix and the world's spell_dbc),
built from every aspect the ledger recorded (retail_spell_ledger.py).

  python tools/retail_spells.py build <set>             the records of out/retail_spells/<set>.json: the client's
                                                        tables (work/retail_spells_<set>.json), the world's
                                                        out/sql/world_retail_spells_<set>.sql, the report
                                                        out/retail_spells/<set>-port.md
  python tools/retail_spells.py pack <set> <archive>    the client's tables and the spells' icons into <archive>
  python tools/retail_spells.py files <set> <archive>   every file the spells' retail visuals play, into <archive>

A spell keeps retail's id; one 3.3.5 has already (the same id) stays 3.3.5's. Each of its 234 fields is retail's
value where 3.3.5 has the field: attributes (retail's first eight words), category, dispel, mechanic, shapeshift,
targets, focus, aura states and spells, cast time, cooldowns, interrupts, procs, levels, duration, power, range, speed,
stacks, reagents, equipment, the three effects (their type, aura, points -- 3.3.5 rolls BasePoints + 1..DieSides, so
retail's value v is BasePoints v - 1 with DieSides 1 --, mechanic, targets, radius, period, amplitude, chain, item,
misc values, trigger spell, class masks, coefficients), class options, faction and area requirements, school, its
name, subtext, description and aura text, its icon (a SpellIcon of the appendix naming retail's icon file) and its
visual (Spell.dbc SpellVisualID 200000 + retail's visual: the client builds the engine's records of it,
Retail/Visuals). What 3.3.5's record cannot hold -- an effect or aura past 3.3.5's numbers, a target past its list, a
fourth effect, retail's other attribute words, an index into a table 3.3.5 has not got that row of -- is listed per
spell in the report: the work the engine and the core still owe, never dropped silently.
"""
import json
import os
import re
import struct
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dbc import StringBlock, build  # noqa: E402
from paths import OUT, WORK  # noqa: E402

AC_SPELL_DBC = os.path.join(__import__("paths").WORKSPACE, "azerothcore-wotlk", "data", "sql", "base", "db_world", "spell_dbc.sql")
SPELL_FMT = ("niiiiiiiiiiiixixiiiiiiiiiiiiiiiiiiiiiiiiiiiiiiifxiiiiiiiiiiiiiiiiiiiiiiiiiiiifffiiiiiiiiiiiiiiiiiiiiifffiiiiiii"
             "iiiiiiiifffiiiiiiiiiiiiiissssssssssssssssxssssssssssssssssxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxiiiiiiiiiiixfffx"
             "xxiiiiixxfffxx")
LOCALE_MASK = 16712190      # the string columns' mask 3.3.5's own records carry (enUS filled)
LEDGER_DIR = os.path.join(OUT, "retail_spells")
VISUAL_BASE = 200000
EFFECT_SUMMON = 28
EFFECT_DUMMY = 3
RETAIL_EFFECT_CHANGE_RAID_MARKER = 106
TARGET_DEST_DEST = 87          # 3.3.5's (18 is its TARGET_DEST_CASTER)
EFFECT_LAST, AURA_LAST, TARGET_LAST = 164, 316, 110
AC_SPELL_INFO = os.path.join(__import__("paths").WORKSPACE, "azerothcore-wotlk", "src", "server", "game", "Spells", "SpellInfo.cpp")
TARGET_RETAIL = 200     # core series 06-retail-targets: retail's target t at TARGET_RETAIL + t where the realm has
                        # retail's meaning of it apart from 3.3.5's (or 3.3.5 has no t)
_target_table = []


def target_table():
    """the realm's implicit target table (AzerothCore's SpellImplicitTargetInfo::_data, its retail rows the core
    series' 06-retail-targets): id -> (object type, reference, category, check, direction)"""
    if not _target_table:
        text = open(AC_SPELL_INFO, encoding="utf-8", errors="replace").read()
        start = text.index("SpellImplicitTargetInfo::_data")
        rows = {}
        for n, m in enumerate(re.finditer(r"^\s*\{(TARGET_[^}]*)\},", text[start:text.index("} };", start)], re.M)):
            rows[n] = tuple(x.strip() for x in m.group(1).split(","))
        _target_table.append(rows)
    return _target_table[0]


def realm_target(t):
    """the realm's id of retail's target t: retail's own where the realm's table has retail's meaning under
    TARGET_RETAIL + t (a target 3.3.5 has not got, or has with another meaning), else t; None past both"""
    table = target_table()
    if TARGET_RETAIL + t in table and "NYI" not in table[TARGET_RETAIL + t][2] + table[TARGET_RETAIL + t][0]:
        return TARGET_RETAIL + t
    if TARGET_RETAIL + t in table and t > TARGET_LAST:
        return TARGET_RETAIL + t
    return t if t <= TARGET_LAST else None


def shaped(target):
    """whether a realm target selects a cone or a rectangle (spell_cone's angle and width apply)"""
    row = target_table().get(target)
    return bool(row) and ("CATEGORY_CONE" in row[2] or "CATEGORY_RECT" in row[2])
AURA_OVERRIDE_SPELLS = 293      # the same number in both: its misc value an OverrideSpellData row
EFFECT_APPLY_AURA, EFFECT_TRIGGER_SPELL = 6, 64
EFFECTS_SOUND = (131, 132)      # play sound, play music (the same numbers in both): their misc value a sound
RETAIL_SOUNDKIT_BASE = 0x01000000   # the client's retail SoundKit ids (SI2::RETAIL_SOUNDKIT_BASE; the realm passes them)
_sound_entries = []


def sound_of(kit):
    """the sound a ported effect names: 3.3.5's SoundEntries row of retail's kit id where 3.3.5 has it (retail kept the
    old kits under their ids), else retail's kit as the client knows it"""
    if not _sound_entries:
        from retail_items import game_table
        _sound_entries.append(set(game_table("SoundEntries").ids()))
    return kit if not kit or kit in _sound_entries[0] else RETAIL_SOUNDKIT_BASE + kit
TARGETS_SELF = (0, 1)           # no target, TARGET_UNIT_CASTER
ATTR0_NO_AURA_CANCEL = 0x80000000
# a part spell (the effects of a retail spell past 3.3.5's three, cast with the spell on its targets, core
# 11-retail-spell-ids: spell_part): the spell's record, hidden, instant, free, without cooldowns, reagents or visuals
EFFECT_COLUMNS = ("Effect", "ImplicitTarget", "EffectAura", "EffectBasePoints", "EffectDieSides", "EffectRealPoints",
                  "EffectMechanic", "EffectRadius", "EffectAuraPeriod", "EffectMultipleValue", "EffectChain",
                  "EffectItemType", "EffectMiscValue", "EffectTriggerSpell", "EffectPointsPerCombo", "EffectSpellClassMask",
                  "EffectBonusMultiplier")
ATTR0_HIDDEN_CLIENTSIDE = 0x00000080
ATTR0_PASSIVE = 0x00000040
# retail's forms of what a 3.3.5 record already does its own way (252: a teleport with a loading screen, 3.3.5's 5)
RETAIL_ONLY_FORMS = (252,)
PART_VALUES = {"CastingTimeIndex": 1, "ManaCost": 0, "ManaCostPct": 0, "ManaPerSecond": 0, "PowerDisplayID": 0,
               "RecoveryTime": 0, "CategoryRecoveryTime": 0, "StartRecoveryTime": 0, "StartRecoveryCategory": 0,
               "Category": 0, "SpellVisualID_1": 0, "SpellVisualID_2": 0, "Totem_1": 0, "Totem_2": 0,
               "RequiredTotemCategoryID_1": 0, "RequiredTotemCategoryID_2": 0, "EquippedItemClass": -1,
               **{"Reagent_%d" % i: 0 for i in range(1, 9)}, **{"ReagentCount_%d" % i: 0 for i in range(1, 9)}}
AURA_EFFECTS = (6, 27, 35, 65, 119, 128, 129, 143)   # the effects applying an aura (the same numbers in both)
PART_FLOOR = 2000000    # part spells' ids, past every retail spell's (pipeline/ledger/spell_parts.tsv)
CU_POSITIVE_EFF0 = 0x02000000   # AzerothCore's SPELL_ATTR0_CU_POSITIVE_EFF0 (EFF1, EFF2 the next bits)


def self_auras(spell):
    """whether every effect of a retail spell is on its caster, and one an aura"""
    effects = [e for e in spell["effects"] if e.get("DifficultyID", 0) == 0]
    return bool(effects) and any(e["Effect"] == EFFECT_APPLY_AURA for e in effects) and all(
        (e.get("ImplicitTarget") or [0])[0] in TARGETS_SELF for e in effects)


def manastorm_spell_ids():
    """Every spell id Manastorm keeps for its own spells (docs/manastorm/MANASTORM_DATABASE_MIGRATIONS.md): the ids reserved
    in pipeline/ledger/spell_parts.tsv (`manastorm:Spell:<id>`), and every spell of its append set
    (docs/manastorm/data/spell_append.tsv), so a retail pin that adds a spell under one of them can't write over it."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    held = set()
    with open(os.path.join(root, "ledger", "spell_parts.tsv"), encoding="utf-8") as f:
        for line in f:
            if line.startswith("manastorm:Spell:"):
                held.add(int(line.split("\t")[0].split(":")[2]))
    append = os.path.join(os.path.dirname(root), "docs", "manastorm", "data", "spell_append.tsv")
    if os.path.exists(append):
        with open(append, encoding="utf-8") as f:
            next(f)
            for line in f:
                first = line.split("\t", 1)[0]
                if first.isdigit():
                    held.add(int(first))
    return held


def toy_buffs(ledger, game_spells):
    """the realm's rules for a toy's own aura (Aleksa, 2026-10-29: every toy as retail's; inferred, retail's realm
    keeps them outside its data): (1) a toy's spell whose effects are all on the user, one an aura, is a buff its user
    may cancel -- unless retail's says it cannot be cancelled -- where 3.3.5's realm judges a spell by every effect
    (the costume's, whose look comes with a healing taken -100% aura, it calls harmful and keeps on); (2) the self
    auras such a buff triggers with its own duration are parts of it, gone with it (the costume's look and its
    Luchador Costume), and so is an override bar a part puts up (Luchador Costume's Quick Punch). Returns
    ({spell: custom attributes}, [(buff, part)])"""
    positive, parts = {}, []
    for key, spell in ledger.items():
        sid = int(key)
        if sid in game_spells or not spell.get("toys") or not self_auras(spell):
            continue
        misc = first(spell.get("SpellMisc"))
        if (misc.get("Attributes") or [0])[0] & ATTR0_NO_AURA_CANCEL:
            continue
        # positive each effect the realm's record holds (SPELL_ATTR0_CU_POSITIVE_EFF0 << its index)
        positive[sid] = sum(CU_POSITIVE_EFF0 << i for i in sorted({e["EffectIndex"] for e in spell["effects"]
                                                                  if not e.get("DifficultyID", 0) and e["EffectIndex"] < 3}))
        queue, seen = [spell], {sid}
        while queue:
            for e in queue.pop()["effects"]:
                part = ledger.get(str(e.get("EffectTriggerSpell", 0)))
                if (e.get("DifficultyID", 0) or e["Effect"] != EFFECT_TRIGGER_SPELL or not part or part["id"] in seen
                        or int(part["id"]) in game_spells or not self_auras(part)):
                    continue
                bar = any(x["EffectAura"] == AURA_OVERRIDE_SPELLS for x in part["effects"])
                if bar or first(part.get("SpellMisc")).get("DurationIndex") == misc.get("DurationIndex"):
                    seen.add(part["id"])
                    parts.append((sid, int(part["id"])))
                    queue.append(part)
    return positive, sorted(set(parts))


AC_SQL = os.path.dirname(AC_SPELL_DBC)


def schema(table):
    """an AzerothCore *_dbc table's columns (3.3.5's fields, in order): (name, kind 'i'/'f'/'s', signed)"""
    text = open(os.path.join(AC_SQL, table.lower() + "_dbc.sql"), encoding="utf-8").read()
    body = text[text.index("CREATE TABLE"):text.index(") ENGINE")]
    out = []
    for m in re.finditer(r"^\s+`(\w+)` (\w+(?: unsigned)?)", body, re.M):
        sqltype = m.group(2)
        kind = "s" if sqltype.startswith(("varchar", "text", "char")) else "f" if sqltype.startswith("float") else "i"
        out.append((m.group(1), kind, "unsigned" not in sqltype))
    return out


def encode(cols, rows):
    """rows (column -> value) as a 3.3.5 table (WDBC bytes) and as SQL value tuples"""
    strings = StringBlock()
    records, sql_rows = [], []
    for values in rows:
        packed, sql = b"", []
        for column, kind, signed in cols:
            value = values.get(column, 0 if kind != "s" else "")
            if kind == "f":
                packed += struct.pack("<f", float(value))
                sql.append(repr(float(value)))
            elif kind == "s":
                packed += struct.pack("<I", strings.add(value) if value else 0)
                sql.append("'%s'" % str(value).replace("\\", "\\\\").replace("'", "\\'"))
            else:
                raw = int(value) & 0xFFFFFFFF
                packed += struct.pack("<I", raw)
                sql.append(str(raw - (1 << 32) if signed and raw >= 0x80000000 else raw))
        records.append(packed)
        sql_rows.append("(%s)" % ",".join(sql))
    return build(len(cols) * 4, records, strings.bytes()), sql_rows


def index_rows(t, table, ids):
    """retail's rows of an index table 3.3.5 has not got, as 3.3.5's fields"""
    out = []
    for i in sorted(ids):
        r = t[table].get(i)
        if not r:
            continue
        if table == "SpellCastTimes":
            out.append({"ID": i, "Base": r["Base"], "PerLevel": 0, "Minimum": r["Minimum"]})
        elif table == "SpellDuration":
            out.append({"ID": i, "Duration": r["Duration"], "DurationPerLevel": 0, "MaxDuration": r["MaxDuration"]})
        elif table == "SpellRadius":
            out.append({"ID": i, "Radius": r["Radius"], "RadiusPerLevel": r["RadiusPerLevel"], "RadiusMax": r["RadiusMax"]})
        elif table == "SpellRange":
            out.append({"ID": i, "RangeMin_1": r["RangeMin"][0], "RangeMin_2": r["RangeMin"][1],
                        "RangeMax_1": r["RangeMax"][0], "RangeMax_2": r["RangeMax"][1], "Flags": r["Flags"],
                        "DisplayName_Lang_enUS": r["DisplayName_lang"], "DisplayName_Lang_Mask": LOCALE_MASK,
                        "DisplayNameShort_Lang_enUS": r["DisplayNameShort_lang"], "DisplayNameShort_Lang_Mask": LOCALE_MASK})
        elif table == "SpellCategory":
            out.append({"ID": i, "Flags": r["Flags"]})
        elif table == "SummonProperties":
            # retail's first flags word: its bits are 3.3.5's where 3.3.5 has them (inferred from both versions'
            # SummonPropertiesFlags in TrinityCore), the later bits unknown to 3.3.5's core and ignored by it
            out.append({"ID": i, "Control": r["Control"], "Faction": r["Faction"], "Title": r["Title"],
                        "Slot": r["Slot"], "Flags": r["Flags"][0] & 0xFFFFFFFF})
    return out


def columns():
    """spell_dbc's columns (3.3.5's Spell.dbc fields, in order) with each one's kind from 3.3.5's format"""
    text = open(AC_SPELL_DBC, encoding="utf-8").read()
    body = text[text.index("CREATE TABLE `spell_dbc`"):text.index(") ENGINE")]
    found = [(m.group(1), m.group(2)) for m in re.finditer(r"^\s+`(\w+)` (\w+(?: unsigned)?)", body, re.M)]
    assert len(found) == len(SPELL_FMT) == 234, (len(found), len(SPELL_FMT))
    # (name, kind from 3.3.5's format, signed in the world's table)
    # the kind from the world's column type (3.3.5's format marks some text columns unused: they are text in the
    # file all the same)
    def kind_of(sqltype, fmt):
        if sqltype.startswith(("varchar", "text", "char")):
            return "s"
        return "f" if sqltype.startswith("float") else "i"
    return [(name, kind_of(sqltype, kind), "unsigned" not in sqltype) for (name, sqltype), kind in zip(found, SPELL_FMT)]


def first(rows, key=None, default=None):
    rows = rows or []
    if not rows:
        return default if default is not None else {}
    row = rows[0]
    return row if key is None else row.get(key, default)


class AreaGroups:
    """retail's area groups (AreaGroupMember: group -> its areas) as 3.3.5's AreaGroup rows under ids of our own above
    3.3.5's (pipeline/ledger/area_groups.tsv): 3.3.5 has other groups under some of retail's ids. A row holds six
    areas, a longer group continues in the row its NextAreaID names. An area 3.3.5 has not got (a later expansion's
    zone) stays retail's id: no place of the realm is in it, as no place of the realm is that zone."""

    def __init__(self, t):
        from retail_items import Ledger, game_table
        self.ledger = Ledger("area_groups")
        self.floor = max(game_table("AreaGroup").ids())
        self.members = {}
        for r in t["AreaGroupMember"]:
            self.members.setdefault(r["AreaGroupID"], []).append(r["AreaID"])
        self.used = {}

    def get(self, retail):
        if not retail:
            return 0
        if retail not in self.used:
            areas = sorted(self.members.get(retail, [])) or [0]
            ids = [self.ledger.get("retail:%d%s" % (retail, ":%d" % n if n else ""), self.floor, set())
                   for n in range((len(areas) + 5) // 6)]
            self.used[retail] = (ids, areas)
        return self.used[retail][0][0]

    def rows(self):
        out = []
        for ids, areas in self.used.values():
            for n, our in enumerate(ids):
                chunk = (areas[n * 6:n * 6 + 6] + [0] * 6)[:6]
                row = {"ID": our, "NextAreaID": ids[n + 1] if n + 1 < len(ids) else 0}
                row.update({"AreaID_%d" % (i + 1): a for i, a in enumerate(chunk)})
                out.append(row)
        return out


# Retail's attribute bits whose 3.3.5 meaning is another, which 3.3.5's client or realm enforce (AzerothCore's
# SharedDefines.h gives each bit's 3.3.5 meaning as its TITLE beside retail's name): left out of a ported record, as
# 3.3.5 would read them as a rule retail's spell has not got -- Attributes 0x2000 "only usable during nighttime"
# (retail: an item spell allowed in PvP, set on most toys), AttributesEx4 0x200 "initially disabled", AttributesEx2
# 0x40000 "requires a dead pet", 0x10000 "tame beast", AttributesEx1 0x1000 pickpocket, 0x1000000 fishing,
# AttributesEx7 0x80000 "zone teleport", ... One mask per word, the bits to drop.
RETAIL_ONLY_BITS = [
    0x00003008,                                       # daytime only, night only; replenishment
    0x41003000,                                       # pickpocket, farsight, fishing, enable at dodge
    0xC0258900,                                       # health funnel, tame beast, dead pet, damage reduction, triggered, food;
                                                      # 0x100/0x8000: 3.3.5's spellbook holds the cooldown on an event
                                                      # (SpellBookFrame.cpp, AttributesExB & 0x8100), never released
    0x080A4200,                                       # triggered (type 2), honorless target, no initial aggro, aura proc, drain soul
    0x08000211,                                       # cannot be resisted, delayed, initially disabled, inherit crit
    0x00000000,
    0x00202404,                                       # ignore caster auras, possessed friends, invisible units, client UI
    0x90090024,                                       # reactivate at resurrect, totem, secondary power, zone teleport, consolidate, indicator
]


# Retail's proc flags (TrinityCore master's ProcFlags) as 3.3.5's (AzerothCore's): the same bit through 0x00800000
# but four -- retail 0x1 is a heartbeat (3.3.5: killed), 0x00200000 a helpful periodic dealt (3.3.5: a trap's
# activation; a periodic dealt is 0x00040000), 0x80000000 a helpful periodic taken (3.3.5: 0x00080000). Retail's jump
# (0x02000000) is the realm's too (core 09-retail-procs: PROC_FLAG_RETAIL_JUMP); its clone, combat entered, encounter,
# cast ended and looted (0x04000000-0x40000000), which 3.3.5 has no event of: dropped, and reported. Read as they are,
# 3.3.5 procs a retail aura on events retail's never fires on.
PROC_SAME = 0x03DFFFFE

# Retail's aura and channel interrupt flags (TrinityCore master's SpellAuraInterruptFlags, two words) against 3.3.5's
# one word: a bit whose event both have stays in 3.3.5's word; one 3.3.5 reads otherwise or has no event of -- an
# emote (0x20, 3.3.5's jump), an item used (0x2000, 3.3.5's spell attack), entering the world (0x00400000, 3.3.5's
# near teleport), a release, entering combat, a login, a summon -- and the whole second word are the realm's
# spell_interrupt_retail (core 10-retail-interrupts: retail's words as they are, removed on retail's events).
INTERRUPT_RETAIL_ONLY = 0x00000020 | 0x00002000 | 0x00004000 | 0x00010000 | 0x00200000 | 0x00400000 | 0x7C000000
INTERRUPT_REALM_EVENTS = (0x00000020 | 0x00002000 | 0x00400000 | 0x04000000 | 0x10000000 | 0x20000000 | 0x40000000,
                          0x0000FCFB)   # the events core 10 fires: word 1, word 2
INTERRUPT_NAMES = ({0x4000: "damage over the channel's duration", 0x10000: "action delayed", 0x200000: "invulnerability",
                    0x8000000: "damage cancels a script"},
                   {0x4: "not moving", 0x100: "raid encounter start", 0x200: "raid encounter end",
                    0x10000: "seamless transfer", 0x20000: "war mode left", 0x40000: "touching the ground",
                    0x80000: "chromie time", 0x100000: "flight", 0x200000: "proc or periodic attacking",
                    0x400000: "challenge mode start", 0x800000: "encounter start", 0x1000000: "encounter end",
                    0x2000000: "empower released"})


def interrupts(words, gaps, what):
    """3.3.5's word of retail's interrupt words, and whether the realm keeps retail's (spell_interrupt_retail)"""
    words = (list(words or []) + [0, 0])[:2]
    for w in (0, 1):
        left = words[w] & ~INTERRUPT_REALM_EVENTS[w] & (INTERRUPT_RETAIL_ONLY if w == 0 else 0xFFFFFFFF)
        names = [n for b, n in INTERRUPT_NAMES[w].items() if left & b]
        if names:
            gaps.append("%s interrupt on %s: no realm event" % (what, ", ".join(names)))
    return words[0] & ~INTERRUPT_RETAIL_ONLY & 0xFFFFFFFF, bool(words[0] & INTERRUPT_RETAIL_ONLY or words[1])
PROC_MOVED = {0x00200000: 0x00040000, 0x80000000: 0x00080000}
PROC_NAMES = {0x00000001: "heartbeat", 0x04000000: "clone spell", 0x08000000: "enter combat",
              0x10000000: "encounter start", 0x20000000: "cast ended", 0x40000000: "looted"}


def proc_flags(mask, gaps):
    """3.3.5's ProcFlags of retail's ProcTypeMask words"""
    words = mask if isinstance(mask, list) else [mask]
    retail = (words[0] if words else 0) & 0xFFFFFFFF
    out = retail & PROC_SAME
    for bit, ours in PROC_MOVED.items():
        if retail & bit:
            out |= ours
    dropped = [name for bit, name in PROC_NAMES.items() if retail & bit]
    if dropped:
        gaps.append("proc on %s: no 3.3.5 event" % ", ".join(dropped))
    if len(words) > 1 and words[1]:
        gaps.append("proc flags word 2 0x%x (target dies, knockback, cast successful)" % (words[1] & 0xFFFFFFFF))
    return out

def row_of(spell, tables, icon_ids, visuals, known, missing, areas):
    """3.3.5's fields of a retail spell (name -> value), and what they cannot hold"""
    gaps = []
    v = {}
    misc = first(spell.get("SpellMisc"))
    attrs = misc.get("Attributes") or [0] * 16
    for i, name in enumerate(["Attributes", "AttributesEx", "AttributesEx2", "AttributesEx3", "AttributesEx4",
                              "AttributesEx5", "AttributesEx6", "AttributesEx7"]):
        v[name] = attrs[i] & 0xFFFFFFFF & ~RETAIL_ONLY_BITS[i]
    if any(attrs[8:]):
        gaps.append("attribute words 8+ %s" % [hex(a) for a in attrs[8:] if a])
    cat = first(spell.get("SpellCategories"))
    v["Category"] = cat.get("Category", 0)
    v["DispelType"] = cat.get("DispelType", 0)
    v["Mechanic"] = cat.get("Mechanic", 0)
    v["DefenseType"] = cat.get("DefenseType", 0)
    v["PreventionType"] = cat.get("PreventionType", 0)
    v["StartRecoveryCategory"] = cat.get("StartRecoveryCategory", 0)
    for category in (v["Category"], v["StartRecoveryCategory"]):
        if category and category not in tables["SpellCategory"]:
            missing["SpellCategory"].add(category)
    if cat.get("ChargeCategory"):
        gaps.append("charges (ChargeCategory %d)" % cat["ChargeCategory"])
    shape = first(spell.get("SpellShapeshift"))
    mask = shape.get("ShapeshiftMask") or [0, 0]
    excl = shape.get("ShapeshiftExclude") or [0, 0]
    v["ShapeshiftMask"], v["unk_320_2"] = mask[0], mask[1] if len(mask) > 1 else 0
    v["ShapeshiftExclude"], v["unk_320_3"] = excl[0], excl[1] if len(excl) > 1 else 0
    v["StanceBarOrder"] = shape.get("StanceBarOrder", 0)
    tr = first(spell.get("SpellTargetRestrictions"))
    v["Targets"] = tr.get("Targets", 0)
    v["TargetCreatureType"] = tr.get("TargetCreatureType", 0)
    v["MaxTargets"] = tr.get("MaxTargets", 0)
    v["MaxTargetLevel"] = tr.get("MaxTargetLevel", 0)
    # a cone's angle and a rectangle's width: the realm's spell_cone (written with the spell when one of its targets
    # is a cone or a rectangle, build_set)
    v["_cone"] = (tr.get("ConeDegrees") or 0, tr.get("Width") or 0.0)
    cr = first(spell.get("SpellCastingRequirements"))
    v["RequiresSpellFocus"] = cr.get("RequiresSpellFocus", 0)
    v["FacingCasterFlags"] = cr.get("FacingCasterFlags", 0)
    v["MinFactionID"] = cr.get("MinFactionID", 0)
    v["MinReputation"] = cr.get("MinReputation", 0)
    v["RequiredAuraVision"] = cr.get("RequiredAuraVision", 0)
    v["RequiredAreasID"] = areas.get(cr.get("RequiredAreasID", 0))
    ar = first(spell.get("SpellAuraRestrictions"))
    for k in ("CasterAuraState", "TargetAuraState", "ExcludeCasterAuraState", "ExcludeTargetAuraState",
              "CasterAuraSpell", "TargetAuraSpell", "ExcludeCasterAuraSpell", "ExcludeTargetAuraSpell"):
        v[k] = ar.get(k, 0)
    if any(ar.get(k) for k in ("CasterAuraType", "TargetAuraType", "ExcludeCasterAuraType", "ExcludeTargetAuraType")):
        gaps.append("aura type restrictions")
    cd = first(spell.get("SpellCooldowns"))
    v["RecoveryTime"] = cd.get("RecoveryTime", 0)
    v["CategoryRecoveryTime"] = cd.get("CategoryRecoveryTime", 0)
    v["StartRecoveryTime"] = cd.get("StartRecoveryTime", 0)
    it = first(spell.get("SpellInterrupts"))
    v["InterruptFlags"] = it.get("InterruptFlags", 0)
    v["AuraInterruptFlags"], aura_retail = interrupts(it.get("AuraInterruptFlags"), gaps, "aura")
    v["ChannelInterruptFlags"], channel_retail = interrupts(it.get("ChannelInterruptFlags"), gaps, "channel")
    if aura_retail or channel_retail:
        v["_interrupts"] = tuple((list(it.get(k) or []) + [0, 0])[w] & 0xFFFFFFFF
                                 for k in ("AuraInterruptFlags", "ChannelInterruptFlags") for w in (0, 1))
    ao = first(spell.get("SpellAuraOptions"))
    v["ProcTypeMask"] = proc_flags(ao.get("ProcTypeMask", 0), gaps)
    v["ProcChance"] = ao.get("ProcChance", 0)
    v["ProcCharges"] = ao.get("ProcCharges", 0)
    v["CumulativeAura"] = ao.get("CumulativeAura", 0)
    lv = first(spell.get("SpellLevels"))
    v["MaxLevel"], v["BaseLevel"], v["SpellLevel"] = lv.get("MaxLevel", 0), lv.get("BaseLevel", 0), lv.get("SpellLevel", 0)
    for table, key, field in (("SpellCastTimes", "CastingTimeIndex", "CastingTimeIndex"),
                              ("SpellDuration", "DurationIndex", "DurationIndex"),
                              ("SpellRange", "RangeIndex", "RangeIndex")):
        index = misc.get(key, 0)
        v[field] = index
        if index and index not in tables[table]:
            missing[table].add(index)
    v["Speed"] = misc.get("Speed", 0.0)
    v["SchoolMask"] = misc.get("SchoolMask", 0)
    pw = first(spell.get("SpellPower"))
    v["PowerType"] = pw.get("PowerType", 0)
    v["ManaCost"] = pw.get("ManaCost", 0)
    v["ManaCostPerLevel"] = pw.get("ManaCostPerLevel", 0)
    v["ManaPerSecond"] = pw.get("ManaPerSecond", 0)
    v["ManaCostPct"] = int(pw.get("PowerCostPct", 0) or 0)
    v["PowerDisplayID"] = pw.get("PowerDisplayID", 0)
    if len(spell.get("SpellPower") or []) > 1:
        gaps.append("a second power cost")
    co = first(spell.get("SpellClassOptions"))
    v["ModalNextSpell"] = co.get("ModalNextSpell", 0)
    v["SpellClassSet"] = co.get("SpellClassSet", 0)
    cmask = co.get("SpellClassMask") or [0, 0, 0, 0]
    v["SpellClassMask_1"], v["SpellClassMask_2"], v["SpellClassMask_3"] = cmask[0], cmask[1], cmask[2]
    for n, r in enumerate((spell.get("SpellReagents") or [{}])[:1]):
        for i, item in enumerate((r.get("Reagent") or [])[:8]):
            v["Reagent_%d" % (i + 1)] = item
            v["ReagentCount_%d" % (i + 1)] = (r.get("ReagentCount") or [0] * 8)[i]
    eq = first(spell.get("SpellEquippedItems"))
    v["EquippedItemClass"] = eq.get("EquippedItemClass", -1) if eq else -1
    v["EquippedItemSubclass"] = eq.get("EquippedItemSubclass", 0)
    v["EquippedItemInvTypes"] = eq.get("EquippedItemInvTypes", 0)

    effects = [e for e in spell["effects"] if e.get("DifficultyID", 0) == 0]
    parts = defaultdict(list)       # effects past 3.3.5's three, three to a part spell (retail_spells' spell_part)
    for e in effects:
        i = e["EffectIndex"]
        if i > 2:
            parts[i // 3 - 1].append(e)
            continue
        effect_values(v, i + 1, e, gaps, tables, missing, known)
    v["_parts"] = []
    for k in sorted(parts):
        part = {c: x for c, x in v.items() if not c.startswith(EFFECT_COLUMNS) and c not in ("_parts", "_interrupts")}
        part.update(PART_VALUES)
        part["Attributes"] = v.get("Attributes", 0) | ATTR0_HIDDEN_CLIENTSIDE
        part_gaps = []
        for e in parts[k]:
            effect_values(part, e["EffectIndex"] % 3 + 1, e, part_gaps, tables, missing, known)
        gaps.extend("part %d: %s" % (k + 1, g) for g in part_gaps)
        v["_parts"].append(part)
    if parts:
        gaps.append("effects past 3.3.5's three: %d in part spells (spell_part)" % sum(len(x) for x in parts.values()))

    icon = misc.get("SpellIconFileDataID", 0)
    v["SpellIconID"] = icon_ids.get(icon, 1)
    if icon and icon not in icon_ids:
        gaps.append("icon %d without a listfile name" % icon)
    visual = visuals.of_spell(spell["id"]) if visuals else 0
    v["SpellVisualID_1"] = VISUAL_BASE + visual if visual else 0
    v["Name_Lang_enUS"] = spell.get("name", "")
    v["NameSubtext_Lang_enUS"] = spell.get("subtext", "") or ""
    v["Description_Lang_enUS"] = spell.get("description", "") or ""
    v["AuraDescription_Lang_enUS"] = spell.get("auraDescription", "") or ""
    for prefix in ("Name", "NameSubtext", "Description", "AuraDescription"):
        v["%s_Lang_Mask" % prefix] = LOCALE_MASK
    if spell["id"] in FORM_SPELLS:
        # the form as a state on the realm (mod-atherion-characters AlternateFormScripts.cpp): a hidden dummy aura on the caster, no end, kept
        # through death; retail's own effects are the server's, unread
        v["Attributes"] |= 0x80
        v["AttributesEx3"] |= 0x00100000
        v["DurationIndex"] = 21
        v["Effect_1"], v["EffectAura_1"], v["ImplicitTargetA_1"] = 6, 4, 1
    return v, gaps, visual


FORM_SPELLS = (68996, 351239)   # Two Forms, Visage


def effect_values(v, n, e, gaps, tables, missing, known):
    """one retail effect as the record's effect n (1..3)"""
    effect, aura = e["Effect"], e["EffectAura"]
    if effect > EFFECT_LAST:
        gaps.append("effect %d type %d: past 3.3.5" % (n, effect))
    if aura > AURA_LAST:
        gaps.append("effect %d aura %d: past 3.3.5" % (n, aura))
    targets = e.get("ImplicitTarget") or [0, 0]
    for t in targets:
        if t and (realm_target(t) is None or "NYI" in target_table()[realm_target(t)][2]):
            gaps.append("effect %d target %d: no selection of it in the realm" % (n, t))
    v["Effect_%d" % n] = effect if effect <= EFFECT_LAST else 0
    v["EffectAura_%d" % n] = aura if aura <= AURA_LAST else 0
    points = int(round(e.get("EffectBasePointsF", 0.0)))
    v["EffectBasePoints_%d" % n] = points - 1
    v["EffectDieSides_%d" % n] = 1
    v["EffectRealPointsPerLevel_%d" % n] = e.get("EffectRealPointsPerLevel", 0.0)
    v["EffectMechanic_%d" % n] = e.get("EffectMechanic", 0)
    v["ImplicitTargetA_%d" % n] = realm_target(targets[0]) or 0
    v["ImplicitTargetB_%d" % n] = (realm_target(targets[1]) or 0) if len(targets) > 1 else 0
    if effect == RETAIL_EFFECT_CHANGE_RAID_MARKER:
        # retail's world marker: its own client targets the ground (PlaceRaidMarker), its effect has no target; the
        # realm's a dummy at the destination the game's cursor gives (mod-atherion-characters RaidMarkerScripts.cpp),
        # not 3.3.5's 106 (a gameobject summoned to slot 3)
        v["Effect_%d" % n] = EFFECT_DUMMY
        v["ImplicitTargetA_%d" % n] = TARGET_DEST_DEST
    radius = (e.get("EffectRadiusIndex") or [0])[0]
    v["EffectRadiusIndex_%d" % n] = radius
    if radius and radius not in tables["SpellRadius"]:
        missing["SpellRadius"].add(radius)
    v["EffectAuraPeriod_%d" % n] = e.get("EffectAuraPeriod", 0)
    v["EffectMultipleValue_%d" % n] = e.get("EffectAmplitude", 0.0)
    v["EffectChainTargets_%d" % n] = e.get("EffectChainTargets", 0)
    v["EffectItemType_%d" % n] = e.get("EffectItemType", 0)
    misc_values = e.get("EffectMiscValue") or [0, 0]
    v["EffectMiscValue_%d" % n] = sound_of(misc_values[0]) if effect in EFFECTS_SOUND else misc_values[0]
    v["EffectMiscValueB_%d" % n] = misc_values[1] if len(misc_values) > 1 else 0
    # a summon's properties (SummonProperties: control, faction, title, slot, flags) 3.3.5 has not got
    if effect == EFFECT_SUMMON and len(misc_values) > 1 and misc_values[1] and misc_values[1] not in tables["SummonProperties"]:
        missing["SummonProperties"].add(misc_values[1])
    v["EffectTriggerSpell_%d" % n] = e.get("EffectTriggerSpell", 0)
    v["EffectPointsPerCombo_%d" % n] = e.get("EffectPointsPerResource", 0.0)
    cm = e.get("EffectSpellClassMask") or [0, 0, 0, 0]
    v["EffectSpellClassMaskA_%d" % n], v["EffectSpellClassMaskB_%d" % n], v["EffectSpellClassMaskC_%d" % n] = cm[0], cm[1], cm[2]
    v["EffectChainAmplitude_%d" % n] = e.get("EffectChainAmplitude", 0.0)
    v["EffectBonusMultiplier_%d" % n] = e.get("EffectBonusCoefficient", 0.0)
    if e.get("EffectTriggerSpell") and e["EffectTriggerSpell"] not in known:
        gaps.append("effect %d triggers spell %d, which is not ported" % (n, e["EffectTriggerSpell"]))


def retail_toy_casting(values, spell, tables, missing, known):
    """a toy's 3.3.5 record (game_row values) brought to how retail's toy casts; the changes, as notes"""
    notes = []
    misc = first(spell.get("SpellMisc"))
    retail_passive = bool((misc.get("Attributes") or [0])[0] & ATTR0_PASSIVE)
    if bool(values["Attributes"] & ATTR0_PASSIVE) != retail_passive:
        values["Attributes"] ^= ATTR0_PASSIVE
        notes.append("3.3.5's record, passive as retail's toy is not" if not retail_passive else "3.3.5's record, passive as retail's")
    cast = misc.get("CastingTimeIndex", 0)
    if cast and cast != values["CastingTimeIndex"]:
        values["CastingTimeIndex"] = cast
        if cast not in tables["SpellCastTimes"]:
            missing["SpellCastTimes"].add(cast)
        notes.append("3.3.5's record, retail's cast time")
    ours = {(values["Effect_%d" % n], values["EffectAura_%d" % n]) for n in (1, 2, 3) if values["Effect_%d" % n]}
    free = [n for n in (1, 2, 3) if not values["Effect_%d" % n]]
    for e in spell["effects"]:
        if e.get("DifficultyID", 0) or (e["Effect"], e["EffectAura"]) in ours or e["Effect"] in RETAIL_ONLY_FORMS:
            continue
        if e["Effect"] > EFFECT_LAST or e["EffectAura"] > AURA_LAST or not free:
            notes.append("3.3.5's record: retail's effect %d (aura %d) without a slot or a 3.3.5 form" % (e["Effect"], e["EffectAura"]))
            continue
        effect_values(values, free.pop(0), e, notes, tables, missing, known)
        notes.append("3.3.5's record, retail's effect %d (aura %d) added" % (e["Effect"], e["EffectAura"]))
    return notes


def game_row(sid):
    """3.3.5's own Spell.dbc row of `sid` as the build's values (column -> value)"""
    from retail_items import game_table
    spells = game_table("Spell")
    for i in range(spells.count):
        if spells.u32(i, 0) == sid:
            values = {}
            for col, (column, kind, signed) in enumerate(columns()):
                if kind == "f":
                    values[column] = spells.f32(i, col)
                elif kind == "s":
                    values[column] = spells.str(i, col)
                else:
                    values[column] = spells.u32(i, col)
            return values
    raise KeyError(sid)


def build_set(name):
    from retail_db2 import Tables
    from retail_items import Ledger, game_table, listfile_names
    from retail_mounts import Visuals
    ledger = json.load(open(os.path.join(LEDGER_DIR, name + ".json"), encoding="utf-8"))
    t = Tables()
    tables = {}
    for table in ("SpellCastTimes", "SpellDuration", "SpellRange", "SpellRadius", "SpellCategory", "SummonProperties"):
        tables[table] = set(game_table(table).ids())
    game_spells = set(game_table("Spell").ids())
    icons = listfile_names("interface/icons/")
    icon_ledger = Ledger("spell_icons")
    icon_floor = max(game_table("SpellIcon").ids())
    icon_ids, icon_files = {}, {}
    for spell in ledger.values():
        fdid = first(spell.get("SpellMisc")).get("SpellIconFileDataID", 0)
        if fdid and fdid in icons and fdid not in icon_ids:
            icon_ids[fdid] = icon_ledger.get("retail:%d" % fdid, icon_floor, set())
            icon_files[fdid] = os.path.splitext(os.path.basename(icons[fdid]))[0]
    visuals = Visuals(t)
    ported = {int(k) for k, s in ledger.items() if not s["inGame"]}
    held = manastorm_spell_ids()
    known = (ported | game_spells) - held   # a retail trigger naming a Manastorm id must not bind to Manastorm's spell
    cols = columns()
    strings = StringBlock()
    records, sql_rows, report, files = [], [], [], {}
    missing = {table: set() for table in tables}
    areas = AreaGroups(t)
    bars = set()
    cones = {}
    retail_interrupts = {}
    from retail_items import Ledger
    part_ledger = Ledger("spell_parts")
    spell_parts = []    # (spell, part, the part's aura spells to remove with the spell's)
    written = {}        # the effects each spell's record holds (0-based), an effect 3.3.5 cannot hold left empty
    manastorm_held = []  # retail ids Manastorm keeps for its own spells (manastorm:Spell:<id> in pipeline/ledger/spell_parts.tsv)
    for key in sorted(ledger, key=int):
        spell = ledger[key]
        sid = int(key)
        if sid in held:
            # the id is Manastorm's own spell (docs/manastorm/MANASTORM_DATABASE_MIGRATIONS.md, its ledger reservation), so
            # retail's spell of the same id is not written over it; it is named below, so the cost is never silent
            manastorm_held.append(sid)
            continue
        if sid in game_spells:
            # the realm's own rule for toys (Aleksa, 2026-10-29): every toy usable everywhere, at any time -- a toy's
            # 3.3.5 spell held to a zone or a time of day is shipped again as 3.3.5 has it, the limit left out (its
            # row replaces the game's: the client's table appendix, the realm's spell_dbc)
            if name != "toys":
                continue
            values = game_row(sid)
            gaps, visual = [], 0
            if values["RequiredAreasID"] not in (0, 0xFFFFFFFF) or values["Attributes"] & 0x3000:
                values["RequiredAreasID"] = 0
                values["Attributes"] &= ~0x3000
                gaps.append("3.3.5's own record, its zone and time of day limits left out")
            # and cast as retail's toy is (Aleksa, 2026-10-29: we evolve to retail): not passive where retail's is not
            # (Chef's Hat, an aura its 3.3.5 hat gave while worn), retail's cast time, retail's effects 3.3.5's record
            # has not (a trigger, a script) in its free slots
            gaps.extend(retail_toy_casting(values, spell, tables, missing, known))
            if not gaps:
                continue
        else:
            values, gaps, visual = row_of(spell, tables, icon_ids, visuals, known, missing, areas)
            values["ID"] = sid
        cone = values.pop("_cone", (0, 0.0))
        part_rows = []
        for k, part in enumerate(values.pop("_parts", [])):
            pid = part_ledger.get("%d:%d" % (sid, k + 2), PART_FLOOR, set())
            assert sid < PART_FLOOR
            part["ID"] = pid
            part.pop("_cone", None)
            part_rows.append(part)
            if "_interrupts" in values:
                retail_interrupts[pid] = values["_interrupts"]
            spell_parts.append((sid, pid, any(part.get("Effect_%d" % n) in AURA_EFFECTS for n in (1, 2, 3))))
        if "_interrupts" in values:
            retail_interrupts[sid] = values.pop("_interrupts")
        written[sid] = {n - 1 for n in (1, 2, 3) if values.get("Effect_%d" % n)}
        if (cone[0] or cone[1]) and any(shaped(values.get("ImplicitTarget%s_%d" % (ab, n), 0))
                                        for ab in "AB" for n in (1, 2, 3)):
            cones[sid] = cone
        elif cone[0] or cone[1]:
            gaps.append("cone %s / width %s: no cone or rectangle target" % cone)
        bars.update(values.get("EffectMiscValue_%d" % n, 0) for n in (1, 2, 3)
                    if values.get("EffectAura_%d" % n) == AURA_OVERRIDE_SPELLS)
        # the realm's own rule (Aleksa, 2026-10-29): every toy usable everywhere -- no zone requirement
        if name == "toys":
            values["RequiredAreasID"] = 0
        if visual:
            visuals.visual_files(visual, files)
        for e in spell["effects"]:
            if e.get("DifficultyID", 0) == 0 and e["Effect"] in EFFECTS_SOUND and (e.get("EffectMiscValue") or [0])[0]:
                visuals.sound_files(e["EffectMiscValue"][0], files)
        for row in [values] + part_rows:
            packed, sql = b"", []
            for column, kind, signed in cols:
                value = row.get(column, 0 if kind != "s" else "")
                if kind == "f":
                    packed += struct.pack("<f", float(value))
                    sql.append(repr(float(value)))
                elif kind == "s":
                    packed += struct.pack("<I", strings.add(value) if value else 0)
                    sql.append("'%s'" % str(value).replace("\\", "\\\\").replace("'", "\\'"))
                else:
                    raw = int(value) & 0xFFFFFFFF
                    packed += struct.pack("<I", raw)
                    sql.append(str(raw - (1 << 32) if signed and raw >= 0x80000000 else raw))
            records.append(packed)
            sql_rows.append("(%s)" % ",".join(sql))
        report.append((sid, spell.get("name", ""), gaps, [o["toy"] for o in spell.get("toys", [])]))

    if manastorm_held:
        print("%s: %d retail spells not written, their ids Manastorm's own: %s%s" % (
            name, len(manastorm_held), ", ".join(map(str, manastorm_held[:20])), " ..." if len(manastorm_held) > 20 else ""))
    part_ledger.save()
    icon_rows = []
    icon_strings = StringBlock()
    for fdid, our in sorted(icon_ids.items(), key=lambda kv: kv[1]):
        icon_rows.append(struct.pack("<2I", our, icon_strings.add("Interface\\Icons\\" + icon_files[fdid])))
    os.makedirs(WORK, exist_ok=True)
    index_tables, index_sql = {}, {}
    for table, ids in missing.items():
        rows = index_rows(t, table, ids)
        if rows:
            blob, sql_values = encode(schema(table), rows)
            index_tables[table] = blob.hex()
            index_sql[table] = sql_values
    if areas.used:
        blob, sql_values = encode(schema("AreaGroup"), areas.rows())
        index_tables["AreaGroup"] = blob.hex()
        index_sql["AreaGroup"] = sql_values
    # the override bars the spells' auras put up: retail's OverrideSpellData rows under retail's ids (retail kept
    # 3.3.5's rows as they were; the one id both use, 141, is empty in 3.3.5 and no 3.3.5 spell's) -- their spells,
    # and the flags (0x4 lets other spells be cast meanwhile, in both)
    bar_rows = []
    for bar in sorted(bars):
        r = t["OverrideSpellData"].get(bar)
        if r:
            row = {"ID": bar, "Flags": r["Flags"]}
            row.update({"Spells_%d" % (i + 1): x for i, x in enumerate(r["Spells"][:10])})
            bar_rows.append(row)
    if bar_rows:
        blob, sql_values = encode(schema("OverrideSpellData"), bar_rows)
        index_tables["OverrideSpellData"] = blob.hex()
        index_sql["OverrideSpellData"] = sql_values
    areas.ledger.save()
    out = {"tables": dict({"Spell": build(234 * 4, records, strings.bytes()).hex(),
                           "SpellIcon": build(8, icon_rows, icon_strings.bytes()).hex()}, **index_tables),
           "icons": {icon_files[f]: f for f in icon_ids}, "files": {str(k): v for k, v in sorted(files.items())}}
    with open(os.path.join(WORK, "retail_spells_%s.json" % name), "w", encoding="utf-8") as f:
        json.dump(out, f)
    sql_path = os.path.join(OUT, "sql", "world_retail_spells_%s.sql" % name)
    os.makedirs(os.path.dirname(sql_path), exist_ok=True)
    names = ",".join("`%s`" % c for c, _, _ in cols)
    positive, parts = toy_buffs(ledger, game_spells) if name == "toys" else ({}, [])
    # positive only on the effects the realm's record holds
    positive = {sid: attrs & sum(CU_POSITIVE_EFF0 << i for i in written.get(sid, ())) for sid, attrs in positive.items()}
    positive = {sid: attrs for sid, attrs in positive.items() if attrs}
    with open(sql_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("-- Retail's spells of %s (pipeline/tools/retail_spells.py): inserted, or brought up to date.\n" % name)
        f.write("SET NAMES utf8mb4;\nSTART TRANSACTION;\n")
        for start in range(0, len(sql_rows), 200):
            f.write("REPLACE INTO `spell_dbc` (%s) VALUES\n%s;\n" % (names, ",\n".join(sql_rows[start:start + 200])))
        for table, sql_values in index_sql.items():
            cols_of = ",".join("`%s`" % c for c, _, _ in schema(table))
            f.write("REPLACE INTO `%s_dbc` (%s) VALUES\n%s;\n" % (table.lower(), cols_of, ",\n".join(sql_values)))
        if cones:
            f.write("REPLACE INTO `spell_cone` (`ID`,`ConeDegrees`,`Width`) VALUES\n%s;\n" % ",\n".join(
                "(%d,%d,%s)" % (sid, int(round(c)), repr(float(w))) for sid, (c, w) in sorted(cones.items())))
        companions = {int(k): x["companions"] for k, x in ledger.items() if x.get("companions")}
        if name == "toys" and companions:
            # a dummy-only toy's companions, cast by mod-atherion-wardrobe's spell_atherion_toy_companion (inferred)
            ids = ",".join(str(k) for k in sorted(companions))
            f.write("DELETE FROM `atherion_toy_companion` WHERE `Spell` IN (%s);\n" % ids)
            f.write("INSERT INTO `atherion_toy_companion` (`Spell`,`Companion`) VALUES\n%s;\n" % ",\n".join(
                "(%d,%d)" % (k, c) for k in sorted(companions) for c in companions[k]))
            f.write("DELETE FROM `spell_script_names` WHERE `spell_id` IN (%s);\n" % ids)
            from retail_spell_ledger import FLAG_TOYS
            f.write("INSERT INTO `spell_script_names` (`spell_id`,`ScriptName`) VALUES\n%s;\n" % ",\n".join(
                "(%d,'%s')" % (k, "spell_atherion_flag_of_victory" if k in FLAG_TOYS else "spell_atherion_toy_companion")
                for k in sorted(companions)))
        if spell_parts:
            # a spell's parts cast with it on its targets; a part's auras removed with the spell's (a negative link)
            f.write("DELETE FROM `spell_part` WHERE `ID` IN (%s);\n" % ",".join(str(x) for x in sorted({a for a, _, _ in spell_parts})))
            f.write("INSERT INTO `spell_part` (`ID`,`PartID`) VALUES\n%s;\n" % ",\n".join(
                "(%d,%d)" % (a, b) for a, b, _ in spell_parts))
            auras = [(a, b) for a, b, aura in spell_parts if aura]
            if auras:
                f.write("DELETE FROM `spell_linked_spell` WHERE `spell_trigger` IN (%s) AND `spell_effect` IN (%s);\n" % (
                    ",".join(str(-a) for a, _ in auras), ",".join(str(-b) for _, b in auras)))
                f.write("INSERT INTO `spell_linked_spell` (`spell_trigger`,`spell_effect`,`type`,`comment`) VALUES\n%s;\n" % (
                    ",\n".join("(%d,%d,0,'retail spell part: its aura removed with the spell')" % (-a, -b) for a, b in auras)))
        if retail_interrupts:
            # (aura word 1, aura word 2, channel word 1, channel word 2) as retail's tables have them
            f.write("REPLACE INTO `spell_interrupt_retail` (`ID`,`AuraInterruptFlags`,`AuraInterruptFlags2`,"
                    "`ChannelInterruptFlags`,`ChannelInterruptFlags2`) VALUES\n%s;\n" % ",\n".join(
                        "(%d,%d,%d,%d,%d)" % ((sid,) + w) for sid, w in sorted(retail_interrupts.items())))
        if name == "toys" and positive:
            f.write("DELETE FROM `spell_custom_attr` WHERE `spell_id` IN (%s);\n" % ",".join(map(str, sorted(positive))))
            f.write("INSERT INTO `spell_custom_attr` (`spell_id`,`attributes`) VALUES\n%s;\n" % ",\n".join(
                "(%d,%d)" % kv for kv in sorted(positive.items())))
        if name == "toys" and parts:
            f.write("DELETE FROM `spell_linked_spell` WHERE `spell_trigger` IN (%s) AND `type` = 0;\n" % ",".join(
                str(-b) for b in sorted({b for b, _ in parts})))
            f.write("INSERT INTO `spell_linked_spell` (`spell_trigger`,`spell_effect`,`type`,`comment`) VALUES\n%s;\n" % ",\n".join(
                "(%d,%d,0,'Atherion toy: %s, gone with its buff')" % (-b, -p, ledger[str(p)].get("name", "").replace("'", "''"))
                for b, p in parts))
        f.write("COMMIT;\n")
    icon_ledger.save()
    lines = ["# Retail spells ported: %s" % name, "",
             "%d spells built (%d kept as 3.3.5 has them), %d icons, %d visual files." % (
                 len(records), sum(1 for k in ledger if int(k) in game_spells), len(icon_ids), len(files)),
             "%d spells whole in 3.3.5's record; %d with something 3.3.5's record cannot hold (below)." % (
                 sum(1 for r in report if not r[2]), sum(1 for r in report if r[2])),
             "Rows 3.3.5's tables had not, ported with them: %s; AreaGroup %d (retail's groups under our ids); "
             "OverrideSpellData %d (retail's override bars)." % (
                 ", ".join("%s %d" % (k, len(v)) for k, v in missing.items() if v), len(areas.used), len(bar_rows)), ""]
    for sid, sname, gaps, toys in report:
        if gaps:
            lines.append("- %d %s%s: %s" % (sid, sname, " (toy %s)" % ",".join(map(str, toys)) if toys else "", "; ".join(gaps)))
    with open(os.path.join(LEDGER_DIR, name + "-port.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[:5]))
    if name == "toys":
        print("toy buffs cancellable: %d; their parts gone with them: %d" % (len(positive), len(parts)))
    print(sql_path)


def appendix_name(table, held):
    """the first of a table's appendix names (<Table>.dbc, <Table>.2.dbc .. <Table>.16.dbc, as the client reads them)
    no other archive holds"""
    for n in range(1, 17):
        path = "DBFilesClient\\Atherion\\%s%s.dbc" % (table, "" if n == 1 else ".%d" % n)
        if path.lower() not in held:
            return path
    raise SystemExit("%s: all 16 appendices taken" % table)


def pack_set(name, archive):
    import glob
    import retail_cdn
    import storm
    from paths import GAME_DATA
    from retail_items import held_names
    data = json.load(open(os.path.join(WORK, "retail_spells_%s.json" % name), encoding="utf-8"))
    held = held_names([p for p in glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))
                       if os.path.basename(p).lower() != os.path.basename(archive).lower()])
    entries = [(appendix_name(table, held), bytes.fromhex(blob)) for table, blob in data["tables"].items()]
    for path, _ in entries:
        print("  " + path)
    retail_cdn.fetch(data["icons"].values())
    for icon, fdid in data["icons"].items():
        entries.append(("Interface\\Icons\\%s.blp" % icon, retail_cdn.read(fdid)))
    storm.write_archive(archive, entries)
    print("%s: %d tables, %d icons" % (archive, len(data["tables"]), len(data["icons"])))


def pack_files(name, archive):
    r"""the closure of the visuals' files, less what the game's archives (Data\Atherion\*.MPQ) hold already"""
    import glob
    import retail_files
    from paths import GAME_DATA
    from retail_items import held_names
    data = json.load(open(os.path.join(WORK, "retail_spells_%s.json" % name), encoding="utf-8"))
    closure = retail_files.Closure()
    for fdid, ext in data["files"].items():
        closure.add(int(fdid), ext)
    failed = closure.fetch()
    held = held_names([p for p in glob.glob(os.path.join(GAME_DATA, "Atherion", "*.MPQ"))
                       if os.path.basename(p).lower() != os.path.basename(archive).lower()])
    closure.files = {k: v for k, v in closure.files.items() if retail_files.name(k, v).lower() not in held}
    count, size = retail_files.pack(archive, closure)
    print("%s: %d files, %.1f MiB%s" % (archive, count, size / 1048576.0, "; %d not given" % len(failed) if failed else ""))


def main():
    args = sys.argv[1:]
    if args[:1] == ["build"] and len(args) == 2:
        build_set(args[1])
    elif args[:1] == ["pack"] and len(args) == 3:
        pack_set(args[1], args[2])
    elif args[:1] == ["files"] and len(args) == 3:
        pack_files(args[1], args[2])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()

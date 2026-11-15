#!/usr/bin/env python3
"""P19.I2 generator: the other-Ascension items of refs/parity/P19-items.tsv (zone ascension, kind differs).
Triage to what a Bronzebeard character can obtain at release stage 5 (p19_i2_reach.py: loot, vendors, quests,
crafting, Bronzebeard item tables, shop, Bloodforged), then set the fields of those items to the warcraft-reborn item
cache with the same field model as P19.I1 (p19_i1q7_gen.py); everything else stays as it is, with its reason in the
done TSV. Writes the SQL (one file per field group), the done TSV and the data-check expectations.

Read-only on its inputs. usage: p19_i2_gen.py <db export dir> <sql out dir> <work out dir>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collections  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import struct  # noqa: E402

import p19_i1q7_dbc as dbc  # noqa: E402
import p19_i2_reach as reach_mod  # noqa: E402
from p19_i1q7_common import (ITEM_SRC, LATER_WORDS, Spells, audit_rows, item_dbc, n, read_cache,  # noqa: E402
                             read_tsv)

DB, SQLDIR, WORK = sys.argv[1], sys.argv[2], sys.argv[3]
# mode i2b (owner rule 2026-11-14 "restore everything Ascension had"): the items I2 left alone (not obtainable,
# out of scope, open test items) get the Bronzebeard cache values too, in their own file set; I2's items are skipped
MODE = sys.argv[4] if len(sys.argv) > 4 else "i2"
os.makedirs(WORK, exist_ok=True)
PREFIX = "rev_20261126_71_bb_p19_i2b" if MODE == "i2b" else "rev_20261126_70_bb_p19_i2"

# ------------------------------------------------------------------ inputs
audit = audit_rows("P19-items.tsv")
audit_line = {}  # (id, field) -> line number in P19-items.tsv (header = 1)
targets = {}
for ln, r in enumerate(audit, start=2):
    audit_line[(r["id"], r["field"])] = ln
    if r["scope"] == "ok" and r["zone"] == "ascension" and r["kind"] == "differs":
        targets.setdefault(r["id"], r["zone"])
cache = read_cache("itemcache.tsv.gz")
items = read_tsv(f"{DB}/item_template.tsv", "entry")
hdr_cols = list(next(iter(items.values())).keys())
spells = Spells(read_tsv(f"{DB}/spell_dbc.tsv"))
GATED_Q = {r["id"]: r["kind"].split("_")[0] for r in audit_rows("P19-quests.tsv") if r["kind"] in ("phase_gated", "classic_gated", "na_gated")}
reach, why = reach_mod.compute(DB, spells, items, gated_quests=GATED_Q)
BF_CAT = {r["entry"]: r for r in read_tsv(f"{DB}/coa_bloodforged_catalogue.tsv")}


def bf_pairs(name_of):
    """(base, Bloodforged copy) pairs as AscensionBloodforged.cpp RaidMapOf matches them: entry 6000000 + base or
    + base % 100000, name "Bloodforged <base name>"."""
    out = set()
    for e2, nm in name_of.items():
        v = int(e2) - 6000000
        if v > 0 and nm.startswith("Bloodforged "):
            for b2 in {v, v % 100000}:
                if str(b2) in name_of and nm == "Bloodforged " + name_of[str(b2)]:
                    out.add((str(b2), e2))
    return out


OUR_NAMES = {e2: r["name"] for e2, r in items.items()}
PAIRS = bf_pairs(OUR_NAMES)
PAIRED = {x for p_ in PAIRS for x in p_}
IDBC = item_dbc()


def dbc_ids(name):
    try:
        nf, rs, recs, st = dbc.read(name)
    except FileNotFoundError:
        return None
    return {dbc.u32(r, 0) for r in recs}


DISPLAY = dbc_ids("ItemDisplayInfo.dbc")
ITEMSET = dbc_ids("ItemSet.dbc")
RPROP = dbc_ids("ItemRandomProperties.dbc")
RSUFFIX = dbc_ids("ItemRandomSuffix.dbc")
SSD = dbc_ids("ScalingStatDistribution.dbc")
GEMP = dbc_ids("GemProperties.dbc")
ENCH = dbc_ids("SpellItemEnchantment.dbc")
ILC = dbc_ids("ItemLimitCategory.dbc")
LOCK = dbc_ids("Lock.dbc")
FACTION = dbc_ids("Faction.dbc")
ENCH_T = collections.defaultdict(set)
for r in read_tsv(f"{DB}/item_enchantment_template.tsv"):
    ENCH_T[int(r["entry"])].add(int(r["ench"]))
PAGES = {int(r["ID"]) for r in read_tsv(f"{DB}/page_text.tsv")}
QUESTS = {int(r["ID"]) for r in read_tsv(f"{DB}/quest_template.tsv")}

# ItemStat.dbc ladders of the target items (native item scaling, AscensionItemLadder.cpp ParseRecord)
LADDER = collections.defaultdict(list)
want = {int(e) for e in targets}
with open(f"{dbc.DBCDIR}/ItemStat.dbc", "rb") as fh:
    head = fh.read(20)
    _, nrec, nf, rs, ss = struct.unpack("<4s4I", head)
    CH = 65536
    left = nrec
    while left:
        k = min(CH, left)
        buf = fh.read(k * rs)
        left -= k
        for i in range(k):
            off = i * rs
            item = struct.unpack_from("<I", buf, off + 4)[0]
            if item in want:
                w = struct.unpack_from("<39I", buf, off)
                LADDER[item].append(w)


def ladder_row(item, level):
    rows = sorted((w for w in LADDER.get(item, []) if 1 <= w[2] <= 80), key=lambda w: w[2])
    if not rows:
        return None
    lv = min(max(level, rows[0][2]), rows[-1][2])
    best = None
    for w in rows:
        if w[2] <= lv:
            best = w
    return best


def f32(u):
    return struct.unpack("<f", struct.pack("<I", u))[0]


def i32(u):
    return struct.unpack("<i", struct.pack("<I", u & 0xFFFFFFFF))[0]


# ------------------------------------------------------------------ scope
COA_ONLY_NAMES = ("Blood Soaked Vellum", "Beastmaster's", "Sigil of", "Skill Card", "Talent Skill Card")
TEST_NAMES = ("Test ", "Deprecated", "Z:DBCtoDB", "[MISSING ITEM NAME]", "QR ", "duplicate appearance", "Monster - ")


PHASE_ITEMS = {i: "Signet Ring of the Bronze Dragonflight, AQ40 quest chain (needs C'Thun)" for i in range(21196, 21211)}
PHASE_ITEMS.update({i: "Atiesh, Naxxramas legendary (needs Splinters of Atiesh)" for i in (22589, 22630, 22631, 22632)})


def scope_of(e, b, c):
    name = c["name"]
    if any(name.startswith(p) or p in name for p in TEST_NAMES):
        return "open", "test/placeholder item (name)"
    if any(name.startswith(p) for p in COA_ONLY_NAMES):
        return "out", "CoA-only collectible (Conquest of Azeroth classes/skill cards), N/A-BB"
    if LATER_WORDS.search(name):
        return "out", "phase-gated (name names BWL/AQ/Naxx content)"
    if int(e) in PHASE_ITEMS:
        return "out", f"phase-gated: {PHASE_ITEMS[int(e)]}"
    if "Atiesh" in name:
        return "out", "phase-gated: Atiesh, Naxxramas legendary (needs Splinters of Atiesh)"
    s = reach.get(e, "none")
    if s != "ok" and (int(n(c["ItemLevel"])) > 92 or int(n(c["RequiredLevel"])) > 60):
        # I1 rule for items without an in-scope source; an in-scope Bronzebeard source wins (Crow's Cache gives item
        # level 95 Bloodforged gear on live, the Soulhound mount is item level 99)
        return "out", "TBC/WotLK: item level above Naxxramas (92) or required level above 60, no in-scope source"
    if s == "ok":
        return "in", f"obtainable: {why.get(e, '')}"
    if s == "phase":
        return "out", f"phase-gated: only source after stage 5 ({why.get(e, '')})"
    if s == "classic":
        return "out", f"TBC/WotLK: only source is Outland/Northrend content ({why.get(e, '')})"
    if s == "na":
        return "out", f"N/A-BB map source ({why.get(e, '')})"
    return "kept", ("not obtainable on Bronzebeard: no source in our DB (loot, vendor, quest, crafting, Bronzebeard "
                    "caches/bazaar/challenges, shop, Bloodforged, Worldforged) - another Ascension realm's item")


# ------------------------------------------------------------------ field model
# fields kept although live differs (owner decision rows in docs/OWNER-DECISIONS.md)
KEEP_FIELDS = {("200001", "RequiredLevel"): "P19-I2e: P20 shop service potion usable below 60 (bb-P20-service-potions)",
               ("910200", "RequiredLevel"): "P19-I2e: P20 shop service potion usable below 60 (bb-P20-service-potions)",
               ("2021814", "RequiredLevel"): "P19-I2g: Dungeon Spoils open below level 15 (dungeon-spoils-below-pool-level-8541)",
               # gate 7: the live cache row carries the typo "Scrlet"; rev_20261102_421 (#9854) fixed it and
               # item-scarlet-lieutenants-legplates-name-9854 guards the fix
               ("4050846", "name"): "gate 7: live cache typo 'Scrlet', fixed by rev_20261102_421 (item-scarlet-lieutenants-legplates-name-9854)"}
# D-019 (we are Warcraft Reborn, never CoA branding): a cache name/description that would bring a CoA-branded text
# into a row whose text is unbranded is kept as ours (gate 7: 97318 description, 919290/919291 names;
# bb-Z01-no-conquest-of-azeroth-world-texts guards every world text)
BRANDING = ("Conquest of Azeroth", "Descension")


def branded(v):
    return any(w in (v or "") for w in BRANDING)
# spell slots kept although live differs: the server implements the item through its own spell. Bloody Jar 777999:
# live sent 200168 ("Use Item Dummy!", the server did the work); ours is the item-targeting Bloodforge 9977999 that
# AscensionBloodforging.cpp (BloodyJarSpell) and spell_ascension_bloody_jar need (bloody-jar-conversion,
# bloody-jar-confirmation). P19-I2h
KEEP_SPELLS = {"777999": "P19-I2h: Bloody Jar casts the server's item-targeting Bloodforge 9977999 (AscensionBloodforging.cpp)"}
DBC_ENFORCED = {"class": 0, "subclass": 1, "SoundOverrideSubclass": 2, "Material": 3, "displayid": 4, "InventoryType": 5,
                "sheath": 6}
GROUP = {}
for c in ("name", "description", "Quality", "ItemLevel", "RequiredLevel", "class", "subclass", "InventoryType",
          "SoundOverrideSubclass", "Material", "sheath", "displayid", "AllowableClass", "AllowableRace", "Flags",
          "FlagsExtra", "maxcount", "stackable", "ContainerSlots", "BagFamily", "RequiredSkill", "RequiredSkillRank",
          "requiredspell", "requiredhonorrank", "RequiredCityRank", "RequiredReputationFaction", "RequiredReputationRank",
          "PageText", "LanguageID", "PageMaterial", "startquest", "lockid", "area", "Map", "TotemCategory", "duration",
          "ItemLimitCategory", "HolidayId"):
    GROUP[c] = "02_identity"
for c in [f"stat_type{i}" for i in range(1, 11)] + [f"stat_value{i}" for i in range(1, 11)] + [
        "ScalingStatDistribution", "ScalingStatValue", "armor", "holy_res", "fire_res", "nature_res", "frost_res",
        "shadow_res", "arcane_res", "block", "ArmorDamageModifier", "RandomProperty", "RandomSuffix", "socketColor_1",
        "socketContent_1", "socketColor_2", "socketContent_2", "socketColor_3", "socketContent_3", "socketBonus",
        "GemProperties"]:
    GROUP[c] = "03_stats_armor"
for c in ("dmg_min1", "dmg_max1", "dmg_type1", "dmg_min2", "dmg_max2", "dmg_type2", "delay", "ammo_type", "RangedModRange"):
    GROUP[c] = "04_damage"
for k in range(1, 6):
    for f in ("spellid", "spelltrigger", "spellcharges", "spellcooldown", "spellcategory", "spellcategorycooldown",
              "spellppmRate"):
        GROUP[f"{f}_{k}"] = "05_spells"
GROUP["bonding"] = "06_bonding"
GROUP["BuyPrice"] = GROUP["SellPrice"] = "07_prices"
for c in ("MaxDurability", "RequiredDisenchantSkill", "itemset"):
    GROUP[c] = "08_set_durability_disenchant"
TITLES = {"01_missing_items": "missing item templates restored from the live Bronzebeard item cache",
          "02_identity": "name, description, quality, item level, required level, class/subclass, restrictions, flags",
          "03_stats_armor": "stats, armor, resistances, block, random properties, sockets",
          "04_damage": "weapon damage, speed and ammo",
          "05_spells": "item spells, their triggers, charges and cooldowns",
          "06_bonding": "bonding",
          "07_prices": "sell and buy price",
          "08_set_durability_disenchant": "item set, durability and disenchant skill"}
AUDIT_FIELD = {}  # item_template column -> audit field name
for c in GROUP:
    AUDIT_FIELD[c] = c
for i in range(1, 11):
    AUDIT_FIELD[f"stat_type{i}"] = AUDIT_FIELD[f"stat_value{i}"] = "stats"
for c in ("dmg_min1", "dmg_max1", "dmg_type1", "dmg_min2", "dmg_max2", "dmg_type2"):
    AUDIT_FIELD[c] = "damage"
for k in range(1, 6):
    for f in ("spellid", "spelltrigger", "spellcharges", "spellcooldown", "spellcategory", "spellcategorycooldown",
              "spellppmRate"):
        AUDIT_FIELD[f"{f}_{k}"] = "spells"
TEXT = {"name", "description"}
FLOAT = {"dmg_min1", "dmg_max1", "dmg_min2", "dmg_max2", "RangedModRange", "ArmorDamageModifier"}
DAMAGE = {"dmg_min1", "dmg_max1", "dmg_min2", "dmg_max2"}
COMPARE = [c for c in GROUP if c in cache[next(iter(cache))] and c in hdr_cols and not c.startswith("spellppmRate")]


def num(v):
    v = n(v)
    try:
        return float(v) if "." in v or "e" in v else int(v)
    except ValueError:
        return 0


def same(c, a, b):
    if c in TEXT:
        # parity text form (parity.py txt, CoAGameplayTest QuestParityText): texts that differ only in whitespace,
        # quote style or $B are equal
        return parity_txt(a) == parity_txt(b)
    if c in DAMAGE:
        # the cache TSV carries weapon damage rounded to whole numbers (17,171 of 18,866 fractional damages of ours
        # are exactly their rounding there): ours matches when it rounds to the cached value
        a_, b_ = float(n(a)), float(n(b))
        return abs(a_ - b_) < 1e-3 or a_ == math.floor(b_ + 0.5) or a_ == round(b_)
    if c in FLOAT:
        return abs(float(n(a)) - float(n(b))) < 1e-3
    return (num(a) & 0xFFFFFFFF if isinstance(num(a), int) else num(a)) == \
        (num(b) & 0xFFFFFFFF if isinstance(num(b), int) else num(b))


def parity_txt(v):
    """parity.py txt()"""
    v = (v or "").replace("\\n", "\n").replace("\r", "")
    v = re.sub(r"\$[bB]", " ", v)
    v = re.sub(r"\$([A-Za-z])", lambda m: "$" + m.group(1).lower(), v)
    v = v.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("…", "...")
    return re.sub(r"\s+", " ", v).strip()


def stock_bits_equal(c, a, b):
    mask = 0x5FF if c == "AllowableClass" else 0x7FF
    na, nb = (int(n(a)) & 0xFFFFFFFF) & mask, (int(n(b)) & 0xFFFFFFFF) & mask
    na, nb = (mask if na in (0, mask) else na), (mask if nb in (0, mask) else nb)
    return na == nb


def valid_ref(c, v):
    """None if fine, else the reason the cached value cannot be used here."""
    if c in TEXT or c in FLOAT:
        return None
    v = int(float(n(v)))
    if v in (0, -1):
        return None
    chk = {"displayid": (DISPLAY, "ItemDisplayInfo.dbc"), "itemset": (ITEMSET, "ItemSet.dbc"),
           "ScalingStatDistribution": (SSD, "ScalingStatDistribution.dbc"), "GemProperties": (GEMP, "GemProperties.dbc"),
           "socketBonus": (ENCH, "SpellItemEnchantment.dbc"), "ItemLimitCategory": (ILC, "ItemLimitCategory.dbc"),
           "lockid": (LOCK, "Lock.dbc"), "RequiredReputationFaction": (FACTION, "Faction.dbc")}
    if c in chk:
        ids, nm = chk[c]
        if ids is not None and v not in ids:
            return f"{c} {v} not in our {nm}"
    if c == "requiredspell" and not spells.exists(v):
        return f"requiredspell {v} not in our Spell.dbc/spell_dbc"
    if c == "PageText" and v not in PAGES:
        return f"PageText {v} has no page_text row"
    if c == "startquest" and v not in QUESTS:
        return f"startquest {v} has no quest_template row"
    if c == "RandomProperty":
        ok = (v in ENCH_T and any(x in RPROP for x in ENCH_T[v])) if RPROP is not None else v in ENCH_T
        if not ok and not (v not in ENCH_T and RPROP and v in RPROP):
            return f"RandomProperty {v} not in item_enchantment_template/ItemRandomProperties.dbc"
    if c == "RandomSuffix":
        if not (v in ENCH_T and (RSUFFIX is None or any(x in RSUFFIX for x in ENCH_T[v]))):
            return f"RandomSuffix {v} not in item_enchantment_template/ItemRandomSuffix.dbc"
    return None


def sql_val(c, v):
    if c in TEXT:
        return "'" + (v or "").replace("\\", "\\\\").replace("'", "''") + "'"
    if c in FLOAT:
        f = float(n(v))
        return repr(round(f, 6)) if f != int(f) else str(int(f))
    return str(int(float(n(v))))


# ------------------------------------------------------------------ decide
changes = collections.defaultdict(list)  # group -> [(entry, {col: val}, comment)]
done = []  # rows for the done TSV
expect = {}  # entry -> {field: value as the server must now send it}
open_fields = collections.Counter()
fixed_fields = collections.Counter()
equiv_fields = collections.Counter()
scope_counts = collections.Counter()
ladder_report = collections.Counter()
ladder_rows = []
inserts = []
bf_updates = []


def audit_ref(e, fld):
    ln = audit_line.get((e, fld))
    return f"P19-items.tsv:{ln}" if ln else "P19-items.tsv"


def server_spells(slots):
    """What SendItemQuerySingleResponse sends for these raw slots."""
    out = {}
    for k, (sid, trig, ch, cd, cat, ccd) in enumerate(slots, start=1):
        info = spells.info.get(sid) if sid > 0 else None
        if not info:
            out.update({f"spellid_{k}": 0, f"spelltrigger_{k}": 0, f"spellcharges_{k}": 0, f"spellcooldown_{k}": -1,
                        f"spellcategory_{k}": 0, f"spellcategorycooldown_{k}": -1})
            continue
        out.update({f"spellid_{k}": sid, f"spelltrigger_{k}": trig, f"spellcharges_{k}": ch})
        if cd >= 0 or ccd >= 0:
            out.update({f"spellcooldown_{k}": cd, f"spellcategory_{k}": cat, f"spellcategorycooldown_{k}": ccd})
        # else: the server sends its SpellInfo cooldowns (Spell.dbc after spell_dbc and SpellInfo corrections),
        # which the DataDir file alone does not give (Gatorbite Axe 1567730: file 0, server 15000/30000); not compared
    return out


def finish_expect(exp, c):
    """What the item query must now carry, in the field names ItemQueryFields (CoAGameplayTest.cpp) uses."""
    out = {}
    stat_cols = [f"stat_type{i}" for i in range(1, 11)] + [f"stat_value{i}" for i in range(1, 11)]
    if all(k in exp for k in stat_cols):
        out["stats"] = ",".join(sorted(f"{int(n(c[f'stat_type{i}']))}:{int(n(c[f'stat_value{i}']))}"
                                       for i in range(1, 11) if int(n(c[f"stat_value{i}"])) != 0))
    for k, v in exp.items():
        if k in stat_cols or k in ("AllowableClass", "AllowableRace"):
            continue
        if not k.startswith("spell") and valid_ref(k, str(v)):
            continue  # AC zeroes a reference it cannot resolve; such a field is not comparable
        if k == "RandomProperty" and int(n(v)) == -1:
            v = "0"  # ObjectMgr::LoadItemTemplates turns -1 into 0
        out[k] = n(str(v)) if k not in TEXT else v
    return out


def slots_of(r):
    return [(int(n(r.get(f"spellid_{k}"))), int(n(r.get(f"spelltrigger_{k}"))), int(n(r.get(f"spellcharges_{k}"))),
             int(n(r.get(f"spellcooldown_{k}"))), int(n(r.get(f"spellcategory_{k}"))),
             int(n(r.get(f"spellcategorycooldown_{k}")))) for k in range(1, 6)]


def norm_slots(sl):
    return [s if s[0] > 0 else (0, 0, 0, -1, 0, -1) for s in sl]


for e in sorted(targets, key=int):
    b = targets[e]
    c = cache.get(e)
    if not c:
        if MODE == "i2b":
            done.append(dict(id=e, status="kept (not in cache)", name=items.get(e, {}).get("name", ""), fields="*",
                             change_or_reason="not in the Bronzebeard cache", sql="", source="", proof=""))
        continue
    st, reason = scope_of(e, b, c)
    scope_counts[(b, st)] += 1
    src = f"itemcache.tsv.gz row {c['_row']}"
    if MODE == "i2b":
        if st == "in":
            done.append(dict(id=e, status="in I2", name=c["name"], fields="*", change_or_reason=reason,
                             sql="rev_20261126_70_bb_p19_i2_*", source=src, proof="bb-P19-I2-item-query-matches-cache"))
            continue
        # values as live sent them; availability (loot, vendors, phase gates) is not touched
        reason = f"I2b ({st}): {reason}"
        st = "in"
    if st != "in":
        done.append(dict(id=e, status={"out": "out-of-scope", "kept": "kept (not obtainable)"}.get(st, "open"),
                         name=c["name"], fields="*",
                         change_or_reason=reason, sql="", source=src, proof=""))
        continue
    if b == "missing":
        bad = [x for x in (valid_ref(col, c.get(col)) for col in COMPARE if col in c) if x]
        sl = slots_of(c)
        bad += [f"spell {s[0]} not in our Spell.dbc/spell_dbc" for s in sl if s[0] > 0 and not spells.exists(s[0])]
        bad += [f"{col}: live text is CoA-branded (D-019)" for col in ("name", "description") if branded(c.get(col))]
        if bad:
            done.append(dict(id=e, status="open", name=c["name"], fields="item_template", change_or_reason="; ".join(bad),
                             sql="", source=src, proof=""))
            continue
        cols = {col: c[col] for col in COMPARE if col in c}
        for k in range(1, 6):
            if sl[k - 1][0] <= 0:
                for f, v in zip(("spellid", "spelltrigger", "spellcharges", "spellcooldown", "spellcategory",
                                 "spellcategorycooldown"), (0, 0, 0, -1, 0, -1)):
                    cols[f"{f}_{k}"] = str(v)
        inserts.append((e, cols, f"{c['name']}: {audit_ref(e, 'item_template')} {src}"))
        exp = {col: c[col] for col in COMPARE if col in c and not col.startswith("spell")}
        exp.update(server_spells(norm_slots(sl)))
        if int(e) in IDBC:  # the server enforces the client Item.dbc row for these columns
            for col, idx in DBC_ENFORCED.items():
                if col in exp and not same(col, exp[col], str(IDBC[int(e)][idx])):
                    del exp[col]
        expect[e] = finish_expect(exp, c)
        done.append(dict(id=e, status="restored", name=c["name"], fields="item_template",
                         change_or_reason=f"template from cache ({reason})", sql=f"{PREFIX}_01_missing_items.sql",
                         source=src, proof="bb-P19-I2-item-query-matches-cache"))
        fixed_fields["item_template(missing)"] += 1
        continue

    reason_scope = reason
    d = items[e]
    per_group = collections.defaultdict(dict)
    notes = collections.defaultdict(list)
    exp = {}
    in_dbc = IDBC.get(int(e))
    for col in COMPARE:
        if col.startswith("spell"):
            continue
        a, ours = c.get(col), d.get(col)
        fld = AUDIT_FIELD.get(col, col)
        if col in DBC_ENFORCED and in_dbc is not None:
            sent = in_dbc[DBC_ENFORCED[col]]
            if not same(col, a, str(sent)):
                if not same(col, a, ours):
                    open_fields[col] += 1
                    notes["open"].append(f"{col}: live {n(a)}, client Item.dbc {sent} (server enforces Item.dbc)")
            else:
                exp[col] = a
                if not same(col, a, ours):
                    equiv_fields[col] += 1
            continue
        if (e, col) in KEEP_FIELDS and not same(col, a, ours):
            open_fields[col] += 1
            notes["kept"].append(f"{col}: live {n(a)}, ours {n(ours)}; kept ({KEEP_FIELDS[(e, col)]})")
            continue
        if col in ("name", "description") and branded(a) and not branded(ours):
            open_fields[col] += 1
            notes["kept"].append(f"{col}: live {a!r} is CoA-branded, ours unbranded; kept (D-019, gate 7)")
            continue
        if col == "Flags" and (int(n(ours)) & 4) and not (int(n(a)) & 4):
            # ITEM_FLAG_HAS_LOOT is server-side: live clients never saw it, but AC opens containers only with it
            # (Dungeon Spoils 2021814, Cache of the Blood God 1400023): keep the bit, take the rest from the cache
            a = str((int(n(a)) & 0xFFFFFFFF) | 4)
        if col in ("AllowableClass", "AllowableRace"):
            if stock_bits_equal(col, a, ours):
                continue
        if col == "RequiredLevel" and d.get("ScriptName") == "item_ascension_prestigious_cache":
            continue
        if col == "name" and not same(col, a, ours) and (
                (ours.startswith("Bloodforged ") and not (a or "").startswith("Bloodforged ")) or e in PAIRED):
            # IsBloodforged (name prefix) and the base/copy name pairs drive Bloodforged drops and conversion:
            # a rename is taken only when the cache keeps every pair of this item
            names = dict(OUR_NAMES)
            for x in {y for p_ in PAIRS if e in p_ for y in p_} | {e}:
                if x in cache:
                    names[x] = cache[x]["name"]
            mine = {p_ for p_ in PAIRS if e in p_}
            if (ours.startswith("Bloodforged ") and not (a or "").startswith("Bloodforged ")) or                     not mine <= bf_pairs({x: names[x] for x in {y for p_ in mine for y in p_} | {e}}):
                open_fields[col] += 1
                notes["kept"].append(f"name: live {a!r} would break the Bloodforged name marker/pair; kept")
                continue
        if col == "description" and "Bloodforged" in (ours or "") and "Bloodforged" not in (a or ""):
            open_fields[col] += 1
            notes["kept"].append("description: our Bloodforged marker drives IsBloodforged, kept")
            continue
        if col == "description" and (ours or "").startswith("@Worldforged@") and not (a or "").startswith("@Worldforged@"):
            open_fields[col] += 1
            notes["kept"].append("description: our @Worldforged@ marker drives Worldforged handling, kept")
            continue
        if same(col, a, ours):
            if col not in ("AllowableClass", "AllowableRace"):
                exp[col] = a
            continue
        bad = valid_ref(col, a)
        if bad:
            open_fields[col] += 1
            notes["open"].append(bad)
            continue
        per_group[GROUP[col]][col] = a
        if col not in ("AllowableClass", "AllowableRace"):
            exp[col] = a
        fixed_fields[fld] += 1
    # spells, slot for slot
    cs, ds = norm_slots(slots_of(c)), norm_slots(slots_of(d))
    if e in KEEP_SPELLS and cs != ds:
        cs = list(ds)
        open_fields["spells"] += 1
        notes["kept"].append(f"spells: live {[s[0] for s in norm_slots(slots_of(c)) if s[0] > 0]}, ours "
                             f"{[s[0] for s in ds if s[0] > 0]}; kept ({KEEP_SPELLS[e]})")
    for k, (sl, ol) in enumerate(zip(cs, ds)):
        # live sent charges 0 where ours is negative on the same spell: negative charges make the server consume the
        # item when they run out (Item::SetSpellCharges / Player::DestroyItemCount), 0 would keep it forever
        # (quest-1660064-razor-hill-pools-fill-pitcher-7548: the empty pitcher must be used up). Kept: P19-I2d
        if sl[0] == ol[0] and sl[0] > 0 and sl[2] == 0 and ol[2] < 0:
            cs[k] = sl = (sl[0], sl[1], ol[2], sl[3], sl[4], sl[5])
            open_fields["spells"] += 1
            notes["kept"].append(f"spells: slot {k + 1} live charges 0, ours {ol[2]} (consumed on use); kept (P19-I2d)")
        # live sent cooldown 0/0 where ours is -1/-1 (= the Spell.dbc cooldown) on a use spell that has a Spell.dbc
        # cooldown: written raw, 0/0 would remove the cooldown on the server too (Player::AddSpellAndCategoryCooldowns
        # uses the template value when >= 0). Kept: owner decision P19-I2c
        info = spells.info.get(sl[0]) if sl[0] > 0 else None
        if sl[:3] == ol[:3] and sl[1] == 0 and (sl[3], sl[5]) == (0, 0) and (ol[3], ol[5]) == (-1, -1) and info \
                and (info["rec"] or info["catrec"]):
            cs[k] = ol
            open_fields["spells"] += 1
            notes["kept"].append(f"spells: slot {k + 1} live cooldown 0/0, ours -1/-1 = Spell.dbc {info['rec']}/"
                                 f"{info['catrec']} ms; kept (P19-I2c)")
    if cs != ds:
        missing_sp = [s[0] for s in cs if s[0] > 0 and not spells.exists(s[0])]
        teaches = lambda sl: [s[0] for s in sl if s[0] > 0 and s[1] == 6]  # noqa: E731
        if missing_sp:
            open_fields["spells"] += 1
            notes["open"].append(f"spells: live spell(s) {missing_sp} not in our Spell.dbc/spell_dbc")
        elif int(n(c["class"])) == 9 and teaches(cs) != teaches(ds):
            # a recipe whose live row teaches another or no recipe spell (Tough Scorpid patterns 8395/8400/8402):
            # following it would break the pattern here, so ours stays and the row is open for review
            open_fields["spells"] += 1
            notes["kept"].append(f"spells: live recipe row teaches {teaches(cs) or 'nothing'}, ours {teaches(ds)}; "
                                 "kept so the pattern still teaches its own recipe (review)")
        else:
            for k, (sl, ol, raw) in enumerate(zip(cs, ds, slots_of(d)), start=1):
                if sl == ol:
                    continue
                for f, v, w in zip(("spellid", "spelltrigger", "spellcharges", "spellcooldown", "spellcategory",
                                    "spellcategorycooldown"), sl, raw):
                    if v != w:
                        per_group["05_spells"][f"{f}_{k}"] = str(v)
            exp.update(server_spells(cs))
            fixed_fields["spells"] += 1
    else:
        exp.update(server_spells(ds))
    # native scaling ladder at the cached item level (AscensionItemLadder.cpp)
    lad = ladder_row(int(e), int(n(c["ItemLevel"])))
    if lad is not None:
        stats = sorted((lad[3 + 2 * i], i32(lad[4 + 2 * i])) for i in range(10) if lad[3 + 2 * i] or lad[4 + 2 * i])
        cst = sorted((int(n(c[f"stat_type{i}"])), int(n(c[f"stat_value{i}"]))) for i in range(1, 11)
                     if int(n(c[f"stat_value{i}"])) != 0)
        armor_c = int(n(c["armor"]))
        flip = armor_c == lad[28] and armor_c != lad[27]
        res = {"stats": stats == cst,
               "armor": armor_c == (lad[28] if flip else lad[27]),
               "damage": all(abs(f32(lad[23 + j]) - float(n(c[k]))) < 0.51 for j, k in
                             enumerate(("dmg_min1", "dmg_max1", "dmg_min2", "dmg_max2"))),
               "block": lad[35] == int(n(c["block"])),
               "RequiredLevel": lad[37] == int(n(c["RequiredLevel"])),
               "SellPrice": lad[38] == int(n(c["SellPrice"]))}
        for k, v in res.items():
            ladder_report[(k, v)] += 1
        ladder_rows.append((e, lad[2], res))
    expect[e] = finish_expect(exp, c)
    files = []
    if e in BF_CAT:
        # AscensionBloodforged.cpp disables every Bloodforged drop when a catalogue row's quality / required level /
        # item level differs from the template ("template mismatch"): the catalogue row follows the template
        cat = BF_CAT[e]
        new = {"quality": n(per_group["02_identity"].get("Quality", d["Quality"])),
               "required_level": n(per_group["02_identity"].get("RequiredLevel", d["RequiredLevel"])),
               "item_level": n(per_group["02_identity"].get("ItemLevel", d["ItemLevel"]))}
        diff = {k: v for k, v in new.items() if n(cat[k]) != v}
        if diff:
            bf_updates.append((e, diff, f"{c['name']}: follows item_template (P19.I2 {PREFIX}_02_identity.sql)"))
            files.append(f"{PREFIX}_09_bloodforged_catalogue.sql")
    for g, cols in per_group.items():
        if cols:
            flds = sorted({AUDIT_FIELD.get(x, x) for x in cols})
            refs = ",".join(str(audit_line.get((e, f), "-")) for f in flds)
            changes[g].append((e, cols, f"{c['name']}: {'/'.join(flds)}, P19-items.tsv:{refs} {src}"))
            files.append(f"{PREFIX}_{g}.sql")
    status = "fixed" if files else ("open" if notes["open"] else "kept (review)" if notes["kept"] else "equivalent")
    if files and notes["open"]:
        status = "fixed (part open)"
    reason = "; ".join(notes["open"] + notes["kept"])
    done.append(dict(id=e, status=status, name=c["name"], scope=reason_scope,
                     fields=",".join(sorted({AUDIT_FIELD.get(x, x) for cols in per_group.values() for x in cols})),
                     change_or_reason=reason or ("set to the cache values" if files else
                                                 "server already sends the cache value (Item.dbc enforced / cooldown -1)"),
                     sql=",".join(files), source=src, proof=("bb-P19-I2b-item-query-matches-cache" if MODE == "i2b" else "bb-P19-I2-item-query-matches-cache") if files else ""))

# ------------------------------------------------------------------ write SQL
HEAD = ("-- Bronzebeard P19.I2: {title} of other-Ascension items as live Bronzebeard sent them\n"
        "-- Source: " + ITEM_SRC + " (what live Bronzebeard clients were sent,\n"
        "-- SMSG_ITEM_QUERY_SINGLE_RESPONSE), row per statement. Fixes refs/parity/P19-items.tsv rows (line per statement).\n"
        "-- In scope only: Ascension-range items a Bronzebeard character can obtain at release stage 5 (Classic gate, not\n"
        "-- CoA-only): loot, vendors, quests, crafting, Bronzebeard caches/bazaar/challenges, shop, Bloodforged, Worldforged;\n"
        "-- every other row is listed with its reason in refs/parity/P19-I2-done.tsv.\n"
        "-- Idempotent: {idem}.\n")
if MODE == "i2b":
    HEAD = ("-- Bronzebeard P19.I2b: {title} of other-Ascension items as live Bronzebeard sent them\n"
            "-- Source: " + ITEM_SRC + " (what live Bronzebeard clients were sent,\n"
            "-- SMSG_ITEM_QUERY_SINGLE_RESPONSE), row per statement. Fixes refs/parity/P19-items.tsv rows (line per statement).\n"
            "-- Owner rule 2026-11-14 (restore everything Ascension had): the items P19.I2 left alone - not obtainable here,\n"
            "-- out of scope (CoA collectibles, phase-gated, TBC/WotLK) and test items - take the cache values too. Only item\n"
            "-- fields change; no loot, vendor or phase gate does (D-022). Status per item: refs/parity/P19-I2b-done.tsv.\n"
            "-- Idempotent: {idem}.\n")
os.makedirs(SQLDIR, exist_ok=True)
for g, rows in sorted(changes.items()):
    with open(f"{SQLDIR}/{PREFIX}_{g}.sql", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HEAD.format(title=TITLES[g], idem="every statement sets the cached value"))
        for e, cols, cm in rows:
            sets = ", ".join(f"`{k}` = {sql_val(k, v)}" for k, v in sorted(cols.items(), key=lambda kv: hdr_cols.index(kv[0])))
            fh.write(f"UPDATE `item_template` SET {sets} WHERE `entry` = {e}; -- {cm}\n".replace("\n-- ", "\n-- "))
if bf_updates:
    with open(f"{SQLDIR}/{PREFIX}_09_bloodforged_catalogue.sql", "w", encoding="utf-8", newline="\n") as fh:
        fh.write("-- Bronzebeard P19.I2: coa_bloodforged_catalogue rows of items whose quality / required level / item level\n"
                 "-- this batch set to the live Bronzebeard item cache. AscensionBloodforged.cpp loads the catalogue only when\n"
                 "-- each row equals its item_template (else 'Bloodforged disabled: template mismatch'), so the rows follow.\n"
                 "-- Idempotent: every statement sets the template value.\n")
        for e, diff, cm in bf_updates:
            sets = ", ".join(f"`{k}` = {v}" for k, v in diff.items())
            fh.write(f"UPDATE `coa_bloodforged_catalogue` SET {sets} WHERE `entry` = {e}; -- {cm}\n")
if inserts:
    with open(f"{SQLDIR}/{PREFIX}_01_missing_items.sql", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(HEAD.format(title=TITLES["01_missing_items"], idem="DELETE + INSERT per entry"))
        fh.write("-- Columns the cache does not carry (BuyCount, ScriptName, DisenchantID, FoodType, loot money, flagsCustom,\n"
                 "-- spellppmRate) keep the table defaults.\n")
        for e, cols, cm in inserts:
            ks = sorted(cols)
            fh.write(f"-- {cm}\n")
            fh.write(f"DELETE FROM `item_template` WHERE `entry` = {e};\n")
            fh.write("INSERT INTO `item_template` (`entry`, " + ", ".join(f"`{k}`" for k in ks) + ") VALUES ("
                     + e + ", " + ", ".join(sql_val(k, cols[k]) for k in ks) + ");\n")

with open(f"{WORK}/{MODE}-done.tsv", "w", encoding="utf-8", newline="\n") as fh:
    keys = ["id", "status", "name", "scope", "fields", "change_or_reason", "sql", "source", "proof"]
    fh.write("\t".join(keys) + "\n")
    for r in done:
        fh.write("\t".join(str(r.get(k, r["change_or_reason"] if k == "scope" else "")).replace("\t", " ")
                           for k in keys) + "\n")
json.dump(expect, open(f"{WORK}/{MODE}-expect.json", "w"))
json.dump({"ladder": ladder_rows}, open(f"{WORK}/{MODE}-ladder.json", "w"))
print("scope", sorted(scope_counts.items()))
print("status", collections.Counter(r["status"] for r in done).most_common())
print("fixed fields", fixed_fields.most_common())
print("open fields", open_fields.most_common())
print("equivalent fields", equiv_fields.most_common())
print("ladder at cached item level", sorted(ladder_report.items()))
print("inserts", len(inserts), "updates", {g: len(v) for g, v in changes.items()}, "bloodforged catalogue", len(bf_updates))

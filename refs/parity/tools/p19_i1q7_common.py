"""P19.I1 + Q7 shared loaders (read-only on every input).

Inputs: a SELECT-only TSV export of a world DB (export_db.sh), the server DataDir DBCs, the Bronzebeard caches
(refs-data, parsed as data) and the audit TSVs (refs/parity/P19-items.tsv, P19-quests.tsv).
"""
import collections
import csv
import gzip
import os
import re
import struct
import sys

csv.field_size_limit(1 << 30)
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import p19_i1q7_dbc as dbc  # noqa: E402

REPO = "/mnt/e/Bronzebeard/repo"
REFS = "/mnt/e/Bronzebeard/refs-data"
WCR = f"{REFS}/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn"
ACDB = f"{REPO}/core/azerothcore-wotlk-coa/data/sql/base/db_world"
ITEM_SRC = "ascension-data/cachedata/by-mode/warcraft-reborn/itemcache.tsv.gz"
QUEST_SRC = "ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz"

STAGE5_LATER = {469: "BWL", 509: "AQ20", 531: "AQ40", 533: "Naxxramas"}
LATER_WORDS = re.compile(r"Blackwing|Ahn'Qiraj|Naxxramas|Nefarian|Nefarius|C'Thun|Kel'Thuzad|Qiraji|Vaelastrasz|Ossirian", re.I)
NA_MAPS = set(range(920, 935)) | {1177, 800, 951, 1171} | set(range(806, 810)) | set(range(900, 911)) | set(range(938, 942)) \
    | set(range(959, 973)) | set(range(1199, 1202)) | set(range(1758, 1807)) | set(range(1900, 1913)) | set(range(1686, 1758)) \
    | set(range(980, 987)) | {1007, 1008, 1134, 1401, 1402, 1403, 1504, 1552, 1683, 1684}


def n(v):
    """Numeric normal form used by parity.py."""
    v = (v or "").strip()
    if v == "":
        return "0"
    try:
        f = float(v)
        return str(int(f)) if f == int(f) else repr(f)
    except ValueError:
        return v


def read_cache(name):
    rows = {}
    with gzip.open(f"{WCR}/{name}", "rt", encoding="utf-8", errors="replace", newline="") as fh:
        rd = csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
        for i, r in enumerate(rd, start=2):
            r["_row"] = i
            rows[r["entry"]] = r
    return rows


def read_tsv(path, key=None, keep=None):
    rows = []
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        ki = hdr.index(key) if key else None
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) != len(hdr):
                continue
            if keep is not None and p[ki] not in keep:
                continue
            rows.append(dict(zip(hdr, p)))
    if key:
        return {r[key]: r for r in rows}
    return rows


def audit_rows(name):
    with open(f"{REPO}/refs/parity/{name}", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE))


def acdb_ids(table):
    ids = set()
    with open(os.path.join(ACDB, table + ".sql"), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("("):
                ids.add(line[1:20].split(",")[0].strip())
    return ids


# ------------------------------------------------------------------ DBCs
class Spells:
    """Spell.dbc (server DataDir) + spell_dbc rows: existence, cooldowns, created items, learned spells."""

    def __init__(self, spell_dbc_rows):
        nf, rs, recs, st = dbc.read("Spell.dbc")
        self.info = {}
        for r in recs:
            sid = dbc.u32(r, 0)
            eff = [dbc.u32(r, 71 + k) for k in range(3)]
            self.info[sid] = {
                "cat": dbc.u32(r, 1), "rec": dbc.u32(r, 29), "catrec": dbc.u32(r, 30), "eff": eff,
                "item": [dbc.u32(r, 107 + k) for k in range(3)], "trig": [dbc.u32(r, 116 + k) for k in range(3)],
                "src": "Spell.dbc"}
        for r in spell_dbc_rows:
            sid = int(r["ID"])
            if sid in self.info:
                continue
            g = lambda k: int(float(r.get(k) or 0))  # noqa: E731
            self.info[sid] = {"cat": g("Category"), "rec": g("RecoveryTime"), "catrec": g("CategoryRecoveryTime"),
                              "eff": [g(f"Effect_{k}") for k in (1, 2, 3)],
                              "item": [g(f"EffectItemType_{k}") for k in (1, 2, 3)],
                              "trig": [g(f"EffectTriggerSpell_{k}") for k in (1, 2, 3)], "src": "spell_dbc"}

    def exists(self, sid):
        return int(sid) in self.info


def item_dbc():
    """Client Item.dbc: id -> (class, subclass, sound, material, display, invtype, sheath)."""
    nf, rs, recs, st = dbc.read("Item.dbc")
    return {dbc.u32(r, 0): tuple(dbc.i32(r, i) for i in range(1, 8)) for r in recs}


def display_ids():
    nf, rs, recs, st = dbc.read("ItemDisplayInfo.dbc")
    return {dbc.u32(r, 0) for r in recs}


def itemset_ids():
    nf, rs, recs, st = dbc.read("ItemSet.dbc")
    return {dbc.u32(r, 0) for r in recs}


def maps():
    nf, rs, recs, st = dbc.read("Map.dbc")
    return {dbc.u32(r, 0): {"exp": dbc.u32(r, 63), "itype": dbc.u32(r, 2)} for r in recs}


MAPS = None


def map_scope(m):
    global MAPS
    if MAPS is None:
        MAPS = maps()
    if m in NA_MAPS:
        return "na"
    if m in STAGE5_LATER:
        return "phase"
    if m in (530, 571):
        return "classic"
    info = MAPS.get(m)
    if info and info["exp"] >= 1 and m < 800:
        return "classic"
    if m == 1807:
        return "classic"
    return "ok"


# ------------------------------------------------------------------ what our server sends for an item
STAT_FIELDS = [f"stat_{k}{i}" for i in range(1, 11) for k in ("type", "value")]


def stats_of(r):
    out = []
    for k in range(1, 11):
        t, v = n(r.get(f"stat_type{k}")), n(r.get(f"stat_value{k}"))
        if v != "0":
            out.append(f"{t}:{v}")
    return ",".join(sorted(out))


def dmg_of(r):
    out = []
    for k in (1, 2):
        a, b, t = n(r.get(f"dmg_min{k}")), n(r.get(f"dmg_max{k}")), n(r.get(f"dmg_type{k}"))
        if a != "0" or b != "0":
            out.append(f"{t}:{float(a):.0f}-{float(b):.0f}")
    return ",".join(out)


def sent_spells(r, spells, cache=False):
    """Spell slots as SMSG_ITEM_QUERY_SINGLE_RESPONSE carries them (ItemHandler.cpp SendItemQuerySingleResponse):
    unknown spell -> 0; cooldown/category -1 -> the Spell.dbc values. The cache already holds the sent form."""
    out = []
    for k in range(1, 6):
        sid = int(n(r.get(f"spellid_{k}")))
        trig, ch = n(r.get(f"spelltrigger_{k}")), n(r.get(f"spellcharges_{k}"))
        cd, cat, ccd = (int(n(r.get(f"spellcooldown_{k}"))), int(n(r.get(f"spellcategory_{k}"))),
                        int(n(r.get(f"spellcategorycooldown_{k}"))))
        if cache:
            if sid in (0, -1) and trig == "0":
                continue
            out.append((sid, trig, ch, cd & 0xFFFFFFFF, cat, ccd & 0xFFFFFFFF))
            continue
        info = spells.info.get(sid) if sid > 0 else None
        if not info:
            continue
        if cd >= 0 or ccd >= 0:
            out.append((sid, trig, ch, cd & 0xFFFFFFFF, cat, ccd & 0xFFFFFFFF))
        else:
            out.append((sid, trig, ch, info["rec"], info["cat"], info["catrec"]))
    return out


def spells_key(lst):
    return ",".join(f"{a}/{b}/{c}/{d}/{e}/{f}" for a, b, c, d, e, f in lst)

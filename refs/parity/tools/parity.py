#!/usr/bin/env python3
"""P19 content parity audit: Bronzebeard (warcraft-reborn) client caches + Questie-X + LootCollector vs bb_world.

Read-only. Inputs: exported bb_world TSVs (export.sh), client DBCs, stock ACDB base SQL, refs-data.
Nothing from refs-data is executed (Lua tables are parsed by luatable.py).
Usage: python3 -I parity.py <workdir(with db/ and luatable.py)> <out_dir>
"""
import collections
import csv
import gzip
import hashlib
import json
import math
import os
import re
import struct
import sys

csv.field_size_limit(1 << 30)
WORK, OUT = sys.argv[1], sys.argv[2]
sys.path.insert(0, WORK)
from luatable import parse_assignment, lst  # noqa: E402

DBDIR = os.path.join(WORK, "db")
DBC = "/home/bronzebeard/bb-runtime/run/data/dbc"
REFS = "/mnt/e/Bronzebeard/refs-data"
AD = f"{REFS}/hertigservices__ascension-data/cachedata"
WCR = f"{AD}/by-mode/warcraft-reborn"
QX = f"{REFS}/Xurkon__Questie-X-AscensionDB"
ACDB = "/mnt/e/Bronzebeard/repo/core/azerothcore-wotlk-coa/data/sql/base/db_world"
BB_REALM = "Bronzebeard - Warcraft Reborn"
os.makedirs(OUT, exist_ok=True)
SRC = {  # short source names used in the TSVs
    "quest": "ascension-data/cachedata/by-mode/warcraft-reborn/questcache.tsv.gz",
    "creature": "ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz",
    "go": "ascension-data/cachedata/by-mode/warcraft-reborn/gameobjectcache.tsv.gz",
    "item": "ascension-data/cachedata/by-mode/warcraft-reborn/itemcache.tsv.gz",
    "npc": "ascension-data/cachedata/by-mode/warcraft-reborn/npccache.tsv.gz",
    "page": "ascension-data/cachedata/by-mode/warcraft-reborn/pagetextcache.tsv.gz",
    "pins": "ascension-data/cachedata/lootcollector/pins.tsv",
    "qnpc": "Questie-X-AscensionDB/Bronzebeard/AscensionNpcDB.lua",
    "qobj": "Questie-X-AscensionDB/Bronzebeard/AscensionObjectDB.lua",
    "qitem": "Questie-X-AscensionDB/Bronzebeard/AscensionItemDB.lua",
    "qquest": "Questie-X-AscensionDB/Bronzebeard/AscensionQuestDB.lua",
}


# ------------------------------------------------------------------ loading
def read_cache(path):
    rows = []
    with gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="") as fh:
        rd = csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
        for n, r in enumerate(rd, start=2):  # line 1 = header
            r["_row"] = n
            rows.append(r)
    return rows


def read_db(name, key=None):
    with open(os.path.join(DBDIR, name + ".tsv"), encoding="utf-8", errors="replace", newline="") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = []
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(hdr):
                rows.append(dict(zip(hdr, p)))
    if key:
        return {r[key]: r for r in rows}
    return rows


def acdb_ids(table, col=0, mapcol=None):
    """IDs (and optionally id->set(map)) from a stock ACDB base dump (rows start with '(')."""
    ids, maps = set(), collections.defaultdict(set)
    with open(os.path.join(ACDB, table + ".sql"), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.startswith("("):
                continue
            parts = line[1:200].split(",")
            try:
                i = int(parts[col])
            except (ValueError, IndexError):
                continue
            ids.add(i)
            if mapcol is not None:
                try:
                    maps[i].add(int(parts[mapcol]))
                except (ValueError, IndexError):
                    pass
    return ids, maps


def wdbc(name):
    data = open(os.path.join(DBC, name + ".dbc"), "rb").read()
    _, nrec, nfld, rsize, _ = struct.unpack_from("<4s4I", data, 0)
    strs = data[20 + nrec * rsize:]

    def s(off):
        e = strs.find(b"\0", off)
        return strs[off:e].decode("utf-8", "replace")
    recs = [data[20 + i * rsize:20 + (i + 1) * rsize] for i in range(nrec)]
    return recs, nfld, s


def U(r, f):
    return struct.unpack_from("<I", r, f * 4)[0]


def F(r, f):
    return struct.unpack_from("<f", r, f * 4)[0]


recs, _, s = wdbc("AreaTable")
AREA = {}
for r in recs:
    AREA[U(r, 0)] = {"map": U(r, 1), "parent": U(r, 2), "level": U(r, 10), "name": s(U(r, 11))}
recs, _, s = wdbc("Map")
MAP = {}
for r in recs:
    MAP[U(r, 0)] = {"name": s(U(r, 5)), "itype": U(r, 2), "exp": U(r, 63), "dir": s(U(r, 1)), "area": U(r, 22)}
recs, _, s = wdbc("WorldMapArea")
WMA_BY_ID, WMA_BY_AREA = {}, {}
for r in recs:
    w = {"id": U(r, 0), "map": U(r, 1), "area": U(r, 2), "name": s(U(r, 3)), "left": F(r, 4), "right": F(r, 5),
         "top": F(r, 6), "bottom": F(r, 7)}
    WMA_BY_ID[w["id"]] = w
    if w["area"] not in (0, 0xFFFFFFFF):
        WMA_BY_AREA.setdefault(w["area"], w)


ZRECTS = collections.defaultdict(list)  # map -> [(size, zone, top, bottom, left, right)] from zone-level WorldMapArea rows
for w in WMA_BY_ID.values():
    a = w["area"]
    if a in AREA and AREA[a]["parent"] == 0 and w["top"] != w["bottom"]:
        ZRECTS[w["map"]].append(((w["top"] - w["bottom"]) * (w["left"] - w["right"]), a, w["top"], w["bottom"], w["left"], w["right"]))
for v in ZRECTS.values():
    v.sort()


def point_zone(m, x, y, z=0):
    """zone id: the spawn's own zoneId, else the smallest zone map rectangle that holds it, else the map's area."""
    if z:
        return z
    for size, a, top, bottom, left, right in ZRECTS.get(m, ()):
        if bottom <= x <= top and right <= y <= left:
            return a
    return MAP.get(m, {}).get("area", 0) or 0


def zone_of(area):
    a, seen = area, 0
    while a in AREA and AREA[a]["parent"] and seen < 6:
        a = AREA[a]["parent"]
        seen += 1
    return a


def area_name(a):
    return AREA.get(a, {}).get("name", "")


# ------------------------------------------------------------------ scope / gating
STAGE5_LATER = {469: "BWL", 509: "AQ20", 531: "AQ40", 533: "Naxxramas"}
LATER_WORDS = re.compile(r"Blackwing|Ahn'Qiraj|Naxxramas|Nefarian|Nefarius|C'Thun|Kel'Thuzad|Qiraji|Vaelastrasz|Ossirian", re.I)
START_ZONES = {12: "Elwynn Forest", 1: "Dun Morogh", 141: "Teldrassil", 14: "Durotar", 215: "Mulgore", 85: "Tirisfal Glades",
               3430: "Eversong Woods", 3524: "Azuremyst Isle"}
CAPITALS = {1519, 1537, 1657, 1637, 1638, 1497, 3557, 3487}


# Maps that are not Bronzebeard content (docs/systems/M05.md "Excluded"): dev/test, Manastorm/CoA, TDM BGs, CoA arenas
NA_MAPS = set(range(920, 935)) | {1177, 800, 951, 1171} | set(range(806, 810)) | set(range(900, 911)) | set(range(938, 942)) \
    | set(range(959, 973)) | set(range(1199, 1202)) | set(range(1758, 1807)) | set(range(1900, 1913)) | set(range(1686, 1758)) \
    | set(range(980, 987)) | {1007, 1008, 1134, 1401, 1402, 1403, 1504, 1552, 1683, 1684}
def map_scope(m):
    """'ok' | 'phase' (Classic raid released after stage 5) | 'classic' (TBC/WotLK content, gated on BB)."""
    if m is None:
        return "ok"
    if m in NA_MAPS:
        return "na"
    if m in STAGE5_LATER:
        return "phase"
    if m in (530, 571):
        return "classic"
    info = MAP.get(m)
    if info and info["exp"] >= 1 and m < 800:  # stock TBC/WotLK instances; Ascension custom maps (>=800) stay in scope
        return "classic"
    if m == 1807:  # Karazhan Crypts: cached content is the level-70 version (M05)
        return "classic"
    return "ok"


def worst(scopes):
    scopes = set(scopes)
    if not scopes or "ok" in scopes:
        return "ok"
    return "phase" if "phase" in scopes else "classic" if "classic" in scopes else "na"


# ------------------------------------------------------------------ helpers
def n(v):
    v = (v or "").strip()
    if v == "":
        return "0"
    try:
        f = float(v)
        if f.is_integer():
            i = int(f)
            if i >= 2 ** 31:
                i -= 2 ** 32
            return str(i)
        return f"{f:.4f}".rstrip("0").rstrip(".")
    except ValueError:
        return v


def txt(v):
    v = (v or "").replace("\\n", "\n").replace("\r", "")
    v = re.sub(r"\$[bB]", " ", v)
    v = re.sub(r"\$([A-Za-z])", lambda m: "$" + m.group(1).lower(), v)
    v = v.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("…", "...")
    return re.sub(r"\s+", " ", v).strip()


def thash(v):
    t = txt(v)
    if not t:
        return ""
    h = hashlib.sha1(t.encode("utf-8")).hexdigest()[:10]
    short = t[:60].replace("\t", " ")
    return f"sha1:{h}|{short}"


def short(v, k=80):
    return str(v if v is not None else "").replace("\t", " ").replace("\n", " ")[:k]


HDR = ["id", "kind", "field", "cache_value", "db_value", "scope", "zone", "level", "name", "source_file", "source_row"]


class Sink:
    def __init__(self, fname):
        self.fh = open(os.path.join(OUT, fname), "w", encoding="utf-8", newline="")
        self.fh.write("\t".join(HDR) + "\n")
        self.n = 0

    def add(self, **kw):
        self.fh.write("\t".join(str(kw.get(h, "")).replace("\t", " ").replace("\n", " ") for h in HDR) + "\n")
        self.n += 1


SUMMARY = {}
SYSTEMATIC = collections.Counter()
TOP = []  # (impact, domain, text)

# ------------------------------------------------------------------ DB load
print("loading db ...", flush=True)
qt = read_db("quest_template", "ID")
qta = read_db("quest_template_addon", "ID")
ct = read_db("creature_template", "entry")
gt = read_db("gameobject_template", "entry")


def load_items():
    keep = set()
    with gzip.open(f"{WCR}/itemcache.tsv.gz", "rt", encoding="utf-8", errors="replace") as fh:
        next(fh)
        for line in fh:
            keep.add(line.split("\t", 1)[0])
    keep |= set(re.findall(r"^\s*\[(\d+)\]\s*=", open(f"{QX}/Bronzebeard/AscensionItemDB.lua", encoding="utf-8").read(), re.M))
    full, starts = {}, collections.defaultdict(set)
    with open(os.path.join(DBDIR, "item_template.tsv"), encoding="utf-8", errors="replace", newline="") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        ie, isq, inm = hdr.index("entry"), hdr.index("startquest"), hdr.index("name")
        for line in fh:
            p_ = line.rstrip("\n").split("\t")
            if len(p_) != len(hdr):
                continue
            if p_[isq] not in ("", "0"):
                starts[p_[isq]].add(p_[ie])
            full[p_[ie]] = dict(zip(hdr, p_)) if p_[ie] in keep else {"name": p_[inm]}
    return full, starts


it, item_starts = load_items()
cspawn = collections.defaultdict(list)
for r in read_db("creature"):
    _m, _x, _y = int(r["map"]), float(r["position_x"]), float(r["position_y"])
    cspawn[r["id"]].append((_m, _x, _y, point_zone(_m, _x, _y, int(r["zoneId"] or 0)), int(r["areaId"] or 0)))
gspawn = collections.defaultdict(list)
for r in read_db("gameobject"):
    _m, _x, _y = int(r["map"]), float(r["position_x"]), float(r["position_y"])
    gspawn[r["id"]].append((_m, _x, _y, point_zone(_m, _x, _y, int(r["zoneId"] or 0)), int(r["areaId"] or 0)))
models = collections.defaultdict(list)
for r in read_db("creature_template_model"):
    models[r["CreatureID"]].append(r["CreatureDisplayID"])
cqs, cqe, gqs, gqe = (collections.defaultdict(set) for _ in range(4))
for tbl, dct in (("creature_queststarter", cqs), ("creature_questender", cqe), ("gameobject_queststarter", gqs), ("gameobject_questender", gqe)):
    for r in read_db(tbl):
        dct[r["quest"]].add(r["id"])
npc_text = read_db("npc_text", "ID")
BCAST = read_db("broadcast_text", "ID")
SAI_QUEST = collections.defaultdict(set)  # quest -> smart_scripts rows that offer/add it (action 7 = SMART_ACTION_OFFER_QUEST)
for r in read_db("smart_scripts"):
    if r["action_type"] == "7":
        SAI_QUEST[r["action_param1"]].add(r["entryorguid"])
CODE_NUMS = set()  # integer literals in core C++ (quest ids offered by scripts show up here)
_core = "/mnt/e/Bronzebeard/repo/core/azerothcore-wotlk-coa"
for _root in ("modules", "src/server/scripts", "src/server/coa"):
    for dp, dn, fn in os.walk(os.path.join(_core, _root)):
        for f_ in fn:
            if f_.endswith((".cpp", ".h")):
                with open(os.path.join(dp, f_), encoding="utf-8", errors="replace") as fh_:
                    CODE_NUMS.update(re.findall(r"(?<![\w.])(\d{2,8})(?![\w.])", fh_.read()))
gossip_text_ids = collections.Counter(r["TextID"] for r in read_db("gossip_menu"))
page_text = read_db("page_text", "ID")
cqitems = collections.defaultdict(list)
gqitems = collections.defaultdict(list)
event_c = {r["guid"] for r in read_db("game_event_creature")}

print("loading stock ACDB ids ...", flush=True)
STOCK_Q, _ = acdb_ids("quest_template")
STOCK_C, _ = acdb_ids("creature_template")
STOCK_G, _ = acdb_ids("gameobject_template")
STOCK_I, _ = acdb_ids("item_template")
_, STOCK_CMAP = acdb_ids("creature", col=1, mapcol=4)
_, STOCK_GMAP = acdb_ids("gameobject", col=1, mapcol=2)
STOCK_QSTART = {str(i) for i in acdb_ids("creature_queststarter", col=1)[0] | acdb_ids("gameobject_queststarter", col=1)[0]}
STOCK_QEND = {str(i) for i in acdb_ids("creature_questender", col=1)[0] | acdb_ids("gameobject_questender", col=1)[0]}
CHAIN_NEXT = collections.defaultdict(set)  # quest -> quests whose RewardNextQuest offers it on turn-in
for _q, _r in qt.items():
    if _r["RewardNextQuest"] not in ("", "0"):
        CHAIN_NEXT[_r["RewardNextQuest"]].add(_q)

print("loading caches ...", flush=True)
QC = read_cache(f"{WCR}/questcache.tsv.gz")
CC = read_cache(f"{WCR}/creaturecache.tsv.gz")
GC = read_cache(f"{WCR}/gameobjectcache.tsv.gz")
IC = read_cache(f"{WCR}/itemcache.tsv.gz")
NC = read_cache(f"{WCR}/npccache.tsv.gz")
PC = read_cache(f"{WCR}/pagetextcache.tsv.gz")
QCI = {r["entry"]: r for r in QC}
CCI = {r["entry"]: r for r in CC}
GCI = {r["entry"]: r for r in GC}
ICI = {r["entry"]: r for r in IC}

# ------------------------------------------------------------------ Questie
def qload(f, marker):
    t = open(f"{QX}/{f}", encoding="utf-8", errors="replace").read()
    return parse_assignment(t, marker), t


QN, QN_T = qload("Bronzebeard/AscensionNpcDB.lua", "AscensionDB.npcData = AscensionDB.npcData or {")
QO, QO_T = qload("Bronzebeard/AscensionObjectDB.lua", "AscensionDB.objectData = AscensionDB.objectData or {")
QI, QI_T = qload("Bronzebeard/AscensionItemDB.lua", "AscensionDB.itemData = AscensionDB.itemData or {")
QQ, QQ_T = qload("Bronzebeard/AscensionQuestDB.lua", "AscensionDB.questData = AscensionDB.questData or {")
UIMAP, _ = qload("Zones/AscensionUiMapData.lua", "AscensionUiMapData.uiMapData = {")
UI2AREA, _ = qload("Zones/AscensionZoneTables.lua", "AscensionZoneTables.uiMapIdToAreaId = AscensionZoneTables.uiMapIdToAreaId or {")


def lua_line(text, key):
    m = re.search(r"^\s*\[%d\]\s*=" % key, text, re.M)
    return text.count("\n", 0, m.start()) + 1 if m else ""


def to_world(zone, px, py):
    """Questie map percent -> (map, x, y) or None."""
    if zone in UIMAP and isinstance(UIMAP[zone].get(1), (int, float)):
        u = UIMAP[zone]
        w, h, left, top = u[1], u[2], u[3], u[4]
        return int(u.get("instance", 0)), top - py / 100.0 * h, left - px / 100.0 * w
    cand = []
    if zone not in UI2AREA and zone in WMA_BY_AREA:
        cand.append(WMA_BY_AREA[zone])
    if zone - 1 in WMA_BY_ID:
        cand.append(WMA_BY_ID[zone - 1])
    if zone in WMA_BY_AREA and WMA_BY_AREA[zone] not in cand:
        cand.append(WMA_BY_AREA[zone])
    for w in cand:
        if w["left"] == w["right"] or w["top"] == w["bottom"]:
            continue
        x = w["top"] - py / 100.0 * (w["top"] - w["bottom"])
        y = w["left"] - px / 100.0 * (w["left"] - w["right"])
        return w["map"], x, y
    return None


def zone_label(z):
    if z in UIMAP:
        return UIMAP[z].get("name", str(z))
    return area_name(z) or (WMA_BY_ID.get(z - 1, {}).get("name") if isinstance(z, int) else "") or str(z)


# ------------------------------------------------------------------ quest scope + location
def quest_maps_db(qid):
    ms = set()
    for c in cqs.get(qid, ()):
        ms |= {s[0] for s in cspawn.get(c, ())}
    for g in gqs.get(qid, ()):
        ms |= {s[0] for s in gspawn.get(g, ())}
    return ms


def quest_scope(qid, zone_or_sort, level, minlevel, title):
    z = int(n(zone_or_sort))
    lv, ml = int(n(level)), int(n(minlevel))
    if -531 <= z <= -505:
        return "na"  # QuestSort 505-531 = the CoA classes (Ranger ... Primalist); Bronzebeard has the stock 9
    if -597 <= z <= -563:
        return "classic"  # QuestSort 563-597 = Outland call-board zones
    if LATER_WORDS.search(title or ""):
        return "phase"
    if z > 0 and z in AREA:
        sc = map_scope(AREA[z]["map"])
        if sc != "ok":
            return sc
    if lv > 60 or ml > 60:
        return "classic"
    ms = quest_maps_db(qid)
    if ms:
        return worst(map_scope(m) for m in ms)
    return "ok"


def zlabel(zs):
    z = int(n(zs))
    if z > 0:
        return f"{z} {area_name(z)}"
    return f"sort {z}" if z else ""


# ================================================================== 1. QUESTS
print("quests ...", flush=True)
qs = Sink("P19-quests.tsv")
QF = [  # cache col, db col, kind ('n' numeric, 't' text), note
    ("Method", "QuestType", "n"), ("MinLevel", "MinLevel", "n"), ("ZoneOrSort", "QuestSortID", "n"),
    ("Type", "QuestInfoID", "n"), ("SuggestedPlayers", "SuggestedGroupNum", "n"),
    ("RepObjectiveFaction", "RequiredFactionId1", "n"), ("RepObjectiveValue", "RequiredFactionValue1", "n"),
    ("RepObjectiveFaction2", "RequiredFactionId2", "n"), ("RepObjectiveValue2", "RequiredFactionValue2", "n"),
    ("NextQuestInChain", "RewardNextQuest", "n"), ("RewXPId", "RewardXPDifficulty", "n"),
    ("RewSpell", "RewardDisplaySpell", "n"), ("RewSpellCast", "RewardSpell", "n"), ("RewHonor", "RewardHonor", "n"),
    ("SrcItemId", "StartItem", "n"), ("RewTitleId", "RewardTitle", "n"), ("RequiredPlayerKills", "RequiredPlayerKills", "n"),
    ("RewTalents", "RewardTalents", "n"), ("RewArenaPoints", "RewardArenaPoints", "n"),
    ("PointMapId", "POIContinent", "n"), ("PointOpt", "POIPriority", "n"),
    ("Title", "LogTitle", "t"), ("Objectives", "LogDescription", "t"), ("Details", "QuestDescription", "t"),
    ("EndText", "AreaDescription", "t"), ("CompletedText", "QuestCompletionLog", "t"),
] + [(f"RewardItem{i}", f"RewardItem{i}", "n") for i in range(1, 5)] \
  + [(f"RewardAmount{i}", f"RewardAmount{i}", "n") for i in range(1, 5)] \
  + [(f"RewardChoiceItemId{i}", f"RewardChoiceItemID{i}", "n") for i in range(1, 7)] \
  + [(f"RewardChoiceItemCount{i}", f"RewardChoiceItemQuantity{i}", "n") for i in range(1, 7)] \
  + [(f"RewardFactionId{i}", f"RewardFactionID{i}", "n") for i in range(1, 6)] \
  + [(f"RewardFactionValueId{i}", f"RewardFactionValue{i}", "n") for i in range(1, 6)] \
  + [(f"RewardFactionValueIdOverride{i}", f"RewardFactionOverride{i}", "n") for i in range(1, 6)] \
  + [(f"RequiredNpcOrGoCount{i}", f"RequiredNpcOrGoCount{i}", "n") for i in range(1, 5)] \
  + [(f"RequiredSourceItemId{i}", f"ItemDrop{i}", "n") for i in range(1, 5)] \
  + [(f"RequiredItemId{i}", f"RequiredItemId{i}", "n") for i in range(1, 7)] \
  + [(f"RequiredItemCount{i}", f"RequiredItemCount{i}", "n") for i in range(1, 7)] \
  + [(f"ObjectiveText{i}", f"ObjectiveText{i}", "t") for i in range(1, 5)]
FIELD_GROUP = {}
for c, d, k in QF:
    g = ("text" if k == "t" else "reward_items" if c.startswith(("RewardItem", "RewardAmount", "RewardChoice")) else
         "rep_override" if c.startswith("RewardFactionValueIdOverride") else "reputation" if c.startswith("RewardFaction") or c.startswith("RepObjective") else
         "objectives" if c.startswith(("RequiredNpc", "RequiredSource", "RequiredItem")) else
         "chain" if c == "NextQuestInChain" else "level" if c == "MinLevel" else
         "reward_spell" if c in ("RewSpell", "RewSpellCast", "RewTalents", "RewTitleId") else
         "reward_xp" if c == "RewXPId" else "zone" if c == "ZoneOrSort" else "other")
    FIELD_GROUP[c] = g
FIELD_GROUP.update({"QuestLevel": "level", "RewOrReqMoney": "reward_money", "Flags": "other",
                    "RequiredNpcOrGo1": "objectives", "RequiredNpcOrGo2": "objectives",
                    "RequiredNpcOrGo3": "objectives", "RequiredNpcOrGo4": "objectives"})


def starter_status(qid):
    cs, gs_, its = cqs.get(qid, set()), gqs.get(qid, set()), item_starts.get(qid, set())
    if not cs and not gs_ and not its:
        return "none", ""
    sp = [c for c in cs if cspawn.get(c)] + [g for g in gs_ if gspawn.get(g)]
    if sp or its:
        return "ok", ",".join(sorted(cs | gs_ | its))[:60]
    return "unspawned", ",".join(sorted(cs | gs_))[:60]


def ender_status(qid):
    cs, gs_ = cqe.get(qid, set()), gqe.get(qid, set())
    if not cs and not gs_:
        return "none", ""
    if [c for c in cs if cspawn.get(c)] + [g for g in gs_ if gspawn.get(g)]:
        return "ok", ",".join(sorted(cs | gs_))[:60]
    return "unspawned", ",".join(sorted(cs | gs_))[:60]


qstat = collections.Counter()
qdiff_fields = collections.Counter()
qdiff_groups = collections.Counter()
q_missing_by = collections.Counter()
q_giver_issue = collections.Counter()
QUEST_ROWS = {}  # qid -> dict summary for batching
for c in QC:
    qid = c["entry"]
    title = c["Title"]
    lvl = int(n(c["QuestLevel"]))
    scope = quest_scope(qid, c["ZoneOrSort"], c["QuestLevel"], c["MinLevel"], title)
    zone = zlabel(c["ZoneOrSort"])
    base = dict(id=qid, scope=scope, zone=zone, level=n(c["QuestLevel"]), name=short(title, 60), source_file=SRC["quest"],
                source_row=c["_row"])
    qstat["cache"] += 1
    d = qt.get(qid)
    QUEST_ROWS[qid] = {"scope": scope, "zos": int(n(c["ZoneOrSort"])), "level": lvl, "min": int(n(c["MinLevel"])),
                       "title": title, "modes": c["_modes"], "status": None, "groups": set()}
    if scope != "ok":
        qstat[f"gated_{scope}"] += 1
        qs.add(kind=f"{scope}_gated", field="", cache_value=thash(title)[:80], db_value="present" if d else "missing", **base)
        QUEST_ROWS[qid]["status"] = scope
        continue
    if not d:
        qstat["missing"] += 1
        QUEST_ROWS[qid]["status"] = "missing"
        q_missing_by[int(n(c["ZoneOrSort"]))] += 1
        qs.add(kind="missing", field="quest_template", cache_value=f"modes={c['_modes'][:60]}", db_value="", **base)
        continue
    diffs = []
    for cf, df, k in QF:
        a, b = (txt(c.get(cf)), txt(d.get(df))) if k == "t" else (n(c.get(cf)), n(d.get(df)))
        if cf.startswith("RewardFactionValueIdOverride") and a == "0" and b != "0":
            i = cf[-1]
            tier = {"0": 0, "1": 10, "2": 25, "3": 75, "4": 150, "5": 250, "6": 350, "7": 500, "8": 1000, "9": 5,
                    "-1": -10, "-2": -25, "-3": -75, "-4": -150, "-5": -250, "-6": -350, "-7": -500, "-8": -1000, "-9": -5}
            if tier.get(n(c.get(f"RewardFactionValueId{i}"))) == int(b) // 100:
                SYSTEMATIC["quest rep override equals the live ValueId tier (live sent override 0)"] += 1
                continue
        if a != b:
            diffs.append((cf, df, thash(c.get(cf)) if k == "t" else a, thash(d.get(df)) if k == "t" else b))
    # quest level: skip if the cache row was a per-player scaled send
    cflags = int(n(c["Flags"])) & 0xFFFFFFFF
    if not (cflags & 0x01000000):
        if n(c["QuestLevel"]) != n(d["QuestLevel"]):
            diffs.append(("QuestLevel", "QuestLevel", n(c["QuestLevel"]), n(d["QuestLevel"])))
    if (cflags & 0xFFFF) != (int(n(d["Flags"])) & 0xFFFF):
        diffs.append(("Flags", "Flags&0xFFFF", str(cflags & 0xFFFF), str(int(n(d["Flags"])) & 0xFFFF)))
    for i in range(1, 5):
        cv = int(n(c[f"RequiredNpcOrGo{i}"])) & 0xFFFFFFFF
        cv = -(cv & 0x7FFFFFFF) if cv & 0x80000000 else cv
        if str(cv) != n(d[f"RequiredNpcOrGo{i}"]):
            diffs.append((f"RequiredNpcOrGo{i}", f"RequiredNpcOrGo{i}", str(cv), n(d[f"RequiredNpcOrGo{i}"])))
    # money: only when DB money is not per-level (RewardMoneyDifficulty=0); live value was sent for the capturing player's level
    if n(d["RewardMoneyDifficulty"]) == "0" and n(c["RewOrReqMoney"]) != n(d["RewardMoney"]):
        diffs.append(("RewOrReqMoney", "RewardMoney", n(c["RewOrReqMoney"]), n(d["RewardMoney"])))
    for cf, df, a, b in diffs:
        qs.add(kind="differs", field=f"{cf}->{df}", cache_value=a, db_value=b, **base)
        qdiff_fields[cf] += 1
        qdiff_groups[FIELD_GROUP.get(cf, "other")] += 1
        QUEST_ROWS[qid]["groups"].add(FIELD_GROUP.get(cf, "other"))
    st, who = starter_status(qid)
    en, whoe = ender_status(qid)
    autocomplete = n(c["Method"]) == "0"
    hint = ""
    scripted = False
    if SAI_QUEST.get(qid):
        hint, scripted = f" (offered by smart_scripts {','.join(sorted(SAI_QUEST[qid]))[:30]})", True
    elif qid in CODE_NUMS:
        hint, scripted = " (id appears in core C++: probably script-offered, verify)", True
    elif CHAIN_NEXT.get(qid):
        hint, scripted = f" (offered on turn-in of {','.join(sorted(CHAIN_NEXT[qid]))[:30]} via RewardNextQuest)", True
    elif int(qid) in STOCK_Q and qid not in STOCK_QSTART:
        hint, scripted = " (stock ACDB has no starter either: event/script-offered)", True
    elif int(n(d["QuestSortID"])) == -379:
        hint, scripted = " (Path to Ascension: offered by mod-path-to-ascension from TutorialRewards.dbc)", True
    elif int(n(d["QuestSortID"])) in (-380, -382, -383):
        hint = " (call-board sort)"
    if st != "ok":
        k = "giver_" + st + ("_scripted?" if scripted else "")
        qs.add(kind=k, field="creature/gameobject_queststarter|item.startquest", cache_value="quest seen on live",
               db_value=(who or "none") + hint, **base)
        q_giver_issue[k] += 1
        if not scripted:
            QUEST_ROWS[qid]["groups"].add("giver")
    if en != "ok" and not autocomplete:
        escr = qid in CODE_NUMS or (int(qid) in STOCK_Q and qid not in STOCK_QEND) or int(n(d["QuestSortID"])) == -379
        k = "ender_" + en + ("_scripted?" if escr else "")
        qs.add(kind=k, field="creature/gameobject_questender", cache_value="quest seen on live", db_value=whoe or "none", **base)
        q_giver_issue[k] += 1
        if not escr:
            QUEST_ROWS[qid]["groups"].add("giver")
    real = {FIELD_GROUP.get(x[0], "other") for x in diffs} - {"rep_override"}
    if diffs and not real:
        qstat["differs_rep_override_only"] += 1
    if diffs:
        qstat["differs"] += 1
        QUEST_ROWS[qid]["status"] = "differs"
    else:
        qstat["matched"] += 1
        QUEST_ROWS[qid]["status"] = "matched"
    if st != "ok" or (en != "ok" and not autocomplete):
        qstat["giver_or_ender_issue"] += 1

# Questie quests (giver/ender, races/classes, chain)
qq_stat = collections.Counter()
for qid_i, q in QQ.items():
    qid = str(qid_i)
    qq_stat["questie"] += 1
    base = dict(id=qid, zone=zone_label(q.get(17)) if isinstance(q.get(17), int) else "", level=q.get(5, ""),
                name=short(q.get(1), 60), source_file=SRC["qquest"], source_row=lua_line(QQ_T, qid_i), scope="ok")
    d = qt.get(qid)
    if not d:
        qq_stat["missing"] += 1
        qs.add(kind="missing", field="quest_template(questie)", cache_value="questie quest", db_value="", **base)
        continue
    a = qta.get(qid, {})
    st = lst(q.get(2))
    en = lst(q.get(3))
    want = [("starter_npc", set(map(str, lst(st[0] if len(st) > 0 else None))), cqs.get(qid, set())),
            ("starter_go", set(map(str, lst(st[1] if len(st) > 1 else None))), gqs.get(qid, set())),
            ("ender_npc", set(map(str, lst(en[0] if len(en) > 0 else None))), cqe.get(qid, set())),
            ("ender_go", set(map(str, lst(en[1] if len(en) > 1 else None))), gqe.get(qid, set()))]
    if len(st) > 2 and st[2]:
        want.append(("starter_item", set(map(str, lst(st[2]))), item_starts.get(qid, set())))
    bad = False
    for f, w, have in want:
        if w - have:
            qs.add(kind="giver_differs", field=f, cache_value=",".join(sorted(w)), db_value=",".join(sorted(have)) or "none", **base)
            bad = True
    checks = [("requiredLevel[4]", q.get(4), d["MinLevel"]), ("questLevel[5]", q.get(5), d["QuestLevel"]),
              ("requiredRaces[6]", q.get(6), d["AllowableRaces"]), ("requiredClasses[7]", q.get(7), a.get("AllowableClasses", "0")),
              ("nextQuestInChain[22]", q.get(22), d["RewardNextQuest"])]
    pre = lst(q.get(13)) or lst(q.get(12))
    if pre:
        checks.append(("preQuest[12/13]", pre[0], a.get("PrevQuestID", "0").lstrip("-") or "0"))
    ex = lst(q.get(16))
    if ex:
        checks.append(("exclusiveTo[16]", "set", "set" if a.get("ExclusiveGroup", "0") not in ("0", "") else "0"))
    for f, qv, dv in checks:
        if qv is None:
            continue
        qv = str(qv)
        if qv in ("0",) and n(dv) in ("0",):
            continue
        if f == "requiredRaces[6]" and qv in ("0", "1101", "690", "2047") and n(dv) in ("0", "1101", "690", "2047", "-1"):
            # Questie uses 1101/690 for Alliance/Horde-all; DB 0 = any. Only flag a real faction mismatch.
            ally = {"1101", "1101"}
            if (qv == "1101") == (n(dv) == "1101") or n(dv) == "0":
                continue
        if n(qv) != n(dv):
            qs.add(kind="differs", field=f"questie:{f}", cache_value=qv, db_value=n(dv), **base)
            bad = True
    qq_stat["differs" if bad else "matched"] += 1

# DB quests reachable on BB but in no BB cache (candidates only)
q_coa = collections.Counter()
for qid, d in qt.items():
    if qid in QCI or int(qid) in QQ:
        continue
    st, _ = starter_status(qid)
    if st != "ok":
        continue
    lv = int(n(d["QuestLevel"]))
    scope = quest_scope(qid, d["QuestSortID"], d["QuestLevel"], d["MinLevel"], d["LogTitle"])
    if scope != "ok":
        continue
    stock = int(qid) in STOCK_Q
    kind = "db_only_stock_unseen" if stock else "coa_only_candidate"
    q_coa[kind] += 1
    if not stock:
        qs.add(id=qid, kind=kind, field="not in any BB cache", cache_value="", db_value=f"starter={','.join(sorted(cqs.get(qid, set()) | gqs.get(qid, set())))[:40]}",
               scope="ok", zone=zlabel(d["QuestSortID"]), level=n(d["QuestLevel"]), name=short(d["LogTitle"], 60),
               source_file="bb_world.quest_template", source_row=qid)
SUMMARY["quests"] = {"stat": qstat, "diff_fields": qdiff_fields.most_common(40), "diff_groups": qdiff_groups,
                     "giver": q_giver_issue, "questie": qq_stat, "dbonly": q_coa,
                     "missing_by_sort": [(k, area_name(k) if k > 0 else f"sort {k}", v) for k, v in q_missing_by.most_common(40)]}
print("quests", dict(qstat), dict(q_coa), dict(q_giver_issue), flush=True)

# quest -> referenced creatures / GOs (scope signal for missing templates)
REF_SCOPE_C = collections.defaultdict(set)
REF_SCOPE_G = collections.defaultdict(set)
for c in QC:
    sc = QUEST_ROWS[c["entry"]]["scope"]
    for i in range(1, 5):
        v = int(n(c[f"RequiredNpcOrGo{i}"])) & 0xFFFFFFFF
        if v == 0:
            continue
        if v & 0x80000000:
            REF_SCOPE_G[str(v & 0x7FFFFFFF)].add(sc)
        else:
            REF_SCOPE_C[str(v)].add(sc)


def ent_scope(eid, spawns, stockmap, refscope, name=""):
    if LATER_WORDS.search(name or ""):
        return "phase"
    ms = {s[0] for s in spawns.get(eid, ())}
    if ms:
        return worst(map_scope(m) for m in ms)
    sm = stockmap.get(int(eid)) if eid.isdigit() else None
    if sm:
        return worst(map_scope(m) for m in sm)
    if refscope.get(eid):
        return worst(refscope[eid])
    return "ok"


def ent_zone(eid, spawns):
    sp = spawns.get(eid, ())
    if not sp:
        return ""
    z = collections.Counter(s[3] or s[0] * -1 for s in sp).most_common(1)[0][0]
    return f"{z} {area_name(z)}" if z > 0 else f"map {-z} {MAP.get(-z, {}).get('name', '')}"


# ================================================================== 2. CREATURES
print("creatures ...", flush=True)
cs_ = Sink("P19-creatures.tsv")
CF = [("name", "name", "s"), ("subname", "subname", "s"), ("IconName", "IconName", "s"), ("type_flags", "type_flags", "n"),
      ("type", "type", "n"), ("family", "family", "n"), ("rank", "rank", "n"), ("KillCredit1", "KillCredit1", "n"),
      ("KillCredit2", "KillCredit2", "n"), ("HealthModifier", "HealthModifier", "f"), ("ManaModifier", "ManaModifier", "f"),
      ("RacialLeader", "RacialLeader", "n")]
cstat = collections.Counter()
cdiff = collections.Counter()
CRE_ROWS = {}
for c in CC:
    e = c["entry"]
    d = ct.get(e)
    scope = ent_scope(e, cspawn, STOCK_CMAP, REF_SCOPE_C, c["name"])
    base = dict(id=e, scope=scope, zone=ent_zone(e, cspawn), name=short(c["name"], 60), source_file=SRC["creature"], source_row=c["_row"])
    cstat["cache"] += 1
    CRE_ROWS[e] = {"scope": scope, "status": None, "fields": set(), "name": c["name"], "rank": c["rank"], "modes": c["_modes"]}
    if scope != "ok":
        cstat[f"gated_{scope}"] += 1
        cs_.add(kind=f"{scope}_gated", field="", cache_value="", db_value="present" if d else "missing", **base)
        CRE_ROWS[e]["status"] = scope
        continue
    if not d:
        cstat["missing"] += 1
        CRE_ROWS[e]["status"] = "missing"
        only = c["_modes"] == "warcraft-reborn"
        cstat["missing_wcr_only"] += only
        cs_.add(kind="missing", field="creature_template", cache_value=f"rank={c['rank']} modes={c['_modes'][:50]}", db_value="", **base)
        continue
    diffs = []
    for cf, df, k in CF:
        if k == "s":
            a, b = txt(c.get(cf)), txt(d.get(df))
        elif k == "f":
            a, b = f"{float(n(c.get(cf))):.3f}", f"{float(n(d.get(df))):.3f}"
        else:
            a, b = n(c.get(cf)), n(d.get(df))
        if cf == "type_flags":
            ca, cb = int(a) & 0xFFFFFFFF, int(b) & 0xFFFFFFFF
            if (ca ^ cb) & 0x88000000:
                SYSTEMATIC["creature type_flags custom bits 0x80000000/0x08000000"] += 1
            a, b = str(ca & 0x77FFFFFF), str(cb & 0x77FFFFFF)
        if a != b:
            diffs.append((cf, a, b))
    if n(c.get("movementId")) != n(d.get("movementId")):
        SYSTEMATIC[f"creature movementId cache={n(c.get('movementId'))}"] += 1
    cm = sorted(int(c[f"modelid{i}"]) for i in range(1, 5) if n(c[f"modelid{i}"]) != "0")
    dm = sorted(int(v) for v in models.get(e, []) if v not in ("", "0"))
    if cm != dm:
        diffs.append(("models", ",".join(map(str, cm)), ",".join(map(str, dm))))
    for cf, a, b in diffs:
        cs_.add(kind="differs", field=cf, cache_value=a, db_value=b, **base)
        cdiff[cf] += 1
        CRE_ROWS[e]["fields"].add(cf)
    if not cspawn.get(e):
        cstat["present_unspawned"] += 1
    cstat["differs" if diffs else "matched"] += 1
    CRE_ROWS[e]["status"] = "differs" if diffs else "matched"

# gossip text (npccache -> npc_text + gossip_menu reference)
gstat = collections.Counter()
gsink = Sink("P19-gossip-pagetext.tsv")
for c in NC:
    e = c["entry"]
    gstat["cache"] += 1
    d = npc_text.get(e)
    base = dict(id=e, scope="ok", name=short(txt(c["text0_0"] or c["text0_1"]), 60), source_file=SRC["npc"], source_row=c["_row"])
    if not d:
        gstat["missing"] += 1
        gsink.add(kind="missing", field="npc_text", cache_value=thash(c["text0_0"] or c["text0_1"]), db_value="", **base)
        continue
    bad = False
    for i in range(8):
        # what this server would send (QueryHandler.cpp:316-350): broadcast_text when BroadcastTextID resolves, else npc_text;
        # an empty gender variant is filled from the other one. BroadcastTextID itself is never sent.
        bct = BCAST.get(d.get(f"BroadcastTextID{i}", "0"))
        t0, t1 = (bct["MaleText"], bct["FemaleText"]) if bct else (d.get(f"text{i}_0", ""), d.get(f"text{i}_1", ""))
        t0, t1 = (t0 or t1), (t1 or t0)
        for f, dv in ((f"text{i}_0", t0), (f"text{i}_1", t1)):
            a, b = txt(c.get(f)), txt(dv)
            if a != b:
                gsink.add(kind="differs", field=f, cache_value=thash(c.get(f)), db_value=thash(dv), **base)
                bad = True
        single = not any(txt(c.get(f"text{k}_0")) or txt(c.get(f"text{k}_1")) for k in range(1, 8))
        for f in [f"Probability{i}", f"lang{i}"] + [f"em{i}_{k}" for k in range(6)]:
            a, b = n(c.get(f)), n(d.get(f))
            if f.startswith("Probability"):
                if single or not (txt(c.get(f"text{i}_0")) or txt(c.get(f"text{i}_1"))):
                    continue
                a, b = f"{float(a):.2f}", f"{float(b):.2f}"
            if a != b:
                gsink.add(kind="differs", field=f, cache_value=a, db_value=b, **base)
                bad = True
    if not gossip_text_ids.get(e):
        gsink.add(kind="unreferenced", field="gossip_menu.TextID", cache_value="seen on live", db_value="no gossip_menu row", **base)
        gstat["unreferenced"] += 1
    gstat["differs" if bad else "matched"] += 1
pstat = collections.Counter()
for c in PC:
    e = c["entry"]
    pstat["cache"] += 1
    d = page_text.get(e)
    base = dict(id=e, scope="ok", name=short(txt(c["Text"]), 40), source_file=SRC["page"], source_row=c["_row"])
    if not d:
        pstat["missing"] += 1
        gsink.add(kind="missing", field="page_text", cache_value=thash(c["Text"]), db_value="", **base)
        continue
    bad = False
    if txt(c["Text"]) != txt(d["Text"]):
        gsink.add(kind="differs", field="page_text.Text", cache_value=thash(c["Text"]), db_value=thash(d["Text"]), **base)
        bad = True
    if n(c["NextPageId"]) != n(d.get("NextPageID", d.get("NextPageId"))):
        gsink.add(kind="differs", field="NextPageID", cache_value=n(c["NextPageId"]), db_value=n(d.get("NextPageID", d.get("NextPageId"))), **base)
        bad = True
    pstat["differs" if bad else "matched"] += 1

# Questie NPCs: template, level/faction/npcflag/subname, spawns within 50 yd
qn_stat = collections.Counter()
conv_d = []
for eid_i, q in QN.items():
    e = str(eid_i)
    qn_stat["questie"] += 1
    zid = q.get(9)
    base = dict(id=e, scope="ok", zone=zone_label(zid) if isinstance(zid, int) else "", level=f"{q.get(4)}-{q.get(5)}",
                name=short(q.get(1), 60), source_file=SRC["qnpc"], source_row=lua_line(QN_T, eid_i))
    d = ct.get(e)
    if not d:
        qn_stat["missing"] += 1
        cs_.add(kind="missing", field="creature_template(questie)", cache_value="questie NPC", db_value="", **base)
        continue
    for f, qv, dv in (("questie:minlevel", q.get(4), d["minlevel"]), ("questie:maxlevel", q.get(5), d["maxlevel"]),
                      ("questie:faction", q.get(12), d["faction"]), ("questie:npcflag", q.get(15), d["npcflag"]),
                      ("questie:subname", q.get(14), d["subname"]), ("questie:name", q.get(1), d["name"])):
        if qv in (None, ""):
            continue
        if (txt(str(qv)) if "name" in f else n(str(qv))) != (txt(dv) if "name" in f else n(dv)):
            cs_.add(kind="differs", field=f, cache_value=qv, db_value=dv, **base)
            qn_stat["field_diffs"] += 1
    spawns = q.get(7) or {}
    pts = []
    for z, coords in (spawns.items() if isinstance(spawns, dict) else []):
        for pt in lst(coords):
            p = lst(pt)
            if len(p) >= 2 and isinstance(p[0], (int, float)) and p[0] >= 0:
                pts.append((z, p[0], p[1]))
    if not pts:
        continue
    dbs = cspawn.get(e, [])
    miss = 0
    for z, px, py in pts:
        w = to_world(z, px, py)
        qn_stat["points"] += 1
        if not w:
            qn_stat["points_unconvertible"] += 1
            continue
        m, x, y = w
        best = min((math.hypot(x - sx, y - sy) for (sm, sx, sy, _, _) in dbs if sm == m), default=math.inf)
        if best < math.inf:
            conv_d.append(best)
        if best > 50:
            miss += 1
            cs_.add(kind="no_spawn_50yd", field=f"creature spawn near questie point zone {z}",
                    cache_value=f"map {m} ({x:.1f},{y:.1f})", db_value=f"nearest {best:.0f} yd" if best < math.inf else f"no spawn on map {m}",
                    **base)
    qn_stat["npcs_with_unmatched_point"] += bool(miss)
    qn_stat["points_unmatched"] += miss
conv_d.sort()
qn_stat["median_point_distance_yd"] = round(conv_d[len(conv_d) // 2], 1) if conv_d else -1

# DB creatures spawned in scope, not in cache/questie, not stock -> CoA-only candidates
c_coa = collections.Counter()
for e, d in ct.items():
    if e in CCI or int(e) in QN or int(e) in STOCK_C:
        continue
    sp = cspawn.get(e)
    if not sp:
        continue
    scope = worst(map_scope(s[0]) for s in sp)
    if scope != "ok":
        continue
    c_coa["coa_only_candidate"] += 1
    cs_.add(id=e, kind="coa_only_candidate", field="spawned, not in any BB cache", cache_value="", db_value=f"spawns={len(sp)}",
            scope="ok", zone=ent_zone(e, cspawn), name=short(d["name"], 60), source_file="bb_world.creature_template", source_row=e)
SUMMARY["creatures"] = {"stat": cstat, "diff_fields": cdiff.most_common(), "questie": qn_stat, "dbonly": c_coa,
                        "gossip": gstat, "pagetext": pstat}
print("creatures", dict(cstat), dict(qn_stat), dict(c_coa), dict(gstat), dict(pstat), flush=True)

# ================================================================== 3. GAMEOBJECTS
print("gameobjects ...", flush=True)
gs_ = Sink("P19-gameobjects.tsv")
GF = [("type", "type", "n"), ("displayId", "displayId", "n"), ("name", "name", "s"), ("IconName", "IconName", "s"),
      ("castBarCaption", "castBarCaption", "s"), ("size", "size", "f")] + [(f"Data{i}", f"Data{i}", "n") for i in range(24)]
gstat2 = collections.Counter()
gdiff = collections.Counter()
GO_ROWS = {}
for c in GC:
    e = c["entry"]
    d = gt.get(e)
    scope = ent_scope(e, gspawn, STOCK_GMAP, REF_SCOPE_G, c["name"])
    base = dict(id=e, scope=scope, zone=ent_zone(e, gspawn), name=short(c["name"], 60), source_file=SRC["go"], source_row=c["_row"])
    gstat2["cache"] += 1
    GO_ROWS[e] = {"scope": scope, "status": None, "type": c["type"], "name": c["name"]}
    if scope != "ok":
        gstat2[f"gated_{scope}"] += 1
        gs_.add(kind=f"{scope}_gated", field="", cache_value=f"type={c['type']}", db_value="present" if d else "missing", **base)
        GO_ROWS[e]["status"] = scope
        continue
    if not d:
        gstat2["missing"] += 1
        GO_ROWS[e]["status"] = "missing"
        gstat2[f"missing_type_{c['type']}"] += 1
        gs_.add(kind="missing", field="gameobject_template", cache_value=f"type={c['type']} modes={c['_modes'][:50]}", db_value="", **base)
        continue
    diffs = []
    for cf, df, k in GF:
        if k == "s":
            a, b = txt(c.get(cf)), txt(d.get(df))
        elif k == "f":
            a, b = f"{float(n(c.get(cf))):.3f}", f"{float(n(d.get(df))):.3f}"
        else:
            a, b = n(c.get(cf)), n(d.get(df))
        if a != b:
            diffs.append((cf, a, b))
    for cf, a, b in diffs:
        gs_.add(kind="differs", field=cf, cache_value=a, db_value=b, **base)
        gdiff[cf] += 1
    if not gspawn.get(e):
        gstat2["present_unspawned"] += 1
    gstat2["differs" if diffs else "matched"] += 1
    GO_ROWS[e]["status"] = "differs" if diffs else "matched"
qo_stat = collections.Counter()
for eid_i, q in QO.items():
    e = str(eid_i)
    qo_stat["questie"] += 1
    placeholder = eid_i >= 9000000 or e not in gt and not (q.get(4))
    base = dict(id=e, scope="ok", zone=zone_label(q.get(5)) if isinstance(q.get(5), int) else "", name=short(q.get(1), 60),
                source_file=SRC["qobj"], source_row=lua_line(QO_T, eid_i))
    if e not in gt:
        if eid_i >= 9000000:
            qo_stat["objective_placeholder"] += 1  # Questie objective markers, not real gameobjects
            continue
        qo_stat["missing"] += 1
        gs_.add(kind="missing", field="gameobject_template(questie)", cache_value="questie object", db_value="", **base)
        continue
    sp = q.get(4) or {}
    miss = 0
    for z, coords in (sp.items() if isinstance(sp, dict) else []):
        for pt in lst(coords):
            p = lst(pt)
            if len(p) < 2 or not isinstance(p[0], (int, float)) or p[0] < 0:
                continue
            w = to_world(z, p[0], p[1])
            qo_stat["points"] += 1
            if not w:
                qo_stat["points_unconvertible"] += 1
                continue
            m, x, y = w
            best = min((math.hypot(x - sx, y - sy) for (sm, sx, sy, _, _) in gspawn.get(e, []) if sm == m), default=math.inf)
            if best > 50:
                miss += 1
                gs_.add(kind="no_spawn_50yd", field=f"gameobject spawn near questie point zone {z}",
                        cache_value=f"map {m} ({x:.1f},{y:.1f})", db_value=f"nearest {best:.0f} yd" if best < math.inf else f"no spawn on map {m}", **base)
    qo_stat["points_unmatched"] += miss
    qo_stat["objects_with_unmatched_point"] += bool(miss)
g_coa = collections.Counter()
for e, d in gt.items():
    if e in GCI or int(e) in QO or int(e) in STOCK_G:
        continue
    sp = gspawn.get(e)
    if not sp:
        continue
    if worst(map_scope(s[0]) for s in sp) != "ok":
        continue
    g_coa["coa_only_candidate"] += 1
    gs_.add(id=e, kind="coa_only_candidate", field="spawned, not in any BB cache", cache_value="", db_value=f"type={d['type']} spawns={len(sp)}",
            scope="ok", zone=ent_zone(e, gspawn), name=short(d["name"], 60), source_file="bb_world.gameobject_template", source_row=e)
SUMMARY["gameobjects"] = {"stat": gstat2, "diff_fields": gdiff.most_common(), "questie": qo_stat, "dbonly": g_coa}
print("gameobjects", dict(gstat2), dict(qo_stat), dict(g_coa), flush=True)

# ================================================================== 4. ITEMS
print("items ...", flush=True)
is_ = Sink("P19-items.tsv")
IF = [("class", "class"), ("subclass", "subclass"), ("SoundOverrideSubclass", "SoundOverrideSubclass"), ("displayid", "displayid"),
      ("Quality", "Quality"), ("Flags", "Flags"), ("FlagsExtra", "FlagsExtra"), ("BuyPrice", "BuyPrice"), ("SellPrice", "SellPrice"),
      ("InventoryType", "InventoryType"), ("AllowableClass", "AllowableClass"), ("AllowableRace", "AllowableRace"),
      ("ItemLevel", "ItemLevel"), ("RequiredLevel", "RequiredLevel"), ("RequiredSkill", "RequiredSkill"),
      ("RequiredSkillRank", "RequiredSkillRank"), ("requiredspell", "requiredspell"), ("RequiredReputationFaction", "RequiredReputationFaction"),
      ("RequiredReputationRank", "RequiredReputationRank"), ("maxcount", "maxcount"), ("stackable", "stackable"),
      ("ContainerSlots", "ContainerSlots"), ("ScalingStatDistribution", "ScalingStatDistribution"), ("ScalingStatValue", "ScalingStatValue"),
      ("armor", "armor"), ("holy_res", "holy_res"), ("fire_res", "fire_res"), ("nature_res", "nature_res"), ("frost_res", "frost_res"),
      ("shadow_res", "shadow_res"), ("arcane_res", "arcane_res"), ("delay", "delay"), ("ammo_type", "ammo_type"),
      ("bonding", "bonding"), ("PageText", "PageText"), ("startquest", "startquest"), ("lockid", "lockid"), ("Material", "Material"),
      ("sheath", "sheath"), ("RandomProperty", "RandomProperty"), ("RandomSuffix", "RandomSuffix"), ("block", "block"),
      ("itemset", "itemset"), ("MaxDurability", "MaxDurability"), ("area", "area"), ("Map", "Map"), ("BagFamily", "BagFamily"),
      ("TotemCategory", "TotemCategory"), ("socketColor_1", "socketColor_1"), ("socketColor_2", "socketColor_2"),
      ("socketColor_3", "socketColor_3"), ("socketBonus", "socketBonus"), ("GemProperties", "GemProperties"),
      ("RequiredDisenchantSkill", "RequiredDisenchantSkill"), ("duration", "duration"), ("ItemLimitCategory", "ItemLimitCategory"),
      ("HolidayId", "HolidayId"), ("RangedModRange", "RangedModRange"), ("ArmorDamageModifier", "ArmorDamageModifier")]
IGROUP = {"SellPrice": "price", "BuyPrice": "price", "Quality": "core", "ItemLevel": "core", "RequiredLevel": "core", "class": "core",
          "subclass": "core", "InventoryType": "core", "displayid": "display", "armor": "stats", "delay": "damage", "bonding": "bonding",
          "stats": "stats", "damage": "damage", "spells": "spells", "name": "text", "description": "text", "AllowableClass": "restrict",
          "AllowableRace": "restrict", "MaxDurability": "durability"}


def ibucket(e):
    i = int(e)
    if i in STOCK_I:
        return "stock"
    if 1100000 <= i < 1200000:
        return "reborn"
    return "ascension"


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


def spells_of(r):
    out = []
    for k in range(1, 6):
        s_, tr = n(r.get(f"spellid_{k}")), n(r.get(f"spelltrigger_{k}"))
        if s_ not in ("0", "-1"):
            out.append(f"{s_}/{tr}/{n(r.get(f'spellcharges_{k}'))}/{n(r.get(f'spellcooldown_{k}'))}")
    return ",".join(out)


istat = collections.Counter()
idiff = collections.Counter()
idiff_bucket = collections.Counter()
ibk = collections.Counter()
for c in IC:
    e = c["entry"]
    b = ibucket(e)
    d = it.get(e)
    rl = int(n(c["RequiredLevel"]))
    scope = "classic" if rl > 60 or map_scope(int(n(c["Map"])) or None) == "classic" else (
        "phase" if LATER_WORDS.search(c["name"]) or map_scope(int(n(c["Map"])) or None) == "phase" else "ok")
    base = dict(id=e, scope=scope, level=f"il{n(c['ItemLevel'])}/rl{rl}", name=short(c["name"], 60), source_file=SRC["item"],
                source_row=c["_row"], zone=b)
    istat["cache"] += 1
    ibk[f"{b}_cache"] += 1
    if scope != "ok":
        istat[f"gated_{scope}"] += 1
        ibk[f"{b}_gated"] += 1
        if not d:
            is_.add(kind=f"{scope}_gated", field="", cache_value="", db_value="missing", **base)
        continue
    if not d:
        istat["missing"] += 1
        ibk[f"{b}_missing"] += 1
        is_.add(kind="missing", field="item_template", cache_value=f"q{c['Quality']} modes={c['_modes'][:50]}", db_value="", **base)
        continue
    diffs = []
    if txt(c["name"]) != txt(d["name"]):
        diffs.append(("name", short(c["name"], 60), short(d["name"], 60)))
    if txt(c["description"]) != txt(d["description"]):
        diffs.append(("description", thash(c["description"]), thash(d["description"])))
    for cf, df in IF:
        a, bb = n(c.get(cf)), n(d.get(df))
        if cf in ("RangedModRange", "ArmorDamageModifier"):
            a, bb = f"{float(a):.2f}", f"{float(bb):.2f}"
        if cf in ("AllowableClass", "AllowableRace"):
            mask = 0x5FF if cf == "AllowableClass" else 0x7FF
            na, nb = (int(a) & 0xFFFFFFFF) & mask, (int(bb) & 0xFFFFFFFF) & mask
            na, nb = (mask if na in (0, mask) else na), (mask if nb in (0, mask) else nb)
            if na == nb:
                if a != bb:
                    SYSTEMATIC[f"item {cf} differs only outside the stock class/race bits"] += 1
                continue
            a, bb = str(na), str(nb)
        if a != bb:
            diffs.append((cf, a, bb))
    for nm, fn in (("stats", stats_of), ("damage", dmg_of), ("spells", spells_of)):
        a, bb = fn(c), fn(d)
        if a != bb:
            diffs.append((nm, a, bb))
    for cf, a, bb in diffs:
        is_.add(kind="differs", field=cf, cache_value=a, db_value=bb, **base)
        idiff[cf] += 1
        idiff_bucket[(b, cf)] += 1
    istat["differs" if diffs else "matched"] += 1
    ibk[f"{b}_{'differs' if diffs else 'matched'}"] += 1
SUMMARY["items"] = {"stat": istat, "diff_fields": idiff.most_common(), "bucket": ibk,
                    "diff_by_bucket": sorted(((k[0], k[1], v) for k, v in idiff_bucket.items()), key=lambda x: -x[2])[:60]}
print("items", dict(istat), dict(ibk), flush=True)

# Questie items
qi_stat = collections.Counter()
for eid_i, q in QI.items():
    e = str(eid_i)
    qi_stat["questie"] += 1
    d = it.get(e)
    base = dict(id=e, scope="ok", name=short(q.get(1), 60), source_file=SRC["qitem"], source_row=lua_line(QI_T, eid_i), zone=ibucket(e))
    if not d:
        qi_stat["missing"] += 1
        is_.add(kind="missing", field="item_template(questie)", cache_value="questie item", db_value="", **base)
        continue
    for f, qv, dv in (("questie:name", q.get(1), d["name"]), ("questie:startquest[5]", q.get(5), d["startquest"]),
                      ("questie:itemLevel[9]", q.get(9), d["ItemLevel"]), ("questie:requiredLevel[10]", q.get(10), d["RequiredLevel"])):
        if qv in (None, ""):
            continue
        if (txt(str(qv)) if "name" in f else n(str(qv))) != (txt(dv) if "name" in f else n(dv)):
            is_.add(kind="differs", field=f, cache_value=qv, db_value=dv, **base)
            qi_stat["field_diffs"] += 1
SUMMARY["items"]["questie"] = qi_stat

# ================================================================== 5. PINS
print("pins ...", flush=True)
ps = Sink("P19-pins.tsv")
refs_ = collections.defaultdict(set)
for r in read_db("reference_loot_template"):
    if r["Reference"] in ("0", ""):
        refs_[r["Entry"]].add(r["Item"])
    else:
        refs_[r["Entry"]].add("REF:" + r["Reference"])


def expand(entry_items):
    out, stack, seen = set(), list(entry_items), set()
    while stack:
        x = stack.pop()
        if x.startswith("REF:"):
            rr = x[4:]
            if rr in seen:
                continue
            seen.add(rr)
            stack.extend(refs_.get(rr, ()))
        else:
            out.add(x)
    return out


def loot_index(table):
    raw = collections.defaultdict(set)
    for r in read_db(table):
        raw[r["Entry"]].add(r["Item"] if r["Reference"] in ("0", "") else "REF:" + r["Reference"])
    idx = collections.defaultdict(set)
    for ent, items in raw.items():
        for i in expand(items):
            idx[i].add(ent)
    return idx


go_loot = loot_index("gameobject_loot_template")
cr_loot = loot_index("creature_loot_template")
go_by_loot = collections.defaultdict(set)
for e, r in gt.items():
    if r["type"] in ("3", "25") and r["Data1"] not in ("0", ""):
        go_by_loot[r["Data1"]].add(e)
cr_by_loot = collections.defaultdict(set)
for e, r in ct.items():
    if r["lootid"] not in ("0", ""):
        cr_by_loot[r["lootid"]].add(e)
pin_stat = collections.Counter()
PIN_ZONES = collections.Counter()
with open(f"{AD}/lootcollector/pins.tsv", encoding="utf-8", newline="") as fh:
    rd = csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
    for rown, r in enumerate(rd, start=2):
        if BB_REALM not in r["realms"]:
            continue
        typ, item, m = r["type"], r["item"], int(r["map"])
        x, y = float(r["server_x"]), float(r["server_y"])
        scope = map_scope(m)
        pin_stat[f"{typ}_pins"] += 1
        PIN_ZONES[(r["zone"], m)] += 1
        base = dict(id=item, scope=scope, zone=f"{r['zone']} (map {m})", name=short(it.get(item, {}).get("name", ""), 60),
                    source_file=SRC["pins"], source_row=rown)
        if scope != "ok":
            pin_stat[f"{typ}_gated_{scope}"] += 1
            ps.add(kind=f"{scope}_gated", field=typ, cache_value=f"({x},{y})", db_value="", **base)
            continue
        if item not in it:
            pin_stat[f"{typ}_item_missing"] += 1
            ps.add(kind="item_missing", field=typ, cache_value=f"({x},{y})", db_value="no item_template", **base)
            continue
        if typ != "worldforged":
            # Mystic scrolls are a scripted world drop (Unidentified Mystic Scroll, 4% from any creature with loot,
            # src/server/coa/AscensionMysticEnchant.cpp:1148-1178), so a scroll pin is a kill site, not a spawn to restore.
            pin_stat[f"{typ}_scripted_world_drop"] += 1
            continue
        goes = set()
        for le in go_loot.get(item, ()):
            goes |= go_by_loot.get(le, set())
        crs = set()
        for le in cr_loot.get(item, ()):
            crs |= cr_by_loot.get(le, set())
        bg = min((math.hypot(x - sx, y - sy) for g in goes for (sm, sx, sy, _, _) in gspawn.get(g, ()) if sm == m), default=math.inf)
        bc = min((math.hypot(x - sx, y - sy) for cc in crs for (sm, sx, sy, _, _) in cspawn.get(cc, ()) if sm == m), default=math.inf)
        ok = bg <= 40 or (typ != "worldforged" and bc <= 60)
        if ok:
            pin_stat[f"{typ}_matched"] += 1
            continue
        pin_stat[f"{typ}_no_spawn"] += 1
        why = "item in no GO loot" if not goes and not crs else ("GO with item has no spawn on this map" if bg == math.inf and goes else
                                                                 f"nearest GO {bg:.0f} yd" if goes else f"only creature loot, nearest {bc:.0f} yd")
        pin_stat[f"{typ}_" + ("noloot" if not goes and not crs else "far")] += 1
        ps.add(kind="no_spawn_40yd", field=typ, cache_value=f"({x},{y})", db_value=why + (f"; GO {','.join(sorted(goes))[:40]}" if goes else ""), **base)
SUMMARY["pins"] = pin_stat
print("pins", dict(pin_stat), flush=True)

# ================================================================== 6. MAPS / AREAS
print("areas ...", flush=True)
as_ = Sink("P19-areas.tsv")
zone_spawns = collections.Counter()
map_spawns = collections.Counter()
zone_cov = 0
for sp in list(cspawn.values()) + list(gspawn.values()):
    for (m, x, y, z, a) in sp:
        map_spawns[m] += 1
        if z:
            zone_cov += 1
            zone_spawns[z] += 1
        if a:
            zone_spawns[("a", a)] += 1
total_sp = sum(map_spawns.values())
# BB content per zone: cache quests (ZoneOrSort>0), Questie NPC/object zones, pins
content = collections.defaultdict(lambda: collections.Counter())
for c in QC:
    z = int(n(c["ZoneOrSort"]))
    if z > 0 and z in AREA:
        content[zone_of(z)]["cache_quests"] += 1
for q in QN.values():
    for z in (q.get(7) or {}):
        zz = UI2AREA.get(z, z) if isinstance(z, int) else z
        if isinstance(zz, int):
            content[zone_of(zz) if zz in AREA else zz]["questie_npcs"] += 1
mapc = collections.defaultdict(lambda: collections.Counter())
for (zn, m), k in PIN_ZONES.items():
    mapc[m]["pins"] += k
for c in QC:
    z = int(n(c["ZoneOrSort"]))
    if z > 0 and z in AREA:
        mapc[AREA[z]["map"]]["cache_quests"] += 1
ar_stat = collections.Counter()
for z, cnt in sorted(content.items(), key=lambda kv: -sum(kv[1].values())):
    m = AREA.get(z, {}).get("map")
    scope = map_scope(m)
    have = zone_spawns.get(z, 0) + zone_spawns.get(("a", z), 0)
    ar_stat["zones_with_bb_content"] += 1
    if scope != "ok":
        ar_stat[f"zones_gated_{scope}"] += 1
        continue
    # zone-level check uses creature/gameobject.zoneId (populated for most spawns) and, for instance maps, the map itself
    is_inst = MAP.get(m, {}).get("itype", 0) != 0
    if is_inst:
        have = max(have, map_spawns.get(m, 0))
    if have == 0:
        ar_stat["zones_without_spawns"] += 1
        as_.add(id=z, kind="zone_no_spawns", field="creature+gameobject spawns in zone", cache_value=dict(cnt), db_value=0, scope=scope,
                zone=f"map {m} {MAP.get(m, {}).get('name', '')}", name=area_name(z), source_file=f"{SRC['quest']} ZoneOrSort; {SRC['qnpc']}", source_row="")
for m, cnt in mapc.items():
    scope = map_scope(m)
    ar_stat["maps_with_bb_content"] += 1
    if scope != "ok":
        ar_stat[f"maps_gated_{scope}"] += 1
        continue
    if map_spawns.get(m, 0) == 0:
        ar_stat["maps_without_spawns"] += 1
        as_.add(id=m, kind="map_no_spawns", field="any spawn on map", cache_value=dict(cnt), db_value=0, scope=scope,
                name=MAP.get(m, {}).get("name", ""), source_file=f"{SRC['pins']}; {SRC['quest']}", source_row="")
# Ascension maps known from M05/C05 to hold BB content
for m, why in ((884, "Kaldros: Depthbreaker's Hollow (C05/M05)"), (891, "Kaldros Depthbreaker instance (C05/M05)"),
               (726, "Twin Peaks BG (M05/E06)"), (998, "Temple of Kotmogu BG (M05/E06)"), (1807, "Karazhan Crypts (M05, level-70 content)")):
    as_.add(id=m, kind="map_known_bb_content", field="spawns", cache_value=why, db_value=map_spawns.get(m, 0), scope=map_scope(m),
            name=MAP.get(m, {}).get("name", ""), source_file="docs/systems/M05.md", source_row="")
ar_stat["spawn_rows_with_zoneId"] = zone_cov
ar_stat["spawn_rows_total"] = total_sp
SUMMARY["areas"] = ar_stat
print("areas", dict(ar_stat), flush=True)

# ================================================================== quest objective targets (in-scope quests present in DB)
qs = Sink("P19-quests-objectives.tsv")
obj_stat = collections.Counter()
summoned = set()
for r in read_db("smart_scripts"):
    if r["action_type"] in ("12", "107"):  # SUMMON_CREATURE / SUMMON_CREATURE_GROUP
        summoned.add(r["action_param1"])
for qid, row in QUEST_ROWS.items():
    if row["status"] not in ("matched", "differs"):
        continue
    d = qt[qid]
    base = dict(id=qid, scope="ok", zone=zlabel(d["QuestSortID"]), level=n(d["QuestLevel"]), name=short(d["LogTitle"], 60),
                source_file=SRC["quest"], source_row=QCI[qid]["_row"])
    for i in range(1, 5):
        v = int(n(d[f"RequiredNpcOrGo{i}"]))
        if v > 0:
            e = str(v)
            if e not in ct:
                obj_stat["creature_template_missing"] += 1
                qs.add(kind="objective_target_missing", field=f"RequiredNpcOrGo{i}", cache_value=e, db_value="no creature_template", **base)
                row["groups"].add("objective_target")
            elif not cspawn.get(e) and e not in summoned and e not in CODE_NUMS:
                # kill credit can come from other creatures (KillCredit1/2)
                credited = [k for k, t in ct.items() if e in (t["KillCredit1"], t["KillCredit2"]) and cspawn.get(k)]
                if not credited:
                    obj_stat["creature_unspawned"] += 1
                    qs.add(kind="objective_target_unspawned", field=f"RequiredNpcOrGo{i}", cache_value=e,
                           db_value=f"{short(ct[e]['name'], 40)}: no spawn, no SAI summon, no KillCredit source", **base)
                    row["groups"].add("objective_target")
        elif v < 0:
            e = str(-v)
            if e not in gt:
                obj_stat["gameobject_template_missing"] += 1
                qs.add(kind="objective_target_missing", field=f"RequiredNpcOrGo{i}", cache_value=f"GO {e}", db_value="no gameobject_template", **base)
                row["groups"].add("objective_target")
            elif not gspawn.get(e) and e not in CODE_NUMS:
                obj_stat["gameobject_unspawned"] += 1
                qs.add(kind="objective_target_unspawned", field=f"RequiredNpcOrGo{i}", cache_value=f"GO {e}",
                       db_value=f"{short(gt[e]['name'], 40)}: no spawn", **base)
                row["groups"].add("objective_target")
    for i in range(1, 7):
        e = n(d[f"RequiredItemId{i}"])
        if e != "0" and e not in it:
            obj_stat["item_missing"] += 1
            qs.add(kind="objective_target_missing", field=f"RequiredItemId{i}", cache_value=e, db_value="no item_template", **base)
            row["groups"].add("objective_target")
    for f in [f"RewardItem{i}" for i in range(1, 5)] + [f"RewardChoiceItemID{i}" for i in range(1, 7)]:
        e = n(d[f])
        if e != "0" and e not in it:
            obj_stat["reward_item_missing"] += 1
            qs.add(kind="reward_item_missing", field=f, cache_value=e, db_value="no item_template", **base)
            row["groups"].add("objective_target")
SUMMARY["quest_objectives"] = obj_stat
print("objectives", dict(obj_stat), flush=True)
# real-diff counts per quest (rep_override-only quests are not counted as real differences)
REAL = collections.Counter()
for qid, row in QUEST_ROWS.items():
    g = row["groups"] - {"rep_override"}
    row["real"] = g
    if row["status"] == "differs" and not (g - {"giver", "objective_target"}):
        REAL["differs_rep_override_only"] += 1
    for x in g:
        REAL[x] += 1
SUMMARY["quest_groups_real"] = REAL
start_real = collections.Counter()
for qid, row in QUEST_ROWS.items():
    z = row["zos"]
    if z > 0 and zone_of(z) in START_ZONES and row["status"] in ("missing", "differs", "matched"):
        if row["status"] == "missing":
            start_real[(START_ZONES[zone_of(z)], "missing")] += 1
        for x in row["real"]:
            start_real[(START_ZONES[zone_of(z)], x)] += 1
SUMMARY["start_zone_real"] = sorted([(k[0], k[1], v) for k, v in start_real.items()])
# ================================================================== batching data
bands = collections.Counter()
for qid, r in QUEST_ROWS.items():
    if r["status"] in ("missing", "differs") or "giver" in r["groups"]:
        z = r["zos"]
        if z < 0:
            band = f"sort{z}"
        else:
            lv = r["level"] if r["level"] > 0 else r["min"]
            band = "01-10" if lv <= 10 else "11-20" if lv <= 20 else "21-30" if lv <= 30 else "31-40" if lv <= 40 else "41-50" if lv <= 50 else "51-60"
        bands[(band, r["status"], "giver" in r["groups"])] += 1
SUMMARY["quest_bands"] = sorted([(k[0], k[1], k[2], v) for k, v in bands.items()])
qbands = collections.Counter()
for qid, row in QUEST_ROWS.items():
    if row["status"] not in ("missing", "differs", "matched"):
        continue
    real = row["real"] - set()
    if row["status"] != "missing" and not real:
        continue
    z = row["zos"]
    lv = row["level"] if row["level"] > 0 else row["min"]
    if z < 0 or z == 0:
        band = {-379: "PathToAscension", -380: "CallBoard", -381: "CitySiege", -382: "CallBoardProf", -383: "HighRisk"}.get(z, "sort/LFG")
        if z == 0 and re.match(r"Classic (Random|Battleground)", row["title"] or ""):
            band = "LFG-reward"
        elif z < 0 and band == "sort/LFG":
            band = "class/profession/holiday"
    else:
        band = "01-10" if lv <= 10 else "11-20" if lv <= 20 else "21-30" if lv <= 30 else "31-40" if lv <= 40 else "41-50" if lv <= 50 else "51-60"
    qbands[(band, "missing" if row["status"] == "missing" else "fix")] += 1
SUMMARY["quest_bands_real"] = sorted([(k[0], k[1], v) for k, v in qbands.items()])
start_issue = collections.Counter()
for qid, r in QUEST_ROWS.items():
    z = r["zos"]
    if z > 0 and zone_of(z) in START_ZONES and (r["status"] == "missing" or "giver" in r["groups"]):
        start_issue[(START_ZONES[zone_of(z)], r["status"], "giver" in r["groups"])] += 1
SUMMARY["start_zone_quest_issues"] = sorted([(k[0], k[1], k[2], v) for k, v in start_issue.items()])
# missing creatures by modes / rank
mc = collections.Counter()
for e, r in CRE_ROWS.items():
    if r["status"] == "missing":
        mc[("wcr_only" if r["modes"] == "warcraft-reborn" else "shared", r["rank"])] += 1
SUMMARY["creature_missing_breakdown"] = sorted([(k[0], k[1], v) for k, v in mc.items()])
mg = collections.Counter(GO_ROWS[e]["type"] for e in GO_ROWS if GO_ROWS[e]["status"] == "missing")
SUMMARY["go_missing_by_type"] = mg.most_common()
SUMMARY["systematic"] = SYSTEMATIC.most_common()
SUMMARY["sinks"] = {"quests": qs.n, "creatures": cs_.n, "gameobjects": gs_.n, "items": is_.n, "pins": ps.n, "areas": as_.n, "gossip": gsink.n}
with open(os.path.join(WORK, "summary.json"), "w") as fh:
    json.dump(SUMMARY, fh, indent=1, default=lambda o: dict(o) if isinstance(o, collections.Counter) else list(o) if isinstance(o, set) else str(o))
print("sinks", SUMMARY["sinks"])
print("done")

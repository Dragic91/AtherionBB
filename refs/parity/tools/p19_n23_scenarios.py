#!/usr/bin/env python3
"""P19.N2/N3 scenarios. Usage: gen_scen.py <db dir> <classlevelstats.tsv> <plan.tsv> <scenario dir> [chunk]"""
import collections
import csv
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from p19_n23_health import create_health, multiplier, scaled  # noqa: E402

csv.field_size_limit(1 << 30)
DB, CLS, PLAN, OUT = sys.argv[1:5]
CHUNK = int(sys.argv[5]) if len(sys.argv) > 5 else 520
CACHE = "/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz"


def rdb(name, key=None):
    with open(os.path.join(DB, name + ".tsv"), encoding="utf-8", errors="replace") as fh:
        hdr = fh.readline().rstrip("\n").split("\t")
        rows = [dict(zip(hdr, p)) for p in (ln.rstrip("\n").split("\t") for ln in fh) if len(p) == len(hdr)]
    return {r[key]: r for r in rows} if key else rows


def dump(name, sc):
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


ct = rdb("creature_template", "entry")
spawn = {r["guid"]: r for r in rdb("creature")}
cls = {(int(r["level"]), int(r["class"])): r for r in csv.DictReader(open(CLS), delimiter="\t")}
CC = {}
with gzip.open(CACHE, "rt", encoding="utf-8", errors="replace", newline="") as fh:
    for n, r in enumerate(csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE), start=2):
        r["_row"] = n
        CC[r["entry"]] = r
plan = list(csv.DictReader(open(PLAN, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
by = collections.defaultdict(dict)
for p in plan:
    by[p["entry"]][p["field"]] = p
DUNGEON_MAPS = {33, 34, 36, 43, 47, 48, 70, 90, 109, 129, 189, 209, 229, 230, 289, 329, 349, 389, 429}


def hm_new(e):
    p = by[e].get("HealthModifier")
    return float(p["new"] if p and p["status"] == "fix" else ct[e]["HealthModifier"])


def hm_old(e):
    p = by[e].get("HealthModifier")
    return float(p["old"]) if p else float(ct[e]["HealthModifier"])


def health(e, mod, mapid, level=None):
    d = ct[e]
    lv = level or int(d["minlevel"])
    base = int(cls[(lv, int(d["unit_class"] or 1))]["basehp" + str(min(2, int(d["exp"])))])
    m = multiplier(mapid, lv, DUNGEON_MAPS)
    return scaled(create_health(base, mod), m) if m else create_health(base, mod)


# ------------------------------------------------------------------ 1. health with scaling on
SAMPLES = [  # (guid, kind) - picked by pick.py: fixed level, no script, not coa_boss_flex, old/new differ
    ("80570", "normal NPC, Elwynn Forest"), ("9008500", "normal mob, Dun Morogh"),
    ("80647", "rare elite (rank 4 -> 2), Elwynn Forest"), ("9000133", "elite, Elwynn Forest"),
    ("9008006", "elite, Dun Morogh"), ("39827", "dungeon elite (rank 3 -> 1), Sunken Temple (Dungeon 2.5)"),
    ("91025", "dungeon boss, Blackrock Depths (Dungeon 2.5)")]
steps = [{"action": "wait", "ms": 1000},
         {"action": "set_phase", "label": "World phase 1, where the spawns are", "actor": "p", "value": 1},
         {"action": "set_health", "actor": "p", "value": 10000000, "maximum": 10000000}]
rows = []
for guid, kind in SAMPLES:
    s = spawn[guid]
    e, mapid = s["id"], int(s["map"])
    new, old = health(e, hm_new(e), mapid), health(e, hm_old(e), mapid)
    assert new != old, e
    d = ct[e]
    rank = by[e]["rank"]["new"] if "rank" in by[e] and by[e]["rank"]["status"] == "fix" else d["rank"]
    rows.append((e, d["name"], kind, new, old))
    steps += [
        {"action": "teleport", "label": f"Go to {d['name']} {e} ({kind}, spawn {guid})", "actor": "p", "map": mapid,
         "x": round(float(s["position_x"]) + 2, 2), "y": float(s["position_y"]), "z": round(float(s["position_z"]) + 1, 2)},
        {"action": "wait", "ms": 1500},
        {"action": "assert", "label": f"DISCRIMINATING: {d['name']} {e} has {new} health = level {d['minlevel']} base x cache HealthModifier "
                                      f"{by[e]['HealthModifier']['new']} x CoA scaling (was {old} with {by[e]['HealthModifier']['old']})",
         "actor": "p", "metric": "nearby_creature_max_health", "entry": int(e), "min": new - 1, "max": new + 1, "within_ms": 5000},
        {"action": "client_packet", "label": f"CMSG_CREATURE_QUERY {e}", "actor": "p", "opcode": 96,
         "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False},
        {"action": "assert", "label": f"... and the client is told rank {rank}", "actor": "p", "metric": "creature_query_rank",
         "entry": int(e), "equals": int(rank), "within_ms": 5000}]
# Destiny Weaver view (B06): a level-59 player sees the level-6 automaton at 55; its pool keeps the cache multiplier
e = "162888"
view_new = create_health(int(cls[(55, 1)]["basehp0"]), hm_new(e))
view_old = create_health(int(cls[(55, 1)]["basehp0"]), hm_old(e))
steps += [
    {"action": "level_scaling_packet", "label": "Open-world level scaling on (Destiny Weaver)", "actor": "dw", "value": 1},
    {"action": "assert", "label": "the level-59 player sees the level-6 automaton fixture at 55", "actor": "dw", "metric": "view_level",
     "target": "bot", "equals": 55, "within_ms": 3000},
    {"action": "assert", "label": f"DISCRIMINATING: the scaled view keeps the cache multiplier: {view_new} health at 55 "
                                  f"(was {view_old} with {hm_old(e)})", "actor": "dw", "metric": "sent_max_health", "target": "bot",
     "min": view_new - 1, "max": view_new + 1, "within_ms": 3000}]
dump("bb-P19-N3-creature-health-with-scaling", {
    "schema": 1,
    "name": "Bronzebeard P19.N3: creatures have the health the live Bronzebeard multiplier gives, with CoA scaling and Destiny Weaver on",
    "contract": [
        "rev_20261116_23_bb_p19_n3_01 sets HealthModifier/ManaModifier to the values live Bronzebeard sent (warcraft-reborn",
        "creature cache, owner default P19-N3) for 887/735 in-scope creatures. Health on this core is",
        "ceil(creature_classlevelstats base x HealthModifier) (CreatureBaseStats::GenerateHealth) times the CoA creature",
        "scaling factor (CoA.CreatureScaling World 1.17 + 0.013 x level, Dungeon 2.5, MapHealth overrides; C03). A normal",
        "NPC and mob, a rare elite, two world elites, a dungeon elite and a dungeon boss (none in coa_boss_flex, fixed",
        "level) are read at their world spawns; each label gives the old value, so the case fails if the multiplier",
        "reverts. The Destiny Weaver view (B06) of a level-6 automaton for a level-59 player keeps the multiplier at 55."],
    "creature_scaling": True,
    "timeout_ms": 180000,
    "location": {"map": 0, "x": -5705.96, "y": -655.0, "z": 425.0},
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}, {"id": "dw", "race": 1, "class": 8, "level": 59}],
    "creatures": [{"id": "bot", "owner": "dw", "entry": 162888, "level": 6, "health": create_health(int(cls[(6, 1)]["basehp0"]), hm_new("162888")), "distance": 3}],
    "steps": steps})

# ------------------------------------------------------------------ 2. kill credit quests
sven, morbent, vancleef = spawn["4252"], spawn["5056"], spawn["79336"]
steps = [{"action": "wait", "ms": 1000},
         {"action": "set_phase", "actor": "w", "value": 1}, {"action": "set_phase", "actor": "h", "value": 1},
         {"action": "set_health", "actor": "w", "value": 5000000, "maximum": 5000000},
         {"action": "set_health", "actor": "h", "value": 5000000, "maximum": 5000000},
         {"action": "prepare_quest", "label": "Fixture: the previous quest Morbent's Bane 325 ...", "actor": "w", "quest": 325},
         {"action": "reward_quest", "label": "... is done", "actor": "w", "quest": 325},
         {"action": "teleport", "label": "Go to Sven Yorgen 311 in Duskwood", "actor": "w", "map": 0,
          "x": round(float(sven["position_x"]) + 2, 2), "y": float(sven["position_y"]), "z": round(float(sven["position_z"]) + 1, 2)},
         {"action": "wait", "ms": 1500},
         {"action": "quest_accept", "label": "Take Morbent Fel 55 from Sven Yorgen", "actor": "w", "quest": 55, "entry": 311},
         {"action": "assert", "actor": "w", "metric": "quest_status", "quest": 55, "equals": 3, "within_ms": 3000},
         {"action": "teleport", "label": "Go to Morbent Fel 1200 (spawn 5056)", "actor": "w", "map": 0,
          "x": round(float(morbent["position_x"]) + 2, 2), "y": float(morbent["position_y"]), "z": round(float(morbent["position_z"]) + 1, 2)},
         {"action": "wait", "ms": 1500},
         {"action": "attack_nearby", "label": "Kill Morbent Fel 1200", "actor": "w", "entry": 1200, "kill": True},
         {"action": "assert", "label": "DISCRIMINATING: the kill counts for the objective 24782 through KillCredit1 (before: 0, no credit)",
          "actor": "w", "metric": "quest_objective_count", "quest": 55, "index": 0, "equals": 1, "within_ms": 3000},
         {"action": "assert", "actor": "w", "metric": "quest_status", "quest": 55, "equals": 1, "within_ms": 3000},
         {"action": "teleport", "label": "Back to Sven Yorgen", "actor": "w", "map": 0,
          "x": round(float(sven["position_x"]) + 2, 2), "y": float(sven["position_y"]), "z": round(float(sven["position_z"]) + 1, 2)},
         {"action": "wait", "ms": 1500},
         {"action": "quest_turn_in", "label": "Turn Morbent Fel in", "actor": "w", "quest": 55, "entry": 311},
         {"action": "assert", "label": "Morbent Fel is rewarded", "actor": "w", "metric": "quest_rewarded", "quest": 55, "equals": 1,
          "within_ms": 3000},
         {"action": "prepare_quest", "label": "Fixture: the Hero's Call quest Dungeon Diving 81244 (call-board quest, no NPC giver)",
          "actor": "h", "quest": 81244, "complete": False},
         {"action": "teleport", "label": "Go to Edwin VanCleef 639 in the Deadmines (spawn 79336)", "actor": "h", "map": 36,
          "x": round(float(vancleef["position_x"]) + 2, 2), "y": float(vancleef["position_y"]), "z": round(float(vancleef["position_z"]) + 1, 2)},
         {"action": "wait", "ms": 2000},
         {"action": "attack_nearby", "label": "Kill Edwin VanCleef", "actor": "h", "entry": 639, "kill": True},
         {"action": "assert", "label": "DISCRIMINATING: the dungeon boss counts for Dungeon Diving's objective 81042 (live KillCredit1; before: none)",
          "actor": "h", "metric": "quest_objective_count", "quest": 81244, "index": 0, "equals": 1, "within_ms": 3000},
         {"action": "assert", "actor": "h", "metric": "quest_status", "quest": 81244, "equals": 1, "within_ms": 3000}]
dump("bb-P19-N2-kill-credit-quests", {
    "schema": 1,
    "name": "Bronzebeard P19.N2: live kill credits complete their quests",
    "contract": [
        "rev_20261116_23_bb_p19_n2_04 gives creatures the KillCredit1/2 live Bronzebeard sent (warcraft-reborn creature",
        "cache) where the credit target has a template. Morbent Fel 1200 now credits 24782, the objective of Morbent Fel 55:",
        "a level 32 human takes it from Sven Yorgen, kills Morbent Fel, gets the objective and is rewarded. 37 dungeon bosses",
        "credit 81042, the objective of the Hero's Call quest Dungeon Diving 81244: a level 60 human kills Edwin VanCleef in",
        "the Deadmines and the quest completes. Before the change both kills gave no credit."],
    "timeout_ms": 120000,
    "location": {"map": 0, "x": -10327.9, "y": 623.2, "z": 27.9},
    "players": [{"id": "w", "race": 1, "class": 1, "level": 32}, {"id": "h", "race": 1, "class": 1, "level": 60}],
    "steps": steps})

# ------------------------------------------------------------------ 3. data check: query responses match the cache
expect_rows = []
for e in sorted(by, key=int):
    fs = by[e]
    if not any(p["status"] == "fix" for p in fs.values()):
        continue
    c = CC[e]
    x = {"name": c["name"], "subname": c["subname"], "icon_name": c["IconName"], "type": int(c["type"]),
         "family": int(c["family"]), "rank": int(c["rank"])}
    for f, k in (("name", "name"), ("subname", "subname"), ("IconName", "icon_name"), ("type", "type"), ("family", "family"), ("rank", "rank")):
        if f in fs and fs[f]["status"] != "fix":
            x.pop(k)
        elif f not in fs and k in ("name", "subname", "icon_name") and c[f] != ct[e][f]:
            x.pop(k)  # equal only after the audit's text normalisation (e.g. typographic apostrophes); not this batch's field
    for f, k in (("KillCredit1", "kill_credit1"), ("KillCredit2", "kill_credit2")):
        if f not in fs:
            x[k] = int(c[f])  # already equal to the cache
        elif fs[f]["status"] in ("fix", "equivalent"):
            x[k] = int(fs[f]["new"])  # the cache credit without the self/duplicate credit
    if fs.get("models", {}).get("status", "fix") == "fix":
        ms = [int(c[f"modelid{i}"]) for i in range(1, 5) if c[f"modelid{i}"] not in ("", "0")]
        if ms:
            x["models"] = ms
    for f, k in (("HealthModifier", "health_modifier"), ("ManaModifier", "mana_modifier")):
        if fs.get(f, {}).get("status", "fix") == "fix":
            x[k] = float(c[f])
    expect_rows.append((e, c["name"], c["_row"], x))
parts = [expect_rows[i:i + CHUNK] for i in range(0, len(expect_rows), CHUNK)]
for k, part in enumerate(parts, start=1):
    steps = [{"action": "wait", "ms": 1000}]
    for e, name, row, x in part:
        steps.append({"action": "client_packet", "label": f"CMSG_CREATURE_QUERY {e}", "actor": "p", "opcode": 96,
                      "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False})
    for e, name, row, x in part:
        steps.append({"action": "assert", "label": f"{e} {name} matches the Bronzebeard creature cache row {row}", "actor": "p",
                      "metric": "creature_query_mismatches", "entry": int(e), "expect": x, "equals": 0, "within_ms": 5000})
    dump(f"bb-P19-N23-creature-query-matches-cache-{k}", {
        "schema": 1,
        "name": f"Bronzebeard P19.N2/N3 data check {k}/{len(parts)}: creature query responses match the live Bronzebeard cache",
        "contract": [
            "Drift guard for refs/parity/P19-creatures.tsv (N2 identity, N3 multipliers). For every creature the batch",
            f"changed (entries {part[0][0]}-{part[-1][0]}, {len(part)} of {len(expect_rows)}) the client sends CMSG_CREATURE_QUERY",
            "and the SMSG_CREATURE_QUERY_RESPONSE must equal the warcraft-reborn creature cache row (what live clients were",
            "sent): name, subname, IconName, type, family, rank, KillCredit1/2, display models and Health/Mana modifier.",
            "Fields the batch left open (refs/parity/P19-N23-done.tsv) are not compared. KillCredit is compared without",
            "the self and duplicate credits live sent, which AC would count twice. The metric returns a bitmask of the",
            "fields that differ (1 name ... 1024 mana_modifier); any change that brings the old values back fails here."],
        "timeout_ms": 600000,
        "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
        "steps": steps})
print("samples", rows)
print("view", view_new, view_old)
print("data check entries", len(expect_rows), "parts", len(parts))

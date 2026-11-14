#!/usr/bin/env python3
"""P19.M1 scenarios: Kaldros Depthbreaker in the open world and through his shrine (map 891), his kit, and a data check
of the maps' Bronzebeard content (Kaldros templates and loot items, the Twin Peaks / Temple of Kotmogu objects) against
the warcraft-reborn caches.

usage (WSL): python3 -I p19_m1_scenarios.py <scenario out dir>
"""
import csv
import gzip
import json
import os
import sys

OUT = sys.argv[1]
CACHE = "/mnt/e/Bronzebeard/refs-data/hertigservices__ascension-data/cachedata/by-mode/warcraft-reborn"
csv.field_size_limit(10 ** 9)

KALDROS = 81201
WORLD_SPAWN, BOSS_SPAWN = 12310001, 12310002
SHRINE_SPAWN, LEAVE_SPAWN = 12310011, 12310012
SHRINE, LEAVE, PORTAL = 280150, 9610005, 9610028
POOL = 38760524
SHRINE_POS = (-4751.12, 2466.51, -80.4)
ARRIVAL = (-4766.11, 2479.75)          # 20 yd out in front of the shrine (orientation 2.42), go_exit
ENTRANCE = (-1800.16, 484.45, -80.4)
BOSS_891 = (-1876.33, 397.83, -80.2)
WORLD_BOSS = (-4664.5, 2390.4, -80.2)
# The kit fight: 20 yd from the entrance towards his arena spot, on the floor (-82.4). At the entrance itself (2 yd up)
# the summon stood 3.8 yd from the leave-shrine and the raider's swings never passed the line-of-sight check.
KIT_SPOT = (-1813.4, 469.4, -82.0)
BASE_ITEMS = [12140, 18113, 18573, 18574, 18575, 18576, 18613, 18614, 18618, 18907, 18908, 18916]
HEROIC_ITEMS = [300000 + i for i in BASE_ITEMS]
US, RS = "\x1f", "\x1e"


def tsv(name):
    with gzip.open(f"{CACHE}/{name}", "rt", encoding="utf-8", newline="") as fh:
        yield from csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)


def write(name, sc):
    with open(os.path.join(OUT, f"{name}.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def A(label, actor, metric, **kw):
    return dict(action="assert", label=label, actor=actor, metric=metric, **kw)


def tp(actor, m, p):
    return [{"action": "teleport", "actor": actor, "map": m, "x": p[0], "y": p[1], "z": p[2]}, {"action": "wait", "ms": 1500}]


def raid(lead, mates):
    out = [{"action": "group", "actor": lead, "target": mates[0],
            "label": "a raid group: the world boss maps take only raids (Instance.IgnoreRaid = 0)"}]
    out += [{"action": "group", "actor": lead, "target": m} for m in mates[1:]]
    return out + [{"action": "wait", "ms": 500}]


def shrine_in(actor, difficulty):
    return [{"action": "raid_difficulty_packet", "actor": actor, "value": difficulty}, {"action": "wait", "ms": 500},
            {"action": "use_nearby_gameobject", "actor": actor, "entry": SHRINE},
            {"action": "gossip_select", "actor": actor, "option": 0, "label": "Challenge Kaldros Depthbreaker"}]


PLAYERS = [{"id": "raider", "race": 1, "class": 1, "level": 60, "melee_hit_rating": 10000, "expertise_rating": 10000}] + \
    [{"id": f"mate{i}", "race": 1, "class": 1, "level": 60} for i in range(1, 6)]
MATES = [f"mate{i}" for i in range(1, 6)]
LOC = {"map": 1, "x": SHRINE_POS[0], "y": SHRINE_POS[1], "z": SHRINE_POS[2]}

# ------------------------------------------------------------------ 1. open world
steps = [{"action": "wait", "ms": 1500},
         {"action": "set_phase", "label": "Join world phase 1, where the spawns are", "actor": "raider", "value": 1},
         {"action": "set_health", "actor": "raider", "value": 50000000, "maximum": 50000000},
         A("The Shrine of Kaldros Depthbreaker (280150) stands on the sea floor at the hollow's graveyard point",
           "raider", "spawn_placement", guid=SHRINE_SPAWN, spawn_type="gameobject", tolerance=2.0, equals=0),
         A("... and is there for the player", "raider", "nearby_gameobject_count", entry=SHRINE, min=1, within_ms=3000),
         A("Kaldros Depthbreaker's open-world spawn stands on the ground of Depthbreaker's Hollow", "raider",
           "spawn_placement", guid=WORLD_SPAWN, spawn_type="creature", tolerance=2.0, equals=0),
         {"action": "teleport", "actor": "raider", "map": 1, "x": -4698.3, "y": 2420.2, "z": -80.2,
          "label": "45 yd from him, outside his aggro range"}, {"action": "wait", "ms": 2000},
         A("The player is in Feralas (map 1)", "raider", "map_id", equals=1),
         A("... in Depthbreaker's Hollow, which is dry under the sea (measured: not in water)", "raider", "zone_id",
           equals=10239),
         A("Kaldros Depthbreaker is up in the open world", "raider", "nearby_creature_count", entry=KALDROS, min=1,
           within_ms=3000),
         A("... with the fixed Ascension pool of Azuregos and Lord Kazzak (HealthModifier 3200)", "raider",
           "nearby_creature_max_health", entry=KALDROS, equals=POOL, within_ms=3000),
         {"action": "teleport", "actor": "raider", "map": 1, "x": -4773.6, "y": 2486.3, "z": -80.2,
          "label": "past the shrine, 145 yd from his spawn"},
         {"action": "wait", "ms": 1500},
         {"action": "summon", "actor": "raider", "entry": KALDROS, "as": "kaldros", "distance": 4,
          "label": "a second Kaldros for the kill, so the shared world keeps its spawn"},
         {"action": "wait", "ms": 500},
         {"action": "attack_nearby", "actor": "raider", "entry": KALDROS, "kill": True},
         A("Kaldros dies", "kaldros", "alive", equals=0, within_ms=20000),
         {"action": "loot_creature", "actor": "raider", "target": "kaldros"},
         A("One epic item", "raider", "loot_count", quality=4, equals=1),
         A("THE LIVE RULE: an open-world kill drops the Heroic version (item level 78, 3xxxxx)", "raider",
           "loot_gear_item_level", equals=78),
         {"action": "close_loot", "actor": "raider"},
         A("No shrine rewards in the open world (no Runes of Ascension)", "raider", "item_count", item=375250, equals=0)]
write("bb-P19-M1-kaldros-open-world", {
    "schema": 1,
    "name": "Bronzebeard P19.M1: Kaldros Depthbreaker stands in Depthbreaker's Hollow, Feralas, and his shrine beside him",
    "contract": [
        "Live (news 526, 2026-04-11): Kaldros Depthbreaker, beneath the waves off Feralas, Normal and Heroic; open-world",
        "kills drop the Heroic loot (news 525). Before rev_20261127_10 he had no spawn, no script, no loot and no shrine.",
        "Spawn 12310001 (map 1, the db.exil.es spawn at Feralas 43.9/49.6) and the shrine 280150 (spawn 12310011) stand on",
        "the ground; he has the fixed 38,760,524 pool; a killed Kaldros (summoned, so the shared world keeps its spawn)",
        "drops one epic item, the Heroic one (item level 78), and no shrine rewards."],
    "timeout_ms": 120000, "location": LOC, "players": PLAYERS[:1], "steps": steps})

# ------------------------------------------------------------------ 2. shrine, Heroic, kill, portal, graveyard
steps = [{"action": "wait", "ms": 1500},
         {"action": "set_phase", "label": "Join world phase 1, where the spawns are", "actor": "raider", "value": 1},
         {"action": "set_health", "actor": "raider", "value": 50000000, "maximum": 50000000}]
steps += shrine_in("raider", 3)
steps += [{"action": "wait", "ms": 1500},
          A("Mythic/Ascended (raid difficulty 3) never opened: the shrine refuses", "raider", "map_id", equals=1)]
steps += raid("raider", MATES)
steps += shrine_in("raider", 2)
steps += [A("On Heroic the shrine takes the raid into Kaldros' map 891", "raider", "map_id", equals=891, within_ms=8000),
          A("... on Heroic", "raider", "map_difficulty", equals=2),
          A("... at the entrance (the hollow's graveyard point turned into 891)", "raider", "point_distance_2d",
            x=ENTRANCE[0], y=ENTRANCE[1], max=3),
          A("... in Depthbreaker's Hollow", "raider", "zone_id", equals=10239),
          A("The leave-shrine stands on the ground at the entrance", "raider", "spawn_placement", guid=LEAVE_SPAWN,
            spawn_type="gameobject", tolerance=2.0, equals=0),
          A("Kaldros stands on the ground in his arena", "raider", "spawn_placement", guid=BOSS_SPAWN,
            spawn_type="creature", tolerance=2.0, equals=0)]
steps += [{"action": "teleport", "actor": "mate1", "map": 891, "x": ENTRANCE[0] + 6, "y": ENTRANCE[1], "z": ENTRANCE[2],
           "ignore_access": True},
          A("A raid member joins on the entrance", "mate1", "map_id", equals=891, within_ms=10000),
          {"action": "die", "actor": "mate1"},
          {"action": "release_spirit", "label": "... dies and releases", "actor": "mate1"},
          A("THE FIX: the ghost stays in map 891 at its entrance (graveyard 12310900), not in Westfall", "mate1",
            "map_id", equals=891, within_ms=10000),
          A("... at the entrance", "mate1", "point_distance_2d", x=ENTRANCE[0], y=ENTRANCE[1], max=3)]
steps += tp("raider", 891, (BOSS_891[0] + 6, BOSS_891[1] + 6, BOSS_891[2]))
steps += [A("Kaldros is there", "raider", "nearby_creature_count", entry=KALDROS, equals=1, within_ms=3000),
          A("... with his pool on Heroic too", "raider", "nearby_creature_max_health", entry=KALDROS, equals=POOL),
          {"action": "select_nearby", "actor": "raider", "entry": KALDROS},
          {"action": "attack_nearby", "actor": "raider", "entry": KALDROS, "kill": True},
          {"action": "wait", "ms": 1500},
          {"action": "loot_nearby", "actor": "raider", "entry": KALDROS},
          A("One epic item", "raider", "loot_count", quality=4, equals=1),
          A("... his Heroic one (item level 78)", "raider", "loot_gear_item_level", equals=78),
          {"action": "close_loot", "actor": "raider"},
          A("250 Runes of Ascension", "raider", "item_count", item=375250, equals=250, within_ms=3000),
          A("100 to 150 Bazaar Tokens", "raider", "item_count", item=975001, min=100, max=152),
          A("A Treasures of Azeroth chest", "raider", "item_count", item=1615011, equals=1),
          A("The Portal to Feralas opens where he fell", "raider", "nearby_gameobject_count", entry=PORTAL, min=1,
            within_ms=3000),
          {"action": "use_nearby_gameobject", "actor": "raider", "entry": PORTAL},
          A("The portal takes the player back to Feralas", "raider", "map_id", equals=1, within_ms=8000),
          A("... in front of the shrine", "raider", "point_distance_2d", x=ARRIVAL[0], y=ARRIVAL[1], max=3)]
write("bb-P19-M1-kaldros-shrine-heroic", {
    "schema": 1,
    "name": "Bronzebeard P19.M1: the Shrine of Kaldros Depthbreaker takes a Heroic raid to map 891 and his portal brings it back",
    "contract": [
        "Live (news 525/526): the boss's shrine takes the group into his arena at the raid difficulty set on the character;",
        "Normal and Heroic, never Mythic/Ascended. rev_20261127_10 + boss_kaldros_bb.cpp: shrine 280150 (generic",
        "coa_world_boss_instance scripts) refuses difficulty 3 and takes a raid to 891 on Heroic, at the entrance; the",
        "leave-shrine and Kaldros (spawn 12310002) stand on the ground; a ghost released in 891 stays at its entrance",
        "(graveyard 12310900); his kill drops his Heroic item, pays 250 runes, 100-150 tokens and the chest, and opens",
        "the Portal to Feralas, which returns the player to the shrine."],
    "timeout_ms": 180000, "location": LOC, "players": PLAYERS, "steps": steps})

# ------------------------------------------------------------------ 3. the kit (Normal)
steps = [{"action": "wait", "ms": 1500},
         {"action": "set_phase", "label": "Join world phase 1, where the spawns are", "actor": "raider", "value": 1}]
steps += raid("raider", MATES)
steps += shrine_in("raider", 0)
steps += [A("Normal: into map 891", "raider", "map_id", equals=891, within_ms=8000),
          A("... on Normal", "raider", "map_difficulty", equals=0),
          {"action": "set_health", "actor": "raider", "value": 50000000, "maximum": 50000000},
          {"action": "teleport", "actor": "raider", "map": 891, "x": KIT_SPOT[0], "y": KIT_SPOT[1], "z": KIT_SPOT[2],
           "o": 0.0, "label": "20 yd into the hollow on its floor, facing east, where the summon appears"},
          {"action": "wait", "ms": 1000},
          {"action": "summon", "actor": "raider", "entry": KALDROS, "as": "kaldros", "distance": 4,
           "label": "a Kaldros beside the entrance (his own spawn stays for other cases)"},
          {"action": "wait", "ms": 500},
          {"action": "attack", "label": "Pull Kaldros", "actor": "raider", "target": "kaldros"},
          A("CONTROL: Kaldros fights", "kaldros", "combat", equals=1, within_ms=5000),
          A("Tidal Crash (Normal tier 700137) at the tank, 2s cast, first after 8s", "kaldros", "spell_cast_count",
            spell=700137, min=1, within_ms=16000),
          A("Tidal Rupture (700120) around him after 15s", "kaldros", "spell_cast_count", spell=700120, min=1,
            within_ms=10000),
          A("Waterlogged (700121) marks a player after 20s", "raider", "aura", spell=700121, equals=1, within_ms=10000),
          A("... and bursts 8s later (Brine Burst, the mark is gone)", "raider", "aura", spell=700121, equals=0,
            within_ms=10000),
          A("Rockfall (700126) after 30s", "kaldros", "spell_cast_count", spell=700126, min=1, within_ms=15000),
          A("Drown (700130) after 35s: the struck player is Drowned (700181)", "raider", "aura", spell=700181,
            equals=1, within_ms=10000),
          A("Seismic Smash (700129) after 45s", "kaldros", "spell_cast_count", spell=700129, min=1, within_ms=25000),
          A("CONTROL: the Heroic tier is not used on Normal", "kaldros", "spell_cast_count", spell=700159, equals=0),
          {"action": "set_health_pct", "actor": "raider", "target": "kaldros", "pct": 29},
          A("Swelling Anger (700136) below 30%", "kaldros", "aura", spell=700136, equals=1, within_ms=3000)]
write("bb-P19-M1-kaldros-kit", {
    "schema": 1,
    "name": "Bronzebeard P19.M1: Kaldros Depthbreaker fights with his own spell block (Normal tier)",
    "contract": [
        "His kit is the client's Spell.dbc block 700120-700181 (first tier on Normal, second on Heroic); timers are",
        "reconstructed (no log exists, docs/evidence/P19-M1-report.txt): Tidal Crash 8s/12s, Tidal Rupture 15s/25s,",
        "Waterlogged 20s/30s (bursts 8s later), Rockfall 30s/40s, Drown 35s/45s (Drowned for 60s), Seismic Smash",
        "45s/60s, Swelling Anger below 30%. On Normal every first-tier spell fires in that order and no Heroic one."],
    "timeout_ms": 150000, "location": LOC, "players": PLAYERS, "steps": steps})

# ------------------------------------------------------------------ 4. data check
creatures = {r["entry"]: r for r in tsv("creaturecache.tsv.gz") if r["entry"] in ("81201", "781513", "81203")}
objects = {r["entry"]: r for r in tsv("gameobjectcache.tsv.gz")
           if int(r["entry"]) in (280150, 206653, 206654, 206655, 208205, 208206, 208207) or 80149 <= int(r["entry"]) <= 80154}
want = {str(i) for i in BASE_ITEMS + HEROIC_ITEMS}
items = {r["entry"]: r for r in tsv("itemcache.tsv.gz") if r["entry"] in want}
steps = [{"action": "wait", "ms": 1000}]
for e in sorted(creatures, key=int):
    steps.append({"action": "client_packet", "label": f"CMSG_CREATURE_QUERY {e}", "actor": "p", "opcode": 96,
                  "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False})
for e in sorted(objects, key=int):
    steps.append({"action": "client_packet", "label": f"CMSG_GAMEOBJECT_QUERY {e}", "actor": "p", "opcode": 94,
                  "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False})
for e in sorted(items, key=int):
    steps.append({"action": "client_packet", "label": f"CMSG_ITEM_QUERY_SINGLE {e}", "actor": "p", "opcode": 86,
                  "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False})
for e, r in sorted(creatures.items(), key=lambda kv: int(kv[0])):
    exp = {"name": r["name"], "subname": r["subname"], "type": int(r["type"]), "family": int(r["family"]),
           "rank": int(r["rank"]), "models": [int(r[f"modelid{i}"]) for i in range(1, 5) if int(r[f"modelid{i}"])],
           "health_modifier": float(r["HealthModifier"]), "mana_modifier": float(r["ManaModifier"])}
    steps.append(A(f"{e} {r['name']} answers as the creature cache", "p", "creature_query_mismatches", entry=int(e),
                   expect=exp, equals=0, within_ms=5000))
for e, r in sorted(objects.items(), key=lambda kv: int(kv[0])):
    exp = {"display_id": int(r["displayId"]), "name": r["name"], "size": float(r["size"])}
    note = ""
    if e == "280150":
        note = " (type and Data kept: a gossip shrine, as 280142/280144)"
    else:
        exp["type"] = int(r["type"])
        exp["data"] = {str(i): int(r[f"Data{i}"]) for i in range(24)}
    steps.append(A(f"{e} {r['name']} answers as the gameobject cache{note}", "p", "gameobject_query_mismatches",
                   entry=int(e), expect=exp, equals=0, within_ms=5000))
for e, r in sorted(items.items(), key=lambda kv: int(kv[0])):
    exp = {"name": r["name"], "Quality": r["Quality"], "ItemLevel": r["ItemLevel"], "RequiredLevel": r["RequiredLevel"],
           "InventoryType": r["InventoryType"]}
    text = RS.join(f"{k}{US}{v}" for k, v in sorted(exp.items()))
    steps.append(A(f"{e} {r['name']} (Kaldros loot) answers as the item cache", "p", "item_query_mismatches",
                   item=int(e), text=text, equals=0, within_ms=5000))
missing = sorted(want - set(items), key=int)
write("bb-P19-M1-maps-data-matches-cache", {
    "schema": 1,
    "name": "Bronzebeard P19.M1 data check: Kaldros, his loot and the Twin Peaks / Kotmogu objects answer as the live caches",
    "contract": [
        "Drift guard for the maps of P19.M1 (refs/parity/P19-areas.tsv 884 891 726 998). The client queries Kaldros",
        "Depthbreaker 81201, his dummy 781513 and visage 81203 (creature cache: name, subname, type, family, rank, models,",
        "health/mana modifiers), his shrine 280150 (display, name, size; type/Data deliberately differ: gossip shrine),",
        "the Twin Peaks gates 206653-206655/208205-208207 and the Kotmogu orbs and buffs 80149-80154 (all fields), and",
        f"his {len(items)} cached loot items (name, quality, item level, required level, slot)"
        + (f"; {', '.join(missing)} not cached" if missing else "") + "."],
    "timeout_ms": 120000, "players": [{"id": "p", "race": 1, "class": 1, "level": 60}], "steps": steps})
print("written 4 scenarios;", len(creatures), "creatures,", len(objects), "objects,", len(items), "items; missing", missing)

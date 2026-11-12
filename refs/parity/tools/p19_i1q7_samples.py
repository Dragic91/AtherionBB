#!/usr/bin/env python3
"""P19.I1 in-game samples: weapon, armor in a set, use item, two Warcraft Reborn items, and one item at a scaled level.
Expected values come from the item cache and, for the scaled copy, from the ItemStat.dbc ladder (the live client's
own scaling table). usage: p19_i1q7_samples.py <work dir> <scenario out dir>"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csv  # noqa: E402
import json  # noqa: E402
import struct  # noqa: E402

import p19_i1q7_dbc as dbc  # noqa: E402
from p19_i1q7_common import n, read_cache  # noqa: E402

WORK, OUT = sys.argv[1], sys.argv[2]
US, RS = "\x1f", "\x1e"
expect = json.load(open(f"{WORK}/i1-expect.json"))
done = list(csv.DictReader(open(f"{WORK}/i1-done.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
changed = {r["id"] for r in done if r["status"] in ("fixed", "fixed (part open)", "restored")}
cache = read_cache("itemcache.tsv.gz")


def text_of(exp):
    return RS.join(f"{k}{US}{v}" for k, v in sorted(exp.items()))


def ladder(item):
    rows = []
    with open(f"{dbc.DBCDIR}/ItemStat.dbc", "rb") as fh:
        _, nrec, nf, rs, ss = struct.unpack("<4s4I", fh.read(20))
        left = nrec
        while left:
            k = min(65536, left)
            buf = fh.read(k * rs)
            left -= k
            for i in range(k):
                if struct.unpack_from("<I", buf, i * rs + 4)[0] == item:
                    rows.append(struct.unpack_from("<39I", buf, i * rs))
    return sorted((w for w in rows if 1 <= w[2] <= 80), key=lambda w: w[2])


def ladder_at(rows, level):
    lv = min(max(level, rows[0][2]), rows[-1][2])
    return [w for w in rows if w[2] <= lv][-1]


def C(e, f):
    return int(float(n(cache[e][f])))


def stat_steps(actor, e, label):
    out = []
    for i in range(1, 11):
        t, v = C(e, f"stat_type{i}"), C(e, f"stat_value{i}")
        if v:
            out.append({"action": "assert", "actor": actor, "metric": "carried_item_stat", "item": int(e), "stat": t,
                        "equals": v, "label": f"{label}: stat {t} = {v} as live"})
    return out


def query_steps(actor, e, label):
    return [{"action": "client_packet", "label": f"CMSG_ITEM_QUERY_SINGLE {e}", "actor": actor, "opcode": 86,
             "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False},
            {"action": "assert", "actor": actor, "metric": "item_query_mismatches", "item": int(e),
             "text": text_of(expect[e]), "equals": 0, "within_ms": 5000,
             "label": f"{label}: the item query response carries the live cache row {cache[e]['_row']}"}]


WEAPON, SET_ARMOR, USE, SCROLL, MOUNT, SCALED, SCALED_Q = "1153123", "14641", "19956", "1175750", "1179134", "2905", 315
USE_SPELL = 909636
for e in (WEAPON, SET_ARMOR, USE, SCROLL, MOUNT, SCALED):
    assert e in changed, e
rows = ladder(int(SCALED))
il = C(SCALED, "ItemLevel")
authored = ladder_at(rows, il)
flip = C(SCALED, "armor") == authored[28] and C(SCALED, "armor") != authored[27]  # AscensionItemLadder.cpp Ladder()


def arm(w):
    return w[28] if flip else w[27]


low_key, high_key = 10, 26  # quest 315 curve (QuestTemplateScaling.dbc): min 9, player level - 4 from level 13
row_low, row_high = ladder_at(rows, low_key), ladder_at(rows, high_key)
assert low_key == il and arm(row_low) == C(SCALED, "armor"), (il, arm(row_low), C(SCALED, "armor"))
steps = [{"action": "wait", "ms": 2000, "label": "Let the fixture settle"}]
for e, lab in ((WEAPON, "weapon Nightfall"), (SET_ARMOR, "set armor Cadaverous Walkers"),
               (USE, "use item Wushoolay's Charm"), (SCROLL, "Reborn Mystic Scroll: Aegis"),
               (MOUNT, "Reborn Reins of the Sanctum Gloomcharger")):
    steps.append({"action": "add_item", "actor": "lv60", "item": int(e)})
    steps += query_steps("lv60", e, lab)
steps += [
    {"action": "assert", "actor": "lv60", "metric": "carried_item_level", "item": int(WEAPON),
     "equals": C(WEAPON, "ItemLevel"), "label": f"Nightfall: item level {C(WEAPON, 'ItemLevel')}"},
    {"action": "assert", "actor": "lv60", "metric": "carried_item_required_level", "item": int(WEAPON),
     "equals": C(WEAPON, "RequiredLevel"), "label": f"Nightfall: required level {C(WEAPON, 'RequiredLevel')}"}]
steps += stat_steps("lv60", WEAPON, "Nightfall")
steps.append({"action": "assert", "actor": "lv60", "metric": "carried_item_armor", "item": int(SET_ARMOR),
              "equals": C(SET_ARMOR, "armor"),
              "label": f"Cadaverous Walkers (set {C(SET_ARMOR, 'itemset')}): armor {C(SET_ARMOR, 'armor')}"})
steps += stat_steps("lv60", SET_ARMOR, "Cadaverous Walkers")
cd = C(USE, "spellcooldown_1")
steps += [
    {"action": "assert", "actor": "lv60", "metric": "item_sell_price", "item": int(SCROLL), "equals": C(SCROLL, "SellPrice"),
     "label": f"Mystic Scroll: Aegis sells for {C(SCROLL, 'SellPrice')} as live (was 1)"},
    {"action": "assert", "actor": "lv60", "metric": "item_soulbound", "item": int(MOUNT), "equals": 0,
     "label": "Reins of the Sanctum Gloomcharger binds on use as live (bonding 3): not bound on receipt (was bind on pickup)"},
    {"action": "equip", "actor": "lv60", "item": int(USE), "slot": 12},
    {"action": "wait", "ms": 31000, "label": "An equipped on-use trinket starts with the 30 s equip cooldown"},
    {"action": "use_item", "actor": "lv60", "item": int(USE), "spell": USE_SPELL},
    {"action": "assert", "actor": "lv60", "metric": "cooldown_ms", "spell": USE_SPELL, "min": cd - 15000, "max": cd,
     "within_ms": 3000, "label": f"Wushoolay's Charm of Spirits: Spirit Totem cooldown {cd // 1000} s as live (was 180 s)"},
    {"action": "level_scaling_packet", "actor": "lv14", "value": 1},
    {"action": "level_scaling_packet", "actor": "lv30", "value": 1},
    {"action": "wait", "ms": 1000}]
for pid, key, row in (("lv14", low_key, row_low), ("lv30", high_key, row_high)):
    steps += [
        {"action": "prepare_quest", "actor": pid, "quest": SCALED_Q},
        {"action": "reward_quest", "actor": pid, "quest": SCALED_Q, "choice": 0},
        {"action": "assert", "actor": pid, "metric": "item_count", "item": int(SCALED), "equals": 1,
         "label": f"{pid}: The Perfect Stout pays Goat Fur Cloak {SCALED}"},
        {"action": "assert", "actor": pid, "metric": "carried_item_scaling_level", "item": int(SCALED), "equals": key,
         "within_ms": 2000, "label": f"{pid}: the cloak stores scaling key {key}"},
        {"action": "assert", "actor": pid, "metric": "carried_item_level", "item": int(SCALED), "equals": il,
         "label": f"{pid}: item level {il} as live (was 9)"},
        {"action": "assert", "actor": pid, "metric": "carried_item_armor", "item": int(SCALED), "equals": arm(row),
         "label": f"{pid}: armor {arm(row)} = ItemStat.dbc row at key {key}" + (" = the live cache armor" if key == il else "")},
        {"action": "assert", "actor": pid, "metric": "carried_item_required_level", "item": int(SCALED), "equals": row[37],
         "label": f"{pid}: required level {row[37]} from the ItemStat.dbc row at key {key}"}]
    steps += query_steps(pid, SCALED, f"{pid}: Goat Fur Cloak template fields")
sc = {
    "schema": 1,
    "name": "Bronzebeard P19.I1: restored items carry the live Bronzebeard cache stats in game, also when scaled",
    "contract": [
        "Batch I1 set item templates to the warcraft-reborn item cache (refs/parity/P19-I1-done.tsv). Samples: a weapon",
        f"(Warcraft Reborn Nightfall {WEAPON}: damage and stats), armor in a set (Cadaverous Walkers {SET_ARMOR}, set",
        f"{C(SET_ARMOR, 'itemset')}: stats), a use item (Wushoolay's Charm of Spirits {USE}: live cooldown {cd} ms) and two",
        f"Reborn range items (Mystic Scroll: Aegis {SCROLL}: quality, flags, sell price, binding; Reins of the Sanctum",
        f"Gloomcharger {MOUNT}: bind on use). Each item query matches the cache and the server-side template carries the",
        "cached stats, armor, level, price and binding. Scaled: Goat Fur Cloak 2905 (live item level 10) from The Perfect",
        "Stout 315 with native item scaling on (AscensionNativeItemScaling.cpp QuestRewardStored): a level 14 character",
        "gets scaling key 10 (QuestTemplateScaling.dbc curve: min 9, player level - 4) = the cached item level, where the",
        "ItemStat.dbc ladder row gives exactly the cached armor; a level 30 character gets key 26 and that row's armor and",
        "required level. Both copies keep the item's own template fields (item level, quality, binding)."],
    "timeout_ms": 120000,
    "players": [{"id": "lv60", "race": 1, "class": 1, "level": 60}, {"id": "lv14", "race": 3, "class": 1, "level": 14},
                {"id": "lv30", "race": 3, "class": 1, "level": 30}],
    "steps": steps}
with open(f"{OUT}/bb-P19-I1-item-stats-in-game.json", "w", encoding="utf-8", newline="\n") as fh:
    json.dump(sc, fh, indent=2, ensure_ascii=False)
    fh.write("\n")
print("samples written; scaled armor at", low_key, arm(row_low), "at", high_key, arm(row_high), "rl", row_low[37],
      row_high[37], "flip", flip)

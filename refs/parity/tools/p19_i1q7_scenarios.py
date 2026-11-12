#!/usr/bin/env python3
"""P19.I1/Q7 scenarios: item-query data check (every changed item), Q7 quest data check, Q7 turn-in samples,
I1 in-game samples. usage: p19_i1q7_scenarios.py <db export dir> <work dir> <scenario out dir>"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import csv  # noqa: E402
import json  # noqa: E402

from p19_i1q7_common import n, read_cache, read_tsv  # noqa: E402

DB, WORK, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
US, RS = "\x1f", "\x1e"
expect = json.load(open(f"{WORK}/i1-expect.json"))
done = list(csv.DictReader(open(f"{WORK}/i1-done.tsv", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE))
changed = [r["id"] for r in done if r["status"] in ("fixed", "fixed (part open)", "restored")]
cache = read_cache("itemcache.tsv.gz")


def text_of(exp):
    return RS.join(f"{k}{US}{v}" for k, v in sorted(exp.items()))


def write(name, sc):
    with open(f"{OUT}/{name}.json", "w", encoding="utf-8", newline="\n") as fh:
        json.dump(sc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


# ------------------------------------------------------------------ I1 data check
PART = 300
parts = [changed[i:i + PART] for i in range(0, len(changed), PART)]
for p, ids in enumerate(parts, start=1):
    steps = [{"action": "wait", "ms": 1000}]
    for e in ids:
        steps.append({"action": "client_packet", "label": f"CMSG_ITEM_QUERY_SINGLE {e}", "actor": "p", "opcode": 86,
                      "fields": [{"u32": int(e)}, {"u64": 0}], "consumed": False})
    for e in ids:
        steps.append({"action": "assert", "label": f"{e} {cache[e]['name'][:40]} matches cache row {cache[e]['_row']}",
                      "actor": "p", "metric": "item_query_mismatches", "item": int(e), "text": text_of(expect[e]),
                      "equals": 0, "within_ms": 5000})
    write(f"bb-P19-I1-item-query-matches-cache-{p}", {
        "schema": 1,
        "name": f"Bronzebeard P19.I1 data check {p}/{len(parts)}: item query responses match the live Bronzebeard cache",
        "contract": [
            "Drift guard for refs/parity/P19-items.tsv (batch I1). For every item the batch changed or restored",
            f"(entries {ids[0]}-{ids[-1]}, {len(ids)} of {len(changed)}) the client sends CMSG_ITEM_QUERY_SINGLE and the",
            "SMSG_ITEM_QUERY_SINGLE_RESPONSE must carry the warcraft-reborn item cache row (what live clients were sent):",
            "every field the response holds, stats as the sent type:value list, spell slots as SendItemQuerySingleResponse",
            "resolves them (cooldown/category -1 -> the Spell.dbc values). Fields left open (refs/parity/P19-I1-done.tsv:",
            "display ids the server takes from the client Item.dbc, references our DBCs lack) are not compared.",
            "Any change that brings an old value back fails here."],
        "timeout_ms": 600000,
        "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
        "steps": steps})

# ------------------------------------------------------------------ Q7
q7 = json.load(open(f"{WORK}/q7-cases.json"))
qt = read_tsv(f"{DB}/quest_template.tsv", "ID")
steps = [{"action": "wait", "ms": 1000}]
qcache = read_cache("questcache.tsv.gz")
for c in q7:
    q = str(c["quest"])
    row = qcache[q]
    parts_ = []
    for x in c["expect"]:
        i = x["slot"]
        parts_ += [f"RewardFactionID{i}{US}{x['faction']}",
                   f"RewardFactionValue{i}{US}{int(n(row[f'RewardFactionValueId{i}']))}",
                   f"RewardFactionOverride{i}{US}{int(n(row[f'RewardFactionValueIdOverride{i}']))}"]
    steps.append({"action": "assert", "label": f"{q} {c['title'][:40]}: reputation as questcache row {row['_row']}",
                  "actor": "p", "metric": "quest_template_mismatches", "quest": int(q), "text": RS.join(parts_),
                  "equals": 0})
write("bb-P19-Q7-quest-reputation-matches-cache", {
    "schema": 1,
    "name": "Bronzebeard P19.Q7 data check: quest reputation rewards match the live Bronzebeard quest cache",
    "contract": [
        f"Drift guard for refs/parity/P19-quests.tsv RewardFactionValueIdOverride rows (owner decision P19-Q7). For the",
        f"{len(q7)} quests batch Q7 changed, RewardFactionID/RewardFactionValue/RewardFactionOverride of each changed slot",
        "must equal the warcraft-reborn quest cache (override 0 + the tier id live sent), which AC pays as the",
        "QuestFactionReward.dbc tier (Player::RewardReputation). bb-P19-Q7-quest-reputation-turn-in proves the paid amount."],
    "timeout_ms": 300000,
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
    "steps": steps})

# turn-in samples: rep-only quests, one per faction, players that are neither human (Diplomacy +10%) nor hostile
ALLI, HORDE = [3, 4, 7], [2, 5, 6, 8]
TEAM = {72: ALLI, 47: ALLI, 54: ALLI, 69: ALLI, 730: ALLI, 890: ALLI, 509: ALLI, 471: ALLI,
        76: HORDE, 68: HORDE, 81: HORDE, 530: HORDE, 729: HORDE, 889: HORDE, 510: HORDE, 911: HORDE}
qa = read_tsv(f"{DB}/quest_template_addon.tsv", "ID")
rr = {r["faction"] for r in read_tsv(f"{DB}/reputation_reward_rate.tsv")} if os.path.exists(
    f"{DB}/reputation_reward_rate.tsv") else set()
picked, seen = [], set()
for c in sorted(q7, key=lambda c: (c["level"] % 7, c["level"], c["quest"])):
    if not c["rep_only"] or len(picked) >= 8 or c["zone"] <= 0:
        continue
    d, a = qt[str(c["quest"])], qa.get(str(c["quest"]), {})
    facs = [x["faction"] for x in c["expect"]]
    if any(f in (67, 469) for f in facs) or any(str(f) in rr for f in facs) or any(x["amount"] <= 0 or x["amount"] == x["ours"] for x in c["expect"]):
        continue
    key = tuple(facs)
    if key in seen or int(n(d["Flags"])) & (0x1000 | 0x8000) or int(n(a.get("SpecialFlags", "0"))) & 1:
        continue  # one per faction set; no daily/weekly or repeatable quests
    races = TEAM.get(facs[0], ALLI + HORDE)
    mask = int(n(d["AllowableRaces"]))
    race = next((r for r in races if not mask or mask & (1 << (r - 1))), None)
    cls_mask = int(n(a.get("AllowableClasses", "0")))
    cls = next((k for k in (1, 4, 9, 8, 5, 3, 11, 2, 7) if not cls_mask or cls_mask & (1 << (k - 1))), None)
    if race is None or cls is None or (race == 4 and cls == 9) or (race in (6,) and cls in (4, 9, 8, 5)):
        continue
    seen.add(key)
    picked.append((c, race, cls, max(c["level"], c["min"], 1)))
players, steps = [], [{"action": "wait", "ms": 2000}]
for k, (c, race, cls, lvl) in enumerate(picked, start=1):
    pid = f"q{k}"
    players.append({"id": pid, "race": race, "class": cls, "level": min(lvl, 60)})
    q = c["quest"]
    steps.append({"action": "prepare_quest", "actor": pid, "quest": q})
    for x in c["expect"]:
        steps.append({"action": "snapshot", "actor": pid, "metric": "reputation", "id": x["faction"],
                      "save_as": f"{pid}_rep{x['slot']}"})
    steps.append({"action": "reward_quest", "actor": pid, "quest": q, "choice": 0})
    steps.append({"action": "assert", "actor": pid, "metric": "quest_rewarded", "quest": q, "equals": 1})
    for x in c["expect"]:
        steps.append({"action": "assert", "actor": pid, "metric": "reputation", "id": x["faction"],
                      "relative_to": f"{pid}_rep{x['slot']}", "equals": x["amount"],
                      "label": f"{q} {c['title'][:40]}: faction {x['faction']} +{x['amount']:g} as live (was {x['ours']:g})"})
write("bb-P19-Q7-quest-reputation-turn-in", {
    "schema": 1,
    "name": "Bronzebeard P19.Q7: turning in a quest pays exactly the live Bronzebeard reputation amount",
    "contract": [
        "Owner decision P19-Q7: use the quest-cache amounts. Each sample is a quest whose only difference from live was",
        "the reputation amount (refs/parity/P19-quests.tsv, kind differs, RewardFactionValueIdOverride); live sent override",
        "0 and a tier id, so the reward is that QuestFactionReward.dbc tier. A non-human character (no Diplomacy bonus) at",
        "the quest level prepares and turns in the quest; its standing with the faction must rise by exactly that amount.",
        "Samples: " + "; ".join(f"{c['quest']} {c['title']} ({'/'.join(str(x['faction']) for x in c['expect'])}: "
                                f"{'/'.join(format(x['amount'], 'g') for x in c['expect'])}, was "
                                f"{'/'.join(format(x['ours'], 'g') for x in c['expect'])})" for c, _, _, _ in picked)],
    "timeout_ms": 120000,
    "players": players,
    "steps": steps})
print("item parts", len(parts), "changed", len(changed), "q7", len(q7), "turn-in samples", len(picked))
for c, race, cls, lvl in picked:
    print(" ", c["quest"], c["title"], c["expect"], "race", race, "class", cls, "level", lvl)

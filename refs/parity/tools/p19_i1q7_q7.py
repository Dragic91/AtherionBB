#!/usr/bin/env python3
"""P19.Q7 generator: quest reputation reward amounts as live Bronzebeard sent them (owner decision P19-Q7).

How AzerothCore pays quest reputation (Player::RewardReputation, Player.cpp:6517-6538): a non-zero
RewardFactionOverride<i> pays override / 100; otherwise RewardFactionValue<i> picks a column of QuestFactionReward.dbc
(row 1 for positive, row 2 for negative values; our DataDir DBC: 0 10 25 75 150 250 350 500 1000 5). The live quest
cache carries both fields as live sent them (SMSG_QUEST_QUERY_RESPONSE). Live sent override 0 on all but 5 quests, so
the live amount is the DBC tier of the cached value id. Setting override 0 and the cached value id reproduces
exactly that amount (the tier table is the same DBC), so that is the representation used.

usage: p19_i1q7_q7.py <db export dir> <sql out dir> <work out dir>
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import collections  # noqa: E402
import json  # noqa: E402

import p19_i1q7_dbc as dbc  # noqa: E402
from p19_i1q7_common import QUEST_SRC, audit_rows, n, read_cache, read_tsv  # noqa: E402

DB, SQLDIR, WORK = sys.argv[1], sys.argv[2], sys.argv[3]
FILE = "rev_20261118_61_bb_p19_q7_01_quest_reputation_amounts.sql"
nf, rs, recs, st = dbc.read("QuestFactionReward.dbc")
TIER = {}
for r in recs:
    row = dbc.u32(r, 0)
    for k in range(10):
        TIER[(row, k)] = dbc.i32(r, 1 + k)


def amount(value_id, override):
    if override:
        return override / 100
    return TIER.get((2 if value_id < 0 else 1, abs(value_id)), 0)


audit = audit_rows("P19-quests.tsv")
rows = collections.defaultdict(list)
fields_by_quest = collections.defaultdict(set)
for ln, r in enumerate(audit, start=2):
    if r["kind"] == "differs" and r["scope"] == "ok":
        fields_by_quest[r["id"]].add(r["field"])
        if r["field"].startswith(("RewardFactionValueIdOverride", "RewardFactionValueId")):
            rows[r["id"]].append((ln, r))
cache = read_cache("questcache.tsv.gz")
qt = read_tsv(f"{DB}/quest_template.tsv", "ID")
out, done, cases = [], [], []
stat = collections.Counter()
for q in sorted(rows, key=int):
    c, d = cache[q], qt.get(q)
    rep_only = all(f.startswith("RewardFaction") for f in fields_by_quest[q])
    slots = sorted({int(r["field"].split("->")[0][-1]) for _, r in rows[q]})
    lines = ",".join(str(ln) for ln, _ in rows[q])
    if not d:
        done.append((q, "open", c["Title"], "-", "quest has no template here (missing quest: Q1-Q6)", "", lines))
        stat["open_missing"] += 1
        continue
    sets, notes, expect = [], [], []
    for i in slots:
        cf, cv, co = int(n(c[f"RewardFactionId{i}"])), int(n(c[f"RewardFactionValueId{i}"])), \
            int(n(c[f"RewardFactionValueIdOverride{i}"]))
        df, dv, do = int(n(d[f"RewardFactionID{i}"])), int(n(d[f"RewardFactionValue{i}"])), \
            int(n(d[f"RewardFactionOverride{i}"]))
        if cf != df:
            notes.append(f"slot {i}: faction {df} here, {cf} live (faction mismatch: not a reputation amount, left)")
            stat["open_faction"] += 1
            continue
        live, ours = amount(cv, co), amount(dv, do)
        if (dv, do) != (cv, co):
            if dv != cv:
                sets.append(f"`RewardFactionValue{i}` = {cv}")
            if do != co:
                sets.append(f"`RewardFactionOverride{i}` = {co}")
            notes.append(f"slot {i} faction {cf}: {ours:g} -> {live:g}")
        expect.append({"slot": i, "faction": cf, "amount": live, "ours": ours})
    if sets:
        out.append(f"UPDATE `quest_template` SET {', '.join(sets)} WHERE `ID` = {q}; -- {c['Title'][:50]}: "
                   f"{'; '.join(notes)}; P19-quests.tsv:{lines} questcache row {c['_row']}")
        stat["fixed_rep_only" if rep_only else "fixed_with_other_fields"] += 1
        done.append((q, "fixed", c["Title"], "RewardFactionValue/Override", "; ".join(notes), FILE, lines))
        cases.append({"quest": int(q), "title": c["Title"], "level": int(n(c["QuestLevel"])), "min": int(n(c["MinLevel"])),
                      "flags": int(n(c["Flags"])), "rep_only": rep_only, "expect": expect, "zone": int(n(c["ZoneOrSort"]))})
    else:
        done.append((q, "open" if notes else "equivalent", c["Title"], "-", "; ".join(notes) or "already as live", "", lines))
        stat["unchanged"] += 1
os.makedirs(SQLDIR, exist_ok=True)
with open(f"{SQLDIR}/{FILE}", "w", encoding="utf-8", newline="\n") as fh:
    fh.write("-- Bronzebeard P19.Q7: quest reputation reward amounts as live Bronzebeard gave them (owner decision P19-Q7:\n"
             "-- use the cache amounts). Source: " + QUEST_SRC + "\n"
             "-- (SMSG_QUEST_QUERY_RESPONSE as live sent it), row per statement. Fixes refs/parity/P19-quests.tsv rows\n"
             "-- RewardFactionValueIdOverride<i>/RewardFactionValueId<i> (line per statement).\n"
             "-- AC pays override/100 when RewardFactionOverride<i> <> 0, else the QuestFactionReward.dbc tier of\n"
             "-- RewardFactionValue<i> (Player::RewardReputation). Live sent override 0 and a tier id on these quests, so\n"
             "-- override 0 + the cached tier id pays exactly the live amount. Idempotent: every statement sets the cached values.\n")
    for line in out:
        fh.write(line.replace("\n", " ") + "\n")
os.makedirs(WORK, exist_ok=True)
with open(f"{WORK}/q7-done.tsv", "w", encoding="utf-8", newline="\n") as fh:
    fh.write("id\tstatus\tname\tfields\tchange_or_reason\tsql\tsource_rows(P19-quests.tsv)\n")
    for r in done:
        fh.write("\t".join(str(x).replace("\t", " ") for x in r) + "\n")
json.dump(cases, open(f"{WORK}/q7-cases.json", "w"))
print(dict(stat), "quests", len(rows), "rep-only quests", sum(1 for q in rows if all(f.startswith("RewardFaction") for f in fields_by_quest[q])))

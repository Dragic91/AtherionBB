#!/usr/bin/env python3
"""Scenarios (other than this batch's) that use an item or quest this batch changed.
usage: p19_i1q7_touch.py <work dir> <scenario dir>"""
import csv
import json
import os
import sys

WORK, SC = sys.argv[1], sys.argv[2]
items = {int(r["id"]) for r in csv.DictReader(open(f"{WORK}/i1-done.tsv", encoding="utf-8"), delimiter="\t",
                                                quoting=csv.QUOTE_NONE) if r["status"] in ("fixed", "fixed (part open)", "restored")}
quests = {int(r["id"]) for r in csv.DictReader(open(f"{WORK}/q7-done.tsv", encoding="utf-8"), delimiter="\t",
                                                 quoting=csv.QUOTE_NONE) if r["status"] == "fixed"}
ITEM_KEYS = {"item", "items", "target_item", "item_guid"}
QUEST_KEYS = {"quest"}


def walk(o, hits):
    if isinstance(o, dict):
        for k, v in o.items():
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                if isinstance(x, int):
                    if k in ITEM_KEYS and x in items:
                        hits.add(("item", x))
                    if k in QUEST_KEYS and x in quests:
                        hits.add(("quest", x))
            walk(v, hits)
    elif isinstance(o, list):
        for x in o:
            walk(x, hits)


out = {}
for f in sorted(os.listdir(SC)):
    if not f.endswith(".json") or f.startswith(("bb-P19-I1-", "bb-P19-Q7-")):
        continue
    try:
        d = json.load(open(os.path.join(SC, f), encoding="utf-8"))
    except Exception:
        continue
    hits = set()
    walk(d, hits)
    if hits:
        out[f[:-5]] = sorted(hits)
for k, v in out.items():
    print(k, v[:8])
print(len(out))
print(" ".join(out))

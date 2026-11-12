#!/usr/bin/env python3
"""Write refs/parity/P19-N23-done.tsv from the N2/N3 plan (+ the Uneasy Citizen 30719 rows).
Usage: done.py <plan.tsv> <uneasy.txt> <out tsv>"""
import csv
import sys

csv.field_size_limit(1 << 30)
PLAN, UNEASY, OUT = sys.argv[1:4]
SRC = "ascension-data/cachedata/by-mode/warcraft-reborn/creaturecache.tsv.gz"
STATUS = {"fix": "fixed", "open": "open", "kept": "kept", "equivalent": "equivalent", "out_of_scope": "out_of_scope"}
FILES = {"name": "n2_01", "subname": "n2_01", "IconName": "n2_01", "type": "n2_02", "family": "n2_02", "rank": "n2_03",
         "KillCredit1": "n2_04", "KillCredit2": "n2_04", "models": "n2_05", "HealthModifier": "n3_01", "ManaModifier": "n3_01"}


def clean(v):
    return str(v).replace("\t", " ").replace("\n", " ")


rows = []
for p in csv.DictReader(open(PLAN, encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
    batch = "N3" if p["field"] in ("HealthModifier", "ManaModifier") else "N2"
    st = STATUS[p["status"]]
    fix = f"{p['old']} -> {p['new']} (rev_20261116_23_bb_p19_{FILES[p['field']]})" if st == "fixed" else ""
    rows.append([batch, p["entry"], "differs", p["field"], clean(p["new"]), st, clean(fix), clean(p["reason"]), SRC, p["cache_row"]])
for ln in open(UNEASY, encoding="utf-8"):
    tsv_line, pt, txt = ln.rstrip("\n").split("\t")
    rows.append(["N2", "30719", "no_spawn_50yd", "creature spawn near questie point zone 1244", f"map 1 {pt}", "explained", "",
                 f"Questie lists the Valley of Trials Uneasy Citizen under 30719; the live creature is 161791 'Uneasy Citizen' "
                 f"(creature cache row present, our template and SmartAI for quest 1660018): {txt}. 30719 itself is in no "
                 f"Bronzebeard cache, so its WotLK template (Spitzpatrick's Bomber, level 80, unspawned) stays",
                 "Questie-X-AscensionDB/Bronzebeard/AscensionNpcDB.lua", "139"])
rows.append(["N2", "30719", "differs", "questie:name", "Uneasy Citizen", "explained", "",
             "Questie ID error: the creature cache has no 30719; the live Uneasy Citizen is 161791 (same name in the cache, 15 spawns "
             "at the 12 Questie points); 30719 kept", "Questie-X-AscensionDB/Bronzebeard/AscensionNpcDB.lua", "139"])
with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("batch\tid\tkind\tfield\tcache_value\tstatus\tfix\tevidence_or_reason\tsource_file\tsource_row\n")
    for r in rows:
        fh.write("\t".join(r) + "\n")
print(len(rows))

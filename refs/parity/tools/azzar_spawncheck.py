"""Azzar Faire restoration: a diagnostic gameplay scenario that checks every Dawnrise (map 909) spawn of the package
against the server's terrain and vmap data (spawn_ground_gap), to find positions that float or sink.

  python3 azzar_spawncheck.py <package sql> <out scenario json>

Creatures whose template movement allows flight are skipped (they hover by design).
"""
import json
import re
import sys

pkg_sql, out = sys.argv[1:3]
sql = open(pkg_sql, encoding="utf-8").read()


def block(table):
    m = re.search(r"^INSERT INTO `%s` \((.*?)\) VALUES\n(.*?);$" % table, sql, re.M | re.S)
    cols = [c.strip(" `\n") for c in m.group(1).split(",")]
    rows = []
    for line in m.group(2).split("\n"):
        if line.startswith("("):
            rows.append(dict(zip(cols, [v.strip() for v in line.strip("(),;").split(",")])))
    return rows


flying = {r["CreatureId"] for r in block("creature_template_movement") if r.get("Flight", "0") not in ("0", "")}
steps = [{"action": "wait", "ms": 3000}]
n = 0
for table in ("gameobject", "creature"):
    for r in block(table):
        if r["map"] != "909" or (table == "creature" and r["id"] in flying):
            continue
        steps.append({"action": "assert", "label": "%s %s (%s)" % (table, r["guid"], r["id"]), "actor": "p", "metric": "spawn_ground_gap",
                      "guid": int(r["guid"]), "spawn_type": table, "min": -1.0, "max": 1.0})
        n += 1
scenario = {
    "schema": 1,
    "name": "Diagnostic: every Dawnrise Island spawn of the Azzar Faire package stands on the ground",
    "contract": "Diagnostic for the Azzar Faire restoration, not a release check: each map-909 creature (except fliers) and gameobject "
                "spawn of the package lies within a yard of the ground or floor by the server's terrain and vmap data.",
    "timeout_ms": 600000,
    "location": {"map": 909, "x": -1553.51, "y": -11464.8, "z": 102.167, "o": 0},
    "players": [{"id": "p", "race": 1, "class": 1, "level": 60}],
    "steps": steps,
}
open(out, "w", encoding="utf-8", newline="\n").write(json.dumps(scenario, indent=1) + "\n")
print(n, "spawn checks,", len(flying), "flying templates skipped")

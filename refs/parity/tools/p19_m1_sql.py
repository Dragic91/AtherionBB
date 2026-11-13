#!/usr/bin/env python3
"""P19.M1: writes rev_20261121_10_bb_p19_m1_kaldros_depthbreaker.sql from p19_m1_kaldros.sql.in with the measured
heights (point_ground_gap probe, docs/evidence/P19-M1-ground-probe.txt) and the zone map 891 reports.

usage: p19_m1_sql.py <core worktree>
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Ground under each point (z of the floor found below a probe at -75; navmesh floors in P19-M1-research.txt agree).
VALUES = {
    "KALDROS_Z_WORLD": "-82.200",
    "KALDROS_Z_891": "-82.200",
    "SHRINE_Z_WORLD": "-82.410",
    "SHRINE_Z_891": "-82.410",
    "ENTRANCE_Z_891": "-82.410",
    "ZONE_891": "10239",
}

text = open(os.path.join(HERE, "p19_m1_kaldros.sql.in"), encoding="utf-8").read()
for k, v in VALUES.items():
    text = text.replace(f"@{k}@", v)
assert not re.search(r"@[A-Z0-9_]+@", text), "unfilled placeholder"
out = os.path.join(sys.argv[1], "data/sql/updates/pending_db_world/rev_20261121_10_bb_p19_m1_kaldros_depthbreaker.sql")
open(out, "w", encoding="utf-8", newline="\n").write(text)
print(out)

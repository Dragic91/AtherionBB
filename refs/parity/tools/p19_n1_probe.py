#!/usr/bin/env python3
"""Write an exploratory scenario that reads the ground under each planned spawn at several heights
(and which warrior ranks the Beginner's Book sells at level 10/20, to pick the training proof)."""
import json
import sys

plan = [c for c in json.load(open(sys.argv[1])) if c['action'] == 'spawn' and not c.get('supertrack')]
OFFS = (40, 12, 4, 0, -8, -25)
CAND = (1100284, 1105242, 1106546, 1100285, 1106547, 1101608, 1100100, 1106343, 1100072, 1106572)
steps = [{"action": "wait", "ms": 2000}, {"action": "money", "actor": "w", "copper": 10000000},
         {"action": "gossip_hello", "actor": "w", "target": "book"},
         {"action": "assert", "label": "book window", "actor": "w", "metric": "trainer_list_packets", "min": 0, "max": 100, "within_ms": 2000},
         {"action": "assert", "label": "rows", "actor": "w", "metric": "trainer_window_rows", "min": -1, "max": 10000}]
for s in CAND:
    steps.append({"action": "assert", "label": f"state {s}", "actor": "w", "metric": "trainer_window_state", "spell": s, "min": -5, "max": 5})
    steps.append({"action": "assert", "label": f"level {s}", "actor": "w", "metric": "trainer_window_level", "spell": s, "min": -5, "max": 500})
for k, c in enumerate(plan):
    h = c['hints'][0]['z']
    for o in OFFS:
        steps.append({"action": "assert", "label": f"probe {k} {c['entry']} {c['map']} {c['x']} {c['y']} hint {h} off {o}", "actor": "w",
                      "metric": "point_ground_gap", "map": c['map'], "x": c['x'], "y": c['y'], "z": round(h + o, 2),
                      "min": -100000, "max": 100000})
sc = {"schema": 1, "name": "P19 N1 ground probe (exploratory)", "contract": ["Reads ground under planned spawns."],
      "timeout_ms": 300000, "players": [{"id": "w", "race": 1, "class": 1, "level": 10}],
      "creatures": [{"id": "book", "owner": "w", "entry": 75118, "distance": 2, "faction": 35}], "steps": steps}
json.dump(sc, open(sys.argv[2], 'w'), indent=1)
print(len(plan), 'points', len(steps), 'steps')

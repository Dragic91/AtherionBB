"""Every way a spell effect's texture can show on a flat quad, over every model a realm's spell or a class preview reaches: spell_flat_walk.py, whole. Its own mutations run each time."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "spell_flat_walk.py"), "--check", "--out", os.path.join(common.PIPELINE, "out", "offline", "spell_flat_walk.json")], 900)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("models reached", "self-test", "a preview's names")):
            result.note(line[:300])
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("spell_flat_walk.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("the first skin's geometry before any bone, and the source's lines: what a client draws is rendering/flat_read.py's. A plane by design is counted, not judged")

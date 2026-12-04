"""Every M2 by what draws it: m2_render_census.py, whole. Each row drawn other than by retail's program is a fault by name."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "m2_render_census.py"), "--check", "--out", os.path.join(common.PIPELINE, "out", "offline", "m2_render_census.json")], timeout=1800)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("files ", "models ", "self-test")):
            result.note(line[:300])
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("m2_render_census.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("a program's name, not its picture: that a row takes retail's program is read here, that the program's math equals retail's is the ledger's reading of the DXBC, row by row (LR29).")

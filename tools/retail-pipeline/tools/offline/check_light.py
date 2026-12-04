"""How light falls on the world's surfaces: ao_share_check.py by the source's own lines, linear_light_check.py by our terrain program on WARP against Forever's formula, water_glint_check.py the sun and moon on water: the bump's lost variance, the table, the layer on WARP, gi_trace_check.py GI's CPU march on fields of known answer (docs/ledger/LR48.md)."""
import os

import common


def run(result, shared):
    for tool in ("ao_share_check.py", "linear_light_check.py", "water_glint_check.py", "gi_trace_check.py"):
        code, text = common.run_tool([os.path.join(common.TOOLS, tool)], timeout=1200)
        lines = [l for l in text.strip().split("\n") if l.strip()]
        for line in lines:
            if line.startswith("FAULT"):
                result.fault(tool + ": " + line[:300])
        for line in lines[-6:]:
            result.note(tool + ": " + line[:240])
        if code and not any(f.startswith(tool) for f in result.faults):
            result.fault("%s exits %d" % (tool, code))
    result.cannot("the GPU's run of the share, the normal it rebuilds from depth, the shadow's read: rendering/ao_share_read.py on a client. "
                  "Forever's colours as its code packs them (encrypted): taken to 2.2 here, UNVERIFIED.")

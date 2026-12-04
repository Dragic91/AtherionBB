"""The colour our programs draw under BlendAdd against retail's DXBC formula, by values on Direct3D's software rasteriser (WARP): shader_value_check.py, whole, its mutations each run."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "shader_value_check.py")], 1800)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("mutation", "cases")):
            result.note(line[:300])
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("shader_value_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("WARP's arithmetic, not this GPU's driver at draw time; retail's scale is taken from its DXBC by reading, its programs are not run; cb0[5].x of an emitter taken as 1; the gradient's order against retail's own program: UNVERIFIED")

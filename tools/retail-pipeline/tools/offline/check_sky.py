"""The sky's and the air's programs against retail's own: glare_shafts_check.py (retail's sun shafts in its glare), each of its pins mutated."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "glare_shafts_check.py")], timeout=600)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines[-3:]:
        result.note(line[:240])
    for line in lines:
        if line.startswith(("FAIL", "MISSED")):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("glare_shafts_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("text and retail's instructions, not a frame: the passes' values on a client are LR47's reads (ATHERION_DEV_GLARE_SHAFTS).")
    code, text = common.run_tool([os.path.join(common.TOOLS, "forever_features_check.py")], timeout=120)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if lines:
        result.note(lines[-1][:240])
    for line in lines:
        if line.startswith("FAIL"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("forever_features_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    # LR52 (view): retail's View Distance, the fog's end and the far objects' reach at retail's horizonStart, against 0x1037fc7f0's rows, with its mutations
    code, text = common.run_tool([os.path.join(common.TOOLS, "view_distance_check.py")], timeout=300)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if lines:
        result.note(lines[-1][:240])
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("view_distance_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    # LR49 (sky5): the linear sky's programs against retail's DXBC and the switch's definition on WARP, with its mutations
    code, text = common.run_tool([os.path.join(common.TOOLS, "sky_linear_check.py")], timeout=900)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("sky_linear_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    # LR49 (sky4, sky5): the fog's volume on every see-through program, by value on WARP against the composite's own program, with its mutations;
    # --quick: each program at the fog kinds its draw gives it (152 cases; the full run, every kind on every program, by hand)
    code, text = common.run_tool([os.path.join(common.TOOLS, "fog_volume_check.py"), "--quick"], timeout=2700)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if lines:
        result.note(lines[-1][:240])
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("fog_volume_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    # LR49 (sky6): the air's colour by distance (fogEndColour) against retail's term on WARP, with its mutations, and the data it takes
    code, text = common.run_tool([os.path.join(common.TOOLS, "fog_end_colour_check.py")], timeout=900)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if lines:
        result.note(lines[-1][:240])
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("fog_end_colour_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))

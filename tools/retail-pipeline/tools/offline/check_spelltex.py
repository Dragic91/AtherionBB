"""What every texture slot, flipbook cell and ribbon scroll of every model a realm's spell reaches is painted with, resolved as the client resolves it: spell_texture_walk.py, whole. Its own mutations run each time."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "spell_texture_walk.py"), "--check", "--out", os.path.join(common.PIPELINE, "out", "offline", "spell_texture_walk.json")], 1800)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("models reached", "self-test", "slots ", "models ")) or "past the sheet for part" in line or "in retail " in line or "random start" in line:
            result.note(" ".join(line.split())[:300])
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("spell_texture_walk.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("the first skin's batches and the source's lines: what a client draws is client/Tools/Parity/rendering/texanim_read.py's. A slot no name fills is counted, not judged: retail's 0x1010f8540 grey")

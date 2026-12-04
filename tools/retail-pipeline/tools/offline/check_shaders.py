"""Every shader program the client generates or ports, through the client's real translator: shader_zero_fail.py, whole."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "shader_zero_fail.py")], timeout=5400)
    with open(os.path.join(common.PIPELINE, "out", "offline", "shaders_zero_fail.txt"), "w", encoding="utf-8", errors="replace", newline="\n") as f:
        f.write(text)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines[-4:]:
        result.note(line[:240])
    for line in lines:
        if line.startswith(("REFUSED", "UNACCOUNTED", "NOSLOT", "UNLINKED", "UNPAIRED", "retail program")) and ("malformed" in line or not line.startswith("retail program")):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("shader_zero_fail.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("fxc's verdict, not this GPU's driver at draw time: a program can compile and still draw wrong; the shader cache is filled on a client.")

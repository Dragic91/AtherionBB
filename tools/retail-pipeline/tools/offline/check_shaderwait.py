"""No program the client writes is made in a draw without the shader pool first (shader_wait_check.py, LR50 perf3)."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "shader_wait_check.py")], timeout=120)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("mutation", "ShaderCreateHlsl sites")):
            result.note(line[:240])
        if line.startswith(("FAULT", "MUTATION NOT APPLIED")) or "UNSEEN" in line:
            result.fault(line[len("FAULT "):300] if line.startswith("FAULT ") else line[:300])
    if code and not result.faults:
        result.fault("shader_wait_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    result.cannot("the engine's own .bls programs and the device's native SM5 programs (ICompileShader): not HLSL of ours; read on a client by FrameReport's made lines.")

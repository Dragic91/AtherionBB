"""The shader pool's finished mark names the translator: an edit of ShaderTranslator leaves no old mark valid (shader_mark_check.py, LR50 perf3)."""
import os

import common


def run(result, shared):
    exe = os.path.join(common.PIPELINE, "..", "client", "bin", "Win", "Atherion.exe")
    args = [os.path.join(common.TOOLS, "shader_mark_check.py")] + (["--exe", os.path.normpath(exe)] if os.path.isfile(exe) else [])
    code, text = common.run_tool(args, timeout=120)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines:
        if line.startswith(("tag of", "translator files", "mutation")) or line.endswith("built from this translator"):
            result.note(line[:240])
        if line.startswith(("FAULT", "MUTATION NOT APPLIED")) or "UNSEEN" in line:
            result.fault(line[len("FAULT "):300] if line.startswith("FAULT ") else line[:300])
    if code and not result.faults:
        result.fault("shader_mark_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    if not os.path.isfile(exe):
        result.cannot("no build in client/bin/Win: the exe's own mark name isn't read.")
    result.cannot("that the pool serves every program a draw asks for: a program never asked of the pool still compiles in its draw (read on a client, LR50).")

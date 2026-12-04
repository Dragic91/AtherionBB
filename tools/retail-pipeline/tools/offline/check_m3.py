"""Retail's M3: every chunk, library, material, texture and program of every file, and the same walk over mutated copies (retail_m3_check.py)."""
import os

import common


def run(result, shared):
    code, text = common.run_tool([os.path.join(common.TOOLS, "retail_m3_check.py")], timeout=600)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines[-5:]:
        result.note(line[:240])
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("retail_m3_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    if not any(line.startswith("totals:") for line in lines):
        result.fault("retail_m3_check.py walked nothing")
    code, text = common.run_tool([os.path.join(common.TOOLS, "retail_m3_check.py"), "--mutate"], timeout=1200)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    if code or not any(l == "mutations that survived: 0" for l in lines):
        result.fault("a mutated M3 passed: " + " | ".join(l for l in lines if "SURVIVED" in l)[:400])
    code, text = common.run_tool([os.path.join(common.TOOLS, "retail_m3_cpp_check.py"), "1000"], timeout=1500)
    lines = [l for l in text.strip().split("\n") if l.strip()]
    for line in lines[-3:]:
        result.note(line[:240])
    for line in lines:
        if line.startswith("FAULT"):
            result.fault(line[:300])
    if code and not result.faults:
        result.fault("retail_m3_cpp_check.py exits %d: %s" % (code, " | ".join(lines[-3:])[:400]))
    if not any(l.startswith("device:") for l in lines):
        result.fault("retail_m3_cpp_check.py drew nothing")
    result.cannot("how it looks against retail: retail's programs drew it on a software device, nothing here runs retail")
    result.cannot("a reader of chunks no file holds (M3ST, M3VS, M3EP, M3PT, VWTS, VIBP, VCL0-1) has no retail data to be proven on")

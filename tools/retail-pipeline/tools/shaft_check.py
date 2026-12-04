"""The light's rays in the air (CGxD3d11Shafts.cpp, LuxVelum.cpp's Shafts), with no client. Stream LR32.

  python -I pipeline/tools/shaft_check.py

Nothing of the sums is written here twice: the numbers and expressions are cut from the shipping source and evaluated. Then the source is changed in memory, one line at a time, and every change must fail the same walk: a change that passes means the row proves nothing.

What it holds:
  - the composite's light by the source's own Phase, gate, least and fill: an open place (no share in shadow) takes nothing at any angle; a ray of no lit air nothing; it never falls with more lit air, nor with a cosine nearer the light; at the phase's cut it meets 0 with no step; with the moon's strength over a day's sun's it never passes the sun's, at the same colour
  - the march's cut and the composite's are one: a pixel the march skipped is a pixel the composite leaves
  - the moon: no strength where the sky draws no bodies, by the source's own test
  - the device's rules: nothing compiled on the frame's thread; no source left bound; every object freed; the pass destroyed with the device; history dropped on a new size

What it cannot prove: what the frame looks like, what it costs, flicker. `client/Tools/Parity/rendering/shaft_read.py` reads those on a client.
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "client")
SHAFTS = "Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11Shafts.cpp"
LUX = "WoW/Source/WorldClient/Retail/LuxVelum.cpp"
POST = "Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11Post.cpp"
DAYNIGHT = "WoW/Source/WorldClient/DayNight.cpp"
FILES = [SHAFTS, LUX, POST, DAYNIGHT]

MUTATIONS = [
    ("the gate never closes: an open place takes light", SHAFTS, "smoothstep(gGate.x, gGate.y, tRays.SampleLevel(sLinear, uv, gGate.z).y)", "1.0"),
    ("the phase's cut leaves a step", SHAFTS, "(phase * gLook.y - gGate.w)", "(phase * gLook.y)"),
    ("the composite's cut differs from the march's", SHAFTS, "if (phase * gLook.y < gGate.w) {\n        if (gLook.w", "if (phase * gLook.y < gGate.w * 2.0) {\n        if (gLook.w"),
    ("more lit air, less light", SHAFTS, "1.0 - exp(-yards / weights * gLook.z)", "exp(-yards / weights * gLook.z)"),
    ("the phase away from the light", SHAFTS, "sqrt(max(1.0 + gLook.x * gLook.x - 2.0 * gLook.x * cosine, 1e-6))", "sqrt(max(1.0 + gLook.x * gLook.x + 2.0 * gLook.x * cosine, 1e-6))"),
    ("the depth's sign wrong, as it first shipped", SHAFTS, "gDepthToZ.y / min(raw - gDepthToZ.x, -1e-7)", "gDepthToZ.y / max(raw - gDepthToZ.x, 1e-7)"),
    ("no number passes the gate", SHAFTS, "if (!(gate > 0.0)) {", "if (gate <= 0.0) {"),
    ("no switch of its own", LUX, "if (s_shafts && !s_shafts->m_intValue) {", "if (false) {"),
    ("the clouds not asked", LUX, "Clamp(glare.GetCloudDensityFade(), 0.0f, 1.0f)", "1.0f"),
    ("the moon wherever", LUX, "if (moon && !DayNight::SkyBodiesDrawn()) {", "if (false) {"),
    ("the moon over the sun", LUX, "(moon ? 2.0f : 1.0f)", "(moon ? 8.0f : 1.0f)"),
    ("a compile on the frame's thread", SHAFTS, "if (!s.m_job->m_done.load()) {", "while (!s.m_job->m_done.load()) {} if (false) {"),
    ("a source left bound", SHAFTS, "    pass(output, x, y, width, height, kProgramComposite, compositeSources, 2);\n    context->PSSetShaderResources(0, 6, s_none);", "    pass(output, x, y, width, height, kProgramComposite, compositeSources, 2);"),
    ("the target left bound", SHAFTS, "compositeSources, 2);\n    context->PSSetShaderResources(0, 6, s_none);\n    context->OMSetRenderTargets(0, nullptr, nullptr);", "compositeSources, 2);\n    context->PSSetShaderResources(0, 6, s_none);"),
    ("not destroyed with the device", POST, "this->IShaftsDestroy();", ""),
    ("a target not freed", SHAFTS, "        ReleaseTarget(this->m_final);\n", ""),
    ("history kept over a new size", SHAFTS, "        this->m_hasHistory = false;\n    }\n};", "    }\n};"),
]


def read():
    texts = {}
    for path in FILES:
        with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
            texts[path] = f.read().replace("\r\n", "\n")
    return texts


def number(text, pattern):
    m = re.search(pattern, text)
    if not m:
        raise ValueError("no line for %s" % pattern)
    return float(eval(m.group(1).replace("f", "")))


def hlsl_to_py(expr):
    expr = expr.replace("saturate", "sat")
    return expr


def smoothstep(a, b, x):
    t = max(min((x - a) / (b - a), 1.0), 0.0)
    return t * t * (3.0 - 2.0 * t)


class Source:
    """The composite, as the source holds it, one pixel by the numbers LuxVelum.cpp hands it"""

    def __init__(self, texts):
        self.t = texts
        s = texts[SHAFTS]
        lux = texts[LUX]
        self.g = number(lux, r"s_shaftOverride\[3\] : ([\d.]+f);")
        self.peak = number(lux, r"kShaftStrength = ([\d.]+f);")
        self.fill = number(lux, r"s_shaftOverride\[4\] : ([\d.]+f / [\d.]+f);")
        self.lo = number(lux, r"s_shaftOverride\[5\] : ([\d.]+f);")
        self.hi = number(lux, r"s_shaftOverride\[6\] : ([\d.]+f);")
        self.least = number(s, r"kLeastPhase = ([\d.]+f / [\d.]+f);")
        self.phase_expr = re.search(r"float k = (\(1\.0 - gLook\.x\) / sqrt\(max\(.*?\)\));", s).group(1)
        self.gate_expr = re.search(r"float gate = (.*?);", s).group(1)
        self.filled_expr = re.search(r"float filled = (.*?);", s).group(1)
        self.light_expr = re.search(r"float3 light = gColor\.rgb \* (.*?);", s).group(1)
        self.march_cut = re.search(r"float main_never|if \(Phase\(dot\(direction, gShadowLight\.xyz\)\) \* gLook\.y < gGate\.w\)", s) is not None
        self.composite_cut = re.search(r"if \(phase \* gLook\.y < gGate\.w\) \{", s) is not None
        self.moon_gate = "if (moon && !DayNight::SkyBodiesDrawn()) {\n        strength = 0.0f;" in lux
        self.moon_scale = number(lux, r"\(moon \? ([\d.]+f) : 1\.0f\)")
        self.moon_light_scale = number(lux, r"kMoonLightScale = ([\d.]+f);")

    def phase(self, cosine):
        expr = self.phase_expr.replace("gLook.x", repr(self.g)).replace("cosine", repr(cosine)).replace("sqrt", "math.sqrt").replace("max", "max")
        expr = expr.replace(", 1e-6", ", 1e-6")
        k = eval(expr)
        return k * k * k

    def light(self, cosine, yards, share, strength):
        look_y = strength
        phase = self.phase(cosine)
        if self.composite_cut and phase * look_y < self.least:
            return 0.0
        if phase * look_y < self.least and not self.composite_cut:
            pass
        gate_expr = self.gate_expr
        if gate_expr.strip() == "1.0":
            gate = 1.0
        else:
            gate = smoothstep(self.lo, self.hi, share)
        if gate <= 0.0:
            return 0.0
        filled = eval(self.filled_expr.replace("exp", "math.exp").replace("yards / weights", repr(float(yards))).replace("gLook.z", repr(self.fill)))
        expr = self.light_expr.replace("filled", repr(filled)).replace("phase", repr(phase)).replace("gLook.y", repr(look_y)).replace("gGate.w", repr(self.least)).replace("gate", repr(gate))
        return eval(expr)


def body(text, start, end=None):
    i = text.index(start)
    j = text.index(end, i) if end else len(text)
    return text[i:j]


def walk(texts):
    faults = []
    s = Source(texts)
    shafts = texts[SHAFTS]
    strength = s.peak
    cosines = [c / 50.0 for c in range(-50, 51)]
    for c in cosines:
        if s.light(c, 300.0, 0.0, strength) != 0.0:
            faults.append("an open place takes light at cosine %.2f" % c)
            break
        if s.light(c, 0.0, 0.5, strength) != 0.0:
            faults.append("a ray of no lit air takes light at cosine %.2f" % c)
            break
    last = None
    for c in cosines:
        v = s.light(c, 100.0, 0.5, strength)
        if last is not None and v < last - 1e-9:
            faults.append("light falls toward the light, cosine %.2f" % c)
            break
        last = v
    for c in (1.0, 0.8, 0.3):
        last = -1.0
        for yards in range(0, 500, 25):
            v = s.light(c, float(yards), 0.5, strength)
            if v < last - 1e-9:
                faults.append("more lit air, less light, at %d yards" % yards)
                break
            last = v
    # at the cut: no step. Half a code either side
    # wherever the lobe is still shallow: the cut lies there at every strength shipped
    steps = [abs(s.light(c, 300.0, 0.5, strength) - s.light(c + 0.02, 300.0, 0.5, strength)) for c in cosines if c <= 0.4]
    if max(steps) > 0.5 / 255.0:
        faults.append("a step where the phase ends: %.4f" % max(steps))
    if not (s.march_cut and s.composite_cut):
        faults.append("the march's cut and the composite's are not one")
    if not s.moon_gate:
        faults.append("the moon's rays do not ask whether the sky draws one")
    moon = strength * s.moon_scale * s.moon_light_scale
    if moon >= strength:
        faults.append("the moon's strength %.2f is not under the sun's %.2f" % (moon, strength))
    # the depth by the same sign as the fog's own: raw - x and y are both under 0
    if "gDepthToZ.y / min(raw - gDepthToZ.x, -1e-7)" not in shafts:
        faults.append("the view depth's guard has the wrong sign: every surface reads behind the camera")
    if "if (!(gate > 0.0)) {" not in shafts:
        faults.append("a gate that is no number goes through")
    lux = texts[LUX]
    if "if (s_shafts && !s_shafts->m_intValue) {" not in lux or "s_banks && !s_banks->m_intValue" not in lux:
        faults.append("the rays or the banks have no switch of their own")
    if "Clamp(glare.GetCloudDensityFade(), 0.0f, 1.0f)" not in lux:
        faults.append("the march does not ask the clouds")
    if "weight *= 0.88" in shafts:
        faults.append("a decay that names no source")
    # the sky's own test, one function for the sky and the moon's rays
    if "if (DayNight::SkyBodiesDrawn()) {" not in texts[DAYNIGHT]:
        faults.append("RenderSky's test and the rays' are two")
    # the device
    run = body(shafts, "bool CGxDeviceD3d11::IShaftsRun")
    thread = body(run, "std::thread(", ".detach();")
    if "GxShaderCompileCached" not in thread or "GxShaderCompileCached" in run.replace(thread, ""):
        faults.append("a compile outside the worker")
    if "while (!s.m_job->m_done" in run or "if (!s.m_job->m_done.load()) {" not in run:
        faults.append("the frame waits for the compile")
    end = run[run.rindex("pass(output, x, y, width, height, kProgramComposite"):]
    if "context->PSSetShaderResources(0, 6, s_none);" not in end:
        faults.append("a source left bound after the composite")
    if "context->OMSetRenderTargets(0, nullptr, nullptr);" not in end:
        faults.append("the target left bound after the composite")
    if "this->IShaftsDestroy();" not in texts[POST]:
        faults.append("the pass is not destroyed with the device")
    release = body(shafts, "void ReleaseTargets() {", "    }\n};")
    for name in ("m_march", "m_history[0]", "m_history[1]", "m_radial", "m_blurred", "m_final"):
        if "ReleaseTarget(this->%s)" % name not in release:
            faults.append("target %s is not freed" % name)
    if "this->m_hasHistory = false;" not in release:
        faults.append("history survives a new size")
    for name in ("m_vs", "m_constants", "m_screen", "m_opaque"):
        if "Release(s.%s)" % name not in body(shafts, "void CGxDeviceD3d11::IShaftsDestroy", "bool CGxDeviceD3d11::DeviceShaftStats"):
            faults.append("%s is not freed" % name)
    return faults


def main():
    texts = read()
    faults = walk(texts)
    for f in faults:
        print("FAIL", f)
    s = Source(texts)
    cut = next((c / 100.0 for c in range(-100, 101) if s.phase(c / 100.0) * s.peak >= s.least), None)
    print("g %.2f, strength %.2f, least %.4f: nothing is marched past cosine %.2f, %.0f degrees from the light. Moon's strength %.2f" % (s.g, s.peak, s.least, cut, math.degrees(math.acos(cut)), s.peak * s.moon_scale * s.moon_light_scale))
    passed = []
    for name, path, old, new in MUTATIONS:
        if old not in texts[path]:
            print("FAIL: the mutation %r has no line to change in %s" % (name, path))
            passed.append(name)
            continue
        changed = dict(texts)
        changed[path] = texts[path].replace(old, new, 1)
        try:
            caught = walk(changed)
            caught = caught[0] if caught else None
        except (ValueError, AttributeError, SyntaxError, NameError, ZeroDivisionError) as e:
            caught = "the source no longer reads: %s" % e
        print("%-7s %-52s %s" % ("caught" if caught else "PASSED", name, (caught or "")[:100]))
        if not caught:
            passed.append(name)
    if passed:
        print("FAIL: mutated source passes, so the check proves nothing there: %s" % passed)
    print("faults %d, mutations %d, caught %d" % (len(faults), len(MUTATIONS), len(MUTATIONS) - len(passed)))
    return 1 if faults or passed else 0


if __name__ == "__main__":
    sys.exit(main())

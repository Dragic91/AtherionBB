"""The occlusion laid over the frame by the hemisphere's share against retail's own sum, from the source's own lines (docs/ledger/LR48.md).

  python -I pipeline/tools/ao_share_check.py

Retail's programs darken the hemisphere alone: RetailAmbient (RetailLighting.cpp, kRetailLightingHlsl) multiplies the hemisphere by RetailAO, and RetailLit adds the
sun. Without the prepass the occlusion is laid over what is drawn, and kSsaoSharePs (CGxD3d11Ssao.cpp) gives each pixel 1 - f (1 - ao). Nothing of either sum is
written here: a small evaluator runs the source's own lines, RetailAmbient's and RetailLit's with the occlusion and without it, the share's on the lit pixel, over
random normals, suns, colours, shadows, occlusions and sun attenuations, and the two must agree to 1e-5 of full scale. Then it changes a copy of the source one
line at a time and fails unless each change is caught.

What it cannot prove: that the GPU runs these lines as written, the normal the pass rebuilds from depth, the shadow's read (SunSeen, one read of four depths where
a surface reads a kernel), a material that is unlit, a map object's baked colour, the fog's share, the specular. Those are read on a client:
client/Tools/Parity/rendering/ao_share_read.py.
"""
import os
import re
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIGHTING = os.path.join(ROOT, "client", "WoW", "Source", "WorldClient", "Retail", "RetailLighting.cpp")
SSAO = os.path.join(ROOT, "client", "Engine", "Source", "Gx", "CGxDeviceD3d11", "CGxD3d11Ssao.cpp")


def hlsl(path, name):
    text = open(path, encoding="utf-8").read()
    m = re.search(r"const char " + name + r'\[\] = R"HLSL\((.*?)\)HLSL";', text, re.S)
    if not m:
        raise SystemExit("FAULT no %s in %s" % (name, path))
    return m.group(1)


def body(source, signature):
    at = source.find(signature)
    if at < 0:
        raise SystemExit("FAULT no %s" % signature)
    start = source.index("{", at) + 1
    depth, i = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(source[i], 0)
        i += 1
    return source[start:i - 1]


def dot(a, b):
    return (a * b).sum(axis=-1, keepdims=True)


def lerp(a, b, t):
    return a + (b - a) * t


ENV = {"dot": dot, "lerp": lerp, "pow": np.power, "max": np.maximum, "min": np.minimum, "saturate": lambda v: np.clip(v, 0.0, 1.0), "np": np}
TYPES = re.compile(r"\b(?:float[234]?|bool|int)\s+(?=[A-Za-z_])")
SWIZZLE = re.compile(r"\.(?:xyz|rgb|xyzw|rgba)\b")


def ternary(expr):
    """c ? a : b to np.where(c, a, b), by depth of parentheses: the innermost first"""
    while "?" in expr:
        q = expr.index("?")
        depth, start = 0, 0
        for i in range(q - 1, -1, -1):
            depth += {")": 1, "(": -1}.get(expr[i], 0)
            if depth < 0 or (depth == 0 and expr[i] == ","):
                start = i + 1
                break
        depth, colon, end = 0, None, len(expr)
        for i in range(q + 1, len(expr)):
            depth += {"(": 1, ")": -1}.get(expr[i], 0)
            if depth == 0 and expr[i] == ":" and colon is None:
                colon = i
            if depth < 0 or (depth == 0 and expr[i] == "," and colon is not None):
                end = i
                break
        expr = expr[:start] + "np.where(%s, %s, %s)" % (expr[start:q], expr[q + 1:colon], expr[colon + 1:end]) + expr[end:]
    return expr


def python(expr):
    return ternary(SWIZZLE.sub("", expr.strip()))


def run(lines, scope):
    """The statements of an HLSL body, in order: declarations and assignments; a return's value is the answer. Branches are the caller's."""
    for raw in lines.split(";"):
        line = re.sub(r"//[^\n]*", "", raw).strip()
        if not line or line.startswith(("[", "if", "}", "{")):
            continue
        line = TYPES.sub("", line)
        if line.startswith("return "):
            return eval(python(line[7:]), ENV, scope)
        name, _, value = line.partition("=")
        name = name.strip()
        if not re.fullmatch(r"[A-Za-z_]\w*", name):
            raise ValueError("not a statement: " + line)
        scope[name] = eval(python(value), ENV, scope)
    raise ValueError("no return")


def helper(source, signature, params):
    text = body(source, signature)
    return lambda *args: run(text, dict(zip(params, args)))


def check(lighting, share, rng, count=20000, linear=False):
    """linear: Forever's linear light (RetailLinear true): the retail side's helpers run from their own source in that mode, the join as its linear branch reads"""
    ENV["RetailLinear"] = lambda: linear
    ENV["RetailLin"] = helper(lighting, "float3 RetailLin(", ["c"])
    ENV["RetailWrap"] = helper(lighting, "float3 RetailWrap(", ["hemisphere", "toward"])
    ENV["RetailDirectColor"] = lambda: ENV["RetailLin"](ENV["_direct"])
    ambient = body(lighting, "float3 RetailAmbient(")
    lit = body(lighting, "float3 RetailLit(")
    shared = share[share.index("// RetailLighting's lines"):]
    # the shadow's read is the pass's own (SunSeen): here an input, the surface's shadow
    shared = re.sub(r"\[branch\][^{]*\{[^}]*\}", "seen = gSeen;", shared, count=1).replace("gSunAtten.w", "gLinear")
    n = rng.normal(size=(count, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    sun = rng.normal(size=(count, 3))
    sun /= np.linalg.norm(sun, axis=1, keepdims=True)
    up = np.tile([[0.0, 0.0, 1.0]], (count, 1))
    sky, horizon, ground, direct, albedo = (rng.uniform(0.0, 1.0, (count, 3)) for _ in range(5))
    shadow = rng.choice([0.0, 0.3, 1.0], (count, 1))
    ao = rng.uniform(0.2, 1.0, (count, 1))
    atten = rng.choice([1.0, 0.6], (count, 1))

    def retail(occlusion):
        scope = {"cRLUp": up, "cRLSky": sky, "cRLHorizon": horizon, "cRLGround": ground, "cRLSun": -sun, "cRLDirect": direct, "n": n, "viewPos": None, "albedo": albedo, "shadow": shadow}
        hemi = {"RetailAO": lambda _p: occlusion}
        ENV.update(hemi)
        ENV["RetailAmbient"] = lambda nn, p: run(ambient, dict(scope))
        ENV["RetailSunAttenuation"] = lambda p: atten
        ENV["_direct"] = direct
        # the join's linear branch, as RetailLightJoin reads with no lamp: (lit times the albedo to 1.2) to 1 / 2.2
        ENV["RetailLightJoin"] = (lambda value, a, p, nn: np.power(value * np.power(a, 1.2), 1.0 / 2.2)) if linear else (lambda value, a, p, nn: value)
        return run(lit, dict(scope))

    want = retail(ao)
    drawn = retail(np.ones_like(ao))
    scope = {"gUp": up, "gSky": sky, "gHorizon": horizon, "gGround": ground, "gToSun": sun, "gDirect": direct, "n": n, "gSeen": shadow, "ao": ao, "gLinear": 1.0 if linear else 0.0}
    scope["at"] = None
    ENV["SunAttenuation"] = lambda p: atten
    factor = run(shared.replace("float4(", "(").replace(", 1.0)", ")"), scope)
    got = drawn * factor
    return float(np.abs(got - want).max())


def whole(share, linear_ps):
    """The whole pixel's multiply (inside a map object, assaoAmbientShare 0, the share's sky and unoccluded early way): the pixel drawn as the encoding of
    a linear light L, the light times ao is wanted; each path's factor on the code, from its own line, must give it. Retail's lines: the code times ao"""
    rng = np.random.default_rng(7)
    ao = rng.uniform(0.0, 1.0, (20000, 1))
    light = rng.uniform(0.0, 1.0, (20000, 3))
    worst = 0.0
    early = re.search(r"float whole = ([^;]*);", share)
    final = re.search(r"return float4\((.*), 1\.0\); \}", linear_ps)
    if not early or not final:
        raise SystemExit("FAULT the whole pixel's lines are gone")
    for linear in (False, True):
        f_early = eval(python(early.group(1).replace("gSunAtten.w", "gLinear")), ENV, {"ao": ao, "gLinear": 1.0 if linear else 0.0})
        f_final = eval(python(final.group(1).replace("src.Sample(smp, i.uv).rgb", "ao")), ENV, {"ao": ao}) if linear else ao
        code = np.power(light, 1.0 / 2.2) if linear else light
        want = np.power(light * ao, 1.0 / 2.2) if linear else light * ao
        worst = max(worst, float(np.abs(code * f_early - want).max()), float(np.abs(code * f_final - want).max()))
    return worst


def main():
    lighting = hlsl(LIGHTING, "kRetailLightingHlsl")
    linear_ps = hlsl(SSAO, "kSsaoWholeLinearPs")
    share_text = hlsl(SSAO, "kSsaoSharePs")
    faults_whole = 0
    worst = whole(share_text, linear_ps)
    print("the whole pixel's multiply, both modes, 20,000 pixels: worst %.2e of full scale" % worst)
    if not worst < 1e-5:
        print("FAULT the whole pixel's multiply is not the light times ao")
        faults_whole += 1
    for old, new, where in (("pow(max(ao, 0.0), 1.0 / 2.2)", "ao", "share"), ("1.0 / 2.2), 1.0)", "1.0), 1.0)", "linear")):
        a = share_text.replace(old, new, 1) if where == "share" else share_text
        b = linear_ps.replace(old, new, 1) if where == "linear" else linear_ps
        if (old not in (share_text if where == "share" else linear_ps)) or whole(a, b) < 1e-5:
            print("FAULT the whole pixel's mutation not caught: %r" % old)
            faults_whole += 1
        else:
            print("whole pixel mutation caught: %s %r" % (where, old))
    share = hlsl(SSAO, "kSsaoSharePs")
    rng = np.random.default_rng(48)
    faults = 0
    for linear in (False, True):
        worst = check(lighting, share, rng, linear=linear)
        print("the share against %s, 20,000 pixels: worst %.2e of full scale" % ("Forever's linear sum" if linear else "retail's sum", worst))
        if not worst < 1e-5:
            print("FAULT the share does not give that sum")
            faults += 1
    mutations = [
        ("share", "0.7 + 0.4", "0.7 + 0.45"),
        ("share", "facing * 0.5 + 0.5", "facing * 0.5 + 0.6"),
        ("share", "ambient / max(ambient + sun, lin > 0.0 ? 1e-7 : 1e-4)", "ambient / max(ambient + sun * 0.5, lin > 0.0 ? 1e-7 : 1e-4)"),
        ("share", "1.0 - share * (1.0 - ao)", "1.0 - (1.0 - ao)"),
        ("share", "SunAttenuation(at) * seen;", "SunAttenuation(at);"),
        ("share", "lerp(horizon, sky, t)", "lerp(horizon, ground, t)"),
        ("share", "* SunAttenuation(at)", ""),
        ("lighting", "hemisphere * 0.7 + hemisphere * toward * 0.4", "hemisphere * 0.7 + hemisphere * toward * 0.5"),
        ("lighting", "dot(n, -cRLSun.xyz) * 0.5 + 0.5", "dot(n, -cRLSun.xyz) * 0.4 + 0.5"),
        ("lighting", "hemisphere * (0.4562627 + 0.7770233 * toward)", "hemisphere * (0.4562627 + 0.77 * toward)"),
        ("lighting", "pow(max(c, 0.0), 2.2)", "pow(max(c, 0.0), 2.0)"),
        ("share", "hemisphere * (0.4562627 + 0.7770233", "hemisphere * (0.45 + 0.7770233"),
        ("share", "pow(keep, 1.0 / 2.2)", "keep"),
        ("share", "pow(max(gDirect.rgb, 0.0), 2.2)", "gDirect.rgb"),
    ]
    caught = 0
    for which, old, new in mutations:
        if which == "share" and old not in share or which == "lighting" and old not in lighting:
            print("FAULT a mutation's line is gone from the source: %r" % old)
            faults += 1
            continue
        a = lighting.replace(old, new, 1) if which == "lighting" else lighting
        b = share.replace(old, new, 1) if which == "share" else share
        try:
            bad = max(check(a, b, np.random.default_rng(48)), check(a, b, np.random.default_rng(48), linear=True))
        except Exception:
            bad = 1.0
        if bad < 1e-5:
            print("FAULT not caught: %s %r -> %r" % (which, old, new))
            faults += 1
        else:
            caught += 1
    print("mutations caught %d of %d" % (caught, len(mutations)))
    faults += faults_whole
    print("cannot prove: the GPU's run of these lines, the normal from depth, the shadow's read, unlit materials, baked colour, fog, specular (rendering/ao_share_read.py reads those on a client)")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

"""The sun and the moon on the water (WithGlint, MaterialWaterRetail.cpp; WaterGlintTable.h), by values. docs/ledger/LR48.md, stream lit2.

  python -I pipeline/tools/water_glint_check.py          exit 0 when every line holds and every mutation is caught

The method is WoW Forever's water's, read for the method only (a table by roughness and the root of the angle, sun and moon in two channels, roughness from
filtered moments); every value is ours. Three parts:

  1. The roughness the mips take away. The program reads the bump (XTextures\\ocean\\newoceanbump.blp, from the client's own archives) four times; at a
     footprint of 2^L texels the GPU reads mip L, a box average, so the slope variance lost at that footprint is the texture's variance less mip L's (the law of
     total variance, exact for a box). WaterLost in the program models each channel's share by 1 - exp(-(texels / c)^p); its constants are read from the source and
     held to the texture's own shares, at every level, within 0.03 of the whole.
  2. The table. WaterGlintTable.h compiled as it stands and run: where alpha is far wider than the disc it must be GGX's D at the angle (within 2%); at the
     disc's centre for a lobe far narrower than the disc it must be the cone's mean, 1 / (pi (rho / 2)^2) (within 5%); it must fall with the angle in every column;
     its build is timed (it runs once, at the first water drawn).
  3. The program. Our layer over retail's water (kWaterAbove11), compiled the client's way and drawn on WARP at known inputs, the glint's colour on and off:
     the difference must be our formula of GGX by the table, Fresnel (0.02, Schlick) and Smith's height-correlated visibility, capped, in gamma and in linear
     light (within 1e-3). The table is a constant texture there, so this proves the lines that read it, not its values (part 2 does that).
Each part changes a copy of what it reads and must fail.
"""
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402

WATER = os.path.join(z.WOW, "LiquidSystem", "Retail", "MaterialWaterRetail.cpp")
TABLE = os.path.join(z.WOW, "LiquidSystem", "Retail", "WaterGlintTable.h")
BUMP = r"XTextures\ocean\newoceanbump.blp"


# 1. the bump's lost variance
def bump_shares():
    import retail_items
    import retail_world_assets as world
    from water_fields import SearchOrder
    data = SearchOrder(retail_items.client_archives()).read(BUMP)
    if data is None:
        raise SystemExit("FAULT %s is not in the client's archives" % BUMP)
    info = world.blp_info(data)
    texels = world.blp_decode(data, info, 0).astype(np.float64) / 255.0
    out = []
    for channel in (0, 1):
        t = texels[..., channel]
        whole = t.var()
        shares, level = [], t
        while True:
            shares.append((whole - level.var()) / whole)
            if level.shape[0] == 1:
                break
            level = level.reshape(level.shape[0] // 2, 2, level.shape[1] // 2, 2).mean(axis=(1, 3))
        out.append((whole, np.array(shares)))
    return texels.shape[0], out


def lost_constants(source):
    m = re.search(r"return ([0-9.e-]+) \* \(1\.0 - exp\(-pow\(texels / ([0-9.]+), ([0-9.]+)\)\)\) \+ ([0-9.e-]+) \* \(1\.0 - exp\(-pow\(texels / ([0-9.]+), ([0-9.]+)\)\)\);", source)
    if not m:
        raise SystemExit("FAULT WaterLost's line is not in the source")
    v = [float(x) for x in m.groups()]
    return [(v[0], v[1], v[2]), (v[3], v[4], v[5])]


def lost_faults(source, measured):
    faults = []
    for (whole, shares), (v0, c, p), name in zip(measured, lost_constants(source), ("x", "y")):
        model = 1.0 - np.exp(-(2.0 ** np.arange(len(shares)) / c) ** p)
        worst = float(np.abs(model - shares).max())
        print("bump %s: variance %.6e, the source's %.6e; shares by level %s; the model's worst %.4f" % (name, whole, v0, np.round(shares, 3).tolist(), worst))
        if abs(v0 - whole) > whole * 0.01 or worst > 0.03:
            faults.append("WaterLost's %s channel is not the bump's" % name)
    return faults


# 2. the table
def build_table(folder, header_text):
    head = os.path.join(folder, "WaterGlintTable.h")
    with open(head, "w", newline="\n") as f:
        f.write(header_text)
    main = os.path.join(folder, "table.cpp")
    with open(main, "w", newline="\n") as f:
        f.write('#include "WaterGlintTable.h"\n#include <chrono>\n#include <cstdio>\n'
                'int main(int, char** argv) { std::vector<float> t; auto a = std::chrono::steady_clock::now(); WaterGlint::Build(t);\n'
                ' auto b = std::chrono::steady_clock::now(); printf("ms %.2f\\n", std::chrono::duration<double, std::milli>(b - a).count());\n'
                ' FILE* f = fopen(argv[1], "wb"); fwrite(t.data(), 4, t.size(), f); fclose(f); return 0; }\n')
    exe = os.path.join(folder, "table.exe")
    script = os.path.join(folder, "table.bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O2 /fp:fast /Fe"%s" /Fo"%s\\\\" "%s"\n' % (z.vcvars(), exe, folder, main))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        raise SystemExit("FAULT the table did not build: " + (done.stdout + done.stderr)[-800:])
    out = os.path.join(folder, "table.bin")
    run = subprocess.run([exe, out], capture_output=True, text=True)
    ms = float(re.search(r"ms (\S+)", run.stdout).group(1))
    size = int(re.search(r"kTableSize = (\d+);", header_text).group(1))
    radius = [float(x) for x in re.search(r"kRadius\[2\] = \{ ([0-9.]+)f, ([0-9.]+)f \}", header_text).groups()]
    table = np.fromfile(out, dtype=np.float32).reshape(size, size, 2)
    return table, ms, size, radius


def ggx(alpha, theta):
    a2 = alpha * alpha
    d = math.cos(theta) ** 2 * (a2 - 1.0) + 1.0
    return a2 / (math.pi * d * d)


def table_faults(table, size, radius):
    faults = []
    alpha_at = lambda u: (0.1 + 0.9 * u) ** 2
    theta_at = lambda v: v * v * math.pi / 2
    worst_wide, worst_narrow, rises = 0.0, 0.0, 0
    for which in (0, 1):
        for x in range(size):
            alpha = alpha_at((x + 0.5) / size)
            column = table[:, x, which]
            rises += int((np.diff(column) > column[:-1] * 1e-4).sum())
            if alpha > 10 * radius[which]:
                for y in range(0, size, 3):
                    want = ggx(alpha, theta_at((y + 0.5) / size))
                    worst_wide = max(worst_wide, abs(column[y] / want - 1.0))
        # the narrowest lobe at the disc's centre against the cone's mean by a fine radial integral here, D's weight over the cone of radius rho / 2
        alpha, r = alpha_at(0.5 / size), radius[which] * 0.5
        theta = theta_at(0.5 / size)
        steps = 4000
        mean = sum(ggx(alpha, (k + 0.5) / steps * r) * 2 * math.pi * (k + 0.5) / steps * r * (r / steps) for k in range(steps)) / (math.pi * r * r)
        if theta < r * 0.05:
            worst_narrow = max(worst_narrow, abs(table[0, 0, which] / mean - 1.0))
        else:
            faults.append("the first row is not at the disc's centre: the narrow line cannot be read")
    print("table: wide lobes against D, worst %.4f; narrow at the centre against the cone's mean, worst %.4f; rises with the angle %d" % (worst_wide, worst_narrow, rises))
    if worst_wide > 0.02:
        faults.append("the table is not D where the lobe is wide")
    if worst_narrow > 0.02:
        faults.append("the table's narrow lobe is not the cone's mean")
    if rises:
        faults.append("the table rises with the angle")
    return faults


# 3. the program on WARP
def literals(text):
    """the C++ string literals of a span, joined, escapes undone"""
    out = []
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"', text):
        out.append(m.group(1).encode("utf-8").decode("unicode_escape"))
    return "".join(out)


def layer(source):
    """our layer's own lines as the client inserts them: kGlintHead, and WithGlint's glint after the mirror read"""
    head = re.search(r"const char kGlintHead\[\] =(.*?);\n\nstd::string WithGlint", source, re.S)
    body = re.search(r'    out \+= "float3 gS = (.*?);\n    out \+= program\.substr\(last\);', source, re.S)
    if not head or not body:
        raise SystemExit("FAULT WithGlint's lines are not in the source")
    head_text = literals(re.sub(r"//[^\n]*", "", head.group(1)))
    body_text = literals('"float3 gS = ' + re.sub(r"\n\s*//[^\n]*", "", body.group(1)))
    return head_text, body_text


def program(source):
    head, body = layer(source)
    return ("float4 cb1[45] : register(c0);\nsampler2D s1 : register(s1);\nsampler2D s5 : register(s5);\nfloat4 cBase : register(c60);\nfloat4 cN : register(c61);\nfloat4 cV : register(c62);\n" + head +
            "float4 main(float4 v1 : TEXCOORD0, float4 v2 : TEXCOORD1, float4 v3 : TEXCOORD2, float4 v6 : TEXCOORD5) : COLOR {\n"
            "    float4 r3 = cBase;\n"
            "    float3 gN = normalize(cN.xyz); float3 gV = normalize(cV.xyz); float gD = 1.0; float3 gR = float3(1.0, 1.0, 1.0); float2 gU = float2(0.0, 0.0); float2 gS4 = float2(0.0, 0.0);\n    "
            + body + "\n    return r3;\n}\n")


def unit(v):
    v = np.array(v, dtype=np.float64)
    return v / np.linalg.norm(v)


def want(case):
    """our formula, by hand: GGX by the table, Fresnel, Smith, the cap, added in gamma or in linear"""
    n, view, body, colour, base, alpha, cap, moon, linear, table = (case[k] for k in ("n", "v", "l", "colour", "base", "alpha", "cap", "moon", "linear", "table"))
    a2 = alpha * alpha
    if case.get("foot"):
        # the normal from the bump at the least footprint, combined as the program combines its four reads (a constant texture: every read the same texel), the ripples left out
        b, w, amp = case["bump"], min(10.0 * 0.001 + 0.2, 1.0), 0.7 * 1.3
        p = np.array([b[0] + b[2] - 1.0, b[1] + b[3] - 1.0])
        q = np.array([b[2] + b[0] - 1.0, b[3] + b[1] - 1.0]) * 1.4
        slope = (2.0 * w * p + (1.0 - w) * q) * amp
        n = (slope[0], slope[1], 1.0)
        texels = case["foot"]
        lost = 6.976627e-4 * (1.0 - math.exp(-(texels / 20.8) ** 1.61)) + 1.552780e-3 * (1.0 - math.exp(-(texels / 17.0) ** 1.47))
        a2 += amp * amp * (4.0 * w * w * 2.0 * lost + 1.96 * (1.0 - w) ** 2 * 2.0 * lost)
    n, view, body = unit(n), unit(view), unit(body)
    a2 = min(a2, 1.0)
    h = unit(body - view)
    nl = max(min(n @ body, 1.0), 0.0)
    nv = max(-(n @ view), 0.001)
    hv = max(min(-(h @ view), 1.0), 0.0)
    vis = 0.5 / max(nl * math.sqrt(nv * nv * (1 - a2) + a2) + nv * math.sqrt(nl * nl * (1 - a2) + a2), 1e-4)
    f = 0.02 + 0.98 * (1 - hv) ** 5
    t = table[1] if moon else table[0]
    g = np.array(colour) * min(max(body[2] * 8.0, 0.0), 1.0) * min(nl * f * t * vis, cap)
    base = np.array(base)
    return (np.power(np.power(base, 2.2) + g, 1 / 2.2) if linear else base + g), g


CASES = [
    # a low sun ahead over calm water seen at a low angle: the road of light
    {"name": "low sun, grazing view", "n": (0.0, 0.03, 1.0), "v": (0.0, 0.97, -0.24), "l": (0.0, 0.97, 0.25), "alpha": 0.08, "moon": 0, "linear": 0},
    {"name": "low sun, grazing view, linear", "n": (0.0, 0.03, 1.0), "v": (0.0, 0.97, -0.24), "l": (0.0, 0.97, 0.25), "alpha": 0.08, "moon": 0, "linear": 1},
    {"name": "high sun, steep view, rough", "n": (0.1, -0.05, 1.0), "v": (0.2, 0.5, -0.84), "l": (-0.3, -0.4, 0.86), "alpha": 0.3, "moon": 0, "linear": 1},
    {"name": "the moon, its channel", "n": (0.0, 0.0, 1.0), "v": (0.0, 0.9, -0.43), "l": (0.0, 0.9, 0.45), "alpha": 0.12, "moon": 1, "linear": 1},
    {"name": "the cap", "n": (0.0, 0.0, 1.0), "v": (0.0, 0.99, -0.1), "l": (0.0, 0.99, 0.1), "alpha": 0.02, "moon": 0, "linear": 0, "cap": 1.5},
    # the least footprint (waterGlintFoot): the normal from the bump's reads at their mips there, the roughness that footprint's lost variance
    {"name": "the footprint's normal and roughness", "n": (0.0, 0.0, 1.0), "v": (0.0, 0.97, -0.24), "l": (0.05, 0.97, 0.25), "alpha": 0.05, "moon": 0, "linear": 1,
     "foot": 8, "bump": (0.56, 0.48, 0.53, 0.5)},
    {"name": "the body under the horizon", "n": (0.0, 0.0, 1.0), "v": (0.0, 0.99, -0.1), "l": (0.0, 0.99, -0.05), "alpha": 0.1, "moon": 0, "linear": 0},
]


def inputs(case):
    rows = ["c 32 0 1.3 0 0.7", "c 43 %g %g %g 0" % tuple(case["colour"]), "c 44 0 3 0 0",
            "c 48 %s %g" % (" ".join("%.6f" % x for x in unit(case["l"])), case["alpha"]), "c 49 %d %g %d 512" % (case["moon"], case["cap"], case["linear"]),
            "c 60 %g %g %g 0.5" % tuple(case["base"]), "c 61 %g %g %g 0" % tuple(case["n"]), "c 62 %g %g %g 0" % tuple(case["v"]),
            "c 50 %g 0 0 0" % case.get("foot", 0), "t 5 %g %g %g %g" % tuple(case.get("bump", (0.5, 0.5, 0.5, 0.5))),
            "t 9 %g %g 0 1" % tuple(case["table"]), "t 1 0 0 0 1", "v TEXCOORD 5 10 0 0 1", "v TEXCOORD 1 0.1 0.2 0.3 0.4", "v TEXCOORD 2 0.5 0.6 0.7 0.8"]
    return rows


def program_faults(exe, folder, source, quiet=False):
    import shader_value_check as v
    text = program(source)
    faults = []
    for case in CASES:
        case = dict({"colour": (0.9, 0.7, 0.5), "base": (0.2, 0.3, 0.35), "cap": 8.0, "table": (3.0, 1.7)}, **case)
        key = re.sub(r"\W", "_", case["name"])
        try:
            got = v.evaluate(exe, folder, "glint_" + key, text, inputs(case))
        except RuntimeError as e:
            faults.append("%s: %s" % (case["name"], str(e)[:300]))
            continue
        expect, g = want(case)
        worst = float(np.abs(np.array(got[:3]) - expect).max())
        if not quiet:
            print("glint %-30s drawn %s want %s, glint %s: %.2e %s" % (case["name"], v.fmt(got[:3]), v.fmt(expect), v.fmt(g), worst, "ok" if worst <= 1e-3 else "FAULT"))
        if not worst <= 1e-3:
            faults.append(case["name"])
    return faults


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    faults = []
    source = z.read(WATER)
    header = z.read(TABLE)
    across, measured = bump_shares()
    if "cGlintMode.w" not in source or not re.search(r"glintRows\[1\], [^;]*, %d\.0f\);" % across, source):
        faults.append("the bump's width in the program is not the texture's %d" % across)
    faults += lost_faults(source, measured)
    bad = source.replace("texels / 20.8, 1.61", "texels / 10.4, 1.61", 1)
    if not lost_faults(bad, measured):
        faults.append("a mutation of WaterLost went unseen")
    with tempfile.TemporaryDirectory() as folder:
        table, ms, size, radius = build_table(folder, header)
        print("table: %d x %d, two channels, built in %.1f ms" % (size, size, ms))
        faults += table_faults(table, size, radius)
        for old, new in (("return a2 / (3.14159265f * d * d);", "return a2 / (3.14159265f * d);"), ("const float r = rho * 0.5f;", "const float r = rho * 2.0f;")):
            if old not in header:
                faults.append("a table mutation's line is gone: " + old)
                continue
            mutant, _, _, _ = build_table(folder, header.replace(old, new, 1))
            if not table_faults(mutant, size, radius):
                faults.append("a table mutation went unseen: " + old)
    import shader_value_check as v
    with tempfile.TemporaryDirectory() as folder:
        exe = v.build(folder)
        faults += ["program: " + x for x in program_faults(exe, folder, source)]
        for old, new in (("0.98 * gF5 * gF5 * gF5 * gF5 * gF5", "0.98 * gF5 * gF5 * gF5 * gF5"), (" * gVis, cGlintMode.y)", ", cGlintMode.y)"),
                         ("(cGlintMode.x > 0.5 ? gT.y : gT.x)", "gT.x"), ("(2.0 * gW * gP + (1.0 - gW) * gQ) * gAmp", "(gW * gP + (1.0 - gW) * gQ) * gAmp"),
                         ("return max(sqrt(max(dot(dx, dx), dot(dy, dy))), cGlintFoot.x);", "return sqrt(max(dot(dx, dx), dot(dy, dy)));"), ("pow(pow(max(r3.rgb, 0.0), 2.2) + gG, 1.0 / 2.2)", "r3.rgb + gG"), ("saturate(gL.z * 8.0)", "1.0")):
            if old not in source:
                faults.append("a program mutation's line is gone: " + old)
                continue
            seen = program_faults(exe, folder, source.replace(old, new, 1), quiet=True)
            print("program mutation %r caught by %d cases" % (old, len(seen)))
            if not seen:
                faults.append("a program mutation went unseen: " + old)
    for fault in faults:
        print("FAULT " + fault)
    print("water glint: %s" % ("PASS" if not faults else "FAIL"))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

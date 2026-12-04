"""Our terrain program in Forever's linear light against Forever's own formula, by values: the program compiled the client's way and drawn on WARP at
known inputs (shader_value_check.py's evaluator). docs/ledger/LR48.md.

  python -I pipeline/tools/linear_light_check.py        exit 0 when every case holds and every mutation is caught

Forever's formula, as its terrain programs' linear mode does it by method (read for the method only; nothing of its text is here), in our own words:
  albedo = layers^2.2 * (2 vertex colour)^2.2
  hemisphere: t = n . up; t >= 0: lerp(horizon, sky, t), else lerp(horizon, ground, -t)
  ambient = hemisphere (1.233286 w + 0.456263 (1 - w)), w = (n . -sun) / 2 + 1/2          (retail's 1.1 and 0.7 to the power 2.2)
  direct = max(n . -sun, 0) sun colour, times the sun's attenuation and the shadow
  out = albedo (ambient + direct) + specular, in linear; the specular pow(max(-h . n, 0), power) times its colour, attenuation, shadow, mask^2.2
Its colours reach the program by its own code, encrypted: here every colour is taken to 2.2 where Forever's would stand linear, UNVERIFIED as its packing.
The power is its material's own value: ours stays retail's 20, so the formula is held at 20 ("method matched, values ours").
Ours ends at 1 / 2.2, the frame's encoding: compared as ours^2.2. Off (foreverLinearLight 0) the same program must give retail's lines.
Tolerance 2e-4 on each channel. Mutations of RetailLighting.cpp that must fail: the colours left in gamma, the wrap's weights retail's, the join by squares.
"""
import math
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_value_check as v  # noqa: E402
import shader_zero_fail as z  # noqa: E402

TOL = 2e-4
NAME = [""]
LIGHT = os.path.join(z.WOW, "WorldClient", "Retail", "RetailLighting.cpp")


def norm(a):
    l = math.sqrt(sum(x * x for x in a))
    return [x / l for x in a]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


CASES = [
    # name, normal, toward the sun, layer rgba, vertex colour, shadow
    ("noon, flat", [0, 0, 1], norm([0.2, 0.1, 0.97]), [0.6, 0.5, 0.3, 0.7], [0.5, 0.5, 0.5], 1.0),
    ("low sun, slope", norm([0.3, 0.0, 0.95]), norm([0.95, 0.1, 0.12]), [0.4, 0.55, 0.25, 0.3], [0.6, 0.45, 0.5], 1.0),
    ("in shadow", [0, 0, 1], norm([0.5, 0.2, 0.6]), [0.7, 0.6, 0.5, 0.9], [0.5, 0.5, 0.5], 0.0),
    ("facing down", norm([0.1, 0.2, -0.97]), norm([0.2, 0.1, 0.97]), [0.5, 0.5, 0.5, 0.2], [0.55, 0.5, 0.45], 0.6),
    ("the sun's highlight", [0, 0, 1], norm([0.6, 0.0, 0.8]), [0.3, 0.35, 0.4, 0.8], [0.5, 0.5, 0.5], 1.0),
]
VIEWS = {"the sun's highlight": [6.06, 0.0, -8.0]}
SKY, HORIZON, GROUND, DIRECT, SPEC = [0.35, 0.40, 0.55], [0.45, 0.42, 0.40], [0.20, 0.18, 0.15], [0.9, 0.75, 0.55], [0.8, 0.7, 0.6]
VIEW = [0.4, -0.3, 12.0]    # the view looks along +z; up is the world's z here, given as the view's own


def forever(n, to_sun, layer, col, shadow, linear):
    lin = (lambda c: [max(x, 0.0) ** 2.2 for x in c]) if linear else (lambda c: c)
    albedo = [a * b for a, b in zip(lin(layer[:3]), lin([2 * c for c in col]))]
    t = dot([0, 0, 1], n)
    hemi = [h + (s - h) * t for h, s in zip(lin(HORIZON), lin(SKY))] if t >= 0 else [h + (g - h) * -t for h, g in zip(lin(HORIZON), lin(GROUND))]
    w = dot(n, to_sun) * 0.5 + 0.5
    hi, lo = (1.1 ** 2.2, 0.7 ** 2.2) if linear else (1.1, 0.7)
    ambient = [x * (hi * w + lo * (1 - w)) for x in hemi]
    direct = [max(dot(n, to_sun), 0.0) * c * shadow for c in lin(DIRECT)]
    v_ = norm(VIEWS.get(NAME[0], VIEW))
    h = norm([a - b for a, b in zip(v_, to_sun)])
    spec = max(-dot(h, n), 0.0) ** 20 * shadow * ((layer[3] ** 2.2) if linear else layer[3])
    lit = [a * (b + c) for a, b, c in zip(albedo, ambient, direct)]
    if linear:
        return [x + spec * s for x, s in zip(lit, lin(SPEC))]
    return [x + spec * s for x, s in zip(lit, SPEC)]


def inputs(n, to_sun, layer, col, shadow, linear):
    rows = ["t %d %g %g %g %g" % (i, layer[0], layer[1], layer[2], layer[3]) for i in range(4)]
    rows += ["t 4 0 0 0 %g" % shadow] + ["t %d 1 1 1 1" % i for i in range(5, 9)]
    rows += ["c %d 0 1 1 0" % (107 + i) for i in range(4)]      # heights: none, every layer's weight whole
    rows += ["c 106 0 0 0 0", "c 158 0 0 0 0"]                    # the engine's fog colour; retail's fog off
    rows += ["v TEXCOORD 0 0 0 0 0", "v TEXCOORD 1 0 0 0 0", "v TEXCOORD 2 0 0 1 0", "v TEXCOORD 3 %g %g %g 0" % tuple(n),
             "v TEXCOORD 4 %g %g %g 1" % tuple(col), "v TEXCOORD 6 %g %g %g 0" % tuple(VIEWS.get(NAME[0], VIEW))]
    rows += ["c 167 %g %g %g 0" % tuple(SKY), "c 168 %g %g %g 0" % tuple(HORIZON), "c 169 %g %g %g 0" % tuple(GROUND),
             "c 170 %g %g %g 1" % tuple(-x for x in to_sun), "c 171 %g %g %g 0" % tuple(DIRECT), "c 172 %g %g %g 1" % tuple(SPEC),
             "c 173 0 0 0 0", "c 174 0 0 0 0", "c 175 0 0 1 0", "c 176 0 0 0 0",
             "c 96 0 0 0 0", "c 97 0 0 0 0", "c 98 0 0 0 0", "c 99 0 0 0 %d" % (1 if linear else 0)]
    return rows


def program(light):
    t = z.build_table(True)
    return t.s("fog", "kRetailFogHlsl") + light + t.s("chunk", "kPixelShader")


def run(exe, folder, light, quiet=False):
    prog = program(light)
    faults = []
    for linear in (True, False):
        for name, n, to_sun, layer, col, shadow in CASES:
            NAME[0] = name
            got = v.evaluate(exe, folder, re.sub(r"\W", "_", name) + str(int(linear)), prog, inputs(n, to_sun, layer, col, shadow, linear))
            ours = [max(x, 0.0) ** 2.2 for x in got[:3]] if linear else list(got[:3])
            want = forever(n, to_sun, layer, col, shadow, linear)
            good = all(abs(a - b) <= TOL for a, b in zip(ours, want))
            if not quiet:
                print("%-6s %-16s ours %s formula %s %s" % ("linear" if linear else "retail", name, v.fmt(ours), v.fmt(want), "ok" if good else "FAULT"))
            if not good:
                faults.append("%s %s" % ("linear" if linear else "retail", name))
    return faults


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    light = z.build_table(True).s("light", "kRetailLightingHlsl")
    faults = []
    with tempfile.TemporaryDirectory() as folder:
        exe = v.build(folder)
        faults += run(exe, folder, light)
        mutations = [("colours left in gamma", "return RetailLinear() ? pow(max(c, 0.0), 2.2) : c;", "return c;"),
                     ("the wrap's weights retail's", "hemisphere * (0.4562627 + 0.7770233 * toward)", "hemisphere * (0.7 + 0.4 * toward)"),
                     ("the join by squares", "return pow(max(lit * pow(a, 1.2) + pow(a, 2.2) * buffer, 0.0), 1.0 / 2.2);", "return sqrt(lit * lit + a * a * buffer);"),
                     ("the specular added in gamma", "return RetailLinear() ? pow(pow(max(color, 0.0), 2.2) + max(add, 0.0), 1.0 / 2.2) : color + add;", "return color + add;")]
        for label, old, new in mutations:
            if old not in light:
                faults.append("a mutation's line is gone: " + label)
                continue
            seen = run(exe, folder, light.replace(old, new, 1), quiet=True)
            print("mutation %-28s caught by %d cases" % (label, len(seen)))
            if not seen:
                faults.append("mutation unseen: " + label)
    for f in faults:
        print("FAULT", f)
    print("faults", len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

"""The linear sky's programs (CGxD3d11Sky.cpp, skyLinear; ledger LR49 Part 4), by values on WARP (shader_value_check.py's shader_eval).

  python -I pipeline/tools/sky_linear_check.py          exit 0 when every case holds and every mutation is caught

1. Our HLSL of retail's dnsky_0 and dnclouds_0 at LINEAR 0 against retail's own DXBC (RetailSkyPrograms.inc, kRetailDnskyPs, kRetailDncloudsPs), drawn
   at the same inputs: vertex colours, the view direction, the sun's, the halo's angle and strengths, the noise on and off at four pixels, the lightning
   term on and off. Every channel within 1e-6.
2. LINEAR 1 against the switch's definition written here: every colour from 2.2 to linear before it is mixed (the vertex colour, the sun fog's, the cloud
   texture's, the flash's), no noise, clamped at 0; the alpha untouched. Within 2e-5.
3. The encode (kSkyEncodePs, one sample): pow(c, 1 / 2.2) plus the composite's dither at the pixel. Within 2e-5.
Mutations, each must be caught: t^3 as t^2 in our dnsky, the noise's sign dropped, the cloud's flash by lit not lit^2, the sun fog's colour not decoded at
LINEAR 1, the encode without its dither.
"""
import math
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402
import shader_value_check as v  # noqa: E402

SKY = os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "CGxD3d11Sky.cpp")
INC = os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "RetailSkyPrograms.inc")
SAME, TOL = 1e-6, 2e-5


def dxbc(name):
    m = re.search(name + r"\[\d+\]\s*=\s*\{(.*?)\};", z.read(INC), re.S)
    return bytes(int(x, 0) for x in re.findall(r"0x[0-9a-fA-F]+|\b\d+\b", m.group(1)))


def lin(c):
    return math.exp(2.2 * math.log(c)) if c > 0 else 0.0


def norm(x):
    n = math.sqrt(sum(c * c for c in x))
    return [c / n for c in x]


def sky_want(col, d, cb):
    c = [lin(x) for x in col[:3]]
    f = [lin(x) for x in cb[2][:3]]
    dd = [f[k] - c[k] for k in range(3)]
    s = [c[k] + cb[0][1] * dd[k] for k in range(3)]
    b = [c[k] + cb[2][3] * dd[k] for k in range(3)]
    w = min(max(d[3] * 50.0, 0.0), 1.0)
    toward = [b[k] + w * (s[k] - b[k]) - c[k] for k in range(3)]
    over = min(max(sum(a * b for a, b in zip(norm(d[:3]), norm(cb[1][:3]))) - cb[0][0], 0.0), 1.0)
    t = over / (1.0 - cb[0][0])
    t3 = min(max(t * t * t, 0.0), 1.0)
    rgb = [c[k] + t3 * toward[k] for k in range(3)] if over > 0 else c
    return [max(x, 0.0) for x in rgb] + [col[3]]


def clouds_want(nrm, col, tex, cb):
    lit = min(max(sum(a * b for a, b in zip(nrm[:3], cb[0][:3])), 0.0), 1.0)
    flash = lit * lit * min(max(1.0 - tex[3] * col[3], 0.0), 1.0) * abs(cb[0][3])
    base = [lin(tex[k]) * lin(col[k]) for k in range(3)]
    return [max(base[k] + flash * base[k] * lin(cb[1][k]), 0.0) for k in range(3)] + [tex[3] * col[3]]


def ign(px, py):
    f = lambda x: x - math.floor(x)
    return f(52.9829189 * f(px * 0.06711056 + py * 0.00583715))


def rows(cb):
    return ["c %d %.9g %.9g %.9g %.9g" % ((i,) + tuple(r)) for i, r in enumerate(cb)]


SKY_CASES = [  # vertex colour, dir (w the height), cb rows 0 to 5
    ((0.42, 0.55, 0.78, 1.0), (0.2, 0.95, 0.1, 0.004), [(0.8, 0.6, 0, 0), (0.25, 0.9, 0.05, 0), (0.95, 0.7, 0.45, 0.3), (0.0, 3.0, 5.0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
    ((0.42, 0.55, 0.78, 1.0), (0.2, 0.95, 0.1, 0.004), [(0.8, 0.6, 0, 0), (0.25, 0.9, 0.05, 0), (0.95, 0.7, 0.45, 0.3), (2.0 / 255.0, 3.0, 5.0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
    ((0.30, 0.25, 0.40, 0.8), (0.0, 1.0, 0.3, 0.05), [(0.9, 1.0, 0, 0), (0.0, 1.0, 0.25, 0), (0.98, 0.9, 0.6, 0.7), (2.0 / 255.0, 17.0, 90.0, 0), (1, 0.5, 0, 0), (0.25, 1, 0, 0)]),
    ((0.10, 0.12, 0.30, 1.0), (1.0, 0.0, -0.2, 0.0), [(0.5, 0.4, 0, 0), (0.0, 1.0, 0.1, 0), (0.6, 0.5, 0.4, 0.2), (0.0, 0, 0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
]
CLOUD_CASES = [  # normal, colour, texture, cb rows 0 to 4
    ((0.3, 0.9, 0.2, 0), (0.9, 0.85, 0.8, 0.7), (0.8, 0.7, 0.75, 0.6), [(0.3, 0.9, 0.2, 0.0), (1.0, 0.9, 0.8, 0), (0.0, 3.0, 5.0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
    ((0.3, 0.9, 0.2, 0), (0.9, 0.85, 0.8, 0.7), (0.8, 0.7, 0.75, 0.6), [(0.3, 0.9, 0.2, 2.5), (1.0, 0.9, 0.8, 0), (2.0 / 255.0, 3.0, 5.0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
    ((0.0, 0.6, 0.8, 0), (0.6, 0.6, 0.7, 0.4), (0.5, 0.5, 0.55, 0.3), [(0.0, 0.6, 0.8, -1.5), (0.7, 0.8, 1.0, 0), (0.0, 0, 0, 0), (1, 0, 0, 0), (0, 1, 0, 0)]),
]
PIXELS = [(0, 0), (37, 11), (130, 70), (5, 99)]
NOISE = "t 0 0.85 0.2 0.5 1"   # one value in every texel: the noise is (0.7, -0.6, 0) before its shaping


def draw(exe, folder, key, text, rows_, px, py, binary=False):
    if binary:
        path = os.path.join(folder, key + ".dxbc")
        with open(path, "wb") as f:
            f.write(text)
        rows_ = rows_ + ["dxbc"]
        hl = os.path.join(folder, key + ".txt")
        with open(hl, "w", newline="\n") as f:
            f.write("\n".join(rows_ + ["size %d %d" % (px + 1, py + 1), "at %d %d" % (px, py)]) + "\n")
        import subprocess
        done = subprocess.run([exe, path, hl], capture_output=True, text=True)
        m = re.search(r"out (\S+) (\S+) (\S+) (\S+)", done.stdout)
        if done.returncode or not m:
            raise RuntimeError("%s: %s" % (key, (done.stdout + done.stderr)[:400]))
        return tuple(float(m.group(i)) for i in range(1, 5))
    return v.evaluate(exe, folder, key, text, ["sm5"] + rows_ + ["size %d %d" % (px + 1, py + 1), "at %d %d" % (px, py)])


def run(exe, folder, texts, quiet=False):
    faults = []
    retail_sky, retail_clouds = dxbc("kRetailDnskyPs"), dxbc("kRetailDncloudsPs")
    ours = lambda lin_, name: "#define LINEAR %d\n" % lin_ + texts["kSkyLinearCommon"] + texts[name]
    for i, (col, d, cb) in enumerate(SKY_CASES):
        for px, py in PIXELS:
            inputs = rows(cb) + [NOISE, "v COLOR 0 %g %g %g %g" % col, "v TEXCOORD 0 %g %g %g %g" % d]
            a = draw(exe, folder, "rs%d_%d" % (i, px), retail_sky, inputs, px, py, True)
            b = draw(exe, folder, "os%d_%d" % (i, px), ours(0, "kDnskyLinearPs"), inputs, px, py)
            ok = max(abs(x - y) for x, y in zip(a, b)) <= SAME
            c = draw(exe, folder, "ls%d_%d" % (i, px), ours(1, "kDnskyLinearPs"), inputs, px, py)
            want = sky_want(col, d, cb)
            ok1 = max(abs(x - y) for x, y in zip(c, want)) <= TOL
            if not quiet:
                print("dnsky %d at %s: retail %s ours %s %s | linear %s want %s %s" % (i, (px, py), v.fmt(a), v.fmt(b), "ok" if ok else "FAULT", v.fmt(c), v.fmt(want), "ok" if ok1 else "FAULT"))
            faults += [] if ok else ["dnsky %d at %s: ours at LINEAR 0 is not retail's" % (i, (px, py))]
            faults += [] if ok1 else ["dnsky %d at %s: LINEAR 1 is not the switch's definition" % (i, (px, py))]
    for i, (nrm, col, tex, cb) in enumerate(CLOUD_CASES):
        for px, py in PIXELS[:2]:
            inputs = rows(cb) + ["t 0 %g %g %g %g" % tex, NOISE.replace("t 0", "t 2"), "v NORMAL 0 %g %g %g %g" % nrm, "v COLOR 0 %g %g %g %g" % col, "v TEXCOORD 0 0.3 0.6 0 0"]
            a = draw(exe, folder, "rc%d_%d" % (i, px), retail_clouds, inputs, px, py, True)
            b = draw(exe, folder, "oc%d_%d" % (i, px), ours(0, "kDncloudsLinearPs"), inputs, px, py)
            ok = max(abs(x - y) for x, y in zip(a, b)) <= SAME
            c = draw(exe, folder, "lc%d_%d" % (i, px), ours(1, "kDncloudsLinearPs"), inputs, px, py)
            want = clouds_want(nrm, col, tex, cb)
            ok1 = max(abs(x - y) for x, y in zip(c, want)) <= TOL
            if not quiet:
                print("dnclouds %d at %s: retail %s ours %s %s | linear %s want %s %s" % (i, (px, py), v.fmt(a), v.fmt(b), "ok" if ok else "FAULT", v.fmt(c), v.fmt(want), "ok" if ok1 else "FAULT"))
            faults += [] if ok else ["dnclouds %d at %s: ours at LINEAR 0 is not retail's" % (i, (px, py))]
            faults += [] if ok1 else ["dnclouds %d at %s: LINEAR 1 is not the switch's definition" % (i, (px, py))]
    for px, py in PIXELS:
        for c in ((0.2, 0.05, 0.6, 1), (0.0, 1.0, 0.003, 1)):
            out = draw(exe, folder, "enc%d" % px, texts["kSkyEncodePs"], ["t 0 %g %g %g %g" % c], px, py)
            n = (ign(px + 0.5, py + 0.5) - 0.5) * (0.99 / 255.0)
            want = [x ** (1 / 2.2) + n for x in c[:3]] + [1.0]
            ok = max(abs(x - y) for x, y in zip(out, want)) <= TOL
            if not quiet:
                print("encode at %s: %s want %s %s" % ((px, py), v.fmt(out), v.fmt(want), "ok" if ok else "FAULT"))
            faults += [] if ok else ["the encode at %s" % ((px, py),)]
    return faults


def mutated(kind):
    texts = dict(z.strings(SKY))
    rules = {"t2": ("kDnskyLinearPs", "saturate(t * (t * t))", "saturate(t * t)"),
             "sign": ("kSkyLinearCommon", "return sign(n) * (1.0 - sqrt(1.0 - abs(n))) * offset.x;", "return (1.0 - sqrt(1.0 - abs(n))) * offset.x;"),
             "flash": ("kDncloudsLinearPs", "float flash = lit * lit *", "float flash = lit *"),
             "fogcolour": ("kDnskyLinearPs", "float3 d = Lin(cb[2].rgb) - c;", "float3 d = cb[2].rgb - c;"),
             "dither": ("kSkyEncodePs", "GxDitheredForDisplay(pow(max(c, 0.0), 1.0 / 2.2), pos.xy)", "pow(max(c, 0.0), 1.0 / 2.2)")}
    const, old, new = rules[kind]
    if old not in texts[const]:
        raise SystemExit("the mutation's line is no longer in %s: fix the self-test (%s)" % (const, old))
    texts[const] = texts[const].replace(old, new, 1)
    return texts


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    with tempfile.TemporaryDirectory() as folder:
        exe = v.build(folder)
        faults = run(exe, folder, z.strings(SKY))
        for kind in ("t2", "sign", "flash", "fogcolour", "dither"):
            seen = run(exe, folder, mutated(kind), quiet=True)
            print("mutation %-9s caught by %d lines" % (kind, len(seen)))
            if not seen:
                faults.append("the mutation '%s' went unseen: the check proves nothing" % kind)
    for f in faults:
        print("FAULT " + f)
    print("%s" % ("PASS" if not faults else "FAIL"))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

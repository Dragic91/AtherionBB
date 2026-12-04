"""Retail's sun shafts in its glare, ours against retail's own programs, offline.

  python -I tools/glare_shafts_check.py            the check, then each pinned line of ours mutated: every mutation must fail
  python -I tools/glare_shafts_check.py --model    the three passes in numpy: what the harness's read should hold

Retail's programs are read from retail's own install (forever_casc.py with FOREVER_PRODUCT=wow, read-only), cut out of their GXSH and
disassembled (D3DDisassemble): sunshaftsmask.bls 2977245, sunshaftspropagate.bls 2977246, sunshafts.bls 2977849, glare.bls 5094607.
What must hold in ours (client/Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11LuxVelum.cpp, kGlare*):
  - propagate: taps k = 1..8, each 0.075, the direction scaled by 135 x the texel x the size, the start half a texel on (cb1[0].zw);
  - mask: 0 where the world stands, 1 at sky; mode 2 the mean of four (0.25 each);
  - glare: the shafts x 4 on the alpha, colour by texture and vertex;
  - the constants 0x101222ED0 and 0x10146C5F0 write: a 512 target, steps 1, 3, 5 of 1/1024, size 30.
A literal of retail's that ours lacks, or a pin of ours gone, is a FAIL.
"""
import ctypes
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
SOURCE = os.path.join(HERE, "..", "..", "client", "Engine", "Source", "Gx", "CGxDeviceD3d11", "CGxD3d11LuxVelum.cpp")
DAYNIGHT = os.path.join(HERE, "..", "..", "client", "WoW", "Source", "WorldClient", "DayNight.cpp")
PROGRAMS = {"mask": 2977245, "propagate": 2977246, "vertex": 2977849, "glare": 5094607}


def retail_programs():
    os.environ.setdefault("FOREVER_PRODUCT", "wow")
    import forever_casc
    import retail_m3_check
    local = forever_casc.Local()
    lib = retail_m3_check.d3d()
    lib.D3DDisassemble.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_char_p, ctypes.POINTER(ctypes.c_void_p)]
    out = {}
    for name, fdid in PROGRAMS.items():
        texts = []
        for code in retail_m3_check.programs(local.read(fdid)):
            blob = ctypes.c_void_p()
            if lib.D3DDisassemble(code, len(code), 0, None, ctypes.byref(blob)):
                raise SystemExit("FAIL: %s does not disassemble" % name)
            vt = ctypes.cast(blob, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ptr = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(vt[3])(blob)
            size = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(vt[4])(blob)
            texts.append(ctypes.string_at(ptr, size).decode("latin1").replace("\x00", ""))
        out[name] = texts
    return local.version, out


def retail_facts(programs):
    """What retail's DXBC says, as numbers read from its instructions"""
    prop = programs["propagate"][0]
    taps = sorted(set(float(x) for x in re.findall(r"cb2\[0\]\.xxxx, l\(([\d.]+), ([\d.]+), ([\d.]+), ([\d.]+)\)", prop) for x in x))
    taps = sorted(set(taps) | ({2.0} if "add r0.x, cb2[0].x, cb2[0].x" in prop else set()) | ({1.0} if "-cb2[0].xxxx, r1.zwzz" in prop else set()))
    weight = re.findall(r"mul o0\.xyz, r0\.xyzx, l\(([\d.]+),", prop)
    scale = re.findall(r"mul r1\.xyzw, r1\.xyzw, l\(([\d.]+),", prop)
    samples = prop.count("sample_indexable")
    mask0, mask1 = programs["mask"][0], programs["mask"][1]
    glare = programs["glare"][1]
    four = re.findall(r"mul r0\.x, r0\.x, l\(([\d.]+)\)", glare)
    return {
        "taps": taps,
        "samples": samples,
        "weight": float(weight[0]) if weight else None,
        "scale": float(scale[0]) if scale else None,
        "start": "cb1[0].zwzw" in prop and "l(0.500000, 0.500000, 0.500000, 0.500000)" in prop,
        "toward": "mov r1.xz, -cb1[1].xxxx" in prop and "mov r1.yw, cb1[1].yyyy" in prop,
        "mask_lt": "lt r0.x, r0.x, cb1[1].x" in mask0 and "l(0,0,0,0), l(1.000000,1.000000,1.000000,0)" in mask0,
        "mask_gather": "gather4" in mask1 and "l(0.250000, 0.250000, 0.250000, 0.250000)" in mask1,
        "glare_four": float(four[0]) if four else None,
        "glare_alpha": "mul o0.w, r0.x, r0.y" in glare and "mul r0.y, r1.w, v1.w" in glare,
        "glare_colour": "mul o0.xyz, r1.xyzx, v1.xyzx" in glare,
        "glare_screen": "div r0.x, v3.x, v3.w" in glare and "div r0.z, -v3.y, v3.w" in glare,
        "vertex_flip": "mul o1.xy, r0.xyxx, cb1[0].xyxx" in programs["vertex"][1],
    }


PINS = [
    ("taps", r"for \(int k = 1; k <= 8; k\+\+\)"),
    ("weight", r"return sum \* 0\.075;"),
    ("scale", r"\* \(cGlareTexel\.xy \* cGlareSize\.x\) \* 135\.0;"),
    ("toward", r"\(v1 \+ float2\(-cGlareBody\.x, cGlareBody\.y\)\)"),
    ("start", r"v1 \* 0\.5 \+ cGlareTexel\.zw \+ 0\.5"),
    ("vertex_flip", r"pos\.xy \* cGlareTexel\.xy \* 2\.0 - 1\.0"),
    ("mask_lt", r"return IsSky\(SampleDepth\(pixel\)\) \? 1\.0 : 0\.0;"),
    ("mask_gather", r"IsSky\(SampleDepth\(corner \+ float2\(x, y\) \+ 0\.5\)\) \? 0\.25 : 0\.0"),
    ("glare_four", r"\.r \* 4\.0;"),
    ("glare_alpha", r"shafts \* \(texel\.a \* colour\.a\)"),
    ("glare_colour", r"texel\.rgb \* colour\.rgb"),
    ("glare_screen", r"float2\(clip\.x / clip\.w \+ 1\.0, -clip\.y / clip\.w \+ 1\.0\) \* 0\.5"),
    ("size512", r"kGlareShaftSize = 512;"),
    ("step", r"kGlareStepUnit = 1\.0f / 1024\.0f;"),
    ("steps", r"kSteps\[3\] = \{ 1\.0f, 3\.0f, 5\.0f \};"),
    ("texel", r"Set4\(cb\.m_texel, texel, texel, 0\.5f \* texel, 0\.5f \* texel\);"),
    ("w_guard", r"glare\.m_body\[3\] >= 1\.1920929e-7f"),
]
DAYNIGHT_PINS = [
    ("size30", r"glare\.m_size = 30\.0f;"),
    ("modes", r"glare\.m_mode = s_sunShafts->m_intValue > 2 \? 2 : s_sunShafts->m_intValue;"),
    ("body", r"glare\.m_body\[3\] = full\.d3;"),
]


def check(facts, source, daynight):
    bad = []
    want = {"taps": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0], "samples": 8, "weight": 0.075, "scale": 135.0, "glare_four": 4.0}
    for k, v in want.items():
        if facts[k] != v:
            bad.append("retail's %s reads %r, the check holds %r: retail's program changed, read it again" % (k, facts[k], v))
    for k in ("start", "toward", "mask_lt", "mask_gather", "glare_alpha", "glare_colour", "glare_screen", "vertex_flip"):
        if not facts[k]:
            bad.append("retail's %s is not as read" % k)
    for name, pin in PINS:
        if not re.search(pin, source):
            bad.append("ours lacks %s" % name)
    for name, pin in DAYNIGHT_PINS:
        if not re.search(pin, daynight):
            bad.append("DayNight lacks %s" % name)
    return bad


def model(sky):
    """The three passes as ours and retail's run them, for a sky mask (n x n, 1 sky), the sun at the target's centre"""
    import numpy as np
    n = sky.shape[0]
    texel = 1.0 / n
    yy, xx = np.mgrid[0:n, 0:n] + 0.5
    v1x = xx * texel * 2 - 1
    v1y = yy * texel * 2 - 1
    body = (0.0, 0.0)
    fx = (v1x - body[0]) * texel * 30 * 135
    fy = (v1y + body[1]) * texel * 30 * 135
    sx = v1x * 0.5 + 0.5 * texel + 0.5
    sy = v1y * 0.5 + 0.5 * texel + 0.5
    img = sky.astype(np.float64)

    def bilinear(a, u, v):
        x = np.clip(u * n - 0.5, 0, n - 1)
        y = np.clip(v * n - 0.5, 0, n - 1)
        x0 = np.floor(x).astype(int)
        y0 = np.floor(y).astype(int)
        x1 = np.minimum(x0 + 1, n - 1)
        y1 = np.minimum(y0 + 1, n - 1)
        tx = x - x0
        ty = y - y0
        return (a[y0, x0] * (1 - tx) * (1 - ty) + a[y0, x1] * tx * (1 - ty) + a[y1, x0] * (1 - tx) * ty + a[y1, x1] * tx * ty)

    for step in (1 / 1024, 3 / 1024, 5 / 1024):
        acc = np.zeros_like(img)
        for k in range(1, 9):
            acc += bilinear(img, sx - k * step * fx, sy - k * step * fy)
        img = acc * 0.075
    return img


def main():
    if "--model" in sys.argv:
        import numpy as np
        n = 512
        sky = np.ones((n, n))
        open_sky = model(sky)
        print("open sky: at the body %.4f, x4 %.4f" % (open_sky[n // 2, n // 2], 4 * open_sky[n // 2, n // 2]))
        bars = np.ones((n, n))
        bars[:, (np.arange(n) // 8) % 2 == 0] = 0
        half = model(bars)
        c = half[n // 2 - 48:n // 2 + 48, n // 2 - 48:n // 2 + 48]
        print("bars of 8 texels: at the body %.4f, within 48 texels %.4f to %.4f" % (half[n // 2, n // 2], c.min(), c.max()))
        return 0
    version, programs = retail_programs()
    facts = retail_facts(programs)
    source = open(SOURCE, encoding="utf-8").read()
    daynight = open(DAYNIGHT, encoding="utf-8").read()
    bad = check(facts, source, daynight)
    print("retail %s: taps %s, %d samples, weight %s, scale %s, x%s" % (version, facts["taps"], facts["samples"], facts["weight"], facts["scale"], facts["glare_four"]))
    for b in bad:
        print("FAIL", b)
    if bad:
        return 1
    # each pin of ours taken out in turn: the check must fail every time
    missed = 0
    for name, pin in PINS:
        m = re.search(pin, source)
        mutated = source[:m.start()] + source[m.start():m.end()].replace("0", "9", 1).replace("1", "2", 1).replace("*", "/", 1) + source[m.end():]
        if mutated == source or not check(facts, mutated, daynight):
            print("MISSED mutation of", name)
            missed += 1
    for name, pin in DAYNIGHT_PINS:
        m = re.search(pin, daynight)
        mutated = daynight[:m.start()] + daynight[m.start():m.end()].replace("3", "4", 1).replace("2", "1", 1) + daynight[m.end():]
        if mutated == daynight or not check(facts, source, mutated):
            print("MISSED mutation of", name)
            missed += 1
    print("PASS" if not missed else "FAIL", "%d pins, %d mutations caught, %d missed" % (len(PINS) + len(DAYNIGHT_PINS), len(PINS) + len(DAYNIGHT_PINS) - missed, missed))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())

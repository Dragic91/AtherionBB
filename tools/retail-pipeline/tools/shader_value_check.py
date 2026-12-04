"""The colour our programs draw under BlendAdd against retail's formula, by values: each program compiled the client's own way and drawn on Direct3D's
software rasteriser (WARP) at known inputs. docs/ledger/LR45.md.

  python -I pipeline/tools/shader_value_check.py          exit 0 when every case holds and every mutation is caught

Retail's formula, from its DXBC: under the engine's blend 13 (0x101219660: cb0[24].x = 4) the colour is scaled by the alpha without the texture's,
and the alpha is left as it is; under any other blend nothing is scaled.
  combiners_mod (permutations 0, 2):            rgb *= v2.x * cb0[5].x        ours: i.col.a * edge (the element's alpha, the edge fade)
  particle_3colortex_3alphatex (permutation 2): rgb *= r0.y = visibility * cb0[5].x * v2.x (v2 = 1 from particle_color_t*; cb0[5].x the element alpha: the model's, 0x1010EBEB0)
                                                visibility: the depth fade and EXP2's cutoff test; ours: the same terms
  0x1011DC630 (ribbons):                        the vertex colour times its alpha for any blend but Alpha
  the gradient (EFFECT 7) scales its own colour under BlendAdd (cE[7].x): the general scale must not apply twice (retail's order: UNVERIFIED)
  LitSphere's added copy (DrawRetailLitSphere) draws under Add: no scale, by the source's line
Each case draws one program twice at the same inputs, the BlendAdd switch off (the colour as any other blend takes it) and on, and composes both over
a known colour behind with the engine's own factors (CGxD3d11State.cpp s_srcBlend, s_dstBlend), against retail's composition of the same inputs.
Tolerance: 2e-5, absolute, on each channel (float32 targets; one rounding of a product chain). Each run takes the scale out and squares it, in the source,
and must see both fail.

The combiner modes (LR45 round 2): retail draws a batch's two- and three-texture modes by combiners_uber_2_2.bls and combiners_uber_3_3.bls (12.1.5's
DXBC, permutation 0: `switch cb1[0].x`, the mode, one case each: base colour r5 / r6, colour after the light r4 / r7, alpha r4.w / r7.w). Each case is
transcribed below as HLSL, in place of our program's own combiner block, and both are drawn on WARP at the same inputs (three textures of distinct
colours and alphas, a vertex colour, an edge fade, the weights): the whole output, light and alpha included, must agree. Each run takes three lines of
our combiner wrong (a mode's alpha, a weight's channel, a saturate) and must see each mode fail.

The blend modes themselves, colour and alpha: each of the engine's 13 drawn on WARP under the blend state the device builds (CGxD3d11Blend.h's
GxD3d11BlendFill, compiled into shader_eval) over a known target, two source colours, against retail's factors from its Metal tables (0x102F5B980:
asc_103494D80, byte_10364EF40, byte_10364EF60, byte_10364EF80; Metal's numbers through qword_103680350 and qword_103680410) composed here. Each run
puts 3.3.5's alpha factors back for Alpha, Add and NoAlphaAdd and one colour factor wrong for BlendAdd, each in a copy of the header, and must see
each fail.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402

TOL = 2e-5
RENDER = os.path.join(z.ENGINE, "Model2", "Retail", "M2RetailRender.cpp")
VISUALS = os.path.join(z.CLIENT, "WoW", "Source", "Retail", "Visuals", "SpellVisuals.cpp")
BLEND = os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "CGxD3d11Blend.h")
TYPES = os.path.join(z.ENGINE, "Gx", "Types.h")
DEST = (0.2, 0.3, 0.4, 0.5)


def build(folder, first=None, exe_name="shader_eval.exe"):
    """shader_eval; first: an include folder searched before the tree (a mutated copy of a header)"""
    exe = os.path.join(folder, exe_name)
    sources = [os.path.join(z.CLIENT, "Tools", "ShaderCheck", "shader_eval.cpp"), os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "ShaderTranslator.cpp")]
    script = os.path.join(folder, exe_name + ".bat")
    objects = os.path.join(folder, exe_name + ".obj")
    os.makedirs(objects, exist_ok=True)
    include = ('/I"%s" ' % first if first else "") + '/I"%s"' % z.CLIENT
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O1 %s /Fe"%s" /Fo"%s\\\\" %s\n' % (z.vcvars(), include, exe, objects, " ".join('"%s"' % s for s in sources)))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        print(done.stdout[-3000:], done.stderr[-1000:])
        raise SystemExit("shader_eval did not build")
    return exe


def evaluate(exe, folder, name, text, inputs):
    """(r, g, b, a) the program draws at these inputs"""
    hlsl = os.path.join(folder, name + ".hlsl")
    rows = os.path.join(folder, name + ".txt")
    with open(hlsl, "w", newline="\n") as f:
        f.write(text)
    with open(rows, "w", newline="\n") as f:
        f.write("\n".join(inputs) + "\n")
    done = subprocess.run([exe, hlsl, rows], capture_output=True, text=True)
    m = re.search(r"out (\S+) (\S+) (\S+) (\S+)", done.stdout)
    if done.returncode or not m:
        raise RuntimeError("%s: %s" % (name, (done.stdout + done.stderr).strip()[:600]))
    return tuple(float(m.group(i)) for i in range(1, 5))


def blend_names():
    """{engine blend name: our index}"""
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"GxBlend_(\w+) = (\d+)", z.read(TYPES))}


def blend_rows():
    """[(src, dst, srcAlpha, dstAlpha)] by our index, from the device's own table (CGxD3d11Blend.h)"""
    body = re.search(r"kGxD3d11Blend\[GxBlends_Last\] = \{(.*?)\n\};", z.read(BLEND), re.S).group(1)
    return [tuple(re.findall(r"D3D11_BLEND_\w+", row)) for row in re.findall(r"\{([^{}]*)\}", body)]


def blend_table():
    """{engine blend name: (src, dst)} from the device's own table"""
    rows = blend_rows()
    return {name: rows[i][:2] for name, i in blend_names().items() if i < len(rows)}


def factor(name, src, dst):
    a = src[3]
    return {"D3D11_BLEND_ONE": (1, 1, 1, 1), "D3D11_BLEND_ZERO": (0, 0, 0, 0), "D3D11_BLEND_SRC_ALPHA": (a, a, a, a), "D3D11_BLEND_INV_SRC_ALPHA": (1 - a, 1 - a, 1 - a, 1 - a)}[name]


def compose(src, blend, table):
    s, d = table[blend]
    fs, fd = factor(s, src, DEST), factor(d, src, DEST)
    return tuple(src[i] * fs[i] + DEST[i] * fd[i] for i in range(3))


def close(a, b):
    return all(abs(x - y) <= TOL for x, y in zip(a, b))


def programs(texts):
    """The programs as the table compiles them, with the defines each case asks"""
    t = z.build_table(True)
    world = t.s("fog", "kRetailFogHlsl") + t.s("light", "kRetailLightingHlsl")
    shadow = t.s("m2", "kRetailShadowHlsl")
    src = z.strings(RENDER) if texts is None else texts
    pixel, particle, ribbon3, ribbon1 = src["kPixelShader"], src["kParticlePixelShader"], src["kRibbonPixelShader"], src["kRibbonOnePixelShader"]
    batch = lambda effect: z.defines(KEYED=0, MODE=0, TEXTURES=1, SOURCE0=0, SOURCE1=9, SOURCE2=9, EFFECT=effect) + world + shadow + pixel
    return {"batch": batch(0), "litsphere": batch(1), "gradient": batch(7),
            "particle": z.defines(MULTI=0) + world + particle, "particle3": z.defines(MULTI=1) + world + particle,
            "ribbon3": ribbon3, "ribbon1": ribbon1}


# a sun low over the batch's normal, the hemisphere's three colours, the world's up (RetailLighting.cpp's registers c167 to c175)
LIT = ["c 167 0.35 0.4 0.5 0", "c 168 0.3 0.3 0.35 0", "c 169 0.2 0.18 0.15 0", "c 170 0.3 -0.5 -0.812404 1", "c 171 0.9 0.8 0.6 0",
       "c 172 0 0 0 0", "c 174 0 0 0 0", "c 175 0 1 0 0", "c 176 0 0 0 0"]


def lit_reached(exe, folder):
    """The lit cases light, and the linear one lights otherwise than retail's lines: else they test nothing of either"""
    prog = programs(None)["batch"]
    base = [r for r in [c for c in cases() if c[0] == "batch lit a0.4 e0.7"][0][2] if not r.startswith("c 99 ")]
    unlit = evaluate(exe, folder, "reach_unlit", prog, [r for r in base if not r.startswith("c 170 ")] + ["c 219 0 0 0 0"])
    gamma = evaluate(exe, folder, "reach_gamma", prog, base + ["c 99 0 0 0 0", "c 219 0 0 0 0"])
    linear = evaluate(exe, folder, "reach_linear", prog, base + ["c 99 0 0 0 1", "c 219 0 0 0 0"])
    print("lit reach: unlit %s retail's lines %s linear %s" % (fmt(unlit), fmt(gamma), fmt(linear)))
    faults = []
    if close(unlit, gamma):
        faults.append("the lit case does not light")
    if close(gamma, linear):
        faults.append("the linear case lights as retail's lines")
    return faults


def cases():
    """(name, program, inputs without the switch, the switch's register line (off, on), retail's scale of the colour, the blend)"""
    tex = "t 0 0.8 0.6 0.4 0.5"
    tex3 = ["t 0 0.8 0.6 0.4 0.5", "t 1 0.9 0.7 0.5 0.8", "t 2 0.5 0.5 0.5 0.6"]
    out = []
    # a batch: element alpha 0.4, edge 0.7; BlendAdd and, for the other blend, Alpha (switch off by the source: the scale must not apply)
    for alpha, edge in ((0.4, 0.7), (0.0, 1.0), (1.0, 0.25)):
        base = [tex, "v TEXCOORD 0 0.9 0.8 0.7 %g" % alpha, "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 %g 0" % edge,
                "v TEXCOORD 3 0 0 -5 1", "v TEXCOORD 4 0 0 1 0", "c 202 0 0 0 0", "c 201 1 1 1 1", "c 215 0 1 0 0"]
        out.append(("batch a%g e%g" % (alpha, edge), "batch", base, ("c 219 0 0 0 0", "c 219 0 0 1 0"), alpha * edge, "BlendAdd"))
        out.append(("litsphere a%g e%g" % (alpha, edge), "litsphere", base + ["c 208 1 1 1 0", "t 3 0.5 0.5 0.5 1"], ("c 219 0 0 0 0", "c 219 0 0 1 0"), alpha * edge, "BlendAdd"))
        # the gradient (combiners_mod permutation 100): the base scaled before its ramp, the effect's colour by its own visibility (cE[7].x, in both
        # draws), the mix after. At weight 0 the colour is the base's, scaled by the fade; at weight 1 on a flat ramp the effect's colour reads no
        # luminance, so the switch changes nothing
        ramp = ["c 208 0.3 0.4 0.5 0", "c 209 0.3 0.4 0.5 0", "c 210 0.3 0.4 0.5 0.5", "c 211 0.5 0.5 0.5 2"]
        out.append(("gradient w0 a%g e%g" % (alpha, edge), "gradient", base + ramp + ["c 214 1 0 0 0", "c 215 1 1 0 0"], ("c 219 0 0 0 0", "c 219 0 0 1 0"), alpha * edge, "BlendAdd"))
        out.append(("gradient w1 a%g e%g" % (alpha, edge), "gradient", base + ramp + ["c 214 1 1 0 0", "c 215 1 1 0 0"], ("c 219 0 0 0 0", "c 219 0 0 1 0"), 1.0, "BlendAdd"))
    # lit, retail's lines and Forever's linear light (c170.w the light on, c99.w foreverLinearLight): the scale is retail's whichever way the batch is lit,
    # so it must land on the encoded colour, after the light's return to 1 / 2.2 (LR48)
    for alpha, edge in ((0.4, 0.7), (1.0, 0.25)):
        for lin in (0, 1):
            base = [tex, "v TEXCOORD 0 0.9 0.8 0.7 %g" % alpha, "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 %g 0" % edge,
                    "v TEXCOORD 3 0 0 -5 1", "v TEXCOORD 4 0 0 1 0", "c 202 0 0 0 0", "c 201 1 1 1 1", "c 215 0 1 0 0"] + LIT + ["c 99 0 0 0 %d" % lin]
            out.append(("batch lit%s a%g e%g" % ("lin" if lin else "", alpha, edge), "batch", base, ("c 219 0 0 0 0", "c 219 0 0 1 0"), alpha * edge, "BlendAdd"))
    # an emitter: a cutoff passed and failed, a depth fade (z 10 yards at 1 / 100: saturate(5 - 0.5) * 0.606^0.6)
    fade = min(max(5.0 - 5.0 * 10.0 * 0.01, 0.0), 1.0) * (10.0 * 0.060606) ** 0.6
    # the element's alpha, cb0[5].x: the model's (0x1010EBEB0), 0.5 here
    for label, cutoff, depth, vis in (("cut passed", 0.2, 0.0, 0.5), ("cut failed", 0.9, 0.0, 0.0), ("depth fade", 0.0, 0.01, fade * 0.5)):
        base = [tex, "v TEXCOORD 0 0.9 0.8 0.7 0.6", "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 0.5 0.5", "v TEXCOORD 3 0 0 -10 %g" % cutoff,
                "c 201 1 1 1 1", "c 202 0 0 0 0", "c 204 0 0 1 1", "c 205 %g 0.5 0 0" % depth]
        out.append(("particle %s" % label, "particle", base, ("c 203 0 0 0 0", "c 203 0 0 1 0"), vis, "BlendAdd"))
        base3 = tex3 + base[1:]
        out.append(("particle3 %s" % label, "particle3", [r if not r.startswith("c 201") else "c 201 2 2 1 1" for r in base3], ("c 203 0 0 0 0", "c 203 0 0 1 0"), vis, "BlendAdd"))
    for alpha in (0.6, 0.0):
        rib = ["v TEXCOORD 0 0.9 0.8 0.7 %g" % alpha, "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0 0 0.5 1", "v TEXCOORD 3 0 0 0 0", "v TEXCOORD 4 0.5 0.5 0 0"]
        out.append(("ribbon3 a%g" % alpha, "ribbon3", tex3 + rib, ("c 217 0 0 0 0", "c 217 0 1 0 0"), alpha, "BlendAdd"))
        out.append(("ribbon1 a%g" % alpha, "ribbon1", [tex] + rib, ("c 217 0 0 0 0", "c 217 0 1 0 0"), alpha, "BlendAdd"))
    return out


def run(exe, folder, texts, quiet=False):
    """The faults of one tree's programs"""
    progs = programs(texts)
    table = blend_table()
    faults = []
    for name, prog, base, switch, scale, blend in cases():
        key = re.sub(r"\W", "_", name)
        off = evaluate(exe, folder, key + "_off", progs[prog], base + [switch[0]])
        on = evaluate(exe, folder, key + "_on", progs[prog], base + [switch[1]])
        # retail: the colour by the scale, the alpha whole; composed under the engine's factors for 13, and Alpha for the blend without the switch
        want = tuple(off[i] * scale for i in range(3)) + (off[3],)
        ours = compose(on, blend, table)
        theirs = tuple(want[i] + DEST[i] * (1 - want[3]) for i in range(3))
        other = compose(off, "Alpha", table)
        other_retail = tuple(off[i] * off[3] + DEST[i] * (1 - off[3]) for i in range(3))
        good = close(on, want) and close(ours, theirs) and close(other, other_retail) and all(v == v for v in on + off)
        if not quiet:
            print("%-26s off %s on %s retail %s composed %s / %s %s" % (name, fmt(off), fmt(on), fmt(want), fmt(ours), fmt(theirs), "ok" if good else "FAULT"))
        if not good:
            faults.append(name)
    return faults


def fmt(v):
    return "(" + ", ".join("%.5f" % x for x in v) + ")"


# Retail's 17 modes (0x102F5B980's byte tables), colour then alpha, in Metal's factors: 0 Zero, 1 One, 2 SourceColor, 3 OneMinusSourceColor,
# 4 SourceAlpha, 5 OneMinusSourceAlpha, 6 DestinationColor, 7 OneMinusDestinationColor, 8 DestinationAlpha, 9 OneMinusDestinationAlpha,
# 10 SourceAlphaSaturated, 11 the constant (BlendColor; BlendAlpha in alpha, qword_103680410[11] = 13), 12 one minus it. Blending on at 2 and over.
RETAIL_SRC = [1, 1, 4, 4, 6, 6, 6, 5, 5, 4, 1, 11, 7, 1, 1, 8, 0]           # asc_103494D80
RETAIL_DST = [0, 0, 5, 1, 0, 2, 1, 1, 0, 0, 1, 12, 1, 5, 1, 5, 2]           # byte_10364EF40
RETAIL_SRC_ALPHA = [1, 1, 1, 0, 8, 8, 8, 5, 5, 4, 0, 11, 1, 1, 1, 1, 0]     # byte_10364EF60
RETAIL_DST_ALPHA = [0, 0, 5, 1, 0, 4, 1, 1, 0, 0, 1, 12, 0, 5, 1, 1, 4]     # byte_10364EF80
OURS_TO_RETAIL = list(range(12)) + [13]                                     # our 12, BlendAdd, is retail's 13 (0x103522420: M2 blend 7)
BLEND_SOURCES = ((0.9, 0.6, 0.3, 0.7), (0.25, 0.8, 0.5, 0.25))
BLEND_CONSTANT = 0.35
BLEND_PROGRAM = "float4 c0 : register(c0);\nfloat4 main() : COLOR0 {\n    return c0;\n}\n"


def metal(f, i, src, dst):
    """Metal factor f on channel i (3 is alpha)"""
    k = BLEND_CONSTANT
    sat = 1.0 if i == 3 else min(src[3], 1 - dst[3])
    return [0.0, 1.0, src[i], 1 - src[i], src[3], 1 - src[3], dst[i], 1 - dst[i], dst[3], 1 - dst[3], sat, k, 1 - k][f]


def retail_blend(blend, src, dst):
    if blend < 2:
        return tuple(src)
    rgb = [src[i] * metal(RETAIL_SRC[blend], i, src, dst) + dst[i] * metal(RETAIL_DST[blend], i, src, dst) for i in range(3)]
    return tuple(rgb) + (src[3] * metal(RETAIL_SRC_ALPHA[blend], 3, src, dst) + dst[3] * metal(RETAIL_DST_ALPHA[blend], 3, src, dst),)


def blend_run(exe, folder, quiet=False):
    """The modes whose drawn colour or alpha is not retail's"""
    names = {i: n for n, i in blend_names().items()}
    faults = []
    for mode in range(len(OURS_TO_RETAIL)):
        for k, src in enumerate(BLEND_SOURCES):
            rows = ["c 0 %g %g %g %g" % src, "b %d" % mode, "dest %g %g %g %g" % DEST, "f %g" % BLEND_CONSTANT]
            drawn = evaluate(exe, folder, "blend%d_%d" % (mode, k), BLEND_PROGRAM, rows)
            want = retail_blend(OURS_TO_RETAIL[mode], src, DEST)
            good = all(abs(x - y) <= TOL for x, y in zip(drawn, want))
            if not quiet:
                print("blend %2d %-18s src %s drawn %s retail %2d %s %s" % (mode, names.get(mode, "?"), fmt(src), fmt(drawn), OURS_TO_RETAIL[mode], fmt(want), "ok" if good else "FAULT"))
            if not good:
                faults.append("blend %d %s" % (mode, names.get(mode, "?")))
    return sorted(set(faults))


# 3.3.5's alpha factors (the colour's, as AlphaFactor took them) put back one mode at a time, and a colour factor wrong
BLEND_MUTATIONS = {
    "alpha2": ("{ D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_INV_SRC_ALPHA, D3D11_BLEND_ONE, D3D11_BLEND_INV_SRC_ALPHA }", "{ D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_INV_SRC_ALPHA, D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_INV_SRC_ALPHA }"),
    "alpha3": ("{ D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_ONE, D3D11_BLEND_ZERO, D3D11_BLEND_ONE }", "{ D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_ONE, D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_ONE }"),
    "alpha10": ("{ D3D11_BLEND_ONE, D3D11_BLEND_ONE, D3D11_BLEND_ZERO, D3D11_BLEND_ONE }", "{ D3D11_BLEND_ONE, D3D11_BLEND_ONE, D3D11_BLEND_ONE, D3D11_BLEND_ONE }"),
    "colour12": ("{ D3D11_BLEND_ONE, D3D11_BLEND_INV_SRC_ALPHA, D3D11_BLEND_ONE, D3D11_BLEND_INV_SRC_ALPHA }", "{ D3D11_BLEND_SRC_ALPHA, D3D11_BLEND_INV_SRC_ALPHA, D3D11_BLEND_ONE, D3D11_BLEND_INV_SRC_ALPHA }"),
}


def blend_mutants(folder):
    """(kind, the modes a build with that mutated header gets wrong)"""
    text = z.read(BLEND)
    out = []
    for kind, (old, new) in BLEND_MUTATIONS.items():
        if text.count(old) != 1:
            raise SystemExit("the blend mutation's row is no longer in CGxD3d11Blend.h once: fix the self-test (%s)" % old)
        root = os.path.join(folder, "mut_" + kind)
        where = os.path.join(root, "Engine", "Source", "Gx", "CGxDeviceD3d11")
        os.makedirs(where, exist_ok=True)
        with open(os.path.join(where, "CGxD3d11Blend.h"), "w", newline="\n") as f:
            f.write(text.replace(old, new, 1))
        exe = build(folder, root, "shader_eval_%s.exe" % kind)
        out.append((kind, blend_run(exe, folder, quiet=True)))
    return out


# retail's combine, mode by mode, from the DXBC (the line numbers are permutation 0's disassembly, the non-keyed path): t0, t1, t2 the textures,
# w the weights (retail's cb0[22] in uber_2_2, cb0[6] in uber_3_3: ours cWeights, c201), k uber_3_3's cb0[6] for 35 (ours cConst, c203)
M2X = "t0.rgb * t1.rgb * 2.0"
RETAIL_COMBINE = {
    2: ("t0.rgb * t1.rgb", "0.0", "t1.a"),                                                   # uber_2_2: mul r5, r3, r6; r4 = r6.xxxw, x 0
    3: (M2X, "0.0", "t1.a * 2.0"),                                                           # add r5, r7, r7; add r4.w, r6.w, r6.w
    4: (M2X, "0.0", "1.0"),
    5: ("t0.rgb * t1.rgb", "0.0", "1.0"),
    8: ("t0.rgb", "t1.rgb", "t0.a + t1.a"),                                                  # add r4.w, r3.w, r6.w; mov r4.xyz, r6
    9: (M2X, "0.0", "t0.a"),
    10: ("t0.rgb", "t1.rgb", "t0.a"),
    11: ("t0.rgb * t1.rgb", "0.0", "t0.a"),
    13: ("t0.rgb", "t1.a * t1.rgb", "1.0"),
    14: ("t0.rgb", "(1.0 - t0.a) * (t1.a * t1.rgb)", "1.0"),
    16: ("t0.rgb", "t1.a * t1.rgb", "t0.a"),
    17: ("t0.rgb", "(1.0 - t0.a) * (t1.a * t1.rgb)", "t1.a * dot(t1.rgb, float3(0.3, 0.59, 0.11)) + t0.a"),
    18: ("lerp(lerp(t0.rgb, t1.rgb, t1.a), t0.rgb, t0.a)", "0.0", "1.0"),                     # mad r7, r6.w, r6 - r3, r3; mad r5, r3.w, r3 - r7, r7
    20: ("t0.rgb", "t1.a * t1.rgb * w.y", "1.0"),                                            # mul r4, r7, cb0[22].y
    21: ("t0.rgb", "(1.0 - t0.a) * t1.rgb", "t0.a + t1.a"),
    22: ("t0.a * (t0.rgb - t0.rgb * t1.rgb) + t0.rgb * t1.rgb", "0.0", "1.0"),               # mad r8, -r3, r6, r3; mad r5, r3.w, r8, r7
    23: ("t0.rgb", "t1.a * t1.rgb * w.y", "t0.a"),
    24: ("lerp(t0.rgb, t1.rgb, t1.a)", "t0.a * t0.rgb * w.x", "1.0"),                         # mul r4, r7, cb0[22].x
    29: ("lerp(t0.rgb, t1.rgb, t1.a)", "0.0", "1.0"),
    15: ("t0.a * (t0.rgb - 2.0 * t0.rgb * t1.rgb) + " + M2X, "t2.a * t2.rgb * w.z", "1.0"),   # uber_3_3: mad r8, -r8, 2, r3; mad r6, r3.w, r8, r9; r7 = t2.w t2 cb0[6].z
    19: ("t2.a * (t2.rgb - 2.0 * t0.rgb * t1.rgb) + " + M2X, "0.0", "1.0"),
    25: ("(1.0 - saturate(t2.a * w.z)) * (t0.a * (t0.rgb - 2.0 * t0.rgb * t1.rgb) + " + M2X + ")", "saturate(t2.a * w.z) * t2.rgb", "1.0"),  # mul_sat r1.y, r5.w, cb0[6].z
    27: ("lerp(t2.a * (t2.rgb - 2.0 * t0.rgb * t1.rgb) + " + M2X + ", t0.rgb, t0.a)", "0.0", "1.0"),
    35: ("t0.rgb * t1.rgb * t2.rgb * k.rgb", "0.0", "(t0 * t1 * t2 * k).a"),                  # mul r3, r3, r4; mul r3, r5, r3; mul r6, r3, cb0[6]
}
COMBINE_TEXTURES = ["t 0 0.8 0.6 0.4 0.5", "t 1 0.3 0.7 0.9 0.6", "t 2 0.5 0.2 0.6 0.7"]
COMBINE_ROWS = ["v TEXCOORD 0 0.9 0.8 0.7 0.75", "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 0.8 0", "v TEXCOORD 3 0 0 -5 1", "v TEXCOORD 4 0 0 1 0",
                "c 202 0 0 0 0", "c 201 0.35 0.55 0.65 0", "c 203 0.9 0.7 0.5 0.6", "c 215 0 1 0 0", "c 219 0 0 0 0"]


def combine_block(text):
    """our program's combiner block: from '#if MODE == 0' to its '#endif' before the effects"""
    m = re.search(r"\n#if MODE == 0\n.*?\n#endif\n(?=\s*#if EFFECT == 1)", text, re.S)
    if not m:
        raise SystemExit("the combiner block is no longer where the check looks: fix the self-test")
    return m


def combine_programs(texts):
    """{mode: (ours, retail's)}: the batch program at that mode, and the same with retail's case in place of our combiner block"""
    t = z.build_table(True)
    world = t.s("fog", "kRetailFogHlsl") + t.s("light", "kRetailLightingHlsl")
    shadow = t.s("m2", "kRetailShadowHlsl")
    pixel = (z.strings(RENDER) if texts is None else texts)["kPixelShader"]
    block = combine_block(pixel)
    out = {}
    for mode, (base, add, alpha) in RETAIL_COMBINE.items():
        head = z.defines(KEYED=0, MODE=mode, TEXTURES=3, SOURCE0=0, SOURCE1=9, SOURCE2=9, EFFECT=0) + world + shadow
        theirs = "\n    { float4 w = cWeights; float4 k = cConst; base = %s; add = %s; alpha = %s; }\n" % (base, add, alpha)
        out[mode] = (head + pixel, head + pixel[:block.start()] + theirs + pixel[block.end():])
    return out


def combine_run(exe, folder, texts, quiet=False):
    faults = []
    for mode, (ours, theirs) in combine_programs(texts).items():
        rows = COMBINE_TEXTURES + COMBINE_ROWS
        a = evaluate(exe, folder, "comb%d_ours" % mode, ours, rows)
        b = evaluate(exe, folder, "comb%d_retail" % mode, theirs, rows)
        good = all(abs(x - y) <= TOL for x, y in zip(a, b)) and all(v == v for v in a + b)
        if not quiet:
            print("combiner %2d ours %s retail's %s %s" % (mode, fmt(a), fmt(b), "ok" if good else "FAULT"))
        if not good:
            faults.append("combiner %d" % mode)
    return faults


COMBINE_MUTATIONS = {
    "alpha3": ("base = mod2x; alpha = t1.a * 2.0;", "base = mod2x; alpha = t1.a;"),
    "weight20": ("base = t0.rgb; add = t1.rgb * t1.a * cWeights.y;\n#elif MODE == 21", "base = t0.rgb; add = t1.rgb * t1.a * cWeights.x;\n#elif MODE == 21"),
    "sat25": ("float f = saturate(t2.a * cWeights.z);", "float f = t2.a * cWeights.z * 2.0;"),
}


def combine_mutated(kind):
    texts = dict(z.strings(RENDER))
    old, new = COMBINE_MUTATIONS[kind]
    if texts["kPixelShader"].count(old) != 1:
        raise SystemExit("the combiner mutation's line is no longer in kPixelShader once: fix the self-test (%s)" % old)
    texts["kPixelShader"] = texts["kPixelShader"].replace(old, new, 1)
    return texts


def mutated(kind):
    """The tree's programs with the scale taken out, or applied twice"""
    texts = dict(z.strings(RENDER))
    rules = {"none": [("kPixelShader", "color *= i.col.a * edge;", ""), ("kPixelShader", "color = color * (i.col.a * edge);", ""), ("kParticlePixelShader", "albedo *= visibility * cDepthFade.y;", ""),
                      ("kRibbonPixelShader", "c.rgb *= cSoft.y > 0.0 ? col.a : 1.0;", ""), ("kRibbonOnePixelShader", "c.rgb *= cSoft.y > 0.0 ? col.a : 1.0;", "")],
             "twice": [("kPixelShader", "color *= i.col.a * edge;", "color *= i.col.a * edge * i.col.a * edge;"),
                       ("kPixelShader", "color = color * (i.col.a * edge);", "color = color * (i.col.a * edge * i.col.a * edge);"), ("kParticlePixelShader", "albedo *= visibility * cDepthFade.y;", "albedo *= visibility * cDepthFade.y * visibility * cDepthFade.y;"),
                       ("kRibbonPixelShader", "c.rgb *= cSoft.y > 0.0 ? col.a : 1.0;", "c.rgb *= cSoft.y > 0.0 ? col.a * col.a : 1.0;"),
                       ("kRibbonOnePixelShader", "c.rgb *= cSoft.y > 0.0 ? col.a : 1.0;", "c.rgb *= cSoft.y > 0.0 ? col.a * col.a : 1.0;")],
             "gradient": [("kPixelShader", "#if EFFECT != 7\n    if (cDepthOpacity.z > 0.0) {", "#if 1\n    if (cDepthOpacity.z > 0.0) {")],
             "gradientbase": [("kPixelShader", "color = color * (i.col.a * edge);", "")]}
    for const, old, new in rules[kind]:
        if old not in texts[const]:
            raise SystemExit("the mutation's line is no longer in %s: fix the self-test (%s)" % (const, old))
        texts[const] = texts[const].replace(old, new, 1)
    return texts


SOURCE_LINES = [
    (r"opacity\[2\] = this->m_curMaterial->m_blendMode == M2BLEND_BLEND_ADD && !\(this->m_curElement->m_flags & 1\)", "the batch's switch: BlendAdd by the draw's blend, not an opaque element"),
    (r"!litSphereAlone && !g_texAnimOld \? 1\.0f : 0\.0f;", "not a whole LitSphere's added pass"),
    (r"opacity\[2\] = 0\.0f;\s*GxShaderConstantsSet\(GxSh_Pixel, 219, opacity, 1\);", "LitSphere's added copy clears the switch"),
    (r"blend == M2BLEND_BLEND_ADD && !g_texAnimOld \? 1\.0f : 0\.0f, CShaderEffect::s_fogParams\.z", "the emitter's switch by its blend"),
    (r"const bool blendAdd = \(materialBlend == GxBlend_BlendAdd \|\| stripState\) && !g_texAnimOld;", "the ribbon's switch by its blend and the strip's state"),
    # 0x1011D8F50: a strip's program state is 13 for every M2 blend but Alpha and Add; 0x1011DC630 premultiplies for all but Alpha (LR45 round 2)
    (r"const bool stripState = materialBlend != GxBlend_Alpha && materialBlend != GxBlend_Add && materialBlend != GxBlend_BlendAdd && !g_texAnimOld;", "a ribbon of another blend takes the strip's 13"),
    (r"if \(stripState\) \{\s*g_theGxDevicePtr->RsSet\(GxRs_BlendingMode, GxBlend_BlendAdd\);", "the strip's 13 set on the device"),
    (r"bool M2RetailDrawStrip\([^)]*\) \{.*?g_theGxDevicePtr->RsSet\(GxRs_BlendingMode, GxBlend_BlendAdd\);\s*const float soft\[4\] = \{ 0\.0f, 0\.0f, 0\.0f, 0\.0f \};", "a weapon trail under 13, its colour premultiplied once (by the CPU, not again by the program)"),
    (r"packed \|= uint32_t\(int32_t\(float\(\(trail->m_color >> shift\) & 0xFF\) \* byAlpha\)\) << shift;", "a weapon trail's colour bytes by its alpha", "visuals"),
]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    faults = []
    sources = {"render": z.read(RENDER), "visuals": z.read(VISUALS)}
    for pattern, what, *where in SOURCE_LINES:
        if not re.search(pattern, sources[where[0] if where else "render"], re.S):
            faults.append("source: " + what)
    with tempfile.TemporaryDirectory() as folder:
        exe = build(folder)
        faults += ["value: " + x for x in run(exe, folder, None)]
        faults += ["blend: " + x for x in blend_run(exe, folder)]
        faults += ["combiner: " + x for x in combine_run(exe, folder, None)]
        for kind in COMBINE_MUTATIONS:
            seen = combine_run(exe, folder, combine_mutated(kind), quiet=True)
            print("mutation %-8s caught by %d modes%s" % (kind, len(seen), (": " + ", ".join(seen)) if seen else ""))
            if not seen:
                faults.append("the combiner mutation '%s' went unseen: the check proves nothing" % kind)
        for kind, seen in blend_mutants(folder):
            print("mutation %-8s caught by %d modes%s" % (kind, len(seen), (": " + ", ".join(seen)) if seen else ""))
            if not seen:
                faults.append("the blend mutation '%s' went unseen: the check proves nothing" % kind)
        faults += ["reach: " + x for x in lit_reached(exe, folder)]
        for kind in ("none", "twice", "gradient", "gradientbase"):
            seen = run(exe, folder, mutated(kind), quiet=True)
            print("mutation %-8s caught by %d cases%s" % (kind, len(seen), (": " + ", ".join(seen[:6])) if seen else ""))
            if not seen:
                faults.append("the mutation '%s' went unseen: the check proves nothing" % kind)
    for pattern, what, *where in SOURCE_LINES:
        source = sources[where[0] if where else "render"]
        if re.search(pattern, re.sub(pattern, "", source, count=1, flags=re.S), re.S):
            faults.append("a source line's test cannot fail: " + what)
    for fault in faults:
        print("FAULT " + fault)
    print("cases %d, blend modes %d by %d sources, combiner modes %d, tolerance %g, %s" % (len(cases()), len(OURS_TO_RETAIL), len(BLEND_SOURCES), len(RETAIL_COMBINE), TOL, "PASS" if not faults else "FAIL"))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

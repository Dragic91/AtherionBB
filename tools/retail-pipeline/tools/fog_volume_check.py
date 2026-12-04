"""The fog's volume on particles and see-through models against the composite's own program, by values (ledger LR49, sky4 Part 3, sky5 Part 4).

  python -I pipeline/tools/fog_volume_check.py [--quick]     exit 0 when every case holds and every mutation is caught

Programs (M2RetailRender.cpp): the batch (combiners_*) and its spell permutations LitSphere and the gradient, the particle of one and of three
textures, the projected batch (proj_*), the edge glow, the dissolve (procedural); ribbons have no fog, as retail's and Forever's ribbon programs read
none (its gpuribbon and ribbon read no t_volumeFogTexture by their Metal names). The see-through ones compiled the client's way (shader_value_check.py's shader_eval: HLSL to SM3, the real ShaderTranslator, SM5, WARP),
the composite (CGxD3d11LuxVelum.cpp: kCommon, kNearAirHlsl, kCompositeShared, kCompositePs) as the device compiles it, SM5 as it stands. Both read the
same volume (4 x 3 x 8, its in-scatter and opacity rising with the slice and changing across x and y, so a wrong screen to volume coordinate reads
another value), at a pixel of a target of 64 x 36, under a viewport of its own corner and size.

Kind 0, the fog toward its colour: the see-through program is drawn with the window shut (c120.x 0: its colour as before, `before`) and open; the
composite is drawn over a scene of `before` at the depth of the same view distance, with the same constants. The open draw must give the composite's
pixel, every channel, within 2e-4 (pow chains in float32): far land on and off, its near air, the give-back, the client glow, the sun in the fog
toward and away from the sun, the dither. Kinds 1 to 3 have no counterpart in the composite: their value is the definition (an added colour dimmed in
linear light, a product toward 1 or 0.5) at the opacity the composite's own debug view 2 reads at that pixel, given back over the far clip without far
land, the near air toward the kind's colour with it. Every kind runs on every program.

The composite's refactor (its terms moved into GxLuxVelum.h's GX_FOG_COMPOSE_HLSL, shared): the composite of the tree before it (git HEAD~ or --old
<rev>) drawn at every kind-0 case must equal today's within 1e-6.

Mutations, each must be caught: far land taken as none in the see-through program (its old way), the volume's coordinate without the viewport's corner,
the sun in the fog left out, the dither left out, the cube root a square root, kind 1 as kind 0, the call out of the particle program, the near air of
kinds 1 to 3 left out.
"""
import math
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402
import shader_value_check as v  # noqa: E402

TOL = 2e-4
SAME = 1e-6
RENDER = v.RENDER
LUX = os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "CGxD3d11LuxVelum.cpp")
W, H = 64, 36
VW, VH, VN = 4, 3, 8
REACH = 400.0


def f32(x):
    return struct.unpack("f", struct.pack("f", x))[0]


def volume():
    """x first, then y, then the slice: rising with the slice, unlike across x and y"""
    out = []
    for k in range(VN):
        for j in range(VH):
            for i in range(VW):
                s = (k + 1) * (1.0 + 0.35 * i - 0.2 * j)
                out.append((0.004 * s, 0.005 * s * (1 + 0.1 * j), 0.006 * s * (1 - 0.05 * i), min(0.06 * s, 0.95)))
    return out


VOLUME = volume()


def smoothstep(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def near_air(zz, air):
    past = max(zz - air[1], 0.0)
    t = min(max((past - air[2]) * air[3], 0.0), 1.0)
    return math.exp(-air[0] * (min(past, air[2]) + t * (2.0 - t) * 0.5 / air[3]))


def composite_text(texts, raw="(z)"):
    return "#define RAWZ(z) %s\n" % raw + texts["kCommon"] + texts["kNearAirHlsl"] + texts["kCompositeShared"] + texts["kCompositePs"]


# each program and the fog kinds its draw gives it (M2FogVolumeConstants' callers): a batch, a particle and the dissolve by kFogBlend, the projected
# batch by m_setFog's (an added blend 1, else 0), the edge glow 1. --quick runs those; the full run every kind on every program
PROGRAMS = {"particle": (0, 1, 2, 3), "particle3": (0, 1), "batch": (0, 1, 2, 3), "litsphere": (0, 1), "gradient": (0, 1), "projected": (0, 1),
            "edgeglow": (1,), "dissolve": (0, 1)}


def programs(texts):
    p = v.programs(texts)
    src = z.strings(RENDER) if texts is None else texts
    world = z.strings(os.path.join(z.WOW, "WorldClient", "Retail", "RetailFog.cpp"))["kRetailFogHlsl"] + z.strings(os.path.join(z.WOW, "WorldClient", "Retail", "RetailLighting.cpp"))["kRetailLightingHlsl"]
    out = {k: p[k] for k in ("particle", "particle3", "batch", "litsphere", "gradient")}
    out["projected"] = world + src["kProjectedPixelShader"]
    out["edgeglow"] = world + src["kEdgeGlowShader"]
    out["dissolve"] = world + src["kDissolvePixelShader"]
    return out


# the frame's terms: two settings of the viewport, and the fog's own, each case one of each
VIEWS = (("whole", (0, 0, W, H), (40, 13)), ("corner", (8, 4, 48, 30), (37, 25)))
TO_SUN = (0.15, 0.1, 0.983)  # nearly along the view: the sun in the fog shows
AWAY = (-0.6, 0.2, -0.775)


def unit(x):
    n = math.sqrt(sum(c * c for c in x))
    return tuple(c / n for c in x)


# the air's colour by distance (LR49 sky7): the factor a channel, 1 / its yards, its start; a frame with none has the factor 1 (w 0)
END = (1.8, 1.3, 0.6, 1.0 / 300.0)
END_AT = 50.0


def terms(land, glow, sun, laid=0, end=False):
    toward = unit(TO_SUN if sun else AWAY)
    return {"endFog": END if end else (1.0, 1.0, 1.0, 0.0), "endAt": END_AT if end else 0.0, "farFog": (-1.0 / 600.0, 700.0 / 600.0, 1.3, land), "farFogColor": (0.55, 0.6, 0.7, laid), "fogDisplay": (0.6, 0.62, 0.7),
            "glow": glow, "farAir": (0.0021, 40.0, 180.0, 1.0 / 150.0), "sunFog": (0.95, 0.75, 0.45, 0.6), "toSun": toward + (0.55,),
            "viewToNdc": (1.21, 2.15, 0.031, -0.024)}


def composite_rows(view, t, far_clip, exposure, debug=0, end_rows=True):
    (ox, oy, vw, vh), _ = view[1], view[2]
    n = lambda name, *x: "n %s 0 %s" % (name, " ".join("%.9g" % c for c in x))
    return ["sm5", "size %d %d" % (W, H), n("cWorldViewportPx", 0, 0, vw, vh), n("cPixelGrid", 1, 0, 1.0 / vw, 1.0 / vh), n("cViewToNdc", *t["viewToNdc"]),
            # view z = y / (depth - x): x 0, y -1, the depth -1 / z; the deepest world depth 0, so nothing lies past the far clip, and no depth is the sky's
            n("cDepthToViewZ", 0, -1, REACH, 0), n("cTargetOrigin", ox, oy, ox, oy), n("cTemporal", VN, 0, 0, 0), n("cComposite", exposure, 0, debug, 1),
            n("cSun", 0, 0, 0, t["glow"]), n("cMarch", 0, REACH, 0, far_clip), n("cFarFog", *t["farFog"]), n("cFarFogColor", *t["farFogColor"]),
            n("cSunFog", *t["sunFog"]), n("cToSun", *t["toSun"]), n("cFogColorDisplay", *(t["fogDisplay"] + (0,))), n("cFarAir", *t["farAir"]),
            "v3 1 %d %d" % (VW, VH)] + ["s3 1 %.9g %.9g %.9g %.9g" % s for s in VOLUME] + ([n("cEndFog", *t["endFog"]), n("cEndFogAt", t["endAt"], 0, 0, 0)] if end_rows else [])


def forward_rows(view, t, far_clip, exposure, kind, wrong_corner=False):
    (ox, oy, vw, vh) = view[1]
    if wrong_corner:
        ox, oy = 0, 0
    c = lambda r, *x: "c %d %s" % (r, " ".join("%.9g" % q for q in x))
    return ["size %d %d" % (W, H), c(120, 1, 1.0 / REACH, VN, exposure), c(121, ox, oy, 1.0 / vw, 1.0 / vh), c(122, far_clip, vw, kind, vh), c(123, *t["farFog"]),
            c(124, *(t["farFogColor"][:3] + (0,))), c(125, *(t["fogDisplay"] + (t["glow"],))), c(126, *t["farAir"]), c(127, *t["sunFog"]), c(128, *t["toSun"]),
            c(129, *t["viewToNdc"]), c(91, *t["endFog"]), c(92, t["endAt"], 0, 0, 0), "v3 12 %d %d" % (VW, VH)] + ["s3 12 %.9g %.9g %.9g %.9g" % s for s in VOLUME]


def inputs(prog, view_z):
    """the old check's inputs for each program, its view depth at TEXCOORD 3"""
    tex = "t 0 0.8 0.6 0.4 0.5"
    base = [tex, "v TEXCOORD 0 0.9 0.8 0.7 0.6", "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 0.5 0.5", "v TEXCOORD 3 0 0 %.9g 0" % -view_z,
            "c 201 1 1 1 1", "c 202 0 0 0 0", "c 203 0 0 0 0", "c 204 0 0 1 1", "c 205 0 0.5 0 0"]
    if prog == "particle":
        return base
    if prog == "particle3":
        return ["t 0 0.8 0.6 0.4 0.5", "t 1 0.9 0.7 0.5 0.8", "t 2 0.5 0.5 0.5 0.6"] + base[1:5] + ["c 201 2 2 1 1"] + base[6:]
    if prog == "projected":
        return ["t 0 0.6 0.5 0.4 0.8", "v TEXCOORD 0 0.3 0.4 0.5 0", "v TEXCOORD 1 0.2 -0.1 %.9g 1" % -view_z, "v TEXCOORD 2 0 0 1 0",
                "c 216 1 0 0 0", "c 217 0 1 0 0", "c 222 1 1 1 1", "c 223 1 0 0 0", "c 213 0 0 0 0", "c 214 0 0 0 0"]
    if prog == "edgeglow":
        return ["v TEXCOORD 3 0.3 0.2 %.9g 1" % -view_z, "v TEXCOORD 4 0.2 0.1 0.97 0", "c 205 0.7 0.5 0.3 1", "c 206 2 1 0 0", "c 207 0 0 0 0", "c 208 0 0 0 0"]
    if prog == "dissolve":
        return ["t 0 1 1 1 0.7", "t 1 0.5 0.4 0.3 1", "t 2 0.5 0.5 0.5 1", "t 3 1 1 1 1", "v TEXCOORD 0 1 1 1 1", "v TEXCOORD 1 0.2 0.3 0.4 0.5",
                "v TEXCOORD 3 0.1 0.1 %.9g 1" % -view_z, "v TEXCOORD 4 0 0 1 0", "c 180 0.5 1 0 0", "c 181 0 0 1 1", "c 182 0 0 1 1", "c 183 0 0 1 1",
                "c 184 0 0 0 0", "c 185 1 1 1 1", "c 186 0 1 2 3", "c 187 0 0 0 0", "c 188 0 0 0 0", "c 189 0 1 0 0"]
    batch = [tex, "v TEXCOORD 0 0.9 0.8 0.7 0.6", "v TEXCOORD 1 0.5 0.5 0.5 0.5", "v TEXCOORD 2 0.5 0.5 1 0", "v TEXCOORD 3 0 0 %.9g 1" % -view_z,
             "v TEXCOORD 4 0 0 1 0", "c 202 0 0 0 0", "c 201 1 1 1 1", "c 219 0 0 0 0"]
    # the spell combiners' permutations as shader_value_check.py's cases set them: LitSphere's sphere, the gradient's ramp
    if prog == "litsphere":
        return batch + ["c 215 0 1 0 0", "c 208 1 1 1 0", "t 3 0.5 0.5 0.5 1"]
    if prog == "gradient":
        return batch + ["c 208 0.3 0.4 0.5 0", "c 209 0.3 0.4 0.5 0", "c 210 0.3 0.4 0.5 0.5", "c 211 0.5 0.5 0.5 2", "c 214 1 0 0 0", "c 215 1 1 0 0"]
    return batch + ["c 215 0 1 0 0"]


def cases(quick=False):
    """(name, program, view z, view, terms, far clip, exposure, kind)"""
    out = []
    frames = [(10.0, 0, 0.0, 1, 600.0, 1.0), (180.0, 0, 0.3, 1, 600.0, 1.3), (450.0, 0, 0.0, 0, 500.0, 1.0), (0.5, 0, 0.0, 1, 600.0, 1.0),
              (60.0, 1, 0.0, 1, 320.0, 1.0), (300.0, 1, 0.3, 1, 320.0, 1.0), (520.0, 1, 0.0, 0, 320.0, 1.2), (2.0, 1, 0.3, 1, 320.0, 1.0)]
    # the air's colour by distance (LR49 sky7): before its start, inside its span, past it, with far land and without, toward the sun and away
    frames += [(30.0, 1, 0.0, 1, 600.0, 1.0, 1), (180.0, 1, 0.3, 1, 600.0, 1.3, 1), (260.0, 0, 0.0, 1, 500.0, 1.0, 1), (520.0, 1, 0.0, 0, 320.0, 1.2, 1)]
    for i, frame in enumerate(frames):
        view_z, land, glow, sun, far, exposure = frame[:6]
        end = len(frame) > 6
        view = VIEWS[i % 2]
        for prog, kinds in PROGRAMS.items():
            for kind in (0, 1, 2, 3):
                if quick and kind not in kinds:
                    continue
                name = "%s z%g k%d%s%s%s %s" % (prog, view_z, kind, " land" if land else "", " glow" if glow else "", " end" if end else "", view[0])
                out.append((name, prog, f32(view_z), view, terms(land, glow, sun, end=end), far, exposure, kind))
    return out


def composite_at(exe, folder, key, text, view, t, far, exposure, view_z, scene, debug=0, end_rows=True):
    px, py = view[2]
    depth = f32(-1.0 / view_z)
    rows = composite_rows(view, t, far, exposure, debug, end_rows) + ["at %d %d" % (px, py), "t 0 %.9g 0 0 0" % depth, "t 3 %.9g %.9g %.9g 1" % tuple(scene[:3])]
    return v.evaluate(exe, folder, key, text, rows)


def kind_value(kind, before, a, view_z, t, far):
    target = (0.0, 0.0, 1.0, 0.5)[kind]
    colour = list(before[:3])
    if t["farFog"][3] > 0.5:
        air = near_air(view_z, t["farAir"])
        colour = [target + (c - target) * air for c in colour]
    else:
        a *= 1.0 - smoothstep(0.6, 1.0, min(max(min(view_z, REACH) / far, 0.0), 1.0))
    if kind == 1:
        return [(max(c, 0.0) ** 2.2 * (1 - a)) ** (1 / 2.2) for c in colour]
    return [c + (target - c) * a for c in colour]


def run(exe, folder, texts, quick=False, quiet=False, old=None, wrong_corner=False, stop_first=False):
    progs = programs(texts)
    comp = composite_text(texts if texts else z.strings(LUX))
    faults = []
    same = []
    for name, prog, view_z, view, t, far, exposure, kind in cases(quick):
        key = re.sub(r"\W", "_", name)
        px, py = view[2]
        base = inputs(prog, view_z) + ["at %d %d" % (px, py), "size %d %d" % (W, H)]
        off = v.evaluate(exe, folder, key + "_off", progs[prog], base + forward_rows(view, t, far, exposure, kind) + ["c 120 0 0 0 0"])
        on = v.evaluate(exe, folder, key + "_on", progs[prog], base + forward_rows(view, t, far, exposure, kind, wrong_corner))
        if kind == 0:
            want = list(composite_at(exe, folder, key + "_comp", comp, view, t, far, exposure, view_z, off)[:3])
            if old is not None and t["endFog"][3] == 0.0:
                was = composite_at(exe, folder, key + "_old", old, view, t, far, exposure, view_z, off, end_rows=False)[:3]
                same.append(max(abs(a - b) for a, b in zip(was, want)))
        else:
            a = 1.0 - composite_at(exe, folder, key + "_dbg", comp, view, t, far, exposure, view_z, off, debug=2)[0]
            want = kind_value(kind, off, a, view_z, t, far)
        want = want + [off[3]]
        moved = max(abs(a - b) for a, b in zip(on[:3], off[:3]))
        good = all(abs(a - b) <= TOL for a, b in zip(on, want)) and all(x == x for x in on + off)
        if not quiet:
            print("%-40s before %s on %s want %s moved %.4f %s" % (name, v.fmt(off), v.fmt(on), v.fmt(want), moved, "ok" if good else "FAULT"))
        if not good:
            faults.append(name)
            if stop_first:
                break
        if moved < 0.002 and not quiet:
            print("  (the fog moved this case under 0.002: it proves little)")
    return faults, same


def mutated(kind):
    texts = dict(z.strings(RENDER))
    texts.update(z.strings(LUX))
    both = ("kParticlePixelShader", "kPixelShader", "kProjectedPixelShader", "kEdgeGlowShader", "kDissolvePixelShader")
    rules = {"farland": [(c, "k.farFog = cFogVolume[3];", "k.farFog = float4(cFogVolume[3].xyz, 0.0);") for c in both],
             "corner": [(c, "pixel * cFogVolume[1].zw", "(vpos + 0.5) * cFogVolume[1].zw") for c in both],
             "sunfog": [(c, "colour += fogged * t * t * t", "colour += 0.0 * fogged * t * t * t") for c in both],
             "dither": [(c, "return GxDitheredForDisplay(GxSunInTheFog(colour, viewRay, fogged, k), pixel);", "return GxSunInTheFog(colour, viewRay, fogged, k);") for c in both],
             "sqrt": [(c, "1.0 / 3.0) * slices", "1.0 / 2.0) * slices") for c in both],
             "kind": [(c, "[branch] if (kind < 0.5) {", "[branch] if (kind < 1.5) {") for c in both],
             "nocall": [("kParticlePixelShader", "color = SkyLinearOut(FogVolume(color, i.viewPos.z, vpos));", ""),
                        ("kProjectedPixelShader", "return float4(SkyLinearOut(FogVolume(color, i.viewPos.z, vpos)), alpha * fade);", "return float4(color, alpha * fade);"),
                        ("kEdgeGlowShader", "return float4(SkyLinearOut(FogVolume(color, i.viewPos.z, vpos)), alpha);", "return float4(color, alpha);"),
                        ("kDissolvePixelShader", "return float4(SkyLinearOut(FogVolume(RetailFog(rgb, i.viewPos.xyz), i.viewPos.z, vpos)), a * i.col.a);", "return float4(RetailFog(rgb, i.viewPos.xyz), a * i.col.a);")],
             "nearair": [(c, "color = lerp(toward, color, GxNearAir(z, k.farAir));", "color = color;") for c in both],
             # the air's colour by distance not read by the see-through program (LR49 sky7): its c91 left out
             "endfog": [(c, "k.endFog = cFogEnd[0];", "k.endFog = float4(1.0, 1.0, 1.0, 0.0);") for c in both]}
    for const, old, new in rules[kind]:
        if old not in texts[const]:
            raise SystemExit("the mutation's line is no longer in %s: fix the self-test (%s)" % (const, old))
        texts[const] = texts[const].replace(old, new, 1)
    return texts


def git_show(rev, path):
    text = subprocess.run(["git", "-C", z.ROOT, "show", "%s:%s" % (rev, path)], capture_output=True, text=True, encoding="utf-8")
    if text.returncode:
        raise SystemExit("git show %s failed: %s" % (rev, text.stderr.strip()[:200]))
    return text.stdout.replace("\r\n", "\n")


def old_composite(folder, rev):
    """the composite's text at rev, by the same reader, with the text macros of its headers (GxLuxVelum.h) at the same rev"""
    text = git_show(rev, "client/Engine/Source/Gx/CGxDeviceD3d11/CGxD3d11LuxVelum.cpp")
    known = {}
    for inc in re.findall(r'#include "([^"]+\.h)"', text):
        if os.path.exists(os.path.join(z.CLIENT, inc)):
            body = git_show(rev, "client/" + inc)
            if 'R"HLSL(' in body:
                known = z.macros(body, known)
    known = z.macros(text, known)
    found = {}
    for m in re.finditer(r'const char(?:\* const)? (\w+)(?:\[\])? =\s*((?:\w+\s+)*(?:R"HLSL\(.*?\)HLSL"\s*)+);', text, re.S):
        names = re.match(r'((?:\w+\s+)*)R"', m.group(2)).group(1).split()
        found[m.group(1)] = "".join(known[n] for n in names) + "".join(z.RAW.findall(m.group(2)))
    return composite_text(found)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    quick = "--quick" in sys.argv
    rev = sys.argv[sys.argv.index("--old") + 1] if "--old" in sys.argv else None
    faults = []
    source = z.read(RENDER)
    # each draw sets the volume's constants by its own fog kind, as m_setFog takes it: the batch (0) and the particle (1) by kFogBlend, the projected
    # batch (2) by an added blend, the edge glow (3) as an added colour, the dissolve (4) by the batch's kFogBlend
    for pattern, what in ((r"M2FogVolumeConstants\(fogged \? int32_t\(kFogBlend\[blend\]\) : -1, [01]\);", 2),
                          (r"M2FogVolumeConstants\(fogged \? \(blend == M2BLEND_ADD \|\| blend == M2BLEND_NO_ALPHA_ADD \|\| blend == M2BLEND_BLEND_ADD \? 1 : 0\) : -1, 2\);", 1),
                          (r"M2FogVolumeConstants\(fogged \? 1 : -1, 3\);", 1),
                          (r"M2FogVolumeConstants\(!\(this->m_curMaterial->m_flags & 2\) \? int32_t\(kDissolveFogBlend\[blend\]\) : -1, 4\);", 1)):
        if len(re.findall(pattern, source)) != what:
            faults.append("source: a draw no longer sets the volume's constants by its fog kind (%s)" % pattern[:60])
    with tempfile.TemporaryDirectory() as folder:
        exe = v.build(folder)
        old = old_composite(folder, rev) if rev else None
        seen, same = run(exe, folder, None, quick=quick, old=old)
        faults += ["value: " + x for x in seen]
        if rev:
            worst = max(same) if same else float("nan")
            print("the composite at %s against today's, %d kind-0 cases: worst %.3g" % (rev, len(same), worst))
            if not same or worst > SAME:
                faults.append("the composite's refactor moved a value by %.3g" % worst)
        for kind in ("farland", "corner", "sunfog", "dither", "sqrt", "kind", "nocall", "nearair", "endfog"):
            seen, _ = run(exe, folder, mutated(kind), quick=True, quiet=True, stop_first=True)
            print("mutation %-8s caught%s" % (kind, (" first by " + seen[0]) if seen else ": NOT"))
            if not seen:
                faults.append("the mutation '%s' went unseen: the check proves nothing" % kind)
        seen, _ = run(exe, folder, None, quick=True, quiet=True, wrong_corner=True, stop_first=True)
        print("mutation %-8s caught%s" % ("c121", (" first by " + seen[0]) if seen else ": NOT"))
        if not seen:
            faults.append("a wrong viewport corner in c121 went unseen")
    for fault in faults:
        print("FAULT " + fault)
    print("cases %d, tolerance %g, %s" % (len(cases(quick)), TOL, "PASS" if not faults else "FAIL"))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

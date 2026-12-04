"""The air's colour by distance (fogEndColour; GxLuxVelum.h GX_FOG_END_COLOUR_HLSL, CGxD3d11Froxel.cpp kGxFogEndColourHlsl, LuxVelum.cpp, Retail::LightEndFog;
ledger LR49 sky6, sky7), by value.

  python -I pipeline/tools/fog_end_colour_check.py          exit 0 when every case holds and every mutation is caught

1. The program's term on WARP (shader_value_check.py's shader_eval, SM5): EndFogShift from the tree's own text in a pixel program that returns near * shift,
   against retail's term as RetailFog.cpp holds it (the 12.1.5 fog): lerp(near, end, saturate((d - FogStartOffset) / EndFogColorDistance)^3), in linear light,
   with the factor as LuxVelum.cpp makes it (end / near a channel, at most 8). Distances before the start, inside the span, past it; within 2e-5.
2. The data, retail's LightData by the parameters of 3.3.5's world lights (server/dbc/Light.dbc, clear weather): how many lights take an end colour, how many
   rows; a light with none keeps a factor of 1 by construction (the end is its own colour).
3. The far land's join (LR49 sky7): the composite (CGxD3d11LuxVelum.cpp, GX_FOG_COMPOSE_HLSL's GxFogOverLand) over land the engine's fog holds whole, past
   the volume's reach and before it, must give retail's term at the pixel's own distance along its ray: display((near * factor)) plus the composite's
   dither, within 2e-4. Before sky7 the land there went back to the near colour while the air before it wore the end colour: the seam. Its size is
   printed (the old way, the far land's fog colour without the factor, as a mutation that must be caught).
Mutations, each must be caught: the cube as a square, the start offset dropped, the factor's lerp from 0 not 1; the far land's colour without the factor,
the engine's share without the move, the distance as view z and not along the ray.
4. Without far land (farTerrain 0, LR54): near land closed in the engine's fog at the far clip and the silhouette past it meet within a code: both take the
   colour by distance at the far clip. Mutation: the silhouette at its depth's z, the volume's reach (the step far_land_read.py read, 64 codes at Elwynn).
"""
import math
import os
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import shader_zero_fail as z  # noqa: E402
import shader_value_check as v  # noqa: E402
import fog_volume_check as fv  # noqa: E402

FROXEL = os.path.join(z.ENGINE, "Gx", "CGxDeviceD3d11", "CGxD3d11Froxel.cpp")
# the realm's own Light.dbc: beside the repository (AtherionWoW), or two folders up from a lane (lanes/<lane>)
LIGHT_DBC = next((p for p in (os.path.join(z.ROOT, "..", "server", "dbc", "Light.dbc"), os.path.join(z.ROOT, "..", "..", "server", "dbc", "Light.dbc")) if os.path.exists(p)),
                 os.path.join(z.ROOT, "..", "server", "dbc", "Light.dbc"))
TOL = 2e-5
WRAP = """cbuffer Air : register(b0) { float4 gEndFog; float4 gEndFogAt; float4 gNear; float4 gReach; };
#define ENDFOG gEndFog
#define ENDFOG_AT gEndFogAt
%s
float4 main(float4 p : SV_Position) : SV_Target { return float4(gNear.rgb * EndFogShift(gReach.x), 1.0); }
"""
# near and end colours in linear light, the yards it takes, its start, the distances read
CASES = [
    ((0.20, 0.30, 0.45), (0.35, 0.30, 0.20), 3000.0, 0.0, [0.0, 400.0, 1500.0, 2999.0, 3000.0, 9000.0]),
    ((0.05, 0.10, 0.02), (0.30, 0.02, 0.10), 1200.0, 250.0, [100.0, 250.0, 600.0, 1450.0, 2000.0]),
    # a channel of the near colour at 0: the factor 1, as LuxVelum.cpp makes it, so that channel stays 0 where retail's lerp would reach the end's (0.4 here):
    # the one place the factor is not retail's term, by construction (whether any 3.3.5 fog colour has a channel at 0: not walked)
    ((0.0, 0.25, 0.25), (0.4, 0.1, 0.25), 2000.0, 0.0, [0.0, 1000.0, 2500.0]),
]
MUTATIONS = [("square", "w * w * w", "w * w"), ("start", "(reach - start)", "(reach)"), ("from0", "lerp(float3(1.0, 1.0, 1.0)", "lerp(float3(0.0, 0.0, 0.0)")]
# the composite's (kCompositeShared holds GX_FOG_COMPOSE_HLSL): the old way and two halves of the new
JOIN_MUTATIONS = [("farcolour", "k.farFogColor.rgb * endShift", "k.farFogColor.rgb"), ("enginemove", "GxFarLandSceneColour(scene + fogged * endMove", "GxFarLandSceneColour(scene"),
                  ("viewz", "GxEndFogShift(endZ * length(viewRay)", "GxEndFogShift(endZ")]
# LR54: without far land, the silhouette past the far clip takes its colour by distance at the far clip, where near land closed in the fog takes its own
SILHOUETTE_MUTATIONS = [("silhouette", "const float endZ = k.farFog.w > 0.5 || !beyond ? z : k.farClip;", "const float endZ = z;")]
SILHOUETTE_FAR_CLIP = 1300.0
SILHOUETTE_REACH = 5000.0   # the volume's reach in the game (LuxVelum.cpp kMaxDistance): LinearDepth's z for a depth past the far clip
# the join's distances: before the volume's reach (fog_volume_check's 400) and past it, a pixel off the view's axis
JOIN_VIEW = ("whole", (0, 0, fv.W, fv.H), (6, 4))


def factor(near, end):
    return [min(max(e / n, 0.0), 8.0) if n > 1e-4 else 1.0 for n, e in zip(near, end)]


def want(near, end, span, start, d):
    w = min(max((d - start) / span, 0.0), 1.0) ** 3
    f = factor(near, end)
    # retail's lerp(near, end, w), where the factor stands in for end / near (a channel at 0 keeps the near colour, 0)
    return [n + (n * k - n) * w for n, k in zip(near, f)]


def run(exe, folder, text, quiet=False):
    faults = []
    program = WRAP % text
    for i, (near, end, span, start, ds) in enumerate(CASES):
        f = factor(near, end)
        for j, d in enumerate(ds):
            got = v.evaluate(exe, folder, "e%d_%d" % (i, j), program, ["sm5", "n gEndFog 0 %g %g %g %g" % (f[0], f[1], f[2], 1.0 / span),
                                                                         "n gEndFogAt 0 %g 0 0 0" % start, "n gNear 0 %g %g %g 1" % near, "n gReach 0 %g 0 0 0" % d])
            w = want(near, end, span, start, d)
            err = max(abs(a - b) for a, b in zip(got[:3], w))
            if err > TOL:
                faults.append("FAULT case %d at %g yards: %s against retail's term %s (%.2e)" % (i, d, [round(x, 6) for x in got[:3]], [round(x, 6) for x in w], err))
            elif not quiet:
                print("case %d at %6g yards: %s, retail's %s" % (i, d, [round(x, 5) for x in got[:3]], [round(x, 5) for x in w]))
    return faults


def ign(px, py):
    """the composite's dither (GX_FOG_BASE_HLSL), float32"""
    import numpy as np
    f = np.float32
    d = f(px) * f(0.06711056) + f(py) * f(0.00583715)
    return float(f(52.9829189) * (d - np.floor(d)) - np.floor(f(52.9829189) * (d - np.floor(d))))


def join(exe, folder, comp, quiet=False):
    """the composite over land the engine's fog holds whole (far land on, the near air none, the engine's fog closed): retail's colour at the pixel's distance"""
    faults = []
    view = JOIN_VIEW
    (ox, oy, vw, vh), (px, py) = view[1], view[2]
    pixel = (px + 0.5 - ox, py + 0.5 - oy)
    ndc = (pixel[0] / vw * 2 - 1, 1 - pixel[1] / vh * 2)
    worst = 0.0
    for i, (near, end, span, start, ds) in enumerate(CASES):
        f = factor(near, end)
        display = tuple(c ** (1 / 2.2) for c in near)
        t = fv.terms(1, 0.0, 0)
        t.update({"farFog": (0.0, 0.0, 1.3, 1.0), "farAir": (0.0, 40.0, 180.0, 1.0 / 150.0), "farFogColor": tuple(near) + (0.0,), "fogDisplay": display,
                  "sunFog": (0.9, 0.7, 0.4, 0.0), "endFog": (f[0], f[1], f[2], 1.0 / span), "endAt": start})
        a, b, c0, c1 = t["viewToNdc"]
        ray = math.sqrt(((ndc[0] - c0) / a) ** 2 + ((ndc[1] - c1) / b) ** 2 + 1.0)
        for j, d in enumerate(ds + [300.0, 399.0, 401.0, 600.0]):
            if d <= 1.0:
                continue
            z = fv.f32(d / ray)  # the view z whose distance along the ray is d
            got = fv.composite_at(exe, folder, "j%d_%d" % (i, j), comp, view, t, 600.0, 1.0, z, display + (1.0,))
            w = want(near, end, span, start, z * ray)
            dither = (ign(*pixel) - 0.5) * (0.99 / 255.0)
            expect = [max(c, 0.0) ** (1 / 2.2) + dither for c in w]
            err = max(abs(x - y) for x, y in zip(got[:3], expect))
            worst = max(worst, max(abs(x - y) for x, y in zip(got[:3], display)))
            if err > TOL * 10:
                faults.append("FAULT join case %d at %g yards: %s against retail's %s (%.2e)" % (i, d, [round(x, 5) for x in got[:3]], [round(x, 5) for x in expect], err))
            elif not quiet:
                print("join case %d at %6g yards: %s, retail's %s" % (i, d, [round(x, 5) for x in got[:3]], [round(x, 5) for x in expect]))
    return faults, worst


def silhouette(exe, folder, comp, quiet=False):
    """farTerrain 0 (LR54): near land the engine's fog closes at the far clip, and the silhouette past it, drawn in the fog's colour, must meet: the same colour
    within a code, the colour by distance taken at the far clip for both. Before LR54 the silhouette took it at the volume's reach: the end colour whole"""
    faults = []
    view = JOIN_VIEW
    far = SILHOUETTE_FAR_CLIP
    start = 89.0
    worst = 0.0
    for i, (near, end, span, at, _) in enumerate(CASES):
        f = factor(near, end)
        display = tuple(c ** (1 / 2.2) for c in near)
        t = fv.terms(0, 0.0, 0)
        t.update({"farFog": (-1.0 / (far - start), far / (far - start), 1.0, 0.0), "fogDisplay": display, "sunFog": (0.9, 0.7, 0.4, 0.0),
                  "endFog": (f[0], f[1], f[2], 1.0 / span), "endAt": at})
        rows = []
        for key, depth in (("near", fv.f32(-1.0 / (far - 1.0))), ("beyond", 0.5)):
            r = fv.composite_rows(view, t, far, 1.0)
            r = [("n cDepthToViewZ 0 0 -1 %.9g %.9g" % (SILHOUETTE_REACH, fv.f32(-1.0 / (far + 0.5)))) if x.startswith("n cDepthToViewZ ") else x for x in r]
            px, py = view[2]
            r += ["at %d %d" % (px, py), "t 0 %.9g 0 0 0" % depth, "t 3 %.9g %.9g %.9g 1" % display]
            rows.append(v.evaluate(exe, folder, "s%d_%s" % (i, key), comp, r))
        step = max(abs(a - b) for a, b in zip(rows[0][:3], rows[1][:3])) * 255.0
        worst = max(worst, step)
        if step > 1.0:
            faults.append("FAULT silhouette case %d: near land at the far clip %s, the silhouette %s: a step of %.1f codes" % (i, [round(x, 4) for x in rows[0][:3]], [round(x, 4) for x in rows[1][:3]], step))
        elif not quiet:
            print("silhouette case %d: near land at the far clip %s, the silhouette %s, %.2f codes" % (i, [round(x, 4) for x in rows[0][:3]], [round(x, 4) for x in rows[1][:3]], step))
    return faults, worst


def data():
    """3.3.5's world lights against retail's LightData of the same parameters."""
    import retail_db2
    with open(LIGHT_DBC, "rb") as f:
        raw = f.read()
    if raw[:4] != b"WDBC":
        return "FAULT Light.dbc is not WDBC"
    count, fields, size, _ = struct.unpack_from("<4I", raw, 4)
    if fields != 15 or size != 60 or 20 + count * size > len(raw):
        return "FAULT Light.dbc's layout is not 3.3.5's (fields %d, record %d)" % (fields, size)
    rows = {}
    for r in retail_db2.Tables()["LightData"]:
        rows.setdefault(r["LightParamID"], []).append(r)
    lights = taking = with_rows = 0
    for i in range(count):
        rec = struct.unpack_from("<2i5f8i", raw, 20 + i * size)
        if rec[1] not in (0, 1, 530, 571):
            continue
        lights += 1
        params = rows.get(rec[7], [])
        if params:
            with_rows += 1
        if any(r["EndFogColor"] for r in params):
            taking += 1
    return "data: %d of 3.3.5's %d world lights take retail's end colour in clear weather (%d have retail rows for their parameters at all)" % (taking, lights, with_rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    text = dict(z.strings(FROXEL))["kGxFogEndColourHlsl"]
    lux = z.strings(fv.LUX)
    with tempfile.TemporaryDirectory() as folder:
        exe = v.build(folder)
        faults = run(exe, folder, text)
        for kind, old, new in MUTATIONS:
            if old not in text:
                raise SystemExit("the mutation's text is no longer in kGxFogEndColourHlsl: fix the self-test (%s)" % old)
            seen = run(exe, folder, text.replace(old, new), quiet=True)
            print("mutation %-6s caught by %d lines" % (kind, len(seen)))
            if not seen:
                faults.append("FAULT the mutation '%s' went unseen: the check proves nothing" % kind)
        seen, moved = join(exe, folder, fv.composite_text(lux))
        faults += seen
        print("join: the composite's colour moves from the near colour by up to %.4f (display), as retail's term asks" % moved)
        for kind, old, new in JOIN_MUTATIONS:
            texts = dict(lux)
            if old not in texts["kCompositeShared"]:
                raise SystemExit("the mutation's text is no longer in kCompositeShared: fix the self-test (%s)" % old)
            texts["kCompositeShared"] = texts["kCompositeShared"].replace(old, new)
            seen, _ = join(exe, folder, fv.composite_text(texts), quiet=True)
            print("mutation %-10s caught by %d lines%s" % (kind, len(seen), (": " + seen[0][6:]) if seen else ""))
            if not seen:
                faults.append("FAULT the mutation '%s' went unseen: the check proves nothing" % kind)
        seen, step = silhouette(exe, folder, fv.composite_text(lux))
        faults += seen
        print("silhouette: the step at the far clip, at most %.2f codes" % step)
        for kind, old, new in SILHOUETTE_MUTATIONS:
            texts = dict(lux)
            if old not in texts["kCompositeShared"]:
                raise SystemExit("the mutation's text is no longer in kCompositeShared: fix the self-test (%s)" % old)
            texts["kCompositeShared"] = texts["kCompositeShared"].replace(old, new)
            seen, step = silhouette(exe, folder, fv.composite_text(texts), quiet=True)
            print("mutation %-10s caught by %d lines, a step of up to %.1f codes" % (kind, len(seen), step))
            if not seen:
                faults.append("FAULT the mutation '%s' went unseen: the check proves nothing" % kind)
    line = data()
    print(line)
    if line.startswith("FAULT"):
        faults.append(line)
    for f in faults:
        print(f)
    cases = sum(len(c[4]) for c in CASES)
    print("fog_end_colour_check: %d cases, %d faults" % (cases, len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

"""Every program the client generates or ports, through the client's real path, with no client. Exit status 0 only if none is refused.

  python -I pipeline/tools/shader_zero_fail.py [--quick]

Stream Q, the owner's "zero fail". A program given to CGxDevice::ShaderCreateHlsl goes HLSL to SM3, the real ShaderTranslator.cpp, SM5; a program the device
compiles itself (ICompileShader) goes straight to SM5; retail's DXBC arrays go through D3DDisassemble, a malformed one failing. The table below is what each call
site in the tree concatenates, permutations included. Two checks stop it going stale: every raw HLSL string in client/Engine and client/WoW must be used by a
program of the table or it is reported as unaccounted, and it must fail on a rep, which is what failed the game once. --quick compiles each model program's modes
once, not across every recipe.

The link (docs/ledger/LR29.md, after LR20's ripple water, a slot the translator lacked and no check caught): every program's declared inputs and outputs are read at SM3 from its tokens and at SM5 from its
signature, the game's own .bls programs and retail's DXBC too. NOSLOT: an SM3 input or output with no place in the SM5 program, so it reads 0 or is lost. UNLINKED: a pixel program reading what its vertex
program, by LINKS below, does not write, at SM3 (by semantic and components) or at SM5 (by register, as the driver links). UNPAIRED: a program no row of LINKS names, so a pass cannot come from reading nothing.
It runs itself on a mutated translator and a mutated program first, and stops if either goes unseen.
"""
import concurrent.futures
import ctypes
import fnmatch
import os
import re
import subprocess
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLIENT = os.path.join(ROOT, "client")
ENGINE = os.path.join(CLIENT, "Engine", "Source")
WOW = os.path.join(CLIENT, "WoW", "Source")
NL = "\n"
RAW = re.compile(r'R"HLSL\((.*?)\)HLSL"', re.S)


def read(path):
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        return f.read().replace("\r\n", "\n")


MACRO = re.compile(r'#define (\w+) ((?:\w+\s+)*(?:R"HLSL\(.*?\)HLSL"\s*)+)', re.S)


def macros(text, known=None):
    """Each text macro of a file: #define M [OTHER ...] R"HLSL(..)HLSL" ..., the names before its text expanded by those already known"""
    out = dict(known or {})
    for m in MACRO.finditer(text):
        names = re.match(r'((?:\w+\s+)*)R"', m.group(2)).group(1).split()
        out[m.group(1)] = "".join(out.get(n, "") for n in names) + "".join(RAW.findall(m.group(2)))
    return out


def strings(path):
    """Each named constant's text: const char kX[] = [MACRO ...] R"HLSL(..)HLSL" R"HLSL(..)HLSL";, its macros from the file and the tree's headers it includes."""
    text = read(path)
    found = {}
    known = {}
    for inc in re.findall(r'#include "([^"]+\.h)"', text):
        header = os.path.join(CLIENT, inc)
        if os.path.exists(header):
            body = read(header)
            if 'R"HLSL(' in body:
                known = macros(body, known)
    known = macros(text, known)
    for m in re.finditer(r'const char(?:\* const)? (\w+)(?:\[\])? =\s*((?:\w+\s+)*(?:R"HLSL\(.*?\)HLSL"\s*)+);', text, re.S):
        names = re.match(r'((?:\w+\s+)*)R"', m.group(2)).group(1).split()
        missing = [n for n in names if n not in known]
        if missing:
            raise SystemExit("%s: %s names a text macro this reader can't find: %s" % (path, m.group(1), ", ".join(missing)))
        found[m.group(1)] = "".join(known[n] for n in names) + "".join(RAW.findall(m.group(2)))
    return found


class Table:
    def __init__(self):
        self.programs = []
        self.used = set()
        self.files = {}

    def load(self, key, path):
        self.files[key] = (path, strings(path))
        return self

    def s(self, key, name):
        self.used.add((key, name))
        return self.files[key][1][name]

    def add(self, name, kind, source):
        self.programs.append((name, kind, source))


def defines(**values):
    return "".join("#define %s %u%s" % (k, v, NL) for k, v in values.items())


def m2_table():
    """M2RetailRender.cpp: kRecipes' sources, kVertexShader by BONES, kPixelShader by KEYED, MODE, TEXTURES, EFFECT."""
    text = read(os.path.join(ENGINE, "Model2", "Retail", "M2RetailRender.cpp"))
    block = re.search(r"const Recipe kRecipes\[R_COUNT\] = \{(.*?)\n\};", text, re.S).group(1)
    value = {"kUv0": 0, "kUv1": 1, "kEnv": 2, "kUv0Raw": 3, "kNone": 9}
    recipes = []
    for m in re.finditer(r"\{ \{ (\w+), (\w+), (\w+) \}, (true|false) \}", block):
        recipes.append((value[m.group(1)], value[m.group(2)], value[m.group(3)], 1 if m.group(4) == "true" else 0))
    if len(recipes) != 17:
        raise SystemExit("kRecipes changed: %d rows" % len(recipes))
    modes = sorted(set(int(x) for x in re.findall(r"M_\w+ = (\d+)", text)))
    return recipes, modes


def build_table(quick):
    t = Table()
    gx = os.path.join(ENGINE, "Gx", "CGxDeviceD3d11")
    t.load("post", os.path.join(gx, "CGxD3d11Post.cpp"))
    t.load("ff", os.path.join(gx, "CGxD3d11FixedFunction.cpp"))
    t.load("lumen", os.path.join(gx, "CGxD3d11Lumenveil.cpp"))
    t.load("lux", os.path.join(gx, "CGxD3d11LuxVelum.cpp"))
    t.load("skylin", os.path.join(gx, "CGxD3d11Sky.cpp"))
    t.load("fade", os.path.join(ENGINE, "FFX", "EffectFade.cpp"))
    t.load("ffx", os.path.join(ENGINE, "FFX", "RetailShaders.h"))
    t.load("ui", os.path.join(ENGINE, "Frame", "CSimpleRender.cpp"))
    t.load("m2", os.path.join(ENGINE, "Model2", "Retail", "M2RetailRender.cpp"))
    t.load("fog", os.path.join(WOW, "WorldClient", "Retail", "RetailFog.cpp"))
    t.load("light", os.path.join(WOW, "WorldClient", "Retail", "RetailLighting.cpp"))
    t.load("mo", os.path.join(WOW, "WorldClient", "Retail", "MapObjRetail.cpp"))
    t.load("chunk", os.path.join(WOW, "WorldClient", "Retail", "MapRenderChunkRetail.cpp"))
    t.load("clutter", os.path.join(WOW, "WorldClient", "RetailClutter.cpp"))
    t.load("far", os.path.join(WOW, "WorldClient", "MapLowDetail.cpp"))
    t.load("farobj", os.path.join(WOW, "WorldClient", "MapFarObjects.cpp"))
    t.load("m3", os.path.join(WOW, "WorldClient", "Retail", "M3WorldRender.cpp"))
    t.load("dof", os.path.join(WOW, "Retail", "Game", "World", "DepthOfField.cpp"))
    t.load("outline", os.path.join(WOW, "Retail", "Game", "World", "Outline.cpp"))
    t.load("depth", os.path.join(WOW, "Retail", "Visuals", "SceneDepth.cpp"))

    # the device's own, SM5 straight
    for name, kind in (("kFixedFunctionVs", "vs5"), ("kFixedFunctionPs", "ps5"), ("kBlitVs", "vs5"), ("kBlitPs", "ps5"), ("kColorCorrectPs", "ps5")):
        t.add("ff." + name, kind, t.s("ff", name))
    t.add("post.kFxaaVs", "vs5", t.s("post", "kFxaaVs"))
    if os.path.exists(os.path.join(gx, "CGxD3d11Ssao.cpp")):
        t.load("ssao", os.path.join(gx, "CGxD3d11Ssao.cpp"))
        for samples in (1, 2, 4, 8):
            for raw in ("(z)", "(1.0 - (z))"):
                t.add("ssao.depth.%u.%s" % (samples, raw), "ps5", "#define SAMPLES %u\n#define RAWZ(z) %s\n" % (samples, raw) + t.s("ssao", "kSsaoDepthPs"))

    t.load("froxel", os.path.join(gx, "CGxD3d11Froxel.cpp"))
    t.add("froxel.inject", "cs5", t.s("froxel", "kCommon") + t.s("froxel", "kInjectCs") + t.s("froxel", "kGxFogSunSeenHlsl") + "#define DRIFT_SCALE gDrift.z\n" + t.s("froxel", "kGxFogDriftHlsl")
          + "#define ENDFOG gEndFog\n#define ENDFOG_AT gEndFogAt\n" + t.s("froxel", "kGxFogEndColourHlsl") + t.s("froxel", "kInjectMainCs"))   # LR49 sky6: the air's colour by distance
    t.add("froxel.integrate", "cs5", t.s("froxel", "kCommon") + t.s("froxel", "kIntegrateCs"))
    if "ssao" in t.files and "kSsaoShareHead" in t.files["ssao"][1]:
        # the hemisphere's share (LR48), as CGxD3d11Ssao.cpp composes it: head, the fog's sun test, the pass
        t.add("ssao.share", "ps5", t.s("ssao", "kSsaoShareHead") + t.s("froxel", "kGxFogSunSeenHlsl") + t.s("ssao", "kSsaoShareShadowHlsl") + t.s("ssao", "kSsaoSharePs"))
    if "ssao" in t.files and "kSsaoWholeLinearPs" in t.files["ssao"][1]:
        # the whole pixel's multiply under linear light (LR48)
        t.add("ssao.wholelinear", "ps5", t.s("ssao", "kSsaoWholeLinearPs"))
    t.load("shafts", os.path.join(gx, "CGxD3d11Shafts.cpp"))
    for raw in ("(z)", "(1.0 - (z))"):
        head = "#define RAWZ(z) %s\n" % raw + t.s("shafts", "kCommon")
        t.add("shafts.march.%s" % raw, "ps5", head + t.s("shafts", "kMarchHead") + t.s("froxel", "kGxFogSunSeenHlsl") + "#define DRIFT_SCALE gRight.w\n" + t.s("froxel", "kGxFogDriftHlsl") + t.s("shafts", "kMarchPs"))
        t.add("shafts.temporal.%s" % raw, "ps5", head + t.s("shafts", "kTemporalPs"))
        t.add("shafts.radial.%s" % raw, "ps5", head + t.s("shafts", "kRadialPs"))
        t.add("shafts.blur.%s" % raw, "ps5", head + t.s("shafts", "kBlurPs"))
        t.add("shafts.composite.%s" % raw, "ps5", head + t.s("shafts", "kCompositePs"))
    t.add("shafts.vs", "vs5", t.s("shafts", "kVs"))
    t.load("gi", os.path.join(gx, "CGxD3d11Gi.cpp"))
    t.add("gi.settle", "cs5", "#define SAMPLES 1\n#define RAWZ(z) (z)\n" + t.s("gi", "kCommon") + t.s("gi", "kSettleCs"))
    t.add("gi.spread", "cs5", "#define SAMPLES 1\n#define RAWZ(z) (z)\n" + t.s("gi", "kCommon") + t.s("gi", "kSpreadCs"))
    for samples in (1, 2, 4, 8):
        for raw in ("(z)", "(1.0 - (z))"):
            head = "#define SAMPLES %u\n#define RAWZ(z) %s\n" % (samples, raw)
            t.add("gi.gather.%u.%s" % (samples, raw), "cs5", head + t.s("gi", "kCommon") + t.s("gi", "kGatherCs"))
            t.add("gi.apply.%u.%s" % (samples, raw), "ps5", head + t.s("gi", "kCommon") + t.s("gi", "kApplyPs"))
    # GI's trace alone (LR48, lit3): the defines as DeviceGiTrace writes them from GxGiTrace.h
    t.load("gitrace", os.path.join(gx, "CGxD3d11GiTrace.cpp"))
    # lit4: the trace lights its hits from the probes' store, the update, and the frame's pass (GiHead's defines, DeviceGiTrace and DeviceGiLight)
    def gi_head(irr, info):
        return ("#define FIELD 256.0\n#define TEXEL 2.0\n#define CELLS 16\n#define CELLCAP 32u\n#define PROBES 2048u\n#define SLICES 8u\n#define RAYS 32u\n"
                "#define RAYSFRAME 24576u\n#define STEPS 48u\n#define CELLWALK 24u\n#define NOGROUND -1000000.0\n#define OCT 8\n#define TEXELS 64u\n#define INSIDE 0.2500\n"
                "#define GIIRR %s\n#define GIINFO %s\n#define STACK 32\n#define NOBLAS 4294967295u\n" % (irr, info))
    t.add("gi.trace", "cs5", gi_head("t3", "t4") + t.s("gitrace", "kFieldHlsl") + t.s("gitrace", "kTraceCs"))
    t.add("gi.update", "cs5", gi_head("t3", "t4") + t.s("gitrace", "kUpdateCs"))
    if "ssao" in t.files:
        for samples in (1, 2, 4, 8):
            for raw in ("(z)", "(1.0 - (z))"):
                t.add("gi.light.%u.%s" % (samples, raw), "ps5", "#define SAMPLES %u\n#define RAWZ(z) %s\n#define GIFADE 260.0\n" % (samples, raw) + gi_head("t7", "t8") + t.s("ssao", "kSsaoShareHead")
                      + t.s("froxel", "kGxFogSunSeenHlsl") + t.s("ssao", "kSsaoShareShadowHlsl") + t.s("gitrace", "kFieldHlsl") + t.s("gitrace", "kLightPs"))
                # lit5: the same pass into the screen's history (giTemporal), reprojecting the last frame's
                t.add("gi.resolve.%u.%s" % (samples, raw), "ps5", "#define SAMPLES %u\n#define RAWZ(z) %s\n#define GIFADE 260.0\n#define RESOLVE 1\n" % (samples, raw) + gi_head("t7", "t8")
                      + t.s("ssao", "kSsaoShareHead") + t.s("froxel", "kGxFogSunSeenHlsl") + t.s("ssao", "kSsaoShareShadowHlsl") + t.s("gitrace", "kFieldHlsl") + t.s("gitrace", "kLightPs"))
        t.add("gi.history", "ps5", t.s("gitrace", "kHistoryPs"))
    t.load("contact", os.path.join(gx, "CGxD3d11Contact.cpp"))
    t.load("shadowtiles", os.path.join(gx, "CGxD3d11ShadowTiles.cpp"))
    t.add("shadowtiles", "ps5", t.s("shadowtiles", "kTilePs"))
    for samples in (1, 2, 4, 8):
        for raw in ("(z)", "(1.0 - (z))"):
            t.add("contact.%u.%s" % (samples, raw), "ps5", "#define SAMPLES %u\n#define RAWZ(z) %s\n" % (samples, raw) + t.s("contact", "kContactPs"))
    t.load("pbr", os.path.join(gx, "CGxD3d11PbrWater.cpp"))
    for name in ("kEvolveCs", "kCombineCs", "kFoamCs"):
        t.add("pbr." + name, "cs5", t.s("pbr", name))
    t.add("pbr.kFftCs.rows", "cs5", t.s("pbr", "kFftCs"))
    t.add("pbr.kFftCs.columns", "cs5", "#define COLUMNS\n" + t.s("pbr", "kFftCs"))
    t.add("pbr.kLinearPs", "ps5", t.s("pbr", "kLinearPs"))
    t.add("pbr.kResolvePs", "ps5", t.s("pbr", "kResolvePs"))
    t.add("pbr.surfaceVs", "vs5", t.s("pbr", "kSurfaceCommon") + t.s("pbr", "kSurfaceVs"))
    t.add("pbr.surfacePs", "ps5", t.s("pbr", "kSurfaceCommon") + t.s("pbr", "kSurfacePs"))

    common, depth = t.s("lumen", "kCommon"), t.s("lumen", "kDepth")
    for samples in (1, 2, 4, 8):
        c = "#define SAMPLES %u\n#define RAWZ(z) (1.0 - (z))\n" % samples + common + depth
        t.add("lumen.surface.%u" % samples, "ps5", c + t.s("lumen", "kSurfacePs"))
        t.add("lumen.compose0.%u" % samples, "ps5", "#define WET 0\n" + c + t.s("lumen", "kComposePs"))
        t.add("lumen.compose1.%u" % samples, "ps5", "#define WET 1\n" + c + t.s("lumen", "kComposePs"))
    t.add("lumen.fullVs", "vs5", t.s("lumen", "kFullVs"))
    t.add("lumen.lampVs", "vs5", common + t.s("lumen", "kLampVs"))
    t.add("lumen.lamp0", "ps5", "#define WET 0\n" + common + t.s("lumen", "kLampPs"))
    t.add("lumen.lamp1", "ps5", "#define WET 1\n" + common + t.s("lumen", "kLampPs"))
    t.add("lumen.blur", "ps5", common + t.s("lumen", "kBlurPs"))

    lc = "#define RAWZ(z) (1.0 - (z))\n" + t.s("lux", "kCommon")
    cshared = t.s("lux", "kCompositeShared")
    t.add("lux.vs", "vs5", t.s("lux", "kVs"))
    # the linear sky (CGxD3d11Sky.cpp, LR49 sky5): dnsky and dnclouds as our HLSL, both switches; the encode, one program since its target is one sample (LR49 sky7)
    for lin in (0, 1):
        t.add("sky.dnsky.%d" % lin, "ps5", "#define LINEAR %d" % lin + NL + t.s("skylin", "kSkyLinearCommon") + t.s("skylin", "kDnskyLinearPs"))
        t.add("sky.dnclouds.%d" % lin, "ps5", "#define LINEAR %d" % lin + NL + t.s("skylin", "kSkyLinearCommon") + t.s("skylin", "kDncloudsLinearPs"))
    t.add("sky.encodeVs", "vs5", t.s("skylin", "kSkyEncodeVs"))
    t.add("sky.encode", "ps5", t.s("skylin", "kSkyEncodePs"))
    near = t.s("lux", "kNearAirHlsl")
    t.add("lux.composite", "ps5", lc + near + cshared + t.s("lux", "kCompositePs"))
    for name in ("kCopyPs", "kRayMaskPs", "kRayBlurPs", "kRayShaftsPs"):
        t.add("lux." + name, "ps5", lc + t.s("lux", name))
    t.add("lux.kRayCompositePs", "ps5", lc + near + cshared + t.s("lux", "kRayCompositePs"))
    for samples in (1, 2, 4, 8):
        t.add("lux.nearAir.%u" % samples, "ps5", "#define SAMPLES %u\n#define RAWZ(z) (1.0 - (z))\n" % samples + t.s("lux", "kNearAirPassPs") + near + t.s("lux", "kNearAirPassMain"))
    # retail's sun shafts in its glare (DeviceGlareShafts): the mask and the passes behind lux.vs, the glare its own pair
    glare = lc + t.s("lux", "kGlareCommon")
    t.add("lux.kGlareMaskPs", "ps5", glare + t.s("lux", "kGlareMaskPs"))
    t.add("lux.kGlarePropagatePs", "ps5", glare + t.s("lux", "kGlarePropagatePs"))
    t.add("glare.vs", "vs5", glare + t.s("lux", "kGlareVs"))
    t.add("glare.ps", "ps5", glare + t.s("lux", "kGlarePs"))
    t.add("lux.kShadowViewPs", "ps5", lc + t.s("lux", "kShadowViewHead") + t.s("froxel", "kGxFogSunSeenHlsl") + t.s("lux", "kShadowViewPs"))
    if "kDepthPs" in t.files["lux"][1]:
        t.s("lux", "kDepthPs")    # read by no program today: named so a new use is added here

    # through ShaderCreateHlsl
    t.add("ffx.fade", "ps", t.s("fade", "kFadeHlsl"))
    for name in ("kFFXBox4Hlsl", "kFFXGauss4Hlsl", "kFFXGlowHlsl", "kFFXGlowWaveHlsl"):
        t.add("ffx." + name, "ps", t.s("ffx", name))
    t.add("ui.maskVs", "vs", t.s("ui", "kMaskVertexShader"))
    for name in ("kMaskPixelShader", "kUiPixelShader", "kMaskUiPixelShader"):
        t.add("ui." + name, "ps", t.s("ui", name))
    t.add("font.fade", "ps", "".join(RAW.findall(read(os.path.join(ENGINE, "Gxu", "GxuFontMain.cpp")))))
    t.add("font.msdf", "ps", re.search(r'pixelShaderHLSL = R"\((.*?)\)"', read(os.path.join(CLIENT, "ThirdParty", "Lexara", "MSDFShaders.h")), re.S).group(1))
    for name in ("kDownPs", "kBlurPs", "kCombinePs"):
        t.add("dof." + name, "ps", t.s("dof", name))
    for name in ("kSilhouettePs", "kQuadPs", "kHorzPs", "kHorzPs1", "kVertPs", "kVertPs1", "kApplyPs", "kViewPs"):
        t.add("outline." + name, "ps", t.s("outline", name))
    t.add("refraction.apply", "ps", t.s("depth", "kApplyPs"))

    fog = t.s("fog", "kRetailFogHlsl")
    light = t.s("light", "kRetailLightingHlsl")
    shadow = t.s("m2", "kRetailShadowHlsl")
    world = fog + light

    t.add("terrain.vs", "vs", t.s("chunk", "kVertexShader"))
    t.add("terrain.ps", "ps", world + t.s("chunk", "kPixelShader"))
    t.add("terrain335.vs", "vs", t.s("chunk", "kVertexShader335"))
    for reflecting in (0, 1):
        t.add("terrain335.ps.%u" % reflecting, "ps", defines(REFLECT=reflecting) + world + shadow + t.s("chunk", "kPixelShader335"))
    t.add("far.vs", "vs", t.s("far", "kFarVertexShader"))
    t.add("far.ps", "ps", world + t.s("far", "kFarPixelShader"))
    t.add("far.handOffPs", "ps", "#define FAR_HANDOFF\n" + world + t.s("far", "kFarPixelShader"))
    t.add("far.handOffVs", "vs", "#define FAR_HANDOFF\n" + t.s("far", "kFarVertexShader"))
    t.add("farobj.vs", "vs", t.s("farobj", "kVertexShader"))
    t.add("farobj.ps", "ps", world + t.s("farobj", "kPixelShader"))
    t.add("clutter.vs", "vs", t.s("clutter", "kVertexShader"))
    t.add("clutter.ps", "ps", world + shadow + t.s("clutter", "kPixelShader"))
    # M3 runs retail's own programs since 27e42210: nothing of ours to translate, its rows only while the file holds any
    if "kVertexShader" in t.files["m3"][1]:
        t.add("m3.vs", "vs", t.s("m3", "kVertexShader"))
        t.add("m3.ps", "ps", world + t.s("m3", "kPixelShader"))

    # MapObjRetail.cpp: every retail shader id, keyed or not, thin or not
    mo_text = read(t.files["mo"][0])
    second = [int(x) for x in re.search(r"kSecondCoords\[\w*\] = \{(.*?)\}", mo_text, re.S).group(1).split(",") if x.strip()]
    third = [int(x) for x in re.search(r"kThirdCoords\[\w*\] = \{(.*?)\}", mo_text, re.S).group(1).split(",") if x.strip()]
    for i in range(len(second)):
        if i in (10, 14):    # draw as diffuse: their own program is never asked (ledger J, Owed)
            continue
        for keyed in (0, 1):
            t.add("mapobj.ps.%u.%u" % (i, keyed), "ps", defines(KEYED=keyed, RETAIL_ID=i) + world + shadow + t.s("mo", "kPixelShader"))
        for thin in (0, 1):
            t.add("mapobj.vs.%u.%u" % (i, thin), "vs", defines(THIN=thin, SECOND_COORDS=second[i], THIRD_COORDS=third[i]) + t.s("mo", "kVertexShader"))

    recipes, modes = m2_table()
    vertex = t.s("m2", "kVertexShader")
    pixel = t.s("m2", "kPixelShader")
    for r, (s0, s1, s2, edge) in enumerate(recipes):
        for bones in (0, 1, 2):
            t.add("m2.vs.%u.%u" % (r, bones), "vs", defines(BONES=bones, SOURCE0=s0, SOURCE1=s1, SOURCE2=s2, EDGE=edge) + vertex)
    triples = sorted(set(x[:3] for x in recipes))
    if quick:
        triples = triples[:1] + triples[-1:]
    for s0, s1, s2 in triples:
        for mode in modes:
            for textures in (1, 2, 3, 4):
                for effect in (0, 1, 2, 7):
                    for keyed in (0, 1):
                        if quick and (effect != 0 or textures != 2):
                            continue
                        name = "m2.ps.%u%u%u.%u.%u.%u.%u" % (s0, s1, s2, mode, textures, effect, keyed)
                        t.add(name, "ps", defines(KEYED=keyed, MODE=mode, TEXTURES=textures, SOURCE0=s0, SOURCE1=s1, SOURCE2=s2, EFFECT=effect) + world + shadow + pixel)
    t.add("m2.ribbonVs", "vs", t.s("m2", "kRibbonVertexShader"))
    t.load("m2model", os.path.join(ENGINE, "Model2", "M2Model.cpp"))
    for keyed in (0, 1):
        t.add("m2model.shadowFade.%d" % keyed, "ps", "#define KEYED %d\n" % keyed + t.s("m2model", "kShadowFadePs"))
    t.add("m2.ribbonPs", "ps", t.s("m2", "kRibbonPixelShader"))
    t.add("m2.ribbonOnePs", "ps", t.s("m2", "kRibbonOnePixelShader"))
    t.add("m2.projectedVs", "vs", t.s("m2", "kProjectedVertexShader"))
    t.add("m2.projectedPs", "ps", world + t.s("m2", "kProjectedPixelShader"))
    t.add("m2.edgeGlow", "ps", world + t.s("m2", "kEdgeGlowShader"))
    for bones in (0, 1, 2):
        t.add("m2.dissolveVs.%u" % bones, "vs", defines(BONES=bones) + t.s("m2", "kDissolveVertexShader"))
    t.add("m2.dissolvePs", "ps", world + t.s("m2", "kDissolvePixelShader"))
    t.add("m2.particleVs", "vs", t.s("m2", "kParticleVertexShader"))
    t.add("m2.refractionPs", "ps", t.s("m2", "kRefractionPixelShader"))
    for multi in (0, 1):
        t.add("m2.particlePs.%u" % multi, "ps", defines(MULTI=multi) + world + t.s("m2", "kParticlePixelShader"))

    # RetailWaterPrograms.inc: retail_water_check.py's own parse
    water = read(os.path.join(WOW, "LiquidSystem", "Retail", "RetailWaterPrograms.inc"))
    for m in re.finditer(r'const char (\w+)\[\] =\n(.*?\)HLSL");\n', water, re.S):
        kind = "vs" if m.group(1).endswith("Vs") or m.group(1).startswith("kWaterVs") else "ps"
        t.add("water." + m.group(1), kind, "".join(RAW.findall(m.group(2))))
    return t


# The game's own programs, Shaders\Vertex and Shaders\Pixel, by CGxDevice::IShaderLoad: the highest profile a file exists in, down to SM2 (caps 3 and 4, CGxDeviceD3d11.cpp); the older ones the translator refuses
BLS_PROFILES = {"vs": ("vs_3_0", "vs_2_0"), "ps": ("ps_3_0", "ps_2_0")}


def bls_programs(t):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import retail_items
    archives = retail_items.client_archives()
    found = {}
    sep = chr(92)
    for archive in archives:
        try:
            names = archive.names()
        except Exception:  # noqa: BLE001 -- an archive with no list holds none by name
            continue
        for name in names:
            low = name.lower()
            if low.startswith("shaders" + sep) and low.endswith(".bls"):
                part = low.split(sep)
                if len(part) == 4:
                    found.setdefault((part[1], part[3][:-4]), set()).add(part[2])
    count = 0
    t.deleted = []
    for (folder, stem), profiles in sorted(found.items()):
        kind = "vs" if folder == "vertex" else "ps"
        data = None
        for profile in BLS_PROFILES[kind]:
            if profile not in profiles:
                continue
            path = sep.join(("shaders", folder, profile, stem + ".bls"))
            data = next((d for d in (a.read(path) for a in archives) if d is not None), None)
            # patch.MPQ deleted some by an empty file, IShaderLoad's magic fails and it goes down a profile; an older format's magic is no program of this device's either
            if data and data[:4] == b"HSXG":
                break
            data = None
        if data is None:
            t.deleted.append("%s %s" % (kind, stem))    # a file only in ps_1_x or arb, or none left: no D3D11 form, the effect has no program of it, as IShaderLoad leaves it
            continue
        at = 12
        index = 0
        while at + 16 <= len(data):
            size = struct.unpack_from("<I", data, at + 12)[0]
            if at + 16 + size > len(data):
                break
            if size:
                t.add("bls.%s.%s:%d" % (kind, stem, index), kind + "bin", data[at + 16:at + 16 + size])
                count += 1
            at += 16 + ((size + 3) & ~3)
            index += 1
    # the effects: which vertex program takes which pixel program
    effects = []
    for wfx in ("mapobj", "mapobju", "model2", "particle", "shadowmap"):
        data = next((d for d in (a.read(sep.join(("shaders", "effects", wfx + ".wfx"))) for a in archives) if d is not None), b"")
        for m in re.finditer(r"VertexShader\((\w+)\);\s*PixelShader\((\w+)\);", data.decode("latin1")):
            effects.append((m.group(1).lower(), m.group(2).lower()))
    return effects, count


# Which vertex program each pixel program draws with, from its call site. A pixel program that sets no vertex program takes what is bound; the world's end clears it (World.cpp, RsSet(GxRs_VertexShader, nullptr)),
# and the device then gives the fixed function's (CGxD3d11State.cpp, IStateSync).
FF = "ff.kFixedFunctionVs"
BLIT = "ff.kBlitVs"
UIVS = "bls.vs.ui:*"
LINKS = [
    ("m2.vs.*", "m2.ps.*", "M2RetailRender.cpp SetupRetail"),
    ("m2.vs.*", "m2.edgeGlow", "DrawRetailEdgeGlow: the batch's vertex program"),
    ("m2.dissolveVs.*", "m2.dissolvePs", "DrawRetailDissolve"),
    ("m2.ribbonVs", "m2.ribbonPs", "DrawRetailRibbon"),
    ("m2.ribbonVs", "m2.ribbonOnePs", "DrawRetailRibbon"),
    ("m2.projectedVs", "m2.projectedPs", "M2RetailProjectedGround"),
    ("m2.particleVs", "m2.particlePs.*", "SetupRetailParticle"),
    ("m2.particleVs", "m2.refractionPs", "SetupRetailParticle"),
    ("bls.vs.shadowmap:*", "m2model.shadowFade.*", "M2Model.cpp:4716, the ShadowMap effect's vertex program, SetDefaultShaders, then this"),
    ("terrain.vs", "terrain.ps", "MapRenderChunkRetail.cpp:456"),
    ("terrain335.vs", "terrain335.ps.*", "MapRenderChunkRetail.cpp:560"),
    ("far.vs", "far.ps", "MapLowDetail.cpp:941"),
    ("shafts.vs", "shafts.*", "CGxD3d11Shafts.cpp, IShaftsRun's passes: a full screen triangle, no interpolants"),
    ("far.handOffVs", "far.handOffPs", "MapLowDetail.cpp, RenderLowDetail under FarHandOff"),
    ("farobj.vs", "farobj.ps", "MapFarObjects.cpp:836"),
    ("clutter.vs", "clutter.ps", "RetailClutter.cpp:521"),
    ("m3.vs", "m3.ps", "M3WorldRender.cpp:142"),
    ("mapobj.vs.{0}.*", "mapobj.ps.{0}.*", "MapObjRetail.cpp:778, by shader id"),
    ("ui.maskVs", "ui.kMaskPixelShader", "CSimpleRender.cpp:927"),
    ("ui.maskVs", "ui.kMaskUiPixelShader", "CSimpleRender.cpp:927"),
    (UIVS, "ui.kUiPixelShader", "CSimpleRender.cpp:805"),
    (UIVS, "font.fade", "GxuFontMiscClasses.cpp:589"),
    (UIVS, "font.msdf", "GxuFontMsdf.cpp:253"),
    (FF, "ffx.*", "FFX passes set none"),
    (FF, "dof.*", "DepthOfField.cpp:130 sets none"),
    (FF, "outline.*", "Outline.cpp:642 sets none"),
    (FF, "refraction.apply", "SceneDepth.cpp:196 sets none"),
    ("water.kWaterVs0", "water.kWaterAbove0?", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs0", "water.kWaterBelow0", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs1", "water.kWaterAbove1?", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs1", "water.kWaterBelow1", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs2", "water.kWaterAbove2?", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs2", "water.kWaterBelow2", "MaterialWaterRetail.cpp:1763"),
    ("water.kWaterVs0", "water.kMedium*", "MaterialWaterRetail.cpp:1755"),
    ("water.kWaterLowVs", "water.kWaterLowPs", "MaterialWaterRetail.cpp"),
    ("water.kProcMagmaVs", "water.kProcMagmaPs", "MaterialWaterRetail.cpp:2143"),
    ("water.kMagmaVs", "water.kMagmaPs", "MaterialWaterRetail.cpp:2143"),
    ("water.kPropagateVs", "water.kPropagatePs", "MaterialWaterRetail.cpp:601"),
    ("water.kPerturbVs", "water.kPerturbPs", "MaterialWaterRetail.cpp:469"),
    ("water.kPerturbMeshVs", "water.kPerturbMeshPs", "MaterialWaterRetail.cpp:559"),
    ("water.kPerturbVs", "water.kUnderWaterPs", "MaterialWaterRetail.cpp:2200"),
    # SM5, the device's own
    (FF, "ff.kFixedFunctionPs", "IStateSync"),
    (BLIT, "ff.kBlitPs", "CGxD3d11FixedFunction.cpp:845"),
    (BLIT, "ff.kColorCorrectPs", "CGxD3d11FixedFunction.cpp:745"),
    (BLIT, "ssao.depth.*", "CGxD3d11Ssao.cpp:575"),
    (BLIT, "ssao.share", "CGxD3d11Ssao.cpp:704"),   # the blit vertex program bound at 704 stays bound for the share pass
    (BLIT, "ssao.wholelinear", "CGxD3d11Ssao.cpp"),   # in the blit's place, under its vertex program
    (BLIT, "contact.*", "CGxD3d11Contact.cpp:227"),
    (BLIT, "gi.apply.*", "CGxD3d11Gi.cpp:464"),
    (BLIT, "gi.light.*", "CGxD3d11GiTrace.cpp:874"),
    (BLIT, "gi.resolve.*", "CGxD3d11GiTrace.cpp"),   # lit5: drawn as gi.light is, under the blit's vertex program
    (BLIT, "gi.history", "CGxD3d11GiTrace.cpp"),
    (BLIT, "shadowtiles", "CGxD3d11ShadowTiles.cpp:229"),
    (BLIT, "pbr.kLinearPs", "CGxD3d11PbrWater.cpp:1152"),
    (BLIT, "pbr.kResolvePs", "CGxD3d11PbrWater.cpp:1365"),
    ("pbr.surfaceVs", "pbr.surfacePs", "CGxD3d11PbrWater.cpp:1275"),
    ("lumen.fullVs", "lumen.surface.*", "CGxD3d11Lumenveil.cpp:983"),
    ("lumen.fullVs", "lumen.compose*", "CGxD3d11Lumenveil.cpp:1023"),
    ("lumen.fullVs", "lumen.blur", "CGxD3d11Lumenveil.cpp:1023"),
    ("lumen.lampVs", "lumen.lamp?", "CGxD3d11Lumenveil.cpp:1012"),
    ("lux.vs", "lux.*", "CGxD3d11LuxVelum.cpp:696"),
    ("glare.vs", "glare.ps", "CGxD3d11LuxVelum.cpp, DeviceGlareShafts"),
    # retail's programs as arrays
    ("post.kFxaaVs", "dxbc.kRetailFxaa*", "CGxD3d11Post.cpp"),
    (BLIT, "dxbc.kRetailResample*", "CGxD3d11Post.cpp:218"),
    (BLIT, "dxbc.kRetailFsr*", "CGxD3d11Post.cpp:218"),
    (BLIT, "dxbc.kAssao*", "CGxD3d11Ssao.cpp:575"),
    ("dxbc.kRetailDnskyVs", "dxbc.kRetailDnskyPs", "CGxD3d11Sky.cpp:228"),
    ("dxbc.kRetailDncloudsVs", "dxbc.kRetailDncloudsPs", "CGxD3d11Sky.cpp:228"),
    ("dxbc.kRetailDnskyVs", "sky.dnsky.*", "CGxD3d11Sky.cpp DeviceRetailSkyDraw: the linear sky's program behind retail's vertex program"),
    ("dxbc.kRetailDncloudsVs", "sky.dnclouds.*", "CGxD3d11Sky.cpp DeviceRetailSkyDraw: the linear sky's program behind retail's vertex program"),
    ("sky.encodeVs", "sky.encode", "CGxD3d11Sky.cpp DeviceSkyLinear"),
]

# The game's own programs by file: the effects files, then each ShaderCreate's pair (the file and line by name). A vertex file with no pixel file of its own draws with the fixed function's.
BLS_LINKS = [
    ("terrain", ("terrain0", "terrain0_env", "terrain1", "terrain1w", "terrain1w_1", "terrain1w_2", "terrain1w_3", "terrain1w_4", "terrain2", "terrain2_pcf", "terrain3", "terrain3_pcf", "terrainsm"), "Map.cpp:704"),
    ("detaildoodad", ("detaildoodad",), "DetailDoodad.cpp:514"),
    ("vsliquidmagma", ("psliquidmagma",), "MaterialMagma.cpp:33"),
    ("vsliquidwater", ("psliquidwater",), "MaterialWater.cpp:46"),
    ("vsliquidwaternospec", ("psliquidwaternospec",), "MaterialWater.cpp:78"),
    ("waterripples", ("waterripples",), "WaterRipple.cpp:270"),
    ("ffxnetherblur", ("ffxnetherblur",), "FFXEffects.cpp:232"),
    ("ui", ("ui",), "CGxDeviceD3d11.cpp:1063"),
]


def signature(out):
    """shader_check's lines: {'sm3in': {(name, index): mask}, ...}"""
    sig = {"sm3in": {}, "sm3out": {}, "sm5in": [], "sm5out": []}
    for line in out.splitlines():
        p = line.split()
        if len(p) == 6 and p[0] == "SM3":
            key = (p[2], int(p[3]))
            bucket = sig["sm3in" if p[1] == "in" else "sm3out"]
            bucket[key] = bucket.get(key, 0) | int(p[4])
        elif len(p) == 8 and p[0] == "SM5":
            sig["sm5in" if p[1] == "in" else "sm5out"].append((p[2], int(p[3]), int(p[4]), int(p[5]), int(p[6]), int(p[7])))
    return sig


def dxbc_signature(code):
    sig = {"sm3in": {}, "sm3out": {}, "sm5in": [], "sm5out": []}
    chunks = struct.unpack_from("<I", code, 28)[0]
    for i in range(chunks):
        at = struct.unpack_from("<I", code, 32 + i * 4)[0]
        tag = code[at:at + 4]
        if tag not in (b"ISGN", b"OSGN"):
            continue
        body = at + 8
        for e in range(struct.unpack_from("<I", code, body)[0]):
            name_at, index, system, _, reg = struct.unpack_from("<5I", code, body + 8 + e * 24)
            mask, rw = code[body + 8 + e * 24 + 20], code[body + 8 + e * 24 + 21]
            name = code[body + name_at:code.index(b"\0", body + name_at)].decode()
            sig["sm5in" if tag == b"ISGN" else "sm5out"].append((name, index, reg, mask, rw, system))
    return sig


USAGE_POSITION = ("POSITION", "POSITIONT")
SYSTEM_IN = ("SV_POSITION", "SV_ISFRONTFACE", "SV_SAMPLEINDEX", "SV_COVERAGE", "SV_PRIMITIVEID", "SV_INSTANCEID", "SV_VERTEXID")


def noslot(name, sig):
    """An SM3 declaration the SM5 program has no place for: it reads 0, or its value is lost"""
    faults = []
    have_in = {(e[0].upper(), e[1]) for e in sig["sm5in"]}
    have_out = {(e[0].upper(), e[1]) for e in sig["sm5out"]}
    for key in sig["sm3in"]:
        if key not in have_in:
            faults.append("NOSLOT %s reads %s%d: no slot in its SM5 program" % (name, key[0], key[1]))
    for key in sig["sm3out"]:
        if key[0] in USAGE_POSITION or key[0] == "PSIZE":
            continue
        if key not in have_out:
            faults.append("NOSLOT %s writes %s%d: no slot in its SM5 program" % (name, key[0], key[1]))
    return faults


def unlinked(vs_name, vs, ps_name, ps):
    faults = []
    # by semantic and component, where both sides were compiled from SM3
    if vs["sm3out"] and ps["sm3in"]:
        for key, mask in ps["sm3in"].items():
            written = vs["sm3out"].get(key)
            if written is None:
                faults.append("UNLINKED %s reads %s%d, %s does not write it" % (ps_name, key[0], key[1], vs_name))
            elif mask & ~written:
                faults.append("UNLINKED %s reads %s%d mask %x, %s writes mask %x" % (ps_name, key[0], key[1], mask, vs_name, written))
    # by register, as the driver does
    out = {(e[2], e[0].upper(), e[1]): e for e in vs["sm5out"]}
    regs = {}
    for e in vs["sm5out"]:
        regs.setdefault(e[2], []).append(e)
    for name, index, reg, mask, rw, system in ps["sm5in"]:
        if name.upper() in SYSTEM_IN:
            continue
        hit = out.get((reg, name.upper(), index))
        if hit is None:
            there = "/".join("%s%d" % (e[0], e[1]) for e in regs.get(reg, [])) or "nothing"
            faults.append("UNLINKED %s v%d %s%d: %s's o%d is %s" % (ps_name, reg, name, index, vs_name, reg, there))
        elif (rw or 0) & ~hit[3]:
            faults.append("UNLINKED %s v%d %s%d mask %x past %s's %x" % (ps_name, reg, name, index, rw, vs_name, hit[3]))
    return faults


def link_rows(programs, effects):
    """Each row of LINKS and BLS_LINKS over the names present: (vertex names, pixel name glob, why)"""
    names = [p[0] for p in programs]
    rows = []
    for vs, ps, why in LINKS:
        if "{0}" in vs:
            ids = sorted({n.split(".")[2] for n in names if n.startswith("mapobj.vs.")})
            for i in ids:
                rows.append((vs.format(i), ps.format(i), why))
        else:
            rows.append((vs, ps, why))
    for vs, ps_list, why in BLS_LINKS:
        for ps in ps_list:
            rows.append(("bls.vs.%s:*" % vs, "bls.ps.%s:*" % ps, why))
    for vs, ps in sorted(set(effects)):
        rows.append(("bls.vs.%s:*" % vs, "bls.ps.%s:*" % ps, "Shaders\\Effects"))
    return rows


def check_links(programs, signatures, effects, quiet=False):
    """Returns faults, and counts. Signatures are grouped, so a row of 15,000 programs by 51 costs what its distinct signatures do"""
    faults = []
    by_sig = {}
    for name, kind, _ in programs:
        sig = signatures.get(name)
        if sig is None:
            continue
        faults.extend(noslot(name, sig))
        key = repr(sorted((k, sorted(v.items()) if isinstance(v, dict) else sorted(v)) for k, v in sig.items()))
        by_sig.setdefault(key, []).append(name)
    key_of = {n: k for k, ns in by_sig.items() for n in ns}
    vertex = [p[0] for p in programs if p[1] in ("vs", "vs5", "vsbin") and p[0] in signatures]
    pixel = [p[0] for p in programs if p[1] in ("ps", "ps5", "psbin") and p[0] in signatures]
    linked = set()
    pairs = 0
    seen = set()
    rows = link_rows(programs, effects)
    for vs_glob, ps_glob, why in rows:
        vs_names = fnmatch.filter(vertex, vs_glob)
        ps_names = fnmatch.filter(pixel, ps_glob)
        linked.update(vs_names)
        linked.update(ps_names)
        if ps_names and not vs_names and not quiet:
            faults.append("UNPAIRED row %s, %s: no vertex program by that name (%s)" % (vs_glob, ps_glob, why))
        pairs += len(vs_names) * len(ps_names)
        # The game's own files: which permutation takes which is chosen at run time by shadow, light and bones (SetShaders), and an unshadowed vertex permutation rightly does not write what a
        # shadowed pixel permutation reads. So each pixel permutation must have one vertex permutation of its file that links; every other row, all of them must
        if vs_glob.startswith("bls.vs.") and vs_names:
            distinct = {key_of[n]: n for n in vs_names}
            for n in ps_names:
                read_faults = [unlinked(v, signatures[v], n, signatures[n]) for v in distinct.values()]
                if all(read_faults):
                    faults.append("UNLINKED %s: no permutation of %s links: %s" % (n, vs_glob, min(read_faults, key=len)[0]))
            continue
        vs_keys = {}
        ps_keys = {}
        for n in vs_names:
            vs_keys.setdefault(key_of[n], n)
        for n in ps_names:
            ps_keys.setdefault(key_of[n], n)
        for vk, vn in vs_keys.items():
            for pk, pn in ps_keys.items():
                if (vk, pk) in seen:
                    continue
                seen.add((vk, pk))
                faults.extend(unlinked(vn, signatures[vn], pn, signatures[pn]))
    # a vertex file with no pixel program of its own draws with the fixed function's (Rain.cpp, Sand.cpp, Snow.cpp); a pixel file with no vertex program of its own, with the fixed function's vertex program
    ff_ps = "ff.kFixedFunctionPs"
    ff_vs = FF
    for name in vertex:
        if name not in linked and name.startswith("bls.vs.") and ff_ps in signatures:
            linked.add(name)
            pairs += 1
            faults.extend(unlinked(name, signatures[name], ff_ps, signatures[ff_ps]))
    # retail's compute programs have no link to read
    linked.update(n for n in vertex + pixel if n.startswith("dxbc.kCmaa2"))
    for name in pixel:
        if name not in linked and name.startswith("bls.ps.") and ff_vs in signatures:
            linked.add(name)
            pairs += 1
            faults.extend(unlinked(ff_vs, signatures[ff_vs], name, signatures[name]))
    for name in vertex + pixel:
        if name not in linked:
            faults.append("UNPAIRED %s: no row of LINKS names it" % name)
    return sorted(set(faults)), len(vertex), len(pixel), pairs, len(seen)


def unaccounted(t):
    """Raw strings in the tree no program of the table takes: a shader added since this table was written"""
    known = {os.path.normcase(path): key for key, (path, table) in t.files.items()}
    missing = []
    # read by their own rule above, with no named constants the parser needs
    whole = {"RetailWaterPrograms.inc", "GxuFontMain.cpp"}
    for base in (ENGINE, WOW):
        for folder, _, names in os.walk(base):
            for name in names:
                if not name.endswith((".cpp", ".h", ".inc")):
                    continue
                path = os.path.join(folder, name)
                text = read(path)
                if 'R"HLSL(' not in text:
                    continue
                key = known.get(os.path.normcase(path))
                if key is None:
                    # a header of text macros only (GxLuxVelum.h's GX_FOG_*): each must be taken by a file of the table, which strings() expands
                    names = [m.group(1) for m in MACRO.finditer(text)]
                    if names and not re.search(r'const char(?:\* const)? \w+(?:\[\])? =', text):
                        users = "".join(read(p) for p, _ in t.files.values())
                        missing += ["%s: %s (a macro no file of the table takes)" % (name, n) for n in names if not re.search(r"\b%s\b" % n, users)]
                        continue
                    if name not in whole:
                        missing.append(path + " (whole file)")
                    continue
                for const in t.files[key][1]:
                    if (key, const) not in t.used:
                        missing.append("%s: %s" % (name, const))
    return missing


def vcvars():
    where = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    path = subprocess.check_output([where, "-latest", "-products", "*", "-property", "installationPath"], text=True).strip()
    return os.path.join(path, "VC", "Auxiliary", "Build", "vcvars64.bat")


def old_translator(folder):
    """The translator as it was before f8e8f421: TEXCOORD0 to 7 and no more. The check must see what that lost"""
    text = read(os.path.join(ENGINE, "Gx", "CGxDeviceD3d11", "ShaderTranslator.cpp"))
    old = re.sub(r"constexpr int32_t kInterpolantsAll = \d+;", "constexpr int32_t kInterpolantsAll = 11;", text)
    old = re.sub(r'"FOG0",\s*"TEXCOORD8"[^}]*\}', '"FOG0" }', old)
    if old == text:
        raise SystemExit("the translator's slots are no longer where the mutation looks: fix the self-test")
    path = os.path.join(folder, "old_translator.cpp")
    with open(path, "w", newline="\n") as f:
        f.write(old)
    return path


def build(folder, translator=None, exe_name="shader_check.exe"):
    exe = os.path.join(folder, exe_name)
    sources = [os.path.join(CLIENT, "Tools", "ShaderCheck", "shader_check.cpp"), translator or os.path.join(ENGINE, "Gx", "CGxDeviceD3d11", "ShaderTranslator.cpp")]
    script = os.path.join(folder, exe_name + ".bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O1 /I"%s" /Fe"%s" /Fo"%s\\\\" %s\n' % (vcvars(), CLIENT, exe, folder, " ".join('"%s"' % s for s in sources)))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        print(done.stdout[-3000:], done.stderr[-1000:])
        raise SystemExit("shader_check did not build")
    return exe


def dxbc_arrays(table=None):
    """Retail's programs held as arrays (RetailPostPrograms.inc, RetailSkyPrograms.inc): each must be a program D3DDisassemble reads"""
    d3d = ctypes.WinDLL("d3dcompiler_47.dll")
    bad, total = 0, 0
    signatures = {}
    texts = read(os.path.join(ENGINE, "Gx", "CGxDeviceD3d11", "RetailPostPrograms.inc")) + read(os.path.join(ENGINE, "Gx", "CGxDeviceD3d11", "RetailSkyPrograms.inc"))
    for m in re.finditer(r"static const unsigned char (\w+)\[(\d+)\] = \{(.*?)\};", texts, re.S):
        code = bytes(int(x) for x in m.group(3).replace("\n", " ").split(",") if x.strip())
        total += 1
        out = ctypes.c_void_p()
        ok = len(code) == int(m.group(2)) and code[:4] == b"DXBC" and d3d.D3DDisassemble(code, ctypes.c_size_t(len(code)), 0, None, ctypes.byref(out)) == 0
        if not ok:
            bad += 1
            print("retail program", m.group(1), "malformed")
        else:
            signatures["dxbc." + m.group(1)] = dxbc_signature(code)
    print("retail DXBC arrays %d, malformed %d" % (total, bad))
    return bad, signatures


def main():
    quick = "--quick" in sys.argv
    table = build_table(quick)
    missing = unaccounted(table)
    effects, bls = bls_programs(table)
    print("the game's own programs through the path: %d, effects %d; files with no form for this device: %d (%s)" % (bls, len(effects), len(table.deleted), ", ".join(table.deleted[:12])))
    bad, dxbc = dxbc_arrays()
    signatures = dict(dxbc)
    with tempfile.TemporaryDirectory() as folder:
        exe = build(folder)
        rep = os.path.join(folder, "rep.hlsl")
        with open(rep, "w", newline="\n") as f:
            f.write("float4 c : register(c0);\nfloat4 main() : COLOR {\n    float4 r = 0;\n    [loop] for (int i = 0; i < 4; i++) { r += sqrt(c + r) * c.x; }\n    return r;\n}\n")
        done = subprocess.run([exe, "ps", rep], capture_output=True, text=True)
        if done.returncode != 1 or "refused" not in done.stdout:
            print("the check did not refuse a rep: it proves nothing:", done.stdout)
            return 1
        print("self-test, a rep:", done.stdout.strip()[:100])

        def one(item, binary=None):
            index, (name, kind, source) = item
            path = os.path.join(folder, "p%u.hlsl" % index)
            with open(path, "wb") as f:
                f.write(source if isinstance(source, bytes) else source.encode("utf-8"))
            run = subprocess.run([binary or exe, kind, path, "sig"], capture_output=True, text=True)
            os.remove(path)
            return name, kind, run.returncode, run.stdout.strip()

        # The link's own test: the translator before f8e8f421 on the ripple water, and a ribbon whose vertex program lost a coordinate. Each must be seen, or the check proves nothing
        old = build(folder, old_translator(folder), "shader_check_old.exe")
        water = [p for p in table.programs if p[0] in ("water.kWaterVs1", "water.kWaterAbove10")]
        sigs = {}
        for name, kind, code, out in map(lambda i: one(i, old), enumerate(water)):
            sigs[name] = signature(out)
        seen = [f for n in sigs for f in noslot(n, sigs[n])]
        if not any("TEXCOORD8" in f for f in seen):
            print("the check did not see the old translator lose TEXCOORD8: it proves nothing:", seen)
            return 1
        print("self-test, the old translator:", seen[0])
        ribbon = [(n, k, s.replace("o.depth = float4(cProj[2].z, cProj[2].w, cProj[3].z, cProj[3].w);", "").replace("float4 depth : TEXCOORD3;", "") if n == "m2.ribbonVs" else s)
                  for n, k, s in table.programs if n in ("m2.ribbonVs", "m2.ribbonPs")]
        sigs = {}
        for name, kind, code, out in map(one, enumerate(ribbon)):
            sigs[name] = signature(out)
        seen = unlinked("m2.ribbonVs", sigs["m2.ribbonVs"], "m2.ribbonPs", sigs["m2.ribbonPs"])
        if not seen:
            print("the check did not see a ribbon lose TEXCOORD3: it proves nothing")
            return 1
        print("self-test, a mutated ribbon:", seen[0])

        counts = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(2, (os.cpu_count() or 4) // 2)) as pool:
            for name, kind, code, out in pool.map(one, enumerate(table.programs)):
                counts[kind] = counts.get(kind, 0) + 1
                if code:
                    bad += 1
                    print("REFUSED", name, kind, out[:900])
                else:
                    signatures[name] = signature(out)
    print("programs by path:", counts)
    print("%d programs, %d refused, %d strings unaccounted" % (len(table.programs), bad, len(missing)))
    for line in missing:
        print("UNACCOUNTED", line)
    programs = list(table.programs) + [(n, "vs" if n.endswith("Vs") else "ps", None) for n in dxbc]
    faults, vs, ps, pairs, read = check_links(programs, signatures, effects)
    print("link: %d vertex programs, %d pixel programs, %d pairs by call site, %d signature pairs read, %d faults" % (vs, ps, pairs, read, len(faults)))
    for line in faults:
        print(line)
    return 1 if bad or missing or faults else 0


if __name__ == "__main__":
    sys.exit(main())

"""Every program the client writes itself is made off the frame: no ShaderCreateHlsl in a draw without the shader pool first (ledger LR50, perf3).

  python -I pipeline/tools/shader_wait_check.py

A program made in its draw compiles there on the main thread when the cache doesn't hold it (a translator edit, a new tag, a cold folder): AtherionMapObjPS1_0 stood 745.5 ms
of a 776 ms frame. So each family waits for the pool and draws its fallback (CGxDevice::ShaderHlslWhenReady; the models' Asked and their getters; the water's ProgramReady).
Read: every ShaderCreateHlsl call in client/. Each must be one of the sites below, named with its reason: made behind a loading screen or at start, or after its own
readiness ask. A call anywhere else is a fault: route it through ShaderHlslWhenReady, or name it here with its reason. ShaderHlslWhenReady itself must ask before it makes.
The families that wait must still call ShaderHlslWhenReady. It runs itself on mutations first and stops if one goes unseen.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLIENT = os.path.join(ROOT, "client")

# (file, the program's name or the call's first argument as written): why it may make its program directly
ALLOWED = {
    ("CGxShaderHlsl.cpp", "shader"): "ShaderHlslWhenReady itself, after ShaderReadyOrAsk",
    ("M2RetailRender.cpp", "&shader, target"): "Asked: after ShaderReadyOrAsk",
    ("M2RetailRender.cpp", "&shader, GxSh_Vertex"): "VertexShader: after ShaderReadyOrAsk",
    ("M2RetailRender.cpp", "&shader, GxSh_Pixel"): "PixelShader: after ShaderReadyOrAsk",
    ("MaterialWaterRetail.cpp", "&shader, target"): "Loaded: after ProgramReady, inside it (waterProgramsWait)",
    ("MaterialWaterRetail.cpp", "&s_aboveGlint[ripples][pass]"): "the glint layer: after ProgramReady",
    ("EffectFade.cpp", "&this->m_shader"): "FFX's passes: made as the world frame is made, behind the loading screen (WorldFrame.cpp)",
    ("PassBox4.cpp", "&this->m_shaders[i]"): "FFX's passes: made as the world frame or the glue is made",
    ("PassGauss4.cpp", "&this->m_shaders[i]"): "FFX's passes: made as the world frame or the glue is made",
    ("PassGlow.cpp", "&this->m_shaders[i]"): "FFX's passes: made as the world frame or the glue is made",
    ("CSimpleRender.cpp", "&CSimpleRender::s_maskVertexShader"): "the interface's, at start (CSimpleRender::Init)",
    ("CSimpleRender.cpp", "&CSimpleRender::s_maskPixelShaders[0]"): "the interface's, at start",
    ("CSimpleRender.cpp", "&CSimpleRender::s_maskPixelShaders[1]"): "the interface's, at start",
    ("CSimpleRender.cpp", "&CSimpleRender::s_uiPixelShader"): "the interface's, at start",
    ("GxuFontMain.cpp", "&g_fontFadePixelShader"): "the fonts', at start",
    ("GxuFontMsdf.cpp", "&s_pixelShader"): "the fonts', at start (GxuFontMsdfInitialize)",
}
# the families that wait (LR50 perf3): each name must be made through ShaderHlslWhenReady
WAITING = ["AtherionTerrainVS", "AtherionTerrainPS", "AtherionTerrain335VS", "AtherionFarVS", "AtherionFarPS", "AtherionFarHandOffPS", "AtherionFarHandOffVS", "AtherionFarObjVS",
           "AtherionFarObjPS", "AtherionClutterVS", "AtherionClutterPS", "AtherionLightningThree", "AtherionShadowFadePS", "AtherionSilhouette", "AtherionSilhouetteQuad",
           "AtherionOutlineHorz", "AtherionOutlineApply", "AtherionDofDown", "AtherionDofCombine", "AtherionRefractionApply"]


def sources():
    out = {}
    for base, _, names in os.walk(CLIENT):
        if os.sep + "out" + os.sep in base + os.sep or os.sep + "bin" + os.sep in base + os.sep:
            continue
        for name in names:
            if name.endswith(".cpp"):
                path = os.path.join(base, name)
                with open(path, encoding="utf-8", errors="replace", newline="") as f:
                    out[path] = f.read().replace("\r\n", "\n")
    return out


def check(files):
    faults = []
    seen = set()
    for path, text in files.items():
        name = os.path.basename(path)
        for m in re.finditer(r"ShaderCreateHlsl\(\s*([^,]+,\s*[A-Za-z_:]+)", text):
            line = text.count("\n", 0, m.start()) + 1
            if text[text.rfind("\n", 0, m.start()) + 1:m.start()].lstrip().startswith(("void ", "//")):
                continue    # its definition, or a comment
            first = m.group(1).split(",")[0].strip()
            key = (name, first) if (name, first) in ALLOWED else (name, m.group(1).strip())
            if key not in ALLOWED:
                faults.append("%s:%d: ShaderCreateHlsl(%s, ...) outside the shader pool: route it through ShaderHlslWhenReady or name it in ALLOWED with its reason" % (os.path.relpath(path, ROOT), line, m.group(1).strip()))
            seen.add(key)
    for key in ALLOWED:
        if key not in seen:
            faults.append("ALLOWED names %s, %s, no longer in the tree: take it out" % key)
    helper = next((t for p, t in files.items() if p.endswith("CGxShaderHlsl.cpp")), "")
    body = re.search(r"CGxShader\* CGxDevice::ShaderHlslWhenReady\([^{]*\{(.*?)\n\}", helper, re.S)
    if not body or not re.search(r"ShaderReadyOrAsk\(.*?ShaderCreateHlsl\(", body.group(1), re.S) or "return nullptr" not in body.group(1):
        faults.append("CGxShaderHlsl.cpp: ShaderHlslWhenReady doesn't ask the pool before it makes the program")
    water = next((t for p, t in files.items() if p.endswith("MaterialWaterRetail.cpp")), "")
    loaded = re.search(r"bool Loaded\(CGxShader\*& shader[^{]*\{(.*?)\n\}", water, re.S)
    if not loaded or not re.search(r"ProgramReady\(.*?ShaderCreateHlsl\(", loaded.group(1), re.S):
        faults.append("MaterialWaterRetail.cpp: Loaded makes its program without ProgramReady first")
    joined = "\n".join(files.values())
    for program in WAITING:
        if not re.search(r'ShaderHlslWhenReady\([^;]*"%s"' % re.escape(program), joined, re.S):
            faults.append("%s isn't made through ShaderHlslWhenReady: its first draw would compile it on the main thread" % program)
    if not re.search(r'ShaderHlslWhenReady\(&shader, target, name,', next((t for p, t in files.items() if p.endswith("MapObjRetail.cpp")), "")):
        faults.append("MapObjRetail.cpp: the map objects' programs aren't made through ShaderHlslWhenReady")
    return faults


def main():
    files = sources()
    mapobj = next(p for p in files if p.endswith("MapObjRetail.cpp"))
    terrain = next(p for p in files if p.endswith("MapRenderChunkRetail.cpp"))
    helper = next(p for p in files if p.endswith("CGxShaderHlsl.cpp"))

    def mutate(path, a, b):
        out = dict(files)
        out[path] = files[path].replace(a, b, 1)
        return out, out[path] != files[path]

    mutations = [
        ("the map objects made in the draw", *mutate(mapobj, "return g_theGxDevicePtr->ShaderHlslWhenReady(&shader, target, name, [&] {", "g_theGxDevicePtr->ShaderCreateHlsl(&shader, target, name, \"\"); return shader; [&] {")),
        ("the ground made in the draw", *mutate(terrain, 'g_theGxDevicePtr->ShaderHlslWhenReady(&s_retailVertexShader, GxSh_Vertex, "AtherionTerrainVS"', 'g_theGxDevicePtr->ShaderCreateHlsl(&s_retailVertexShader, GxSh_Vertex, "AtherionTerrainVS"')),
        ("the helper not asking", *mutate(helper, "if (!this->ShaderReadyOrAsk(text, target == GxSh_Pixel)) {", "if (false) {")),
        ("the water's Loaded not asking", *mutate(next(p for p in files if p.endswith("MaterialWaterRetail.cpp")), "if (!shader && Switch(s_programsWait, 1) && !ProgramReady(source, target == GxSh_Pixel)) {", "if (false) {")),
        ("a new call in a draw", *mutate(terrain, "bool Shaders() {", "bool Shaders() {\n    g_theGxDevicePtr->ShaderCreateHlsl(&s_extra, GxSh_Pixel, \"Extra\", kPixelShader);")),
    ]
    unseen = 0
    for name, mutated, applied in mutations:
        if not applied:
            print("MUTATION NOT APPLIED (its text is gone from the source): %s" % name)
            unseen += 1
            continue
        faults = check(mutated)
        print("mutation %-34s %s (%d faults)" % (name, "caught" if faults else "UNSEEN", len(faults)))
        unseen += not faults
    if unseen:
        print("FAULT the check missed %d of %d mutations: it proves nothing" % (unseen, len(mutations)))
        return 1
    faults = check(files)
    print("ShaderCreateHlsl sites named: %d; families that wait: %d, plus the map objects'" % (len(ALLOWED), len(WAITING)))
    for f in faults:
        print("FAULT " + f)
    print("%s: %d faults" % ("FAIL" if faults else "PASS", len(faults)))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

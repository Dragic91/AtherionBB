"""Retail's liquid programs, as HLSL: every line of the DXBC disassembly, one to one, nothing written by hand.

  python -I pipeline/tools/retail_water_hlsl.py <folder of disassembly> <folder of further disassembly> <out.inc>

The folders hold the disassembly of shaders/{pixel,vertex}/dx_5_0/*.bls (FileDataIDs in docs/ledger/I.md): pixel_dx_5_0_procwaterabove/
procwaterabove_<n>.asm and so on. The output goes through the client's own path (CGxDevice::ShaderCreateHlsl: SM3, then ShaderTranslator), so a
register or a swizzle is never retyped. DXBC's rule is kept: an instruction reads all its sources before it writes, and each written
component takes that component of each source's swizzle.

Where a program stops being a surface and starts being retail's fog (its `ftou r?.w, cb1[8].x`, cb5, t16) the text stops: it takes the branch
retail takes with cb1[9].y set, no fog in the program, and leaves 3.3.5's fog to the caller. t6 is retail's linear depth target; here a sample
of it goes through ViewDepth, because this device's copy holds the raw depth. Both are named in docs/ledger/I.md.

pipeline/tools/retail_water_check.py proves the output: each program through the real ShaderTranslator, then the compiler.
"""
import os
import re
import sys

COMPONENTS = "xyzw"


def raw_lines(path):
    with open(path, "rb") as f:
        text = f.read().replace(b"\0", b"").decode("latin-1").replace("\r", "")
    lines = [line.strip() for line in text.split("\n")]
    start = next(i for i, line in enumerate(lines) if line.startswith(("ps_5_0", "vs_5_0")))
    return lines[start + 1:]


def clean(path):
    return [line for line in raw_lines(path) if line and not line.startswith(("dcl_", "//"))]


def split_operands(text):
    out, depth, cur = [], 0, ""
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


class Src:
    """A source operand; at(i) is the HLSL scalar for the i-th component of its swizzle."""

    def __init__(self, text):
        self.neg = text.startswith("-")
        text = text[1:] if self.neg else text
        self.abs = text.startswith("|")
        text = text.strip("|")
        self.literal = None
        if text.startswith("l("):
            values = [v.strip() for v in text[2:-1].split(",")]
            self.literal = [("1.0" if v == "0x3f800000" else repr(float(v))) for v in values]
            if len(self.literal) == 1:
                self.literal *= 4
            self.reg, self.swizzle = None, "xyzw"
        else:
            m = re.match(r"^([a-z]+\d*(?:\[\d+\])?)(?:\.([xyzw]+))?$", text)
            if not m:
                raise SystemExit("operand: " + text)
            self.reg = m.group(1)
            self.swizzle = m.group(2) or "xyzw"

    def at(self, i):
        c = self.swizzle[i] if len(self.swizzle) > 1 else self.swizzle[0]
        value = self.literal[COMPONENTS.index(c)] if self.literal else "%s.%s" % (self.reg, c)
        if self.abs:
            value = "abs(%s)" % value
        return "(-%s)" % value if self.neg else value


PER_COMPONENT = {
    "mov": lambda s, i: s[0].at(i),
    "add": lambda s, i: "%s + %s" % (s[0].at(i), s[1].at(i)),
    "mul": lambda s, i: "%s * %s" % (s[0].at(i), s[1].at(i)),
    "div": lambda s, i: "%s / %s" % (s[0].at(i), s[1].at(i)),
    "mad": lambda s, i: "%s * %s + %s" % (s[0].at(i), s[1].at(i), s[2].at(i)),
    "min": lambda s, i: "min(%s, %s)" % (s[0].at(i), s[1].at(i)),
    "max": lambda s, i: "max(%s, %s)" % (s[0].at(i), s[1].at(i)),
    "lt": lambda s, i: "(%s < %s) ? 1.0 : 0.0" % (s[0].at(i), s[1].at(i)),
    "ge": lambda s, i: "(%s >= %s) ? 1.0 : 0.0" % (s[0].at(i), s[1].at(i)),
    "ne": lambda s, i: "(%s != %s) ? 1.0 : 0.0" % (s[0].at(i), s[1].at(i)),
    "and": lambda s, i: "(%s != 0.0) ? %s : 0.0" % (s[0].at(i), s[1].at(i)),
    "movc": lambda s, i: "(%s != 0.0) ? %s : %s" % (s[0].at(i), s[1].at(i), s[2].at(i)),
    "rsq": lambda s, i: "1.0 / sqrt(%s)" % s[0].at(i),
    "sqrt": lambda s, i: "sqrt(%s)" % s[0].at(i),
    "rcp": lambda s, i: "1.0 / %s" % s[0].at(i),
    "exp": lambda s, i: "pow(2.0, %s)" % s[0].at(i),
    "log": lambda s, i: "log2(%s)" % s[0].at(i),
    "round_ni": lambda s, i: "floor(%s)" % s[0].at(i),
}


def dot(sources, n):
    return " + ".join("%s * %s" % (sources[0].at(i), sources[1].at(i)) for i in range(n))


def translate(lines):
    out = []
    for line in lines:
        m = re.match(r"^(sample_indexable\(([a-z0-9]+)\)\([^)]*\)|[a-z_0-9]+)\s*(.*)$", line)
        op, dim, rest = m.group(1), m.group(2), m.group(3)
        ops = split_operands(rest)
        if op == "ret":
            break
        if op.startswith("sample_indexable"):
            dest, coord, tex, _ = ops
            dreg, dmask = dest.split(".")
            coord = Src(coord)
            tm = re.match(r"^t(\d+)\.([xyzw]{4})$", tex)
            n, swz = tm.group(1), tm.group(2)
            uv = "float2(%s, %s)" % (coord.at(0), coord.at(1))
            if dim == "texture3d":
                out.append("    _t = tex3D(s%s, float3(%s, %s, %s)).%s;" % (n, coord.at(0), coord.at(1), coord.at(2), swz))
            elif n == "6":
                out.append("    _t = ViewDepth(%s).xxxx;" % uv)
            elif n in ("4", "8"):
                out.append("    _t = tex2Dlod(s%s, float4(%s, 0.0, 0.0)).%s;" % (n, uv, swz))
            else:
                out.append("    _t = tex2D(s%s, %s).%s;" % (n, uv, swz))
            for c in dmask:
                out.append("    %s.%s = _t.%s;" % (dreg, c, c))
            continue
        if op == "sincos":
            dest_sin, dest_cos, src = ops
            src = Src(src)
            for dest, fn in ((dest_sin, "sin"), (dest_cos, "cos")):
                if dest != "null":
                    reg, mask = dest.split(".")
                    for c in mask:
                        out.append("    %s.%s = %s(%s);" % (reg, c, fn, src.at(COMPONENTS.index(c))))
            continue
        name, sat = op, False
        if name.endswith("_sat"):
            name, sat = name[:-4], True
        dest = ops[0]
        dreg, dmask = dest.split(".")
        sources = [Src(s) for s in ops[1:]]
        if name in ("dp2", "dp3", "dp4"):
            expr = dot(sources, int(name[2]))
            expr = "saturate(%s)" % expr if sat else expr
            out.append("    _s = %s;" % expr)
            for c in dmask:
                out.append("    %s.%s = _s;" % (dreg, c))
            continue
        if name not in PER_COMPONENT:
            raise SystemExit("instruction: " + line)
        for c in dmask:
            expr = PER_COMPONENT[name](sources, COMPONENTS.index(c))
            expr = "saturate(%s)" % expr if sat else expr
            out.append("    _t.%s = %s;" % (c, expr))
        for c in dmask:
            out.append("    %s.%s = _t.%s;" % (dreg, c, c))
    return out


def surface_body(lines):
    """Up to retail's fog; then the first branch of it, no fog: `mov r?.xyz, ...; mov r?.w, ...` under if_nz."""
    cut = next(i for i, line in enumerate(lines) if re.match(r"^ftou r\d+\.w, cb1\[8\]\.x$", line))
    branch = next(i for i in range(cut, len(lines)) if lines[i].startswith("if_nz"))
    return lines[:cut] + lines[branch + 1:branch + 3]


def samplers(lines):
    found = {}
    for line in lines:
        m = re.match(r"^sample_indexable\(([a-z0-9]+)\).*\bt(\d+)\.[xyzw]{4}", line)
        if m:
            found[int(m.group(2))] = "sampler3D" if m.group(1) == "texture3d" else "sampler2D"
    return "".join("%s s%d : register(s%d);\n" % (kind, n, n) for n, kind in sorted(found.items())), found


def temporaries(lines):
    count = 1 + max([int(n) for line in lines for n in re.findall(r"\br(\d+)\.", line)] or [0])
    return ", ".join("r%d = 0" % n for n in range(count))


VIEW_DEPTH = """
float4 ViewDepth(float2 uv) {
    return float4(cb1[42].w / (tex2Dlod(s6, float4(uv, 0.0, 0.0)).r - cb1[42].z), 0.0, 0.0, 0.0);
}
"""


def pixel_surface(path, fog):
    """A surface: 3.3.5's fog last. cb1 indices 40 to 43 are ours, nothing of retail's reads them: checked here."""
    lines = surface_body(clean(path))
    used = {int(n) for line in lines for n in re.findall(r"cb1\[(\d+)\]", line)}
    assert not used & {40, 41, 42, 43}, (path, used)
    declared, found = samplers(lines)
    reg = re.match(r"^mov (r\d+)\.", lines[-1]).group(1)
    inputs = ", ".join("float4 v%d : TEXCOORD%d" % (n, n - 1) for n in range(1, 10))
    head = "float4 cb1[45] : register(c0);\n" + declared + (VIEW_DEPTH if 6 in found else "")
    body = "\n".join(translate(lines))
    return "%s\nfloat4 main(%s) : COLOR {\n    float4 %s, _t = 0;\n    float _s = 0;\n%s\n    return float4(lerp(cb1[41].rgb, %s.rgb, %s), %s.a);\n}\n" % (head, inputs, temporaries(lines), body, reg, fog, reg)


def vertex_surface(path, inputs, view_register, drop=()):
    """A liquid's vertices. The clip distance goes: retail's plane cuts only a reflection pass, which draws no liquid here."""
    raw = raw_lines(path)
    outputs = sorted({int(m.group(1)) for line in raw for m in [re.match(r"^dcl_output o(\d+)\.", line)] if m})
    clip = {int(m.group(1)) for line in raw for m in [re.match(r"^dcl_output_siv o(\d+)\.x, clip_distance", line)] if m}
    outputs = [n for n in outputs if n not in clip]
    lines = [line for line in clean(path) if not any(re.search(r"\bo%d\." % n, line) for n in clip) and not any(d in line for d in drop)]
    fields = "    float4 o0 : POSITION;\n" + "".join("    float4 o%d : TEXCOORD%d;\n" % (n, n - 1) for n in outputs)
    params = ", ".join("%s v%dIn : %s" % (kind, n, semantic) for n, kind, semantic in inputs)
    locals_ = "".join("    float4 v%d = float4(v%dIn%s);\n" % (n, n, {"float2": ", 0.0, 0.0", "float3": ", 0.0", "float4": ""}[kind]) for n, kind, semantic in inputs)
    declared = ", ".join(["o0 = 0"] + ["o%d = 0" % n for n in outputs])
    copies = " ".join(["_o.o0 = o0;"] + ["_o.o%d = o%d;" % (n, n) for n in outputs])
    # 3.3.5's fog, the engine's vsLiquidWater (Liquid::SetShaderLighting): its constants in cb1[40]; carried in the view position's w
    fog = "    o%d.w = min(pow(max(o%d.z * cb1[40].x + cb1[40].y, 0.0), cb1[40].z), 1.0);\n" % (view_register, view_register)
    return "float4 cb1[44] : register(c0);\n\nstruct Out {\n%s};\n\nOut main(%s) {\n    Out _o = (Out)0;\n%s    float4 %s, _t = 0, %s;\n    float _s = 0;\n%s\n%s    %s\n    return _o;\n}\n" % (
        fields, params, locals_, temporaries(lines), declared, "\n".join(translate(lines)), fog, copies)


def pixel_sim(path, inputs, edit=None):
    lines = clean(path)
    declared, _ = samplers(lines)
    constants = "float4 cb1[16] : register(c0);\n" if any("cb1[" in line for line in lines) else ""
    # one level, no derivatives: these targets have no mips
    body = [re.sub(r"tex2D\(s(\d+), (float2\(.*\))\)", r"tex2Dlod(s\1, float4(\2, 0.0, 0.0))", line) for line in translate(lines)]
    if edit:
        body = edit(body)
    return "%s%s\nfloat4 main(%s) : COLOR {\n    float4 %s, _t = 0, o0 = 0;\n    float _s = 0;\n%s\n    return o0;\n}\n" % (constants, declared, inputs, temporaries(lines), "\n".join(body))


def vertex_sim(path, inputs, outputs):
    lines = clean(path)
    constants = "float4 cb1[2] : register(c0);\n" if any("cb1[" in line for line in lines) else ""
    fields = "    float4 o0 : POSITION;\n" + "".join("    float4 o%d : TEXCOORD%d;\n" % (n, n - 1) for n in outputs)
    params = ", ".join("%s v%dIn : %s" % (kind, n, semantic) for n, kind, semantic in inputs)
    locals_ = "".join("    float4 v%d = float4(v%dIn%s);\n" % (n, n, {"float2": ", 0.0, 0.0", "float3": ", 0.0"}[kind]) for n, kind, semantic in inputs)
    declared = ", ".join(["o0 = 0"] + ["o%d = 0" % n for n in outputs])
    copies = " ".join(["_o.o0 = o0;"] + ["_o.o%d = o%d;" % (n, n) for n in outputs])
    return "%s\nstruct Out {\n%s};\n\nOut main(%s) {\n    Out _o = (Out)0;\n%s    float4 %s, _t = 0, %s;\n    float _s = 0;\n%s\n    %s\n    return _o;\n}\n" % (
        constants, fields, params, locals_, temporaries(lines), declared, "\n".join(translate(lines)), copies)


def string(name, text):
    # MSVC holds one literal to 16380 bytes and adjacent ones to 65535 together: cut between lines
    pieces, cur = [], ""
    for line in text.splitlines(True):
        if len(cur) + len(line) > 12000:
            pieces.append(cur)
            cur = ""
        cur += line
    pieces.append(cur)
    assert len(text) < 65000
    return "const char %s[] =\n%s;\n" % (name, "\n".join('R"HLSL(%s)HLSL"' % piece for piece in pieces))


def under_water_mod(body):
    # ffxunderwaterlow multiplies the frame by a factor. This writes the factor and blends it over the frame (GxBlend_Mod): the same product
    # with no copy of the frame. Only its sample of t0 goes, its r0.yzw = 1: the rest is its text.
    out, skip = [], 0
    for line in body:
        if "tex2Dlod(s0," in line:
            out.append("    r0.yzw = 1.0;")
            skip = 3
            continue
        if skip:
            skip -= 1
            continue
        out.append(line)
    return out


def main():
    root, more, out = sys.argv[1:4]
    procwater_inputs = [(0, "float3", "POSITION"), (1, "float4", "COLOR0"), (2, "float2", "TEXCOORD0"), (3, "float2", "TEXCOORD1")]
    magma_inputs = [(0, "float3", "POSITION"), (1, "float2", "TEXCOORD0")]
    parts = ["// Generated by pipeline/tools/retail_water_hlsl.py from retail's own programs. Do not edit: see docs/ledger/I.md.\n"]

    def add(name, text):
        parts.append(string(name, text))

    for ripple in range(3):
        add("kWaterVs%d" % ripple, vertex_surface(os.path.join(root, "vertex_dx_5_0_procwater", "procwater_%d.asm" % ripple), procwater_inputs, 1))
    # procwaterabove: maps 0, the second target's condition 0, 3 * (pass + 3 * ripples) (0x1009fdc00)
    for ripple in range(3):
        for reflection in range(3):
            n = 3 * (reflection + 3 * ripple)
            add("kWaterAbove%d%d" % (ripple, reflection), pixel_surface(os.path.join(root, "pixel_dx_5_0_procwaterabove", "procwaterabove_%d.asm" % n), "v1.w"))
    # procwaterbelow: 3 * ripples (0x1009fdc00)
    for ripple in range(3):
        add("kWaterBelow%d" % ripple, pixel_surface(os.path.join(root, "pixel_dx_5_0_procwaterbelow", "procwaterbelow_%d.asm" % (3 * ripple)), "v1.w"))
    # waterDetail 1 and 0: permutation 0 of each, no maps, no second target (0x1009fdc00)
    add("kMediumAbove", pixel_surface(os.path.join(root, "pixel_dx_5_0_mediumwater", "mediumwater_0.asm"), "v1.w"))
    add("kMediumBelow", pixel_surface(os.path.join(more, "pixel_mediumwaterbelow", "mediumwaterbelow_0.asm"), "v1.w"))
    add("kWaterLowVs", vertex_surface(os.path.join(root, "vertex_dx_5_0_water", "water_0.asm"), procwater_inputs, 2))
    add("kWaterLowPs", pixel_surface(os.path.join(root, "pixel_dx_5_0_water", "water_0.asm"), "v2.w"))
    # lava and slime: permutation 0, no maps, no second target (0x1009f8640). v2 reaches no pixel, and 3.3.5's format has no second coordinate
    add("kProcMagmaVs", vertex_surface(os.path.join(more, "vertex_procmagma", "procmagma_0.asm"), magma_inputs, 1, ("v2.xyxx",)))
    add("kProcMagmaPs", pixel_surface(os.path.join(root, "pixel_dx_5_0_procmagma", "procmagma_0.asm"), "v1.w"))
    add("kMagmaVs", vertex_surface(os.path.join(more, "vertex_magma", "magma_0.asm"), magma_inputs, 1, ("v2.xyxx",)))
    add("kMagmaPs", pixel_surface(os.path.join(root, "pixel_dx_5_0_magma", "magma_0.asm"), "v1.w"))
    # the ripple simulation; propagatedisplmap, perturbdisplmap (0x1009e8bc0)
    add("kPropagateVs", vertex_sim(os.path.join(more, "vertex_propagatedisplmap", "propagatedisplmap_0.asm"), [(0, "float3", "POSITION")], [1, 2, 3]))
    add("kPropagatePs", pixel_sim(os.path.join(more, "pixel_propagatedisplmap", "propagatedisplmap_0.asm"), "float4 v1 : TEXCOORD0, float4 v2 : TEXCOORD1, float4 v3 : TEXCOORD2"))
    add("kPerturbVs", vertex_sim(os.path.join(more, "vertex_perturbdisplmap", "perturbdisplmap_0.asm"), [(0, "float3", "POSITION"), (1, "float2", "TEXCOORD0")], [1]))
    add("kPerturbPs", pixel_sim(os.path.join(more, "pixel_perturbdisplmap", "perturbdisplmap_0.asm"), "float4 v1 : TEXCOORD0"))
    # a hull into the simulation, 0x1009ead90: qword_10439BE70 is perturbdisplmapmesh
    add("kPerturbMeshVs", vertex_sim(os.path.join(more, "vertex_perturbdisplmapmesh", "perturbdisplmapmesh_0.asm"), [(0, "float3", "POSITION")], [1]))
    add("kPerturbMeshPs", pixel_sim(os.path.join(more, "pixel_perturbdisplmapmesh", "perturbdisplmapmesh_0.asm"), "float4 v1 : TEXCOORD0"))
    # the screen under water, 0x100633a10: waterDetail under 4 is ffxunderwaterlow
    add("kUnderWaterPs", pixel_sim(os.path.join(more, "pixel_ffxunderwaterlow", "ffxunderwaterlow_0.asm"), "float4 v1 : TEXCOORD0", under_water_mod))
    with open(out, "w", newline="\n") as f:
        f.write("\n".join(parts))


if __name__ == "__main__":
    main()

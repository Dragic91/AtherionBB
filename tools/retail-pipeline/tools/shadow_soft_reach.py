"""Does shadowSoft's 32 tap kernel run wherever a shadow map's answer is read? Through the client's real path, with no client.

  python -I pipeline/tools/shadow_soft_reach.py [--source <file holding kRetailShadowHlsl>]

ShaderTranslator.cpp runs ShadowSoft at the first read of a map in a program's text and has every later read take its answer. So a map read at two places under two
branches answers 1, no shadow at all, on the path that did not hold the first read. The tool takes RetailShadow from M2RetailRender.cpp, compiles it as the game does (HLSL to SM3,
the real translator), and checks that each map's kernel sits on a path enclosing every read of its answer. Exit status 0 only if so.
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import shader_zero_fail as zf  # noqa: E402

MAIN = """
float4 main(float3 v : TEXCOORD0, float3 n : TEXCOORD1) : COLOR {
    float s = RetailShadow(v, n);
    return float4(s, s, s, 1.0);
}
"""
DUMP = r"""
#include <cstdio>
#include <string>
#include <vector>
#include <d3dcompiler.h>
#include "Engine/Source/Gx/CGxDeviceD3d11/ShaderTranslator.h"
#pragma comment(lib, "d3dcompiler.lib")
int main(int argc, char** argv) {
    std::string text; char b[65536]; size_t got; FILE* f = fopen(argv[1], "rb");
    while ((got = fread(b, 1, sizeof(b), f)) > 0) text.append(b, got);
    fclose(f);
    ID3DBlob* code = nullptr; ID3DBlob* err = nullptr;
    if (FAILED(D3DCompile(text.data(), text.size(), "program", nullptr, nullptr, "main", "ps_3_0", D3DCOMPILE_OPTIMIZATION_LEVEL1, 0, &code, &err))) { printf("SM3 failed: %s\n", err ? (const char*)err->GetBufferPointer() : ""); return 1; }
    std::string hlsl; D3d9ShaderInfo info;
    if (!D3d9ShaderToHlsl((const unsigned char*)code->GetBufferPointer(), (uint32_t)code->GetBufferSize(), hlsl, info)) { printf("refused %u\n", info.m_failOp); return 1; }
    fwrite(hlsl.data(), 1, hlsl.size(), stdout);
    return 0;
}
"""


def main():
    source = sys.argv[sys.argv.index("--source") + 1] if "--source" in sys.argv else os.path.join(ROOT, "client", "Engine", "Source", "Model2", "Retail", "M2RetailRender.cpp")
    with open(source, encoding="utf-8", errors="replace", newline="") as f:
        text = f.read().replace("\r\n", "\n")
    shadow = re.search(r'kRetailShadowHlsl\[\] = R"HLSL\((.*?)\)HLSL"', text, re.S).group(1)
    folder = tempfile.mkdtemp()
    with open(os.path.join(folder, "dump.cpp"), "w") as f:
        f.write(DUMP)
    with open(os.path.join(folder, "p.hlsl"), "w") as f:
        f.write(shadow + MAIN)
    script = os.path.join(folder, "b.bat")
    translator = os.path.join(ROOT, "client", "Engine", "Source", "Gx", "CGxDeviceD3d11", "ShaderTranslator.cpp")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O1 /I"%s" /Fe"%s" /Fo"%s\\\\" "%s" "%s" >nul\n' % (zf.vcvars(), os.path.join(ROOT, "client"), os.path.join(folder, "dump.exe"), folder, os.path.join(folder, "dump.cpp"), translator))
    subprocess.run(["cmd", "/c", script], cwd=folder, stdin=subprocess.DEVNULL)
    done = subprocess.run([os.path.join(folder, "dump.exe"), os.path.join(folder, "p.hlsl")], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise SystemExit(done.stdout)
    lines = done.stdout.splitlines()
    path = []
    next_id = 0
    kernel = {}
    reads = {}
    for line in lines:
        code = line.strip()
        m = re.search(r"gx_soft(\d+) = ShadowSoft", code)
        if m:
            kernel.setdefault(int(m.group(1)), list(path))
        m = re.search(r"\{ \w+ = gx_soft(\d+); \}", code)
        if m:
            reads.setdefault(int(m.group(1)), []).append(list(path))
        # the one-line guards close themselves; a block's braces alone change the path
        opened = code.count("{") - code.count("}")
        if opened > 0 and not code.startswith("static"):
            for _ in range(opened):
                path.append(next_id)
                next_id += 1
        elif opened < 0:
            for _ in range(-opened):
                if path:
                    path.pop()
    failures = 0
    for slot in sorted(reads):
        if slot not in kernel:
            print("FAIL s%d: read, no kernel" % slot)
            failures += 1
            continue
        lost = sum(1 for r in reads[slot] if r[:len(kernel[slot])] != kernel[slot])
        print("%s s%d: %d reads of the answer, %d outside the kernel's branch" % ("FAIL" if lost else "PASS", slot, len(reads[slot]), lost))
        failures += 1 if lost else 0
    print("slots %s" % sorted(reads))
    return 1 if failures or not reads else 0


if __name__ == "__main__":
    sys.exit(main())

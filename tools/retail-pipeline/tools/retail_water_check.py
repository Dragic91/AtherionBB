"""Every generated liquid program through the client's real shader path, with no client. Exit status 0 only if none is refused.

  python -I pipeline/tools/retail_water_check.py

Builds client/Tools/ShaderCheck/shader_check.cpp with client/Engine/Source/Gx/CGxDeviceD3d11/ShaderTranslator.cpp itself, then runs each
program of client/WoW/Source/LiquidSystem/Retail/RetailWaterPrograms.inc: HLSL to SM3, ShaderTranslator, SM5. The old water drew nothing for the want
of this: its program held a rep the translator has no case for, and the failure is silent by design (the engine's water draws instead).
Run it after regenerating the programs and after any change to ShaderTranslator.cpp.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CLIENT = os.path.join(ROOT, "client")
PROGRAMS = os.path.join(CLIENT, "WoW", "Source", "LiquidSystem", "Retail", "RetailWaterPrograms.inc")


def vcvars():
    where = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    path = subprocess.check_output([where, "-latest", "-products", "*", "-property", "installationPath"], text=True).strip()
    return os.path.join(path, "VC", "Auxiliary", "Build", "vcvars64.bat")


def build(folder):
    exe = os.path.join(folder, "shader_check.exe")
    sources = [os.path.join(CLIENT, "Tools", "ShaderCheck", "shader_check.cpp"), os.path.join(CLIENT, "Engine", "Source", "Gx", "CGxDeviceD3d11", "ShaderTranslator.cpp")]
    script = os.path.join(folder, "build.bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /O1 /I"%s" /Fe"%s" /Fo"%s\\\\" %s\n' % (vcvars(), CLIENT, exe, folder, " ".join('"%s"' % s for s in sources)))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        print(done.stdout[-3000:], done.stderr[-1000:])
        raise SystemExit("shader_check did not build")
    return exe


def main():
    text = open(PROGRAMS, encoding="utf-8").read().replace("\r\n", "\n")
    programs = []
    for m in re.finditer(r'const char (\w+)\[\] =\n(.*?\)HLSL");\n', text, re.S):
        source = "".join(re.findall(r'R"HLSL\((.*?)\)HLSL"', m.group(2), re.S))
        programs.append((m.group(1), source))
    if not programs:
        raise SystemExit("no programs found in " + PROGRAMS)
    bad = 0
    with tempfile.TemporaryDirectory() as folder:
        exe = build(folder)
        # The check must itself fail on what failed the game: a rep the translator has no case for. If this passes the check proves nothing.
        rep = os.path.join(folder, "rep.hlsl")
        with open(rep, "w", newline="\n") as f:
            f.write("float4 c : register(c0);\nfloat4 main() : COLOR {\n    float4 r = 0;\n    [loop] for (int i = 0; i < 4; i++) { r += sqrt(c + r) * c.x; }\n    return r;\n}\n")
        done = subprocess.run([exe, "ps", rep], capture_output=True, text=True)
        print("self-test, a rep:", done.stdout.strip()[:120])
        if done.returncode != 1 or "refused" not in done.stdout:
            print("the check did not refuse a rep: it proves nothing")
            return 1
        for name, source in programs:
            path = os.path.join(folder, name + ".hlsl")
            with open(path, "w", newline="\n") as f:
                f.write(source)
            kind = "vs" if name.endswith("Vs") or name.startswith("kWaterVs") else "ps"
            done = subprocess.run([exe, kind, path], capture_output=True, text=True)
            print(name, done.stdout.strip()[:700])
            bad += 1 if done.returncode else 0
    print("%d programs, %d refused" % (len(programs), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

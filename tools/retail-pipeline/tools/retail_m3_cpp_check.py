"""The client's own M3 parser (Engine/Source/Model2/Retail/M3Model.cpp) over every retail file, then over mutated copies, under AddressSanitizer (LR28).

  python tools/retail_m3_cpp_check.py [runs per model, default 4000]

Fails when: the build fails; a file parses to other counts than retail_m3_check.py's walk; a mutated run crashes, which is a read past a file's bytes; or a
copy of the source with its bounds cut still passes, which would say this check can't catch what it claims to.

Then retail's own programs draw every model on D3D's software device (WARP: no GPU, no driver), with the buffers as M3WorldRender.cpp fills them, into a float target:
each must cover pixels with no NaN, and with no normals every pixel must be NaN, with no textures black, unlit differ. Those three are how this reading could be wrong.
What it can't say: how it looks against retail, which nothing on this machine can run.
"""
import glob
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import retail_m3_check as check  # noqa: E402

TOOLS = os.path.dirname(os.path.abspath(__file__))
CLIENT = os.path.join(TOOLS, "..", "..", "client")
SOURCE = os.path.join(CLIENT, "Engine", "Source", "Model2", "Retail", "M3Model.cpp")
TEST = os.path.join(CLIENT, "Tools", "M3Check", "m3_parse_test.cpp")
STUB = os.path.join(CLIENT, "Tools", "M3Check", "stub")


def vcvars():
    where = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), "Microsoft Visual Studio", "Installer", "vswhere.exe")
    path = subprocess.check_output([where, "-latest", "-products", "*", "-property", "installationPath"], text=True).strip()
    return os.path.join(path, "VC", "Auxiliary", "Build", "vcvars64.bat")


def build(folder, source, name):
    exe = os.path.join(folder, name + ".exe")
    script = os.path.join(folder, name + ".bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /Zi /Od /fsanitize=address /I"%s" /I"%s" /Fe"%s" /Fo"%s\\\\" /Fd"%s\\\\" "%s" "%s"\n@if errorlevel 1 exit /b 1\n'
                % (vcvars(), os.path.abspath(STUB), os.path.abspath(CLIENT), exe, folder, folder, os.path.abspath(TEST), source))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        print(done.stdout[-3000:], done.stderr[-1000:])
        return None
    return exe


def asan_path():
    root = os.path.dirname(vcvars())
    found = glob.glob(os.path.join(root, "..", "..", "Tools", "MSVC", "*", "bin", "Hostx64", "x64", "clang_rt.asan_dynamic-x86_64.dll"))
    return os.path.dirname(sorted(found)[-1]) if found else None


def run(exe, *args):
    env = dict(os.environ)
    where = asan_path()
    if where:
        env["PATH"] = where + os.pathsep + env["PATH"]
    return subprocess.run([exe] + [str(a) for a in args], capture_output=True, text=True, env=env, timeout=1500)


def device(folder, data, faults):
    """m3_device_test.cpp over all of them, and its three cuts"""
    exe = os.path.join(folder, "m3dev.exe")
    script = os.path.join(folder, "dev.bat")
    with open(script, "w") as f:
        f.write('@call "%s" >nul\n@cl /nologo /EHsc /std:c++17 /Zi /O1 /I"%s" /I"%s" /Fe"%s" /Fo"%s\\\\" /Fd"%s\\\\" "%s" "%s" d3d11.lib\n@if errorlevel 1 exit /b 1\n'
                % (vcvars(), os.path.abspath(STUB), os.path.abspath(CLIENT), exe, folder, folder, os.path.join(os.path.abspath(CLIENT), "Tools", "M3Check", "m3_device_test.cpp"), os.path.abspath(SOURCE)))
    done = subprocess.run(["cmd", "/c", script], capture_output=True, text=True, cwd=folder)
    if done.returncode or not os.path.exists(exe):
        faults.append("the device test doesn't build: %s" % done.stdout[-500:])
        return

    def read(cut):
        result = subprocess.run([exe, data, "20", "1", cut] + [str(m) for m in check.MODELS], capture_output=True, text=True, timeout=600)
        if result.returncode:
            faults.append("the device test exits %d under %s: %s" % (result.returncode, cut, result.stdout[-300:]))
        rows = {}
        for line in result.stdout.splitlines():
            if " drawn=" in line:
                values = dict(re.findall(r"(\w+)=([-0-9.,]+)", line))
                rows[int(line.split()[0])] = values
        return rows

    real = read("none")
    print("device: %d models drawn by retail's programs" % len(real))
    for fid, row in sorted(real.items()):
        mean = [float(v) for v in row["mean"].split(",")]
        print(" ", fid, row)
        if int(row["covered"]) == 0 or int(row["nan"]) or int(row["inf"]) or max(mean) <= 0.0:
            faults.append("%d under retail's programs: %s" % (fid, row))
    if len(real) != len(check.MODELS) - 1:
        faults.append("%d models drew, of %d" % (len(real), len(check.MODELS) - 1))
    no_normals, no_textures, unlit = read("normals"), read("textures"), read("unlit")
    for fid, row in real.items():
        if int(no_normals[fid]["nan"]) != int(no_normals[fid]["covered"]):
            faults.append("%d: no normals and no NaN: the test can't see one" % fid)
        if float(no_textures[fid]["top"]) != 0.0:
            faults.append("%d: no textures and still a colour" % fid)
        if unlit[fid]["mean"] == row["mean"]:
            faults.append("%d: unlit reads as lit: the buffers aren't reaching the program" % fid)


def main():
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 4000
    folder = tempfile.mkdtemp(prefix="m3cpp", dir=os.environ.get("ATHERION_M3_DUMPS") or None)
    data = os.path.join(folder, "data")
    os.makedirs(data)
    faults = []
    libs = set()
    for fid in check.MODELS:
        raw = retail_cdn.read(fid)
        open(os.path.join(data, "%d.m3" % fid), "wb").write(raw)
        for magic, body, _, _ in check.chunks16(raw, check.TOP, "file"):
            if magic == b"M3SI":
                libs.update(i["library"] for i in check.instances(body))
    programs = set()
    for lib in libs:
        raw = retail_cdn.read(lib)
        open(os.path.join(data, "%d.mtl3lib" % lib), "wb").write(raw)
        for s in check.library(raw)[0].values():
            programs.update((s["vs"], s["ps"]))
    for pid in programs:
        try:
            code = check.programs(check.tafg(retail_cdn.read(pid))[b"05XD"])
        except retail_cdn.CdnError:
            continue
        with open(os.path.join(data, "%d.m3prog" % pid), "wb") as f:
            f.write(struct.pack("<I", len(code)) + b"".join(struct.pack("<I", len(c)) for c in code) + b"".join(code))
    exe = build(folder, os.path.abspath(SOURCE), "m3_real")
    if not exe:
        print("FAULT: the test doesn't build")
        return 1
    done = run(exe, data, "golden", *check.MODELS)
    print(done.stdout.strip()[:3000])
    if done.returncode:
        faults.append("golden crashed: %s" % done.stderr[-400:])
    refused = {int(l.split()[0]): l for l in done.stdout.splitlines() if " refused" in l}
    for line in done.stdout.splitlines():
        fid = int(line.split()[0])
        if " ok" in line:
            got = dict(re.findall(r"(\w+)=(\d+)", line))
            m = check.model(retail_cdn.read(fid), lambda f: check.library(retail_cdn.read(f)))
            want = {"vertices": m["mesh"]["vertices"], "geosets": len(m["mesh"]["geosets"]), "batches": len(m["mesh"]["batches"]), "materials": len(m["materials"]),
                    "levels": len(m["mesh"]["lods"]), "transforms": m["transforms"], "triangles": m["collision"][1]}
            for k, v in want.items():
                if int(got[k]) != v:
                    faults.append("%d: the client's parser says %s=%s, the walk %d" % (fid, k, got[k], v))
    if set(refused) != {5916032}:
        faults.append("refused %s, and retail refuses only 5916032" % sorted(refused))
    total = 0
    for fid in check.MODELS:
        if fid in refused:
            continue
        done = run(exe, data, "fuzz", fid, fid & 0xFFFF, runs)
        tail = done.stdout.strip().splitlines()[-1:] or [""]
        print(fid, tail[0], "exit", done.returncode)
        if done.returncode:
            faults.append("%d: a mutated file crashed the parser: %s" % (fid, (done.stderr or done.stdout)[-800:]))
        total += runs
    # The check must be able to fail: the source with its index and chunk bounds cut
    text = open(SOURCE, encoding="utf-8", newline="").read()
    cut = text.replace("if (list[k] >= level.m_vertices) {", "if (false) {").replace("if (length > size - at - 16) {", "if (false) {")
    if cut == text:
        faults.append("the mutation of the source found nothing to cut")
    else:
        mutated = os.path.join(folder, "m3_cut.cpp")
        open(mutated, "w", encoding="utf-8", newline="").write(cut)
        exe2 = build(folder, mutated, "m3_cut")
        if exe2:
            crashed = 0
            for fid in (6648661, 7879846):
                done = run(exe2, data, "fuzz", fid, 7, 600)
                # the sanitizer's own word, not any exit code: a test that can't start must not count as catching anything
                crashed += "AddressSanitizer" in done.stderr or "OUT OF RANGE" in done.stdout
            print("the source with two bounds cut: %d of 2 runs crash (must be > 0)" % crashed)
            if not crashed:
                faults.append("a parser with its bounds cut passed: this check can't fail")
        else:
            faults.append("the cut source doesn't build")
    textures = set()
    for lib in libs:
        shaders, materials = check.library(retail_cdn.read(lib))
        for s in shaders.values():
            textures.update(s["defaults"]["textures"].values())
        for m in materials.values():
            textures.update(m["block"]["textures"].values())
    for fid in check.MODELS:
        for magic, body, _, _ in check.chunks16(retail_cdn.read(fid), check.TOP, "file"):
            if magic == b"M3SI":
                for i in check.instances(body):
                    textures.update(i["block"]["textures"].values())
    for t in textures:
        if t:
            open(os.path.join(data, "%d.blp" % t), "wb").write(retail_cdn.read(t))
    device(folder, data, faults)
    shutil.rmtree(folder, ignore_errors=True)
    print("mutated runs %d; faults %d" % (total, len(faults)))
    for f in faults:
        print("FAULT", f)
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

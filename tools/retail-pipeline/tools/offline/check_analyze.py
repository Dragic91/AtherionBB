"""The newest C++ through `cl /analyze`, the compiler's own overrun and null checks: buffer overruns, reads past a table, a null used, uninitialised memory. Two processes at below normal priority."""
import collections
import concurrent.futures
import os
import re
import shutil
import subprocess

import common

# Files changed since the restructure of 11-02 (dbfd725c): the code that has never run for long. Every run analyses every file, about 160 s at two processes: a cache by the file's own date missed its headers' changes, and /analyze:only prints no include list to key one on.
BASE = "dbfd725c"
WARNINGS = {"C6011": "null pointer used", "C6385": "read past a buffer", "C6386": "write past a buffer", "C6201": "index out of a table", "C6200": "index out of a table", "C6001": "uninitialised memory used",
            "C6387": "a value that may be null passed on", "C28182": "null pointer used", "C6053": "a string call may not end its buffer", "C6054": "a string may not end", "C6031": None}
KEEP = ("C6011", "C6385", "C6386", "C6201", "C6200", "C6001", "C28182", "C6053", "C6054")
LINE = re.compile(r"^(.*?)\((\d+)(?:,\d+)?\) ?: warning (C\d+): (.*)$", re.M)
# A compile error ends a file's analysis with no warnings: silence that must never read as clean. 2026-11-03: SErr.cpp held a stray line break, stopped at C2065, and this check passed it.
ERROR = re.compile(r"^.*: (?:fatal )?error [A-Z]+\d+: .*$", re.M)
PRIORITY_BELOW = 0x00004000


def changed_files():
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AM", "-M", BASE, "HEAD", "--", "client/WoW/Source", "client/Engine/Source"], capture_output=True, text=True, cwd=common.REPO).stdout
    files = {l for l in out.split("\n") if l.endswith(".cpp") and "/lua-5.1/" not in l and "/ThirdParty/" not in l}
    # and everything of ours, what stream AE listed but could not follow: Retail/, the retail model and device code, the retail widgets, the newest world files
    for folder in (("WoW", "Source", "Retail"), ("Engine", "Source", "Model2"), ("Engine", "Source", "Frame", "Retail"), ("Engine", "Source", "Gx", "CGxDeviceD3d11"), ("WoW", "Source", "WorldClient"), ("Engine", "Source", "FrameScript", "Retail")):
        for root, _, names in os.walk(os.path.join(common.CLIENT, *folder)):
            for name in names:
                if name.endswith(".cpp"):
                    files.add(os.path.relpath(os.path.join(root, name), common.REPO).replace(os.sep, "/"))
    return sorted(files)


def flags():
    """A compile's definitions and includes, from the tree's own build.ninja, per source file."""
    ninja = os.path.join(common.CLIENT, "out", "build", "x64-Release", "build.ninja")
    if not os.path.exists(ninja):
        return None
    out = {}
    text = common.read_text(ninja)
    for m in re.finditer(r"^build [^\n:]+\.obj: CXX_COMPILER__\S+ ([^\n|]+?) \|\|[^\n]*\n((?:  [A-Z_]+ = [^\n]*\n)+)", text, re.M):
        source = m.group(1).replace("$ ", " ").replace("$:", ":")
        fields = dict(re.findall(r"^  ([A-Z_]+) = ([^\n]*)$", m.group(2), re.M))
        out[os.path.normcase(source)] = fields
    return out


def run(result, shared):
    table = flags()
    if table is None:
        result.fault("this tree has no build yet (client/out/build/x64-Release/build.ninja): not analysed")
        return
    files = changed_files()
    vcvars = common.vcvars()
    workdir = os.path.join(common.WORK, "analyze")
    os.makedirs(workdir, exist_ok=True)
    # the compiler's environment, once, from a batch file at a path with no spaces: cmd takes such a path apart
    bat = os.path.join(os.environ.get("TEMP", "C:\\Windows\\Temp"), "atherion_analyze_env.bat")
    with open(bat, "w") as f:
        f.write('@call "%s" >nul\n@set\n' % vcvars)
    env = {}
    for line in subprocess.run(["cmd", "/c", bat], capture_output=True, text=True, errors="replace").stdout.split("\n"):
        key, _, value = line.rstrip("\r").partition("=")
        if key:
            env[key] = value
    os.remove(bat)
    cl = shutil.which("cl", path=env.get("PATH") or env.get("Path"))
    head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=common.REPO).stdout.strip()

    def one(rel):
        path = os.path.join(common.REPO, rel.replace("/", os.sep))
        fields = table.get(os.path.normcase(path))
        if not fields:
            return rel, "", False
        rsp = os.path.join(workdir, re.sub(r"\W", "_", rel) + ".rsp")
        with open(rsp, "w", encoding="mbcs") as f:
            f.write("/nologo /c /analyze:only /analyze:max_paths 64 /wd4100 %s %s %s \"%s\"\n" % (fields.get("DEFINES", ""), fields.get("FLAGS", "").replace("/Zi", "").replace("/O2", "").replace("/Ob1", ""), fields.get("INCLUDES", ""), path))
        try:
            p = subprocess.run([cl, "@" + rsp], capture_output=True, text=True, errors="replace", timeout=1200, cwd=workdir, creationflags=PRIORITY_BELOW, env=env)
        except subprocess.TimeoutExpired:
            return rel, "TIMEOUT", False
        return rel, p.stdout + p.stderr, True

    # The tool must find what it looks for, or its silence means nothing.
    probe = os.path.join(workdir, "probe.cpp")
    with open(probe, "w") as f:
        f.write("int Read(int* p, bool b) { if (b) p = nullptr; return *p; }\nint Over(int i) { int a[4]; a[5] = i; return a[0]; }\n")
    seen_probe = subprocess.run([cl, "/nologo", "/c", "/analyze:only", probe], capture_output=True, text=True, errors="replace", cwd=workdir, env=env).stdout
    if "C6011" not in seen_probe or ("C6201" not in seen_probe and "C6386" not in seen_probe):
        result.fault("cl /analyze did not report its probe's null and overrun: %s" % seen_probe[:300])
    else:
        result.note("self-test: the probe's null and overrun both reported")
    broken = os.path.join(workdir, "probe_broken.cpp")
    with open(broken, "w") as f:
        f.write("int Fine() { return 0; }\n// a comment cut by a line break\nand the rest of it\n")
    seen_broken = subprocess.run([cl, "/nologo", "/c", "/analyze:only", broken], capture_output=True, text=True, errors="replace", cwd=workdir, env=env).stdout
    if not ERROR.search(seen_broken):
        result.fault("a file that can't compile did not read as a compile error: %s" % seen_broken[:300])
    else:
        result.note("self-test: a file that can't compile reads as a compile error")
    counts = collections.Counter()
    rows = []
    done = timeouts = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for rel, text, ok in pool.map(one, files):
            stopped = ERROR.search(text) if ok else None
            if stopped:
                result.fault("%s: did not compile, so not analysed: %s" % (rel, stopped.group(0)[:200]))
                continue
            if not ok and text != "TIMEOUT":
                result.fault("%s: no compile line in build.ninja, so not analysed" % rel)
                continue
            if text == "TIMEOUT":
                timeouts += 1
                result.note("  timed out: %s" % rel)
                continue
            done += ok
            for file, line, code, message in LINE.findall(text):
                if code in KEEP and (os.sep + "client" + os.sep in file or file.startswith(("Engine", "WoW"))):
                    counts[code] += 1
                    rows.append((os.path.relpath(file, common.REPO) if os.path.isabs(file) else file, int(line), code, message.strip()[:200]))
    seen = sorted(set(rows))
    report = os.path.join(common.PIPELINE, "out", "offline", "analyze.txt")
    with open(report, "w", encoding="utf-8", newline="\n") as f:
        for file, line, code, message in seen:
            f.write("%s:%d %s %s\n" % (file, line, code, message))
    result.note("%d files (changed since %s, and all of Retail/, the retail model, widget and device code, WorldClient), %d analysed at %s, %d timed out; warnings: %s; %s" % (len(files), BASE, done, head, timeouts, ", ".join("%s %d" % kv for kv in counts.most_common()) or "none", report))
    expected = set()
    path = os.path.join(common.HERE, "analyze_judged.txt")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    expected.add(line.split("\t")[0].strip())
    used = set()
    stock_nulls = 0

    def in_port(file, line):
        """Whether the warning stands in a function ported from 3.3.5 (its `// OFFSET:` tag above it): its null paths are the original's, run for years on every realm."""
        path = os.path.join(common.REPO, file) if not os.path.isabs(file) else file
        if not os.path.exists(path):
            path = os.path.join(common.CLIENT, file)
        if not os.path.exists(path):
            return False
        rows_ = common.read_text(path).split("\n")
        for i in range(min(line, len(rows_)) - 1, -1, -1):
            if re.match(r"[A-Za-z_].*\)\s*(const\s*)?\{\s*$", rows_[i]):
                return any("OFFSET:" in rows_[k] for k in range(max(0, i - 3), i))
        return False

    for file, line, code, message in seen:
        key = "%s %s" % (file.replace(os.sep, "/"), code)
        if code in ("C6011", "C28182") and in_port(file, line):
            stock_nulls += 1
            continue
        hit = next((e for e in expected if key == e), None)
        if hit:
            used.add(hit)
            continue
        if code in ("C6386", "C6385", "C6201", "C6200", "C6011", "C28182"):
            result.fault("%s:%d %s %s: %s" % (file, line, code, WARNINGS[code], message[:140]))
    result.note("%d null warnings in functions ported from 3.3.5 (an OFFSET tag above them): the original's own paths, counted, not faults" % stock_nulls)
    result.cannot("cl /analyze follows paths inside a function and a little past; a pointer freed elsewhere, as S09's writer may be, it does not see. Stock's own files outside those folders were not analysed, unless changed since %s." % BASE)

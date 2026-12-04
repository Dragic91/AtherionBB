"""Write down WarcraftXL's seams as they stand: every engine file that calls one, each call's enclosing function and kind.

  python pipeline/tools/wxl_seams_map.py <core checkout> > table

Reads core/include/wxl/seams/*.def (the table) and client/ (the calls). The build's check_seams.py proves the calls
are wired as the table declares; this writes the same facts as a page, and names what no client file calls.
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CALL = re.compile(r"wxl::seam::(\w+)::(\w+)::(Before|After|Gate)\b|wxl::seam::Listening\((\w+)\)|WXL_POINT_(\d+)\(([^)]*)")
ROW = re.compile(r"^\s*WXL_SEAM\w*\(\s*(\w+)\s*,\s*(\w+)\s*,\s*([\w:~\"]+)", re.M)
FUNC = re.compile(r"^(?:[\w:<>,\*&~ ]+?\s+[\*&]?)?([A-Za-z_][\w:~]*)\s*\([^;{}]*\)\s*(?:const\s*)?\{\s*$")


def table(core):
    rows = {}
    folder = os.path.join(core, "include", "wxl", "seams")
    for name in sorted(os.listdir(folder)):
        if name.endswith(".def"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                for domain, seam, symbol in ROW.findall(f.read()):
                    rows[(domain, seam)] = symbol
    return rows


def main():
    rows = table(sys.argv[1])
    files = subprocess.check_output(["git", "ls-files", "client/Engine", "client/WoW"], cwd=ROOT, text=True).split("\n")
    seen = set()
    out = {}
    for path in files:
        if not path.endswith((".cpp", ".h", ".hpp", ".inl")):
            continue
        with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
        func = ""
        for number, line in enumerate(lines, 1):
            m = FUNC.match(line)
            if m and not line.startswith((" ", "\t", "#", "//")):
                func = m.group(1)
            for c in CALL.finditer(line):
                if line.lstrip().startswith("//"):
                    continue
                if c.group(1):
                    key = (c.group(1), c.group(2))
                    seen.add(key)
                    out.setdefault(path, []).append((func, "%s::%s %s" % (key[0], key[1], c.group(3)), rows.get(key, "")))
                elif c.group(4):
                    out.setdefault(path, []).append((func, "listening " + c.group(4), ""))
                else:
                    out.setdefault(path, []).append((func, "point " + c.group(6).split(",")[0].strip(), ""))
    print("%d seam rows in the table, %d called, %d files call one or a point" % (len(rows), len(seen), len(out)))
    print("rows with no call:", ", ".join("%s::%s" % k for k in sorted(rows) if k not in seen) or "none")
    print()
    print("| File | Function | Call |")
    print("|---|---|---|")
    for path in sorted(out):
        short = path.replace("client/", "", 1)
        for func, call, symbol in out[path]:
            print("| `%s` | `%s` | %s |" % (short, func, call))


if __name__ == "__main__":
    main()

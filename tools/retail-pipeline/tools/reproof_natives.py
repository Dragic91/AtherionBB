"""F354: every native a Retail file registers, looked for in retail's own record of its API.

  python pipeline/tools/reproof_natives.py <usage.json> <wow-ui-source> [file ...]

usage.json: the "Usage: ..." strings of the offline macOS client 12.1.0.69933, dumped through IDA: retail's code naming its
own natives and their arguments. wow-ui-source: retail's interface 12.1.5, whose Blizzard_APIDocumentationGenerated lists
the natives by namespace, with their arguments. A name in neither is ours or 3.3.5's, and is printed for reading.
Prints per file: natives, found in the docs or the client, and those found nowhere.
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENTRY = re.compile(r'\{\s*"([A-Za-z_]\w+)"\s*,\s*&?(?:\w+::)*(?:Script_|Lua_|Stub_|[A-Z])\w*\s*[,}]')
DOC = re.compile(r'Name\s*=\s*"(\w+)",\s*\n\s*Type\s*=\s*"Function"')


def docs(folder):
    names = set()
    for path in glob.glob(os.path.join(folder, "Interface", "AddOns", "Blizzard_APIDocumentationGenerated", "*.lua")):
        with open(path, encoding="utf-8", errors="replace") as f:
            names.update(DOC.findall(f.read()))
    return names


def usage(path):
    names = set()
    with open(path, encoding="utf-8") as f:
        for line in json.load(f):
            head = line.split("=")[-1] if "=" in line else line[len("Usage:"):]
            m = re.search(r"([A-Za-z_][\w]*)\(", head)
            if m:
                names.add(m.group(1))
            m = re.search(r"Usage:\s*(?:\w+:)?([A-Za-z_]\w*)\(", line)
            if m:
                names.add(m.group(1))
    return names


def main():
    known_doc = docs(sys.argv[2])
    known_use = usage(sys.argv[1])
    files = sys.argv[3:] or subprocess.check_output(["git", "ls-files", "client/WoW/Source/Retail"], cwd=ROOT, text=True).split()
    print("retail's docs: %d natives; the client's Usage strings: %d" % (len(known_doc), len(known_use)))
    total = collections.Counter()
    everywhere = set()
    for path in files:
        if not path.endswith((".cpp", ".inc")):
            continue
        with open(os.path.join(ROOT, path), encoding="utf-8", errors="replace") as f:
            names = sorted(set(ENTRY.findall(f.read())))
        if not names:
            continue
        doc = [n for n in names if n in known_doc]
        use = [n for n in names if n in known_use and n not in known_doc]
        none = [n for n in names if n not in known_doc and n not in known_use]
        total.update(natives=len(names), docs=len(doc), usage=len(use), none=len(none))
        everywhere.update((n, path) for n in none)
        print("%s: %d natives, %d in the docs, %d in Usage only, %d in neither%s" % (
            path.replace("client/WoW/Source/Retail/", ""), len(names), len(doc), len(use), len(none),
            ": " + ", ".join(none[:30]) if none else ""))
    print(dict(total))
    if os.environ.get("REPROOF_NEITHER"):
        with open(os.environ["REPROOF_NEITHER"], "w", encoding="utf-8") as f:
            json.dump(sorted(everywhere), f)


if __name__ == "__main__":
    main()

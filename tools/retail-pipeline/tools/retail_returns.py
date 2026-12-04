"""How many values retail's interface takes from each function: every `local a, b, ... = Func(` (a global or a
C_ namespace's) in retail's Lua, the most a call site takes, with one such site.

  python tools/retail_returns.py scan     out/retail_ui/returns.json  {function: [count, "file:line"]}
  python tools/retail_returns.py check <answers.txt>
                                          compares the counts the game gave (the dev harness's returns.lua sweep:
                                          lines "function<TAB>count") with retail's; out/retail_ui/returns.md

A function the game answers with fewer values than retail's interface takes is one whose later values retail reads
as nil -- a retail wrapper is owed (GetTradePlayerItemInfo's itemID was one).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import OUT  # noqa: E402

UI = os.path.join(__import__("paths").WORKSPACE, "retail", "wow-ui-source", "Interface")
OUT_JSON = os.path.join(OUT, "retail_ui", "returns.json")
OUT_MD = os.path.join(OUT, "retail_ui", "returns.md")
OTHER_VERSIONS = {"Classic", "Vanilla", "Mists", "Cata", "TBC", "Wrath", "Mainline_Classic"}
CALL = re.compile(r"^\s*local\s+([A-Za-z_][\w]*(?:\s*,\s*[A-Za-z_][\w]*)+)\s*=\s*((?:C_\w+\.)?[A-Z]\w*)\s*\(")


def ends_statement(line, start):
    """whether the call opened at `start` (just past its parenthesis) is the statement's only value: nothing but a
    comment or `;` after its closing parenthesis (`local w, h = GetScreenWidth(), GetScreenHeight()` is two calls)"""
    depth, i = 1, start
    while i < len(line) and depth:
        c = line[i]
        if c in "\"'":
            j = line.find(c, i + 1)
            i = j if j > 0 else len(line)
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        i += 1
    rest = line[i:].strip()
    return depth == 0 and (rest == "" or rest.startswith("--") or rest == ";")


def scan():
    best = {}
    for root, dirs, files in os.walk(UI):
        # Mainline's interface and what it shares: the other game versions' folders are not loaded
        dirs[:] = [d for d in dirs if d not in OTHER_VERSIONS]
        for name in files:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(root, name)
            with open(path, encoding="utf-8", errors="replace") as f:
                for n, line in enumerate(f, 1):
                    m = CALL.match(line)
                    if not m or not ends_statement(line, m.end()):
                        continue
                    count = len(m.group(1).split(","))
                    func = m.group(2)
                    if count > best.get(func, [0])[0]:
                        best[func] = [count, "%s:%d" % (os.path.relpath(path, UI), n)]
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(best, f, indent=0, sort_keys=True)
    print("%d functions; %s" % (len(best), OUT_JSON))


def check(answers):
    best = json.load(open(OUT_JSON, encoding="utf-8"))
    got = {}
    with open(answers, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 2 and parts[1].lstrip("-").isdigit():
                got[parts[0]] = int(parts[1])
    short = sorted((f, best[f][0], c, best[f][1]) for f, c in got.items() if f in best and 0 < c < best[f][0])
    lines = ["# Functions answering fewer values than retail's interface takes", "",
             "%d functions called; %d answer fewer values than a retail call site takes." % (len(got), len(short)), "",
             "| function | retail takes | the game gives | retail's site |", "|---|---|---|---|"]
    lines += ["| %s | %d | %d | %s |" % row for row in short]
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines[2:3]))
    print(OUT_MD)


if __name__ == "__main__":
    if sys.argv[1:2] == ["scan"]:
        scan()
    elif sys.argv[1:2] == ["check"] and len(sys.argv) == 3:
        check(sys.argv[2])
    else:
        print(__doc__)

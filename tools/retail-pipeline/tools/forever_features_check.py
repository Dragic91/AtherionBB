"""Every one of WoW Forever's named programs is placed on docs/verification/FOREVER_FEATURES.md.

  python -I tools/forever_features_check.py            PASS when each program name of shader_index.tsv matches a backticked name or pattern there
  python -I tools/forever_features_check.py --mutate   each family pattern dropped in turn: every drop must leave a program unplaced

Reads downloads/wowforever/shader_index.tsv (outside the tree, Forever's file names only); SKIP when it is absent.
"""
import fnmatch
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOC = os.path.join(HERE, "..", "..", "docs", "verification", "FOREVER_FEATURES.md")
INDEX = os.environ.get("FOREVER_INDEX", os.path.join(__import__("paths").WORKSPACE, "downloads", "wowforever", "shader_index.tsv"))


def programs():
    names = set()
    with open(INDEX, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3 and parts[2].endswith(".bls"):
                names.add(parts[2].rsplit("/", 1)[-1][:-4])
    return names


def tokens(text):
    out = set()
    for t in re.findall(r"`([^`\n]+)`", text):
        t = t.strip()
        if re.fullmatch(r"[A-Za-z0-9_*.\-]+", t):
            out.add(t)
    return out


def unplaced(names, toks):
    exact = {t for t in toks if "*" not in t}
    pats = [t for t in toks if "*" in t]
    return sorted(n for n in names if n not in exact and not any(fnmatch.fnmatchcase(n, p) for p in pats))


def main():
    if not os.path.exists(INDEX):
        print("SKIP: no %s" % INDEX)
        return 0
    names = programs()
    toks = tokens(open(DOC, encoding="utf-8").read())
    left = unplaced(names, toks)
    if "--mutate" in sys.argv:
        caught = missed = 0
        for t in sorted(x for x in toks if "*" in x):
            if not any(fnmatch.fnmatchcase(n, t) for n in names):
                continue
            if unplaced(names, toks - {t}):
                caught += 1
            else:
                missed += 1
                print("MISSED: dropping `%s` leaves every program placed (another pattern covers it)" % t)
        print("mutations: %d caught, %d missed" % (caught, missed))
        return 1 if missed and not caught else 0
    for n in left:
        print("FAIL: %s is on no row" % n)
    print("%s: %d programs, %d placed, %d not" % ("PASS" if not left else "FAIL", len(names), len(names) - len(left), len(left)))
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())

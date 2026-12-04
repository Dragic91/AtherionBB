"""Every function of our client that reads a creature's name, subname, classification or type flags from its creature cache record, and
how the per-run store of 0x07A6's answers must reach it (S3 review 4, suggestion 11; MANASTORM_ASSET_INVENTORY.md "0x07A6 and the
creature cache").

0x07A6 answers, per creature entry and only inside a run instance, the run's name, subname, classification and type flags. Our client
keeps a creature's query reply in g_creatureDBCache (CreatureStats_C: m_name[4] / GetName, m_subName, m_rank, m_typeFlags;
Object/CreatureStats.h) and writes it to creaturecache.wdb at exit, so the run's answers live in a store of their own and are read where
these four fields are read. A function reads them through one of three paths:

  the unit's record   CGUnit_C::m_creatureCacheEntry (Unit_C.h:268), set where the unit takes its record (Unit_C.cpp:576's
                      CreatureQueryCallback, :10516): the store reaches every such reader by handing the unit the run's copy there
  a record by entry   g_creatureDBCache.GetRecord(entry, ...) at the reader itself: the store must be asked at that call
  passed in           a record the caller hands over (a parameter, a member such as CGCharacterModelBase::m_creatureStats): reached
                      through whichever path filled it

  python -I pipeline/tools/manastorm_unit_readers.py            writes docs/manastorm/data/client_unit_readers.tsv
  python -I pipeline/tools/manastorm_unit_readers.py --check    fails on a reader the committed table lacks, or a row the source no
                                                                longer has
  python -I pipeline/tools/manastorm_unit_readers.py --check --mutate   the same with one committed row dropped (must fail)
"""
import argparse
import collections
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402
from manastorm_range_readers import enclosing  # noqa: E402

REPO = os.path.dirname(paths.ROOT)
SRC = os.path.join(REPO, "client", "WoW", "Source")
DATA = os.path.join(REPO, "docs", "manastorm", "data")
OUT = os.path.join(DATA, "client_unit_readers.tsv")

FIELDS = (("name", r"m_name\b|GetName\("), ("subname", r"m_subName\b"), ("classification", r"m_rank\b"), ("type flags", r"m_typeFlags\b"))
READ = re.compile(r"([A-Za-z_][\w]*(?:(?:->|\.)[A-Za-z_]\w*)*)->(%s)" % "|".join(p for _, p in FIELDS))
DECL = re.compile(r"\bCreatureStats(?:_C)?\s*\*\s*(\w+)")
MEMBERS = {"m_creatureCacheEntry": "the unit's record", "m_creatureStats": "passed in"}


def field_of(token):
    for name, pat in FIELDS:
        if re.fullmatch(pat.replace(r"\(", r"\(?"), token) or re.match(pat, token):
            return name
    return token


def path_of(expr, lines, i, start):
    """The path of the record an expression names, read back to the function's first line."""
    last = expr.split("->")[-1].split(".")[-1]
    if last in MEMBERS:
        return MEMBERS[last]
    var = expr
    for j in range(i, start - 1, -1):
        l = lines[j]
        m = re.search(r"\b%s\s*=\s*([^;]+)" % re.escape(var), l)
        if m and (j < i or "->" not in l[:m.start()]):
            src = m.group(1)
            if "m_creatureCacheEntry" in src:
                return "the unit's record"
            if "g_creatureDBCache.GetRecord" in src or "StatsOf(" in src:
                return "a record by entry"
            if src.strip() in ("nullptr", "NULL", "0"):
                continue
            return "passed in"
    return "passed in"


def scan():
    rows = collections.OrderedDict()
    for root, _, names in os.walk(SRC):
        for n in sorted(names):
            if not n.endswith(".cpp"):
                continue
            path = os.path.join(root, n)
            rel = os.path.relpath(path, REPO).replace(os.sep, "/")
            lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
            if rel.endswith("Object/CreatureStats.cpp"):
                continue   # the record's own code (pack, unpack, free)
            for i, l in enumerate(lines):
                if l.lstrip().startswith("//"):
                    continue
                for m in READ.finditer(l):
                    expr, token = m.group(1), m.group(2)
                    name, at, off = enclosing(lines, i)
                    start = max(at - 1, 0)
                    body = "\n".join(lines[start:i + 1])
                    last = expr.split("->")[-1].split(".")[-1]
                    # only a creature record: a member of ours, a variable declared CreatureStats in this function or its signature,
                    # or GetRecord's result read in place
                    declared = {d for d in DECL.findall(body)}
                    if last not in MEMBERS and expr not in declared and "g_creatureDBCache.GetRecord" not in expr:
                        continue
                    key = (name, rel)
                    r = rows.setdefault(key, {"function": name, "offset": off, "defined_at": "%s:%d" % (rel, at), "fields": set(),
                                              "paths": set(), "sites": []})
                    r["fields"].add(field_of(token))
                    r["paths"].add(path_of(expr, lines, i, start))
                    if str(i + 1) not in r["sites"]:
                        r["sites"].append(str(i + 1))
    out = []
    for (name, rel), r in rows.items():
        p = r["paths"]
        if "a record by entry" in p:
            verdict = "yes, here: ask the store at this GetRecord call"
        elif p == {"the unit's record"}:
            verdict = "through the unit's record (the store hands the unit the run's copy where it takes its record)"
        else:
            verdict = "through its caller (the record is passed in)"
        out.append({"function": r["function"], "offset": r["offset"], "defined_at": r["defined_at"], "lines": ",".join(r["sites"]),
                    "fields": "; ".join(sorted(r["fields"])), "path": "; ".join(sorted(p)), "store_must_reach": verdict})
    out.sort(key=lambda r: (0 if r["store_must_reach"].startswith("yes") else 1 if "unit's record" in r["store_must_reach"] else 2,
                            r["defined_at"]))
    return out


COLS = ["function", "offset", "defined_at", "lines", "fields", "path", "store_must_reach"]


def render(rows):
    return "\t".join(COLS) + "\n" + "".join("\t".join(r[c] for c in COLS) + "\n" for r in rows)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mutate", action="store_true")
    a = ap.parse_args()
    rows = scan()
    c = collections.Counter(r["store_must_reach"].split(":")[0].split(" (")[0] for r in rows)
    f = collections.Counter(x for r in rows for x in r["fields"].split("; "))
    print("functions %d: %s; fields read: %s" % (len(rows), dict(c), dict(f)))
    if not a.check:
        open(OUT, "w", encoding="utf-8", newline="\n").write(render(rows))
        return 0
    have = open(OUT, encoding="utf-8", newline="").read().replace("\r\n", "\n").split("\n")
    if a.mutate:
        victim = next(l for l in have[1:] if l)
        have = [l for l in have if l != victim]
        print("MUTATION: the row of %s dropped from the committed table" % victim.split("\t")[0])
    now = render(rows).split("\n")
    key = lambda l: tuple(l.split("\t")[:3])
    hk, nk = {key(l) for l in have if l}, {key(l) for l in now if l}
    faults = ["a reader the committed table lacks: %s" % " ".join(k) for k in sorted(nk - hk)] + \
             ["a committed row the source no longer has: %s" % " ".join(k) for k in sorted(hk - nk)]
    if not faults and have != now:
        faults.append("rows differ in their lines, fields or paths: regenerate and review")
    for x in faults:
        print("FAULT " + x)
    print("the committed client_unit_readers.tsv equals the source" if not faults else "faults %d" % len(faults))
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())

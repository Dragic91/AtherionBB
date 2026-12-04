"""Textures a shipped model names and no archive holds, retail's own bytes at the path asked for: offline_check.py's texture walk gives the list, this fills it.

  python -I pipeline/tools/offline_check.py --only textures
  python -I pipeline/tools/texture_gaps.py list                what it would take and from where
  python -I pipeline/tools/texture_gaps.py pack <archive>      fetch them and write the archive

Project Reforged's models and our retail packs name files they do not carry: its warlock portal and altar, a doodad's glow, an item's section. Each draws as the
solid default. A name finds its file by retail's listfile: the path itself; FileData\\<id>.blp; a trailing _<id> of Reforged's naming; a doubled .blp.blp (Reforged's own slip) by
the file it means; else its base name, when retail has that name once. What finds nothing stays on the list, named.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))

import common  # noqa: E402
import retail_cdn  # noqa: E402
import storm  # noqa: E402

FAULT = re.compile(r"^FAULT  [\w ]+: (\S.*?) \(not in the chain\), named by (?:ours|reforged) ")
BSL = common.BSL


def wanted():
    path = os.path.join(common.PIPELINE, "out", "offline", "textures.txt")
    names = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = FAULT.match(line)
            if m and m.group(1).endswith(".blp"):
                names.append(m.group(1))
    return sorted(set(names))


def listfile():
    exact, base = {}, {}
    with open(os.path.join(common.WORKSPACE, "retail", "community-listfile.csv"), encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, name = line.rstrip("\n").partition(";")
            name = name.lower()
            if name.endswith(".blp"):
                exact[name] = int(fdid)
                base.setdefault(name.rsplit("/", 1)[-1], []).append(int(fdid))
    return exact, base


def resolve(name, exact, base, chain):
    """(fdid, how) or (None, why)"""
    low = name.lower().replace(BSL, "/")
    m = re.match(r"filedata/(\d+)\.blp$", low)
    if m:
        return int(m.group(1)), "its id"
    if low in exact:
        return exact[low], "the same path"
    if low.endswith(".blp.blp"):
        stem = low[:-4]
        if stem in exact:
            return exact[stem], "the path it means"
    m = re.search(r"_(\d{6,8})\.blp$", low)
    if m:
        return int(m.group(1)), "the id in its name"
    hits = base.get(low.rsplit("/", 1)[-1], [])
    if len(hits) == 1:
        return hits[0], "its base name, once in retail"
    if hits:
        return min(hits), "its base name, %d in retail, the first" % len(hits)
    return None, "in no retail listfile"


def main():
    args = sys.argv[1:]
    exact, base = listfile()
    chain = common.Chain()
    plan = {}
    left = []
    for name in wanted():
        if chain.has(name):
            continue
        # a doubled extension: the file the chain holds under the name meant is enough
        fdid, how = resolve(name, exact, base, chain)
        if fdid is None:
            left.append((name, how))
        else:
            plan[name] = (fdid, how)
    for name, (fdid, how) in sorted(plan.items()):
        print("%-90s %9d  %s" % (name, fdid, how))
    for name, why in left:
        print("%-90s %9s  %s" % (name, "-", why))
    print("%d to take, %d found nowhere" % (len(plan), len(left)))
    if args[:1] != ["pack"]:
        return 0
    ids = sorted({v[0] for v in plan.values()})
    missing = [i for i in ids if not os.path.exists(retail_cdn.path(i))]
    if missing:
        import retail_tact
        retail_tact.fetch(missing)
    files = []
    bad = []
    for name, (fdid, how) in sorted(plan.items()):
        path = retail_cdn.path(fdid)
        data = None
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
        if not data or data[:4] != b"BLP2":
            bad.append((name, fdid))
            continue
        files.append((name, data))
    for name, fdid in bad:
        print("no BLP2 from the CDN:", name, fdid)
    storm.write_archive(args[1], files)
    print("%s: %d textures, %d not fetched" % (args[1], len(files), len(bad)))
    return 1 if bad or left else 0


if __name__ == "__main__":
    sys.exit(main())

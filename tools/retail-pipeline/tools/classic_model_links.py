"""Bronzebeard (D-046, phase 4): retail's per-race models for the realm's item displays retail has no item of.

  python tools/classic_model_links.py [--pack <archive>]

A display no retail item names (classic_content_links.py leaves 55,158 such, Ascension's own art) is drawn as 3.3.5
draws it: its section textures into the body's skin, its models from the 3.3.5 files. A 3.3.5 helm is one file per
race (<ModelName>_<race prefix><sex>.m2), so a body 3.3.5 never had (a Vulpera, a Skyborne) wears another race's
helm. Retail kept the classic helms and shoulders under their names and made each for every race: when a display's
3.3.5 model name is one of retail's files (the community listfile, item/objectcomponents/head|shoulder/...), the
display takes that file's ModelResourcesID, and the client picks the body's own file of it (ItemDisplays.cpp
PickFile, as for retail's displays) while keeping the display's 3.3.5 texture: retail's per-race models of a classic
helm share its texture layout.

Writes work/classic_model_links.json and, with --pack, DBFilesClient\\Atherion\\ItemModelLinkClassic.dbc
(u32 display, u32 k, u32 ModelResourcesID) into <archive>.
"""
import collections
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_db2  # noqa: E402
import retail_items  # noqa: E402
from paths import WORK, WORKSPACE  # noqa: E402

LISTFILE = os.path.join(WORKSPACE, "retail", "community-listfile.csv")
CONTENT = os.path.join(WORK, "retail_items_classic_content.json")
OUT = os.path.join(WORK, "classic_model_links.json")
HEAD, SHOULDER = (1,), (3,)
RACE_SUFFIX = re.compile(r"_(hu|or|dw|ni|sc|ta|gn|tr|go|be|dr|wo|pa|nb|hm|ve|lf|zt|kt|di|vu|mo|me|dh|ea|ha|fo|ns|nr|bk|vr|tu|it|ft|ts|sk|fe|bl|ske)[mf]$")


def listfile_items():
    """{(folder, stem): [fdid]} of item/objectcomponents/{head,shoulder}/*.m2, the race suffix taken off helms."""
    out = collections.defaultdict(list)
    with open(LISTFILE, encoding="utf-8", errors="replace") as f:
        for line in f:
            fdid, _, path = line.rstrip("\n").partition(";")
            p = path.lower()
            if not p.endswith(".m2") or not p.startswith("item/objectcomponents/"):
                continue
            folder, _, name = p[len("item/objectcomponents/"):].partition("/")
            stem = name.split("/")[-1][:-3]
            if folder == "head":
                stem = RACE_SUFFIX.sub("", stem)
            if folder in ("head", "shoulder") and "/" not in name:
                out[(folder, stem)].append(int(fdid))
            # any folder (collections, ...) by its bare name, races taken off: the last resort
            out[("any", RACE_SUFFIX.sub("", stem))].append(int(fdid))
    return out


HASH_SUFFIX = re.compile(r"(__[0-9a-z]+)+$")


def model_stem(name):
    """A model name as retail's listfile names it: no folder (EclipseBB/), no extension, no hash suffixes
    (Ascension's and the Eclipse port's __sb5b349, __cd80b879), no race and sex part (a race's copy, _bef)."""
    name = name.strip().lower().replace("\\", "/").split("/")[-1]
    for ext in (".mdx", ".mdl", ".m2"):
        if name.endswith(ext):
            name = name[:-len(ext)]
            break
    name = HASH_SUFFIX.sub("", name)
    return RACE_SUFFIX.sub("", name)


def main():
    with open(CONTENT, encoding="utf-8") as f:
        content = json.load(f)
    data = bytes.fromhex(content["tables"]["ItemDisplayLinkClassic"])
    count = struct.unpack_from("<I", data, 4)[0]
    linked = {struct.unpack_from("<2I", data, 20 + 8 * k)[0] for k in range(count)}

    displays = retail_items.game_table("ItemDisplayInfo")
    items = retail_items.game_table("Item")
    slot_of = {}
    for item_id, i in items.index().items():
        display, inventory_type = items.u32(i, 5), items.u32(i, 6)
        if display and display not in linked and inventory_type in HEAD + SHOULDER:
            slot_of.setdefault(display, "head" if inventory_type in HEAD else "shoulder")

    files = listfile_items()
    tables = retail_db2.Tables()
    resource_of = {r["FileDataID"]: r["ModelResourcesID"] for r in tables["ModelFileData"]}

    index = displays.index()
    rows, stats, missing = [], collections.Counter(), collections.Counter()
    for display, slot in sorted(slot_of.items()):
        i = index.get(display)
        if i is None:
            stats[slot + " no 3.3.5 row"] += 1
            continue
        names = [displays.str(i, 1), displays.str(i, 2)]
        if not any(names):
            stats[slot + " texture only"] += 1
            continue
        for k, name in enumerate(names):
            if not name:
                continue
            stem = model_stem(name)
            if slot == "shoulder":
                stem_files = files.get(("shoulder", stem)) or files.get(("shoulder", ("l" if k == 0 else "r") + stem))
            else:
                stem_files = files.get(("head", stem))
            stem_files = stem_files or files.get(("any", stem))
            resources = collections.Counter(resource_of[f] for f in stem_files or () if f in resource_of)
            if resources:
                rows.append((display, k, resources.most_common(1)[0][0]))
                stats[slot + " linked by model name"] += 1
            else:
                stats[slot + " no retail model (3.3.5 fallback chain)"] += 1
                missing[stem] += 1

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"rows": rows, "stats": stats, "unmatched_stems": missing.most_common()}, f)
    for k, v in sorted(stats.items()):
        print("%-48s %6d" % (k, v))
    print("unmatched model stems: %d (top: %s)" % (len(missing), missing.most_common(8)))

    if "--pack" in sys.argv:
        import storm
        from dbc import build
        archive = sys.argv[sys.argv.index("--pack") + 1]
        table = build(12, [struct.pack("<3I", d, k, r) for d, k, r in rows])
        import retail_files
        closure = retail_files.Closure()
        by_resource = collections.defaultdict(list)
        for r in tables["ModelFileData"]:
            by_resource[r["ModelResourcesID"]].append(r["FileDataID"])
        for resource in sorted({r for _, _, r in rows}):
            for fdid in by_resource.get(resource, ()):
                closure.add(fdid, "m2")
        failed = closure.fetch()
        packed = [(retail_files.name(f, e), open(retail_files.source(f, e), "rb").read())
                  for f, e in sorted(closure.files.items()) if retail_files.source(f, e)]
        print("model files: %d (%d failed)" % (len(packed), len(failed)))
        storm.write_archive(archive, packed + [("DBFilesClient\\Atherion\\ItemModelLinkClassic.dbc", table)])
        print("%s: %d rows" % (archive, len(rows)))


if __name__ == "__main__":
    main()

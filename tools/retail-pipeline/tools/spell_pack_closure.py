"""Every file a visual table can make the client load, against every archive: what's missing fails. Docs: docs/ledger/LR46.md.

  python -I pipeline/tools/spell_pack_closure.py [<tables.MPQ>] [--pack <MPQ> ...] [--write <MPQ>] [--mutate]

The table is the tables pack given (DBFilesClient\\Atherion\\RetailSpellVisual.dbc and RetailCastVisual.dbc), else the game's own. Its visuals: every spell's pair, every cast row a
chooser may take (CastVisual.cpp), each with the visuals a viewer may swap to (SpellVisual.HostileSpellVisualID, CasterSpellVisualID). Each visual's files by retail_mounts.Visuals
(its events' kits: attached models, sounds, chains, trails, area models, dissolves; its anim sound; its targeting kit), its missiles' models and sounds, then each model's closure
(skins, textures, .anim, skeletons, bones, physics: retail_files.Closure). A file is held when the game's archive chain or a --pack has it. Exit 1 on any missing, 2 on a table
of no rows. --write puts the missing files the CDN can give into one archive. --mutate drops the chain's last archive that holds a reached model, and must then fail.
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "offline"))
import common  # noqa: E402

B = chr(92)
TABLE = "DBFilesClient" + B + "Atherion" + B + "RetailSpellVisual.dbc"
CAST = "DBFilesClient" + B + "Atherion" + B + "RetailCastVisual.dbc"


def table_visuals(read):
    from dbc import Dbc
    out = set()
    data = read(TABLE)
    if data:
        t = Dbc(data)
        out |= {t.u32(i, 1) for i in range(t.count)}
    data = read(CAST)
    if data:
        t = Dbc(data)
        out |= {t.u32(i, 1) for i in range(t.count)}
    out.discard(0)
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("tables", nargs="?")
    parser.add_argument("--pack", action="append", default=[])
    parser.add_argument("--write")
    parser.add_argument("--mutate", action="store_true")
    args = parser.parse_args()
    import storm
    import retail_files
    from retail_db2 import Tables
    from retail_mounts import Visuals
    shared = common.Shared(None)
    chain = shared.chain
    tables = storm.Archive(args.tables) if args.tables else None
    packs = [storm.Archive(p) for p in args.pack]

    def read(name):
        if tables:
            return tables.read(name)
        return chain.read(name)

    visuals_wanted = table_visuals(read)
    if not visuals_wanted:
        print("no rows in the table: no closure")
        return 2
    t = Tables()
    v = Visuals(t)
    for x in list(visuals_wanted):
        record = t["SpellVisual"].get(x)
        if record:
            visuals_wanted |= {y for y in (record["HostileSpellVisualID"], record["CasterSpellVisualID"]) if y}
    want = {}
    for x in visuals_wanted:
        v.visual_files(x, want)
        record = t["SpellVisual"].get(x)
        if record and record["SpellVisualMissileSetID"]:
            for m in v.missiles.get(record["SpellVisualMissileSetID"], []):
                name = t["SpellVisualEffectName"].get(m["SpellVisualEffectNameID"])
                if name and name["ModelFileDataID"]:
                    want[name["ModelFileDataID"]] = "m2"
                if m["SoundEntriesID"]:
                    v.sound_files(m["SoundEntriesID"], want)
    closure = retail_files.Closure()
    for fdid, ext in want.items():
        closure.add(int(fdid), ext)
    failed = closure.fetch() or {}
    skip = None
    if args.mutate:
        # the archive that holds the most reached models, as if it were not deployed
        counts = {}
        for fdid, ext in closure.files.items():
            if ext == "m2":
                where = chain.where().get(retail_files.name(fdid, ext).lower()) if hasattr(chain, "where") else None
                if where is not None:
                    counts[where] = counts.get(where, 0) + 1
        skip = max(counts, key=counts.get) if counts else None
        print("mutate: without archive %s" % skip)

    def held(name):
        if any(p.has(name) for p in packs):
            return True
        if skip is not None and chain.where().get(name.lower()) == skip:
            return False
        return chain.has(name)

    missing = sorted((fdid, ext) for fdid, ext in closure.files.items() if not held(retail_files.name(fdid, ext)))
    by_ext = {}
    for _, ext in missing:
        by_ext[ext] = by_ext.get(ext, 0) + 1
    print("visuals %d, files %d (models %d), missing %d %s, CDN failed %d" % (len(visuals_wanted), len(closure.files), sum(1 for e in closure.files.values() if e == "m2"),
                                                                         len(missing), by_ext, len(failed)))
    for fdid, ext in missing[:40]:
        print("  missing", retail_files.name(fdid, ext))
    if args.write and missing:
        out = []
        for fdid, ext in missing:
            src = retail_files.source(fdid, ext)
            if src:
                with open(src, "rb") as f:
                    out.append((retail_files.name(fdid, ext), f.read()))
        storm.write_archive(args.write, out)
        print("%s: %d files, %.1f MiB; %d not given by the CDN" % (args.write, len(out), sum(len(d) for _, d in out) / 1048576.0, len(missing) - len(out)))
    shared.close()
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())

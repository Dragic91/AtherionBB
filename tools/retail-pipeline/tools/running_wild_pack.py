"""Bronzebeard (D-046): retail Running Wild's visual files for the client (coa64 Retail/Bodies/RunningWild.cpp).

  python tools/running_wild_pack.py <archive.MPQ>

SpellVisual 189985 (retail spell 87840): the mount-morph puff (SpellVisualEffectName 1185, FileDataID 1381636) with its
skin and textures, and the files of sound kits 366692, 366693 (the drop) and 366695 (the puff). The kits become 3.3.5
SoundEntries rows in the client's appendix (DBFilesClient\\Atherion\\SoundEntries.dbc), ids just past the client's highest,
so the client plays them where the unit stands (SI2::PlaySoundKit), with retail's volume and distances.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gear_sweep  # noqa: E402
import retail_db2  # noqa: E402
import retail_files  # noqa: E402

PUFF = 1381636
KITS = (366692, 366693, 366695)
FIRST_ID = 414387  # the client's SoundEntries end at 414386 (checked below)


def sound_entries(rows):
    """3.3.5 SoundEntries.dbc: ID, SoundType, Name, File[10], Freq[10], DirectoryBase, Volume, Flags, MinDistance,
    DistanceCutoff, EAXDef, SoundEntriesAdvancedID (30 fields)."""
    strings = bytearray(b"\0")

    def string(text):
        if not text:
            return 0
        at = len(strings)
        strings.extend(text.encode("utf-8") + b"\0")
        return at

    records = bytearray()
    for rid, name, files, volume, min_distance, cutoff in rows:
        names = [string(f) for f in files[:10]] + [0] * (10 - min(len(files), 10))
        freq = [1] * min(len(files), 10) + [0] * (10 - min(len(files), 10))
        records += struct.pack("<3I", rid, 1, string(name))
        records += struct.pack("<10I", *names) + struct.pack("<10I", *freq)
        records += struct.pack("<If", string("FileData"), volume)
        records += struct.pack("<Iff2I", 0, min_distance, cutoff, 0, 0)
    return struct.pack("<4s4I", b"WDBC", len(rows), 30, 120, len(strings)) + bytes(records) + bytes(strings)


def main():
    archive = sys.argv[1]
    files = gear_sweep.Files()
    client = files.read("DBFilesClient\\SoundEntries.dbc")
    n, _, size, _ = struct.unpack_from("<4I", client, 4)
    highest = max(struct.unpack_from("<I", client, 20 + i * size)[0] for i in range(n))
    assert highest < FIRST_ID, "the client's SoundEntries reach %d" % highest
    t = retail_db2.Tables()
    kits = {r["ID"]: r for r in t["SoundKit"] if r["ID"] in KITS}
    entries = {}
    for r in t["SoundKitEntry"]:
        if r["SoundKitID"] in KITS:
            entries.setdefault(r["SoundKitID"], []).append(r["FileDataID"])
    closure = retail_files.Closure()
    closure.add(PUFF, "m2")
    rows = []
    for k, kit in enumerate(KITS):
        for fdid in entries[kit]:
            closure.add(fdid, "ogg")
        rows.append((FIRST_ID + k, "Running Wild %d" % kit, ["%d.ogg" % f for f in entries[kit]],
                     kits[kit]["VolumeFloat"], kits[kit]["MinDistance"], kits[kit]["DistanceCutoff"]))
    failed = closure.fetch()
    assert not failed, failed
    out = [(retail_files.name(fdid, ext), open(retail_files.source(fdid, ext), "rb").read()) for fdid, ext in sorted(closure.files.items())]
    out.append(("DBFilesClient\\Atherion\\SoundEntries.dbc", sound_entries(rows)))
    import storm
    storm.write_archive(archive, out)
    print("%s: %d files; SoundEntries %s" % (archive, len(out), ", ".join("%d = kit %d (%d files)" % (r[0], KITS[i], len(r[2])) for i, r in enumerate(rows))))


if __name__ == "__main__":
    main()

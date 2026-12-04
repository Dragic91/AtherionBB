"""Every Manastorm file our client must load, held to what our engine accepts (section 9: a file it cannot load is an engine fault for main,
never a reason to swap the asset). Reads docs/manastorm/data/assets_files.tsv (own rows) and each file's header from the CoA client.

  python -I pipeline/tools/manastorm_formats_scan.py      writes docs/manastorm/data/assets_engine_faults.tsv; exit 1 if a file would be refused

What our engine accepts, read from our source:
  BLP   BLP2 with format version 1 (client/Engine/Source/BLPFile/blp.cpp:97); colour encodings palette, DXT and raw decode, JPEG does not
        ("JPEG decompresion not enabled", blp.cpp:895)
  M2    MD20 at version 0x108 exactly (client/Engine/Source/Model2/M2Shared.cpp:1974), or MD21 through M2Retail (our retail loader)
  WMO / ADT / WDT   no reader checks the MVER value: CMap::Load reads it into CMap::version and never compares it
        (client/WoW/Source/WorldClient/Map.cpp:3213); CMapArea::ProcessIffChunks steps over the first chunk by its size (MapArea.cpp:344);
        CMapObj::Load takes MOHD at byte 12, so it needs MVER first with a 4-byte payload, and reads a root whose next chunk is not MOTX
        as a retail file (MapObjRead.cpp:67-75). This scan holds a WMO root to exactly that, and every file to MVER first.
  ADT   CMapArea::ProcessIffChunks (MapArea.cpp:342) takes MHDR right after MVER and follows its offsets, from MHDR's data, to MCIN, MTEX,
        MMDX, MMID, MWMO, MWID, MDDF, MODF (MFBO with flag 1, MH2O and MTXF when set) with no check of what it finds; MCIN's 256 cells name
        each MCNK by its file offset. AzerothCore's map_extractor holds the same file to MVER 18, MHDR, MCIN and every MCNK's token
        (src/tools/map_extractor/loadlib.cpp:65, adt.cpp:79-140). So an ADT passes when MVER is 4 bytes of version 18, MHDR sits at byte 12,
        every offset MHDR sets lands on its chunk's token, and every MCIN cell on an MCNK.
  WDT   MVER, then MPHD at byte 12, then MAIN (map_extractor/wdt.cpp:57-68; our CMap::Load reads the same order).
"""
import csv
import collections
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import manastorm_chain as mc  # noqa: E402
import paths  # noqa: E402

DATA = os.path.join(os.path.dirname(paths.ROOT), "docs", "manastorm", "data")


MHDR_FIELDS = (("MCIN", 1), ("MTEX", 2), ("MMDX", 3), ("MMID", 4), ("MWMO", 5), ("MWID", 6), ("MDDF", 7), ("MODF", 8), ("MFBO", 9),
               ("MH2O", 10), ("MTXF", 11))


def adt_verdict(data):
    """What our CMapArea::ProcessIffChunks and AzerothCore's map_extractor read of a 3.3.5 ADT, checked."""
    size, v = struct.unpack_from("<II", data, 4)
    if size != 4 or v != 18:
        return "REFUSED", "MVER %d bytes, version %d (map_extractor takes 18; our reader steps over 4)" % (size, v)
    if data[12:16][::-1] != b"MHDR":
        return "REFUSED", "no MHDR at byte 12 (%r): a split or retail tile, our 3.3.5 reader and map_extractor need MHDR" % data[12:16]
    base = 20
    hdr = struct.unpack_from("<12I", data, base)
    flags = hdr[0]
    for tok, i in MHDR_FIELDS:
        off = hdr[i]
        if not off:
            if tok in ("MCIN", "MTEX", "MMDX", "MMID", "MWMO", "MWID", "MDDF", "MODF"):
                return "REFUSED", "MHDR leaves %s unset: our reader follows it unconditionally (MapArea.cpp:348-355)" % tok
            continue
        if tok == "MFBO" and not flags & 1:
            continue
        at = base + off
        if at + 8 > len(data) or data[at:at + 4][::-1].decode("latin-1") != tok:
            return "REFUSED", "MHDR's %s offset 0x%x does not land on %s" % (tok, off, tok)
    mcin = base + hdr[1] + 8
    for c in range(256):
        off, sz = struct.unpack_from("<II", data, mcin + 16 * c)
        if off + 8 > len(data) or data[off:off + 4][::-1] != b"MCNK":
            return "REFUSED", "MCIN cell %d (offset 0x%x) does not land on an MCNK" % (c, off)
    return "ok", "ADT 18 MHDR MCIN 256"


def wdt_verdict(data):
    size, v = struct.unpack_from("<II", data, 4)
    if v != 18:
        return "REFUSED", "MVER version %d" % v
    at = 8 + size
    if data[at:at + 4][::-1] != b"MPHD":
        return "REFUSED", "no MPHD after MVER"
    at += 8 + struct.unpack_from("<I", data, at + 4)[0]
    if data[at:at + 4][::-1] != b"MAIN":
        return "REFUSED", "no MAIN after MPHD"
    return "ok", "WDT 18 MPHD MAIN"


def verdict(path, data):
    low = path.lower()
    if data is None:
        return "unreadable", "the CoA chain no longer gives this file"
    if low.endswith(".blp"):
        if data[:4] == b"BLP1":
            return "REFUSED", "BLP1 (our loader takes BLP2 only, blp.cpp:97)"
        if data[:4] != b"BLP2":
            return "REFUSED", "not a BLP (magic %r)" % data[:4]
        ver, enc, alpha, fmt_ = struct.unpack_from("<IBBB", data, 4)
        if ver != 1:
            return "REFUSED", "BLP2 format version %d (blp.cpp:97 takes 1)" % ver
        if enc == 0:
            return "REFUSED", "JPEG encoding (blp.cpp:895: not decoded)"
        w, h = struct.unpack_from("<II", data, 12)
        return "ok", "BLP2 encoding %d alpha %d %dx%d" % (enc, alpha, w, h)
    if low.endswith(".m2"):
        if data[:4] == b"MD21":
            return "ok", "MD21 (M2Retail)"
        if data[:4] != b"MD20":
            return "REFUSED", "not an M2 (magic %r)" % data[:4]
        v = struct.unpack_from("<I", data, 4)[0]
        return ("ok", "MD20 264") if v == 0x108 else ("REFUSED", "MD20 version %d (M2Shared.cpp:1974 takes 264 only)" % v)
    if low.endswith((".wmo", ".adt", ".wdt", ".wdl")):
        if data[:4] != b"REVM":
            return "REFUSED", "no MVER chunk first (%r)" % data[:4]
        size, v = struct.unpack_from("<II", data, 4)
        root = low.endswith(".wmo") and not low[-8:-4].startswith("_") and not (len(low) > 8 and low[-8] == "_" and low[-7:-4].isdigit())
        if low.endswith(".adt"):
            return adt_verdict(data)
        if low.endswith(".wdt"):
            return wdt_verdict(data)
        if root:
            if size != 4 or data[12:16] != b"DHOM":
                return "REFUSED", "WMO root without MVER(4) then MOHD at byte 12 (MapObjRead.cpp:67)"
            nxt = 20 + struct.unpack_from("<I", data, 16)[0]
            if data[nxt:nxt + 4] != b"XTOM":
                return "REFUSED", "WMO root with no MOTX after MOHD: our engine reads it as a retail file (MapObjRead.cpp:73)"
        return "ok", "MVER %d" % v
    if low.endswith(".skin"):
        return ("ok", "SKIN") if data[:4] == b"SKIN" else ("REFUSED", "skin magic %r" % data[:4])
    return "ok", "not a format the engine parses here"


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    coa = mc.chain("coa")
    with open(os.path.join(DATA, "assets_files.tsv"), encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t") if r["own"] == "1" and not r["goes_to"].startswith(("already", "ours kept"))]
    out, tally = [], collections.Counter()
    for r in rows:
        v, why = verdict(r["path"], coa.read(r["path"]))
        tally[(os.path.splitext(r["path"])[1].lower(), v, why.split(" (")[0] if v != "ok" else why.split(" ")[0])] += 1
        if v != "ok":
            out.append({"path": r["path"], "archive": r["archive"], "verdict": v, "why": why, "purpose": r["purpose"]})
    with open(os.path.join(DATA, "assets_engine_faults.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("path\tarchive\tverdict\twhy\tpurpose\n")
        for o in out:
            f.write("\t".join(o[k].replace("\t", " ") for k in ("path", "archive", "verdict", "why", "purpose")) + "\n")
    for k, n in sorted(tally.items()):
        print("%-6s %-10s %-40s %d" % (k[0], k[1], k[2], n))
    print("files our client must load from the pack: %d, refused by our engine as it stands: %d" % (len(rows), len(out)))
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())

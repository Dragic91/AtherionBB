"""Retail's file for lava and slime that no pack held.

  python -I pipeline/tools/retail_water_files.py <archive>     Data/Atherion/retail-water.MPQ

FileDataID 768431, 1 MiB: the noise procmagma reads as a 128 x 128 x 16 volume, four bytes a texel (0x1009f8510, sub_10003D9C0 by that id). At
FileData\\768431.bin, the name MaterialWaterRetail.cpp opens. Without it the engine's lava and slime draw. The bump, the foam, the perturb texture, the
screen mask and the lava's three layers are in the game's own archives already, byte-equal to retail's where docs/ledger/I.md says so.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import retail_cdn  # noqa: E402
import storm  # noqa: E402

NOISE = 768431


def main():
    archive = sys.argv[1]
    failed = retail_cdn.fetch([NOISE], lenient=True) or {}
    if NOISE in failed or not os.path.exists(retail_cdn.path(NOISE)):
        raise SystemExit("could not fetch %d" % NOISE)
    with open(retail_cdn.path(NOISE), "rb") as f:
        data = f.read()
    assert len(data) == 128 * 128 * 16 * 4, len(data)
    storm.write_archive(archive, [("FileData\\%d.bin" % NOISE, data)])
    print("packed %d bytes into %s" % (len(data), archive))


if __name__ == "__main__":
    main()

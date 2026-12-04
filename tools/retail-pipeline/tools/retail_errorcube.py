"""Retail's error cube for a model that cannot be had: FileDataID 166046 (spells/errorcube.m2, 0x1000796b0), its skin and texture
as the model's SFID and TXID chunks name them, packed by FileDataID (the client's FileData\<id>.<ext>, M2Scene.cpp).

  python tools/retail_errorcube.py          write Data\Atherion\retail-errorcube.MPQ
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paths  # noqa: E402
import retail_cdn  # noqa: E402
from storm import write_archive  # noqa: E402

MODEL = 166046
ARCHIVE = os.path.join(paths.GAME_DATA, "Atherion", "retail-errorcube.MPQ")


def chunks(data):
    at = 0
    while at + 8 <= len(data):
        tag, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        yield tag, data[at + 8:at + 8 + size]
        at += 8 + size


def main():
    failed = retail_cdn.fetch([MODEL])
    model = open(retail_cdn.path(MODEL), "rb").read()
    named = dict(chunks(model))
    skins = list(struct.unpack("<%dI" % (len(named[b"SFID"]) // 4), named[b"SFID"]))
    textures = [t for t in struct.unpack("<%dI" % (len(named[b"TXID"]) // 4), named[b"TXID"]) if t]
    failed = retail_cdn.fetch(skins + textures) or failed
    if failed:
        raise SystemExit("refused by the CDN: %s" % failed)
    files = [("FileData\%d.m2" % MODEL, model)]
    files += [("FileData\%d.skin" % fdid, open(retail_cdn.path(fdid), "rb").read()) for fdid in skins]
    files += [("FileData\%d.blp" % fdid, open(retail_cdn.path(fdid), "rb").read()) for fdid in textures]
    write_archive(ARCHIVE, files)
    print("%s: %s" % (ARCHIVE, ", ".join("%s %d" % (name, len(data)) for name, data in files)))


if __name__ == "__main__":
    main()

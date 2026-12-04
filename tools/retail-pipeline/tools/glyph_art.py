"""3.3.5's glyph wheel for the glyph page, under a path of its own.

  python -I glyph_art.py <archive>      writes Interface\\Atherion\\UI-GlyphFrame-335.blp into <archive> (atherion-glyph-art.MPQ)

The page draws 3.3.5's Interface\\Spellbook\\UI-GlyphFrame.blp by Blizzard_GlyphUI's own coordinates, but retail-art.MPQ holds a later file at that path: 1024 by
1024, laid out otherwise, with three prime sockets painted in. So the game's own path no longer reads 3.3.5's art, and the coordinates fell on the wrong pictures
(docs/ledger/LR2.md). The bytes are copied as they are from the 3.3.5 archive, no resampling. The file is the stock client's: nothing new is made.
"""
import hashlib
import os
import sys
from io import BytesIO

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paths  # noqa: E402

try:
    import storm
except OSError:
    # third_party is not in a lane's tree: the one in the workspace's main tree
    sys.modules.pop("storm", None)
    sys.path.insert(0, os.path.join(paths.WORKSPACE, "AtherionWoW", "pipeline", "tools"))
    import storm

from PIL import Image  # noqa: E402

SOURCE_ARCHIVE = os.path.join(paths.GAME_DATA, "enUS", "locale-enUS.MPQ")
SOURCE = "Interface\\Spellbook\\UI-GlyphFrame.blp"
TARGET = "Interface\\Atherion\\UI-GlyphFrame-335.blp"
SHA1 = "f5b3e4bad8"     # the first digits of the stock file's: anything else is not the art the coordinates were written for


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    with storm.Archive(SOURCE_ARCHIVE) as archive:
        data = archive.read(SOURCE)
    digest = hashlib.sha1(data).hexdigest()
    size = Image.open(BytesIO(data)).size
    if not digest.startswith(SHA1) or size != (512, 512):
        print("not 3.3.5's file: %s %s" % (digest, size))
        return 1
    storm.write_archive(sys.argv[1], [(TARGET, data)])
    with storm.Archive(sys.argv[1]) as archive:
        back = archive.read(TARGET)
    if back != data:
        print("the archive does not read back")
        return 1
    print("%s: %s, %d bytes, %s" % (sys.argv[1], TARGET, len(data), digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())

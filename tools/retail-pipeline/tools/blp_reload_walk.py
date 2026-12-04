"""Every BLP the client can load: would the device's second read of it, after a graphics change, succeed?

A texture is read twice. The first read is CBLPFile::LockChain2, in place for a compressed file. After any graphics change that drops the textures (a gxRestart, baseMip) ITexForceRecreation marks every
texture and GxTex_Lock reads the file again through TextureLoadBlpMips, CBLPFile::LockChain. Stock's LockChain refused a whole file for one level below CalcLevelCount with no size, and the texture took
GetDefaultTexture: 0xFF in every byte, white. Stock's LockChain2 refused the same of a paletted file at its first load: the solid default colour for good. Retail's art stops short of the 1x1.

This reads each file's first 148 bytes by StormLib, in every archive, in no order, and for each file reports by archive:
  stock refused   what stock's LockChain refused, the white textures of a graphics change
  now refused     the level asked for itself has no size: what is still refused
  short chain     a compressed file storing fewer levels than the device's chain asks at baseMip 0 or 1 (ITexWHDStartEnd: down to 4 texels on the short side): those levels stay black on the device
  block refused   a compressed file whose size at baseMip 0 or 1 is no multiple of 4: CreateTexture2D refuses it (ITexCreate's fallback then decompresses)

    python -I pipeline/tools/blp_reload_walk.py "<game folder>/Data" [out.txt]
"""
import ctypes
import os
import struct
import sys
from ctypes import wintypes

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import storm

MAX_IMAGE = 4096    # Texture.cpp's s_maxImageSize
COUNTS = ("files", "stock refused", "stock refused dxt", "stock refused other", "now refused", "short chain", "block refused")


def level_count(width, height):
    # MippedImg.cpp's CalcLevelCount
    levels = 1

    if width == 6 * height:
        width //= 6

    while width > 1 or height > 1:
        levels += 1
        width = max(width >> 1, 1)
        height = max(height >> 1, 1)

    return levels


def device_chain(width, height):
    # CGxDevice::ITexWHDStartEnd for a compressed texture with a mip filter
    size = min(width, height)
    count = 1

    while size > 4:
        size >>= 1
        count += 1

    return count


def head(archive, name, size=148):
    fh = storm.HANDLE()

    if not storm.SFileOpenFileEx(archive.handle, storm._enc(name), 0, ctypes.byref(fh)):
        return None

    try:
        buf = ctypes.create_string_buffer(size)
        got = wintypes.DWORD()

        if not storm.SFileReadFile(fh, buf, size, ctypes.byref(got), None) and got.value < size:
            return None

        return buf.raw[:got.value]
    finally:
        storm.SFileCloseFile(fh)


def walk(archive):
    counts = dict.fromkeys(COUNTS, 0)
    examples = []
    folders = {}

    for name in archive.names("*.blp"):
        data = head(archive, name)

        if not data or len(data) < 148 or data[:4] != b"BLP2":
            continue

        counts["files"] += 1
        encoding, _alpha, _preferred, has_mips = struct.unpack_from("<BBBB", data, 8)
        width, height = struct.unpack_from("<II", data, 12)
        sizes = struct.unpack_from("<16I", data, 0x54)
        levels = level_count(width, height) if has_mips & 0xF else 1
        best = 0
        w, h = width, height

        while w > MAX_IMAGE or h > MAX_IMAGE:
            w, h = max(w >> 1, 1), max(h >> 1, 1)
            best += 1

        missing = next((level for level in range(best, levels) if level >= 16 or not sizes[level]), None)
        stored = (missing if missing is not None else levels) - best
        note = []

        if missing is not None:
            counts["stock refused"] += 1
            counts["stock refused dxt" if encoding == 2 else "stock refused other"] += 1
            folder = name.split("\\")[0].lower()
            folders[folder] = folders.get(folder, 0) + 1
            note.append("stock refused")

        if missing == best:
            counts["now refused"] += 1
            note.append("NOW REFUSED")

        if encoding == 2:
            face = w // 6 if w == 6 * h else w
            chain = device_chain(face, h) if levels > 1 else 1

            if stored < chain:
                counts["short chain"] += 1
                note.append("SHORT CHAIN %d of %d" % (stored, chain))

            for base in (0, 1):
                base = min(base, chain - 1)

                if (face >> base) % 4 or (h >> base) % 4:
                    counts["block refused"] += 1
                    note.append("BLOCKS base %d" % base)
                    break

        if any(item.isupper() or item.startswith(("NOW", "SHORT", "BLOCKS")) for item in note) and len(examples) < 12:
            examples.append("%s %ux%u enc %d mips %#x stored %d of %d: %s" % (name, width, height, encoding, has_mips, stored, levels, ", ".join(note)))

    return counts, examples, folders


def main():
    data = sys.argv[1]
    out = open(sys.argv[2], "w", encoding="utf-8") if len(sys.argv) > 2 else sys.stdout
    archives = []

    for root, _dirs, names in os.walk(data):
        archives += [os.path.join(root, name) for name in names if name.lower().endswith(".mpq")]

    total = dict.fromkeys(COUNTS, 0)
    folders_all = {}

    for path in sorted(archives):
        try:
            with storm.Archive(path) as archive:
                counts, examples, folders = walk(archive)
        except OSError as error:
            print("%s: %s" % (path, error), file=out)
            continue

        for key, value in counts.items():
            total[key] += value

        for key, value in folders.items():
            folders_all[key] = folders_all.get(key, 0) + value

        print("%-40s %s" % (os.path.basename(path), ", ".join("%s %d" % (key, counts[key]) for key in COUNTS)), file=out)

        for line in examples:
            print("    " + line, file=out)

        out.flush()

    print("ALL " + ", ".join("%s %d" % (key, total[key]) for key in COUNTS), file=out)
    print("stock refused, by folder: %s" % sorted(folders_all.items(), key=lambda item: -item[1]), file=out)
    return 1 if total["now refused"] else 0


if __name__ == "__main__":
    sys.exit(main())

"""The red and blue weave in an icon, reproduced from the file: what the build of 2026-11-02 20:33 did with an icon, and what the client does now.

  python -I tools/icon_misread.py walk <out folder>     every interface icon: how many drew the weave before, how many after
  python -I tools/icon_misread.py show <out folder> <name.blp> ...      true, as the old build read it, as the client reads it now

The loader's rules (Services/Texture.cpp, PumpBlpTextureAsync, CTextureAtlas::Get, TextureGetTextureFormats): a file goes on the shared block
atlas if the BLP header's byte 11 has 0x10, it is square and 64 or less. Its device format is by the header's preferred format, byte 10: 0 DXT1,
1 DXT3, 7 DXT5, the colour encoding, byte 8, being 2. CTextureAtlas::Get set the flags' bit 15, and CGxDeviceD3d11::ITexCreate took bit 15 with
DXT5 for BC7 (aa8eb34b, the sky's files): the sheet was created BC7 and ITexUpload copied the file's blocks in unchanged, 16 bytes each. So
the old build's picture of such an icon is the file's first level decoded as BC7. Decoded here by Pillow's own BCn decoder, from a DDS around the
bytes: no decoder of ours.

The walk reads the reachable names from the tables the client reads: SpellIcon and ItemDisplayInfo, the game's and DBFilesClient\\Atherion's;
GetMacroIcons and GetMacroItemIcons are lists of those (the game's GetMacroIconInfo); PET_*_TEXTURE, the pet bar's. Retail's items and spells
name their icons by number, so every other interface icon is walked too, and counted apart.
"""
import collections
import glob
import io
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import icon_walk  # noqa: E402
from PIL import Image  # noqa: E402

DDS_FOURCC = {0: b"DXT1", 1: b"DXT3", 7: b"DXT5"}
BC7_UNORM = 98
BC3_UNORM = 77


def dds(width, height, payload, fourcc=None, dxgi=None):
    pixel_format = struct.pack("<II4s5I", 32, 4, b"DX10" if dxgi else fourcc, 0, 0, 0, 0, 0)
    header = b"DDS " + struct.pack("<7I", 124, 0x81007, height, width, len(payload), 0, 1) + b"\0" * 44 + pixel_format + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    if dxgi:
        header += struct.pack("<5I", dxgi, 3, 0, 1, 0)
    return header + payload


def decode(data):
    image = Image.open(io.BytesIO(data))
    image.load()
    return image.convert("RGBA")


class Icon:
    def __init__(self, data):
        self.encoding, self.alpha_size, self.preferred, self.flags = data[8], data[9], data[10], data[11]
        self.width, self.height = struct.unpack_from("<II", data, 12)
        offset = struct.unpack_from("<I", data, 20)[0]
        size = struct.unpack_from("<I", data, 84)[0]
        self.level0 = data[offset:offset + size]

    @property
    def compressed(self):
        return self.encoding == 2 and self.preferred in DDS_FOURCC

    @property
    def on_block_atlas(self):
        return bool(self.flags & 0x10) and self.width == self.height and self.width <= 64

    @property
    def misread_before(self):
        return self.on_block_atlas and self.encoding == 2 and self.preferred == 7

    def payload(self):
        blocks = ((self.width + 3) // 4) * ((self.height + 3) // 4) * (8 if self.preferred == 0 else 16)
        return self.level0[:blocks].ljust(blocks, b"\0")

    def true(self):
        return decode(dds(self.width, self.height, self.payload(), fourcc=DDS_FOURCC[self.preferred]))

    def before(self):
        """The old build: BC7 for a DXT5 file on the block atlas, the file's own format otherwise."""
        if self.misread_before:
            return decode(dds(self.width, self.height, self.payload(), dxgi=BC7_UNORM))
        return self.true()

    def after(self):
        """Now: the file's own format, alone on its device texture (ITexCreate's s_texFormatToDxgi: DXT5 is BC3)."""
        if self.preferred == 7:
            return decode(dds(self.width, self.height, self.payload(), dxgi=BC3_UNORM))
        return self.true()


def weave_share(image):
    """How much of an image is the saturated red and blue of the owner's picture."""
    data = image.convert("RGB").tobytes()
    pixels = len(data) // 3
    hits = 0
    for i in range(0, len(data), 3):
        r, g, b = data[i], data[i + 1], data[i + 2]
        if g < 70 and ((r > 130 and b < 90) or (b > 130 and r < 90) or (r > 110 and b > 110)):
            hits += 1
    return hits / pixels


def difference(a, b):
    x, y = a.convert("RGB").tobytes(), b.convert("RGB").tobytes()
    return sum(abs(p - q) for p, q in zip(x, y)) / len(x)


def table_names(files, table, field, prefix=""):
    names = []
    for name in ("DBFilesClient\\%s.dbc" % table, "DBFilesClient\\Atherion\\%s.dbc" % table):
        data = None
        for archive in files.archives:
            try:
                data = archive.read(name)
            except Exception:
                data = None
            if data:
                break
        if not data or data[:4] != b"WDBC":
            continue
        count, _, size, _ = struct.unpack_from("<IIII", data, 4)
        base = 20 + count * size
        for row in range(count):
            offset = struct.unpack_from("<I", data, 20 + row * size + field * 4)[0]
            text = data[base + offset:data.find(b"\0", base + offset)].decode("latin-1")
            if text:
                names.append(prefix + text)
    return names


def pet_names(files):
    """Retail's Lua holds them (the pet bar's PET_*_TEXTURE); GetPetActionInfo gives the token, the bar the global."""
    names = set()
    root = os.path.join(icon_walk.UI_SOURCE, "Interface", "AddOns")
    for path in glob.glob(os.path.join(root, "**", "*.lua"), recursive=True):
        with open(path, encoding="utf-8", errors="replace") as f:
            names.update(re.findall(r'^PET_\w+_TEXTURE\s*=\s*"([^"]+)"', f.read(), re.M))
    return [name.replace("\\\\", "\\") for name in names]


def lookup(files, name):
    low = name.replace("/", "\\").lower()
    for candidate in icon_walk.texture_names(low):
        if files.has(candidate):
            return candidate
    return None


def walk(out):
    files = icon_walk.Files()
    reachable = {}
    for kind, names in (("spell", table_names(files, "SpellIcon", 1)), ("item", table_names(files, "ItemDisplayInfo", 5, "Interface\\Icons\\")), ("pet", pet_names(files))):
        held = 0
        for name in names:
            found = lookup(files, name)
            if found:
                reachable.setdefault(found, set()).add(kind)
                held += 1
        print("%s: names %d, held %d" % (kind, len(names), held))
    print("reachable files %d" % len(reachable))
    everything = [n for n in files.owner if n.endswith(".blp") and n.startswith("interface\\icons\\")]
    print("all interface icons %d" % len(everything))
    counts = collections.Counter()
    by_kind = collections.Counter()
    weave_examples, other_examples = [], []
    for name in sorted(set(everything) | set(reachable)):
        data = files.read(name)
        group = "reachable" if name in reachable else "other"
        if not data or len(data) < 148 or data[:4] != b"BLP2":
            counts[group, "not a BLP2"] += 1
            continue
        icon = Icon(data)
        counts[group, "files"] += 1
        if icon.encoding != 2 or icon.preferred not in DDS_FOURCC:
            counts[group, "not DXT, never misread"] += 1
            continue
        try:
            true = icon.true()
            before = icon.before()
            after = icon.after()
        except Exception as error:
            counts[group, "undecoded: %s" % type(error).__name__] += 1
            continue
        if icon.misread_before:
            counts[group, "misread as BC7 before"] += 1
            for kind in reachable.get(name, ()):
                by_kind[kind] += 1
            share = weave_share(before)
            if share >= 0.5:
                counts[group, "... of them the red and blue weave"] += 1
                if len(weave_examples) < 8:
                    weave_examples.append(name)
            else:
                counts[group, "... of them other garbage"] += 1
                if len(other_examples) < 8:
                    other_examples.append(name)
            if difference(before, true) < 8:
                counts[group, "... of them close to the true icon all the same"] += 1
        elif difference(before, true) != 0:
            counts[group, "differs before, not misread: a fault in this tool"] += 1
        if difference(after, true) >= 1.0:
            counts[group, "wrong after"] += 1
        if weave_share(after) >= 0.5:
            counts[group, "the weave's colours after"] += 1
    for key in sorted(counts):
        print("%-10s %-60s %d" % (key[0], key[1], counts[key]))
    print("misread before, reachable by: %s" % dict(by_kind))
    print("weave:", weave_examples)
    print("other:", other_examples)
    show(out, files, weave_examples[:4] + other_examples[:4])
    return counts


def show(out, files, names):
    os.makedirs(out, exist_ok=True)
    for name in names:
        found = lookup(files, name)
        if not found:
            print("not held:", name)
            continue
        data = files.read(found)
        icon = Icon(data)
        first = icon.payload()[:16]
        before, true, after = icon.before(), icon.true(), icon.after()
        print("%s  %dx%d header flags %#x preferred %d, on the block atlas %s, misread %s; first block %s; weave before %.0f%%, after %.0f%%; difference from true before %.1f, after %.2f" % (
            found, icon.width, icon.height, icon.flags, icon.preferred, icon.on_block_atlas, icon.misread_before, first.hex(), 100 * weave_share(before), 100 * weave_share(after), difference(before, true), difference(after, true)))
        scale = 5
        sheet = Image.new("RGBA", (3 * icon.width * scale + 40, icon.height * scale), (40, 40, 40, 255))
        for i, image in enumerate((true, before, after)):
            sheet.alpha_composite(image.resize((icon.width * scale, icon.height * scale), Image.NEAREST), (i * (icon.width * scale + 20), 0))
        sheet.save(os.path.join(out, re.sub(r"[^a-z0-9_]+", "_", found.rsplit("\\", 1)[-1]) + ".png"))


if __name__ == "__main__":
    if sys.argv[1] == "walk":
        walk(sys.argv[2])
    else:
        show(sys.argv[2], icon_walk.Files(), sys.argv[3:])

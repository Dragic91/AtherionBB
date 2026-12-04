"""Atherion's own art for the client, made from client\\Branding: the emblem retail's screens show in place of
Blizzard's game logo.

  python tools/atherion_branding.py pack <archive>     write Interface\\Atherion\\AtherionLogo.blp into <archive>, with the
                                                      emblem in the 3.3.5 logos' place and the login's company mark's

The emblem keeps its native pixels (no resampling) on a power-of-two canvas, centred with a transparent border so no
edge of the art is ever clamped. Every fully transparent texel takes the colour of the nearest opaque one (alpha
bleeding): filtering then blends the outline with its own colours, never with the grey the source art keeps under
its transparency (that is a halo). Every mip level is averaged with alpha as weight and bled again, and the texture
is stored uncompressed (BLP2, BGRA): no block-compression artefacts at any size.
"""
import os
import struct
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EMBLEM = os.path.join(ROOT, "client", "Branding", "atherion-emblem.png")
LOGO_PATH = "Interface\\Atherion\\AtherionLogo.blp"
CANVAS = (2048, 1024)
COMPANY_LOGO = "Interface\\Glues\\Mainmenu\\Glues-BlizzardLogo.blp"
LEGACY_LOGOS = ["Glues-WoW-Logo", "Glues-WoW-BCLogo", "Glues-WoW-WotLKLogo", "Glues-WoW-ChineseBCLogo",
                "Glues-WoW-TaiwanLogo", "Glues-WoW-TaiwanBCLogo", "Glues-WoW-TaiwanWotLKLogo"]


def bleed(rgba):
    """Transparent texels take their nearest opaque neighbours' colour, spreading outwards ring by ring."""
    rgb = rgba[..., :3].astype(np.float32)
    known = rgba[..., 3] > 0
    if not known.any():
        return rgba
    for _ in range(64):
        if known.all():
            break
        total = np.zeros_like(rgb)
        count = np.zeros(known.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not dy and not dx:
                    continue
                shifted = np.roll(np.roll(known, dy, 0), dx, 1)
                total += np.roll(np.roll(rgb * known[..., None], dy, 0), dx, 1)
                count += shifted
        grow = (~known) & (count > 0)
        rgb[grow] = total[grow] / count[grow][:, None]
        known = known | grow
    if not known.all():
        rgb[~known] = rgb[known].mean(axis=0)
    out = rgba.copy()
    out[..., :3] = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    return out


def halve(rgba):
    """One mip level down: colour averaged with alpha as weight (premultiplied), alpha averaged."""
    h, w = rgba.shape[:2]
    f = rgba.astype(np.float32)
    a = f[..., 3:4] / 255.0
    pre = np.concatenate([f[..., :3] * a, f[..., 3:4]], axis=2)
    pre = pre[: h - h % 2 or 1, : w - w % 2 or 1]
    if pre.shape[0] >= 2:
        pre = (pre[0::2] + pre[1::2]) / 2
    if pre.shape[1] >= 2:
        pre = (pre[:, 0::2] + pre[:, 1::2]) / 2
    alpha = pre[..., 3:4]
    rgb = np.where(alpha > 0, pre[..., :3] / np.maximum(alpha / 255.0, 1e-6), 0)
    out = np.concatenate([rgb, alpha], axis=2)
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def blp_bgra(levels):
    """BLP2, encoding 3 (uncompressed BGRA), alpha depth 8, every mip level."""
    width, height = levels[0].shape[1], levels[0].shape[0]
    header = struct.pack("<4sIBBBBII", b"BLP2", 1, 3, 8, 8, 1, width, height)
    offsets, sizes, blobs = [], [], []
    at = len(header) + 16 * 4 * 2 + 256 * 4
    for level in levels[:16]:
        data = level[..., [2, 1, 0, 3]].tobytes()
        offsets.append(at)
        sizes.append(len(data))
        blobs.append(data)
        at += len(data)
    offsets += [0] * (16 - len(offsets))
    sizes += [0] * (16 - len(sizes))
    return header + struct.pack("<16I", *offsets) + struct.pack("<16I", *sizes) + bytes(1024) + b"".join(blobs)


def logo():
    art = np.array(Image.open(EMBLEM).convert("RGBA"))
    h, w = art.shape[:2]
    if w > CANVAS[0] - 8 or h > CANVAS[1] - 8:
        raise ValueError("the emblem (%dx%d) needs a larger canvas" % (w, h))
    canvas = np.zeros((CANVAS[1], CANVAS[0], 4), np.uint8)
    x, y = (CANVAS[0] - w) // 2, (CANVAS[1] - h) // 2
    canvas[y:y + h, x:x + w] = art
    levels = [bleed(canvas)]
    while levels[-1].shape[0] > 1 or levels[-1].shape[1] > 1:
        levels.append(bleed(halve(levels[-1])))
    rect = (x / CANVAS[0], (x + w) / CANVAS[0], y / CANVAS[1], (y + h) / CANVAS[1])
    return blp_bgra(levels), (w, h), rect, levels


def main():
    args = sys.argv[1:]
    if len(args) != 2 or args[0] != "pack":
        print(__doc__)
        return
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import storm
    data, size, rect, levels = logo()
    files = [(LOGO_PATH, data)]
    # The 3.3.5 screens' own logo files, every locale's: the emblem in their place (they draw it 256x128 units,
    # about 360 pixels at 1080p, so their copy starts at the 512x256 level with its mips).
    legacy = blp_bgra(levels[2:])
    for name in LEGACY_LOGOS:
        files.append(("Interface\\Glues\\Common\\" + name + ".blp", legacy))
    # The company mark retail's login draws at its foot (AccountLogin.xml, 100x100 units): the emblem's 256x128 level
    # centred on a square, transparent above and below, so it keeps its own proportions.
    band = levels[3]
    square = np.zeros((band.shape[1], band.shape[1], 4), np.uint8)
    top = (square.shape[0] - band.shape[0]) // 2
    square[top:top + band.shape[0]] = band
    marks = [bleed(square)]
    while marks[-1].shape[0] > 1:
        marks.append(bleed(halve(marks[-1])))
    files.append((COMPANY_LOGO, blp_bgra(marks)))
    storm.write_archive(args[1], files)
    print("%s: %dx%d emblem, texture coordinates %.6f %.6f %.6f %.6f, %.1f MiB; %d legacy logo paths at %dx%d" % (
        LOGO_PATH, size[0], size[1], rect[0], rect[1], rect[2], rect[3], len(data) / 1048576.0, len(LEGACY_LOGOS),
        levels[2].shape[1], levels[2].shape[0]))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Atherion in-game art for the client patch (patch-ZYBB.MPQ), made only from the owner's own logo.

  build_client_art.py png  [EMBLEM]   EMBLEM (default ../atherion-emblem-trim.png, the brand kit's cut-out emblem with
                                      real alpha) -> AtherionLogo.png (1024x512 RGBA, committed source)
  build_client_art.py blp  [OUT_DIR]  AtherionLogo.png -> OUT_DIR/AtherionLogo.blp (default: print size + sha256 only)
  build_client_art.py check BLP       decode a BLP2 written here and compare its top level with AtherionLogo.png
  build_client_art.py wotlk           size + sha256 of the Glues-WoW-WotLKLogo_AS.blp replacement (wotlk_logo_image())

AtherionLogo.blp is a drop-in for the client's Interface\\Glues\\MainMenu\\AscensionLogo.blp layout: BLP2, 1024x512,
uncompressed BGRA (encoding 3, alpha depth 8, alpha type 8), full mip chain - the same header fields as Ascension's
own logo - so it can sit in the 512x256 login slot and the 256x128 character-select slot at the original geometry.
client/patches/z03/build_stage.py imports blp_bytes() and stages the file as Interface\\Glues\\MainMenu\\AtherionLogo.blp.
No client data is read or written here; the BLP is reproducible from the committed PNG (same bytes every run).
Needs Pillow (WSL python3 has it)."""
import hashlib, os, struct, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PNG = os.path.join(HERE, 'AtherionLogo.png')
W, H = 1024, 512
LOGO_H = 500          # emblem height inside the 512 px canvas (6 px clear rows top/bottom: no bleed at the texture edge)


def make_png(emblem_path):
    em = Image.open(emblem_path).convert('RGBA')
    bbox = em.getchannel('A').getbbox()
    em = em.crop(bbox)
    w = round(em.width * LOGO_H / em.height)
    assert w <= W - 12, f'emblem too wide for {W}x{H}: {w}'
    em = em.convert('RGBa').resize((w, LOGO_H), Image.LANCZOS).convert('RGBA')   # premultiplied: no dark fringe
    canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    canvas.paste(em, ((W - w) // 2, (H - LOGO_H) // 2))
    canvas.save(PNG, optimize=True)
    return canvas


def mip_chain(im):
    levels = [im]
    while im.width > 1 or im.height > 1:
        size = (max(1, im.width // 2), max(1, im.height // 2))
        im = im.convert('RGBa').resize(size, Image.BOX).convert('RGBA')
        levels.append(im)
    return levels


EMBLEM_MASTER = os.path.join(HERE, '..', 'atherion-emblem-trim.png')   # 1269x821, the brand kit's matted emblem


def wotlk_logo_image():
    """1024x1024 transparent canvas with the emblem where the client's Glues-WoW-WotLKLogo_AS.blp has its logo
    (alpha bbox x 10..1017, y 146..612, centre y 379). 0.4.2: the emblem is 600 px high (0.4.0/0.4.1: 466 = the
    plaque's height, which made the much narrower emblem look small next to the 1007 px wide plaque) and is resized
    from the 1269x821 master instead of the 500 px login copy (crisper)."""
    src = Image.open(EMBLEM_MASTER).convert('RGBA')
    em = src.crop(src.getchannel('A').getbbox())
    eh = 600
    ew = round(em.width * eh / em.height)
    em = em.convert('RGBa').resize((ew, eh), Image.LANCZOS).convert('RGBA')
    canvas = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
    canvas.paste(em, ((10 + 1017) // 2 - ew // 2, (146 + 612) // 2 - eh // 2))
    return canvas


CREST_MASTER = os.path.join(HERE, '..', 'atherion-crest-trim.png')    # the brand kit's trimmed crest (real alpha)
MICRO_SCALE = 4                    # 32x64 original -> 128x256: the client stretches any size to the button, crest stays crisp
MICRO_DISC = (15.5, 43.0, 11.0)    # centre x, centre y, radius (32x64 px) of the round logo inside the button frame


def micro_button_image(original, state):
    """Atherion version of Interface\\Buttons\\UI-MicroButton-Ascension-<state>.blp (the Path to Ascension micro button,
    which showed Project Ascension's logo). `original` is the client's own 32x64 texture (RGBA); its frame is kept
    (resized x4) and only the round logo disc is replaced by the owner's crest. state: 'Up', 'Down' (pressed: crest
    25 % darker, where the pressed original draws its disc) or 'Disabled' (greyscale, dimmed, like the original)."""
    from PIL import ImageDraw, ImageEnhance, ImageOps
    s = MICRO_SCALE
    cx, cy, r = (v * s for v in MICRO_DISC)
    if state == 'Down':                # the pressed original draws its disc at (13, 45), measured from its warm pixels
        cx, cy, r = 13.0 * s, 45.0 * s, 11.5 * s
    base = original.convert('RGBA').resize((original.width * s, original.height * s), Image.LANCZOS)
    mask = Image.new('L', base.size, 0)
    ImageDraw.Draw(mask).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    dark = Image.new('RGBA', base.size, (14, 11, 9, 255))
    base = Image.composite(dark, base, mask)
    crest = Image.open(CREST_MASTER).convert('RGBA')
    crest = crest.crop(crest.getchannel('A').getbbox())
    d = round(2 * r * 0.98)
    crest = crest.convert('RGBa').resize((round(d * crest.width / crest.height), d), Image.LANCZOS).convert('RGBA')
    off = 0
    if state == 'Down':
        crest = Image.merge('RGBA', (*ImageEnhance.Brightness(crest.convert('RGB')).enhance(0.75).split(), crest.getchannel('A')))
    elif state == 'Disabled':
        g = ImageEnhance.Brightness(ImageOps.grayscale(crest.convert('RGB'))).enhance(0.7)
        crest = Image.merge('RGBA', (g, g, g, crest.getchannel('A')))
    layer = Image.new('RGBA', base.size, (0, 0, 0, 0))
    layer.paste(crest, (round(cx - crest.width / 2) + off, round(cy - crest.height / 2) + off))
    clipped = Image.new('RGBA', base.size, (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), Image.composite(layer.getchannel('A'), Image.new('L', base.size, 0), mask))
    return Image.alpha_composite(base, clipped)


def experience_icon_image(highlight=False):
    """0.4.12: the "Atherion Veteran" card of the character-creation "Choose your starting experience" screen showed
    Project Ascension's "A" emblem (atlas ExperienceIconAscension / ...Highlight: a 440x440 region of the client's
    TutorialAtlas / TutorialAtlas_Icons, transparent around the emblem). Own replacement: 512x512 transparent canvas
    (mapped to the same icon rectangle by the atlas entry build_stage.py sets) with the owner's crest, 420 px, centred.
    highlight: the hover/selected state, brighter like the client's own highlighted icon."""
    from PIL import ImageEnhance
    crest = Image.open(CREST_MASTER).convert('RGBA')
    crest = crest.crop(crest.getchannel('A').getbbox())
    d = 420
    crest = crest.convert('RGBa').resize((round(d * crest.width / max(crest.size)), round(d * crest.height / max(crest.size))),
                                         Image.LANCZOS).convert('RGBA')
    if highlight:
        crest = Image.merge('RGBA', (*ImageEnhance.Brightness(crest.convert('RGB')).enhance(1.3).split(), crest.getchannel('A')))
    canvas = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    canvas.paste(crest, ((512 - crest.width) // 2, (512 - crest.height) // 2))
    return canvas



def soft_shadow_image(size=256):
    """Login-screen form backing (Atherion_LoginScene.lua): a smoothstep radial falloff, dark ink, alpha only."""
    import math
    im = Image.new('RGBA', (size, size))
    px = im.load()
    for y in range(size):
        for x in range(size):
            dx = (x + 0.5) / size * 2 - 1
            dy = (y + 0.5) / size * 2 - 1
            a = max(0.0, 1 - math.sqrt(dx * dx + dy * dy))
            px[x, y] = (5, 4, 7, int(255 * a * a * (3 - 2 * a)))
    return im

def blp_bytes(png_path=PNG, image=None):
    im = (image if image is not None else Image.open(png_path)).convert('RGBA')
    W, H = im.size
    assert W & (W - 1) == 0 and H & (H - 1) == 0, im.size
    levels = mip_chain(im)
    assert len(levels) <= 16
    data = [lv.tobytes('raw', 'BGRA') for lv in levels]
    header_size = 4 + 4 + 4 + 8 + 16 * 4 + 16 * 4 + 256 * 4
    offsets, sizes, pos = [], [], header_size
    for d in data:
        offsets.append(pos); sizes.append(len(d)); pos += len(d)
    offsets += [0] * (16 - len(offsets)); sizes += [0] * (16 - len(sizes))
    out = bytearray(b'BLP2')
    out += struct.pack('<I4B', 1, 3, 8, 8, 1)          # type 1, encoding 3 (raw BGRA), alpha depth 8, alpha type 8, mips
    out += struct.pack('<II', W, H)
    out += struct.pack('<16I', *offsets) + struct.pack('<16I', *sizes)
    out += bytes(256 * 4)                              # palette (unused for encoding 3)
    assert len(out) == header_size
    for d in data:
        out += d
    return bytes(out)


def check(blp_path):
    d = open(blp_path, 'rb').read()
    assert d[:4] == b'BLP2' and d[8] == 3, 'not a raw BLP2'
    w, h = struct.unpack_from('<II', d, 12)
    off, size = struct.unpack_from('<I', d, 20)[0], struct.unpack_from('<I', d, 84)[0]
    top = Image.frombuffer('RGBA', (w, h), d[off:off + size], 'raw', 'BGRA', 0, 1)
    ref = Image.open(PNG).convert('RGBA')
    same = top.tobytes() == ref.tobytes()
    print(f'{blp_path}: {w}x{h}, top level {"identical to" if same else "DIFFERS from"} AtherionLogo.png')
    return same


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'blp'
    if cmd == 'png':
        src = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', 'atherion-emblem-trim.png')
        im = make_png(src)
        print(PNG, im.size, 'alpha', im.getchannel('A').getextrema(), 'bbox', im.getbbox())
    elif cmd == 'blp':
        b = blp_bytes()
        if len(sys.argv) > 2:
            os.makedirs(sys.argv[2], exist_ok=True)
            p = os.path.join(sys.argv[2], 'AtherionLogo.blp'); open(p, 'wb').write(b); print(p)
        print('AtherionLogo.blp', len(b), 'bytes, sha256', hashlib.sha256(b).hexdigest())
    elif cmd == 'wotlk':
        b = blp_bytes(image=wotlk_logo_image())
        print('Glues-WoW-WotLKLogo_AS.blp', len(b), 'bytes, sha256', hashlib.sha256(b).hexdigest())
    elif cmd == 'check':
        sys.exit(0 if check(sys.argv[2]) else 1)
    else:
        sys.exit(__doc__)

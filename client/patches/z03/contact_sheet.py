#!/usr/bin/env python3
"""Contact sheets of the client art we change (no client data in git: inputs and outputs live in the work tree).

  contact_sheet.py screens OUT.png [NAME ...]   loading screens, original (patch-A) | staged (work/z03/stage), each
                                               shown at its on-screen aspect (square texture = 4:3, WIDE = 16:9)
  contact_sheet.py glue OUT_DIR                 login / character-select mock-ups at 1024x768 and 1366x768 (16:9)
                                               from the staged XML geometry: the logo slot drawn over the glue
                                               background colour, plus loading.blp and Glues-WoW-WotLKLogo_AS.blp
  contact_sheet.py blp OUT.png FILE.blp ...     the top level of each BLP over a checkerboard (alpha check)
  contact_sheet.py grid OUT.png                 every staged loading screen as a thumbnail, 30 per page
Needs numpy, Pillow (WSL python3); imports loadscreens.py for the DXT decoder."""
import os, re, sys, struct
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loadscreens as ls  # noqa: E402

Z = '/mnt/e/Bronzebeard/work/z03'
ORIG = f'{Z}/fromA/Interface/GLUES/LOADINGSCREENS'
STAGE = f'{Z}/stage/Interface/GLUES/LOADINGSCREENS'


def blp_image(path):
    d = open(path, 'rb').read()
    if d[8] == 2:
        return Image.fromarray(ls.Blp(d).level_image(0))
    w, h = struct.unpack_from('<II', d, 12)
    off = struct.unpack_from('<I', d, 20)[0]
    if d[8] == 3:
        return Image.frombuffer('RGBA', (w, h), d[off:off + w * h * 4], 'raw', 'BGRA', 0, 1).copy()
    raise ValueError(path)


def ci(dirpath, name):
    for e in os.listdir(dirpath):
        if e.lower() == name.lower():
            return os.path.join(dirpath, e)
    return None


def screen_view(im, wide, width=640):
    h = width * 9 // 16 if wide else width * 3 // 4
    return im.convert('RGB').resize((width, h), Image.LANCZOS)


def checker(size, sq=16):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    c = (((xx // sq) + (yy // sq)) % 2) * 60 + 100
    return Image.fromarray(np.stack([c] * 3, -1).astype(np.uint8)).convert('RGBA')


def screens(out, names):
    names = names or ['loadscreendeadmines.blp', 'loadscreendeadminesWIDE.blp', 'loadscreenmoltencore.blp',
                      'loadscreenkarazhanWIDE.blp', 'LoadScreenEasternKingdom.blp', 'LoadScreenKalimdorWide.blp',
                      'loadscreennorthrend.blp', 'loadscreennorthrendwide.blp', 'loadingScreenLordaeron.blp',
                      'loadscreen_mageartifact.blp', 'amphitheater_of_anguish_arena.blp', 'loadscreenwarsonggulchWIDE.blp']
    W = 640
    tiles = []
    for n in names:
        po, ps = ci(ORIG, n), ci(STAGE, n)
        a = blp_image(po)
        wide = a.width > a.height
        b = blp_image(ps) if ps else None
        ta = screen_view(a, wide, W)
        tb = screen_view(b, wide, W) if b else Image.new('RGB', ta.size, (60, 0, 0))
        tiles.append((n, ta, tb))
    per = 4                                                 # rows per page: readable at full size
    for pg in range(0, len(tiles), per):
        part = tiles[pg:pg + per]
        rowh = [max(t[1].height, t[2].height) + 22 for t in part]
        sheet = Image.new('RGB', (2 * W + 30, sum(rowh) + 10), (24, 24, 28))
        d = ImageDraw.Draw(sheet)
        y = 5
        for (n, ta, tb), rh in zip(part, rowh):
            d.text((10, y), f'{n}   (left: original patch-A, right: staged)', fill=(230, 230, 230))
            sheet.paste(ta, (10, y + 16)); sheet.paste(tb, (20 + W, y + 16))
            y += rh
        p = out if len(tiles) <= per else out.replace('.png', f'-{pg // per + 1}.png')
        sheet.save(p)
        print(p, sheet.size)


def grid(out, per=30, cols=5, cw=300):
    """every staged loading screen as a thumbnail (on-screen aspect), `per` per page: a quick check for misplacements"""
    names = sorted(os.listdir(STAGE), key=str.lower)
    ch = cw * 3 // 4 + 14
    for pg in range(0, len(names), per):
        part = names[pg:pg + per]
        rows_ = (len(part) + cols - 1) // cols
        sheet = Image.new('RGB', (cols * (cw + 6) + 6, rows_ * (ch + 6) + 6), (24, 24, 28))
        d = ImageDraw.Draw(sheet)
        for i, n in enumerate(part):
            im = blp_image(os.path.join(STAGE, n))
            t = screen_view(im, im.width > im.height, cw)
            x, y = 6 + (i % cols) * (cw + 6), 6 + (i // cols) * (ch + 6)
            sheet.paste(t, (x, y + 12))
            d.text((x, y), n[:48], fill=(230, 230, 230))
        p = out.replace('.png', f'-{pg // per + 1:02d}.png')
        sheet.save(p)
        print(p, sheet.size)


def xml_geom(xml, name):
    m = re.search(r'<Texture name="%s".*?</Texture>' % name, xml, re.S)
    g = m.group(0)
    size = re.search(r'<Size>\s*<AbsDimension x="(-?\d+)" y="(-?\d+)"', g)
    anc = re.search(r'<Anchor point="(\w+)"(?: relativeTo="(\w+)")?(?: relativePoint="(\w+)")?[^>]*>\s*<Offset>\s*<AbsDimension x="(-?\d+)" y="(-?\d+)"', g)
    return g, (int(size.group(1)), int(size.group(2))), anc.groups() if anc else None


def place(point, ox, oy, w, h, sw, sh):
    """glue units (sw x sh, y up) -> top-left pixel of a w x h texture anchored at point of the parent (full screen)"""
    px = {'LEFT': 0, 'TOPLEFT': 0, 'BOTTOMLEFT': 0, 'RIGHT': sw, 'TOPRIGHT': sw, 'BOTTOMRIGHT': sw}.get(point, sw / 2)
    py = {'TOP': 0, 'TOPLEFT': 0, 'TOPRIGHT': 0, 'BOTTOM': sh, 'BOTTOMLEFT': sh, 'BOTTOMRIGHT': sh}.get(point, sh / 2)
    cx = px + ox - {'LEFT': 0, 'TOPLEFT': 0, 'BOTTOMLEFT': 0, 'RIGHT': w, 'TOPRIGHT': w, 'BOTTOMRIGHT': w}.get(point, w / 2)
    cy = py - oy - {'TOP': 0, 'TOPLEFT': 0, 'TOPRIGHT': 0, 'BOTTOM': h, 'BOTTOMLEFT': h, 'BOTTOMRIGHT': h}.get(point, h / 2)
    return int(round(cx)), int(round(cy))


def glue_frame(logo, xml, tex, sw, sh=768):
    """one glue screen (sw x 768 units, the 3.3.5 glue space; width follows the window aspect) with the logo texture
    at its XML geometry; magenta = texture rectangle, blue = the 1024x768 safe area"""
    g, (w, h), anc = xml_geom(xml, tex)
    point, rel, relp, ox, oy = anc
    bg = Image.new('RGBA', (sw, sh), (34, 40, 52, 255))
    dd = ImageDraw.Draw(bg)
    x0 = (sw - 1024) // 2
    dd.rectangle([x0, 0, x0 + 1023, sh - 1], outline=(90, 110, 170, 255))
    dd.line([(sw // 2, 0), (sw // 2, sh)], fill=(60, 66, 84, 255))
    tl = place(point, int(ox), int(oy), w, h, sw, sh)
    bg.alpha_composite(logo.resize((w, h), Image.LANCZOS), tl)
    dd = ImageDraw.Draw(bg)
    dd.rectangle([tl[0], tl[1], tl[0] + w - 1, tl[1] + h - 1], outline=(255, 0, 255, 255))
    dd.text((8, sh - 18), f'{tex} {w}x{h} @ {point} ({ox},{oy})  window {sw}x{sh} units', fill=(230, 230, 230, 255))
    return bg.convert('RGB')


def glue(od):
    """login + character select, original (CoA patch-B XML + Ascension's AscensionLogo.blp) vs staged, 4:3 and 16:9"""
    os.makedirs(od, exist_ok=True)
    stage, coa = f'{Z}/stage/Interface', f'{Z}/coa/patch-B/Interface'
    new_logo = blp_image(f'{stage}/Glues/MainMenu/AtherionLogo.blp')
    old_logo = blp_image(f'{Z}/fromA/Interface/GLUES/MainMenu/AscensionLogo.blp')
    for xmlname, tex, label in [('AccountLogin.xml', 'AccountLoginLogo', 'login'),
                                ('CharacterSelect.xml', 'CharacterSelectLogo', 'charselect')]:
        old_x = open(f'{coa}/GlueXML/{xmlname}', encoding='utf-8', errors='replace').read()
        new_x = open(f'{stage}/GlueXML/{xmlname}', encoding='utf-8', errors='replace').read()
        tiles = [(glue_frame(old_logo, old_x, tex, sw), glue_frame(new_logo, new_x, tex, sw)) for sw in (1024, 1366)]
        s = 0.5
        W = int((1024 + 1366) * s) + 30
        sheet = Image.new('RGB', (W, int(2 * 768 * s) + 50), (24, 24, 28))
        d = ImageDraw.Draw(sheet)
        d.text((10, 4), f'{label}: top = original (Ascension), bottom = staged; left 4:3, right 16:9', fill=(230, 230, 230))
        x = 10
        for old, new in tiles:
            sheet.paste(old.resize((int(old.width * s), int(old.height * s)), Image.LANCZOS), (x, 20))
            sheet.paste(new.resize((int(new.width * s), int(new.height * s)), Image.LANCZOS), (x, 30 + int(768 * s)))
            x += int(old.width * s) + 10
        p = os.path.join(od, f'{label}.png')
        sheet.save(p); print(p, sheet.size)


def blps(out, files):
    tiles = []
    for f in files:
        im = blp_image(f)
        s = 512 / max(im.size)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        bg = checker(im.size); bg.alpha_composite(im)
        tiles.append((os.path.basename(f), bg))
    W = sum(t[1].width + 10 for t in tiles) + 10
    H = max(t[1].height for t in tiles) + 30
    sheet = Image.new('RGB', (W, H), (24, 24, 28)); d = ImageDraw.Draw(sheet); x = 10
    for n, t in tiles:
        d.text((x, 4), n, fill=(230, 230, 230)); sheet.paste(t.convert('RGB'), (x, 20)); x += t.width + 10
    sheet.save(out); print(out, sheet.size)


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == 'screens':
        screens(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) >= 3 and sys.argv[1] == 'grid':
        grid(sys.argv[2])
    elif len(sys.argv) >= 3 and sys.argv[1] == 'glue':
        glue(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == 'blp':
        blps(sys.argv[2], sys.argv[3:])
    else:
        sys.exit(__doc__)
